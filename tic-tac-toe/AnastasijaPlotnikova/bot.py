import time
import random


BOT_NAME = "Anastasija Strategist"
SIZE = 15
EMPTY = "_"
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
WIN_SCORE = 1_000_000

_rng = random.Random(20261212)
ZOBRIST = {
    (r, c, player): _rng.getrandbits(64)
    for r in range(SIZE)
    for c in range(SIZE)
    for player in ("X", "O")
}


def opponent(player):
    return "O" if player == "X" else "X"


def board_hash(board):
    result = 0
    for r in range(SIZE):
        for c in range(SIZE):
            player = board[r][c]
            if player != EMPTY:
                result ^= ZOBRIST[(r, c, player)]
    return result


def is_winner(board, row, col, player):
    for dr, dc in DIRECTIONS:
        count = 1
        for sign in (-1, 1):
            r, c = row + sign * dr, col + sign * dc
            while 0 <= r < SIZE and 0 <= c < SIZE and board[r][c] == player:
                count += 1
                r += sign * dr
                c += sign * dc
        if count >= 5:
            return True
    return False


def candidates(board, radius=2):
    found = set()
    has_stones = False
    for r in range(SIZE):
        for c in range(SIZE):
            if board[r][c] == EMPTY:
                continue
            has_stones = True
            for rr in range(max(0, r - radius), min(SIZE, r + radius + 1)):
                for cc in range(max(0, c - radius), min(SIZE, c + radius + 1)):
                    if board[rr][cc] == EMPTY:
                        found.add((rr, cc))
    return sorted(found) if found else [(7, 7)] if not has_stones else []


def winning_move(board, player, moves):
    for r, c in moves:
        board[r][c] = player
        if is_winner(board, r, c, player):
            board[r][c] = EMPTY
            return (r, c)
        board[r][c] = EMPTY
    return None


def move_score(board, row, col, player):
    if board[row][col] != EMPTY:
        return -1
    score = 14 - abs(row - 7) - abs(col - 7)
    other = opponent(player)

    for symbol, weight in ((player, 12), (other, 10)):
        for dr, dc in DIRECTIONS:
            count = 1
            open_ends = 0
            for sign in (-1, 1):
                r, c = row + sign * dr, col + sign * dc
                while 0 <= r < SIZE and 0 <= c < SIZE and board[r][c] == symbol:
                    count += 1
                    r += sign * dr
                    c += sign * dc
                if 0 <= r < SIZE and 0 <= c < SIZE and board[r][c] == EMPTY:
                    open_ends += 1

            if count >= 5:
                score += WIN_SCORE * weight
            elif count == 4:
                score += (50000 if open_ends == 2 else 7000) * weight
            elif count == 3:
                score += (6000 if open_ends == 2 else 600) * weight
            elif count == 2:
                score += (100 if open_ends == 2 else 20) * weight

    return score


def evaluate(board, player):
    other = opponent(player)
    score = 0
    line_values = (0, 30, 300, 6000, 100000, WIN_SCORE)

    for symbol, sign in ((player, 1), (other, -1)):
        for r in range(SIZE):
            for c in range(SIZE):
                if board[r][c] != symbol:
                    continue
                for dr, dc in DIRECTIONS:
                    previous_r = r - dr
                    previous_c = c - dc
                    if (0 <= previous_r < SIZE and 0 <= previous_c < SIZE
                            and board[previous_r][previous_c] == symbol):
                        continue

                    count = 0
                    open_ends = 0
                    rr, cc = r, c
                    while 0 <= rr < SIZE and 0 <= cc < SIZE and board[rr][cc] == symbol:
                        count += 1
                        rr += dr
                        cc += dc
                    if rr >= 0 and rr < SIZE and cc >= 0 and cc < SIZE and board[rr][cc] == EMPTY:
                        open_ends += 1

                    rr, cc = r - dr, c - dc
                    if rr >= 0 and rr < SIZE and cc >= 0 and cc < SIZE and board[rr][cc] == EMPTY:
                        open_ends += 1

                    if count >= 5:
                        value = WIN_SCORE
                    elif open_ends == 0:
                        value = 0
                    elif count == 4:
                        value = 100000 if open_ends == 2 else 7000
                    elif count == 3:
                        value = 6000 if open_ends == 2 else 600
                    elif count == 2:
                        value = 300 if open_ends == 2 else 30
                    else:
                        value = 8
                    score += sign * value
    return score


def winning_moves(board, player, moves):
    wins = []
    for r, c in moves:
        if board[r][c] != EMPTY:
            continue
        board[r][c] = player
        if is_winner(board, r, c, player):
            wins.append((r, c))
        board[r][c] = EMPTY
    return wins


def strong_moves(board, player, moves):
    strong = []
    for r, c in moves:
        if board[r][c] != EMPTY:
            continue
        board[r][c] = player
        following = candidates(board)
        wins = winning_moves(board, player, following)
        board[r][c] = EMPTY
        if len(wins) >= 2:
            strong.append((r, c))
    return strong


def negamax(board, player, depth, alpha, beta, deadline, tt, board_hash):
    if time.perf_counter() >= deadline:
        raise TimeoutError

    key = (board_hash, player, depth)
    alpha_start = alpha
    cached = tt.get(key)
    if cached is not None:
        cached_value, cached_flag = cached
        if cached_flag == "exact":
            return cached_value
        if cached_flag == "lower" and cached_value >= beta:
            return cached_value
        if cached_flag == "upper" and cached_value <= alpha:
            return cached_value

    moves = candidates(board)
    if not moves:
        return 0

    own_wins = winning_moves(board, player, moves)
    if own_wins:
        return WIN_SCORE + depth

    other = opponent(player)
    enemy_wins = winning_moves(board, other, moves)
    if len(enemy_wins) >= 2:
        return -WIN_SCORE + depth
    if enemy_wins:
        moves = enemy_wins
    else:
        own_strong = strong_moves(board, player, moves)
        if own_strong:
            moves = own_strong
        else:
            enemy_strong = strong_moves(board, other, moves)
            if enemy_strong:
                moves = enemy_strong

    if depth <= 0:
        return evaluate(board, player)

    moves = sorted(
        moves,
        key=lambda move: move_score(board, move[0], move[1], player),
        reverse=True,
    )[:10]

    best = -WIN_SCORE * 2
    first = True
    for r, c in moves:
        board[r][c] = player
        child_hash = board_hash ^ ZOBRIST[(r, c, player)]
        try:
            if is_winner(board, r, c, player):
                value = WIN_SCORE + depth
            else:
                if first:
                    value = -negamax(
                        board, other, depth - 1, -beta, -alpha,
                        deadline, tt, child_hash
                    )
                else:
                    value = -negamax(
                        board, other, depth - 1, -alpha - 1, -alpha,
                        deadline, tt, child_hash
                    )
                    if alpha < value < beta:
                        value = -negamax(
                            board, other, depth - 1, -beta, -alpha,
                            deadline, tt, child_hash
                        )
        finally:
            board[r][c] = EMPTY

        if value > best:
            best = value
        if value > alpha:
            alpha = value
        if alpha >= beta:
            break
        first = False
    if best <= alpha_start:
        tt[key] = (best, "upper")
    elif best >= beta:
        tt[key] = (best, "lower")
    else:
        tt[key] = (best, "exact")
    return best


def get_move(board, player):
    moves = candidates(board)
    if not moves:
        return (7, 7)
    if len(moves) == 1:
        return moves[0]

    wins = winning_moves(board, player, moves)
    if wins:
        return wins[0]

    other = opponent(player)
    enemy_wins = winning_moves(board, other, moves)
    if enemy_wins:
        return enemy_wins[0]

    strong = strong_moves(board, player, moves)
    if strong:
        return strong[0]

    enemy_strong = strong_moves(board, other, moves)
    if enemy_strong:
        return enemy_strong[0]

    ordered = sorted(
        moves,
        key=lambda move: move_score(board, move[0], move[1], player),
        reverse=True,
    )[:14]

    best_move = ordered[0]
    deadline = time.perf_counter() + 0.82
    base_hash = board_hash(board)
    tt = {}

    for depth in range(2, 7):
        current_best = None
        current_score = -WIN_SCORE * 2
        alpha = -WIN_SCORE * 2
        beta = WIN_SCORE * 2

        try:
            for r, c in ordered:
                board[r][c] = player
                try:
                    if is_winner(board, r, c, player):
                        value = WIN_SCORE + depth
                    else:
                        value = -negamax(
                            board,
                            other,
                            depth - 1,
                            -beta,
                            -alpha,
                            deadline,
                            tt,
                            base_hash ^ ZOBRIST[(r, c, player)],
                        )
                finally:
                    board[r][c] = EMPTY

                if value > current_score:
                    current_score = value
                    current_best = (r, c)
                if value > alpha:
                    alpha = value
        except TimeoutError:
            break
        except Exception:
            break

        if current_best is not None:
            best_move = current_best
            ordered.remove(best_move)
            ordered.insert(0, best_move)
        if current_score >= WIN_SCORE:
            break

    if board[best_move[0]][best_move[1]] != EMPTY:
        for r, c in ordered:
            if board[r][c] == EMPTY:
                return (r, c)
        return moves[0]
    return best_move


def swap2_propose(board):
    return [(7, 7, "X"), (7, 6, "X"), (8, 7, "O")]


def swap2_respond(board):
    x_count = sum(cell == "X" for row in board for cell in row)
    o_count = sum(cell == "O" for row in board for cell in row)
    return {"action": "TAKE_O"} if x_count >= o_count else {"action": "TAKE_X"}


def swap2_final_choice(board):
    x_count = sum(cell == "X" for row in board for cell in row)
    o_count = sum(cell == "O" for row in board for cell in row)
    return "O" if o_count >= x_count else "X"
#