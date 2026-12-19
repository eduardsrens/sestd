import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from data_io import load_test_data, select_sample
from model_io import HERE, IMDB, AdaptedModel, ModelInfo, discover, load_model
from tester import run_worker


class ReversedClasses:
    classes_ = np.array([1, 0])
    def predict(self, texts):
        return np.ones(len(texts), dtype=int)
    def predict_proba(self, texts):
        return np.tile([.8, .2], (len(texts), 1))


class NoProbability:
    def predict(self, texts):
        return np.zeros(len(texts), dtype=int)


class TesterTests(unittest.TestCase):
    def setUp(self):
        (HERE / ".cache").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=HERE / ".cache")
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_new_models_are_discovered_without_restarting_code(self):
        student = self.root / "student"
        student.mkdir()
        (student / "first.joblib").write_bytes(b"fixture")
        self.assertEqual(len(discover(self.root, self.root / "absent.json")), 1)
        newcomer = self.root / "new_student"
        newcomer.mkdir()
        (newcomer / "new.pkl").write_bytes(b"fixture")
        (newcomer / ".venv").mkdir()
        (newcomer / ".venv/ignored.joblib").write_bytes(b"fixture")
        self.assertEqual(len(discover(self.root, self.root / "absent.json")), 2)

    def test_config_renames_and_disables_without_hiding_unregistered_models(self):
        for name in ("a.joblib", "b.joblib", "c.joblib"):
            (self.root / name).write_bytes(b"fixture")
        config = self.root / "models.json"
        config.write_text(json.dumps({"models": [{"path": "a.joblib", "name": "A nice name", "cleaning": "raw"},
                                                  {"path": "b.joblib", "enabled": False}]}))
        models = discover(self.root, config)
        self.assertEqual(len(models), 2)
        self.assertEqual(models[0].name, "A nice name")
        self.assertEqual(models[0].cleaning, "raw")

    def test_class_order_is_respected_and_confidence_not_invented(self):
        _, positive, confidence, _ = AdaptedModel(ReversedClasses(), None, "raw").predict(["review"])
        self.assertAlmostEqual(positive[0], .8)
        self.assertAlmostEqual(confidence[0], .8)
        _, positive, confidence, _ = AdaptedModel(NoProbability(), None, "raw").predict(["review"])
        self.assertIsNone(positive)
        self.assertIsNone(confidence)

    def test_pipeline_and_dict_bundle_load_and_unknown_words_are_flagged(self):
        texts = ["wonderful excellent film", "beautiful great film", "awful terrible film", "boring dreadful film"]
        labels = [1, 1, 0, 0]
        vectorizer = TfidfVectorizer().fit(texts)
        classifier = LogisticRegression().fit(vectorizer.transform(texts), labels)
        for artifact in [dict(model=classifier, vectorizer=vectorizer), Pipeline([("tfidf", vectorizer), ("clf", classifier)])]:
            target = self.root / "model.joblib"
            joblib.dump(artifact, target)
            model = load_model(ModelInfo(target, "fixture"))
            predictions, _, _, known = model.predict(["wonderful excellent", "zzqqxxx"])
            self.assertEqual(predictions[0], 1)
            self.assertEqual(known.tolist(), [True, False])

    def test_test_split_only_and_reproducible_sampling(self):
        frame = pd.DataFrame(dict(text=[f"review {i}" for i in range(100)], label=[0, 1]*50, split=["train"]*20 + ["test"]*80))
        target = self.root / "data.csv"
        frame.to_csv(target, index=False)
        data, _ = load_test_data(target)
        self.assertEqual(len(data), 80)
        one = select_sample(data, 20)
        two = select_sample(data, 20)
        self.assertEqual(one.index.tolist(), two.index.tolist())
        self.assertEqual(one.label.value_counts().to_dict(), {0: 10, 1: 10})
        with self.assertRaises(ValueError):
            select_sample(data, 1)

    def test_failure_is_returned_without_stopping_the_comparison(self):
        info = ModelInfo(IMDB / "missing_future_folder/model.joblib", "missing")
        result = run_worker(info, "predict", self.root / "job", 30, text="A good movie")
        self.assertFalse(result["ok"])
        self.assertIn("FileNotFoundError", result["error"])

    def test_timeout_is_reported(self):
        info = ModelInfo(IMDB / "missing_future_folder/model.joblib", "slow")
        with patch("tester.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 1)):
            result = run_worker(info, "predict", self.root / "job", 1, text="A movie")
        self.assertFalse(result["ok"])
        self.assertIn("longer than 1 seconds", result["error"])

    def test_write_guard_with_simulated_events_never_attempts_an_external_write(self):
        code = "import sys,os; import tester; tester.write_guard(); "
        code += "\ntry:\n sys.audit('open',str(tester.IMDB/'load_data.py'),'w',os.O_WRONLY)\n"
        code += "except PermissionError:\n print('blocked')\nelse:\n raise AssertionError('Guard failed')\n"
        code += "sys.audit('open',str(tester.HERE/'results/allowed.txt'),'w',os.O_WRONLY)"
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=HERE, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("blocked", result.stdout)


if __name__ == "__main__":
    unittest.main()
