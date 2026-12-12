"""Composition-aware blackjack player for the chip tournament."""

BOT_NAME = "Nesteruks"

_RANK_VALUES = {"A": 1, "T": 10, "J": 10, "Q": 10, "K": 10}
_FULL_DECK = (4, 4, 4, 4, 4, 4, 4, 4, 4, 16)
_VALUES = range(1, 11)
_DEALER_BLACKJACK = 6  # Outcome indices are bust, 17–21, and blackjack.
_FULL_SHOE_EDGE = -0.00682
# Change in expected return per unit change in a rank's share of the shoe.
# Estimated by perturbing each rank around a full shoe in the same play model.
_EDGE_WEIGHTS = (0.3068, -0.1900, -0.2164, -0.2818, -0.3545,
                 -0.2292, -0.1268, 0.0138, 0.0998, 0.2446)
_round_settings = (4, 0)  # Original deck count, extra bets affordable after splitting.


def _card_value(card):
    rank = card[:-1]
    return _RANK_VALUES[rank] if rank in _RANK_VALUES else int(rank)


def _total(low, has_ace):
    return low + 10 if has_ace and low <= 11 else low


def _remaining_counts(history, decks):
    seen = bytes(map(_card_value, history))
    return tuple(
        max(0, decks * copies - seen.count(value))
        for value, copies in enumerate(_FULL_DECK, start=1)
    )


def _weights(counts):
    # Keep draw probabilities fixed within a decision and refresh them on the next call.
    total = sum(counts)
    return tuple((value, count / total) for value, count in zip(_VALUES, counts) if count)


def _dealer_outcomes(upcard, draws):
    """Return probabilities for bust, 17–21, and natural blackjack."""
    outcomes = [0.0] * 7
    pending = [[0.0, 0.0] for _ in range(17)]
    for card, probability in draws:
        low = upcard + card
        has_ace = upcard == 1 or card == 1
        total = _total(low, has_ace)
        if total == 21:
            outcomes[_DEALER_BLACKJACK] += probability
        elif total >= 17:
            outcomes[total - 16] += probability
        else:
            pending[low][has_ace] += probability

    # Every draw increases the sum of card values with all aces counted as 1.
    for low, weights in enumerate(pending):
        for has_ace, weight in enumerate(weights):
            if not weight:
                continue
            for card, probability in draws:
                next_low = low + card
                next_ace = has_ace or card == 1
                total = _total(next_low, next_ace)
                path_weight = weight * probability
                if total > 21:
                    outcomes[0] += path_weight
                elif total >= 17:
                    outcomes[total - 16] += path_weight
                else:
                    pending[next_low][next_ace] += path_weight
    return outcomes


class _PlayValues:
    def __init__(self, dealer, draws):
        self.draws = draws

        # A non-natural total below 17 only beats a dealer bust.
        value = dealer[0] - sum(dealer[1:])
        self.stand = [value] * 17
        for probability in dealer[1:6]:
            self.stand.append(value + probability)
            value += 2 * probability
        self.stand.extend([-1.0] * 10)
        self._hit_values = {}

    def best(self, low, has_ace):
        total = _total(low, has_ace)
        stand = self.stand[total]
        if total >= 21:
            return stand
        return max(stand, self.hit(low, has_ace))

    def hit(self, low, has_ace):
        key = (low, has_ace)
        if key not in self._hit_values:
            self._hit_values[key] = sum(
                probability * self.best(low + card, has_ace or card == 1)
                for card, probability in self.draws
            )
        return self._hit_values[key]

    def double(self, low, has_ace):
        return 2 * sum(
            probability * self.stand[_total(low + card, has_ace or card == 1)]
            for card, probability in self.draws
        )

    def split(self, pair, doubles_left):
        stand = self.stand
        if pair == 1:
            return 2 * sum(probability * stand[_total(pair + card, True)]
                           for card, probability in self.draws)

        base_return = 0.0
        gains = []
        for card, probability in self.draws:
            low = pair + card
            has_ace = card == 1
            base = self.best(low, has_ace)
            base_return += probability * base
            if doubles_left:
                gain = 0.0
                if _total(low, has_ace) < 21:
                    gain = max(0.0, self.double(low, has_ace) - base)
                gains.append((gain, probability))

        if doubles_left == 1:
            # One extra bet can go to the more valuable of the two opportunities.
            accumulated = 0.0
            extra_return = 0.0
            for gain, probability in sorted(gains):
                extra_return += gain * probability * (2 * accumulated + probability)
                accumulated += probability
        else:
            extra_return = 2 * sum(gain * probability for gain, probability in gains)
        return 2 * base_return + extra_return


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    """Risk more in favorable shoes and protect a strong bankroll."""
    global _round_settings

    decks = max(1, round(decks_remaining + len(history) / 52))
    counts = _remaining_counts(history, decks)
    adjustment = sum(count * weight for count, weight in zip(counts, _EDGE_WEIGHTS))
    edge = _FULL_SHOE_EDGE + adjustment / max(1, sum(counts))

    # A small negative edge can justify more variance in a first-place contest.
    # Reduce exposure once the bankroll is well above the default 1,000 chips.
    exposure = max(0.15, min(1.0, (1900 - bankroll) / 700))
    target = 10 + round(exposure * (190 if edge >= -0.004 else 10))
    bet = min(200, max(10, bankroll // 3), target)
    _round_settings = (decks, max(0, bankroll // bet - 2))
    return bet


def decide_action(
    hand: list[str], dealer_upcard: str, history: list[str], can_double: bool, can_split: bool
) -> str:
    """Compare the chip return of all legal actions using the unseen ranks."""
    cards = tuple(map(_card_value, hand))
    low = sum(cards)
    has_ace = 1 in cards
    total = _total(low, has_ace)
    if total >= 21:
        return "STAND"

    decks, doubles_after_split = _round_settings
    counts = _remaining_counts(history, decks)
    draws = _weights(counts if any(counts) else _FULL_DECK)
    dealer = _dealer_outcomes(_card_value(dealer_upcard), draws)
    values = _PlayValues(dealer, draws)

    actions = {"STAND": values.stand[total], "HIT": values.hit(low, has_ace)}
    if can_double:
        actions["DOUBLE"] = values.double(low, has_ace)
    if can_split:
        actions["SPLIT"] = values.split(cards[0], doubles_after_split)
    return max(actions, key=actions.__getitem__)
