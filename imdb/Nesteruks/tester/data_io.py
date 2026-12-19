"""Read an existing test set; copy downloads only into this tester's folder."""
from pathlib import Path
import urllib.request
import pandas as pd
from model_io import HERE, IMDB, binary_label


def load_test_data(path=None, download=False):
    source = Path(path).expanduser().resolve() if path else None
    if source is None:
        candidates = [HERE / "data/test.parquet", IMDB / "Nesteruks/data/test.parquet", IMDB / "data/imdb.parquet"]
        source = next((p for p in candidates if p.exists()), None)
    if source is None and download:
        source = HERE / "data/test.parquet"
        source.parent.mkdir(parents=True, exist_ok=True)
        temporary = source.with_suffix(".part")
        try:
            url = "https://huggingface.co/datasets/stanfordnlp/imdb/resolve/main/plain_text/test-00000-of-00001.parquet"
            with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as target:
                while block := response.read(1024 * 1024):
                    target.write(block)
            temporary.replace(source)
        finally:
            temporary.unlink(missing_ok=True)
    if source is None:
        raise ValueError("No cached test data found. Use benchmark --download, or --data your_labeled_reviews.csv.")
    frame = pd.read_parquet(source) if source.suffix.lower() == ".parquet" else pd.read_csv(source, keep_default_na=False)
    if "split" in frame.columns:
        frame = frame.loc[frame["split"].astype(str).str.lower() == "test"]
    if not {"text", "label"} <= set(frame.columns):
        raise ValueError("Test data needs text and label columns (0 = negative, 1 = positive).")
    if frame.empty or not frame.text.map(lambda value: isinstance(value, str) and bool(value.strip())).all():
        raise ValueError("Test reviews must contain non-empty text.")
    frame = frame[["text", "label"]].copy()
    frame["label"] = frame.label.map(binary_label)
    if set(frame.label) != {0, 1}:
        raise ValueError("A fair benchmark needs both positive and negative reviews.")
    return frame.reset_index(drop=True), source


def select_sample(frame, count, seed=42):
    if count is None or count >= len(frame):
        return frame.copy()
    if count < 2:
        raise ValueError("Use a sample of at least two reviews.")
    from sklearn.model_selection import train_test_split
    try:
        selected, _ = train_test_split(frame, train_size=count, stratify=frame.label, random_state=seed)
    except ValueError as exc:
        raise ValueError("That sample cannot represent both classes. Use a larger sample or the full test set.") from exc
    return selected.sort_index()
