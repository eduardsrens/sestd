"""Discover and adapt saved scikit-learn sentiment models without training them."""
from __future__ import annotations
from dataclasses import dataclass
import html
import importlib
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
IMDB = HERE.parent.parent
EXTENSIONS = {".joblib", ".pkl", ".pickle"}
SKIP = {".git", ".venv", ".runtime", ".cache", "__pycache__", "node_modules", "venv", "env"}
VECTORIZER_NAMES = {"vectorizer", "tfidf", "tfidf_vectorizer", "count_vectorizer"}


@dataclass
class ModelInfo:
    path: Path
    name: str
    cleaning: str = "auto"
    aliases: dict | None = None
    python: str | None = None

    @property
    def key(self):
        return self.path.relative_to(IMDB).as_posix()


def clean_text(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(str(text)))).strip().lower()


def discover(root=IMDB, config_path=HERE / "models.json"):
    """Rescan every call; never import a submission or train a missing model."""
    root = Path(root).resolve()
    config = {}
    if config_path.exists():
        entries = json.loads(config_path.read_text(encoding="utf-8"))["models"]
        config = {entry["path"].replace("\\", "/"): entry for entry in entries}
    found = []
    for folder, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (Path(folder) / d).is_symlink()
                         and (Path(folder) / d).resolve() != HERE)
        for name in sorted(files):
            path = Path(folder) / name
            if path.suffix.lower() not in EXTENSIONS or path.stem.lower() in VECTORIZER_NAMES or path.is_symlink():
                continue
            entry = config.get(path.relative_to(root).as_posix(), {})
            if entry.get("enabled", True) is False:
                continue
            cleaning = entry.get("cleaning", "auto")
            if cleaning not in {"auto", "basic", "raw"}:
                raise ValueError(f"Invalid cleaning setting for {path.name}: use auto, basic or raw")
            found.append(ModelInfo(path, entry.get("name", path.relative_to(root).as_posix()), cleaning,
                                   entry.get("module_aliases", {}), entry.get("python")))
    return sorted(found, key=lambda item: item.name.lower())


def load_model(info):
    import joblib
    # Separate worker processes prevent modules with the same name in different submissions colliding.
    parents = []
    for parent in info.path.parents:
        parents.append(str(parent))
        if parent == IMDB:
            break
    sys.path[1:1] = parents
    for alias, module_name in (info.aliases or {}).items():
        sys.modules[alias] = importlib.import_module(module_name)
    artifact = joblib.load(info.path)
    vectorizer = None
    if isinstance(artifact, dict):
        vectorizer = next((artifact[k] for k in ("vectorizer", "tfidf") if k in artifact), None)
        artifact = next((artifact[k] for k in ("pipeline", "model", "classifier", "estimator") if k in artifact), None)
    elif isinstance(artifact, (tuple, list)) and len(artifact) == 2:
        vectorizer = next((obj for obj in artifact if hasattr(obj, "transform") and not hasattr(obj, "predict")), None)
        artifact = next((obj for obj in artifact if hasattr(obj, "predict")), None)
    if artifact is None or not callable(getattr(artifact, "predict", None)):
        raise ValueError("This file is not a prediction model. Save a fitted pipeline or a model/vectorizer bundle.")
    if vectorizer is None and not hasattr(artifact, "steps"):
        candidates = [info.path.parent / f"{name}{ext}" for name in sorted(VECTORIZER_NAMES) for ext in sorted(EXTENSIONS)]
        candidates = [p for p in candidates if p.exists()]
        if len(candidates) == 1:
            vectorizer = joblib.load(candidates[0])
        elif len(candidates) > 1:
            raise ValueError("Several vectorizers found. Save the correct model and vectorizer together as a pipeline or dict.")
    return AdaptedModel(artifact, vectorizer, info.cleaning)


def binary_label(value):
    aliases = {"0": 0, "0.0": 0, "negative": 0, "neg": 0, "1": 1, "1.0": 1, "positive": 1, "pos": 1}
    key = str(value).strip().lower()
    if key not in aliases:
        raise ValueError(f"Unknown class {value!r}. Expected 0/negative or 1/positive.")
    return aliases[key]


class AdaptedModel:
    def __init__(self, model, vectorizer, cleaning):
        self.model, self.vectorizer = model, vectorizer
        self.cleaning = cleaning
        if cleaning == "auto":
            first = vectorizer if vectorizer is not None else (model.steps[0][1] if hasattr(model, "steps") else None)
            # Existing submissions clean outside TF-IDF; pipelines with custom preprocessors do their own cleaning.
            self.cleaning = "basic" if first is not None and hasattr(first, "vocabulary_") and getattr(first, "preprocessor", None) is None else "raw"

    def predict(self, texts):
        import numpy as np
        values = [clean_text(t) for t in texts] if self.cleaning == "basic" else list(texts)
        vector = self.vectorizer.transform(values) if self.vectorizer is not None else values
        predictions = np.asarray([binary_label(v) for v in self.model.predict(vector)], dtype=int)
        if len(predictions) != len(texts):
            raise ValueError("The model returned the wrong number of predictions.")
        confidence = positive = None
        probability_fn = getattr(self.model, "predict_proba", None)
        if callable(probability_fn):
            classes = [binary_label(v) for v in self.model.classes_]
            if sorted(classes) != [0, 1]:
                raise ValueError("This model must have exactly the negative and positive classes.")
            probability = np.asarray(probability_fn(vector), dtype=float)
            if probability.shape != (len(texts), 2) or not np.isfinite(probability).all() or (probability < 0).any() or (probability > 1).any() or not np.allclose(probability.sum(axis=1), 1, atol=1e-5):
                raise ValueError("The model returned invalid class probabilities.")
            positive = probability[:, classes.index(1)]
            confidence = np.where(predictions == 1, positive, 1-positive)
        known = None
        detector = self.vectorizer
        if detector is None and hasattr(self.model, "steps"):
            first = self.model.steps[0][1]
            if hasattr(first, "vocabulary_"):
                detector = first
        if detector is not None:
            matrix = detector.transform(values)
            if hasattr(matrix, "getnnz"):
                known = np.asarray(matrix.getnnz(axis=1)) > 0
        return predictions, positive, confidence, known
