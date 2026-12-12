import time

BOT_NAME = "Odrija " 

N = 15
EMPTY = "_"
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
WIN_SCORE = 100000000
TIME_LIMIT = 0.80


def opponent(player):
    return "O" if player == "X" else "X"


def in_bounds(r, c):
    return 0 <= r < N and 0 <= c < N


def is_winner(board, r, c, player):
    for dr, dc in DIRECTIONS:
        count = 1
        rr, cc = r + dr, c + dc
        while in_bounds(rr, cc) and board[rr][cc] == player:
            count += 1
            rr += dr
            cc += dc
        rr, cc = r - dr, c - dc
        while in_bounds(rr, cc) and board[rr][cc] == player:
            count += 1
            rr -= dr
            cc -= dc
        if count >= 5:
            return True
    return False


def winning_moves(board, player):
    result = []
    for r in range(N):
        for c in range(N):
            if board[r][c] == EMPTY:
                board[r][c] = player
                if is_winner(board, r, c, player):
                    result.append((r, c))
                board[r][c] = EMPTY
    return result


def candidate_moves(board, radius=2):
    found_piece = False
    candidates = set()
    for r in range(N):
        for c in range(N):
            if board[r][c] != EMPTY:
                found_piece = True
                for rr in range(max(0, r - radius), min(N, r + radius + 1)):
                    for cc in range(max(0, c - radius), min(N, c + radius + 1)):
                        if board[rr][cc] == EMPTY:
                            candidates.add((rr, cc))
    if not found_piece:
        return [(7, 7)]
    return list(candidates)


def line_pattern_score(board, r, c, player):
    score = 0
    for dr, dc in DIRECTIONS:
        left = []
        right = []
        for step in range(1, 5):
            rr, cc = r - dr * step, c - dc * step
            if not in_bounds(rr, cc):
                left.append("#")
            else:
                left.append(board[rr][cc])
        for step in range(1, 5):
            rr, cc = r + dr * step, c + dc * step
            if not in_bounds(rr, cc):
                right.append("#")
            else:
                right.append(board[rr][cc])

        backward = 0
        for index in range(4):
            if left[index] == player:
                backward += 1
            else:
                break
        forward = 0
        for index in range(4):
            if right[index] == player:
                forward += 1
            else:
                break

        contiguous = backward + forward + 1
        left_open = backward < 4 and left[backward] == EMPTY
        right_open = forward < 4 and right[forward] == EMPTY
        open_ends = int(left_open) + int(right_open)

        if contiguous >= 5:
            score += 100000
        elif contiguous == 4:
            score += 50000 if open_ends == 2 else 7000
        elif contiguous == 3:
            score += 6000 if open_ends == 2 else 500
        elif contiguous == 2:
            score += 180 if open_ends == 2 else 25
        elif contiguous == 1:
            score += 8
    return score


def move_heuristic(board, r, c, player):
    other = opponent(player)
    own = line_pattern_score(board, r, c, player)
    enemy = line_pattern_score(board, r, c, other)
    center = 14 - (abs(r - 7) + abs(c - 7))
    return own * 3 + enemy * 4 + center


def evaluate(board, player):
    other = opponent(player)
    total = 0
    for r in range(N):
        for c in range(N):
            if board[r][c] == EMPTY:
                total += move_heuristic(board, r, c, player)
                total -= move_heuristic(board, r, c, other)
    return total


def threat_moves(board, player):
    wins = []
    fours = set()
    threes = set()

    for r in range(N):
        for c in range(N):
            if board[r][c] != EMPTY:
                continue
            board[r][c] = player
            if is_winner(board, r, c, player):
                wins.append((r, c))

            four_count = 0
            three_count = 0
            for dr, dc in DIRECTIONS:
                own = 1
                open_ends = 0
                for step in (1, -1):
                    rr, cc = r + dr * step, c + dc * step
                    run = 0
                    while in_bounds(rr, cc) and board[rr][cc] == player:
                        run += 1
                        rr += dr * step
                        cc += dc * step
                    own += run
                    if in_bounds(rr, cc) and board[rr][cc] == EMPTY:
                        open_ends += 1
                if own == 4:
                    four_count += 1
                if own == 3 and open_ends >= 1:
                    three_count += 1

            if four_count:
                fours.add((r, c))
            if three_count >= 1:
                threes.add((r, c))
            board[r][c] = EMPTY

    return wins, fours, threes


def negamax(board, player, depth, alpha, beta, deadline):
    if time.perf_counter() >= deadline:
        raise TimeoutError

    other = opponent(player)
    immediate = winning_moves(board, player)
    if immediate:
        return WIN_SCORE + depth

    opponent_wins = winning_moves(board, other)
    if opponent_wins:
        # The search node must account for the forced block.
        if depth <= 1:
            return -WIN_SCORE + depth

    if depth <= 0:
        return evaluate(board, player)

    candidates = candidate_moves(board, 2)
    if not candidates:
        return 0

    ordered = sorted(
        candidates,
        key=lambda move: move_heuristic(board, move[0], move[1], player),
        reverse=True,
    )[:16]

    best = -WIN_SCORE * 2
    for r, c in ordered:
        board[r][c] = player
        if is_winner(board, r, c, player):
            value = WIN_SCORE + depth
        else:
            value = -negamax(board, other, depth - 1, -beta, -alpha, deadline)
        board[r][c] = EMPTY

        if value > best:
            best = value
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break

    return best


def get_move(board, player):
    work_board = [row[:] for row in board]

    occupied = [(r, c) for r in range(N) for c in range(N) if work_board[r][c] != EMPTY]
    if not occupied:
        return (7, 7)

    candidates = candidate_moves(work_board, 2)
    if not candidates:
        for r in range(N):
            for c in range(N):
                if work_board[r][c] == EMPTY:
                    return (r, c)

    own_wins = winning_moves(work_board, player)
    if own_wins:
        return own_wins[0]

    other = opponent(player)
    opponent_wins = winning_moves(work_board, other)
    if opponent_wins:
        forced = sorted(opponent_wins, key=lambda move: move_heuristic(work_board, move[0], move[1], player), reverse=True)
        return forced[0]

    _, own_fours, own_threes = threat_moves(work_board, player)
    opponent_wins, opponent_fours, opponent_threes = threat_moves(work_board, other)

    if own_fours:
        ordered = sorted(own_fours, key=lambda move: move_heuristic(work_board, move[0], move[1], player), reverse=True)
        return ordered[0]

    if opponent_fours:
        ordered = sorted(opponent_fours, key=lambda move: move_heuristic(work_board, move[0], move[1], player), reverse=True)
        return ordered[0]

    if own_threes:
        ordered = sorted(own_threes, key=lambda move: move_heuristic(work_board, move[0], move[1], player), reverse=True)
        return ordered[0]

    ordered = sorted(
        candidates,
        key=lambda move: move_heuristic(work_board, move[0], move[1], player),
        reverse=True,
    )

    best_move = ordered[0]
    fallback = best_move
    deadline = time.perf_counter() + TIME_LIMIT

    try:
        for depth in range(1, 5):
            if time.perf_counter() >= deadline:
                break
            alpha = -WIN_SCORE * 2
            beta = WIN_SCORE * 2
            iteration_move = fallback
            iteration_best = -WIN_SCORE * 2

            for r, c in ordered[:14]:
                if time.perf_counter() >= deadline:
                    raise TimeoutError
                work_board[r][c] = player
                if is_winner(work_board, r, c, player):
                    value = WIN_SCORE + depth
                else:
                    value = -negamax(work_board, other, depth - 1, -beta, -alpha, deadline)
                work_board[r][c] = EMPTY

                if value > iteration_best:
                    iteration_best = value
                    iteration_move = (r, c)
                if iteration_best > alpha:
                    alpha = iteration_best

            best_move = iteration_move
            fallback = best_move
    except TimeoutError:
        pass

    if work_board[best_move[0]][best_move[1]] == EMPTY:
        return best_move

    return fallback
