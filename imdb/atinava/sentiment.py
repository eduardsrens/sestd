import html
import os
import random
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    roc_curve,
)
from sklearn.naive_bayes import MultinomialNB
from wordcloud import WordCloud

# Ceļš tiek rēķināts no šī faila, tāpēc skriptu var palaist no jebkuras mapes
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DATA_PATH = os.path.join(DATA_DIR, "imdb.parquet")
REPORT_DIR = Path(__file__).resolve().parent / "report"

NEGATIVE_KEYWORDS = (
    "awful", "bad", "boring", "dreadful", "fails", "hate", "hated",
    "horrible", "disappointing", "disappointed", "poor", "rubbish",
    "stupid", "terrible", "unwatchable", "waste", "worst", "pointless",
    "dull", "flat", "grouchy", "ridiculous", "annoying", "overrated",
    "weak", "trash", "garbage", "cringe", "sucks", "sucked", "mid",
    "meh", "junk", "flop", "lame", "hate", "cheesy", "nonsense",
    "painful", "ugh", "yawn", "sucked",
    "atrocious", "unbearable", "unfunny", "underwhelming", "crappy",
    "disaster", "disastrous", "unimpressive", "lazy", "pretentious",
    "forgettable", "tedious", "annoyed", "scam", "cap", "dogwater",
    "dry", "wack", "sus", "zombie", "sluggish", "insulting",
    "regret", "ripoff", "rip-off", "low-budget", "toxic",
)

POSITIVE_KEYWORDS = (
    "amazing", "brilliant", "excellent", "fantastic", "favorite", "fun",
    "funny", "masterpiece", "outstanding", "perfect", "wonderful", "great",
    "enjoyable", "entertained", "entertaining", "loved", "love",
    "touching", "recommend", "enjoyed", "best", "believable",
    "lit", "fire", "dope", "goated", "banger", "impressed", "classic",
    "gem", "peak", "must watch", "worth watching", "beautiful",
    "awesome", "epic",
    "underrated", "cinematic", "chef's kiss", "chef kiss",
    "slaps", "bop", "vibes", "iconic", "certified", "glorious",
    "hype", "satisfying", "rewatchable", "chill", "stellar",
    "immaculate", "flawless", "queen", "king", "elite",
    "must-see", "worth every minute", "time well spent",
)

NEGATIVE_PHRASES = (
    ("not good", "__negative_not_good__"),
    ("not funny", "__negative_not_funny__"),
    ("not very funny", "__negative_not_funny__"),
    ("not worth", "__negative_not_worth__"),
    ("did not like", "__negative_did_not_like__"),
    ("didn't like", "__negative_did_not_like__"),
    ("do not recommend", "__negative_not_recommend__"),
    ("don't recommend", "__negative_not_recommend__"),
    ("waste of time", "__negative_waste_of_time__"),
    ("so bad", "__negative_so_bad__"),
    ("very bad", "__negative_very_bad__"),
    ("sucks", "__negative_sucks__"),
    ("one star", "__negative_one_star__"),
    ("1 star", "__negative_one_star__"),
    ("not worth watching", "__negative_not_worth__"),
    ("could not finish", "__negative_could_not_finish__"),
    ("couldn't finish", "__negative_could_not_finish__"),
    ("fell asleep", "__negative_fell_asleep__"),
    ("walked out", "__negative_walked_out__"),
    ("save your time", "__negative_save_your_time__"),
    ("what a joke", "__negative_what_a_joke__"),
)


def clean_text(text):
    text = html.unescape(str(text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    text = text.strip().lower()

    sentiment_markers = []
    for keyword in NEGATIVE_KEYWORDS:
        if re.search(rf"\b{re.escape(keyword)}\b", text):
            sentiment_markers.append(f"__negative_{keyword}__")
    for keyword in POSITIVE_KEYWORDS:
        if keyword == "funny" and re.search(r"\bnot\s+(?:very\s+)?funny\b", text):
            continue
        if keyword == "recommend" and re.search(r"\b(?:do\s+not|don't)\s+recommend\b", text):
            continue
        if re.search(rf"\b{re.escape(keyword)}\b", text):
            sentiment_markers.append(f"__positive_{keyword}__")
    for phrase, marker in NEGATIVE_PHRASES:
        if re.search(rf"\b{re.escape(phrase)}\b", text):
            sentiment_markers.append(marker)

    if sentiment_markers:
        text = f"{text} {' '.join(sentiment_markers)}"
    return text


def get_imdb_data():
    # 1. Ja fails jau saglabāts lokāli, ielādējam uzreiz no diska
    if os.path.exists(DATA_PATH):
        print("Ielādē datus no lokālā faila...")
        df = pd.read_parquet(DATA_PATH)
    else:
        # 2. Tikai pirmajā reizē novelkam no interneta un saglabājam
        print("Lejupielādē IMDB datu kopu (notiek tikai vienreiz)...")
        from datasets import load_dataset  # vajadzīgs tikai lejupielādei

        dataset = load_dataset("stanfordnlp/imdb")

        train_df = pd.DataFrame({
            "split": "train",
            "text": dataset["train"]["text"],
            "label": dataset["train"]["label"]
        })
        test_df = pd.DataFrame({
            "split": "test",
            "text": dataset["test"]["text"],
            "label": dataset["test"]["label"]
        })

        df = pd.concat([train_df, test_df], ignore_index=True)
        os.makedirs(DATA_DIR, exist_ok=True)
        df.to_parquet(DATA_PATH, index=False)
        print(f"Dati saglabāti: {DATA_PATH}")

    train = df[df["split"] == "train"]
    test = df[df["split"] == "test"]

    return (
        train["text"].tolist(),
        train["label"].tolist(),
        test["text"].tolist(),
        test["label"].tolist(),
    )


def train_baseline(train_texts, train_labels, test_texts, test_labels):
    """Izveido vienkāršu TF-IDF + Logistic Regression baseline modeli."""
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 1),
        lowercase=False,
    )
    train_vectors = vectorizer.fit_transform(
        [clean_text(text) for text in train_texts]
    )
    test_vectors = vectorizer.transform(
        [clean_text(text) for text in test_texts]
    )

    model = LogisticRegression(max_iter=1000, random_state=42)
    model.fit(train_vectors, train_labels)
    predictions = model.predict(test_vectors)

    return {
        "accuracy": accuracy_score(test_labels, predictions),
        "f1": f1_score(test_labels, predictions),
        "features": train_vectors.shape[1],
        "model": model,
        "vectorizer": vectorizer,
    }


def run_experiments(
    train_texts,
    train_labels,
    test_texts,
    test_labels,
    baseline,
):
    """Pārbauda vairākus TF-IDF un klasifikatora uzlabojumus."""
    train_clean = [clean_text(text) for text in train_texts]
    test_clean = [clean_text(text) for text in test_texts]
    experiments = [
        (
            "+Bigrams",
            {"ngram_range": (1, 2)},
            LogisticRegression(max_iter=1000, random_state=42),
        ),
        (
            "Bigrams + 20k vārdnīca",
            {"ngram_range": (1, 2), "max_features": 20000},
            LogisticRegression(max_iter=1000, random_state=42),
        ),
        (
            "Bigrams + stop-vārdi",
            {
                "ngram_range": (1, 2),
                "min_df": 2,
                "stop_words": "english",
            },
            LogisticRegression(max_iter=1000, random_state=42),
        ),
        (
            "Naive Bayes + bigrammas",
            {"ngram_range": (1, 2), "min_df": 2},
            MultinomialNB(alpha=1.0),
        ),
    ]

    results = [{"name": "Baseline", **baseline}]
    for name, vectorizer_params, classifier in experiments:
        vectorizer = TfidfVectorizer(
            lowercase=False,
            **vectorizer_params,
        )
        train_vectors = vectorizer.fit_transform(train_clean)
        test_vectors = vectorizer.transform(test_clean)

        classifier.fit(train_vectors, train_labels)
        predictions = classifier.predict(test_vectors)
        results.append({
            "name": name,
            "accuracy": accuracy_score(test_labels, predictions),
            "f1": f1_score(test_labels, predictions),
            "features": train_vectors.shape[1],
            "model": classifier,
            "vectorizer": vectorizer,
        })

    return results


def predict_review(text, model, vectorizer):
    """Prognozē atsauksmes klasi un pārliecību."""
    text_vector = vectorizer.transform([clean_text(text)])
    positive_probability = model.predict_proba(text_vector)[0][1]
    label = 1 if positive_probability >= 0.5 else 0
    confidence = positive_probability if label == 1 else 1 - positive_probability

    return label, confidence


def top_contributions(text, model, vectorizer, count=5):
    """Atrod vārdus/frāzes, kas visvairāk ietekmēja prognozi."""
    text_vector = vectorizer.transform([clean_text(text)])
    feature_names = vectorizer.get_feature_names_out()
    coefficients = model.coef_[0]
    contributions = [
        (feature_names[index], value * coefficients[index])
        for index, value in zip(
            text_vector.indices,
            text_vector.data,
        )
    ]

    positive = sorted(
        (item for item in contributions if item[1] > 0),
        key=lambda item: item[1],
        reverse=True,
    )[:count]
    negative = sorted(
        (item for item in contributions if item[1] < 0),
        key=lambda item: item[1],
    )[:count]

    return positive, negative


def analyse_errors(model, vectorizer, test_texts, test_labels, count=3):
    """Atrod testa atsauksmes, kurās modelis kļūdās ar vislielāko pārliecību."""
    test_vectors = vectorizer.transform([clean_text(text) for text in test_texts])
    positive_probabilities = model.predict_proba(test_vectors)[:, 1]
    predictions = [
        1 if probability >= 0.5 else 0
        for probability in positive_probabilities
    ]
    confidences = [
        probability if prediction == 1 else 1 - probability
        for probability, prediction in zip(
            positive_probabilities,
            predictions,
        )
    ]

    wrong_indices = [
        index
        for index, (prediction, label) in enumerate(
            zip(predictions, test_labels)
        )
        if prediction != label
    ]
    worst_indices = sorted(
        wrong_indices,
        key=lambda index: confidences[index],
        reverse=True,
    )[:count]

    print(f"\n=== 4. solis: {count} kļūdas ar vislielāko pārliecību ===")
    for rank, index in enumerate(worst_indices, start=1):
        actual = "POZITĪVA (1)" if test_labels[index] == 1 else "NEGATĪVA (0)"
        predicted = "POZITĪVA (1)" if predictions[index] == 1 else "NEGATĪVA (0)"
        positive, negative = top_contributions(
            test_texts[index],
            model,
            vectorizer,
        )

        print(f"\n{rank}. Testa ieraksts #{index}")
        print(f"Patiesā klase: {actual}")
        print(f"Prognoze: {predicted}")
        print(f"Pārliecība: {confidences[index] * 100:.1f}%")
        print("Teksts:", test_texts[index][:600].replace("\n", " "), "...")
        print(
            "Pozitīvie signāli:",
            ", ".join(f"{word} ({weight:+.2f})" for word, weight in positive)
            or "—",
        )
        print(
            "Negatīvie signāli:",
            ", ".join(f"{word} ({weight:+.2f})" for word, weight in negative)
            or "—",
        )


def interactive_loop(model, vectorizer):
    """Ļauj lietotājam ievadīt atsauksmes un redzēt prognozes."""
    print("\n=== Interaktīvā pārbaude ===")
    print("Ievadi atsauksmi angļu valodā.")
    print("Raksti 'exit', lai beigtu.")

    while True:
        text = input("\nIevadi atsauksmi: ").strip()
        if text.lower() in {"exit", "q", "beigt"}:
            break
        if not text:
            print("Lūdzu, ievadi atsauksmi.")
            continue

        label, confidence = predict_review(text, model, vectorizer)
        sentiment = "POZITĪVA (1)" if label == 1 else "NEGATĪVA (0)"
        print(f"Prognoze: {sentiment}")
        print(f"Pārliecība: {confidence * 100:.1f}%")


def plot_top_words(model, vectorizer, path):
    """Zīmē 15 visspēcīgākos pozitīvos un negatīvos vārdus."""
    names = vectorizer.get_feature_names_out()
    coefficients = model.coef_[0]
    order = np.argsort(coefficients)
    indices = np.concatenate([order[:15], order[-15:]])
    values = coefficients[indices]

    fig, ax = plt.subplots(figsize=(10, 9))
    colors = ["#d62728"] * 15 + ["#2ca02c"] * 15
    ax.barh(range(len(indices)), values, color=colors)
    ax.set_yticks(range(len(indices)), names[indices])
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Svars loģistiskajā regresijā")
    ax.set_title("15 visspēcīgākie pozitīvie un negatīvie signāli")
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_confusion_matrix(test_labels, predictions, path):
    """Zīmē 2x2 kļūdu matricu."""
    matrix = confusion_matrix(test_labels, predictions)
    fig, ax = plt.subplots(figsize=(7, 6))
    image = ax.imshow(matrix, cmap="Blues")
    ax.set_xticks([0, 1], ["Negatīva", "Pozitīva"])
    ax.set_yticks([0, 1], ["Negatīva", "Pozitīva"])
    ax.set_xlabel("Prognozētā klase")
    ax.set_ylabel("Patiesā klase")
    ax.set_title("Kļūdu matrica")

    for row in range(2):
        for column in range(2):
            ax.text(
                column,
                row,
                str(matrix[row, column]),
                ha="center",
                va="center",
                fontsize=18,
                color="white" if matrix[row, column] > matrix.max() / 2 else "black",
            )
    fig.colorbar(image, ax=ax)
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_experiment_comparison(results, path):
    """Zīmē Accuracy un F1 salīdzinājumu visiem eksperimentiem."""
    names = [result["name"] for result in results]
    accuracy = [result["accuracy"] for result in results]
    f1 = [result["f1"] for result in results]
    x = np.arange(len(names))
    width = 0.38

    fig, ax = plt.subplots(figsize=(12, 7))
    ax.bar(x - width / 2, accuracy, width, label="Accuracy", color="#4c78a8")
    ax.bar(x + width / 2, f1, width, label="F1", color="#f2cf5b")
    ax.set_xticks(x, names, rotation=25, ha="right")
    ax.set_ylim(0.85, 0.91)
    ax.set_ylabel("Rezultāts")
    ax.set_title("Eksperimentu precizitātes salīdzinājums")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_confidence_histogram(test_labels, predictions, probabilities, path):
    """Zīmē pareizo un kļūdaino prognožu pārliecības sadalījumu."""
    correct = np.array(predictions) == np.array(test_labels)
    confidence = np.maximum(probabilities, 1 - probabilities)

    fig, ax = plt.subplots(figsize=(9, 6))
    ax.hist(
        confidence[correct],
        bins=20,
        range=(0.5, 1),
        alpha=0.65,
        label="Pareizi",
        color="#2ca02c",
    )
    ax.hist(
        confidence[~correct],
        bins=20,
        range=(0.5, 1),
        alpha=0.65,
        label="Kļūdaini",
        color="#d62728",
    )
    ax.set_xlabel("Modeļa pārliecība")
    ax.set_ylabel("Atsauksmju skaits")
    ax.set_title("Prognožu pārliecības sadalījums")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_roc_pr(test_labels, probabilities, path):
    """Zīmē ROC un Precision-Recall līknes."""
    false_positive, true_positive, _ = roc_curve(test_labels, probabilities)
    precision, recall, _ = precision_recall_curve(test_labels, probabilities)

    fig, (roc_ax, pr_ax) = plt.subplots(1, 2, figsize=(12, 5))
    roc_ax.plot(false_positive, true_positive, color="#4c78a8", linewidth=2)
    roc_ax.plot([0, 1], [0, 1], "--", color="gray")
    roc_ax.set_xlabel("False Positive Rate")
    roc_ax.set_ylabel("True Positive Rate")
    roc_ax.set_title("ROC līkne")
    roc_ax.grid(alpha=0.25)

    pr_ax.plot(recall, precision, color="#f2cf5b", linewidth=2)
    pr_ax.set_xlabel("Recall")
    pr_ax.set_ylabel("Precision")
    pr_ax.set_title("Precision-Recall līkne")
    pr_ax.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_word_clouds(model, vectorizer, path):
    """Zīmē pozitīvo (zilo) un negatīvo (sarkano) vārdu mākoņus."""
    names = vectorizer.get_feature_names_out()
    coefficients = model.coef_[0]
    positive = {
        names[index]: float(coefficients[index])
        for index in np.where(coefficients > 0)[0]
    }
    negative = {
        names[index]: float(-coefficients[index])
        for index in np.where(coefficients < 0)[0]
    }

    def blue_color(*_, **__):
        return "#1f77b4"

    def red_color(*_, **__):
        return "#d62728"

    positive_cloud = WordCloud(
        width=900,
        height=500,
        background_color="white",
        color_func=blue_color,
        max_words=150,
    ).generate_from_frequencies(positive)
    negative_cloud = WordCloud(
        width=900,
        height=500,
        background_color="white",
        color_func=red_color,
        max_words=150,
    ).generate_from_frequencies(negative)

    fig, axes = plt.subplots(1, 2, figsize=(14, 7))
    axes[0].imshow(positive_cloud, interpolation="bilinear")
    axes[0].set_title("Pozitīvie signāli — zilā krāsā")
    axes[1].imshow(negative_cloud, interpolation="bilinear")
    axes[1].set_title("Negatīvie signāli — sarkanā krāsā")
    for axis in axes:
        axis.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_length_effect(test_texts, test_labels, predictions, path):
    """Zīmē atsauksmju garuma ietekmi uz klasi un precizitāti."""
    lengths = np.array([len(text.split()) for text in test_texts])
    labels = np.array(test_labels)
    correct = np.array(predictions) == labels
    bins = [0, 100, 200, 300, 500, 1000, 5000]
    bin_labels = ["0–99", "100–199", "200–299", "300–499", "500–999", "1000+"]
    indices = np.digitize(lengths, bins, right=False) - 1
    indices = np.clip(indices, 0, len(bin_labels) - 1)

    average_length = [
        lengths[labels == label].mean()
        for label in (0, 1)
    ]
    accuracy_by_length = [
        correct[indices == index].mean()
        if np.any(indices == index)
        else np.nan
        for index in range(len(bin_labels))
    ]

    fig, (length_ax, accuracy_ax) = plt.subplots(1, 2, figsize=(12, 5))
    length_ax.bar(
        ["Negatīva", "Pozitīva"],
        average_length,
        color=["#d62728", "#2ca02c"],
    )
    length_ax.set_ylabel("Vidējais vārdu skaits")
    length_ax.set_title("Vidējais garums pēc patiesās klases")

    accuracy_ax.plot(
        bin_labels,
        accuracy_by_length,
        marker="o",
        color="#4c78a8",
        linewidth=2,
    )
    accuracy_ax.set_ylim(0.75, 1)
    accuracy_ax.set_ylabel("Accuracy")
    accuracy_ax.set_xlabel("Atsauksmes garums (vārdi)")
    accuracy_ax.set_title("Precizitāte pēc atsauksmes garuma")
    accuracy_ax.tick_params(axis="x", rotation=25)
    accuracy_ax.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def write_text_xray(test_texts, model, vectorizer, path):
    """Izveido HTML, kurā vārdi iekrāsoti pēc modeļa svara."""
    coefficients = model.coef_[0]
    feature_names = vectorizer.get_feature_names_out()
    feature_weights = dict(zip(feature_names, coefficients))

    html_parts = [
        "<!doctype html>",
        "<html><head><meta charset='utf-8'>",
        "<title>Teksta rentgens</title>",
        "<style>body{font-family:Arial;margin:40px;line-height:1.9}"
        ".review{border:1px solid #ddd;padding:20px;margin-bottom:24px}"
        ".positive{background:#c6efce}.negative{background:#ffc7ce}"
        ".neutral{background:#eee}</style></head><body>",
        "<h1>Teksta rentgens</h1>",
        "<p>Zaļš — pozitīvs signāls, sarkans — negatīvs signāls.</p>",
    ]

    for number, text in enumerate(test_texts[:3], start=1):
        html_parts.append(f"<div class='review'><h2>Atsauksme {number}</h2><p>")
        for token in re.findall(r"\b[\w'-]+\b", text):
            weight = feature_weights.get(token.lower(), 0)
            css_class = "positive" if weight > 0 else "negative" if weight < 0 else "neutral"
            html_parts.append(
                f"<span class='{css_class}' title='{weight:+.3f}'>"
                f"{html.escape(token)}</span> "
            )
        html_parts.append("</p></div>")

    html_parts.append("</body></html>")
    path.write_text("".join(html_parts), encoding="utf-8")


def write_report_index(results, path):
    """Izveido vienotu HTML atskaiti ar visām diagrammām."""
    rows = "".join(
        f"<tr><td>{result['name']}</td>"
        f"<td>{result['accuracy']:.4f}</td>"
        f"<td>{result['f1']:.4f}</td>"
        f"<td>{result['features']}</td></tr>"
        for result in results
    )
    path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>IMDB grafiskā atskaite</title>"
        "<style>body{font-family:Arial;margin:32px;max-width:1100px}"
        "img{max-width:100%;border:1px solid #ddd;margin-bottom:24px}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ddd;"
        "padding:8px;text-align:left}</style></head><body>"
        "<h1>IMDB sentimenta klasifikatora grafiskā atskaite</h1>"
        "<h2>Eksperimentu rezultāti</h2>"
        f"<table><tr><th>Eksperiments</th><th>Accuracy</th><th>F1</th>"
        f"<th>Pazīmes</th></tr>{rows}</table>"
        "<h2>A — obligātās vizualizācijas</h2>"
        "<h3>Top vārdu svaru diagramma</h3><img src='1_top_words.png'>"
        "<h3>Kļūdu matrica</h3><img src='2_confusion_matrix.png'>"
        "<h3>Eksperimentu salīdzinājums</h3><img src='3_experiments.png'>"
        "<h2>B — paplašinātās vizualizācijas</h2>"
        "<h3>Teksta rentgens</h3><p><a href='4_text_xray.html'>Atvērt HTML</a></p>"
        "<h3>Pārliecības sadalījums</h3><img src='5_confidence_histogram.png'>"
        "<h3>ROC un Precision-Recall līknes</h3><img src='6_roc_pr.png'>"
        "<h3>Vārdu mākoņi — zili/sarkani</h3><img src='7_word_clouds.png'>"
        "<h3>Atsauksmes garuma ietekme</h3><img src='8_length_effect.png'>"
        "</body></html>",
        encoding="utf-8",
    )


def create_graphical_report(
    results,
    best,
    test_texts,
    test_labels,
):
    """Ģenerē visas A un B daļas grafiskās atskaites prasības."""
    REPORT_DIR.mkdir(exist_ok=True)
    test_vectors = best["vectorizer"].transform(
        [clean_text(text) for text in test_texts]
    )
    probabilities = best["model"].predict_proba(test_vectors)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)

    plot_top_words(
        best["model"],
        best["vectorizer"],
        REPORT_DIR / "1_top_words.png",
    )
    plot_confusion_matrix(
        test_labels,
        predictions,
        REPORT_DIR / "2_confusion_matrix.png",
    )
    plot_experiment_comparison(
        results,
        REPORT_DIR / "3_experiments.png",
    )
    write_text_xray(
        test_texts,
        best["model"],
        best["vectorizer"],
        REPORT_DIR / "4_text_xray.html",
    )
    plot_confidence_histogram(
        test_labels,
        predictions,
        probabilities,
        REPORT_DIR / "5_confidence_histogram.png",
    )
    plot_roc_pr(
        test_labels,
        probabilities,
        REPORT_DIR / "6_roc_pr.png",
    )
    plot_word_clouds(
        best["model"],
        best["vectorizer"],
        REPORT_DIR / "7_word_clouds.png",
    )
    plot_length_effect(
        test_texts,
        test_labels,
        predictions,
        REPORT_DIR / "8_length_effect.png",
    )
    write_report_index(results, REPORT_DIR / "index.html")

    print(f"\nGrafiskā atskaite saglabāta: {REPORT_DIR}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    train_texts, train_labels, test_texts, test_labels = get_imdb_data()
    print(f"Gatavs! Treniņam: {len(train_texts)}, Testam: {len(test_texts)}")

    # Daži nejauši treniņa piemēri (dati sakārtoti pēc klases, tāpēc neņemam pirmos)
    print("=== 1. solis: tekstu attīrīšana ===")
    for nr, i in enumerate(random.sample(range(len(train_texts)), 3), start=1):
        klase = "POZITĪVA (1)" if train_labels[i] == 1 else "NEGATĪVA (0)"
        raw_fragments = train_texts[i][:250].replace("\n", " ")
        clean_fragments = clean_text(train_texts[i])[:250].replace("\n", " ")
        print(f"[{nr}] Klase: {klase}")
        print(f"    PIRMS: {raw_fragments}...")
        print(f"    PĒC:   {clean_fragments}...")
        print("-" * 60)

    print("=== 2. solis: bāzes modelis ===")
    print("Pārveidojam tekstu TF-IDF vektoros...")
    baseline = train_baseline(
        train_texts,
        train_labels,
        test_texts,
        test_labels,
    )
    print(f"TF-IDF pazīmju skaits: {baseline['features']}")
    print(f"Testa kopas Accuracy: {baseline['accuracy']:.4f}")
    print(f"Testa kopas F1-score: {baseline['f1']:.4f}")

    print("\n=== 3. solis: modeļa uzlabojumu eksperimenti ===")
    experiment_results = run_experiments(
        train_texts,
        train_labels,
        test_texts,
        test_labels,
        baseline,
    )
    for result in experiment_results:
        print(
            f"{result['name']:<28} "
            f"Accuracy={result['accuracy']:.4f} "
            f"F1={result['f1']:.4f} "
            f"Pazīmes={result['features']}"
        )

    best = max(experiment_results, key=lambda result: result["accuracy"])
    print(f"\nLabākais eksperimenta rezultāts: {best['name']}")

    create_graphical_report(
        experiment_results,
        best,
        test_texts,
        test_labels,
    )
    analyse_errors(
        best["model"],
        best["vectorizer"],
        test_texts,
        test_labels,
    )
    interactive_loop(best["model"], best["vectorizer"])
