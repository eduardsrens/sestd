"""Heuristic Gomoku bot for the 15x15 tournament."""

import random
import time

BOT_NAME = "Oskars"
BOARD_SIZE = 15
WIN_LENGTH = 5
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WINDOW_SCORES = (0, 2, 15, 180, 100_000, 10_000_000)
EVAL_SCORES = (0, 2, 18, 240, 100_000, 10_000_000)
WIN_SCORE = 100_000_000
SEARCH_TIME = 0.76
ROOT_WIDTH = 14
NODE_WIDTH = 8
EXACT, LOWER, UPPER = 0, 1, 2

_rng = random.Random(20261212)
ZOBRIST = tuple(
    tuple(_rng.getrandbits(64) for _ in range(BOARD_SIZE * BOARD_SIZE))
    for _ in range(2)
)
SIDE_HASH = _rng.getrandbits(64)


def _wins_at(board, row, col, player):
    for dr, dc in DIRECTIONS:
        count = 1
        for sign in (-1, 1):
            r, c = row + sign * dr, col + sign * dc
            while 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE and board[r][c] == player:
                count += 1
                r += sign * dr
                c += sign * dc
        if count >= WIN_LENGTH:
            return True
    return False


def _winning_moves(board, player, empty_cells):
    return [
        (row, col)
        for row, col in empty_cells
        if _wins_at(board, row, col, player)
    ]


def _windows():
    for dr, dc in DIRECTIONS:
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                end_row = row + dr * (WIN_LENGTH - 1)
                end_col = col + dc * (WIN_LENGTH - 1)
                if 0 <= end_row < BOARD_SIZE and 0 <= end_col < BOARD_SIZE:
                    yield tuple(
                        (row + dr * step, col + dc * step)
                        for step in range(WIN_LENGTH)
                    )


WINDOWS = tuple(_windows())
CELL_WINDOWS = [[] for _ in range(BOARD_SIZE * BOARD_SIZE)]
for _window in WINDOWS:
    for _row, _col in _window:
        CELL_WINDOWS[_row * BOARD_SIZE + _col].append(_window)


def _open_three_windows():
    length = WIN_LENGTH + 1
    for dr, dc in DIRECTIONS:
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                end_row = row + dr * (length - 1)
                end_col = col + dc * (length - 1)
                if 0 <= end_row < BOARD_SIZE and 0 <= end_col < BOARD_SIZE:
                    yield tuple(
                        (row + dr * step, col + dc * step)
                        for step in range(length)
                    )


OPEN_THREE_WINDOWS = tuple(_open_three_windows())
CELL_OPEN_THREE_WINDOWS = [[] for _ in range(BOARD_SIZE * BOARD_SIZE)]
for _window in OPEN_THREE_WINDOWS:
    for _row, _col in _window:
        CELL_OPEN_THREE_WINDOWS[_row * BOARD_SIZE + _col].append(_window)


def _is_open_three(board, window, player):
    if board[window[0][0]][window[0][1]] != "_" or board[window[-1][0]][window[-1][1]] != "_":
        return False
    inner = [board[row][col] for row, col in window[1:-1]]
    return inner.count(player) == 3 and inner.count("_") == 1


def _candidates(board, empty_cells):
    near = bytearray(BOARD_SIZE * BOARD_SIZE)
    has_stones = False
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            if board[row][col] == "_":
                continue
            has_stones = True
            for r in range(max(0, row - 2), min(BOARD_SIZE, row + 3)):
                start = r * BOARD_SIZE + max(0, col - 2)
                end = r * BOARD_SIZE + min(BOARD_SIZE, col + 3)
                near[start:end] = b"\x01" * (end - start)

    if not has_stones:
        return [(BOARD_SIZE // 2, BOARD_SIZE // 2)]
    return [(r, c) for r, c in empty_cells if near[r * BOARD_SIZE + c]]


def _score_move(board, row, col, player, opponent):
    score = 0
    index = row * BOARD_SIZE + col
    for window in CELL_WINDOWS[index]:
        own = sum(board[r][c] == player for r, c in window)
        enemy = sum(board[r][c] == opponent for r, c in window)
        if enemy == 0:
            score += WINDOW_SCORES[own + 1]
        if own == 0 and enemy:
            score += WINDOW_SCORES[enemy] * 1.1

    new_open_threes = 0
    blocked_open_threes = 0
    for window in CELL_OPEN_THREE_WINDOWS[index]:
        if (row, col) not in window[1:-1]:
            continue
        inner = [board[r][c] for r, c in window[1:-1]]
        own = inner.count(player)
        enemy = inner.count(opponent)
        empty = inner.count("_")
        if board[window[0][0]][window[0][1]] != "_" or board[window[-1][0]][window[-1][1]] != "_":
            continue
        if enemy == 0 and own == 2 and empty == 2:
            new_open_threes += 1
        if own == 0 and enemy == 3 and empty == 1:
            blocked_open_threes += 1

    score += new_open_threes * 5_000 + blocked_open_threes * 4_000
    if new_open_threes >= 2:
        score += 25_000
    if blocked_open_threes >= 2:
        score += 15_000

    center_distance = abs(row - BOARD_SIZE // 2) + abs(col - BOARD_SIZE // 2)
    return score - center_distance


def _evaluate(board, player):
    opponent = "O" if player == "X" else "X"
    own_score = 0
    opponent_score = 0
    own_open_threes = 0
    opponent_open_threes = 0
    for window in WINDOWS:
        own = 0
        enemy = 0
        for row, col in window:
            value = board[row][col]
            own += value == player
            enemy += value == opponent
        if enemy == 0:
            own_score += EVAL_SCORES[own]
        if own == 0:
            opponent_score += EVAL_SCORES[enemy]

    for window in OPEN_THREE_WINDOWS:
        if _is_open_three(board, window, player):
            own_open_threes += 1
        if _is_open_three(board, window, opponent):
            opponent_open_threes += 1
    if own_open_threes >= 2:
        own_score += 25_000 + (own_open_threes - 2) * 5_000
    if opponent_open_threes >= 2:
        opponent_score += 30_000 + (opponent_open_threes - 2) * 5_000
    return own_score + own_open_threes * 5_000 - (opponent_score + opponent_open_threes * 5_000) * 1.08


def _board_hash(board):
    value = 0
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            player = board[row][col]
            if player != "_":
                value ^= ZOBRIST[(player == "O")][row * BOARD_SIZE + col]
    return value


class _SearchTimeout(Exception):
    pass


def _search(board, player, depth, alpha, beta, ply, position_hash, deadline, table, extensions=0):
    if time.perf_counter() >= deadline:
        raise _SearchTimeout

    alpha_start, beta_start = alpha, beta
    key = (position_hash, player, extensions)
    cached = table.get(key)
    cached_move = None
    if cached is not None:
        cached_depth, cached_score, bound, cached_move = cached
        if cached_depth >= depth:
            if bound == EXACT:
                return cached_score
            if bound == LOWER:
                alpha = max(alpha, cached_score)
            else:
                beta = min(beta, cached_score)
            if alpha >= beta:
                return cached_score

    empty_cells = [
        (row, col)
        for row in range(BOARD_SIZE)
        for col in range(BOARD_SIZE)
        if board[row][col] == "_"
    ]
    moves = _candidates(board, empty_cells)
    if not moves:
        return 0

    winning = [move for move in moves if _wins_at(board, move[0], move[1], player)]
    if winning:
        return WIN_SCORE - ply

    opponent = "O" if player == "X" else "X"
    opponent_wins = [move for move in moves if _wins_at(board, move[0], move[1], opponent)]
    if len(opponent_wins) > 1:
        return -WIN_SCORE + ply + 1
    if ply >= 30:
        return _evaluate(board, player)

    forced_block = bool(opponent_wins)
    next_extensions = extensions
    if forced_block:
        moves = opponent_wins
        next_depth = depth
    elif depth <= 0:
        if extensions >= 2:
            return _evaluate(board, player)
        scored = sorted(
            (
                (_score_move(board, row, col, player, opponent), row, col)
                for row, col in moves
            ),
            reverse=True,
        )
        moves = [(row, col) for score, row, col in scored[:4] if score >= 20_000]
        if not moves:
            return _evaluate(board, player)
        next_depth = 0
        next_extensions += 1
    else:
        moves = sorted(
            moves,
            key=lambda move: _score_move(board, move[0], move[1], player, opponent),
            reverse=True,
        )[:NODE_WIDTH]
        next_depth = depth - 1

    if cached_move in moves:
        moves.remove(cached_move)
        moves.insert(0, cached_move)

    best_score = -WIN_SCORE * 2
    best_move = moves[0]
    for row, col in moves:
        board[row][col] = player
        next_hash = position_hash ^ ZOBRIST[(player == "O")][row * BOARD_SIZE + col]
        try:
            if _wins_at(board, row, col, player):
                score = WIN_SCORE - ply
            else:
                score = -_search(
                    board,
                    opponent,
                    depth - 1,
                    -beta,
                    -alpha,
                    ply + 1,
                    next_hash,
                    deadline,
                    table,
                    next_extensions,
                )
        finally:
            board[row][col] = "_"

        if score > best_score:
            best_score = score
            best_move = (row, col)
        alpha = max(alpha, score)
        if alpha >= beta:
            break

    bound = UPPER if best_score <= alpha_start else LOWER if best_score >= beta_start else EXACT
    table[key] = (depth, best_score, bound, best_move)
    return best_score


def get_move(board, player):
    """Return a legal (row, column) without modifying the supplied board."""
    opponent = "O" if player == "X" else "X"
    position = [row[:] for row in board]
    empty_cells = [
        (row, col)
        for row in range(BOARD_SIZE)
        for col in range(BOARD_SIZE)
        if position[row][col] == "_"
    ]
    if not empty_cells:
        return (BOARD_SIZE // 2, BOARD_SIZE // 2)

    wins = _winning_moves(position, player, empty_cells)
    if wins:
        return wins[0]

    blocks = _winning_moves(position, opponent, empty_cells)
    if len(blocks) == 1:
        return blocks[0]

    candidates = _candidates(position, empty_cells)
    if not candidates:
        return empty_cells[0]
    candidates.sort(
        key=lambda move: _score_move(position, move[0], move[1], player, opponent),
        reverse=True,
    )
    best_move = candidates[0]
    deadline = time.perf_counter() + SEARCH_TIME
    table = {}
    position_hash = _board_hash(position)

    for depth in range(1, 20):
        iteration_best = best_move
        iteration_score = -WIN_SCORE * 2
        alpha = -WIN_SCORE * 2
        completed = True
        try:
            for row, col in candidates[:ROOT_WIDTH]:
                position[row][col] = player
                next_hash = position_hash ^ ZOBRIST[(player == "O")][row * BOARD_SIZE + col]
                try:
                    if _wins_at(position, row, col, player):
                        score = WIN_SCORE
                    else:
                        score = -_search(
                            position,
                            opponent,
                            depth - 1,
                            -WIN_SCORE * 2,
                            -alpha,
                            1,
                            next_hash,
                            deadline,
                            table,
                        )
                finally:
                    position[row][col] = "_"

                if score > iteration_score:
                    iteration_score = score
                    iteration_best = (row, col)
                alpha = max(alpha, score)
        except _SearchTimeout:
            completed = False

        if not completed:
            break
        best_move = iteration_best
        candidates.sort(
            key=lambda move: (
                move == best_move,
                _score_move(position, move[0], move[1], player, opponent),
            ),
            reverse=True,
        )
        if iteration_score >= WIN_SCORE - 20:
            break

    return best_move