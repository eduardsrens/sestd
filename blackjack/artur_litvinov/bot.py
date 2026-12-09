"""Blackjack turnira bots: no kompozicijas atkarigs EV lemumu bots.

Ideja
-----
* `history` satur visas jau izdalitas kartis no kurpes (diliera slepta karts
  tajā nonāk tikai pēc botu gājieniem), tāpēc atlikušās kurpes sastāvs ir
  precīzi zināms: pilna kurpe mīnus `history`.
* Katram lēmumam tiek aprēķināta sagaidāmā vērtība (EV) darbībām STAND / HIT /
  DOUBLE / SPLIT, izmantojot atlikušās kurpes kāršu varbūtības un dīlera
  gala rezultātu sadalījumu (dīleris stāv uz visiem 17, nav "peek" — dīlera
  Blackjack paņem arī dubultotās un dalītās likmes).
* Likmei tiek aprēķināta visas partijas sagaidāmā priekšrocība (edge) pie
  pašreizējā kurpes sastāva. Ja priekšrocība ir pozitīva, likme tiek palielināta.

Tikai Python standarta bibliotēka; importējot nekas netiek aprēķināts.
"""

BOT_NAME = "ShoeEVBot"

_MIN_BET = 10
_MAX_BET = 200

_RANK_VALUE = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "T": 10, "J": 10, "Q": 10, "K": 10, "A": 11,
}
_VALUES = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)  # 11 = dūzis

# Dīlera gala sadalījuma indeksi: 0..4 -> 17..21, 5 -> bust, 6 -> Blackjack
_BUST = 5
_BJ = 6

# Likmes politikas parametri (noskaņoti ar Montekarlo simulāciju, simulate.py).
# Turnīrā uzvar tikai pirmā vieta, tāpēc vajag lielu dispersiju, bet tikai tad,
# kad kurpe nav nelabvēlīga: ja aprēķinātā priekšrocība > -0.5 %, liek maksimumu,
# citādi minimālo likmi. Starp tām — lineāra pāreja (_EDGE_FULL).
_EDGE_OFFSET = 0.005   # korekcija aprēķinātajai priekšrocībai
_EDGE_FULL = 1e-9      # pie šādas (koriģētas) priekšrocības jau liek maksimālo likmi
_BASE_BET = _MIN_BET   # likme nelabvēlīgā kurpē

# Moduļa stāvoklis (kavu skaits tiek noteikts no place_bet argumentiem).
_state = {"decks": 4}


# ---------------------------------------------------------------------------
# Palīgfunkcijas
# ---------------------------------------------------------------------------

def _card_value(card):
    return _RANK_VALUE.get(str(card)[:-1], 10)


def _hand_state(cards):
    """Atgriež (min_summa, ir_dūzis), kur dūži skaitīti kā 1."""
    low = 0
    ace = False
    for card in cards:
        v = _card_value(card)
        if v == 11:
            low += 1
            ace = True
        else:
            low += v
    return low, ace


def _total(low, ace):
    return low + 10 if ace and low + 10 <= 21 else low


def _remaining_probs(history, decks=None):
    """Atlikušās kurpes kāršu varbūtības pēc vērtības (indekss 2..11)."""
    if decks is None:
        decks = _state.get("decks", 4)
    seen = [0] * 12
    for card in history:
        seen[_card_value(card)] += 1
    decks = max(1, int(decks))
    while True:
        remaining = [0] * 12
        ok = True
        for v in _VALUES:
            full = 16 * decks if v == 10 else 4 * decks
            remaining[v] = full - seen[v]
            if remaining[v] < 0:
                ok = False
        if ok:
            break
        decks += 1  # vēsture neatbilst pieņemtajam kavu skaitam
    total = sum(remaining)
    if total <= 0:
        remaining = [0] * 12
        for v in _VALUES:
            remaining[v] = 16 if v == 10 else 4
        total = 52
    return [r / total for r in remaining]


# ---------------------------------------------------------------------------
# EV aprēķins (fiksētas varbūtības no pašreizējā kurpes sastāva)
# ---------------------------------------------------------------------------

def _dealer_dist(up, p):
    """Dīlera gala rezultāta sadalījums, ja atvērtā kārts ir `up`."""
    memo = {}

    def rec(low, ace):
        t = _total(low, ace)
        if t > 21:
            out = [0.0] * 7
            out[_BUST] = 1.0
            return out
        if t >= 17:
            out = [0.0] * 7
            out[t - 17] = 1.0
            return out
        key = (low, ace)
        if key in memo:
            return memo[key]
        out = [0.0] * 7
        for v in _VALUES:
            q = p[v]
            if q <= 0.0:
                continue
            sub = rec(low + (1 if v == 11 else v), ace or v == 11)
            for i in range(7):
                out[i] += q * sub[i]
        memo[key] = out
        return out

    low0 = 1 if up == 11 else up
    ace0 = up == 11
    res = [0.0] * 7
    for v in _VALUES:  # slēptā karts
        q = p[v]
        if q <= 0.0:
            continue
        low = low0 + (1 if v == 11 else v)
        ace = ace0 or v == 11
        if _total(low, ace) == 21:
            res[_BJ] += q
            continue
        sub = rec(low, ace)
        for i in range(7):
            res[i] += q * sub[i]
    return res


class _Tables:
    """EV tabulas spēlētāja rokām pret konkrētu dīlera sadalījumu."""

    def __init__(self, dist, p):
        self.p = p
        stand = {}
        bust = dist[_BUST]
        bj = dist[_BJ]
        for t in range(2, 22):
            win = bust
            lose = bj
            for i in range(5):
                d = 17 + i
                if d < t:
                    win += dist[i]
                elif d > t:
                    lose += dist[i]
            stand[t] = win - lose
        self.stand_by_total = stand
        self._best = {}
        self._hit = {}
        self._double = {}

    def stand(self, low, ace):
        t = _total(low, ace)
        return -1.0 if t > 21 else self.stand_by_total[t]

    def best(self, low, ace):
        """Labākā EV, ja drīkst tikai HIT/STAND."""
        key = (low, ace)
        if key in self._best:
            return self._best[key]
        t = _total(low, ace)
        if t > 21:
            val = -1.0
        elif t == 21:
            val = self.stand_by_total[21]
        else:
            val = max(self.stand_by_total[t], self.hit(low, ace))
        self._best[key] = val
        return val

    def hit(self, low, ace):
        key = (low, ace)
        if key in self._hit:
            return self._hit[key]
        ev = 0.0
        p = self.p
        for v in _VALUES:
            q = p[v]
            if q <= 0.0:
                continue
            nlow = low + (1 if v == 11 else v)
            nace = ace or v == 11
            ev += q * (-1.0 if nlow > 21 else self.best(nlow, nace))
        self._hit[key] = ev
        return ev

    def double(self, low, ace):
        key = (low, ace)
        if key in self._double:
            return self._double[key]
        ev = 0.0
        p = self.p
        for v in _VALUES:
            q = p[v]
            if q <= 0.0:
                continue
            ev += q * self.stand(low + (1 if v == 11 else v), ace or v == 11)
        ev *= 2.0
        self._double[key] = ev
        return ev

    def split(self, v, das=True):
        """EV dalīšanai (abas rokas kopā, vienību = sākotnējā likme)."""
        p = self.p
        low0 = 1 if v == 11 else v
        ace0 = v == 11
        ev = 0.0
        for c in _VALUES:
            q = p[c]
            if q <= 0.0:
                continue
            low = low0 + (1 if c == 11 else c)
            ace = ace0 or c == 11
            if v == 11:  # dalītie dūži: tikai viena kārts
                val = self.stand(low, ace)
            else:
                val = self.best(low, ace)
                if das:
                    val = max(val, self.double(low, ace))
            ev += q * val
        return 2.0 * ev


def _action_evs(hand, up_value, p, can_double, can_split):
    tables = _Tables(_dealer_dist(up_value, p), p)
    low, ace = _hand_state(hand)
    evs = {"STAND": tables.stand(low, ace)}
    if _total(low, ace) < 21:
        evs["HIT"] = tables.hit(low, ace)
    if can_double and len(hand) == 2:
        evs["DOUBLE"] = tables.double(low, ace)
    if can_split and len(hand) == 2:
        v1, v2 = _card_value(hand[0]), _card_value(hand[1])
        if v1 == v2:
            evs["SPLIT"] = tables.split(v1)
    return evs


def _round_edge(p):
    """Sagaidāmā partijas peļņa uz 1 likmes vienību pie sastāva `p`."""
    total = 0.0
    for up in _VALUES:
        pu = p[up]
        if pu <= 0.0:
            continue
        dist = _dealer_dist(up, p)
        tables = _Tables(dist, p)
        split_cache = {}
        ev_up = 0.0
        for i, c1 in enumerate(_VALUES):
            q1 = p[c1]
            if q1 <= 0.0:
                continue
            for c2 in _VALUES[i:]:
                q2 = p[c2]
                if q2 <= 0.0:
                    continue
                prob = q1 * q2 * (1 if c1 == c2 else 2)
                if (c1 == 11 and c2 == 10) or (c1 == 10 and c2 == 11):
                    ev = 1.5 * (1.0 - dist[_BJ])
                else:
                    low = (1 if c1 == 11 else c1) + (1 if c2 == 11 else c2)
                    ace = c1 == 11 or c2 == 11
                    ev = max(tables.best(low, ace), tables.double(low, ace))
                    if c1 == c2:
                        if c1 not in split_cache:
                            split_cache[c1] = tables.split(c1)
                        ev = max(ev, split_cache[c1])
                ev_up += prob * ev
        total += pu * ev_up
    return total


# ---------------------------------------------------------------------------
# Rezerves stratēģija (ja kaut kas noiet greizi)
# ---------------------------------------------------------------------------

def _fallback_action(hand, dealer_upcard, can_double):
    low, ace = _hand_state(hand)
    t = _total(low, ace)
    up = _card_value(dealer_upcard)
    soft = ace and low + 10 <= 21
    if soft:
        if t >= 19:
            return "STAND"
        if t == 18:
            return "STAND" if up <= 8 else "HIT"
        return "HIT"
    if t >= 17:
        return "STAND"
    if t >= 13:
        return "STAND" if up <= 6 else "HIT"
    if t == 12:
        return "STAND" if 4 <= up <= 6 else "HIT"
    if t == 11 and can_double and up <= 9:
        return "DOUBLE"
    if t == 10 and can_double and up <= 9:
        return "DOUBLE"
    return "HIT"


# ---------------------------------------------------------------------------
# Turnīra API
# ---------------------------------------------------------------------------

def _choose_bet(edge, bankroll):
    """Likmes lielums atkarībā no aprēķinātās priekšrocības."""
    edge += _EDGE_OFFSET
    if edge <= 0.0:
        return _BASE_BET
    frac = min(1.0, edge / _EDGE_FULL)
    return int(round(_BASE_BET + frac * (_MAX_BET - _BASE_BET)))


def place_bet(bankroll, history, decks_remaining):
    max_allowed = max(_MIN_BET, min(_MAX_BET, int(bankroll)))
    try:
        total_cards = len(history) + int(round(float(decks_remaining) * 52))
        decks = int(round(total_cards / 52.0))
        if decks >= 1:
            _state["decks"] = decks
        p = _remaining_probs(history)
        edge = _round_edge(p)
        bet = _choose_bet(edge, bankroll)
    except Exception:
        bet = _MIN_BET
    return int(max(_MIN_BET, min(max_allowed, bet)))


def decide_action(hand, dealer_upcard, history, can_double, can_split):
    try:
        p = _remaining_probs(history)
        evs = _action_evs(hand, _card_value(dealer_upcard), p, can_double, can_split)
        # Pie vienādas EV priekšroka mazāk riskantai darbībai.
        order = ("STAND", "HIT", "DOUBLE", "SPLIT")
        best = "STAND"
        best_ev = evs["STAND"]
        for action in order[1:]:
            if action in evs and evs[action] > best_ev + 1e-12:
                best, best_ev = action, evs[action]
        return best
    except Exception:
        try:
            return _fallback_action(hand, dealer_upcard, can_double)
        except Exception:
            return "STAND"


if __name__ == "__main__":
    import time

    start = time.perf_counter()
    edge = _round_edge(_remaining_probs([], 4))
    print("Full shoe edge: %.4f%% (%.1f ms)"
          % (edge * 100, (time.perf_counter() - start) * 1000))
    start = time.perf_counter()
    action = decide_action(["8S", "8D"], "TC", ["8S", "8D", "TC"], True, True)
    print("8,8 vs T ->", action, "(%.1f ms)" % ((time.perf_counter() - start) * 1000))
    print("11 vs 6 ->", decide_action(["5S", "6D"], "6C", ["5S", "6D", "6C"], True, False))
    print("A,7 vs 9 ->", decide_action(["AS", "7D"], "9C", ["AS", "7D", "9C"], True, False))
    print("Bet (empty history):", place_bet(1000, [], 4.0))
