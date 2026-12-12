"""Blackjack bots Oskars — kāršu sastāva EV stratēģija."""

import random

BOT_NAME = "Oskars"

_VALUES = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
_DECKS = 4
_BUST = 5
_BLACKJACK = 6
_SIMULATIONS = 600


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    """Lielāku likmi liek tad, ja atlikušās kurpes aprēķinātais EV ir labāks."""
    global _DECKS
    total_cards = len(history) + round(float(decks_remaining) * 52)
    _DECKS = max(1, round(total_cards / 52))

    try:
        edge = _round_edge(_remaining_probabilities(history))
    except Exception:
        edge = -1.0
    if edge >= 0.02:
        bet = 200
    elif edge >= 0.01:
        bet = 100
    elif edge >= 0.0:
        bet = 40
    else:
        bet = 10
    return max(10, min(200, bankroll, bet))


def decide_action(
    hand: list[str],
    dealer_upcard: str,
    history: list[str],
    can_double: bool,
    can_split: bool,
) -> str:
    """Izvēlas gājienu ar lielāko EV, ņemot vērā redzētās kārtis."""
    if not hand:
        return "STAND"
    try:
        counts = _remaining_card_counts(history)
        probabilities = _remaining_probabilities(history)
        upcard = _card_value(dealer_upcard)
        approximate_evs = _action_evs(hand, upcard, probabilities, can_double, can_split)
        policy = _ExpectedValues(_dealer_distribution(upcard, probabilities), probabilities)
        sampled_evs = _sample_action_evs(
            hand, upcard, history, counts, tuple(approximate_evs), policy, can_double
        )
        best_ev = max(sampled_evs.values())
        close_actions = [
            action for action, ev in sampled_evs.items() if best_ev - ev <= 0.02
        ]
        return max(close_actions, key=lambda action: approximate_evs[action])
    except Exception:
        return "STAND"


def _card_value(card: str) -> int:
    rank = card[:-1]
    if rank == "A":
        return 11
    if rank in {"T", "J", "Q", "K"}:
        return 10
    return int(rank)


def _same_point_value(hand: list[str]) -> bool:
    return len(hand) == 2 and _card_value(hand[0]) == _card_value(hand[1])


def _remaining_probabilities(history: list[str]) -> list[float]:
    counts = _remaining_card_counts(history)
    total = sum(counts[value] for value in _VALUES)
    if total <= 0:
        return [0.0] * 12
    return [count / total for count in counts]


def _remaining_card_counts(history: list[str]) -> list[int]:
    seen = [0] * 12
    for card in history:
        seen[_card_value(card)] += 1

    decks = _DECKS
    while True:
        remaining = [0] * 12
        valid = True
        for value in _VALUES:
            remaining[value] = (16 if value == 10 else 4) * decks - seen[value]
            if remaining[value] < 0:
                valid = False
        if valid:
            break
        decks += 1

    return remaining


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
    return low + 10 if has_ace and low + 10 <= 21 else low


def _dealer_distribution(upcard: int, probabilities: list[float]) -> list[float]:
    memo = {}

    def finish(low: int, has_ace: bool) -> list[float]:
        total = _total(low, has_ace)
        if total > 21:
            result = [0.0] * 7
            result[_BUST] = 1.0
            return result
        if total >= 17:
            result = [0.0] * 7
            result[total - 17] = 1.0
            return result
        key = (low, has_ace)
        if key not in memo:
            result = [0.0] * 7
            for value in _VALUES:
                chance = probabilities[value]
                if chance:
                    sub = finish(low + (1 if value == 11 else value), has_ace or value == 11)
                    for index, probability in enumerate(sub):
                        result[index] += chance * probability
            memo[key] = result
        return memo[key]

    up_low = 1 if upcard == 11 else upcard
    up_ace = upcard == 11
    distribution = [0.0] * 7
    for value in _VALUES:
        chance = probabilities[value]
        if not chance:
            continue
        low = up_low + (1 if value == 11 else value)
        has_ace = up_ace or value == 11
        if _total(low, has_ace) == 21:
            distribution[_BLACKJACK] += chance
            continue
        result = finish(low, has_ace)
        for index, probability in enumerate(result):
            distribution[index] += chance * probability
    return distribution


class _ExpectedValues:
    def __init__(self, dealer: list[float], probabilities: list[float]):
        self.probabilities = probabilities
        self.memo = {}
        stand = {}
        for total in range(2, 22):
            win = dealer[_BUST]
            loss = dealer[_BLACKJACK]
            for index in range(5):
                dealer_total = 17 + index
                if dealer_total < total:
                    win += dealer[index]
                elif dealer_total > total:
                    loss += dealer[index]
            stand[total] = win - loss
        self.stand_values = stand

    def stand(self, low: int, has_ace: bool) -> float:
        total = _total(low, has_ace)
        return -1.0 if total > 21 else self.stand_values[total]

    def best_after_hit(self, low: int, has_ace: bool) -> float:
        key = (low, has_ace)
        if key not in self.memo:
            total = _total(low, has_ace)
            if total > 21:
                value = -1.0
            elif total == 21:
                value = self.stand_values[21]
            else:
                value = max(self.stand(low, has_ace), self.hit(low, has_ace))
            self.memo[key] = value
        return self.memo[key]

    def hit(self, low: int, has_ace: bool) -> float:
        return sum(
            chance * (
                -1.0 if low + (1 if value == 11 else value) > 21
                else self.best_after_hit(
                    low + (1 if value == 11 else value), has_ace or value == 11
                )
            )
            for value in _VALUES
            if (chance := self.probabilities[value])
        )

    def double(self, low: int, has_ace: bool) -> float:
        return 2.0 * sum(
            chance * self.stand(low + (1 if value == 11 else value), has_ace or value == 11)
            for value in _VALUES
            if (chance := self.probabilities[value])
        )

    def split(self, value: int) -> float:
        total_ev = 0.0
        for card_value in _VALUES:
            chance = self.probabilities[card_value]
            if not chance:
                continue
            low = (1 if value == 11 else value) + (1 if card_value == 11 else card_value)
            has_ace = value == 11 or card_value == 11
            if value == 11:
                hand_ev = self.stand(low, has_ace)
            else:
                hand_ev = max(self.best_after_hit(low, has_ace), self.double(low, has_ace))
            total_ev += chance * hand_ev
        return 2.0 * total_ev


def _action_evs(
    hand: list[str], upcard: int, probabilities: list[float], can_double: bool, can_split: bool
) -> dict[str, float]:
    values = _ExpectedValues(_dealer_distribution(upcard, probabilities), probabilities)
    low, has_ace = _hand_state(hand)
    evs = {"STAND": values.stand(low, has_ace)}
    if _total(low, has_ace) < 21:
        evs["HIT"] = values.hit(low, has_ace)
    if can_double and len(hand) == 2:
        evs["DOUBLE"] = values.double(low, has_ace)
    if can_split and len(hand) == 2 and _same_point_value(hand):
        evs["SPLIT"] = values.split(_card_value(hand[0]))
    return evs


def _round_edge(probabilities: list[float]) -> float:
    edge = 0.0
    for upcard in _VALUES:
        up_chance = probabilities[upcard]
        if not up_chance:
            continue
        dealer = _dealer_distribution(upcard, probabilities)
        values = _ExpectedValues(dealer, probabilities)
        edge_for_upcard = 0.0
        split_cache = {}
        for first_index, first in enumerate(_VALUES):
            first_chance = probabilities[first]
            if not first_chance:
                continue
            for second in _VALUES[first_index:]:
                second_chance = probabilities[second]
                if not second_chance:
                    continue
                pair_chance = first_chance * second_chance * (1 if first == second else 2)
                if {first, second} == {10, 11}:
                    hand_edge = 1.5 * (1 - dealer[_BLACKJACK])
                else:
                    low = (1 if first == 11 else first) + (1 if second == 11 else second)
                    has_ace = first == 11 or second == 11
                    hand_edge = max(values.best_after_hit(low, has_ace), values.double(low, has_ace))
                    if first == second:
                        if first not in split_cache:
                            split_cache[first] = values.split(first)
                        hand_edge = max(hand_edge, split_cache[first])
                edge_for_upcard += pair_chance * hand_edge
        edge += up_chance * edge_for_upcard
    return edge


def _sample_action_evs(
    hand: list[str],
    upcard: int,
    history: list[str],
    counts: list[int],
    actions: tuple[str, ...],
    policy: _ExpectedValues,
    can_double: bool,
) -> dict[str, float]:
    shoe = [value for value in _VALUES for _ in range(counts[value])]
    seed = 0
    for index, character in enumerate("|".join(history + hand + [str(upcard)])):
        seed = (seed + (index + 1) * ord(character)) & 0xFFFFFFFF
    rng = random.Random(seed)
    totals = {action: 0.0 for action in actions}

    for _ in range(_SIMULATIONS):
        rng.shuffle(shoe)
        for action in actions:
            totals[action] += _simulate_action(
                action, hand, upcard, shoe.copy(), policy, can_double
            )
    return {action: total / _SIMULATIONS for action, total in totals.items()}


def _simulate_action(
    action: str,
    hand: list[str],
    upcard: int,
    shoe: list[int],
    policy: _ExpectedValues,
    can_double: bool,
) -> float:
    player_hands = []
    original = [_card_value(card) for card in hand]
    if action == "STAND":
        player_hands.append((original, 1, False))
    elif action == "HIT":
        player_hands.append((_play_hand(original + [shoe.pop()], shoe, policy, False)[0], 1, False))
    elif action == "DOUBLE":
        player_hands.append((original + [shoe.pop()], 2, False))
    else:
        first = [original[0], shoe.pop()]
        second = [original[1], shoe.pop()]
        split_aces = original[0] == 11
        first, first_bet = _play_hand(first, shoe, policy, can_double, split_aces)
        second, second_bet = _play_hand(second, shoe, policy, can_double, split_aces)
        player_hands.extend(((first, first_bet, True), (second, second_bet, True)))

    dealer = [upcard, shoe.pop()]
    dealer_natural = len(dealer) == 2 and _value_total(dealer) == 21
    while _value_total(dealer) < 17:
        dealer.append(shoe.pop())
    dealer_total = _value_total(dealer)
    dealer_bust = dealer_total > 21

    result = 0.0
    for cards, bet, was_split in player_hands:
        total = _value_total(cards)
        natural = not was_split and len(cards) == 2 and total == 21
        if total > 21:
            result -= bet
        elif natural and dealer_natural:
            continue
        elif natural:
            result += bet * 1.5
        elif dealer_natural:
            result -= bet
        elif dealer_bust or total > dealer_total:
            result += bet
        elif total < dealer_total:
            result -= bet
    return result


def _play_hand(
    hand: list[int],
    shoe: list[int],
    policy: _ExpectedValues,
    can_double: bool,
    split_aces: bool = False,
) -> tuple[list[int], int]:
    if split_aces:
        return hand, 1

    while _value_total(hand) < 21:
        low, has_ace = _value_state(hand)
        best_action = "STAND"
        best_ev = policy.stand(low, has_ace)
        if policy.hit(low, has_ace) > best_ev:
            best_action = "HIT"
            best_ev = policy.hit(low, has_ace)
        if can_double and len(hand) == 2:
            double_ev = policy.double(low, has_ace)
            if double_ev > best_ev:
                best_action = "DOUBLE"

        if best_action == "STAND":
            return hand, 1
        if best_action == "DOUBLE":
            hand.append(shoe.pop())
            return hand, 2
        hand.append(shoe.pop())
    return hand, 1


def _value_state(cards: list[int]) -> tuple[int, bool]:
    low = sum(1 if value == 11 else value for value in cards)
    return low, 11 in cards


def _value_total(cards: list[int]) -> int:
    low, has_ace = _value_state(cards)
    return _total(low, has_ace)


if __name__ == "__main__":
    print(BOT_NAME)
