"""Compare saved sentiment models; all writes stay inside this tester."""
from __future__ import annotations
import sys
sys.dont_write_bytecode = True
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import warnings

HERE = Path(__file__).resolve().parent
IMDB = HERE.parent.parent
for name in (".cache", ".cache/temp", "results"):
    (HERE / name).mkdir(parents=True, exist_ok=True)
os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", MPLCONFIGDIR=str(HERE / ".cache/matplotlib"),
                  HF_HOME=str(HERE / ".cache/huggingface"), TEMP=str(HERE / ".cache/temp"), TMP=str(HERE / ".cache/temp"))
from model_io import ModelInfo, discover, clean_text as basic_clean_text, load_model
RUNTIME_CACHE = None


def write_guard():
    """Block accidental file mutations by imported model code outside this tester.

    Python audit hooks are an accidental-write guard, not a sandbox for malicious pickles.
    """
    def check(path):
        if isinstance(path, int) or path is None:
            return
        path = Path(os.fsdecode(path)).resolve()
        if not path.is_relative_to(HERE):
            raise PermissionError(f"Read-only protection: writing outside Nesteruks/tester is blocked: {path}")

    def audit(event, args):
        if event == "open":
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
                check(path)
        elif event in {"os.mkdir", "os.remove", "os.rmdir", "os.chmod", "os.utime", "os.truncate"}:
            check(args[0])
        elif event in {"os.rename", "os.link", "os.symlink"}:
            check(args[0])
            check(args[1])
    sys.addaudithook(audit)


def worker(request_path):
    request_path = Path(request_path).resolve()
    if not request_path.is_relative_to(HERE / ".cache"):
        raise ValueError("Worker requests must be inside the tester cache.")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    destination = request_path.parent / "response.json"
    write_guard()
    try:
        import numpy as np
        import sklearn
        from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, roc_auc_score, brier_score_loss
        info = ModelInfo(Path(request["path"]).resolve(), request["name"], request["cleaning"], request.get("aliases"))
        if not info.path.is_relative_to(IMDB) or info.path.is_relative_to(HERE):
            raise ValueError("Models must be stored under imdb, outside the tester.")
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            started = time.perf_counter()
            model = load_model(info)
            training_versions = sorted(set(w.message.original_sklearn_version for w in captured
                                          if hasattr(w.message, "original_sklearn_version")))
            if training_versions and any(v != sklearn.__version__ for v in training_versions):
                result = dict(ok=False, training_versions=training_versions, sklearn=sklearn.__version__,
                    error=f"Model needs scikit-learn {', '.join(training_versions)}; this runtime has {sklearn.__version__}.",
                    warnings=sorted(set(str(w.message) for w in captured)))
                destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
                return
            load_seconds = time.perf_counter() - started
            started = time.perf_counter()
            if request["task"] == "predict":
                predictions, probability, confidence, known = model.predict([request["text"]])
                result = dict(prediction=int(predictions[0]), probability_positive=float(probability[0]) if probability is not None else None,
                    confidence=float(confidence[0]) if confidence is not None else None,
                    known_words=bool(known[0]) if known is not None else None)
            else:
                import pandas as pd
                data_path = Path(request["data"]).resolve()
                if not data_path.is_relative_to(HERE / ".cache"):
                    raise ValueError("Benchmark data must be staged inside the tester.")
                frame = pd.read_parquet(data_path)
                predictions, probabilities, confidences, knowns = [], [], [], []
                proba_available = True
                for start in range(0, len(frame), 256):
                    predicted, probability, confidence, known = model.predict(frame.text.iloc[start:start+256].tolist())
                    predictions.extend(predicted.tolist())
                    if probability is None:
                        proba_available = False
                    else:
                        probabilities.extend(probability.tolist())
                        confidences.extend(confidence.tolist())
                    if known is not None:
                        knowns.extend(known.tolist())
                actual = frame.label.to_numpy()
                predicted = np.asarray(predictions)
                matrix = confusion_matrix(actual, predicted, labels=[0, 1])
                result = dict(accuracy=float(accuracy_score(actual, predicted)), f1=float(f1_score(actual, predicted, zero_division=0)),
                    count=len(frame), correct=int((actual == predicted).sum()), confusion_matrix=matrix.tolist(),
                    unknown_word_reviews=int(len(knowns) - sum(knowns)) if knowns else None)
                prediction_file = request_path.parent / "predictions.parquet"
                output = pd.DataFrame(dict(row_id=frame.row_id, actual=actual, predicted=predicted))
                if proba_available:
                    probability = np.asarray(probabilities)
                    confidence = np.asarray(confidences)
                    result.update(roc_auc=float(roc_auc_score(actual, probability)), brier=float(brier_score_loss(actual, probability)))
                    wrong = np.flatnonzero(actual != predicted)
                    worst = wrong[np.argsort(-confidence[wrong], kind="stable")[:3]]
                    result["confident_errors"] = [dict(row_id=int(frame.row_id.iloc[i]), actual=int(actual[i]),
                        predicted=int(predicted[i]), confidence=float(confidence[i]), text=frame.text.iloc[i]) for i in worst]
                    output["probability_positive"] = probability
                    output["confidence"] = confidence
                else:
                    result["confident_errors"] = None
                output.to_parquet(prediction_file, index=False)
                result["predictions_file"] = str(prediction_file.relative_to(HERE))
            result.update(ok=True, load_seconds=round(load_seconds, 4), predict_seconds=round(time.perf_counter()-started, 4),
                          cleaning=model.cleaning, model_sha256=hashlib.sha256(info.path.read_bytes()).hexdigest(),
                          warnings=sorted(set(str(w.message) for w in captured)), sklearn=sklearn.__version__, python=sys.executable)
        destination.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        versions = sorted(set(w.message.original_sklearn_version for w in locals().get("captured", [])
                              if hasattr(w.message, "original_sklearn_version")))
        detail = f"{type(exc).__name__}: {exc}"
        if "__main__" in str(exc) and isinstance(exc, AttributeError):
            detail += " Custom functions/classes saved under __main__ need a module_aliases entry in the tester's models.json."
        destination.write_text(json.dumps(dict(ok=False, error=detail,
            training_versions=versions), indent=2), encoding="utf-8")


def selected_models(filters=None, keys=None):
    global RUNTIME_CACHE
    RUNTIME_CACHE = None
    models = discover()
    if filters:
        models = [m for m in models if any(value.lower() in m.name.lower() or value.lower() in m.key.lower() for value in filters)]
    if keys:
        models = [m for m in models if m.key in keys]
    if not models:
        raise ValueError("No matching saved models found. Add .joblib, .pkl or .pickle files inside the imdb folders, then refresh.")
    return models


def runtimes():
    global RUNTIME_CACHE
    if RUNTIME_CACHE is not None:
        return RUNTIME_CACHE
    candidates = [Path(sys.executable), HERE / ".venv/Scripts/python.exe", HERE / ".venv/bin/python"]
    for student in IMDB.iterdir():
        if student.is_dir() and student != HERE:
            candidates += [student / ".venv/Scripts/python.exe", student / ".venv/bin/python"]
    found = []
    seen = set()
    for candidate in candidates:
        key = os.path.normcase(str(candidate.resolve()))
        if key in seen or not candidate.exists():
            continue
        seen.add(key)
        try:
            result = subprocess.run([str(candidate), "-B", "-c", "import sklearn; print(sklearn.__version__)"],
                                    capture_output=True, text=True, timeout=30, cwd=HERE)
            if result.returncode == 0:
                found.append((str(candidate), result.stdout.strip()))
        except (OSError, subprocess.TimeoutExpired):
            pass
    RUNTIME_CACHE = found
    return found


def run_worker(info, task, folder, timeout, **values):
    folder.mkdir(parents=True, exist_ok=True)
    request_path = folder / "request.json"
    payload = dict(path=str(info.path), name=info.name, cleaning=info.cleaning, aliases=info.aliases, task=task, **values)
    request_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    executable = str((HERE / info.python).resolve()) if info.python else sys.executable
    attempts = []
    for attempt in range(2):
        try:
            process = subprocess.run([executable, "-B", str(HERE / "tester.py"), "_worker", str(request_path)],
                                     cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            if process.stderr:
                (folder / "worker.log").write_text(process.stderr, encoding="utf-8")
            response = folder / "response.json"
            if process.returncode != 0 or not response.exists():
                return dict(ok=False, error=f"Worker exited ({process.returncode}): {process.stderr[-1500:] or 'No result returned'}")
            result = json.loads(response.read_text(encoding="utf-8"))
            attempts.append(dict(python=executable, sklearn=result.get("sklearn"), ok=result["ok"]))
            if not result["ok"] and result.get("training_versions") and not info.python and attempt == 0:
                versions = result["training_versions"]
                compatible = next((path for path, version in runtimes() if version in versions), None)
                if compatible:
                    executable = compatible
                    response.unlink()
                    continue
                result["error"] += " No matching local runtime found. Add an interpreter with that version and register its python path in models.json."
            result["runtime_attempts"] = attempts
            return result
        except subprocess.TimeoutExpired:
            return dict(ok=False, error=f"Model took longer than {timeout} seconds and was stopped. Use --timeout to allow longer.")
        except OSError as exc:
            return dict(ok=False, error=f"Could not start the model's Python runtime: {exc}")


def new_session(task):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder = HERE / ".cache" / f"{task}-{stamp}"
    folder.mkdir()
    return folder, stamp


def publish_pointer(args, destination):
    """Let the native interface find this run without parsing terminal messages."""
    target = getattr(args, "result_file", None)
    if target is not None:
        target = Path(target).resolve()
        if not target.is_relative_to(HERE):
            raise ValueError("The result pointer must stay inside Nesteruks/tester.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"result": str(destination.relative_to(HERE))}), encoding="utf-8")


def show_models(args=None):
    models = discover()
    print(f"\nSaved models found: {len(models)}\n")
    for i, model in enumerate(models, 1):
        print(f"  {i:>2}. {model.name}  ({model.path.stat().st_size/1024/1024:.1f} MB)")
    owners = {model.path.relative_to(IMDB).parts[0] for model in models}
    missing = [p.name for p in IMDB.iterdir() if p.is_dir() and p != HERE and not p.name.startswith(".")
               and p.name not in owners and any(p.glob("*.py"))]
    if missing:
        print("\nCode exists but no saved model yet: " + ", ".join(sorted(missing)))
    print("\nAdd future models anywhere under imdb; start again or choose Refresh. No models are trained by this tester.")
    return 0


def predict(args):
    text = args.text
    if not isinstance(text, str) or not basic_clean_text(text):
        raise ValueError("Please type a non-empty English movie review.")
    if len(text) > 100000:
        raise ValueError("Please use a review shorter than 100,000 characters.")
    models = selected_models(args.model, getattr(args, "model_key", None))
    folder, stamp = new_session("review")
    rows = []
    print("\nThe same review goes to every selected model. Confidence is a model estimate.\n")
    for i, model in enumerate(models, 1):
        result = run_worker(model, "predict", folder / f"model-{i:03d}", args.timeout, text=text)
        rows.append(dict(model=model.name, path=model.key, **result))
        if not result["ok"]:
            print(f"[FAILED] {model.name}\n         {result['error']}")
        elif result.get("known_words") is False:
            print(f"[UNKNOWN] {model.name}\n          No familiar words. Try a longer English review.")
        else:
            sentiment = "POSITIVE / liked it" if result["prediction"] else "NEGATIVE / didn't like it"
            confidence = f'{result["confidence"]:.1%}' if result["confidence"] is not None else "unavailable (no predict_proba)"
            print(f"{model.name}\n  {sentiment}  | confidence: {confidence}")
        for warning in result.get("warnings", []):
            print(f"  Note: {warning[:350]}")
    destination = HERE / "results" / f"review-{stamp}.json"
    destination.write_text(json.dumps(dict(text=text, models=rows), indent=2, ensure_ascii=False), encoding="utf-8")
    publish_pointer(args, destination)
    print(f"\nSaved: {destination.relative_to(HERE)}")
    return 0 if all(row["ok"] for row in rows) else 1


def benchmark(args):
    import pandas as pd
    from data_io import load_test_data, select_sample
    models = selected_models(args.model, getattr(args, "model_key", None))
    frame, source = load_test_data(args.data, args.download)
    selected = select_sample(frame, args.sample, args.seed)
    selected = selected.assign(row_id=selected.index.astype(int)).reset_index(drop=True)
    folder, stamp = new_session("benchmark")
    dataset = folder / "test.parquet"
    selected.to_parquet(dataset, index=False)
    print(f"\nSame exam for every model: {len(selected):,} reviews ({int((selected.label==0).sum()):,} negative, {int((selected.label==1).sum()):,} positive)")
    print(f"Read-only source: {source}")
    print("Previously trained models may have seen this data. Scores describe this test, not proof of unseen-data performance.\n")
    rows = []
    for i, model in enumerate(models, 1):
        print(f"[{i}/{len(models)}] Checking {model.name}…", flush=True)
        result = run_worker(model, "benchmark", folder / f"model-{i:03d}", args.timeout, data=str(dataset))
        row = dict(model=model.name, path=model.key, **result)
        rows.append(row)
        if result["ok"]:
            print(f'  Accuracy {result["accuracy"]:.2%} | F1 {result["f1"]:.4f} | {result["correct"]:,}/{result["count"]:,} correct')
        else:
            print(f'  FAILED: {result["error"]}')
        for warning in result.get("warnings", []):
            print(f"  Note: {warning[:350]}")
    successful = sorted((r for r in rows if r["ok"]), key=lambda r: (r["accuracy"], r["f1"]), reverse=True)
    print("\nRESULTS  (same dataset, highest accuracy first)")
    print("-" * 76)
    for position, row in enumerate(successful, 1):
        print(f'{position:>2}. {row["accuracy"]:>7.2%}  F1 {row["f1"]:.4f}  {row["model"]}')
    output = HERE / "results" / f"benchmark-{stamp}"
    output.mkdir()
    document = dict(created=datetime.now(timezone.utc).isoformat(), source=str(source),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        selected_data_sha256=hashlib.sha256(dataset.read_bytes()).hexdigest(), sample=args.sample,
        seed=args.seed, count=len(selected), row_ids=selected.row_id.tolist(), python=sys.version,
        models=rows)
    import sklearn
    document["sklearn"] = sklearn.__version__
    (output / "results.json").write_text(json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame([{k: row.get(k) for k in ("model", "path", "ok", "accuracy", "f1", "correct", "count", "roc_auc", "brier", "load_seconds", "predict_seconds", "cleaning", "error")} for row in rows]).to_csv(output / "leaderboard.csv", index=False)
    lines = ["# Model test results", "", f"Reviews: {len(selected):,}. Same fixed exam for every model.",
        "", "A saved model may already have seen these reviews. No model is trained or changed by this tester.",
        "", "| Model | Accuracy | F1 |", "|---|---:|---:|"]
    for row in successful:
        lines.append(f'| {row["model"].replace("|", "/")} | {row["accuracy"]:.2%} | {row["f1"]:.4f} |')
    lines += ["", "Confusion matrices in results.json use rows = actual, columns = predicted, order [negative, positive].", ""]
    for row in rows:
        if not row["ok"]:
            lines += [f'Failed: {row["model"]}: {row["error"]}', ""]
        elif row.get("confident_errors"):
            lines += [f'## Confident mistakes: {row["model"]}', ""]
            for error in row["confident_errors"]:
                lines += [f'Row {error["row_id"]}: actual {error["actual"]}, predicted {error["predicted"]}, confidence {error["confidence"]:.1%}', "", error["text"], ""]
    (output / "report.md").write_text("\n".join(lines), encoding="utf-8")
    publish_pointer(args, output / "results.json")
    print(f"\nSaved results, leaderboard and report: {output.relative_to(HERE)}")
    print("Detailed per-review predictions are in the tester cache, linked from results.json.")
    return 0 if len(successful) == len(models) else 1


def interactive():
    print("\nNESTERUKS MODEL TESTER\nRead saved models. Compare their guesses. No training.\n")
    show_models()
    while True:
        print("\n1  Test a review\n2  Compare models on test reviews\n3  Refresh model list\n0  Exit")
        choice = input("Choose > ").strip()
        try:
            if choice == "0":
                return 0
            if choice == "1":
                predict(argparse.Namespace(text=input("English movie review > "), model=None, timeout=300))
            elif choice == "2":
                answer = input("How many reviews? Enter a number, or press Enter for all > ").strip()
                benchmark(argparse.Namespace(data=None, download=False, sample=int(answer) if answer else None,
                                             seed=42, model=None, timeout=300))
            elif choice == "3":
                show_models()
            else:
                print("Choose 1, 2, 3 or 0.")
        except (ValueError, OSError, ImportError) as exc:
            print(f"\nCould not finish: {exc}")


def parser():
    main = argparse.ArgumentParser(description=__doc__)
    commands = main.add_subparsers(dest="command")
    commands.add_parser("list", help="Discover saved models, including ones added later")
    commands.add_parser("gui", help="Open the native desktop interface")
    commands.add_parser("terminal", help="Open the original terminal menu")
    review = commands.add_parser("predict", help="Give every model the same movie review")
    review.add_argument("text", help="English movie review, in quotes")
    exam = commands.add_parser("benchmark", help="Compare models on one identical labeled test set")
    exam.add_argument("--data", type=Path, help="CSV or Parquet with text,label; a split column is filtered to test")
    exam.add_argument("--download", action="store_true", help="Download the official test set into this tester if no cached test set exists")
    exam.add_argument("--sample", type=int, help="Reproducible stratified subset; default uses all test reviews")
    exam.add_argument("--seed", type=int, default=42)
    for command in (review, exam):
        command.add_argument("--model", action="append", help="Filter by part of model name/path; repeat to select several")
        command.add_argument("--timeout", type=int, default=300, help="Maximum seconds for each model, default 300")
        command.add_argument("--result-file", type=Path, help=argparse.SUPPRESS)
        command.add_argument("--model-key", action="append", help=argparse.SUPPRESS)
    return main


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "_worker":
        worker(sys.argv[2])
        return 0
    # Running `python tester.py` also works when the shell's global Python lacks packages.
    candidates = [HERE / ".venv/Scripts/python.exe", HERE / ".venv/bin/python",
                  IMDB / "Nesteruks/.venv/Scripts/python.exe", IMDB / "Nesteruks/.runtime/python.exe"]
    available = next((p for p in candidates if p.exists()), None)
    if available is not None and os.path.normcase(str(available.parent.resolve())) != os.path.normcase(str(Path(sys.executable).parent.resolve())):
        try:
            return subprocess.call([str(available), "-B", str(HERE / "tester.py"), *sys.argv[1:]], cwd=HERE)
        except KeyboardInterrupt:
            return 130
    args = parser().parse_args()
    try:
        if args.command in (None, "gui"):
            try:
                from ui import main as gui_main
            except ImportError as exc:
                raise ImportError("The desktop interface needs PySide6-Essentials. Install requirements.txt in the tester's .venv, or use 'python tester.py terminal'.") from exc
            return gui_main()
        if getattr(args, "timeout", 1) < 1:
            raise ValueError("Timeout must be a positive number of seconds.")
        if getattr(args, "sample", None) is not None and args.sample < 2:
            raise ValueError("Sample size must be at least 2.")
        if args.command == "list":
            return show_models(args)
        if args.command == "predict":
            return predict(args)
        if args.command == "benchmark":
            return benchmark(args)
        return interactive()
    except (ValueError, OSError, ImportError, KeyError) as exc:
        print(f"Could not finish: {exc}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
