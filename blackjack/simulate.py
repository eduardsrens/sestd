"""Montekarlo turnira simulators bota likmes politikas noskanosanai (izstrades riks).

Atkarto tournament.py noteikumus bez GUI. Vairakas mana bota variantes sez pie
viena galda ar pretinieku lauku; katru varianti salidzina tikai ar pretiniekiem.

Lietosana:  python simulate.py [turniru_skaits] [procesu_skaits]
"""

import importlib.util
import multiprocessing as mp
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RANKS = "23456789TJQKA"
SUITS = "HDCS"
ROUNDS = 100
START = 1000
DECKS = 4
CUT = 75


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def hand_value(hand):
    total = aces = 0
    for c in hand:
        r = c[:-1]
        if r == "A":
            total += 11
            aces += 1
        elif r in "TJQK":
            total += 10
        else:
            total += int(r)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def is_natural(hand, was_split=False):
    return not was_split and len(hand) == 2 and hand_value(hand) == 21


def cval(c):
    r = c[:-1]
    return 11 if r == "A" else 10 if r in "TJQK" else int(r)


# ------------------------------------------------------------------ pretinieki
def basic_action(hand, up, can_double, can_split):
    u = cval(up)
    t = hand_value(hand)
    vals = [cval(c) for c in hand]
    soft = 11 in vals and sum(1 if v == 11 else v for v in vals) + 10 == t
    if can_split and len(hand) == 2 and vals[0] == vals[1]:
        v = vals[0]
        if v in (11, 8):
            return "SPLIT"
        if v == 9 and u not in (7, 10, 11):
            return "SPLIT"
        if v in (2, 3, 7) and u <= 7:
            return "SPLIT"
        if v == 6 and u <= 6:
            return "SPLIT"
        if v == 4 and u in (5, 6):
            return "SPLIT"
    if soft:
        if can_double and len(hand) == 2:
            if t in (13, 14) and u in (5, 6):
                return "DOUBLE"
            if t in (15, 16) and u in (4, 5, 6):
                return "DOUBLE"
            if t in (17, 18) and 3 <= u <= 6:
                return "DOUBLE"
        if t >= 19 or (t == 18 and u <= 8):
            return "STAND"
        return "HIT"
    if can_double and len(hand) == 2:
        if t == 11 and u <= 10:
            return "DOUBLE"
        if t == 10 and u <= 9:
            return "DOUBLE"
        if t == 9 and 3 <= u <= 6:
            return "DOUBLE"
    if t >= 17:
        return "STAND"
    if t >= 13:
        return "STAND" if u <= 6 else "HIT"
    if t == 12:
        return "STAND" if 4 <= u <= 6 else "HIT"
    return "HIT"


class Opp:
    def __init__(self, name, bet_fn):
        self.name = name
        self.bet_fn = bet_fn
        self.last = None

    def place_bet(self, bankroll, history, decks_remaining):
        return self.bet_fn(self, bankroll, history, decks_remaining)

    def decide_action(self, hand, up, history, cd, cs):
        return basic_action(hand, up, cd, cs)


def hilo_tc(history, decks_remaining):
    rc = 0
    for c in history:
        v = cval(c)
        rc += 1 if v <= 6 else -1 if v >= 10 else 0
    return rc / max(0.5, decks_remaining)


def flat(n):
    return lambda self, b, h, d: n


def hilo(unit, cap=200):
    return lambda self, b, h, d: max(10, min(cap, int(unit * (hilo_tc(h, d) - 0.5)))) if hilo_tc(h, d) > 1 else 10


def make_field():
    return [
        Opp("flat10", flat(10)),
        Opp("flat50", flat(50)),
        Opp("flat100", flat(100)),
        Opp("flat200", flat(200)),
        Opp("hilo40", hilo(40)),
        Opp("hilo100", hilo(100)),
        Opp("hilo_base50", lambda s, b, h, d: 200 if hilo_tc(h, d) >= 2 else 50),
        Opp("rand", lambda s, b, h, d: random.randint(10, 200)),
    ]


# ------------------------------------------------------------------ dzinejs
class Player:
    def __init__(self, name, mod):
        self.name, self.mod = name, mod
        self.bankroll = START
        self.hands = []


def play_round(players, state):
    active = [p for p in players if p.bankroll >= 10]
    if not active:
        return False
    shoe_size = DECKS * 52
    cut_size = int(shoe_size * (1 - CUT / 100))
    if len(state["shoe"]) < max(6 * len(active) + 10, cut_size):  # sim: lielam galdam
        state["shoe"] = [r + s for _ in range(DECKS) for s in SUITS for r in RANKS]
        random.shuffle(state["shoe"])
        state["history"] = []
    shoe, hist = state["shoe"], state["history"]

    def draw(visible=True):
        c = shoe.pop()
        if visible:
            hist.append(c)
        return c

    for p in active:
        mx = min(200, int(p.bankroll))
        try:
            bet = p.mod.place_bet(int(p.bankroll), list(hist), len(shoe) / 52)
            if isinstance(bet, bool) or not isinstance(bet, int):
                raise ValueError
            bet = max(10, min(mx, bet))
        except Exception:
            bet = 10
        p.bankroll -= bet
        p.hands = [{"cards": [], "bet": bet, "done": False, "was_split": False, "split_used": False}]
    dealer = []
    for _ in range(2):
        for p in active:
            p.hands[0]["cards"].append(draw())
        dealer.append(draw(len(dealer) == 0))

    for p in active:
        i = 0
        while i < len(p.hands):
            h = p.hands[i]
            if is_natural(h["cards"]):
                h["done"] = True
                i += 1
                continue
            while not h["done"]:
                cd = len(h["cards"]) == 2 and p.bankroll >= h["bet"]
                pair = len(h["cards"]) == 2 and hand_value([h["cards"][0]]) == hand_value([h["cards"][1]])
                cs = pair and not h["split_used"] and p.bankroll >= h["bet"]
                try:
                    a = p.mod.decide_action(list(h["cards"]), dealer[0], list(hist), cd, cs)
                    if a not in ("HIT", "STAND", "DOUBLE", "SPLIT"):
                        a = "STAND"
                    if (a == "DOUBLE" and not cd) or (a == "SPLIT" and not cs):
                        a = "STAND"
                except Exception:
                    a = "STAND"
                if a == "HIT":
                    h["cards"].append(draw())
                    if hand_value(h["cards"]) >= 21:
                        h["done"] = True
                elif a == "DOUBLE":
                    p.bankroll -= h["bet"]
                    h["bet"] *= 2
                    h["cards"].append(draw())
                    h["done"] = True
                elif a == "SPLIT":
                    c1, c2 = h["cards"]
                    p.bankroll -= h["bet"]
                    h["cards"] = [c1, draw()]
                    h["split_used"] = h["was_split"] = True
                    h2 = {"cards": [c2, draw()], "bet": h["bet"], "done": False,
                          "was_split": True, "split_used": True}
                    p.hands.insert(i + 1, h2)
                    h["done"] = hand_value(h["cards"]) >= 21 or c1[:-1] == "A"
                    h2["done"] = hand_value(h2["cards"]) >= 21 or c2[:-1] == "A"
                else:
                    h["done"] = True
            i += 1
    hist.append(dealer[1])
    while hand_value(dealer) < 17:
        dealer.append(draw())
    dt = hand_value(dealer)
    dn = is_natural(dealer)
    for p in active:
        for h in p.hands:
            t = hand_value(h["cards"])
            nat = is_natural(h["cards"], h["was_split"])
            if t > 21:
                pay = 0
            elif nat and dn:
                pay = h["bet"]
            elif nat:
                pay = h["bet"] * 2.5
            elif dn:
                pay = 0
            elif dt > 21 or t > dt:
                pay = h["bet"] * 2
            elif t == dt:
                pay = h["bet"]
            else:
                pay = 0
            p.bankroll += pay
        p.hands = []
    return True


# ------------------------------------------------------------------ manas variantes
VARIANTS = {
    # nosaukums: (_BASE_BET, _EDGE_FULL, _EDGE_OFFSET)
    "flat10_ev": (10, 1e9, 0.0),
    "ramp_1.0%": (10, 0.010, 0.0),
    "ramp_0.5%": (10, 0.005, 0.0),
    "ramp_2.0%": (10, 0.020, 0.0),
    "step_max": (10, 1e-9, 0.0),
    "base50_r1%": (50, 0.010, 0.0),
    "base100_r1%": (100, 0.010, 0.0),
    "always200": (200, 1e-9, 1.0),
    "max_if>-0.5%": (10, 1e-9, 0.005),
    "max_if>-1.0%": (10, 1e-9, 0.010),
    "max_if>-1.5%": (10, 1e-9, 0.015),
}


class Variant:
    """Mana bota kopija ar citiem likmes parametriem; edge kesots pa vestures garumu."""

    def __init__(self, bot, params, cache):
        self.bot, self.params, self.cache = bot, params, cache

    def place_bet(self, bankroll, history, decks_remaining):
        bot = self.bot
        key = (len(history), tuple(history[-3:]))
        if key not in self.cache:
            bot._state["decks"] = round((len(history) + decks_remaining * 52) / 52)
            self.cache.clear()
            self.cache[key] = bot._round_edge(bot._remaining_probs(history))
        edge = self.cache[key]
        bot._BASE_BET, bot._EDGE_FULL, bot._EDGE_OFFSET = self.params
        bet = bot._choose_bet(edge, bankroll)
        return int(max(10, min(min(200, int(bankroll)), bet)))

    def decide_action(self, *a):
        return self.bot.decide_action(*a)


def run_batch(args):
    try:
        return _run_batch(args)
    except MemoryError:
        return None


def _run_batch(args):
    n, seed = args
    random.seed(seed)
    bot = load_module(ROOT / "artur_litvinov" / "bot.py", "mybot")
    wins = {k: [0.0, 0.0, 0.0] for k in VARIANTS}
    finals = {k: 0.0 for k in VARIANTS}
    opp_wins = {}
    calib = [[0.0, 0.0, 0] for _ in range(8)]  # edge grupas: sum edge, sum result, n
    for _ in range(n):
        cache = {}
        players = [Player(k, Variant(bot, v, cache)) for k, v in VARIANTS.items()]
        field = [Player(o.name, o) for o in make_field()]
        allp = players + field
        random.shuffle(allp)
        state = {"shoe": [], "history": []}
        for _ in range(ROUNDS):
            if not play_round(allp, state):
                break
        sub3 = random.sample(field, 3)
        h2h = [p for p in field if p.name == "flat10"]
        for p in players:
            finals[p.name] += p.bankroll
            for j, group in enumerate((field, sub3, h2h)):
                best_opp = max(o.bankroll for o in group)
                if p.bankroll > best_opp:
                    wins[p.name][j] += 1
                elif p.bankroll == best_opp:
                    wins[p.name][j] += 0.5
        top = max(field, key=lambda p: p.bankroll)
        opp_wins[top.name] = opp_wins.get(top.name, 0) + 1
    return wins, finals, opp_wins


def main():
    total = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else max(1, mp.cpu_count() - 1)
    chunk = max(1, total // (procs * 4))
    jobs = [(chunk, 1000 + i) for i in range((total + chunk - 1) // chunk)]
    n = chunk * len(jobs)
    wins = {k: [0.0, 0.0, 0.0] for k in VARIANTS}
    finals = {k: 0.0 for k in VARIANTS}
    opp = {}
    done_jobs = 0
    with mp.Pool(procs, maxtasksperchild=1) as pool:
        for res in pool.imap_unordered(run_batch, jobs):
            if res is None:
                continue
            done_jobs += 1
            w, f, o = res
            for k in VARIANTS:
                for j in range(3):
                    wins[k][j] += w[k][j]
                finals[k] += f[k]
            for k, v in o.items():
                opp[k] = opp.get(k, 0) + v
    n = chunk * done_jobs
    print(f"{n} turniri, lauks: {len(make_field())} pretinieki")
    print(f"{'variante':<15}{'vs 8 %':>8}{'vs 3 %':>8}{'vs flat10 %':>13}{'vid. cipi':>11}")
    for k in VARIANTS:
        w = [100 * x / n for x in wins[k]]
        print(f"{k:<15}{w[0]:>8.1f}{w[1]:>8.1f}{w[2]:>13.1f}{finals[k] / n:>11.1f}")
    print("Labakais pretinieks:", {k: round(100 * v / n, 1) for k, v in sorted(opp.items(), key=lambda x: -x[1])})


if __name__ == "__main__":
    main()
