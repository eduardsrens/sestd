"""Bot discovery, isolated move execution and tournament scoring."""

import __future__
import ast
import importlib.util
import multiprocessing as mp
import sys
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from time import perf_counter

from bot import EMPTY, SIZE

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(__file__).resolve().parent.name
MOVE_LIMIT = 1.0


@dataclass(frozen=True)
class Bot:
    path: Path
    name: str
    folder: str

    @property
    def label(self):
        return f"{self.name}  [{self.folder}]"


def discover(root=ROOT):
    """Read labels without executing other students' code on refresh."""
    bots, skipped = [], []
    for path in sorted(root.rglob("bot.py")):
        relative = path.parent.relative_to(root)
        if any(part.startswith(".") or part in ("__pycache__", "venv")
               for part in relative.parts):
            continue
        folder = relative.as_posix()
        name = path.parent.name
        try:
            tree = ast.parse(path.read_bytes(), filename=str(path))
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    if (any(getattr(t, "id", None) == "BOT_NAME" for t in targets)
                            and isinstance(node.value, ast.Constant)
                            and isinstance(node.value.value, str)):
                        name = node.value.value
        except (OSError, SyntaxError, ValueError) as error:
            skipped.append(f"{folder} — {error}")
            continue
        bots.append(Bot(path, name, folder))
    return bots, skipped


def schedule(bots, rounds=1, home_only=False):
    """Each round gives both players a turn as X in every pairing."""
    for _ in range(rounds):
        for first, second in combinations(bots, 2):
            if not home_only or HOME in (first.folder, second.folder):
                yield first, second
                yield second, first


@dataclass
class Score:
    wins: int = 0
    draws: int = 0
    losses: int = 0
    forfeits: int = 0

    @property
    def points(self):
        return self.wins + self.draws / 2

    @property
    def rank(self):
        return self.points, self.wins, -self.forfeits


def record(scores, pair, winner, forfeit):
    if winner is None:
        for bot in pair:
            scores[bot].draws += 1
    else:
        scores[pair[winner]].wins += 1
        loser = scores[pair[1 - winner]]
        loser.losses += 1
        if forfeit:
            loser.forfeits += 1


def _worker(path, pipe):
    """Load once per game. Each incoming board is a private copy."""
    try:
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location("arena_player", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        # Postpone annotations such as list[list[str]] on Python 3.8.
        code = compile(path.read_bytes(), str(path), "exec",
                       flags=__future__.annotations.compiler_flag)
        exec(code, module.__dict__)
        if not callable(getattr(module, "get_move", None)):
            raise TypeError("Missing get_move(board, player)")
        pipe.send(("ready", None))
        while True:
            board, symbol = pipe.recv()
            started = perf_counter()
            move = module.get_move(board, symbol)
            if perf_counter() - started > MOVE_LIMIT:
                pipe.send(("error", "Exceeded 1 second"))
                return
            if (not isinstance(move, (list, tuple)) or len(move) != 2 or
                    any(type(i) is not int or not 0 <= i < SIZE for i in move)):
                raise ValueError("Invalid coordinates")
            pipe.send(("move", (move[0], move[1])))
    except (EOFError, BrokenPipeError):
        pass
    except BaseException as error:
        pipe.send(("error", f"{type(error).__name__} — {error}"[:160]))
    finally:
        pipe.close()


class Player:
    """Nonblocking interface polled by Tk. A timeout ends only this worker."""

    def __init__(self, bot):
        ctx = mp.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=_worker, args=(bot.path, child), daemon=True)
        self.process.start()
        child.close()
        self.ready = False

    def request(self, board, symbol):
        self.requested = board, symbol
        if self.ready:
            self.pipe.send(self.requested)
            self.deadline = perf_counter() + MOVE_LIMIT
        else:
            self.deadline = perf_counter() + 10  # Separate import allowance.

    def poll(self):
        if self.pipe.poll():
            kind, value = self.pipe.recv()
            if kind == "ready":
                self.ready = True
                self.request(*self.requested)
            elif kind == "error":
                raise RuntimeError(value)
            else:
                r, c = value
                if self.requested[0][r][c] != EMPTY:
                    raise RuntimeError("Square already occupied")
                return value
        elif perf_counter() >= self.deadline:
            raise RuntimeError("Exceeded 1 second" if self.ready else "Bot failed to load in 10s")
        return None

    def close(self):
        self.pipe.close()
        if self.process.is_alive():
            self.process.terminate()
        self.process.join(timeout=0.1)
