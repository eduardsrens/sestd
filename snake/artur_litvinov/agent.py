"""Turnīra aģents: iemācīta Q tabula + pazīmes.

Importējot nekas netrenējas: tabula tiek ielādēta no blakus esošā q_table.json.
Aģentā nav ne ceļa meklēšanas, ne ar roku rakstītas stratēģijas: darbību izvēlas
tikai pēc Q vērtībām, ko čūska iemācījās treniņā (train.py).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from snake_env import ACTIONS, DIRECTIONS, basic_features

AGENT_NAME = "Artur Litvinov Q"
TABLE_PATH = Path(__file__).resolve().parent / "q_table.json"


def _sign(x):
    return (x > 0) - (x < 0)


def free_space(view, cell, limit):
    """Cik brīvu šūnu (līdz `limit`) ir sasniedzamas no `cell`, ja galva tur pārvietojas.

    Tā ir tikai pazīme "vai aiz stūra ir strupceļš": tā nesaka, kurp iet pie ābola.
    """
    blocked = set(view.walls)
    blocked.update(view.snake[:-1])  # aste pavirzīsies
    if cell in blocked or not (0 <= cell[0] < view.height and 0 <= cell[1] < view.width):
        return 0
    seen, stack = {cell}, [cell]
    while stack and len(seen) < limit:
        r, c = stack.pop()
        for dr, dc in DIRECTIONS:
            nxt = (r + dr, c + dc)
            if (nxt not in seen and nxt not in blocked
                    and 0 <= nxt[0] < view.height and 0 <= nxt[1] < view.width):
                seen.add(nxt)
                stack.append(nxt)
    return len(seen)


def state_key(view, mode="full"):
    """Stāvokļa atslēga Q tabulai.

    basic    — 11 `basic_features` bitu (bāzes aģents);
    relative — 3 briesmas + ābola puse attiecībā pret galvas virzienu (priekšā/aizmugurē, pa labi/kreisi);
    full     — relative + 3 "strupceļa" biti: vai pēc gājiena čūskai pietiek vietas.
    """
    basic = basic_features(view)
    if mode == "basic":
        return "".join(map(str, basic))

    danger = basic[:3]
    (hr, hc), (fr, fc) = view.snake[0], view.food or view.snake[0]
    fwd_r, fwd_c = DIRECTIONS[view.direction]
    right_r, right_c = DIRECTIONS[(view.direction + 1) % 4]
    ahead = _sign((fr - hr) * fwd_r + (fc - hc) * fwd_c) + 1   # 0 aiz, 1 līmenī, 2 priekšā
    side = _sign((fr - hr) * right_r + (fc - hc) * right_c) + 1  # 0 pa kreisi, 1 taisni, 2 pa labi
    key = "".join(map(str, danger)) + f"{ahead}{side}"
    if mode == "relative":
        return key

    need = len(view.snake)
    traps = []
    for action, deadly in zip(ACTIONS, danger):
        if deadly:
            traps.append(0)
            continue
        turn = (0, 1, -1)[action]
        dr, dc = DIRECTIONS[(view.direction + turn) % 4]
        traps.append(int(free_space(view, (hr + dr, hc + dc), need) < need))
    return key + "".join(map(str, traps))


def best_action(q_values):
    """Darbība ar lielāko Q vērtību (vienādām vērtībām — pirmā)."""
    return max(ACTIONS, key=lambda a: q_values[a])


def load_table(path=TABLE_PATH):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["mode"], data["q"]


try:
    MODE, Q = load_table()
except FileNotFoundError:   # tabula vēl nav iemācīta (train.py vēl nav palaists)
    MODE, Q = "full", {}

_UNSEEN = (0.0, 0.0, 0.0)


def act(view):
    return best_action(Q.get(state_key(view, MODE), _UNSEEN))
