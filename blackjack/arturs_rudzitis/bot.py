"""Finite-shoe blackjack EV search with Hi-Lo bet sizing."""

from functools import lru_cache

BOT_NAME = "Arturs Rudzitis"

_MIN_BET = 10
_MAX_BET = 200
_VALUES = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)
_RANK_VALUES = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "T": 10, "J": 10, "Q": 10, "K": 10, "A": 11,
}
_HI_LO = {
    "2": 1, "3": 1, "4": 1, "5": 1, "6": 1,
    "7": 0, "8": 0, "9": 0,
    "T": -1, "J": -1, "Q": -1, "K": -1, "A": -1,
}
_BUST = 5
_BLACKJACK = 6
_DECKS = 4
_MAX_HIT_DEPTH = 3
_MAX_SPLIT_HIT_DEPTH = 1


def _card_value(card: str) -> int:
    return _RANK_VALUES[card[:-1].upper()]


def _rank_index(card: str) -> int:
    value = _card_value(card)
    return value - 2 if value < 10 else 8 if value == 10 else 9


def _total(low: int, ace: bool) -> int:
    return low + 10 if ace and low + 10 <= 21 else low


def _hit_depth(low: int, ace: bool, split_hand: bool = False) -> int:
    total = _total(low, ace)
    if split_hand:
        return 1 if total <= 10 else _MAX_SPLIT_HIT_DEPTH
    return 2 if total <= 16 else _MAX_HIT_DEPTH


def _hand_state(cards: list[str]) -> tuple[int, bool]:
    low = 0
    ace = False
    for card in cards:
        value = _card_value(card)
        low += 1 if value == 11 else value
        ace = ace or value == 11
    return low, ace


def _remaining_counts(history: list[str]) -> tuple[int, ...]:
    decks = _DECKS
    while True:
        counts = [4 * decks] * 8 + [16 * decks, 4 * decks]
        for card in history:
            counts[_rank_index(card)] -= 1
        if min(counts) >= 0:
            return tuple(counts)
        decks += 1


def _remove_card(counts: tuple[int, ...], index: int) -> tuple[int, ...]:
    return counts[:index] + (counts[index] - 1,) + counts[index + 1:]


def _draw_state(low: int, ace: bool, index: int) -> tuple[int, bool]:
    if index == 9:
        return low + 1, True
    return low + _VALUES[index], ace


@lru_cache(maxsize=40_000)
def _dealer_finish(
    low: int, ace: bool, counts: tuple[int, ...]
) -> tuple[float, ...]:
    total = _total(low, ace)
    result = [0.0] * 6
    if total > 21:
        result[_BUST] = 1.0
        return tuple(result)
    if total >= 17:
        result[total - 17] = 1.0
        return tuple(result)

    cards_left = sum(counts)
    if cards_left == 0:
        result[0] = 1.0
        return tuple(result)
    for index, count in enumerate(counts):
        if not count:
            continue
        next_low, next_ace = _draw_state(low, ace, index)
        outcome = _dealer_finish(next_low, next_ace, _remove_card(counts, index))
        chance = count / cards_left
        for outcome_index, probability in enumerate(outcome):
            result[outcome_index] += chance * probability
    return tuple(result)


@lru_cache(maxsize=20_000)
def _dealer_distribution(upcard: int, counts: tuple[int, ...]) -> tuple[float, ...]:
    cards_left = sum(counts)
    if cards_left == 0:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)

    low_up = 1 if upcard == 11 else upcard
    ace_up = upcard == 11
    result = [0.0] * 7
    for index, count in enumerate(counts):
        if not count:
            continue
        hole_value = _VALUES[index]
        chance = count / cards_left
        if (upcard == 11 and hole_value == 10) or (upcard == 10 and hole_value == 11):
            result[_BLACKJACK] += chance
            continue
        low, ace = _draw_state(low_up, ace_up, index)
        outcome = _dealer_finish(low, ace, _remove_card(counts, index))
        for outcome_index, probability in enumerate(outcome):
            result[outcome_index] += chance * probability
    return tuple(result)


@lru_cache(maxsize=40_000)
def _stand_value(
    low: int, ace: bool, counts: tuple[int, ...], upcard: int
) -> float:
    player_total = _total(low, ace)
    if player_total > 21:
        return -1.0
    dealer = _dealer_distribution(upcard, counts)
    value = dealer[_BUST] - dealer[_BLACKJACK]
    for index in range(5):
        dealer_total = 17 + index
        if player_total > dealer_total:
            value += dealer[index]
        elif player_total < dealer_total:
            value -= dealer[index]
    return value


@lru_cache(maxsize=40_000)
def _best_value(
    low: int, ace: bool, counts: tuple[int, ...], upcard: int, hits_left: int
) -> float:
    total = _total(low, ace)
    if total > 21:
        return -1.0
    if total == 21 or hits_left <= 0:
        return _stand_value(low, ace, counts, upcard)
    return max(
        _stand_value(low, ace, counts, upcard),
        _hit_value(low, ace, counts, upcard, hits_left),
    )


@lru_cache(maxsize=40_000)
def _hit_value(
    low: int, ace: bool, counts: tuple[int, ...], upcard: int, hits_left: int
) -> float:
    cards_left = sum(counts)
    if cards_left == 0 or hits_left <= 0:
        return _stand_value(low, ace, counts, upcard)
    value = 0.0
    for index, count in enumerate(counts):
        if not count:
            continue
        next_low, next_ace = _draw_state(low, ace, index)
        outcome = _best_value(
            next_low, next_ace, _remove_card(counts, index), upcard, hits_left - 1
        )
        value += count / cards_left * outcome
    return value


@lru_cache(maxsize=30_000)
def _double_value(
    low: int, ace: bool, counts: tuple[int, ...], upcard: int
) -> float:
    cards_left = sum(counts)
    if cards_left == 0:
        return 2.0 * _stand_value(low, ace, counts, upcard)
    value = 0.0
    for index, count in enumerate(counts):
        if not count:
            continue
        next_low, next_ace = _draw_state(low, ace, index)
        next_counts = _remove_card(counts, index)
        value += count / cards_left * _stand_value(next_low, next_ace, next_counts, upcard)
    return 2.0 * value


@lru_cache(maxsize=20_000)
def _split_hand_value(
    pair_value: int, index: int, counts: tuple[int, ...], upcard: int
) -> float:
    low = 1 if pair_value == 11 else pair_value
    ace = pair_value == 11
    low, ace = _draw_state(low, ace, index)
    if pair_value == 11:
        return _stand_value(low, ace, counts, upcard)
    return max(
        _best_value(low, ace, counts, upcard, _hit_depth(low, ace, True)),
        _double_value(low, ace, counts, upcard),
    )


@lru_cache(maxsize=10_000)
def _split_value(
    pair_value: int, counts: tuple[int, ...], upcard: int
) -> float:
    cards_left = sum(counts)
    if cards_left == 0:
        return 2.0 * _stand_value(
            1 if pair_value == 11 else pair_value,
            pair_value == 11,
            counts,
            upcard,
        )
    one_hand_value = 0.0
    for index, count in enumerate(counts):
        if count:
            next_counts = _remove_card(counts, index)
            one_hand_value += (
                count / cards_left
                * _split_hand_value(pair_value, index, next_counts, upcard)
            )
    return 2.0 * one_hand_value


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    global _DECKS
    total_cards = len(history) + round(max(0.0, decks_remaining) * 52)
    _DECKS = max(1, round(total_cards / 52))

    running_count = sum(_HI_LO[card[:-1].upper()] for card in history)
    true_count = running_count / max(0.25, decks_remaining)
    if true_count < 1:
        units = 1
    elif true_count < 2:
        units = 2
    elif true_count < 3:
        units = 4
    elif true_count < 4:
        units = 8
    else:
        units = 12

    max_bet = max(_MIN_BET, min(_MAX_BET, int(bankroll)))
    return min(max_bet, units * _MIN_BET)


def decide_action(
    hand: list[str],
    dealer_upcard: str,
    history: list[str],
    can_double: bool,
    can_split: bool,
) -> str:
    if not hand:
        return "STAND"
    counts = _remaining_counts(history)
    upcard = _card_value(dealer_upcard)
    low, ace = _hand_state(hand)

    values = {"STAND": _stand_value(low, ace, counts, upcard)}
    if _total(low, ace) < 21:
        values["HIT"] = _hit_value(
            low, ace, counts, upcard, _hit_depth(low, ace)
        )
    if can_double and len(hand) == 2 and _total(low, ace) < 21:
        values["DOUBLE"] = _double_value(low, ace, counts, upcard)
    if can_split and len(hand) == 2 and _card_value(hand[0]) == _card_value(hand[1]):
        values["SPLIT"] = _split_value(_card_value(hand[0]), counts, upcard)

    best_action = "STAND"
    for action in ("HIT", "DOUBLE", "SPLIT"):
        if action in values and values[action] > values[best_action] + 1e-12:
            best_action = action
    return best_action
