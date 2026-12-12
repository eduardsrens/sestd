"""Blackjack tournament bot with card counting and Monte Carlo play."""

from random import Random
from time import perf_counter


BOT_NAME = "Nesteruks"

_DECK = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 10, 10) * 4
_DEALER_BLACKJACK = 22
_SOFT_DOUBLE_MIN = (5, 5, 4, 4, 3, 3)  # Soft 13 through 18 against this upcard or higher, through 6.
_TRIALS = 1024
_TIME_BUDGET = 0.15
_round_settings = (4, 0)  # Original deck count, extra bets affordable after splitting.


def _card_value(card: str) -> int:
    rank = card[:-1]
    if rank == "A":
        return 1
    if rank in ("T", "J", "Q", "K"):
        return 10
    return int(rank)


def _total(low: int, has_ace: bool) -> int:
    return low + 10 if has_ace and low <= 11 else low


def _should_hit(low: int, has_ace: bool, dealer: int) -> bool:
    """Use basic strategy for subsequent hit-or-stand decisions in a trial."""
    total = _total(low, has_ace)
    if total != low:
        return total < 18 or (total == 18 and dealer in (1, 9, 10))
    if total <= 11:
        return True
    if total == 12:
        return not 4 <= dealer <= 6
    return total < 17 and (dealer == 1 or dealer >= 7)


def _should_double(low: int, has_ace: bool, dealer: int) -> bool:
    total = _total(low, has_ace)
    if total != low:
        return 13 <= total <= 18 and _SOFT_DOUBLE_MIN[total - 13] <= dealer <= 6
    if total == 9:
        return 3 <= dealer <= 6
    return total in (10, 11) and 2 <= dealer <= 9


def _play(low, has_ace, dealer, cards):
    while _should_hit(low, has_ace, dealer):
        card = next(cards)
        low += card
        has_ace = has_ace or card == 1
    return _total(low, has_ace)


def _dealer_result(upcard, cards):
    hole = next(cards)
    low = upcard + hole
    has_ace = 1 in (upcard, hole)
    total = _total(low, has_ace)
    if total == 21:
        return _DEALER_BLACKJACK
    while total < 17:
        card = next(cards)
        low += card
        has_ace = has_ace or card == 1
        total = _total(low, has_ace)
    return total if total <= 21 else 0


def _payout(player, dealer):
    if player > 21 or dealer == _DEALER_BLACKJACK:
        return -1
    return (player > dealer) - (player < dealer)


def _split_payout(pair, dealer_upcard, dealer_result, cards, doubles_left):
    profit = 0
    # Both split hands receive their opening card before either hand plays.
    for drawn in (next(cards), next(cards)):
        low = pair + drawn
        has_ace = 1 in (pair, drawn)
        if pair == 1:
            profit += _payout(_total(low, has_ace), dealer_result)
        elif doubles_left and _should_double(low, has_ace, dealer_upcard):
            card = next(cards)
            profit += 2 * _payout(_total(low + card, has_ace or card == 1), dealer_result)
            doubles_left -= 1
        else:
            profit += _payout(_play(low, has_ace, dealer_upcard, cards), dealer_result)
    return profit


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    """Size the bet using the Hi-Lo true count and reserve chips for extra bets."""
    global _round_settings

    decks = max(1, round(decks_remaining + len(history) / 52))
    running_count = 0
    for card in history:
        value = _card_value(card)
        running_count += (2 <= value <= 6) - (value in (1, 10))

    true_count = running_count / max(0.25, decks_remaining)
    target = 20 + 40 * max(0, min(5, int(true_count)))
    bet = min(200, max(10, bankroll // 3), target)
    _round_settings = (decks, max(0, bankroll // bet - 2))
    return bet


def decide_action(
    hand: list[str], dealer_upcard: str, history: list[str], can_double: bool, can_split: bool
) -> str:
    """Estimate the net return, in original bets, of each available move."""
    deadline = perf_counter() + _TIME_BUDGET
    values = tuple(map(_card_value, hand))
    low = sum(values)
    has_ace = 1 in values
    total = _total(low, has_ace)
    if total >= 21:
        return "STAND"

    upcard = _card_value(dealer_upcard)
    fallback = "HIT" if _should_hit(low, has_ace, upcard) else "STAND"
    decks, split_doubles = _round_settings
    seen = bytes(map(_card_value, history))
    shoe = [
        value
        for value in range(1, 11)
        for _ in range(decks * _DECK.count(value) - seen.count(value))
    ]
    sample_size = min(32, len(shoe))
    rng = Random(seen + bytes((upcard, *values)))

    scores = {"STAND": 0, "HIT": 0}
    if can_double:
        scores["DOUBLE"] = 0
    if can_split:
        scores["SPLIT"] = 0

    completed = 0
    for trial in range(_TRIALS):
        if trial % 32 == 0 and perf_counter() >= deadline:
            break
        try:
            # Dealer first is an equivalent deal order for an unknown shoe.
            # Reuse the same dealer and next cards for every candidate move.
            cards = iter(rng.sample(shoe, sample_size))
            dealer_result = _dealer_result(upcard, cards)
            stand = _payout(total, dealer_result)
            if dealer_result == _DEALER_BLACKJACK:
                hit = stand
                double = split = 2 * stand
            else:
                first = next(cards)
                remaining = tuple(cards)
                next_low = low + first
                next_ace = has_ace or first == 1
                hit_total = _play(next_low, next_ace, upcard, iter(remaining))
                hit = _payout(hit_total, dealer_result)
                if can_double:
                    double = 2 * _payout(_total(next_low, next_ace), dealer_result)
                if can_split:
                    split = _split_payout(
                        values[0], upcard, dealer_result, iter((first, *remaining)), split_doubles
                    )
        except StopIteration:
            # A very short shoe can run out before all candidates finish.
            continue

        scores["STAND"] += stand
        scores["HIT"] += hit
        if can_double:
            scores["DOUBLE"] += double
        if can_split:
            scores["SPLIT"] += split
        completed += 1

    return max(scores, key=scores.__getitem__) if completed >= 64 else fallback
