"""Nesteruks: freestyle Gomoku on a 15 x 15 board."""

from functools import lru_cache
from time import perf_counter

BOT_NAME = "Nesteruks"
SIZE = 15
EMPTY = "_"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
TIME_LIMIT = 0.78
WIN = 1_000_000

# Each square is a bit. The empty 16th column prevents wraparound when
# shifting a whole board horizontally, vertically or diagonally.
STRIDE = SIZE + 1
STEPS = (1, STRIDE, STRIDE - 1, STRIDE + 1)
BOARD = sum(((1 << SIZE) - 1) << (r * STRIDE) for r in range(SIZE))
CENTER = 1 << (7 * STRIDE + 7)
count = getattr(int, "bit_count", lambda n: bin(n).count("1"))


def winning_line(board, move):
    r, c = move
    player = board[r][c]
    if player == EMPTY:
        return None
    for dr, dc in DIRECTIONS:
        line = [move]
        for sign in (-1, 1):
            y, x = r + sign * dr, c + sign * dc
            while 0 <= y < SIZE and 0 <= x < SIZE and board[y][x] == player:
                line.append((y, x))
                y += sign * dr
                x += sign * dc
        if len(line) >= 5:
            return line
    return None


def _bits(mask):
    while mask:
        move = mask & -mask
        yield move
        mask ^= move


def _near(stones):
    row = stones | (stones << 1) | (stones >> 1)
    return (row | (row << STRIDE) | (row >> STRIDE)) & BOARD


@lru_cache(maxsize=256)
def _neighborhood(move):
    near = _near(move)
    r, c = divmod(move.bit_length() - 1, STRIDE)
    return near, _near(near), 14 - abs(r - 7) - abs(c - 7)


@lru_cache(maxsize=32768)
def _patterns(stones, free):
    """Return move masks for wins, forks, fours, open threes and buildup.

    Count stones in all overlapping windows at once. Bit i in a window
    mask describes the line starting at square i, in the current direction.
    """
    wins = forks = fours = threes = doubles = pairs = crosses = 0
    for step in STEPS:
        a = stones
        b = a >> step
        c = b >> step
        d = c >> step
        e = d >> step
        # The two halves of a four-cell window can each hold 0, 1 or 2.
        ab, cd = a & b, c & d
        one, two = a ^ b, c ^ d
        four = ab & cd
        three = (ab & two) | (cd & one)
        pair = (one & two) | (ab & ~(c | d)) | (cd & ~(a | b))

        possible = stones | free
        adjacent = possible & (possible >> step)
        valid = adjacent & (adjacent >> (2 * step))
        five = valid & (possible >> (4 * step))
        finish = (four | (three & e)) & five
        force = ((three & ~e) | (pair & e)) & five
        # Open-ended windows allow the next threat to win at either end.
        ends = valid & (free << step) & (free >> (4 * step))
        open_pair = pair & ends

        if finish:
            span = finish | (finish << step)
            wins |= (span | (span << (2 * step)) | (finish << (4 * step))) & free
        if force:
            span = force | (force << step)
            moves = (span | (span << (2 * step)) | (force << (4 * step))) & free
            forks |= fours & moves
            fours |= moves
            if force & (force - 1):
                # Each window has two holes. A square that is the left
                # hole in one and the right in another has two winning
                # continuations, even in broken lines such as X_X_X_X.
                left, right = force, force << (4 * step)
                for _ in range(3):
                    left = (left & free) | ((left & stones) << step)
                    right = (right & free) | ((right & stones) >> step)
                forks |= left & right
        if open_pair:
            span = open_pair | (open_pair << step)
            moves = (span | (span << (2 * step))) & free
            doubles |= threes & moves
            threes |= moves

        # Less urgent threats, including broken and blocked pairs.
        single = (one & ~(c | d)) | (two & ~(a | b))
        build = ((pair & ~e) | (single & e)) & five
        span = build | (build << step)
        moves = (span | (span << (2 * step)) | (build << (4 * step))) & free
        crosses |= pairs & moves
        pairs |= moves
    return wins, forks, fours, threes, doubles, pairs, crosses


def _opening(us, them):
    """Opening principles for the first two turns, in any orientation."""
    if not us and not them:
        return CENTER
    if not us and count(them) == 1:
        if not (_near(them) & CENTER):
            return CENTER
        # A diagonal reply leaves more central lines available.
        diagonals = (them << 15) | (them << 17) | (them >> 15) | (them >> 17)
        return max(_bits(diagonals & BOARD), key=lambda m: _neighborhood(m)[2])
    if count(us) == 1 and them & CENTER and count(them) == 2:
        # Against a spaced pair with our stone diagonally adjacent to
        # both, make a parallel pair on the central row or column.
        other = them ^ CENTER
        if us & _near(CENTER) & _near(other):
            for step in (1, STRIDE):
                if other == CENTER << (2 * step):
                    return (us >> step) & BOARD & ~them
                if other == CENTER >> (2 * step):
                    return (us << step) & BOARD & ~them
    return 0


def _value(patterns):
    _, _, fours, threes, doubles, pairs, crosses = patterns
    return (20 * count(fours) + 42 * count(threes) + 350 * count(doubles)
            + 280 * count(fours & threes) + 5 * count(pairs) + 18 * count(crosses)
            + 42 * count(threes & crosses))


def _rank(move, us, them, attack, defense):
    close, area, center = _neighborhood(move)
    _, _, fours, threes, doubles, pairs, crosses = attack
    _, danger, blocks, stops, traps, gaps, cuts = defense
    score = center + 9 * count(us & close) + 6 * count(them & close)
    score += 3 * count(us & area) + count(them & area)
    if move & (fours & threes):
        score += 7000
    if move & (blocks & stops):
        score += 5000
    if move & doubles:
        score += 6000
    if move & traps:
        score += 4500
    if move & danger:
        score += 2500
    if move & threes:
        score += 500
    if move & stops:
        score += 390
    if move & fours:
        score += 300
    if move & blocks:
        score += 180
    if move & crosses:
        score += 140
    if move & cuts:
        score += 110
    if move & pairs:
        score += 45
    if move & gaps:
        score += 32
    return score


class _Search:
    def __init__(self, deadline):
        self.deadline = deadline
        self.table = {}
        self.nodes = 0
        self.failed = {}

    def force_win(self, us, them, depth, cutoff):
        """Prove a win by successive threats. Check every possible defense."""
        if perf_counter() >= cutoff:
            raise TimeoutError
        key = us, them
        if self.failed.get(key, -1) >= depth:
            return 0
        free = BOARD ^ (us | them)
        attack = _patterns(us, free)
        wins, forks, fours, threes, doubles, _, _ = attack
        if wins:
            return wins & -wins
        defense = _patterns(them, free)
        losses, danger, blocks, _, _, _, _ = defense
        if losses & (losses - 1):
            return 0
        if not losses:
            if forks:
                return forks & -forks
            if doubles and not (blocks or danger):
                return doubles & -doubles
        if not depth:
            return 0
        choices = fours | threes
        if losses:
            choices &= losses
        elif danger:
            choices &= blocks | fours
        for move in sorted(_bits(choices), key=lambda m: _rank(m, us, them, attack, defense),
                           reverse=True):
            after = free ^ move
            threats = _patterns(us | move, after)
            replies = threats[0]
            if not replies:
                # Only a four or a direct defense can stop an open three.
                counters = _patterns(them, after)
                if counters[1] or not threats[1]:
                    continue
                replies = threats[2] | counters[2]
            elif replies & (replies - 1):
                return move
            if all(self.force_win(us | move, them | reply, depth - 1, cutoff)
                   for reply in _bits(replies)):
                return move
        self.failed[key] = depth
        return 0

    def search(self, us, them, depth, alpha, beta, ply):
        """Negamax with alpha-beta bounds, ordered moves and forced replies."""
        self.nodes += 1
        if self.nodes % 32 == 0 and perf_counter() >= self.deadline:
            raise TimeoutError

        key = us, them
        entry = self.table.get(key)
        preferred = 0
        if entry:
            level, score, bound, preferred = entry
            if level >= depth and (bound == 0 or (bound > 0 and score >= beta)
                                   or (bound < 0 and score <= alpha)):
                return score, preferred

        free = BOARD ^ (us | them)
        if not free:
            return 0, 0
        attack = _patterns(us, free)
        wins, forks, fours, threes, doubles, pairs, _ = attack
        if wins:
            return WIN - ply, wins & -wins
        defense = _patterns(them, free)
        losses, danger, blocks, _, _, gaps, _ = defense
        if losses:
            forced = losses & -losses
            if losses != forced:
                return -WIN + ply + 1, forced
            # A compulsory block is not a decision. Keep the search depth.
            value, _ = self.search(them, us | forced, depth, -beta, -alpha, ply + 1)
            return -value, forced
        if forks:
            return WIN - ply - 2, forks & -forks

        if danger:
            # Stop the fork, remove one of its winning ends, or counterattack.
            candidates = blocks | fours
        elif depth <= 0:
            # An uncontested double three leads to two open fours.
            if doubles and not blocks:
                return WIN - ply - 4, doubles & -doubles
            # A four followed by a second threat is often decisive even
            # when the initial four alone looks harmless.
            if fours & threes:
                for move in _bits(fours & threes):
                    reply = _patterns(us | move, free ^ move)[0]
                    remaining = free ^ move ^ reply
                    if (_patterns(us | move, remaining)[1]
                            and not _patterns(them | reply, remaining)[0]):
                        return WIN - ply - 4, move
            return _value(attack) * 6 // 5 - _value(defense), 0
        else:
            candidates = (_near(us | them) & free) | pairs | gaps

        moves = sorted(_bits(candidates),
                       key=lambda m: _rank(m, us, them, attack, defense), reverse=True)
        if preferred in moves:
            moves.remove(preferred)
            moves.insert(0, preferred)
        if not danger:
            moves = moves[:18 if not ply else 10]
        best = -2 * WIN
        original_alpha = alpha
        best_move = 0
        for index, move in enumerate(moves):
            # Extend forcing lines at the horizon, but limit quiet branches.
            level = max(0, depth - 1)
            if index == 0:
                value = -self.search(them, us | move, level, -beta, -alpha, ply + 1)[0]
            else:
                reduce = index >= 4 and level >= 2 and not danger and not (move & threes)
                value = -self.search(them, us | move, level - reduce,
                                     -alpha - 1, -alpha, ply + 1)[0]
                if value > alpha and (reduce or value < beta):
                    value = -self.search(them, us | move, level, -beta, -alpha, ply + 1)[0]
            if value > best:
                best, best_move = value, move
            alpha = max(alpha, best)
            if alpha >= beta or best >= WIN - ply - 4:
                break
        bound = -1 if best <= original_alpha else (1 if best >= beta else 0)
        self.table[key] = depth, best, bound, best_move
        return best, best_move

    def choose(self, us, them):
        opening = _opening(us, them)
        if opening:
            return opening
        free = BOARD ^ (us | them)
        if not free:
            raise ValueError("No legal move on a full board")
        attack, defense = _patterns(us, free), _patterns(them, free)
        for mask in (attack[0], defense[0], attack[1]):
            if mask:
                return mask & -mask

        if attack[2] or attack[3]:
            cutoff = min(self.deadline, perf_counter() + 0.12)
            try:
                for length in (3, 5, 8, 12):
                    solution = self.force_win(us, them, length, cutoff)
                    if solution:
                        return solution
            except TimeoutError:
                pass

        # Always have a legal answer, even if a deep iteration runs out of time.
        pool = defense[2] if defense[1] else (_near(us | them) & free)
        best = max(_bits(pool), key=lambda m: _rank(m, us, them, attack, defense))
        for depth in range(1, 21):
            try:
                score, move = self.search(us, them, depth, -2 * WIN, 2 * WIN, 0)
            except TimeoutError:
                break
            best = move
            if abs(score) >= WIN - 225 or perf_counter() >= self.deadline:
                break
        return best


def get_move(board, player):
    """Choose a legal move without changing the tournament's board."""
    search = _Search(perf_counter() + TIME_LIMIT)
    us = them = 0
    for r, row in enumerate(board):
        for c, stone in enumerate(row):
            if stone == player:
                us |= 1 << (r * STRIDE + c)
            elif stone != EMPTY:
                them |= 1 << (r * STRIDE + c)
    move = search.choose(us, them)
    return divmod(move.bit_length() - 1, STRIDE)
