import time


BOT_NAME = "Anastasija Strategist"
SIZE = 15
EMPTY = "_"
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
WIN_SCORE = 1_000_000


def opponent(player):
    return "O" if player == "X" else "X"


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
    for r in range(SIZE):
        for c in range(SIZE):
            if board[r][c] == EMPTY:
                continue
            if board[r][c] == player:
                score += move_score(board, r, c, player) // 20
            else:
                score -= move_score(board, r, c, other) // 18
    return score


def negamax(board, player, depth, alpha, beta, deadline):
    if time.perf_counter() >= deadline:
        raise TimeoutError
    if depth <= 0:
        return evaluate(board, player)

    moves = candidates(board)
    if not moves:
        return 0

    immediate = winning_move(board, player, moves)
    if immediate is not None:
        return WIN_SCORE + depth

    other = opponent(player)
    blocking = winning_move(board, other, moves)
    if blocking is not None:
        moves = [blocking]

    moves = sorted(
        moves,
        key=lambda move: move_score(board, move[0], move[1], player),
        reverse=True,
    )[:10]

    best = -WIN_SCORE * 2
    for r, c in moves:
        board[r][c] = player
        try:
            if is_winner(board, r, c, player):
                value = WIN_SCORE + depth
            else:
                value = -negamax(board, other, depth - 1, -beta, -alpha, deadline)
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
    moves = candidates(board)
    if not moves:
        return (7, 7)
    if len(moves) == 1:
        return moves[0]

    win = winning_move(board, player, moves)
    if win is not None:
        return win

    other = opponent(player)
    block = winning_move(board, other, moves)
    if block is not None:
        return block

    ordered = sorted(
        moves,
        key=lambda move: move_score(board, move[0], move[1], player),
        reverse=True,
    )[:14]

    best_move = ordered[0]
    deadline = time.perf_counter() + 0.72

    for depth in range(2, 5):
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
