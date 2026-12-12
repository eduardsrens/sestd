import time


BOT_NAME = "Rindnieks"

N = 15
EMPTY = "_"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_SCORE = 1000000
TIME_LIMIT = 0.80


class SearchTimeout(Exception):
    pass


def _opponent(player):
    return "O" if player == "X" else "X"


def _is_winner(board, row, col, player):
    for row_step, col_step in DIRECTIONS:
        count = 1

        r = row + row_step
        c = col + col_step
        while 0 <= r < N and 0 <= c < N and board[r][c] == player:
            count += 1
            r += row_step
            c += col_step

        r = row - row_step
        c = col - col_step
        while 0 <= r < N and 0 <= c < N and board[r][c] == player:
            count += 1
            r -= row_step
            c -= col_step

        if count >= 5:
            return True
    return False


def _candidate_moves(board, radius=2, limit=None):
    has_stones = False
    candidates = set()

    for r in range(N):
        for c in range(N):
            if board[r][c] == EMPTY:
                continue
            has_stones = True
            for rr in range(max(0, r - radius), min(N, r + radius + 1)):
                for cc in range(max(0, c - radius), min(N, c + radius + 1)):
                    if board[rr][cc] == EMPTY:
                        candidates.add((rr, cc))

    if not has_stones:
        return [(7, 7)]

    if not candidates:
        for r in range(N):
            for c in range(N):
                if board[r][c] == EMPTY:
                    return [(r, c)]
        return []

    result = list(candidates)
    if limit is not None and len(result) > limit:
        result.sort(key=lambda move: _distance_to_center(move), reverse=False)
        result = result[:limit]
    return result


def _distance_to_center(move):
    r, c = move
    return abs(r - 7) + abs(c - 7)


def _winning_moves(board, player, candidates):
    wins = []
    for r, c in candidates:
        board[r][c] = player
        if _is_winner(board, r, c, player):
            wins.append((r, c))
        board[r][c] = EMPTY
    return wins


def _make_five_windows():
    windows = []
    for r in range(N):
        for c in range(N - 4):
            windows.append(tuple((r, c + i) for i in range(5)))
    for r in range(N - 4):
        for c in range(N):
            windows.append(tuple((r + i, c) for i in range(5)))
    for r in range(N - 4):
        for c in range(N - 4):
            windows.append(tuple((r + i, c + i) for i in range(5)))
    for r in range(N - 4):
        for c in range(4, N):
            windows.append(tuple((r + i, c - i) for i in range(5)))
    return tuple(windows)


FIVE_WINDOWS = _make_five_windows()
LINE_SCORE = (0, 2, 12, 90, 1200, WIN_SCORE)


def _evaluate(board, player):
    opponent = _opponent(player)
    score = 0

    for cells in FIVE_WINDOWS:
        own = 0
        enemy = 0
        for r, c in cells:
            if board[r][c] == player:
                own += 1
            elif board[r][c] == opponent:
                enemy += 1

        if own and enemy:
            continue
        if own:
            score += LINE_SCORE[own]
        elif enemy:
            score -= LINE_SCORE[enemy] * 11 // 10

    for r in range(N):
        for c in range(N):
            if board[r][c] == player:
                score += 14 - abs(r - 7) - abs(c - 7)
            elif board[r][c] == opponent:
                score -= 14 - abs(r - 7) - abs(c - 7)
    return score


def _move_score(board, move, player):
    r, c = move
    opponent = _opponent(player)
    score = 14 - abs(r - 7) - abs(c - 7)

    for p, weight in ((player, 12), (opponent, 10)):
        for row_step, col_step in DIRECTIONS:
            count = 1
            open_ends = 0

            for direction in (1, -1):
                rr = r + direction * row_step
                cc = c + direction * col_step
                while 0 <= rr < N and 0 <= cc < N and board[rr][cc] == p:
                    count += 1
                    rr += direction * row_step
                    cc += direction * col_step
                if 0 <= rr < N and 0 <= cc < N and board[rr][cc] == EMPTY:
                    open_ends += 1

            if count >= 5:
                score += WIN_SCORE * weight
            elif count == 4:
                score += (12000 if open_ends == 2 else 4000) * weight
            elif count == 3:
                score += (1800 if open_ends == 2 else 300) * weight
            elif count == 2:
                score += (100 if open_ends == 2 else 20) * weight
    return score


def _ordered_moves(board, candidates, player):
    return sorted(
        candidates,
        key=lambda move: _move_score(board, move, player),
        reverse=True,
    )


def _negamax(board, player, depth, alpha, beta, deadline):
    if time.perf_counter() >= deadline:
        raise SearchTimeout

    if depth <= 0:
        return _evaluate(board, player)

    candidates = _candidate_moves(board, radius=2)
    if not candidates:
        return 0

    ordered = _ordered_moves(board, candidates, player)[:18]
    opponent = _opponent(player)
    best = -WIN_SCORE * 2

    for r, c in ordered:
        if time.perf_counter() >= deadline:
            raise SearchTimeout

        board[r][c] = player
        try:
            if _is_winner(board, r, c, player):
                value = WIN_SCORE + depth
            else:
                value = -_negamax(
                    board,
                    opponent,
                    depth - 1,
                    -beta,
                    -alpha,
                    deadline,
                )
        finally:
            board[r][c] = EMPTY

        if value > best:
            best = value
        if value > alpha:
            alpha = value
        if alpha >= beta:
            break

    return best


def get_move(board, player):
    working_board = [row[:] for row in board]
    candidates = _candidate_moves(working_board, radius=2)

    if not candidates:
        for r in range(N):
            for c in range(N):
                if working_board[r][c] == EMPTY:
                    return (r, c)
        return (7, 7)

    own_wins = _winning_moves(working_board, player, candidates)
    if own_wins:
        return own_wins[0]

    opponent = _opponent(player)
    opponent_wins = _winning_moves(working_board, opponent, candidates)
    if opponent_wins:
        return opponent_wins[0]

    ordered = _ordered_moves(working_board, candidates, player)[:18]
    best_move = ordered[0]
    deadline = time.perf_counter() + TIME_LIMIT

    for depth in range(1, 4):
        current_best = None
        current_score = -WIN_SCORE * 2
        alpha = -WIN_SCORE * 2
        beta = WIN_SCORE * 2
        completed = True

        for r, c in ordered:
            if time.perf_counter() >= deadline:
                completed = False
                break

            working_board[r][c] = player
            try:
                if _is_winner(working_board, r, c, player):
                    score = WIN_SCORE + depth
                else:
                    score = -_negamax(
                        working_board,
                        opponent,
                        depth - 1,
                        -beta,
                        -alpha,
                        deadline,
                    )
            except SearchTimeout:
                completed = False
                break
            finally:
                working_board[r][c] = EMPTY

            if score > current_score:
                current_score = score
                current_best = (r, c)
            if score > alpha:
                alpha = score

        if completed and current_best is not None:
            best_move = current_best
            ordered.remove(best_move)
            ordered.insert(0, best_move)

    r, c = best_move
    if working_board[r][c] != EMPTY:
        for rr in range(N):
            for cc in range(N):
                if working_board[rr][cc] == EMPTY:
                    return (rr, cc)
    return best_move
