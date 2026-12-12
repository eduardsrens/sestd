"""Blackjack bot using shoe composition to estimate action values."""

from functools import lru_cache

BOT_NAME = "AnastasijaPlotnikova"

_MIN_BET = 10
_MAX_BET = 200
_DECKS = 4
_HI_LO = {
    2: 1, 3: 1, 4: 1, 5: 1, 6: 1,
    7: 0, 8: 0, 9: 0,
    10: -1, 11: -1,
}
_ROUND_BANKROLL = 0
_ROUND_BET = _MIN_BET


def _card_value(card: str) -> int:
    rank = card[:-1].upper()
    if rank == "A":
        return 11
    if rank in ("T", "J", "Q", "K"):
        return 10
    return int(rank)


def _hand_state(hand: list[str]) -> tuple[int, bool]:
    low = 0
    has_ace = False
    for card in hand:
        value = _card_value(card)
        if value == 11:
            low += 1
            has_ace = True
        else:
            low += value
    return low, has_ace


def _total(low: int, has_ace: bool) -> int:
    return low + 10 if has_ace and low <= 11 else low


def _shoe_probabilities(history: list[str]) -> tuple[float, ...]:
    seen = [0] * 12
    for card in history:
        seen[_card_value(card)] += 1

    decks = max(1, _DECKS)
    while any(seen[value] > (16 if value == 10 else 4) * decks
              for value in range(2, 12)):
        decks += 1

    counts = [0] * 12
    for value in range(2, 12):
        copies = 16 if value == 10 else 4
        counts[value] = max(0, decks * copies - seen[value])
    remaining = sum(counts)
    if not remaining:
        return tuple([0.0, 0.0] + [1.0 / 10] * 10)
    return tuple(count / remaining for count in counts)


class _ExpectedValue:
    """Estimate returns with fixed draw probabilities from the current shoe."""

    def __init__(self, probabilities: tuple[float, ...], upcard: int):
        self.probabilities = probabilities
        self.dealer = self._dealer_distribution(upcard)
        self._best_cache: dict[tuple[int, bool], float] = {}

    def _dealer_distribution(self, upcard: int) -> tuple[float, ...]:
        # Totals 17-21, bust, and natural blackjack.
        outcomes = [0.0] * 7

        @lru_cache(maxsize=None)
        def finish(low: int, has_ace: bool) -> tuple[float, ...]:
            total = _total(low, has_ace)
            if total > 21:
                return (0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)
            if total >= 17:
                result = [0.0] * 7
                result[total - 17] = 1.0
                return tuple(result)

            result = [0.0] * 7
            for value in range(2, 12):
                probability = self.probabilities[value]
                if probability:
                    card_low = 1 if value == 11 else value
                    next_result = finish(low + card_low, has_ace or value == 11)
                    for index, chance in enumerate(next_result):
                        result[index] += probability * chance
            return tuple(result)

        up_low = 1 if upcard == 11 else upcard
        up_ace = upcard == 11
        for hole in range(2, 12):
            probability = self.probabilities[hole]
            if not probability:
                continue
            hole_low = 1 if hole == 11 else hole
            low = up_low + hole_low
            has_ace = up_ace or hole == 11
            if _total(low, has_ace) == 21:
                outcomes[6] += probability
            else:
                result = finish(low, has_ace)
                for index, chance in enumerate(result):
                    outcomes[index] += probability * chance
        return tuple(outcomes)

    def stand(self, low: int, has_ace: bool) -> float:
        total = _total(low, has_ace)
        if total > 21:
            return -1.0

        win = self.dealer[5]
        lose = self.dealer[6]
        for index in range(5):
            dealer_total = index + 17
            if total > dealer_total:
                win += self.dealer[index]
            elif total < dealer_total:
                lose += self.dealer[index]
        return win - lose

    def best(self, low: int, has_ace: bool) -> float:
        key = (low, has_ace)
        if key in self._best_cache:
            return self._best_cache[key]

        total = _total(low, has_ace)
        stand_value = self.stand(low, has_ace)
        if total >= 21:
            return stand_value

        hit_value = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if probability:
                card_low = 1 if value == 11 else value
                next_low = low + card_low
                next_ace = has_ace or value == 11
                next_total = _total(next_low, next_ace)
                hit_value += probability * (
                    -1.0 if next_total > 21 else self.best(next_low, next_ace)
                )
        result = max(stand_value, hit_value)
        self._best_cache[key] = result
        return result

    def hit(self, low: int, has_ace: bool) -> float:
        expected = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if probability:
                card_low = 1 if value == 11 else value
                next_low = low + card_low
                next_ace = has_ace or value == 11
                next_total = _total(next_low, next_ace)
                expected += probability * (
                    -1.0 if next_total > 21 else self.best(next_low, next_ace)
                )
        return expected

    def double(self, low: int, has_ace: bool) -> float:
        expected = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if probability:
                card_low = 1 if value == 11 else value
                expected += probability * self.stand(
                    low + card_low, has_ace or value == 11
                )
        return 2.0 * expected

    def split(self, pair_value: int) -> float:
        pair_low = 1 if pair_value == 11 else pair_value
        pair_ace = pair_value == 11
        expected = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if not probability:
                continue
            card_low = 1 if value == 11 else value
            low = pair_low + card_low
            has_ace = pair_ace or value == 11
            if pair_ace:
                hand_value = self.stand(low, has_ace)
            else:
                hand_value = self.best(low, has_ace)
                if self.can_double_after_split:
                    hand_value = max(hand_value, self.double(low, has_ace))
            expected += probability * hand_value
        return 2.0 * expected

    @property
    def can_double_after_split(self) -> bool:
        return _ROUND_BANKROLL >= 2 * _ROUND_BET


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    """Raise the wager when the Hi-Lo true count favors the player."""
    global _DECKS, _ROUND_BANKROLL, _ROUND_BET

    remaining_decks = max(0.25, float(decks_remaining))
    estimated_decks = round((len(history) + remaining_decks * 52) / 52)
    _DECKS = max(1, int(estimated_decks))
    running_count = sum(_HI_LO.get(_card_value(card), 0) for card in history)
    true_count = running_count / remaining_decks

    units = 1 + max(0, min(7, int(true_count)))
    bet = min(_MAX_BET, _MIN_BET * units, max(_MIN_BET, int(bankroll)))
    _ROUND_BET = bet
    _ROUND_BANKROLL = max(0, int(bankroll) - bet)
    return bet


def decide_action(
    hand: list[str],
    dealer_upcard: str,
    history: list[str],
    can_double: bool,
    can_split: bool,
) -> str:
    """Choose the legal action with the highest estimated chip return."""
    if not hand:
        return "STAND"

    probabilities = _shoe_probabilities(history)
    values = _ExpectedValue(probabilities, _card_value(dealer_upcard))
    low, has_ace = _hand_state(hand)
    total = _total(low, has_ace)
    if total >= 21:
        return "STAND"

    actions = {
        "STAND": values.stand(low, has_ace),
        "HIT": values.hit(low, has_ace),
    }
    if can_double:
        actions["DOUBLE"] = values.double(low, has_ace)
    if can_split and len(hand) == 2:
        actions["SPLIT"] = values.split(_card_value(hand[0]))
    return max(actions, key=actions.__getitem__)
