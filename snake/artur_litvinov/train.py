"""Pilnais treniņš: visi eksperimenti, novērtēšana un q_table.json saglabāšana.

    python train.py          # ~5–10 min, eksperimenti rit paralēli
    python report.py         # pēc tam: report/report.html

Treniņa spēles lieto sēklas no 1000 (turnīrs lieto 42–61), ε izvēlēm seed=42.
Rezultāti: q_table.json (labākais aģents) un report/results.json (atskaitei).
"""
import json
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from qlearn import (EVAL_SEEDS, SEED, TRAIN_SEED_START, QLearner, all_maps,  # noqa: E402
                    map_names, play_game, random_game)

GAMES = 6000
SNAPSHOTS = (10, 100, 1000)
DEATH_SEEDS = range(5000, 5100)   # 100 spēles katrā kartē nāves iemesliem un siltumkartei
VAL_SEEDS = range(3000, 3010)     # validācija kontrolpunktu izvēlei (nav ne treniņā, ne turnīrā)
VAL_EVERY = 250
BEST = "E6"
BASE = "E1"

_DECAY = dict(eps_start=1.0, eps_end=0.01, eps_decay=0.995)
EXPERIMENTS = [
    dict(id="E1", name="Bāzes: basic_features, karte_1, ε = 0,1",
         mode="basic", maps=["karte_1"], alpha=0.1, gamma=0.9, eps_start=0.1, eps_end=0.1, eps_decay=1.0),
    dict(id="E2", name="+ ε samazināšana 1 → 0,01",
         mode="basic", maps=["karte_1"], alpha=0.1, gamma=0.9, **_DECAY),
    dict(id="E3", name="+ relatīvās pazīmes (ābols pret galvas virzienu)",
         mode="relative", maps=["karte_1"], alpha=0.1, gamma=0.9, **_DECAY),
    dict(id="E4", name="+ strupceļa pazīmes",
         mode="full", maps=["karte_1"], alpha=0.1, gamma=0.9, **_DECAY),
    dict(id="E5", name="+ treniņš visās 3 kartēs",
         mode="full", maps=None, alpha=0.1, gamma=0.9, **_DECAY),
    dict(id="E6", name="+ γ = 0,95",
         mode="full", maps=None, alpha=0.1, gamma=0.95, **_DECAY),
    dict(id="E7", name="+ atalgojuma veidošana (±0,1 par tuvošanos ābolam)",
         mode="full", maps=None, alpha=0.1, gamma=0.95, shaping=True, **_DECAY),
]


def learner_for(exp):
    keys = ("mode", "alpha", "gamma", "eps_start", "eps_end", "eps_decay", "shaping")
    return QLearner(seed=SEED, **{k: exp[k] for k in keys if k in exp})


def evaluate(policy_game, maps, seeds):
    """Vidējie āboli katrā kartē + nāves iemesli un nāves šūnas."""
    means, deaths = {}, {}
    for m in maps:
        results = [policy_game(m, s) for s in seeds]
        means[m] = sum(r["score"] for r in results) / len(results)
        deaths[m] = results
    return means, deaths


def summarize_deaths(results):
    reasons, cells = {}, {}
    for r in results:
        reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        if r["cell"] is not None:
            key = f"{r['cell'][0]},{r['cell'][1]}"
            cells[key] = cells.get(key, 0) + 1
    return {"reasons": reasons, "cells": cells}


def run_experiment(exp):
    started = time.time()
    exp = dict(exp, maps=exp["maps"] or map_names())
    learner = learner_for(exp)
    scores, snapshots, validation = [], {}, []
    best_val, best_table = -1.0, None
    for game in range(GAMES):
        result = play_game(learner, exp["maps"][game % len(exp["maps"])], TRAIN_SEED_START + game)
        scores.append(result["score"])
        if game + 1 in SNAPSHOTS:
            snapshots[game + 1] = learner.table()
        if (game + 1) % VAL_EVERY == 0:
            # kontrolpunkts: tabulas kopija, novērtēta bez izpētes tikai treniņa kartēs
            frozen = QLearner(mode=learner.mode)
            frozen.q = {k: list(v) for k, v in learner.q.items()}
            val = sum(play_game(frozen, m, s, train=False)["score"]
                      for m in exp["maps"] for s in VAL_SEEDS) / (len(exp["maps"]) * len(VAL_SEEDS))
            validation.append((game + 1, val))
            if val > best_val:
                best_val, best_table = val, frozen
    learner = best_table   # labākais kontrolpunkts pēc validācijas
    greedy = lambda m, s: play_game(learner, m, s, train=False)  # noqa: E731
    means, _ = evaluate(greedy, all_maps(), EVAL_SEEDS)
    out = {"id": exp["id"], "name": exp["name"], "config": {k: v for k, v in exp.items() if k not in ("id", "name")},
           "scores": scores, "validation": validation,
           "best_checkpoint": max(validation, key=lambda v: v[1])[0], "eval": means, "table": learner.table(), "states": len(learner.q),
           "seconds": round(time.time() - started, 1)}
    if exp["id"] in (BEST, BASE):
        _, deaths = evaluate(greedy, all_maps(), DEATH_SEEDS)
        out["deaths"] = {m: summarize_deaths(r) for m, r in deaths.items()}
        out["snapshots"] = snapshots
    return out


def run_random():
    rng = random.Random(SEED)
    play = lambda m, s: random_game(m, s, rng)  # noqa: E731
    means, _ = evaluate(play, all_maps(), EVAL_SEEDS)
    _, deaths = evaluate(play, all_maps(), DEATH_SEEDS)
    return {"id": "R", "name": "Nejaušais aģents", "eval": means,
            "deaths": {m: summarize_deaths(r) for m, r in deaths.items()}}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    started = time.time()
    with Pool(min(len(EXPERIMENTS) + 1, 8)) as pool:
        random_job = pool.apply_async(run_random)
        experiments = pool.map(run_experiment, EXPERIMENTS)
        baseline_random = random_job.get()

    best = next(e for e in experiments if e["id"] == BEST)
    (HERE / "q_table.json").write_text(json.dumps(best["table"], indent=1, ensure_ascii=False), encoding="utf-8")
    results = {"games": GAMES, "maps": all_maps(), "trained_maps": map_names(), "best": BEST, "base": BASE,
               "random": baseline_random, "experiments": experiments}
    (HERE / "report").mkdir(exist_ok=True)
    (HERE / "report" / "results.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")

    maps = all_maps()
    print(f"{'':<5}{'eksperiments':<52}" + "".join(f"{m:>14}" for m in maps) + f"{'vid. 3 kartēs':>15}")
    for e in [baseline_random] + experiments:
        avg = sum(e["eval"][m] for m in map_names()) / len(map_names())
        print(f"{e['id']:<5}{e['name'][:50]:<52}" + "".join(f"{e['eval'][m]:>14.1f}" for m in maps) + f"{avg:>15.1f}")
    print(f"\nq_table.json ← {BEST} ({len(best['table']['q'])} stāvokļi). Kopā {time.time() - started:.0f} s.")


if __name__ == "__main__":
    main()
