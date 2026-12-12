"""Strategic five-in-a-row bot for the 15 x 15 tournament."""

import importlib.util
import time
from pathlib import Path

BOT_NAME = "KB 25207"

N = 15
EMPTY = "_"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
SEARCH_LIMIT = 0.82


def _load_test4_bot():
    path = Path(__file__).resolve().parent.parent / "Test4" / "bot.py"
    spec = importlib.util.spec_from_file_location("kitija_test4_engine", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load Test4 engine: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_TEST4_ENGINE = None


def _opponent(player):
    return "O" if player == "X" else "X"


def _is_winner(board, row, col, player):
    for row_step, col_step in DIRECTIONS:
        count = 1
        for direction in (-1, 1):
            r = row + direction * row_step
            c = col + direction * col_step
            while 0 <= r < N and 0 <= c < N and board[r][c] == player:
                count += 1
                r += direction * row_step
                c += direction * col_step
        if count >= 5:
            return True
    return False


def _candidate_moves(board, radius=2):
    stones = [
        (r, c)
        for r in range(N)
        for c in range(N)
        if board[r][c] != EMPTY
    ]
    if not stones:
        return [(N // 2, N // 2)]

    candidates = set()
    for r, c in stones:
        for rr in range(max(0, r - radius), min(N, r + radius + 1)):
            for cc in range(max(0, c - radius), min(N, c + radius + 1)):
                if board[rr][cc] == EMPTY:
                    candidates.add((rr, cc))

    if candidates:
        return list(candidates)
    return [
        (r, c)
        for r in range(N)
        for c in range(N)
        if board[r][c] == EMPTY
    ]


def _winning_moves(board, moves, player):
    wins = []
    for r, c in moves:
        board[r][c] = player
        if _is_winner(board, r, c, player):
            wins.append((r, c))
        board[r][c] = EMPTY
    return wins


def _window_score(board, row, col, player):
    opponent = _opponent(player)
    score = 0

    for row_step, col_step in DIRECTIONS:
        for offset in range(-4, 1):
            start_r = row + offset * row_step
            start_c = col + offset * col_step
            end_r = start_r + 4 * row_step
            end_c = start_c + 4 * col_step
            if not (0 <= start_r < N and 0 <= start_c < N):
                continue
            if not (0 <= end_r < N and 0 <= end_c < N):
                continue

            own = 0
            enemy = 0
            empty = 0
            for step in range(5):
                r = start_r + step * row_step
                c = start_c + step * col_step
                cell = board[r][c]
                if cell == player:
                    own += 1
                elif cell == opponent:
                    enemy += 1
                else:
                    empty += 1

            if enemy == 0:
                score += (0, 2, 24, 260, 5_000, 100_000)[own]
            if own == 0:
                score -= int((0, 2, 28, 320, 6_500, 120_000)[enemy] * 1.08)

    return score


def _move_score(board, row, col, player):
    board[row][col] = player
    score = _window_score(board, row, col, player)
    board[row][col] = EMPTY

    distance = abs(row - N // 2) + abs(col - N // 2)
    score += max(0, 14 - distance)
    return score


def _ordered_moves(board, moves, player):
    return sorted(
        moves,
        key=lambda move: _move_score(board, move[0], move[1], player),
        reverse=True,
    )


def get_move(board, player):
    """Return a legal move without modifying the supplied board."""
    working = [list(row) for row in board]
    global _TEST4_ENGINE
    if _TEST4_ENGINE is None:
        _TEST4_ENGINE = _load_test4_bot()
    time_limit = 0.98 if player == "X" else 0.92
    move, _ = _TEST4_ENGINE._think(working, player, time_limit=time_limit)
    r, c = move
    if 0 <= r < N and 0 <= c < N and working[r][c] == EMPTY:
        return (r, c)

    # Keep the local tactical fallback for malformed engine output.
    opponent = _opponent(player)
    candidates = _candidate_moves(working)

    own_wins = _winning_moves(working, candidates, player)
    if own_wins:
        return own_wins[0]

    opponent_wins = _winning_moves(working, candidates, opponent)
    if opponent_wins:
        return opponent_wins[0]

    ranked = _ordered_moves(working, candidates, player)
    if not ranked:
        raise ValueError("No legal move remains on the board.")

    deadline = time.perf_counter() + SEARCH_LIMIT
    best_move = ranked[0]
    best_value = -10 ** 9

    for own_move in ranked[:18]:
        if time.perf_counter() >= deadline:
            break

        r, c = own_move
        working[r][c] = player
        own_value = _window_score(working, r, c, player)
        own_value += max(0, 14 - abs(r - N // 2) - abs(c - N // 2))
        opponent_moves = _candidate_moves(working)

        opponent_wins = _winning_moves(working, opponent_moves, opponent)
        if opponent_wins:
            value = -10 ** 8
        else:
            reply_moves = _ordered_moves(working, opponent_moves, opponent)[:12]
            value = own_value
            for rr, cc in reply_moves:
                reply_value = _move_score(working, rr, cc, opponent)
                value = min(value, own_value - reply_value)

        working[r][c] = EMPTY

        if value > best_value:
            best_value = value
            best_move = own_move

    return best_move


if __name__ == "__main__":
    empty = [[EMPTY] * N for _ in range(N)]
    print(BOT_NAME, get_move(empty, "X"))
