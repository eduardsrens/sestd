import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import pandas as pd
import tester
from model_io import HERE, IMDB, ModelInfo

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from ui import Studio, configure_app
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "Install PySide6-Essentials for the native interface")
class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure_app(cls.app)

    def setUp(self):
        self.window = Studio()
        self.window.watch.stop()
        self.window.show()
        self.app.processEvents()
        self.temp = tempfile.TemporaryDirectory(dir=HERE / ".cache")

    def tearDown(self):
        if self.window.process:
            self.window.stop_job()
            self.wait_finished()
        self.window.close()
        self.app.processEvents()
        self.temp.cleanup()

    def wait_finished(self, timeout=90):
        deadline = time.monotonic() + timeout
        while self.window.process is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.015)
        self.app.processEvents()
        self.assertIsNone(self.window.process, "UI test did not finish in time")

    def select_original(self):
        key = "Nesteruks/artifacts/full/model.joblib"
        if not (IMDB / key).exists():
            self.skipTest("Original fitted model is unavailable")
        self.window.set_all(False)
        for i in range(self.window.model_list.count()):
            item = self.window.model_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == key:
                item.setCheckState(Qt.CheckState.Checked)
        self.assertEqual(self.window.selected_keys(), [key])

    def test_selection_validation_navigation_and_new_model_refresh(self):
        self.window.set_all(False)
        self.window.review.setPlainText("A wonderful film")
        self.window.start_review()
        self.assertIsNone(self.window.process)
        self.assertIn("at least one", self.window.review_status.text())
        self.window.review.clear()
        self.window.start_review()
        self.assertIn("Type a review", self.window.review_status.text())
        for index in range(5):
            self.window.navigation.button(index).click()
            self.assertEqual(self.window.stack.currentIndex(), index)
        before = self.window.models.copy()
        original_selection = set(self.window.selected_keys())
        added = Path(self.temp.name) / "future.joblib"
        added.write_bytes(b"not-loaded-in-this-discovery-test")
        with patch("ui.discover", return_value=before + [ModelInfo(added, "future")]):
            self.window.refresh_models(force=True)
        self.assertEqual(self.window.model_list.count(), len(before)+1)
        self.assertTrue(original_selection <= set(self.window.selected_keys()))
        self.assertIn(added.relative_to(IMDB).as_posix(), self.window.selected_keys())

    def test_real_review_uses_only_selected_models_and_saves_result(self):
        self.select_original()
        self.window.review.setPlainText("A wonderful excellent film. I loved it.")
        self.window.review_button.click()
        self.assertFalse(self.window.review_button.isEnabled())
        self.wait_finished()
        self.assertEqual(self.window.review_table.rowCount(), 1, self.window.review_status.text())
        self.assertEqual(self.window.review_table.item(0, 1).text(), "Liked it")
        self.assertTrue(self.window.result_path.is_relative_to(HERE / "results"))
        document = json.loads(self.window.result_path.read_text(encoding="utf-8"))
        self.assertEqual(len(document["models"]), 1)
        self.assertTrue(document["models"][0]["ok"])
        self.assertIn("Ready", self.window.compare_status.text())

    def test_real_file_comparison_and_history_reopen(self):
        self.select_original()
        path = Path(self.temp.name) / "exam.csv"
        pd.DataFrame({"text": [f"A wonderful excellent film I loved number {i}" for i in range(10)] +
            [f"A terrible awful film I hated number {i}" for i in range(10)], "label": [1]*10+[0]*10}).to_csv(path, index=False)
        before = path.read_bytes()
        self.window.data_path = path
        self.window.source.setCurrentIndex(1)
        self.window.compare_button.click()
        self.wait_finished()
        self.assertEqual(self.window.leaderboard.rowCount(), 1, self.window.compare_status.text())
        self.assertEqual(self.window.stats[1].text(), "20")
        self.assertIn("Actually negative", self.window.matrix.text())
        self.assertEqual(path.read_bytes(), before)
        saved = self.window.result_path
        self.window.refresh_history()
        for index in range(self.window.history.count()):
            if Path(self.window.history.item(index).data(Qt.ItemDataRole.UserRole)) == saved:
                self.window.history.setCurrentRow(index)
                break
        self.window.open_history()
        self.assertEqual(self.window.stack.currentIndex(), 1)
        self.assertEqual(self.window.result_path, saved)

    def test_stop_running_process_and_restore_controls(self):
        self.select_original()
        self.window.review.setPlainText("A beautiful movie")
        self.window.start_review()
        deadline = time.monotonic()+3
        while self.window.process is not None and not self.window.process.processId() and time.monotonic()<deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.window.stop_job()
        self.wait_finished()
        self.assertTrue(self.window.cancelled)
        self.assertTrue(self.window.review_button.isEnabled())
        self.assertIn("stopped", self.window.review_status.text())


if __name__ == "__main__":
    unittest.main()
