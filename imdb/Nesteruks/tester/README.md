# Model Studio · Nesteruks tester

A native Python desktop app with a clean, Apple-inspired interface. It finds saved sentiment models under `imdb`, gives them the same reviews, and compares their answers. It does not train models or change any other folder. All requests, caches and results are written inside **`imdb/Nesteruks/tester`**. The original terminal commands are also available.

## Start

**Double-click `run.cmd` in File Explorer. Model Studio opens in its own window, without a browser.**

In PowerShell, from the repository root:

```powershell
cd "imdb/Nesteruks/tester"
.\run.cmd
```

Or run **`python tester.py`** or **`python app.py`** to open the desktop window. The launcher selects the tester's own environment when present, otherwise the existing `Nesteruks/.venv` environment. Other environments are used read-only; nothing is installed into them.

The interface has five simple screens:

1. **Try a review** — type an English review or pick an example, then click **Ask the models**. Each selected model gets the same words. Click an answer for details.
2. **Compare models** — choose original IMDB test reviews or your own labeled CSV/Parquet, select a quick or full exam, then click **Start comparison**. Results show accuracy, F1, a confusion matrix and confident mistakes.
3. **Choose models** — tick the models you want. New saved models appear automatically every eight seconds; **Refresh now** scans immediately. Unchecked models stay unchecked when new ones arrive.
4. **Saved results** — reopen earlier review tests and comparisons without running them again. Open the results folder to access JSON/CSV/Markdown exports.
5. **How it works** — simple explanations of the task and scores.

Tests run in background processes so the interface stays responsive. **Stop** / **Stop test** cancels the running test and its worker processes on Windows. The source models are never overwritten. Closing the window during a test asks whether to stop it. A failed model is shown alongside the successful ones with readable details.

For the original text menu, run **`python tester.py terminal`** or **`.\run.cmd terminal`**.

## Terminal commands

```powershell
.\run.cmd list
.\run.cmd gui
.\run.cmd terminal
.\run.cmd predict "The movie was wonderful. I loved it."
.\run.cmd predict "A terrible boring movie." --model Kitija --model Nesteruks/artifacts/full
.\run.cmd benchmark --sample 1000
.\run.cmd benchmark
.\run.cmd benchmark --data "C:/path/to/my_reviews.csv"
.\run.cmd benchmark --model Kitija --timeout 600
```

`python tester.py` accepts the same commands. `--model` matches part of a name or relative path; repeat it to select several models. Without it, all discovered models are tested. Each model runs in a separate Python process, with a default 300-second timeout. A failure is reported while the other models continue. A nonzero exit code indicates failed models or invalid input. The desktop uses exact model paths, so its checkboxes select precisely the intended files.

## Adding future models

Save a fitted **`.joblib`, `.pkl` or `.pickle`** file anywhere under a student's `imdb` folder. No tester code changes are needed. Start the tester again or choose **Refresh**. Environment/cache folders and the tester itself are excluded from discovery. Symbolic links are not followed. Code-only submissions are listed as missing a saved model; the tester does not run their training scripts.

Supported artifacts:

- A scikit-learn text **Pipeline** containing vectorization and classification.
- A dict containing `model`/`classifier`/`estimator` plus `vectorizer`/`tfidf`, or a `pipeline` entry.
- A two-item tuple/list containing a vectorizer and a classifier.
- A standalone classifier with exactly one sibling vectorizer file named `vectorizer`, `tfidf`, `tfidf_vectorizer` or `count_vectorizer`, using a supported extension.

Models must predict binary classes: `0`/`negative` and `1`/`positive`. Probabilities are shown only when the model actually provides `predict_proba`; decision scores are not presented as confidence. Unknown-word reviews are flagged when the first vectorizer can detect them. During benchmarking, such rows remain included in the score and their count is reported.

Custom Python classes/functions must be importable alongside the model. Each worker searches that model's folder and its ancestors up to `imdb`, preventing module collisions between submissions. Functions/classes serialized under `__main__` need an explicit module alias rather than a guessed replacement. Save future custom functions in an importable module, or register the model with a module alias.

For optional overrides, copy **`models.example.json` → `models.json`** inside this folder. Registered paths are relative to `imdb`. Unregistered models still appear automatically. Options let you rename a model, disable it, choose input cleaning, or supply module aliases such as `{"__main__": "my_model_module"}`. Aliases import that module without running its `if __name__ == "__main__"` block; imported modules must not train or create files as an import side effect. An accidental-write guard blocks Python file mutations outside this tester during loading/inference. Load only trusted serialized models: pickle/joblib files execute Python code and this guard is not a security sandbox.

Input cleaning:

- **auto** (default): pipelines with their own preprocessor receive raw text. A direct TF-IDF/count vectorizer without a custom preprocessor receives basic cleaned text, matching the existing submissions.
- **basic**: decode HTML entities, strip tags, collapse whitespace and lowercase before prediction.
- **raw**: pass text unchanged to the model.

The chosen cleaning mode, model SHA-256, dependency warnings and failures are recorded in the results. Different preprocessing conventions need an explicit override when auto-detection is unsuitable. TensorFlow/PyTorch/ONNX formats require an adapter and are not silently treated as scikit-learn models.

## Fair comparison

The default benchmark reads an existing official test split from `Nesteruks/data/test.parquet`, the tester's own cached copy, or `imdb/data/imdb.parquet` (only rows marked `test`). It never calls the shared data loader. If no cache is available, `benchmark --download` downloads the official Stanford IMDB test split from Hugging Face into **this tester's `data/` folder only**.

A custom CSV/Parquet file needs `text,label` columns and both classes. If it has a `split` column, only `test` rows are used. A sample is stratified and reproducible with seed 42. Every model sees the exact same selected reviews and row IDs; failed models never change that selection.

Results include accuracy, positive-class F1, a confusion matrix, timings, and ROC AUC/Brier score when probabilities exist. Up to three high-confidence mistakes are saved for each probabilistic model. This tester cannot know which reviews a model saw during training: a custom or previously trained model's score is not proof of unseen-data performance. Small synthetic/custom models are still discovered, with their full paths shown so you can select the intended benchmark model.

## Saved outputs

- `results/review-*.json`: per-model predictions for a typed review.
- `results/benchmark-*/results.json`: complete scores, model/data hashes, settings, warnings, failures and sample row IDs.
- `results/benchmark-*/leaderboard.csv`: sortable comparison table.
- `results/benchmark-*/report.md`: readable results and confident mistakes.
- `.cache/benchmark-*/model-*/predictions.parquet`: detailed per-review answers, linked from the JSON report.

Existing inputs are opened for reading. Imported model modules have bytecode generation disabled; library/temp cache paths point into this folder. No weights, training code or another student's report are edited.

## Independent installation (optional)

If the existing environment is unavailable, create an environment **inside this tester**:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.cmd
```

The prepared tester environment has scikit-learn 1.10.0. When a saved model identifies a different training version, the tester searches existing `.venv` interpreters under the student folders and retries with an exact matching version. This lets the current 1.10 and 1.8 models run side by side without changing either environment. The selected interpreter/version and retry attempts are recorded in the results. A model without a matching runtime fails individually and is excluded from ranking; its warning is never silently ignored. Runtime discovery refreshes for each new comparison.

For unusual environments, a model's optional `python` setting in `models.json` can name a Python executable (absolute, or relative to this tester). That interpreter must already contain the matching model dependencies. The tester never installs packages into another folder automatically.

Run the tester checks with `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
