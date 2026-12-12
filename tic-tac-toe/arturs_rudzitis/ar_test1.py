"""Threat-aware search bot for 15x15 five-in-a-row."""

import time

BOT_NAME = "Arturs Rudzitis"
BOARD_SIZE = 15
EMPTY = "_"
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
TIME_LIMIT = 0.70
ROOT_WIDTH = 10
SEARCH_WIDTH = 6
MAX_NODES = 12_000
WIN_SCORE = 100_000_000
WINDOW_VALUES = (0, 2, 20, 260, 100_000, WIN_SCORE)


def _build_windows() -> tuple[tuple[tuple[int, int], ...], ...]:
    windows = []
    for row_step, col_step in DIRECTIONS:
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                end_row = row + row_step * 4
                end_col = col + col_step * 4
                if 0 <= end_row < BOARD_SIZE and 0 <= end_col < BOARD_SIZE:
                    windows.append(tuple(
                        (row + row_step * offset, col + col_step * offset)
                        for offset in range(5)
                    ))
    return tuple(windows)


WINDOWS = _build_windows()
_WINDOWS_BY_CELL = [[[] for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
for _window in WINDOWS:
    for _row, _col in _window:
        _WINDOWS_BY_CELL[_row][_col].append(_window)


def _wins_at(board: list[list[str]], row: int, col: int, player: str) -> bool:
    for row_step, col_step in DIRECTIONS:
        count = 1
        for direction in (-1, 1):
            current_row = row + direction * row_step
            current_col = col + direction * col_step
            while (
                0 <= current_row < BOARD_SIZE
                and 0 <= current_col < BOARD_SIZE
                and board[current_row][current_col] == player
            ):
                count += 1
                current_row += direction * row_step
                current_col += direction * col_step
        if count >= 5:
            return True
    return False


def _nearby_moves(
    board: list[list[str]], radius: int
) -> list[tuple[int, int]]:
    nearby = set()
    has_stones = False
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            if board[row][col] == EMPTY:
                continue
            has_stones = True
            for other_row in range(max(0, row - radius), min(BOARD_SIZE, row + radius + 1)):
                for other_col in range(max(0, col - radius), min(BOARD_SIZE, col + radius + 1)):
                    if board[other_row][other_col] == EMPTY:
                        nearby.add((other_row, other_col))
    if not has_stones and board[7][7] == EMPTY:
        return [(7, 7)]
    return list(nearby)


def _winning_moves(
    board: list[list[str]], player: str, candidates: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    return [
        (row, col)
        for row, col in candidates
        if _wins_at(board, row, col, player)
    ]


def _move_priority(
    board: list[list[str]], row: int, col: int, player: str
) -> int:
    opponent = "O" if player == "X" else "X"
    score = 14 - abs(row - 7) - abs(col - 7)
    for window in _WINDOWS_BY_CELL[row][col]:
        own = sum(board[r][c] == player for r, c in window)
        enemy = sum(board[r][c] == opponent for r, c in window)
        if enemy == 0:
            score += WINDOW_VALUES[own + 1]
        if own == 0:
            score += WINDOW_VALUES[enemy] * 11 // 10
    return score


def _ordered_moves(
    board: list[list[str]], player: str, limit: int
) -> list[tuple[int, int]]:
    moves = _nearby_moves(board, 2)
    moves.sort(
        key=lambda move: (
            _move_priority(board, move[0], move[1], player),
            -abs(move[0] - 7) - abs(move[1] - 7),
            -move[0],
            -move[1],
        ),
        reverse=True,
    )
    return moves[:limit]


def _evaluate(board: list[list[str]], player: str) -> int:
    opponent = "O" if player == "X" else "X"
    scores = {player: 0, opponent: 0}
    for window in WINDOWS:
        own = sum(board[row][col] == player for row, col in window)
        enemy = sum(board[row][col] == opponent for row, col in window)
        if own and not enemy:
            scores[player] += WINDOW_VALUES[own]
        elif enemy and not own:
            scores[opponent] += WINDOW_VALUES[enemy]
    return scores[player] - scores[opponent]


class _SearchTimeout(Exception):
    pass


class _Searcher:
    def __init__(self, deadline: float) -> None:
        self.deadline = deadline
        self.nodes = 0

    def _check_time(self) -> None:
        self.nodes += 1
        if self.nodes >= MAX_NODES or (self.nodes & 7) == 0:
            if time.perf_counter() >= self.deadline or self.nodes >= MAX_NODES:
                raise _SearchTimeout

    def _search(
        self,
        board: list[list[str]],
        player: str,
        depth: int,
        alpha: int,
        beta: int,
        ply: int,
    ) -> int:
        self._check_time()
        opponent = "O" if player == "X" else "X"
        tactical_candidates = _nearby_moves(board, 4)

        winning = _winning_moves(board, player, tactical_candidates)
        if winning:
            return WIN_SCORE - ply

        opponent_wins = _winning_moves(board, opponent, tactical_candidates)
        if len(opponent_wins) >= 2:
            return -WIN_SCORE + ply
        forced = bool(opponent_wins)

        if not forced and depth <= 0:
            return _evaluate(board, player)
        if ply >= 18:
            return _evaluate(board, player)

        moves = opponent_wins if forced else _ordered_moves(board, player, SEARCH_WIDTH)
        if not moves:
            return 0
        next_depth = depth if forced else depth - 1

        best = -WIN_SCORE * 2
        for row, col in moves:
            board[row][col] = player
            try:
                score = -self._search(
                    board, opponent, next_depth, -beta, -alpha, ply + 1
                )
            finally:
                board[row][col] = EMPTY
            if score > best:
                best = score
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        return best


def get_move(board: list[list[str]], player: str) -> tuple[int, int]:
    """Choose a move using tactical checks and bounded alpha-beta search."""
    working_board = [row[:] for row in board]
    opponent = "O" if player == "X" else "X"
    tactical_candidates = _nearby_moves(working_board, 4)

    winning = _winning_moves(working_board, player, tactical_candidates)
    if winning:
        return winning[0]
    opponent_wins = _winning_moves(working_board, opponent, tactical_candidates)
    if len(opponent_wins) == 1:
        return opponent_wins[0]

    candidates = _ordered_moves(working_board, player, ROOT_WIDTH)
    if not candidates:
        return (0, 0)
    if len(candidates) == 1:
        return candidates[0]

    best_move = candidates[0]
    searcher = _Searcher(time.perf_counter() + TIME_LIMIT)
    for depth in range(1, 10):
        alpha = -WIN_SCORE * 2
        iteration_best = None
        iteration_score = -WIN_SCORE * 2
        try:
            for row, col in candidates:
                working_board[row][col] = player
                try:
                    score = -searcher._search(
                        working_board, opponent, depth - 1,
                        -WIN_SCORE * 2, -alpha, 1,
                    )
                finally:
                    working_board[row][col] = EMPTY
                if score > iteration_score:
                    iteration_score = score
                    iteration_best = (row, col)
                if score > alpha:
                    alpha = score
        except _SearchTimeout:
            if iteration_best is not None:
                best_move = iteration_best
            break
        if iteration_best is not None:
            best_move = iteration_best
            candidates.remove(best_move)
            candidates.insert(0, best_move)
        if iteration_score >= WIN_SCORE - 2:
            break
    return best_move
