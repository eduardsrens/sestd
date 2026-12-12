"""Karsu skaititaja bots Blackjack turniram."""

from __future__ import annotations

import random
import time
from functools import lru_cache

BOT_NAME = "Odrīja M."

_MIN_BET = 10
_MAX_BET = 200
_RANKS = "23456789TJQKA"
_SUITS = "HDCS"
_HI_LO = {
    "2": 1, "3": 1, "4": 1, "5": 1, "6": 1,
    "7": 0, "8": 0, "9": 0,
    "T": -1, "J": -1, "Q": -1, "K": -1, "A": -1,
}
_deck_count = 4


def _rank(card: str) -> str:
    if not isinstance(card, str) or len(card) < 2:
        return "T"
    rank = card[:-1].upper()
    return rank if rank in _RANKS else "T"


def _value(card: str) -> int:
    rank = _rank(card)
    if rank == "A":
        return 11
    if rank in "TJQK":
        return 10
    return int(rank)


def _hand_state(hand: list[str]) -> tuple[int, bool]:
    low = 0
    has_ace = False
    for card in hand:
        value = _value(card)
        if value == 11:
            low += 1
            has_ace = True
        else:
            low += value
    return low, has_ace


def _total(low: int, has_ace: bool) -> int:
    return low + 10 if has_ace and low + 10 <= 21 else low


def _running_count(history: list[str]) -> int:
    return sum(_HI_LO.get(_rank(card), 0) for card in history)


def _shoe_probabilities(history: list[str]) -> list[float]:
    """Approximate rank probabilities from known cards, grouping all ten-values."""
    decks = max(1, int(_deck_count))
    seen = [0] * 12
    for card in history:
        seen[_value(card)] += 1

    while any(seen[value] > (16 if value == 10 else 4) * decks
              for value in range(2, 12)):
        decks += 1

    counts = [0] * 12
    for value in range(2, 12):
        counts[value] = max(0, (16 if value == 10 else 4) * decks - seen[value])
    remaining = sum(counts)
    if remaining <= 0:
        decks = max(1, int(_deck_count))
        for value in range(2, 12):
            counts[value] = (16 if value == 10 else 4) * decks
        remaining = sum(counts)
    return [count / remaining for count in counts]


class _ExpectedValue:
    """Dynamic-programming expected values using the estimated remaining shoe."""

    def __init__(self, probabilities: list[float], dealer_upcard: str):
        self.probabilities = probabilities
        self.dealer = self._dealer_distribution(_value(dealer_upcard))
        self._best_cache: dict[tuple[int, bool], float] = {}

    def _dealer_distribution(self, upcard: int) -> list[float]:
        # Indices 0..4 are dealer totals 17..21; 5 is bust; 6 is blackjack.
        @lru_cache(maxsize=None)
        def finish(low: int, has_ace: bool) -> tuple[float, ...]:
            total = _total(low, has_ace)
            if total > 21:
                result = [0.0] * 7
                result[5] = 1.0
                return tuple(result)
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
                    for index in range(7):
                        result[index] += probability * next_result[index]
            return tuple(result)

        low_up = 1 if upcard == 11 else upcard
        ace_up = upcard == 11
        result = [0.0] * 7
        for hole in range(2, 12):
            probability = self.probabilities[hole]
            if not probability:
                continue
            hole_low = 1 if hole == 11 else hole
            low = low_up + hole_low
            has_ace = ace_up or hole == 11
            if _total(low, has_ace) == 21:
                result[6] += probability
            else:
                next_result = finish(low, has_ace)
                for index in range(7):
                    result[index] += probability * next_result[index]
        return result

    def stand(self, low: int, has_ace: bool) -> float:
        total = _total(low, has_ace)
        if total > 21:
            return -1.0
        win = self.dealer[5]
        lose = self.dealer[6]
        for index in range(5):
            dealer_total = index + 17
            if dealer_total < total:
                win += self.dealer[index]
            elif dealer_total > total:
                lose += self.dealer[index]
        return win - lose

    def best(self, low: int, has_ace: bool) -> float:
        key = (low, has_ace)
        if key in self._best_cache:
            return self._best_cache[key]
        total = _total(low, has_ace)
        stand_value = self.stand(low, has_ace)
        if total >= 21:
            self._best_cache[key] = stand_value
            return stand_value

        hit_value = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if not probability:
                continue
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
        low_pair = 1 if pair_value == 11 else pair_value
        ace_pair = pair_value == 11
        expected = 0.0
        for value in range(2, 12):
            probability = self.probabilities[value]
            if not probability:
                continue
            card_low = 1 if value == 11 else value
            low = low_pair + card_low
            has_ace = ace_pair or value == 11
            if ace_pair:
                hand_value = self.stand(low, has_ace)
            else:
                # Re-splitting is forbidden; double-after-split is not assumed
                # because the API does not expose the remaining bankroll.
                hand_value = max(self.stand(low, has_ace), self.best(low, has_ace))
            expected += probability * hand_value
        return 2.0 * expected


def _fallback_action(hand: list[str], dealer_upcard: str, can_double: bool) -> str:
    if not hand:
        return "STAND"
    low, has_ace = _hand_state(hand)
    total = _total(low, has_ace)
    dealer = _value(dealer_upcard)
    soft = has_ace and low + 10 <= 21
    if total >= 21:
        return "STAND"
    if soft:
        if total >= 19:
            return "STAND"
        if total == 18:
            if can_double and 3 <= dealer <= 6:
                return "DOUBLE"
            return "STAND" if dealer in (2, 7, 8) else "HIT"
        if can_double and total in (13, 14, 15, 16, 17) and 4 <= dealer <= 6:
            return "DOUBLE"
        return "HIT"
    if total >= 17:
        return "STAND"
    if 13 <= total <= 16:
        return "STAND" if dealer <= 6 else "HIT"
    if total == 12:
        return "STAND" if 4 <= dealer <= 6 else "HIT"
    if total == 11 and can_double and dealer != 11:
        return "DOUBLE"
    if total == 10 and can_double and dealer <= 9:
        return "DOUBLE"
    if total == 9 and can_double and 3 <= dealer <= 6:
        return "DOUBLE"
    return "HIT"


def place_bet(bankroll: int, history: list[str], decks_remaining: float) -> int:
    """Spread bets with a Hi-Lo true count; use the minimum in poor shoes."""
    global _deck_count
    try:
        remaining = max(0.25, float(decks_remaining))
        total_cards = len(history) + remaining * 52
        _deck_count = max(1, int(round(total_cards / 52.0)))
        true_count = _running_count(history) / remaining
        if true_count < 1:
            units = 1
        elif true_count < 2:
            units = 2
        elif true_count < 3:
            units = 5
        elif true_count < 4:
            units = 10
        else:
            units = 20
        available = max(_MIN_BET, min(_MAX_BET, int(bankroll)))
        return max(_MIN_BET, min(available, units * _MIN_BET))
    except Exception:
        return _MIN_BET


def decide_action(
    hand: list[str],
    dealer_upcard: str,
    history: list[str],
    can_double: bool,
    can_split: bool,
) -> str:
    """Choose the action with the highest estimated return for this shoe."""
    try:
        if not hand:
            return "STAND"
        probabilities = _shoe_probabilities(history)
        values = _ExpectedValue(probabilities, dealer_upcard)
        low, has_ace = _hand_state(hand)
        total = _total(low, has_ace)
        if total >= 21:
            return "STAND"

        evs = {
            "STAND": values.stand(low, has_ace),
            "HIT": values.best(low, has_ace),
        }
        if can_double and len(hand) == 2:
            evs["DOUBLE"] = values.double(low, has_ace)
        if can_split and len(hand) == 2:
            first = _value(hand[0])
            second = _value(hand[1])
            if first == second:
                evs["SPLIT"] = values.split(first)

        best_action = "STAND"
        for action in ("HIT", "DOUBLE", "SPLIT"):
            if action in evs and evs[action] > evs[best_action] + 1e-12:
                best_action = action
        return best_action
    except Exception:
        try:
            action = _fallback_action(hand, dealer_upcard, can_double)
            if action == "DOUBLE" and not can_double:
                return "HIT"
            if action == "SPLIT" and not can_split:
                return "HIT"
            return action
        except Exception:
            return "STAND"


def _basic_action(
    hand: list[str], dealer_upcard: str, can_double: bool, can_split: bool
) -> str:
    if not hand:
        return "STAND"
    total_low, has_ace = _hand_state(hand)
    total = _total(total_low, has_ace)
    dealer = _value(dealer_upcard)
    if total >= 21:
        return "STAND"
    if can_split and len(hand) == 2:
        first, second = _value(hand[0]), _value(hand[1])
        if first == second:
            if first in (8, 11):
                return "SPLIT"
            if first in (2, 3, 7) and dealer <= 7:
                return "SPLIT"
            if first == 4 and dealer in (5, 6):
                return "SPLIT"
            if first == 6 and dealer <= 6:
                return "SPLIT"
            if first == 9 and dealer not in (7, 10, 11):
                return "SPLIT"
    soft = has_ace and total_low + 10 <= 21
    if soft:
        if can_double:
            if total in (13, 14) and dealer in (5, 6):
                return "DOUBLE"
            if total in (15, 16) and 4 <= dealer <= 6:
                return "DOUBLE"
            if total == 17 and 3 <= dealer <= 6:
                return "DOUBLE"
            if total == 18 and 3 <= dealer <= 6:
                return "DOUBLE"
        if total >= 19 or (total == 18 and dealer in (2, 7, 8)):
            return "STAND"
        return "HIT"
    if can_double and len(hand) == 2:
        if total == 11 and dealer != 11:
            return "DOUBLE"
        if total == 10 and dealer <= 9:
            return "DOUBLE"
        if total == 9 and 3 <= dealer <= 6:
            return "DOUBLE"
    if total >= 17:
        return "STAND"
    if 13 <= total <= 16:
        return "STAND" if dealer <= 6 else "HIT"
    if total == 12:
        return "STAND" if 4 <= dealer <= 6 else "HIT"
    return "HIT"


def _simulation_bet(player: dict, history: list[str], decks_remaining: float) -> int:
    kind = player["kind"]
    if kind == "counting":
        return place_bet(player["bankroll"], history, decks_remaining)
    return _MIN_BET


def _simulate_tournament(rng: random.Random, rounds: int) -> tuple[dict, dict]:
    players = [
        {"name": BOT_NAME, "kind": "counting", "bankroll": 1000, "hands": []},
        {"name": "Vienkarsais", "kind": "simple", "bankroll": 1000, "hands": []},
        {"name": "Pamatstrategija", "kind": "basic", "bankroll": 1000, "hands": []},
    ]
    shoe: list[str] = []
    history: list[str] = []
    longest = {player["name"]: 0.0 for player in players}

    def draw(visible: bool = True) -> str:
        card = shoe.pop()
        if visible:
            history.append(card)
        return card

    for _ in range(rounds):
        active = [player for player in players if player["bankroll"] >= _MIN_BET]
        if not active:
            break
        cut_size = int(4 * 52 * 0.25)
        if len(shoe) < max(2 * len(active) + 2, cut_size):
            shoe = [rank + suit for _ in range(4) for suit in _SUITS for rank in _RANKS]
            rng.shuffle(shoe)
            history = []

        for player in active:
            start = time.perf_counter()
            bet = _simulation_bet(player, history, len(shoe) / 52)
            longest[player["name"]] = max(
                longest[player["name"]], time.perf_counter() - start
            )
            bet = max(_MIN_BET, min(200, int(bet), player["bankroll"]))
            player["bankroll"] -= bet
            player["hands"] = [{
                "cards": [], "bet": bet, "done": False, "split": False,
                "split_used": False,
            }]

        dealer: list[str] = []
        for _ in range(2):
            for player in active:
                player["hands"][0]["cards"].append(draw())
            dealer.append(draw(visible=(len(dealer) == 0)))

        for player in active:
            hand_index = 0
            while hand_index < len(player["hands"]):
                current = player["hands"][hand_index]
                if len(current["cards"]) == 2 and _total(*_hand_state(current["cards"])) == 21:
                    current["done"] = True
                while not current["done"]:
                    can_double = (
                        len(current["cards"]) == 2
                        and player["bankroll"] >= current["bet"]
                    )
                    can_split = (
                        len(current["cards"]) == 2
                        and _value(current["cards"][0]) == _value(current["cards"][1])
                        and not current["split_used"]
                        and player["bankroll"] >= current["bet"]
                    )
                    start = time.perf_counter()
                    if player["kind"] == "counting":
                        action = decide_action(
                            list(current["cards"]), dealer[0], history,
                            can_double, can_split,
                        )
                    elif player["kind"] == "basic":
                        action = _basic_action(
                            current["cards"], dealer[0], can_double, can_split
                        )
                    else:
                        action = (
                            "STAND" if _total(*_hand_state(current["cards"])) >= 17
                            else "HIT"
                        )
                    longest[player["name"]] = max(
                        longest[player["name"]], time.perf_counter() - start
                    )
                    if action == "HIT":
                        current["cards"].append(draw())
                        current["done"] = _total(*_hand_state(current["cards"])) >= 21
                    elif action == "DOUBLE" and can_double:
                        player["bankroll"] -= current["bet"]
                        current["bet"] *= 2
                        current["cards"].append(draw())
                        current["done"] = True
                    elif action == "SPLIT" and can_split:
                        first, second = current["cards"]
                        player["bankroll"] -= current["bet"]
                        current["cards"] = [first, draw()]
                        current["split"] = current["split_used"] = True
                        second_hand = {
                            "cards": [second, draw()], "bet": current["bet"],
                            "done": False, "split": True, "split_used": True,
                        }
                        current["done"] = (
                            _total(*_hand_state(current["cards"])) >= 21
                            or _rank(first) == "A"
                        )
                        second_hand["done"] = (
                            _total(*_hand_state(second_hand["cards"])) >= 21
                            or _rank(second) == "A"
                        )
                        player["hands"].insert(hand_index + 1, second_hand)
                    else:
                        current["done"] = True
                hand_index += 1

        dealer.append(draw())
        while _total(*_hand_state(dealer)) < 17:
            dealer.append(draw())
        dealer_total = _total(*_hand_state(dealer))
        dealer_blackjack = len(dealer) == 2 and dealer_total == 21
        dealer_bust = dealer_total > 21
        for player in active:
            for hand in player["hands"]:
                player_total = _total(*_hand_state(hand["cards"]))
                natural = (
                    len(hand["cards"]) == 2 and player_total == 21
                    and not hand["split"]
                )
                if player_total > 21:
                    payout = 0
                elif natural and dealer_blackjack:
                    payout = hand["bet"]
                elif dealer_blackjack:
                    payout = 0
                elif natural:
                    payout = hand["bet"] * 2.5
                elif dealer_bust or player_total > dealer_total:
                    payout = hand["bet"] * 2
                elif player_total == dealer_total:
                    payout = hand["bet"]
                else:
                    payout = 0
                player["bankroll"] += payout
            player["hands"] = []

    return {player["name"]: player["bankroll"] for player in players}, longest


def _run_benchmark() -> None:
    """Run reproducible 100-round tournaments against simple and basic bots."""
    import argparse

    parser = argparse.ArgumentParser(description="Blackjack botu simulacijas.")
    parser.add_argument("--turniri", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261212)
    args = parser.parse_args()
    if args.turniri < 1:
        parser.error("--turniri jābūt vismaz 1")

    totals = {BOT_NAME: 0.0, "Vienkarsais": 0.0, "Pamatstrategija": 0.0}
    wins = dict.fromkeys(totals, 0.0)
    bankruptcies = dict.fromkeys(totals, 0)
    longest = dict.fromkeys(totals, 0.0)
    rng = random.Random(args.seed)
    for _ in range(args.turniri):
        chips, decision_times = _simulate_tournament(rng, 100)
        highest = max(chips.values())
        winners = [name for name, amount in chips.items() if amount == highest]
        for name, amount in chips.items():
            totals[name] += amount
            wins[name] += 1.0 / len(winners) if name in winners else 0.0
            bankruptcies[name] += amount < _MIN_BET
            longest[name] = max(longest[name], decision_times[name])

    print(f"{args.turniri} turniri x 100 partijas (seed={args.seed})")
    print(f"{'Bots':<20}{'Uzvaras':>10}{'Videjie zetoni':>18}{'Bankrots':>12}{'Lemuma max':>14}")
    for name in totals:
        print(
            f"{name:<20}{wins[name]:>10.1f}{totals[name] / args.turniri:>18.1f}"
            f"{bankruptcies[name] / args.turniri:>11.1%}"
            f"{longest[name] * 1000:>11.2f} ms"
        )


if __name__ == "__main__":
    _run_benchmark()
