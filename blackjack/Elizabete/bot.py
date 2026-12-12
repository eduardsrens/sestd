"""Blackjack bots ar kurpes sastava EV lemumiem un Hi-Lo likmju strategiju."""

BOT_NAME = "Elizabete"

_MIN_BET = 10
_MAX_BET = 200
_VALUES = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
_BUST = 5
_BLACKJACK = 6
_HILO = {
    2: 1, 3: 1, 4: 1, 5: 1, 6: 1,
    7: 0, 8: 0, 9: 0,
    10: -1, 11: -1,
}
_deck_count = 4
_round_bet = _MIN_BET
_cash_after_bet = 0


def _value(card):
    rank = str(card)[:-1]
    if rank == "A":
        return 11
    if rank in ("T", "J", "Q", "K"):
        return 10
    return int(rank)


def _hand_state(hand):
    low = 0
    ace = False
    for card in hand:
        value = _value(card)
        if value == 11:
            low += 1
            ace = True
        else:
            low += value
    return low, ace


def _total(low, ace):
    return low + 10 if ace and low + 10 <= 21 else low


def _remaining_counts(history):
    seen = [0] * 12
    for card in history:
        try:
            seen[_value(card)] += 1
        except (TypeError, ValueError):
            continue

    decks = max(1, _deck_count)
    while True:
        counts = [0] * 12
        valid = True
        for value in _VALUES:
            counts[value] = (16 if value == 10 else 4) * decks - seen[value]
            if counts[value] < 0:
                valid = False
        if valid:
            break
        decks += 1

    return tuple(counts)


def _probabilities(history):
    counts = _remaining_counts(history)
    total = sum(counts)
    if total == 0:
        return [0.0] * 12
    return [count / total for count in counts]


def _dealer_distribution(upcard, probabilities):
    memo = {}

    def finish(low, ace):
        total = _total(low, ace)
        if total > 21:
            result = [0.0] * 7
            result[_BUST] = 1.0
            return result
        if total >= 17:
            result = [0.0] * 7
            result[total - 17] = 1.0
            return result
        key = (low, ace)
        if key in memo:
            return memo[key]
        result = [0.0] * 7
        for value in _VALUES:
            probability = probabilities[value]
            if probability:
                sub = finish(low + (1 if value == 11 else value), ace or value == 11)
                for index in range(7):
                    result[index] += probability * sub[index]
        memo[key] = result
        return result

    up_low = 1 if upcard == 11 else upcard
    up_ace = upcard == 11
    result = [0.0] * 7
    for value in _VALUES:
        probability = probabilities[value]
        if not probability:
            continue
        low = up_low + (1 if value == 11 else value)
        ace = up_ace or value == 11
        if _total(low, ace) == 21:
            result[_BLACKJACK] += probability
        else:
            sub = finish(low, ace)
            for index in range(7):
                result[index] += probability * sub[index]
    return result


class _HandEV:
    def __init__(self, dealer, probabilities):
        self.probabilities = probabilities
        self.stand_values = {}
        for total in range(2, 22):
            win = dealer[_BUST]
            lose = dealer[_BLACKJACK]
            for index in range(5):
                dealer_total = 17 + index
                if total > dealer_total:
                    win += dealer[index]
                elif total < dealer_total:
                    lose += dealer[index]
            self.stand_values[total] = win - lose
        self._best_cache = {}
        self._hit_cache = {}
        self._double_cache = {}

    def stand(self, low, ace):
        total = _total(low, ace)
        return -1.0 if total > 21 else self.stand_values[total]

    def best(self, low, ace):
        key = (low, ace)
        if key in self._best_cache:
            return self._best_cache[key]
        total = _total(low, ace)
        if total > 21:
            result = -1.0
        elif total == 21:
            result = self.stand_values[21]
        else:
            result = max(self.stand_values[total], self.hit(low, ace))
        self._best_cache[key] = result
        return result

    def hit(self, low, ace):
        key = (low, ace)
        if key in self._hit_cache:
            return self._hit_cache[key]
        result = 0.0
        for value in _VALUES:
            probability = self.probabilities[value]
            if probability:
                new_low = low + (1 if value == 11 else value)
                new_ace = ace or value == 11
                result += probability * (-1.0 if new_low > 21 else self.best(new_low, new_ace))
        self._hit_cache[key] = result
        return result

    def double(self, low, ace):
        key = (low, ace)
        if key not in self._double_cache:
            result = 0.0
            for value in _VALUES:
                probability = self.probabilities[value]
                if probability:
                    new_low = low + (1 if value == 11 else value)
                    result += probability * self.stand(new_low, ace or value == 11)
            self._double_cache[key] = 2.0 * result
        return self._double_cache[key]

    def split(self, value, can_double):
        low_start = 1 if value == 11 else value
        ace_start = value == 11
        expected = 0.0
        for draw in _VALUES:
            probability = self.probabilities[draw]
            if not probability:
                continue
            low = low_start + (1 if draw == 11 else draw)
            ace = ace_start or draw == 11
            if value == 11:
                hand_ev = self.stand(low, ace)
            else:
                hand_ev = self.best(low, ace)
                if can_double:
                    hand_ev = max(hand_ev, self.double(low, ace))
            expected += probability * hand_ev
        return 2.0 * expected


def _exact_dealer_distribution(upcard, counts, cache):
    start_key = ("start", upcard, counts)
    if start_key in cache:
        return cache[start_key]

    def finish(low, ace, remaining):
        total = _total(low, ace)
        if total > 21:
            result = [0.0] * 7
            result[_BUST] = 1.0
            return result
        if total >= 17 or sum(remaining) == 0:
            result = [0.0] * 7
            result[min(total - 17, _BUST)] = 1.0
            return result

        key = (upcard, low, ace, remaining)
        if key in cache:
            return cache[key]
        result = [0.0] * 7
        left = sum(remaining)
        for value in _VALUES:
            count = remaining[value]
            if not count:
                continue
            next_remaining = list(remaining)
            next_remaining[value] -= 1
            sub = finish(
                low + (1 if value == 11 else value),
                ace or value == 11,
                tuple(next_remaining),
            )
            probability = count / left
            for index in range(7):
                result[index] += probability * sub[index]
        cache[key] = result
        return result

    up_low = 1 if upcard == 11 else upcard
    up_ace = upcard == 11
    result = [0.0] * 7
    left = sum(counts)
    if left == 0:
        return finish(up_low, up_ace, counts)
    for value in _VALUES:
        count = counts[value]
        if not count:
            continue
        remaining = list(counts)
        remaining[value] -= 1
        low = up_low + (1 if value == 11 else value)
        ace = up_ace or value == 11
        if _total(low, ace) == 21:
            result[_BLACKJACK] += count / left
        else:
            sub = finish(low, ace, tuple(remaining))
            probability = count / left
            for index in range(7):
                result[index] += probability * sub[index]
    cache[start_key] = result
    return result


class _ExactHandEV:
    def __init__(self, dealer_upcard):
        self.dealer_upcard = dealer_upcard
        self.dealer_cache = {}
        self.tables_cache = {}

    def _tables(self, counts):
        if counts not in self.tables_cache:
            total = sum(counts)
            probabilities = [count / total for count in counts] if total else [0.0] * 12
            dealer = _exact_dealer_distribution(self.dealer_upcard, counts, self.dealer_cache)
            self.tables_cache[counts] = _HandEV(dealer, probabilities)
        return self.tables_cache[counts]

    def stand(self, low, ace, counts):
        return self._tables(counts).stand(low, ace)

    def best(self, low, ace, counts):
        return self._tables(counts).best(low, ace)

    def hit(self, low, ace, counts):
        left = sum(counts)
        if left == 0:
            return self.stand(low, ace, counts)
        result = 0.0
        for value in _VALUES:
            count = counts[value]
            if not count:
                continue
            remaining = list(counts)
            remaining[value] -= 1
            next_low = low + (1 if value == 11 else value)
            next_ace = ace or value == 11
            outcome = -1.0 if next_low > 21 else self.best(next_low, next_ace, tuple(remaining))
            result += count / left * outcome
        return result

    def double(self, low, ace, counts):
        left = sum(counts)
        if left == 0:
            return 2.0 * self.stand(low, ace, counts)
        result = 0.0
        for value in _VALUES:
            count = counts[value]
            if not count:
                continue
            remaining = list(counts)
            remaining[value] -= 1
            next_low = low + (1 if value == 11 else value)
            result += count / left * 2.0 * self.stand(
                next_low, ace or value == 11, tuple(remaining)
            )
        return result

    def split(self, value, counts, double_slots):
        left = sum(counts)
        if left == 0:
            low = 1 if value == 11 else value
            return 2.0 * self.stand(low * 2, value == 11, counts)

        expected_hand = 0.0
        expected_double_gain = 0.0
        low_start = 1 if value == 11 else value
        ace_start = value == 11
        for draw in _VALUES:
            count = counts[draw]
            if not count:
                continue
            remaining = list(counts)
            remaining[draw] -= 1
            remaining = tuple(remaining)
            low = low_start + (1 if draw == 11 else draw)
            ace = ace_start or draw == 11
            probability = count / left
            if value == 11:
                hand_ev = self.stand(low, ace, remaining)
            else:
                tables = self._tables(remaining)
                hand_ev = tables.best(low, ace)
                expected_double_gain += probability * max(
                    0.0, tables.double(low, ace) - hand_ev
                )
            expected_hand += probability * hand_ev
        return 2.0 * expected_hand + min(2, double_slots) * expected_double_gain


def _action_values(hand, dealer_upcard, history, can_double, can_split):
    counts = _remaining_counts(history)
    evaluator = _ExactHandEV(dealer_upcard)
    low, ace = _hand_state(hand)
    actions = {"STAND": evaluator.stand(low, ace, counts)}
    if _total(low, ace) < 21:
        actions["HIT"] = evaluator.hit(low, ace, counts)
    if can_double and len(hand) == 2:
        actions["DOUBLE"] = evaluator.double(low, ace, counts)
    if can_split and len(hand) == 2 and _value(hand[0]) == _value(hand[1]):
        available_after_split = max(0, _cash_after_bet - _round_bet)
        double_slots = available_after_split // _round_bet if can_double else 0
        actions["SPLIT"] = evaluator.split(_value(hand[0]), counts, double_slots)
    return actions


def _round_edge(probabilities):
    expected = 0.0
    for upcard in _VALUES:
        up_probability = probabilities[upcard]
        if not up_probability:
            continue
        dealer = _dealer_distribution(upcard, probabilities)
        evaluator = _HandEV(dealer, probabilities)
        split_values = {}
        expected_for_upcard = 0.0
        for index, first in enumerate(_VALUES):
            first_probability = probabilities[first]
            if not first_probability:
                continue
            for second in _VALUES[index:]:
                second_probability = probabilities[second]
                if not second_probability:
                    continue
                deal_probability = first_probability * second_probability
                if first != second:
                    deal_probability *= 2
                if (first == 11 and second == 10) or (first == 10 and second == 11):
                    hand_edge = 1.5 * (1.0 - dealer[_BLACKJACK])
                else:
                    low = (1 if first == 11 else first) + (1 if second == 11 else second)
                    ace = first == 11 or second == 11
                    hand_edge = max(evaluator.best(low, ace), evaluator.double(low, ace))
                    if first == second:
                        if first not in split_values:
                            split_values[first] = evaluator.split(first, True)
                        hand_edge = max(hand_edge, split_values[first])
                expected_for_upcard += deal_probability * hand_edge
        expected += up_probability * expected_for_upcard
    return expected


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    global _cash_after_bet, _deck_count, _round_bet
    try:
        deck_count = round((len(history) + float(decks_remaining) * 52) / 52)
        if deck_count >= 1:
            _deck_count = deck_count
        edge = _round_edge(_probabilities(history))
        bet = 200 if edge > -0.005 else 10
    except (TypeError, ValueError):
        bet = 10
    bet = int(max(_MIN_BET, min(_MAX_BET, int(bankroll), bet)))
    _round_bet = bet
    _cash_after_bet = max(0, int(bankroll) - bet)
    return bet


def decide_action(
    hand: list[str],
    dealer_upcard: str,
    history: list[str],
    can_double: bool,
    can_split: bool,
) -> str:
    try:
        actions = _action_values(
            hand, _value(dealer_upcard), history, can_double, can_split
        )
        best_action = "STAND"
        best_ev = actions[best_action]
        for action in ("HIT", "DOUBLE", "SPLIT"):
            if action in actions and actions[action] > best_ev + 1e-12:
                best_action = action
                best_ev = actions[action]
        return best_action
    except (IndexError, TypeError, ValueError, ZeroDivisionError):
        return "STAND"
