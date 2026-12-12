"""IMDB filmu atsauksmju sentimenta klasifikators.

Palaišana (no repozitorija saknes vai no šīs mapes):
    python imdb/artur_litvinov/sentiment.py               # pilns darbs: eksperimenti + atskaite
    python imdb/artur_litvinov/sentiment.py --interactive  # tikai savu atsauksmju pārbaude
    python imdb/artur_litvinov/sentiment.py --show         # papildus parāda grafikus uz ekrāna

Rezultāti tiek saglabāti mapē imdb/artur_litvinov/report/.
"""
from __future__ import annotations

import argparse
import html
import random
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import joblib
import matplotlib
import numpy as np

HERE = Path(__file__).resolve().parent
IMDB_DIR = HERE.parent
REPORT_DIR = HERE / "report"
MODEL_FILE = HERE / "model.joblib"

# load_data.py atrodas mapē imdb/ — pievienojam to ceļam
sys.path.insert(0, str(IMDB_DIR))
from load_data import get_imdb_data  # noqa: E402

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    ConfusionMatrixDisplay,
    PrecisionRecallDisplay,
    RocCurveDisplay,
    accuracy_score,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import train_test_split  # noqa: E402
from sklearn.naive_bayes import MultinomialNB  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

RANDOM_STATE = 42
LABELS = ["Negatīva (0)", "Pozitīva (1)"]
GREEN = "#2e9d4f"
RED = "#d1453b"

# Noliegumi, kurus NEDRĪKST izmest kā stop-vārdus — tie apgriež sentimentu
NEGATIONS = {"not", "no", "nor", "never", "nothing", "none", "nobody", "neither", "nowhere",
             "cannot", "without", "against", "very", "too", "few", "less", "least",
             "more", "most", "much", "only", "but", "however", "although"}
STOP_WORDS_SAFE = sorted(ENGLISH_STOP_WORDS - NEGATIONS)


# ---------------------------------------------------------------------------
# 1. solis: teksta attīrīšana
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Noņem HTML tagus (<br />), atkodē HTML entītijas, pārvērš mazajos burtos, saspiež atstarpes."""
    text = html.unescape(text)
    text = TAG_RE.sub(" ", text)
    text = text.lower()
    text = SPACE_RE.sub(" ", text).strip()
    return text


def show_samples(texts, labels, n=4):
    print("\n=== 1. solis: nejauši treniņa ieraksti (pirms un pēc attīrīšanas) ===")
    rng = random.Random(RANDOM_STATE)
    for i in rng.sample(range(len(texts)), n):
        raw = texts[i]
        print(f"\n--- #{i}  label={labels[i]} ({LABELS[labels[i]]}) ---")
        print("PIRMS:", raw[:300].replace("\n", " "), "...")
        print("PĒC:  ", clean_text(raw)[:300], "...")


# ---------------------------------------------------------------------------
# 2.–3. solis: modeļi un eksperimenti
# ---------------------------------------------------------------------------
@dataclass
class Result:
    name: str
    accuracy: float
    f1: float
    n_features: int
    seconds: float


def make_pipeline(clf, **vec_params) -> Pipeline:
    return Pipeline([("tfidf", TfidfVectorizer(**vec_params)), ("clf", clf)])


_LR_HAS_ALPHA = "alpha" in LogisticRegression().get_params()  # sklearn >= 1.10: alpha = 1/C


def lr(C=1.0):
    """Loģistiskā regresija; C — regularizācijas apgrieztais stiprums (lielāks C = vājāka regularizācija)."""
    reg = {"alpha": 1.0 / C} if _LR_HAS_ALPHA else {"C": C}
    return LogisticRegression(max_iter=3000, **reg)


def tune_C(X, y, vec_params, grid=(1.0, 4.0, 10.0, 30.0)) -> float:
    """Izvēlas C tikai uz treniņa kopas daļas (validācija), testa kopu neaiztiekot."""
    X_tr, X_val, y_tr, y_val = train_test_split(X, y, test_size=0.2, random_state=RANDOM_STATE,
                                                stratify=y)
    best_C, best_acc = grid[0], -1.0
    for C in grid:
        acc = accuracy_score(y_val, make_pipeline(lr(C), **vec_params).fit(X_tr, y_tr).predict(X_val))
        print(f"   validācija C={C:<5} accuracy={acc:.4f}")
        if acc > best_acc:
            best_C, best_acc = C, acc
    return best_C


TUNED_VEC = dict(ngram_range=(1, 2), min_df=2, max_df=0.9, sublinear_tf=True)


def run_experiments(X_train, y_train, X_test, y_test):
    print("\n=== 2.–3. solis: bāzes modelis un eksperimenti ===")
    experiments = [
        ("Baseline\n1-gram, 5k", lr(), dict(ngram_range=(1, 1), max_features=5000)),
        ("+Bigrams\n1-2, 5k", lr(), dict(ngram_range=(1, 2), max_features=5000)),
        ("Vārdnīca\n20k", lr(), dict(ngram_range=(1, 2), max_features=20000)),
        ("Vārdnīca\n50k", lr(), dict(ngram_range=(1, 2), max_features=50000)),
        ("min_df=2\nbez limita", lr(), dict(ngram_range=(1, 2), min_df=2)),
        ("Stop-vārdi\n'english'", lr(), dict(ngram_range=(1, 2), min_df=2, stop_words="english")),
        ("Stop-vārdi\nbez noliegumiem", lr(),
         dict(ngram_range=(1, 2), min_df=2, stop_words=STOP_WORDS_SAFE)),
        ("Naive Bayes\n1-2, min_df=2", MultinomialNB(alpha=0.1), dict(ngram_range=(1, 2), min_df=2)),
        ("LinearSVC\n1-2, min_df=2", LinearSVC(C=0.5), dict(ngram_range=(1, 2), min_df=2)),
    ]

    results: list[Result] = []
    for name, clf, vec in experiments:
        results.append(evaluate(name, make_pipeline(clf, **vec), X_train, y_train, X_test, y_test))

    print("\n-> Regularizācijas parametra C izvēle uzlabotajam modelim (tikai treniņa dati):")
    best_C = tune_C(X_train, y_train, TUNED_VEC)
    print(f"   izvēlētais C={best_C}")
    final = make_pipeline(lr(best_C), **TUNED_VEC)
    results.append(evaluate(f"Tuned LR\nsublinear, C={best_C:g}", final, X_train, y_train, X_test, y_test))
    return results, final


def evaluate(name, model, X_train, y_train, X_test, y_test) -> Result:
    t0 = time.time()
    model.fit(X_train, y_train)
    pred = model.predict(X_test)
    r = Result(name, accuracy_score(y_test, pred), f1_score(y_test, pred),
               len(model.named_steps["tfidf"].vocabulary_), time.time() - t0)
    print(f"{name.replace(chr(10), ' '):<38} acc={r.accuracy:.4f}  F1={r.f1:.4f}  "
          f"pazīmes={r.n_features:>7}  {r.seconds:5.1f}s")
    return r


# ---------------------------------------------------------------------------
# 4. solis: interaktīvā pārbaude un kļūdu analīze
# ---------------------------------------------------------------------------
def predict_review(model, text: str) -> tuple[int, float]:
    """Atgriež (klase, pārliecība procentos)."""
    proba = model.predict_proba([clean_text(text)])[0]
    label = int(proba.argmax())
    return label, float(proba[label] * 100)


def interactive_loop(model):
    print("\n=== Interaktīvā pārbaude === (ievadi atsauksmi angļu valodā; tukša rinda — iziet)")
    while True:
        try:
            text = input("\nAtsauksme> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            break
        label, conf = predict_review(model, text)
        print(f"Prognoze: {LABELS[label]}   pārliecība: {conf:.1f}%")


def top_contributions(model, text: str, k=5):
    """Vārdi/frāzes, kas visvairāk ietekmēja konkrēto lēmumu (tfidf vērtība × svars)."""
    vec, clf = model.named_steps["tfidf"], model.named_steps["clf"]
    x = vec.transform([text])
    names = vec.get_feature_names_out()
    contrib = x.multiply(clf.coef_[0]).tocsr()
    idx, vals = contrib.indices, contrib.data
    order = np.argsort(vals)
    neg = [(names[idx[i]], vals[i]) for i in order[:k] if vals[i] < 0]
    pos = [(names[idx[i]], vals[i]) for i in order[::-1][:k] if vals[i] > 0]
    return pos, neg


def analyse_errors(model, X_test, X_test_raw, y_test, proba, n=3):
    print(f"\n=== 4. solis: {n} kļūdas ar vislielāko pārliecību ===")
    pred = (proba >= 0.5).astype(int)
    conf = np.maximum(proba, 1 - proba)
    wrong = np.where(pred != y_test)[0]
    worst = wrong[np.argsort(-conf[wrong])][:n]

    lines = ["# Kļūdas ar vislielāko pārliecību\n"]
    for rank, i in enumerate(worst, 1):
        pos, neg = top_contributions(model, X_test[i])
        fmt = lambda pairs: ", ".join(f"`{w}` ({v:+.2f})" for w, v in pairs) or "—"
        header = (f"## {rank}. Testa ieraksts #{i}: patiesā klase {LABELS[y_test[i]]}, "
                  f"prognoze {LABELS[pred[i]]} ar pārliecību {conf[i] * 100:.1f}%")
        print("\n" + header.lstrip("# "))
        print("Teksts:", X_test_raw[i][:600].replace("\n", " "), "...")
        print("Pozitīvie signāli:", fmt(pos))
        print("Negatīvie signāli:", fmt(neg))
        lines += [header, "", "> " + clean_text(X_test_raw[i]), "",
                  f"- Pozitīvie signāli: {fmt(pos)}", f"- Negatīvie signāli: {fmt(neg)}", ""]
    (REPORT_DIR / "errors.md").write_text("\n".join(lines), encoding="utf-8")
    return worst


# ---------------------------------------------------------------------------
# Grafiskā atskaite
# ---------------------------------------------------------------------------
def save(fig, name):
    path = REPORT_DIR / name
    fig.savefig(path, dpi=130, bbox_inches="tight")
    print(f"   saglabāts: {path.relative_to(HERE)}")


def plot_top_words(model, k=15):
    import matplotlib.pyplot as plt

    names = model.named_steps["tfidf"].get_feature_names_out()
    coef = model.named_steps["clf"].coef_[0]
    order = np.argsort(coef)
    idx = np.concatenate([order[:k], order[-k:]])
    fig, ax = plt.subplots(figsize=(9, 9))
    ax.barh(range(2 * k), coef[idx], color=[RED] * k + [GREEN] * k)
    ax.set_yticks(range(2 * k), names[idx])
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlabel("Svars loģistiskajā regresijā")
    ax.set_title(f"Top {k} negatīvie (sarkanā) un pozitīvie (zaļā) vārdi / frāzes")
    save(fig, "1_top_words.png")


def plot_confusion(y_test, pred):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5.5, 5))
    ConfusionMatrixDisplay(confusion_matrix(y_test, pred), display_labels=LABELS).plot(
        ax=ax, cmap="Blues", values_format="d", colorbar=False)
    tn, fp, fn, tp = confusion_matrix(y_test, pred).ravel()
    ax.set_title(f"Kļūdu matrica\nTN={tn}  FP={fp}  FN={fn}  TP={tp}")
    ax.set_xlabel("Prognozētā klase")
    ax.set_ylabel("Patiesā klase")
    save(fig, "2_confusion_matrix.png")


def plot_experiments(results: list[Result]):
    import matplotlib.pyplot as plt

    x = np.arange(len(results))
    fig, ax = plt.subplots(figsize=(14, 6))
    w = 0.38
    b1 = ax.bar(x - w / 2, [r.accuracy for r in results], w, label="Accuracy", color="#3b6fd1")
    b2 = ax.bar(x + w / 2, [r.f1 for r in results], w, label="F1", color="#e0a030")
    for bars in (b1, b2):
        ax.bar_label(bars, fmt="%.3f", fontsize=7, padding=2)
    ax.axhline(0.88, color="grey", ls="--", lw=1, label="Mērķis 88%")
    ax.set_xticks(x, [r.name for r in results], fontsize=8)
    lo = min(min(r.accuracy, r.f1) for r in results)
    ax.set_ylim(max(0.0, lo - 0.03), 1.0)
    ax.set_ylabel("Vērtība uz testa kopas")
    ax.set_title("Eksperimentu salīdzinājums")
    ax.legend(loc="upper left")
    save(fig, "3_experiments.png")


def plot_confidence_hist(y_test, proba):
    import matplotlib.pyplot as plt

    pred = (proba >= 0.5).astype(int)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bins = np.linspace(0, 1, 41)
    ax.hist(proba[pred == y_test], bins=bins, color=GREEN, alpha=0.75, label="Pareizas prognozes")
    ax.hist(proba[pred != y_test], bins=bins, color=RED, alpha=0.85, label="Kļūdainas prognozes")
    ax.set_yscale("log")
    ax.set_xlabel("Prognozētā pozitīvās klases varbūtība")
    ax.set_ylabel("Atsauksmju skaits (log)")
    ax.set_title("Modeļa pārliecības sadalījums")
    ax.legend()
    save(fig, "4_confidence_histogram.png")


def plot_roc_pr(y_test, proba):
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.8))
    RocCurveDisplay.from_predictions(y_test, proba, ax=a1, name="Tuned LR")
    a1.plot([0, 1], [0, 1], "k--", lw=0.8)
    a1.set_title("ROC līkne")
    PrecisionRecallDisplay.from_predictions(y_test, proba, ax=a2, name="Tuned LR")
    a2.set_title("Precision-Recall līkne")
    save(fig, "5_roc_pr.png")


def plot_length_effect(X_test_raw, y_test, pred):
    import matplotlib.pyplot as plt

    lengths = np.array([len(t.split()) for t in X_test_raw])
    edges = [0, 100, 150, 200, 300, 500, 800, np.inf]
    names = ["<100", "100–150", "150–200", "200–300", "300–500", "500–800", "800+"]
    bucket = np.digitize(lengths, edges[1:-1])
    acc, share_pos, counts = [], [], []
    for b in range(len(names)):
        m = bucket == b
        counts.append(int(m.sum()))
        acc.append(accuracy_score(y_test[m], pred[m]) if m.any() else np.nan)
        share_pos.append(y_test[m].mean() if m.any() else np.nan)

    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = np.arange(len(names))
    ax.bar(x, acc, color="#3b6fd1", label="Precizitāte (accuracy)")
    ax.plot(x, share_pos, "o-", color=GREEN, label="Pozitīvo atsauksmju īpatsvars")
    for xi, (a, c) in enumerate(zip(acc, counts)):
        ax.text(xi, 0.42, f"n={c}", ha="center", fontsize=8, color="white")
        ax.text(xi, a + 0.01, f"{a:.3f}", ha="center", fontsize=8)
    ax.set_xticks(x, names)
    ax.set_ylim(0.4, 1.08)
    ax.set_xlabel("Atsauksmes garums (vārdi)")
    ax.set_title("Atsauksmes garuma ietekme")
    ax.legend(loc="upper center", ncol=2, fontsize=8)
    save(fig, "6_length_effect.png")


def write_html_xray(model, X_test_raw, y_test, proba, indices):
    """Katrs vārds iekrāsots pēc tā unigrammas svara modelī."""
    vec, clf = model.named_steps["tfidf"], model.named_steps["clf"]
    weight = {w: clf.coef_[0][j] for w, j in vec.vocabulary_.items() if " " not in w}
    scale = np.percentile(np.abs(list(weight.values())), 99)
    token_re = re.compile(r"\b\w\w+\b")

    def colour(word):
        v = weight.get(word.lower(), 0.0)
        a = min(abs(v) / scale, 1.0) * 0.85
        rgb = "46,157,79" if v > 0 else "209,69,59"
        return f'<span style="background:rgba({rgb},{a:.2f})" title="{v:+.2f}">{html.escape(word)}</span>'

    blocks = []
    for i in indices:
        text = TAG_RE.sub(" ", html.unescape(X_test_raw[i]))
        parts, last = [], 0
        for m in token_re.finditer(text):
            parts.append(html.escape(text[last:m.start()]))
            parts.append(colour(m.group()))
            last = m.end()
        parts.append(html.escape(text[last:]))
        p = proba[i]
        pred = int(p >= 0.5)
        ok = "pareizi" if pred == y_test[i] else "KĻŪDA"
        blocks.append(
            f"<h2>Testa ieraksts #{i} — patiesā: {LABELS[y_test[i]]}, prognoze: {LABELS[pred]} "
            f"(P(pozitīva)={p:.3f}, {ok})</h2><p>{''.join(parts)}</p>")

    page = f"""<!DOCTYPE html>
<html lang="lv"><head><meta charset="utf-8"><title>Teksta rentgens</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2em auto;line-height:1.7}}
h2{{font-size:1rem;margin-top:2em}} span{{border-radius:3px;padding:0 1px}}</style></head>
<body><h1>Teksta "rentgens"</h1>
<p>Zaļš — vārds velk uz pozitīvu atsauksmi, sarkans — uz negatīvu. Jo spilgtāka krāsa,
jo lielāks svars. Uzbraucot ar peli, redzams svars. (Attēloti tikai atsevišķu vārdu svari;
modelis izmanto arī bigrammas.)</p>
{''.join(blocks)}
</body></html>"""
    path = REPORT_DIR / "7_text_xray.html"
    path.write_text(page, encoding="utf-8")
    print(f"   saglabāts: {path.relative_to(HERE)}")


def write_results_md(results: list[Result]):
    rows = ["| # | Eksperiments | Accuracy | F1 | Pazīmju skaits |", "|---|---|---|---|---|"]
    for i, r in enumerate(results, 1):
        rows.append(f"| {i} | {r.name.replace(chr(10), ', ')} | {r.accuracy:.4f} | {r.f1:.4f} | "
                    f"{r.n_features} |")
    (REPORT_DIR / "results.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="IMDB sentimenta klasifikators")
    parser.add_argument("--interactive", action="store_true",
                        help="tikai interaktīvā pārbaude (izmanto saglabāto modeli)")
    parser.add_argument("--show", action="store_true", help="parādīt grafikus uz ekrāna")
    args = parser.parse_args()
    if not args.show:
        matplotlib.use("Agg")

    if args.interactive and MODEL_FILE.exists():
        interactive_loop(joblib.load(MODEL_FILE))
        return

    train_raw, y_train, test_raw, y_test = get_imdb_data()
    y_train, y_test = np.array(y_train), np.array(y_test)
    X_train = [clean_text(t) for t in train_raw]
    X_test = [clean_text(t) for t in test_raw]

    if args.interactive:  # modelis vēl nav saglabāts — uztrenē tikai gala modeli
        model = make_pipeline(lr(10.0), **TUNED_VEC).fit(X_train, y_train)
        joblib.dump(model, MODEL_FILE)
        interactive_loop(model)
        return

    REPORT_DIR.mkdir(exist_ok=True)
    show_samples(train_raw, y_train)
    results, model = run_experiments(X_train, y_train, X_test, y_test)
    joblib.dump(model, MODEL_FILE)
    write_results_md(results)

    proba = model.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    worst = analyse_errors(model, X_test, test_raw, y_test, proba)

    print("\n=== Interaktīvās funkcijas demonstrācija ===")
    for demo in ["This movie was absolutely wonderful, the acting was brilliant!",
                 "Not good at all. A boring waste of two hours.",
                 "I expected it to be terrible, but it was actually not bad."]:
        label, conf = predict_review(model, demo)
        print(f"{LABELS[label]:<13} {conf:5.1f}%  <- {demo}")

    print("\n=== Grafiskā atskaite ===")
    plot_top_words(model)
    plot_confusion(y_test, pred)
    plot_experiments(results)
    plot_confidence_hist(y_test, proba)
    plot_roc_pr(y_test, proba)
    plot_length_effect(test_raw, y_test, pred)
    rng = random.Random(RANDOM_STATE)
    short_ok = [i for i in range(len(test_raw)) if len(test_raw[i].split()) < 160 and pred[i] == y_test[i]]
    write_html_xray(model, test_raw, y_test, proba, rng.sample(short_ok, 3) + list(worst[:2]))

    if args.show:
        import matplotlib.pyplot as plt
        plt.show()
    print(f"\nGala modelis: accuracy={results[-1].accuracy:.4f}, F1={results[-1].f1:.4f}. "
          f"Interaktīvai pārbaudei: python {Path(__file__).name} --interactive")


if __name__ == "__main__":
    main()
