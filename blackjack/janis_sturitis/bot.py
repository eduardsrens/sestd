"""Gudrs blackjack bots ar Hi-Lo skaitu un pamatstrategiju."""

BOT_NAME = "JanisMathBot"


def _card_value(card):
    rank = card[:-1]
    if rank == "A":
        return 11
    if rank in "TJQK":
        return 10
    return int(rank)


def _hand_value(hand):
    total = 0
    aces = 0
    for card in hand:
        rank = card[:-1]
        if rank == "A":
            aces += 1
            total += 11
        elif rank in "TJQK":
            total += 10
        else:
            total += int(rank)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    soft = aces > 0 and any(card[:-1] == "A" for card in hand)
    return total, soft


def _running_count(history):
    count = 0
    for card in history:
        rank = card[:-1]
        if rank in "23456":
            count += 1
        elif rank in "TJQKA":
            count -= 1
    return count


def place_bet(bankroll, history, decks_remaining):
    maximum = min(200, int(bankroll))
    if maximum < 10:
        return 10

    true_count = _running_count(history) / max(float(decks_remaining), 0.25)

    # Saglabā žetonus: nevis all-in katrā pozitīvā situācijā,
    # bet likmju līmenis pieaug proporcionāli True Count.
    if true_count >= 4:
        bet = 200
    elif true_count >= 3:
        bet = 150
    elif true_count >= 2:
        bet = 100
    elif true_count >= 1:
        bet = 40
    elif true_count >= 0:
        bet = 20
    else:
        bet = 10

    # Ja bankroll ir kritisks, varianti ar likmes atjaunošanu:
    # nelabvēlīgā situācijā vienmēr minimālo likmi.
    if bankroll <= 300:
        if true_count >= 3:
            bet = min(maximum, 100)
        elif true_count >= 2:
            bet = min(maximum, 50)
        elif true_count >= 1:
            bet = min(maximum, 30)
        elif true_count < 0:
            bet = 10

    # Banka aizsardzība: augstākas likmes drīkst izmantot tikai,
    # ja ir pietiekami žetoni un tiešā blackjack payout neliek riskēt.
    if bankroll >= 1000:
        if true_count >= 4:
            bet = 200
        elif true_count >= 3:
            bet = 180
        elif true_count >= 2:
            bet = 120

    return max(10, min(maximum, bet))


def _should_split(pair, dealer, true_count):
    if pair in (11, 8):
        return True
    if pair == 9:
        return dealer not in (7, 10, 11)
    if pair in (2, 3, 7):
        return dealer <= 7
    if pair == 6:
        return dealer <= 6
    if pair == 4:
        return dealer in (5, 6)
    if pair == 5:
        return False
    return False


def decide_action(hand, dealer_upcard, history, can_double, can_split):
    if not hand:
        return "STAND"

    total, soft = _hand_value(hand)
    if total >= 21:
        return "STAND"

    dealer = _card_value(dealer_upcard)
    cards_remaining = max(52, 208 - len(history))
    true_count = _running_count(history) / max(cards_remaining / 52, 0.25)

    if can_split and len(hand) == 2:
        first = _card_value(hand[0])
        second = _card_value(hand[1])
        if first == second and _should_split(first, dealer, true_count):
            return "SPLIT"

    # Mīkstās rokas.
    if soft:
        if total >= 20:
            return "STAND"
        if total == 19:
            if can_double and dealer == 6:
                return "DOUBLE"
            return "STAND"
        if total == 18:
            if can_double and 3 <= dealer <= 6:
                return "DOUBLE"
            if dealer in (2, 7, 8):
                return "STAND"
            return "HIT"
        if can_double:
            if total in (17, 18) and 3 <= dealer <= 6:
                return "DOUBLE"
            if total in (15, 16) and 4 <= dealer <= 6:
                return "DOUBLE"
            if total in (13, 14) and dealer in (5, 6):
                return "DOUBLE"
        return "HIT"

    # Hi-Lo novirzes: tās uzlabo parasto pamatstrategiju.
    if total == 16 and dealer == 10:
        if true_count >= 0:
            return "STAND"
    if total == 15 and dealer == 10 and true_count >= 4:
        return "STAND"
    if total == 12:
        if dealer == 2 and true_count >= 3:
            return "STAND"
        if dealer == 3 and true_count >= 2:
            return "STAND"
    if total == 10 and dealer == 10 and true_count >= 4 and can_double:
        return "DOUBLE"
    if total == 11 and dealer == 11 and true_count >= 1 and can_double:
        return "DOUBLE"
    if total == 9 and dealer == 2 and true_count >= 1 and can_double:
        return "DOUBLE"

    # Cietās rokas.
    if total >= 17:
        return "STAND"
    if 13 <= total <= 16:
        return "STAND" if dealer <= 6 else "HIT"
    if total == 12:
        return "STAND" if 4 <= dealer <= 6 else "HIT"
    if total == 11:
        return "DOUBLE" if can_double else "HIT"
    if total == 10:
        return "DOUBLE" if can_double and dealer <= 9 else "HIT"
    if total == 9:
        return "DOUBLE" if can_double and 3 <= dealer <= 6 else "HIT"
    return "HIT"


if __name__ == "__main__":
    print(BOT_NAME)
    print(place_bet(1000, [], 4.0))
    print(decide_action(["AS", "7D"], "9C", [], True, False))
