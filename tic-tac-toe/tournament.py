"""Tic-Tac-Toe 15 × 15 (5 pēc kārtas): botu turnīrs un spēle pret botu vienā logā.

    python tic-tac-toe/tournament.py                 # logs: turnīrs un spēle pret botu
    python tic-tac-toe/tournament.py --cli           # turnīrs terminālī
    python tic-tac-toe/tournament.py --cli --raundi 3

Boti: tic-tac-toe/<mape>/bot.py un tic-tac-toe/studenti/<mape>/bot.py (funkcija get_move, pēc izvēles BOT_NAME).

Katrs bots spēles laikā darbojas savā procesā:
- ja bots pārsniedz laiku vai iesprūst, aptur tikai tā procesu, un tas nebremzē nākamos botus;
- bots saņem sava laukuma kopiju un nevar sabojāt tiesneša laukumu;
- ielādei ir atsevišķs laiks (LOAD_TIMEOUT), kas netiek ieskaitīts pirmajā gājienā;
- katru spēli bots sāk no jauna, tāpēc atmiņa no iepriekšējām spēlēm nepaliek.
Botu sarakstu nolasa no koda teksta (ast), svešu kodu neizpildot.

Idejas (procesu izolācija, spēle un turnīrs vienā logā, spēļu pārskatīšana, noformējums): Vadims Nesteruks.
"""

import argparse
import ast
import importlib.util
import multiprocessing as mp
import operator
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

# === KONFIGURĀCIJA ===
BOARD_SIZE = 15
WIN_LEN = 5
EMPTY = "_"
MOVE_TIMEOUT = 1.0      # sekundes vienam gājienam (bota paša aprēķina laiks)
IPC_MARGIN = 0.25       # rezerve procesu saziņai; ja arī tā beidzas, bota procesu aptur
LOAD_TIMEOUT = 10.0     # sekundes bota ielādei (importam)
ROOT = Path(__file__).resolve().parent
BOT_GLOBS = ("*/bot.py", "studenti/*/bot.py")


# === NOTEIKUMI ===

def new_board():
    return [[EMPTY] * BOARD_SIZE for _ in range(BOARD_SIZE)]


def winning_line(board, r, c):
    """Rūtiņas, kas veido ≥ 5 pēc kārtas caur (r, c), vai None."""
    player = board[r][c]
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        line = [(r, c)]
        for sign in (1, -1):
            rr, cc = r + dr * sign, c + dc * sign
            while 0 <= rr < BOARD_SIZE and 0 <= cc < BOARD_SIZE and board[rr][cc] == player:
                line.append((rr, cc))
                rr, cc = rr + dr * sign, cc + dc * sign
        if len(line) >= WIN_LEN:
            return line
    return None


# === BOTU ATRAŠANA ===

@dataclass(frozen=True)
class Bot:
    path: Path
    name: str
    folder: str

    @property
    def label(self):
        return f"{self.name} ({self.folder})"


def discover():
    """Atrod botus un nolasa BOT_NAME no koda teksta. Atgriež (boti, [izlaisto iemesli])."""
    bots, skipped, seen = [], [], set()
    for pattern in BOT_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            folder = path.parent.relative_to(ROOT).as_posix()
            if folder in seen or folder == "studenti":
                continue
            seen.add(folder)
            try:
                tree = ast.parse(path.read_bytes(), filename=str(path))
            except (OSError, SyntaxError, ValueError) as error:
                skipped.append(f"{folder}: {type(error).__name__}: {error}")
                continue
            name, has_move = path.parent.name, False
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "get_move":
                    has_move = True
                targets = node.targets if isinstance(node, ast.Assign) else \
                    [node.target] if isinstance(node, ast.AnnAssign) else []
                for target in targets:
                    if getattr(target, "id", None) == "get_move":
                        has_move = True
                    if (getattr(target, "id", None) == "BOT_NAME" and isinstance(node.value, ast.Constant)
                            and isinstance(node.value.value, str)):
                        name = node.value.value
            if not has_move:
                skipped.append(f"{folder}: nav funkcijas get_move(board, player)")
                continue
            bots.append(Bot(path, name, folder))
    return bots, skipped


# === BOTS ATSEVIŠĶĀ PROCESĀ ===

class BotError(Exception):
    """Bota kļūda: diskvalifikācija šajā spēlē."""


class Stopped(Exception):
    """Spēli apturēja lietotājs."""


def _worker(path_str, conn):
    """Bota process: ielādē bot.py vienreiz, tad atbild uz gājienu pieprasījumiem."""
    path = Path(path_str)
    try:
        sys.path.insert(0, str(path.parent))        # bots drīkst importēt savus palīgmoduļus
        spec = importlib.util.spec_from_file_location("turnira_bots", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        get_move = getattr(module, "get_move", None)
        if not callable(get_move):
            raise TypeError("nav funkcijas get_move(board, player)")
        conn.send(("ready", None))
        while True:
            board, player = conn.recv()
            started = time.perf_counter()
            move = get_move(board, player)
            elapsed = time.perf_counter() - started
            try:
                r, c = (operator.index(v) for v in move)
            except (TypeError, ValueError):
                conn.send(("error", f"nederīgs gājiens {move!r}; jāatgriež (rinda, kolonna)"))
                return
            conn.send(("move", ((r, c), elapsed)))
    except (EOFError, BrokenPipeError, KeyboardInterrupt):
        pass
    except BaseException as error:  # arī SystemExit no bota koda
        try:
            conn.send(("error", f"{type(error).__name__}: {error}"[:200]))
        except (OSError, EOFError):
            pass
    finally:
        conn.close()


class Player:
    """Viena bota process vienai spēlei."""

    def __init__(self, bot):
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.process = ctx.Process(target=_worker, args=(str(bot.path), child), daemon=True)
        self.process.start()
        child.close()
        self.ready = False

    def _wait(self, timeout, stop):
        deadline = time.perf_counter() + timeout
        try:
            while True:
                if stop is not None and stop.is_set():
                    raise Stopped
                left = deadline - time.perf_counter()
                if left <= 0:
                    return None
                if self.conn.poll(min(left, 0.05)):
                    return self.conn.recv()
        except (EOFError, OSError, ValueError):
            if stop is not None and stop.is_set():
                raise Stopped
            raise BotError("bota process negaidīti beidzās")

    def move(self, board, player, stop=None):
        """Bloķējošs gājiens: ((rinda, kolonna), laiks sekundēs) vai BotError."""
        if not self.ready:
            msg = self._wait(LOAD_TIMEOUT, stop)
            if msg is None:
                raise BotError(f"neielādējās {LOAD_TIMEOUT:.0f} s laikā")
            if msg[0] == "error":
                raise BotError(msg[1])
            self.ready = True
        try:
            self.conn.send((board, player))
        except (OSError, ValueError):
            raise BotError("bota process negaidīti beidzās")
        msg = self._wait(MOVE_TIMEOUT + IPC_MARGIN, stop)
        if msg is None:
            raise BotError(f"pārsniedza laiku ({MOVE_TIMEOUT:g} s)")
        if msg[0] == "error":
            raise BotError(msg[1])
        move, elapsed = msg[1]
        if elapsed > MOVE_TIMEOUT:
            raise BotError(f"pārsniedza laiku ({elapsed:.2f} s)")
        return move, elapsed

    def close(self):
        try:
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(timeout=0.5)
            self.conn.close()
        except (OSError, ValueError, AttributeError):
            pass


def check_move(board, move):
    r, c = move
    if not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE):
        raise BotError(f"gājiens ārpus laukuma ({r}, {c})")
    if board[r][c] != EMPTY:
        raise BotError(f"rūtiņa ({r}, {c}) jau aizņemta")


# === SPĒLE UN TURNĪRS ===

@dataclass
class Result:
    winner: object          # 0 = X, 1 = O, None = neizšķirts
    reason: str
    moves: list
    forfeit: bool = False
    times: tuple = ((), ())


def play_game(x_bot, o_bot, on_move=None, stop=None, delay=0.0):
    """Izspēlē vienu partiju. X sāk. Apturot izmet Stopped."""
    board, moves, times = new_board(), [], ([], [])
    players = [Player(x_bot), Player(o_bot)]      # abi ielādējas paralēli
    try:
        for n in range(BOARD_SIZE * BOARD_SIZE):
            turn = n % 2
            symbol = "XO"[turn]
            try:
                move, elapsed = players[turn].move(board, symbol, stop)
                check_move(board, move)
            except BotError as error:
                return Result(1 - turn, f"{symbol} diskvalificēts: {error}", moves, True, times)
            r, c = move
            board[r][c] = symbol
            moves.append(move)
            times[turn].append(elapsed)
            if on_move:
                on_move(moves)
            if winning_line(board, r, c):
                return Result(turn, f"5 rindā ({symbol}, {n + 1}. gājienā)", moves, False, times)
            if delay:
                if stop is not None:
                    if stop.wait(delay):
                        raise Stopped
                else:
                    time.sleep(delay)
        return Result(None, "neizšķirts: laukums pilns", moves, False, times)
    finally:
        for p in players:
            p.close()


def schedule(bots, rounds=1, only=None):
    """Katrā raundā katrs pāris spēlē divreiz, mainot pusi. only: tikai spēles ar šo botu."""
    for _ in range(rounds):
        for a, b in combinations(bots, 2):
            if only is None or only in (a, b):
                yield a, b
                yield b, a


@dataclass
class Stats:
    w: int = 0
    d: int = 0
    l: int = 0
    dq: int = 0
    times: list = field(default_factory=list)

    @property
    def points(self):
        return self.w + self.d / 2

    @property
    def rank(self):
        return self.points, self.w, -self.dq

    @property
    def avg(self):
        return sum(self.times) / len(self.times) if self.times else 0.0

    @property
    def max(self):
        return max(self.times, default=0.0)


def record(stats, pair, result):
    for i, bot in enumerate(pair):
        stats[bot].times.extend(result.times[i])
    if result.winner is None:
        for bot in pair:
            stats[bot].d += 1
        return
    stats[pair[result.winner]].w += 1
    loser = stats[pair[1 - result.winner]]
    loser.l += 1
    if result.forfeit:
        loser.dq += 1


def fmt_points(x):
    return f"{x:g}".replace(".", ",")


def standings(stats):
    return sorted(stats.items(), key=lambda item: item[1].rank, reverse=True)


# === TERMINĀLIS ===

def print_standings(stats, title):
    print()
    print(title)
    print(f"{'#':>2}  {'Bots':<34} {'Pnkt':>5} {'U':>3} {'N':>3} {'Z':>3} {'Diskv.':>6} {'Vid. s':>7} {'Maks. s':>8}")
    for i, (bot, s) in enumerate(standings(stats), 1):
        print(f"{i:>2}  {bot.label[:34]:<34} {fmt_points(s.points):>5} {s.w:>3} {s.d:>3} {s.l:>3} "
              f"{s.dq:>6} {s.avg:>7.3f} {s.max:>8.3f}")


def run_cli(rounds):
    bots, skipped = discover()
    for line in skipped:
        print(f"Izlaists: {line}")
    if len(bots) < 2:
        print(f"Atrasti {len(bots)} boti. Turnīram vajag vismaz 2.")
        return
    print(f"Dalībnieki ({len(bots)}): " + ", ".join(b.label for b in bots))
    games = list(schedule(bots, rounds))
    stats = {b: Stats() for b in bots}
    for i, pair in enumerate(games, 1):
        print(f"[{i}/{len(games)}] {pair[0].label} (X) pret {pair[1].label} (O) ... ", end="", flush=True)
        started = time.perf_counter()
        result = play_game(*pair)
        record(stats, pair, result)
        who = "NEIZŠĶIRTS" if result.winner is None else f"UZVAR {pair[result.winner].name}"
        print(f"{who}: {result.reason} ({time.perf_counter() - started:.1f} s)")
    print_standings(stats, "TURNĪRA GALA REZULTĀTI")


# === LOGS ===

NAVY, BLUE, RED = "#172b43", "#1269aa", "#bf462d"
PAPER, MINT, GOLD, BG = "#fff9ec", "#9ce5c5", "#ffdf8a", "#eef3f8"
FONT = "Segoe UI"


def run_gui():
    import tkinter as tk
    from tkinter import messagebox, ttk

    def table(parent, columns, height, selectmode="none"):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        view = ttk.Treeview(frame, show="headings", columns=[k for k, _ in columns],
                            selectmode=selectmode, height=height)
        bar = ttk.Scrollbar(frame, command=view.yview)
        view.configure(yscrollcommand=bar.set)
        for key, width in columns:
            anchor = "center" if width < 70 else "w"
            view.heading(key, text=key, anchor=anchor)
            view.column(key, width=width, minwidth=25, anchor=anchor, stretch=width >= 80)
        bar.pack(side="right", fill="y")
        view.pack(side="left", fill="both", expand=True)
        return view

    class BoardView(tk.Canvas):
        """Laukums: pēdējais gājiens zelta krāsā, uzvaras līnija zaļa; mērogojas ar logu."""

        def __init__(self, parent):
            super().__init__(parent, width=420, height=420, bg=BG, highlightthickness=0)
            self.bind("<Configure>", lambda e: self.draw())
            self.show(())

        def show(self, moves):
            self.moves = list(moves)
            self.cells = new_board()
            for i, (r, c) in enumerate(self.moves):
                self.cells[r][c] = "XO"[i % 2]
            last = self.moves[-1] if self.moves else None
            self.last = last
            self.line = set(winning_line(self.cells, *last) or ()) if last else set()
            self.draw()

        def cell_at(self, event):
            r = (event.y - self.top) // self.size
            c = (event.x - self.left) // self.size
            if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE:
                return r, c
            return None

        def draw(self):
            self.delete("all")
            w, h = self.winfo_width(), self.winfo_height()
            s = self.size = max(1, min(w, h) // BOARD_SIZE)
            self.left, self.top = (w - BOARD_SIZE * s) // 2, (h - BOARD_SIZE * s) // 2
            for r in range(BOARD_SIZE):
                for c in range(BOARD_SIZE):
                    x, y = self.left + c * s, self.top + r * s
                    fill = MINT if (r, c) in self.line else GOLD if (r, c) == self.last else PAPER
                    self.create_rectangle(x, y, x + s, y + s, fill=fill, outline="#d6ccba")
                    mark = self.cells[r][c]
                    if mark != EMPTY:
                        self.create_text(x + s / 2, y + s / 2, text=mark,
                                         font=(FONT, -max(1, int(s * .67)), "bold"),
                                         fill=BLUE if mark == "X" else RED)

    class Arena(ttk.Frame):
        """Kreisā puse: spēlētāji, laukums, statuss. Labā puse: vadība (apakšklasēs)."""

        def __init__(self, parent):
            super().__init__(parent, padding=12)
            left = ttk.Frame(self)
            left.pack(side="left", fill="both", expand=True, padx=(0, 16))
            self.side = ttk.Frame(self)
            self.side.pack(side="right", fill="both")
            self.names = []
            for color in (BLUE, RED):
                label = ttk.Label(left, foreground=color, font=(FONT, 11, "bold"))
                label.pack(fill="x")
                self.names.append(label)
            self.board = BoardView(left)
            self.board.pack(fill="both", expand=True, pady=6)
            self.status = ttk.Label(left, font=(FONT, 10, "bold"), wraplength=480)
            self.status.pack(fill="x")
            self.events = queue.Queue()
            self.stop = threading.Event()
            self.after(30, self.pump)

        def show_pair(self, x_label, o_label):
            self.names[0].configure(text=f"X   {x_label}")
            self.names[1].configure(text=f"O   {o_label}")

        def pump(self):
            try:
                while True:
                    self.handle(*self.events.get_nowait())
            except queue.Empty:
                pass
            self.after(30, self.pump)

        def close(self):
            self.stop.set()

    class TournamentTab(Arena):
        def __init__(self, parent, controls):
            super().__init__(parent)
            self.outer_controls = controls
            self.running = False
            self.selected = set()
            self.bots = {}
            head = ttk.Frame(self.side)
            head.pack(fill="x", pady=(0, 4))
            ttk.Label(head, text="Dalībnieki", style="Title.TLabel").pack(side="left")
            self.btn_none = ttk.Button(head, text="Neviens", command=lambda: self.select(False))
            self.btn_all = ttk.Button(head, text="Visi", command=lambda: self.select(True))
            for b in (self.btn_none, self.btn_all):
                b.pack(side="right", padx=2)
            self.listing = table(self.side, [("Spēlē", 50), ("Bots", 170), ("Mape", 200)], 6)
            self.listing.bind("<Button-1>", self.toggle)
            row = ttk.Frame(self.side)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text="Raundi").pack(side="left")
            self.rounds = tk.StringVar(value="1")
            self.spin_rounds = ttk.Spinbox(row, from_=1, to=20, width=4, textvariable=self.rounds,
                                           state="readonly", command=self.update_count)
            self.spin_rounds.pack(side="left", padx=(4, 16))
            ttk.Label(row, text="Pauze starp gājieniem, s").pack(side="left")
            self.delay = tk.StringVar(value="0.05")
            self.spin_delay = ttk.Spinbox(row, values=("0", "0.05", "0.1", "0.2", "0.5"), width=5,
                                          textvariable=self.delay, state="readonly")
            self.spin_delay.pack(side="left", padx=4)
            self.summary = ttk.Label(self.side)
            self.summary.pack(anchor="w")
            cmd = ttk.Frame(self.side)
            cmd.pack(fill="x", pady=6)
            self.btn_stop = ttk.Button(cmd, text="Apturēt", command=self.halt, state="disabled")
            self.btn_stop.pack(side="right", padx=(8, 0))
            self.btn_start = ttk.Button(cmd, text="Sākt turnīru", style="Primary.TButton",
                                        command=self.start)
            self.btn_start.pack(fill="x")
            self.progress = ttk.Progressbar(self.side)
            self.progress.pack(fill="x", pady=(0, 8))
            tabs = ttk.Notebook(self.side)
            tabs.pack(fill="both", expand=True)
            f1, f2 = ttk.Frame(tabs), ttk.Frame(tabs)
            tabs.add(f1, text="Tabula")
            tabs.add(f2, text="Spēles")
            self.table = table(f1, [("Bots", 190), ("Pnkt", 44), ("U", 34), ("N", 34), ("Z", 34),
                                    ("Diskv.", 52), ("Vid. s", 56), ("Maks. s", 60)], 6)
            self.games = table(f2, [("Nr", 36), ("X", 120), ("O", 120), ("Uzvar", 110), ("Gāj.", 44)],
                               4, "browse")
            self.detail = ttk.Label(f2, wraplength=440, text="Izvēlies spēli, lai to pārskatītu.")
            self.detail.pack(fill="x")
            self.slider = ttk.Scale(f2, from_=0, to=1, command=self.review)
            self.slider.state(["disabled"])
            self.slider.pack(fill="x")
            self.games.bind("<<TreeviewSelect>>", self.pick_game)
            self.archive = {}
            self.status.configure(text="Izvēlies vismaz divus botus. Katrs pāris spēlē divreiz, mainot pusi.")
            self.show_pair("", "")

        def populate(self, bots):
            self.bots = {b.folder: b for b in bots}
            self.listing.delete(*self.listing.get_children())
            for b in bots:
                self.listing.insert("", "end", iid=b.folder, values=("", b.name, b.folder))
            self.select(True)

        def select(self, everyone):
            if not self.running:
                self.selected = set(self.bots) if everyone else set()
                self.update_count()

        def toggle(self, event):
            item = self.listing.identify_row(event.y)
            if item and not self.running:
                self.selected ^= {item}
                self.update_count()

        def update_count(self):
            for folder in self.bots:
                self.listing.set(folder, "Spēlē", "✓" if folder in self.selected else "–")
            n = len(self.selected)
            self.total = n * (n - 1) * int(self.rounds.get())
            self.summary.configure(text=f"{n} boti  ·  {self.total} spēles")
            self.btn_start.state(["!disabled"] if self.total and not self.running else ["disabled"])

        def set_running(self, on):
            self.running = on
            state = ["disabled"] if on else ["!disabled"]
            for w in (self.btn_all, self.btn_none, self.spin_rounds, self.spin_delay) + self.outer_controls:
                w.state(state)
            self.btn_stop.state(["!disabled"] if on else ["disabled"])
            self.update_count()

        def start(self):
            if self.running or not self.total:
                return
            bots = [b for f, b in self.bots.items() if f in self.selected]
            games = list(schedule(bots, int(self.rounds.get())))
            self.stats = {b: Stats() for b in bots}
            self.done = 0
            self.archive.clear()
            self.games.delete(*self.games.get_children())
            self.slider.state(["disabled"])
            self.progress.configure(maximum=len(games), value=0)
            self.render()
            self.stop = threading.Event()
            self.set_running(True)
            delay = float(self.delay.get())
            threading.Thread(target=self.worker, args=(games, self.stop, delay), daemon=True).start()

        def worker(self, games, stop, delay):
            try:
                for i, pair in enumerate(games, 1):
                    self.events.put(("pair", i, len(games), pair))
                    result = play_game(*pair, on_move=lambda m: self.events.put(("moves", list(m))),
                                       stop=stop, delay=delay)
                    self.events.put(("result", pair, result))
                    if stop.wait(0.3):
                        raise Stopped
                self.events.put(("end", True))
            except Stopped:
                self.events.put(("end", False))

        def handle(self, kind, *args):
            if kind == "pair":
                i, n, pair = args
                self.show_pair(pair[0].label, pair[1].label)
                self.board.show(())
                self.status.configure(text=f"{i}. spēle no {n}: ielādē botus…")
            elif kind == "moves" and self.running:
                self.board.show(args[0])
                self.status.configure(text=f"{len(args[0])}. gājiens")
            elif kind == "result":
                pair, result = args
                record(self.stats, pair, result)
                self.done += 1
                self.progress.configure(value=self.done)
                self.board.show(result.moves)
                who = "Neizšķirts" if result.winner is None else f"Uzvar {pair[result.winner].name}"
                self.status.configure(text=f"{who}  ·  {result.reason}")
                self.render()
                win = "neizšķirts" if result.winner is None else pair[result.winner].folder
                row = self.games.insert("", "end", values=(self.done, pair[0].folder, pair[1].folder,
                                                            win, len(result.moves)))
                self.archive[row] = (pair, result)
                self.games.see(row)
            elif kind == "end":
                self.set_running(False)
                self.summary.configure(text=f"Pabeigtas visas {self.done} spēles" if args[0]
                                       else f"Apturēts pēc {self.done} spēlēm")
                self.detail.configure(text="Izvēlies spēli un velc slīdni, lai to pārskatītu.")

        def render(self):
            self.table.delete(*self.table.get_children())
            for bot, s in standings(self.stats):
                self.table.insert("", "end", values=(bot.label, fmt_points(s.points), s.w, s.d, s.l, s.dq,
                                                     f"{s.avg:.3f}", f"{s.max:.3f}"))

        def halt(self):
            self.stop.set()
            self.status.configure(text="Aptur…")

        def pick_game(self, event=None):
            sel = self.games.selection()
            if not sel:
                return
            pair, result = self.archive[sel[0]]
            self.detail.configure(text=result.reason)
            if not self.running:
                self.show_pair(pair[0].label, pair[1].label)
                n = len(result.moves)
                self.slider.configure(to=max(1, n))
                self.slider.state(["!disabled"] if n else ["disabled"])
                self.slider.set(n)
                self.review(n)

        def review(self, value):
            sel = self.games.selection()
            if self.running or not sel:
                return
            _, result = self.archive[sel[0]]
            step = round(float(value))
            self.board.show(result.moves[:step])
            self.status.configure(text=f"Pārskats  ·  {step}. gājiens no {len(result.moves)}")

    class PlayTab(Arena):
        def __init__(self, parent):
            super().__init__(parent)
            self.board.bind("<Button-1>", self.click)
            self.board.configure(cursor="hand2")
            self.player = None
            self.game_id = 0
            self.over = True
            ttk.Label(self.side, text="Pretinieks", style="Title.TLabel").pack(anchor="w")
            ttk.Label(self.side, text="Izvēlies botu un sāc jaunu spēli (dubultklikšķis arī der).").pack(
                anchor="w", pady=(2, 8))
            self.listing = table(self.side, [("Bots", 200), ("Mape", 220)], 9, "browse")
            self.listing.bind("<Double-1>", lambda e: self.new_game())
            row = ttk.Frame(self.side)
            row.pack(fill="x", pady=8)
            ttk.Label(row, text="Tu spēlē ar").pack(side="left")
            self.human_symbol = tk.StringVar(value="X")
            for s in ("X", "O"):
                ttk.Radiobutton(row, text=s + (" (sāc pirmais)" if s == "X" else ""), value=s,
                                variable=self.human_symbol).pack(side="left", padx=6)
            ttk.Button(self.side, text="Jauna spēle", style="Primary.TButton",
                       command=self.new_game).pack(fill="x", pady=4)
            ttk.Label(self.side, wraplength=420, text=(
                "Uzvar, kam pirmajam ir 5 vai vairāk vienādi simboli pēc kārtas: horizontāli, vertikāli vai "
                "pa diagonāli. Zelta krāsā pēdējais gājiens, zaļā uzvaras līnija. Botam gājienam ir "
                f"{MOVE_TIMEOUT:g} s.")).pack(anchor="w", pady=(12, 0))
            self.status.configure(text="Izvēlies pretinieku.")
            self.show_pair("", "")

        def populate(self, bots):
            self.bots = {b.folder: b for b in bots}
            prev = self.listing.selection()
            self.listing.delete(*self.listing.get_children())
            for b in bots:
                self.listing.insert("", "end", iid=b.folder, values=(b.name, b.folder))
            if bots:
                choice = prev[0] if prev and prev[0] in self.bots else bots[0].folder
                self.listing.selection_set(choice)
                self.listing.see(choice)

        def end_bot(self):
            self.stop.set()
            if self.player is not None:
                old = self.player
                threading.Thread(target=old.close, daemon=True).start()
                self.player = None

        def new_game(self):
            sel = self.listing.selection()
            if not sel:
                return
            self.end_bot()
            bot = self.bots[sel[0]]
            self.stop = threading.Event()
            self.game_id += 1
            self.human = 0 if self.human_symbol.get() == "X" else 1
            self.opponent = bot
            self.cells, self.moves, self.over, self.thinking = new_board(), [], False, False
            pair = ("Tu", bot.label) if self.human == 0 else (bot.label, "Tu")
            self.show_pair(*pair)
            self.board.show(())
            self.player = Player(bot)
            self.next_turn()

        def next_turn(self):
            turn = len(self.moves) % 2
            if turn == self.human:
                self.status.configure(text=f"Tavs gājiens ({'XO'[turn]}). Klikšķini uz tukšas rūtiņas.")
                return
            self.thinking = True
            self.status.configure(text=f"{len(self.moves) + 1}. gājiens  ·  {self.opponent.name} domā…")
            board, symbol, gid, stop, player = [r[:] for r in self.cells], "XO"[turn], self.game_id, \
                self.stop, self.player

            def work():
                try:
                    move, _ = player.move(board, symbol, stop)
                    check_move(board, move)
                    self.events.put(("bot", gid, move, None))
                except Stopped:
                    pass
                except BotError as error:
                    self.events.put(("bot", gid, None, str(error)))

            threading.Thread(target=work, daemon=True).start()

        def handle(self, kind, gid, move, error):
            if kind != "bot" or gid != self.game_id or self.over:
                return
            self.thinking = False
            if error:
                self.finish(f"Tu uzvarēji: bots diskvalificēts ({error})")
            else:
                self.apply(move)

        def click(self, event):
            if self.over or self.thinking or len(self.moves) % 2 != self.human:
                return
            cell = self.board.cell_at(event)
            if cell and self.cells[cell[0]][cell[1]] == EMPTY:
                self.apply(cell)

        def apply(self, move):
            r, c = move
            turn = len(self.moves) % 2
            self.cells[r][c] = "XO"[turn]
            self.moves.append(move)
            self.board.show(self.moves)
            if winning_line(self.cells, r, c):
                self.finish(("Tu uzvarēji" if turn == self.human else f"Uzvar {self.opponent.name}")
                            + f"  ·  5 rindā, {len(self.moves)}. gājienā")
            elif len(self.moves) == BOARD_SIZE * BOARD_SIZE:
                self.finish("Neizšķirts: laukums pilns")
            else:
                self.next_turn()

        def finish(self, text):
            self.over = True
            self.status.configure(text=text)
            self.end_bot()

        def close(self):
            self.end_bot()

    root = tk.Tk()
    root.title("Tic-Tac-Toe 15 × 15")
    root.configure(bg=NAVY)
    root.minsize(940, 640)
    root.geometry(f"1080x{min(760, root.winfo_screenheight() - 90)}")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), background=BG, foreground=NAVY)
    style.configure("Title.TLabel", font=(FONT, 13, "bold"))
    style.configure("TButton", padding=(9, 5))
    style.configure("Primary.TButton", background=BLUE, foreground="white", font=(FONT, 10, "bold"))
    style.map("Primary.TButton", background=[("disabled", "#8194a8"), ("active", NAVY)])
    style.configure("TNotebook.Tab", padding=(14, 6), font=(FONT, 10, "bold"))
    style.map("TNotebook.Tab", background=[("selected", "white")])
    style.configure("Treeview", background="white", fieldbackground="white", rowheight=23)
    style.map("Treeview", background=[("selected", BLUE)], foreground=[("selected", "white")])
    style.configure("Horizontal.TProgressbar", background=BLUE, thickness=6)

    header = tk.Frame(root, bg=NAVY)
    header.pack(fill="x", padx=16, pady=8)
    tk.Label(header, text="Tic-Tac-Toe 15 × 15  ·  5 pēc kārtas", font=(FONT, 17, "bold"),
             bg=NAVY, fg="white").pack(side="left")
    refresh = ttk.Button(header, text="Atjaunot botus")
    refresh.pack(side="right")
    count = tk.Label(header, bg=NAVY, fg="white", font=(FONT, 10))
    count.pack(side="right", padx=14)
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True)
    tournament = TournamentTab(tabs, (refresh,))
    play = PlayTab(tabs)
    tabs.add(tournament, text="Botu turnīrs")
    tabs.add(play, text="Spēlēt pret botu")

    def do_refresh():
        bots, skipped = discover()
        count.configure(text=f"Atrasti {len(bots)} boti")
        tournament.populate(bots)
        play.populate(bots)
        if skipped:
            messagebox.showwarning("Izlaistie boti", "\n".join(skipped))

    def on_close():
        tournament.close()
        play.close()
        root.destroy()

    refresh.configure(command=do_refresh)
    root.protocol("WM_DELETE_WINDOW", on_close)
    do_refresh()
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tic-Tac-Toe 15 × 15 turnīrs")
    parser.add_argument("--cli", action="store_true", help="turnīrs terminālī, bez loga")
    parser.add_argument("--raundi", type=int, default=1, help="raundu skaits (katrā pāris spēlē 2 reizes)")
    args = parser.parse_args()
    if args.cli:
        run_cli(max(1, args.raundi))
    else:
        run_gui()
