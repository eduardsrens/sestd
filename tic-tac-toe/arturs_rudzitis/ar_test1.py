"""Threat-space Gomoku bot with pattern evaluation and alpha-beta search."""

import time
from functools import lru_cache

BOT_NAME = "Arturs Rudzitis"
N = 15
EMPTY = "_"
PLAYERS = ("X", "O")
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

NO_THREAT, TWO, OPEN_TWO, THREE, OPEN_THREE, FOUR, OPEN_FOUR, FIVE = range(8)
SHAPE_VALUE = (0, 8, 40, 350, 1_200, 18_000, 180_000, 10_000_000)
DOWNGRADE = {
    OPEN_FOUR: OPEN_THREE,
    FOUR: THREE,
    OPEN_THREE: OPEN_TWO,
    THREE: TWO,
}
MOVE_TIME = 0.72
ROOT_WIDTH = 12
BEAM_WIDTH = 8
MAX_PLY = 28
WIN = 1_000_000_000
INF = 2 * WIN


def _make_lines():
    lines = []
    for r in range(N):
        lines.append(tuple((r, c) for c in range(N)))
    for c in range(N):
        lines.append(tuple((r, c) for r in range(N)))
    for offset in range(-(N - 5), N - 4):
        lines.append(tuple((r, r + offset) for r in range(N) if 0 <= r + offset < N))
    for total in range(4, 2 * N - 5):
        lines.append(tuple((r, total - r) for r in range(N) if 0 <= total - r < N))
    return tuple(lines)


LINES = _make_lines()
CELL_LINES = [[[] for _ in range(N)] for _ in range(N)]
for _line_id, _line in enumerate(LINES):
    for _index, (_row, _col) in enumerate(_line):
        CELL_LINES[_row][_col].append((_line_id, _index))
CELL_LINES = tuple(tuple(tuple(items) for items in row) for row in CELL_LINES)


def _run_after(line: str, index: int) -> int:
    count = 1
    for step in (-1, 1):
        pos = index + step
        while 0 <= pos < len(line) and line[pos] == "x":
            count += 1
            pos += step
    return count


@lru_cache(maxsize=180_000)
def _shape(line: str) -> int:
    """Classify a clear line segment by its strongest Gomoku threat."""
    if "x" not in line:
        return NO_THREAT
    if "xxxxx" in line:
        return FIVE

    winning_cells = [
        i for i, cell in enumerate(line)
        if cell == "_" and _run_after(line, i) >= 5
    ]
    if len(winning_cells) >= 2:
        return OPEN_FOUR
    if winning_cells:
        return FOUR

    best = NO_THREAT
    for i, cell in enumerate(line):
        if cell != "_" or "x" not in line[max(0, i - 4):i + 5]:
            continue
        next_line = line[:i] + "x" + line[i + 1:]
        level = DOWNGRADE.get(_shape(next_line), NO_THREAT)
        if level > best:
            best = level
            if best == OPEN_THREE:
                break
    return best


def _player_line(line: str, player: str):
    own = line.replace(player, "x").replace("O" if player == "X" else "X", "o")
    score = 0
    for segment in own.split("o"):
        if len(segment) >= 5 and "x" in segment:
            score += SHAPE_VALUE[_shape(segment)]

    levels = [NO_THREAT] * len(own)
    hot = []
    for i, cell in enumerate(own):
        if cell != "_":
            continue
        start = own.rfind("o", 0, i) + 1
        end = own.find("o", i + 1)
        if end < 0:
            end = len(own)
        segment = own[start:end]
        local_index = i - start
        if len(segment) < 5 or "x" not in segment[max(0, local_index - 4):local_index + 5]:
            continue
        before = _shape(segment)
        after = _shape(segment[:local_index] + "x" + segment[local_index + 1:])
        if after > before:
            levels[i] = after
            if after >= OPEN_THREE:
                hot.append((i, after))
    return score, tuple(levels), tuple(hot)


@lru_cache(maxsize=120_000)
def _line_info(line: str):
    return _player_line(line, "X"), _player_line(line, "O")


class _Board:
    def __init__(self, source):
        self.cells = [row[:] for row in source]
        self.near = [[0] * N for _ in range(N)]
        self.lines = []
        self.info = []
        self.score = [0, 0]
        self.stones = 0
        for line in LINES:
            text = "".join(self.cells[r][c] for r, c in line)
            info = _line_info(text)
            self.lines.append(text)
            self.info.append(info)
            self.score[0] += info[0][0]
            self.score[1] += info[1][0]
        for r in range(N):
            for c in range(N):
                if self.cells[r][c] != EMPTY:
                    self._mark_near(r, c, 1)
                    self.stones += 1

    def _mark_near(self, row, col, delta):
        for r in range(max(0, row - 2), min(N, row + 3)):
            for c in range(max(0, col - 2), min(N, col + 3)):
                self.near[r][c] += delta

    def _set(self, row, col, value):
        self.cells[row][col] = value
        for line_id, index in CELL_LINES[row][col]:
            previous = self.info[line_id]
            text = self.lines[line_id]
            updated = text[:index] + value + text[index + 1:]
            current = _line_info(updated)
            self.lines[line_id] = updated
            self.info[line_id] = current
            self.score[0] += current[0][0] - previous[0][0]
            self.score[1] += current[1][0] - previous[1][0]

    def play(self, row, col, player):
        self._set(row, col, player)
        self._mark_near(row, col, 1)
        self.stones += 1

    def undo(self, row, col):
        self._set(row, col, EMPTY)
        self._mark_near(row, col, -1)
        self.stones -= 1

    def evaluate(self, player_index):
        return self.score[player_index] - self.score[1 - player_index]

    def threats(self, player_index):
        wins, strong, fours, threes = set(), set(), set(), set()
        four_counts = {}
        for line_id, line_info in enumerate(self.info):
            hot = line_info[player_index][2]
            for index, shape in hot:
                cell = LINES[line_id][index]
                if shape == FIVE:
                    wins.add(cell)
                elif shape == OPEN_FOUR:
                    strong.add(cell)
                elif shape == FOUR:
                    fours.add(cell)
                    four_counts[cell] = four_counts.get(cell, 0) + 1
                else:
                    threes.add(cell)
        strong.update(cell for cell, count in four_counts.items() if count > 1)
        return wins, strong, fours, threes

    def move_value(self, row, col, player_index):
        opponent_index = 1 - player_index
        attack = defense = 0
        attack_threats = defense_threats = 0
        for line_id, index in CELL_LINES[row][col]:
            info = self.info[line_id]
            own_shape = info[player_index][1][index]
            enemy_shape = info[opponent_index][1][index]
            attack += SHAPE_VALUE[own_shape]
            defense += SHAPE_VALUE[enemy_shape]
            attack_threats += own_shape >= OPEN_THREE
            defense_threats += enemy_shape >= OPEN_THREE
        value = attack + defense * 4 // 5
        if attack_threats > 1:
            value += 45_000
        if defense_threats > 1:
            value += 28_000
        return value + 14 - abs(row - 7) - abs(col - 7)

    def candidates(self, player_index, limit):
        choices = []
        for row in range(N):
            for col in range(N):
                if self.cells[row][col] == EMPTY and self.near[row][col]:
                    choices.append((self.move_value(row, col, player_index), row, col))
        choices.sort(reverse=True)
        return [(row, col) for _, row, col in choices[:limit]]

    def order(self, cells, player_index):
        choices = [
            (self.move_value(row, col, player_index), row, col)
            for row, col in cells
            if self.cells[row][col] == EMPTY
        ]
        choices.sort(reverse=True)
        return [(row, col) for _, row, col in choices]


class _Timeout(Exception):
    pass


class _Searcher:
    def __init__(self, board, deadline):
        self.board = board
        self.deadline = deadline
        self.nodes = 0
        self.partial = None

    def _check_time(self):
        self.nodes += 1
        if self.nodes & 15 == 0 and time.perf_counter() >= self.deadline:
            raise _Timeout

    def _forced(self, player):
        board = self.board
        me = 0 if player == "X" else 1
        them = 1 - me
        wins, strong, fours, _ = board.threats(me)
        if wins:
            return WIN, board.order(wins, me)
        enemy_wins, enemy_strong, enemy_fours, _ = board.threats(them)
        if len(enemy_wins) >= 2:
            return -WIN + 1, board.order(enemy_wins, me)
        if enemy_wins:
            return None, board.order(enemy_wins, me)
        if strong:
            return WIN - 2, board.order(strong, me)
        if enemy_strong:
            pool = enemy_strong | enemy_fours | fours
            return None, board.order(pool, me)
        return None, None

    def search(self, player, depth, alpha, beta, ply):
        self._check_time()
        board = self.board
        result, moves = self._forced(player)
        if result is not None:
            return result - ply if result > 0 else result + ply

        forced = moves is not None and len(moves) == 1
        if not forced:
            if depth <= 0 or ply >= MAX_PLY:
                return board.evaluate(0 if player == "X" else 1)
            if moves is None:
                moves = board.candidates(0 if player == "X" else 1, BEAM_WIDTH)
        if not moves:
            return 0

        next_depth = depth if forced else depth - 1
        opponent = "O" if player == "X" else "X"
        best = -INF
        for row, col in moves:
            board.play(row, col, player)
            try:
                value = -self.search(opponent, next_depth, -beta, -alpha, ply + 1)
            finally:
                board.undo(row, col)
            if value > best:
                best = value
                if value > alpha:
                    alpha = value
                    if alpha >= beta:
                        break
        return best

    def root(self, moves, player, depth):
        alpha = -INF
        best_value, best_move = -INF, None
        self.partial = None
        opponent = "O" if player == "X" else "X"
        for row, col in moves:
            self.board.play(row, col, player)
            try:
                value = -self.search(opponent, depth - 1, -INF, -alpha, 1)
            finally:
                self.board.undo(row, col)
            if value > best_value:
                best_value, best_move = value, (row, col)
                self.partial = best_move
            alpha = max(alpha, value)
        return best_value, best_move


def _nearest_empty(board):
    return min(
        ((r, c) for r in range(N) for c in range(N) if board.cells[r][c] == EMPTY),
        key=lambda cell: abs(cell[0] - 7) + abs(cell[1] - 7),
        default=(0, 0),
    )


def get_move(board: list[list[str]], player: str) -> tuple[int, int]:
    """Return a move using threat-space search, alpha-beta, and pattern scores."""
    state = _Board(board)
    if state.stones == 0:
        return (7, 7)
    player_index = 0 if player == "X" else 1
    searcher = _Searcher(state, time.perf_counter() + MOVE_TIME)
    result, forced_moves = searcher._forced(player)
    if result is not None or (forced_moves is not None and len(forced_moves) == 1):
        return forced_moves[0]

    moves = (
        forced_moves if forced_moves is not None
        else state.candidates(player_index, ROOT_WIDTH)
    )
    if not moves:
        return _nearest_empty(state)

    best_move = moves[0]
    depth = 1
    while depth <= 20:
        try:
            value, move = searcher.root(moves, player, depth)
        except _Timeout:
            if searcher.partial is not None:
                best_move = searcher.partial
            break
        if move is not None:
            best_move = move
            moves.remove(move)
            moves.insert(0, move)
        if abs(value) >= WIN - 100:
            break
        depth += 1
    return best_move
