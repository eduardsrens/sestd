"""Model Studio: native Qt interface for the read-only model tester."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime
sys.dont_write_bytecode = True

from PySide6.QtCore import Qt, QTimer, QProcess, QProcessEnvironment, QUrl
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QScrollArea, QPlainTextEdit,
    QComboBox, QProgressBar, QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QButtonGroup, QListWidget, QListWidgetItem, QLayout, QCheckBox)
from model_io import HERE, IMDB, clean_text, discover

STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 14px; color: #242735; }
QMainWindow, QWidget#Surface { background: #f7f8fb; }
QFrame#Sidebar { background: #eceef3; border-right: 1px solid #dfe3eb; }
QFrame#Card { background: white; border: 1px solid #e1e5ef; border-radius: 17px; }
QLabel { background: transparent; }
QLabel#Title { font-size: 34px; font-weight: 700; letter-spacing: -1px; }
QLabel#Heading { font-size: 19px; font-weight: 650; }
QLabel#Muted { font-size: 13px; color: #747d90; }
QLabel#Eyebrow { font-size: 11px; font-weight: 650; color: #7c869b; letter-spacing: 1px; }
QLabel#Metric { font-size: 29px; font-weight: 700; letter-spacing: -1px; }
QPushButton { background: white; border: 1px solid #dce1ed; border-radius: 9px; padding: 10px 16px; }
QPushButton:hover { background: #f1f5ff; border-color: #b7c8ec; }
QPushButton:pressed { background: #e5eeff; }
QPushButton:disabled { background: #f2f4f8; color: #a6aebf; border-color: #e5e9f1; }
QPushButton#Primary { background: #3478f6; color: white; border: none; font-weight: 650; padding: 13px 22px; }
QPushButton#Primary:hover { background: #2464df; }
QPushButton#Primary:disabled { background: #bdcff6; color: #f7faff; }
QPushButton#Nav { text-align: left; background: transparent; border: none; padding: 13px 16px; color: #626d82; }
QPushButton#Nav:hover { background: #e1e6f0; }
QPushButton#Nav:checked { background: #dce8ff; color: #2664d1; font-weight: 650; }
QPlainTextEdit { background: #fafbfe; border: 1px solid #dfe5f1; border-radius: 11px; padding: 14px; font-size: 15px; selection-background-color: #cfe0ff; }
QPlainTextEdit:focus { border-color: #79a6f8; }
QComboBox { background: white; border: 1px solid #dce1ed; border-radius: 8px; padding: 10px; min-height: 20px; }
QComboBox QAbstractItemView { background: white; selection-background-color: #dce8ff; }
QProgressBar { background: #ecf0f7; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }
QProgressBar::chunk { background: #3478f6; border-radius: 4px; }
QTableWidget, QListWidget { background: white; border: 1px solid #e1e5ef; border-radius: 12px; selection-background-color: #e9f0ff; selection-color: #242735; }
QListWidget::item { padding: 14px 12px; border-bottom: 1px solid #f0f2f7; }
QHeaderView::section { background: #f3f6fc; border: none; padding: 12px 9px; font-weight: 650; color: #707c93; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { width: 9px; background: transparent; }
QScrollBar::handle:vertical { background: #cbd3e1; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""


def text(value, kind=None):
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if kind:
        widget.setObjectName(kind)
    return widget


def action(value, callback, primary=False):
    widget = QPushButton(value)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        widget.setObjectName("Primary")
    widget.clicked.connect(callback)
    return widget


def panel():
    widget = QFrame()
    widget.setObjectName("Card")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(23, 23, 23, 23)
    layout.setSpacing(13)
    layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    return widget, layout


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    widget.verticalHeader().hide()
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setShowGrid(False)
    return widget


def table_row(widget, index, values):
    for column, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        item.setToolTip(str(value))
        widget.setItem(index, column, item)
    widget.setRowHeight(index, 48)


def short_name(row):
    path = row.get("path", row.get("model", "Model"))
    owner = path.split("/")[0]
    if "/artifacts/runs/" in path:
        return owner + " · " + path.split("/")[-2].replace("lesson-", "lesson ")
    if "/artifacts/full/" in path:
        return owner + " · original"
    return owner


class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Model Studio · Nesteruks tester")
        self.resize(1240, 900)
        self.setMinimumSize(1020, 720)
        self.models = []
        self.signature = None
        self.process = None
        self.cancelled = False
        self.job_kind = None
        self.output_pointer = None
        self.output_log = ""
        self.data_path = None
        self.result = None
        self.result_path = None
        self.history_paths = []
        shell = QWidget()
        shell.setObjectName("Surface")
        self.setCentralWidget(shell)
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(205)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(18, 30, 18, 24)
        nav.setSpacing(9)
        logo = text("M", "Metric")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(44, 44)
        logo.setStyleSheet("background: #3478f6; color: white; border-radius: 13px;")
        nav.addWidget(logo)
        nav.addSpacing(9)
        nav.addWidget(text("Model Studio", "Heading"))
        nav.addWidget(text("NESTERUKS TESTER", "Eyebrow"))
        nav.addSpacing(25)
        self.stack = QStackedWidget()
        self.navigation = QButtonGroup(self)
        for index, name in enumerate(["Try a review", "Compare models", "Choose models", "Saved results", "How it works"]):
            control = QPushButton(name)
            control.setObjectName("Nav")
            control.setCheckable(True)
            control.setCursor(Qt.CursorShape.PointingHandCursor)
            self.navigation.addButton(control, index)
            nav.addWidget(control)
        self.navigation.idClicked.connect(self.stack.setCurrentIndex)
        self.navigation.button(0).setChecked(True)
        nav.addStretch()
        self.model_count = text("Looking for models…", "Heading")
        nav.addWidget(self.model_count)
        nav.addWidget(text("New models appear\nautomatically.", "Muted"))
        nav.addSpacing(18)
        nav.addWidget(text("READ-ONLY MODELS", "Eyebrow"))
        nav.addWidget(text("Saved weights stay safe.\nResults stay in this tester.", "Muted"))
        outer.addWidget(sidebar)
        outer.addWidget(self.stack, 1)
        self.build_review()
        self.build_compare()
        self.build_models()
        self.build_history()
        self.build_guide()
        self.refresh_models()
        self.refresh_history()
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.refresh_models)
        self.watch.start(8000)
        self.statusBar().showMessage("Ready. Type a movie review, or choose an example.")
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start_review)

    def page(self, eyebrow, title, description):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("Surface")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(36, 32, 36, 30)
        layout.setSpacing(19)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.addWidget(text(eyebrow.upper(), "Eyebrow"))
        layout.addWidget(text(title, "Title"))
        layout.addWidget(text(description, "Muted"))
        scroll.setWidget(body)
        self.stack.addWidget(scroll)
        return layout

    def go(self, index):
        self.navigation.button(index).setChecked(True)
        self.stack.setCurrentIndex(index)

    def build_review(self):
        layout = self.page("One thought, different perspectives", "What do the models think?", "Write an English movie review. Give every selected model the same words.")
        row = QHBoxLayout()
        card, box = panel()
        box.addWidget(text("Your movie review", "Heading"))
        self.review = QPlainTextEdit()
        self.review.setPlaceholderText("The acting was wonderful, and I loved the ending…")
        self.review.setMinimumHeight(155)
        self.review.setAccessibleName("English movie review")
        self.review.textChanged.connect(self.review_changed)
        box.addWidget(self.review)
        examples = QHBoxLayout()
        examples.addWidget(text("Try one:", "Muted"))
        examples.addWidget(action("Liked it", lambda: self.review.setPlainText("The movie was wonderful, with beautiful acting and a moving story. I loved it.")))
        examples.addWidget(action("Didn't like it", lambda: self.review.setPlainText("A terrible boring movie. The acting was awful and the story was pointless. I hated it.")))
        examples.addStretch()
        box.addLayout(examples)
        self.review_button = action("Ask the models  →", self.start_review, True)
        review_controls = QHBoxLayout()
        review_controls.addWidget(self.review_button, 1)
        self.review_stop = action("Stop", self.stop_job)
        self.review_stop.setEnabled(False)
        review_controls.addWidget(self.review_stop)
        box.addLayout(review_controls)
        self.review_status = text("Nothing is sent to an online AI service. Ctrl + Enter also works.", "Muted")
        box.addWidget(self.review_status)
        row.addWidget(card, 3)
        card, box = panel()
        box.addWidget(text("READY TO COMPARE", "Eyebrow"))
        self.selection_metric = text("—", "Metric")
        box.addWidget(self.selection_metric)
        box.addWidget(text("models selected", "Muted"))
        box.addSpacing(15)
        box.addWidget(text("A different model can have a different opinion. Confidence is a guess, not a promise.", "Muted"))
        box.addStretch()
        box.addWidget(action("Choose models…", lambda: self.go(2)))
        row.addWidget(card, 1)
        layout.addLayout(row)
        layout.addWidget(text("Their answers", "Heading"))
        self.review_table = table(["Model", "The model's guess", "Confidence"])
        self.review_table.setMinimumHeight(280)
        self.review_table.cellClicked.connect(self.review_detail)
        layout.addWidget(self.review_table)
        self.review_notes = QPlainTextEdit()
        self.review_notes.setReadOnly(True)
        self.review_notes.setPlaceholderText("Select an answer for details, warnings or an explanation of a failed model.")
        self.review_notes.setMaximumHeight(120)
        layout.addWidget(self.review_notes)

    def review_changed(self):
        if hasattr(self, "review_status"):
            self.review_status.setText("Review changed. Ask the models to get fresh answers.")
        if hasattr(self, "review_table"):
            self.review_table.setRowCount(0)
            self.review_notes.clear()

    def build_compare(self):
        layout = self.page("A fairer way to compare", "Same exam. Every model.", "Check accuracy on the exact same reviews. Models are tested, never trained.")
        card, box = panel()
        box.addWidget(text("Choose the exam", "Heading"))
        source_row = QHBoxLayout()
        self.source = QComboBox()
        self.source.addItems(["Original IMDB test reviews", "My labeled CSV or Parquet"])
        source_row.addWidget(self.source, 1)
        self.file_button = action("Choose a test file…", self.choose_data)
        source_row.addWidget(self.file_button)
        box.addLayout(source_row)
        self.data_caption = text("Your own file needs text and label columns. 1 = positive, 0 = negative.", "Muted")
        box.addWidget(self.data_caption)
        options = QHBoxLayout()
        self.sample = QComboBox()
        for title, count in [("Quick check · 1,000 reviews", 1000), ("Just a taste · 100 reviews", 100),
                             ("Bigger check · 5,000 reviews", 5000), ("Full exam · all reviews", None)]:
            self.sample.addItem(title, count)
        options.addWidget(self.sample, 1)
        self.compare_button = action("Start comparison  →", self.start_compare, True)
        options.addWidget(self.compare_button)
        box.addLayout(options)
        self.download = QCheckBox("Download original test data if it is missing (saved inside this tester)")
        self.download.setChecked(True)
        box.addWidget(self.download)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        box.addWidget(self.progress)
        footer = QHBoxLayout()
        self.compare_status = text("Ready. The quick check is a useful first step.", "Muted")
        footer.addWidget(self.compare_status, 1)
        self.stop_button = action("Stop test", self.stop_job)
        self.stop_button.setEnabled(False)
        footer.addWidget(self.stop_button)
        box.addLayout(footer)
        layout.addWidget(card)
        stats = QHBoxLayout()
        self.stats = []
        for name in ["BEST ACCURACY", "REVIEWS IN THIS EXAM", "MODELS FINISHED"]:
            card, box = panel()
            box.addWidget(text(name, "Eyebrow"))
            value = text("—", "Metric")
            box.addWidget(value)
            self.stats.append(value)
            stats.addWidget(card)
        layout.addLayout(stats)
        self.leaderboard = table(["Model", "Correct answers", "Accuracy", "F1 score"])
        self.leaderboard.setMinimumHeight(270)
        self.leaderboard.cellClicked.connect(self.benchmark_detail)
        layout.addWidget(self.leaderboard)
        self.exam_caption = text("Scores apply to this exam only. Some models may have seen these reviews before. Small score differences may be chance.", "Muted")
        layout.addWidget(self.exam_caption)
        card, box = panel()
        box.addWidget(text("A closer look", "Heading"))
        self.matrix = QLabel()
        self.matrix.setTextFormat(Qt.TextFormat.PlainText)
        self.matrix.setStyleSheet("font-family: Consolas; color: #4a5874; padding: 10px; background: #f6f8fc; border-radius: 8px;")
        box.addWidget(self.matrix)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(190)
        self.details.setPlaceholderText("Select a model above to see its mistakes, runtime or error details.")
        box.addWidget(self.details)
        layout.addWidget(card)

    def build_models(self):
        layout = self.page("Bring the whole class", "Choose your models.", "Models are found inside the imdb folders. New saved models appear automatically.")
        card, box = panel()
        controls = QHBoxLayout()
        self.refresh_button = action("Refresh now", lambda: self.refresh_models(force=True))
        controls.addWidget(self.refresh_button)
        controls.addWidget(action("Select all", lambda: self.set_all(True)))
        controls.addWidget(action("Select none", lambda: self.set_all(False)))
        controls.addStretch()
        self.selection_caption = text("", "Muted")
        controls.addWidget(self.selection_caption)
        box.addLayout(controls)
        self.model_list = QListWidget()
        self.model_list.setMinimumHeight(360)
        self.model_list.itemChanged.connect(self.selection_changed)
        box.addWidget(self.model_list)
        self.models_note = text("", "Muted")
        box.addWidget(self.models_note)
        layout.addWidget(card)
        layout.addWidget(text("Supports scikit-learn .joblib, .pkl and .pickle models. Different library versions use separate matching runtimes where available. Models that cannot load show a clear error while the others continue.", "Muted"))
        layout.addStretch()

    def selected_keys(self):
        return [self.model_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.model_list.count())
                if self.model_list.item(i).checkState() == Qt.CheckState.Checked]

    def set_all(self, checked):
        if self.process:
            return
        for i in range(self.model_list.count()):
            self.model_list.item(i).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def selection_changed(self, item=None):
        count = len(self.selected_keys())
        self.selection_metric.setText(str(count))
        self.selection_caption.setText(f"{count} selected")

    def refresh_models(self, force=False):
        if self.process:
            return
        try:
            models = discover()
            signature = [(m.key, m.path.stat().st_size, m.path.stat().st_mtime_ns) for m in models]
            if signature == self.signature and not force:
                return
            old_keys = {self.model_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.model_list.count())}
            selected = set(self.selected_keys())
            self.models, self.signature = models, signature
            self.model_list.blockSignals(True)
            self.model_list.clear()
            for model in models:
                item = QListWidgetItem(f"{short_name({'path': model.key})}\n{model.key}")
                item.setData(Qt.ItemDataRole.UserRole, model.key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if model.key in selected or model.key not in old_keys else Qt.CheckState.Unchecked)
                item.setToolTip(f"{model.path}\n{model.path.stat().st_size/1024/1024:.1f} MB · Read-only")
                self.model_list.addItem(item)
            self.model_list.blockSignals(False)
            self.selection_changed()
            self.model_count.setText(f"{len(models)} models found")
            owners = {m.path.relative_to(IMDB).parts[0] for m in models}
            missing = sorted(p.name for p in IMDB.iterdir() if p.is_dir() and p != HERE and not p.name.startswith(".")
                             and p.name not in owners and any(p.glob("*.py")))
            self.models_note.setText("No saved model yet: " + ", ".join(missing) if missing else "Every code folder has a saved model. New models are checked every eight seconds.")
        except (OSError, ValueError, KeyError) as exc:
            self.models_note.setText(f"Could not refresh: {exc}")

    def choose_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose labeled test reviews", "", "Labeled reviews (*.csv *.parquet)")
        if path:
            self.data_path = Path(path)
            self.source.setCurrentIndex(1)
            self.data_caption.setText(f"Read-only test file: {self.data_path.name}")

    def start_review(self):
        if self.process:
            return
        review = self.review.toPlainText()
        if not clean_text(review):
            self.review_status.setText("Type a review first, or choose one of the examples.")
            return
        if len(review) > 100000:
            self.review_status.setText("Please use fewer than 100,000 characters.")
            return
        self.launch("predict", ["predict", review])

    def start_compare(self):
        if self.process:
            return
        args = ["benchmark"]
        if self.source.currentIndex() == 1:
            if self.data_path is None:
                self.compare_status.setText("Choose a labeled CSV or Parquet file first.")
                return
            args += ["--data", str(self.data_path)]
        elif self.download.isChecked():
            args.append("--download")
        if self.sample.currentData() is not None:
            args += ["--sample", str(self.sample.currentData())]
        self.launch("benchmark", args)

    def launch(self, kind, args):
        keys = self.selected_keys()
        if not keys:
            message = "Choose at least one model on the Choose models screen."
            self.review_status.setText(message)
            self.compare_status.setText(message)
            return
        self.output_pointer = HERE / ".cache" / datetime.now().strftime("gui-%Y%m%d-%H%M%S-%f.json")
        self.output_pointer.parent.mkdir(exist_ok=True)
        args += ["--result-file", str(self.output_pointer)]
        for key in keys:
            args += ["--model-key", key]
        self.job_kind = kind
        self.previous_compare_status = self.compare_status.text()
        self.cancelled = False
        self.output_log = ""
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(HERE))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUTF8", "1")
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.set_busy(True)
        if kind == "benchmark":
            self.progress.setRange(0, 0)
            self.compare_status.setText("Opening the test reviews…")
        else:
            self.review_status.setText("Asking the models… You can keep using the other screens.")
            self.compare_status.setText("A review test is running. You can start a comparison when it finishes.")
        self.statusBar().showMessage("A test is running. Models and source files stay read-only.")
        self.process.start(sys.executable, ["-B", "-u", str(HERE / "tester.py"), *args])

    def set_busy(self, busy):
        for widget in [self.review_button, self.compare_button, self.model_list, self.refresh_button,
                       self.source, self.sample, self.file_button, self.download]:
            widget.setEnabled(not busy)
        self.review.setReadOnly(busy)
        self.stop_button.setEnabled(busy)
        self.review_stop.setEnabled(busy)

    def read_output(self):
        if self.process is None:
            return
        self.output_log += bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        matches = re.findall(r"\[(\d+)/(\d+)\] Checking (.+)", self.output_log)
        if matches:
            current, total, name = matches[-1]
            self.progress.setRange(0, int(total))
            self.progress.setValue(int(current)-1)
            self.compare_status.setText(f"Checking model {current} of {total}: {name}")

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.finished(-1, QProcess.ExitStatus.CrashExit)

    def finished(self, code, status):
        if self.process is None:
            return
        self.read_output()
        self.process.deleteLater()
        self.process = None
        self.set_busy(False)
        if self.job_kind == "benchmark":
            self.progress.setRange(0, 100)
            self.progress.setValue(0 if self.cancelled else 100)
        else:
            self.compare_status.setText(self.previous_compare_status)
        try:
            if self.cancelled:
                message = "Test stopped. Saved models were not changed."
                self.compare_status.setText(message)
                self.review_status.setText(message)
                return
            if not self.output_pointer.exists():
                error = self.output_log.strip().splitlines()[-1] if self.output_log.strip() else "The test could not start."
                self.review_status.setText(error)
                self.compare_status.setText(error)
                return
            pointer = json.loads(self.output_pointer.read_text(encoding="utf-8"))
            path = (HERE / pointer["result"]).resolve()
            if not path.is_relative_to(HERE / "results"):
                raise ValueError("The result must be inside this tester's results folder.")
            document = json.loads(path.read_text(encoding="utf-8"))
            self.result, self.result_path = document, path
            if self.job_kind == "predict":
                self.review.setPlainText(document["text"])
                self.show_review(document)
                if self.stack.currentIndex() == 0:
                    self.stack.currentWidget().ensureWidgetVisible(self.review_table)
            else:
                self.show_benchmark(document)
                if self.stack.currentIndex() == 1:
                    self.stack.currentWidget().ensureWidgetVisible(self.leaderboard)
            self.refresh_history()
            self.statusBar().showMessage(f"Finished. Results saved to {path.relative_to(HERE)}")
        except (ValueError, KeyError, OSError) as exc:
            self.compare_status.setText(f"Could not read the result: {exc}")
            self.review_status.setText(f"Could not read the result: {exc}")
        finally:
            self.refresh_models()

    def show_review(self, document):
        self.review_rows = document["models"]
        self.review_table.setRowCount(len(self.review_rows))
        for i, row in enumerate(self.review_rows):
            if not row["ok"]:
                verdict, confidence, color = "Could not test", "—", "#b26851"
            elif row.get("known_words") is False:
                verdict, confidence, color = "Needs more familiar words", "—", "#b26851"
            else:
                verdict = "Liked it" if row["prediction"] else "Didn't like it"
                confidence = f'{row["confidence"]:.1%}' if row.get("confidence") is not None else "Not provided"
                color = "#219579" if row["prediction"] else "#cf6576"
            table_row(self.review_table, i, [short_name(row), verdict, confidence])
            self.review_table.item(i, 0).setToolTip(row["path"])
            self.review_table.item(i, 1).setForeground(QColor(color))
        ok = sum(row["ok"] for row in self.review_rows)
        self.review_status.setText(f"Finished · {ok} of {len(self.review_rows)} models answered. Select an answer for details.")
        if self.review_rows:
            self.review_detail(0, 0)

    def review_detail(self, index, column):
        if not hasattr(self, "review_rows") or index >= len(self.review_rows):
            return
        row = self.review_rows[index]
        parts = [row["path"]]
        if not row["ok"]:
            parts += [row.get("error", "This model could not finish.")]
        elif row.get("known_words") is False:
            parts += ["No familiar words were found. Try a longer English movie review."]
        else:
            if row.get("probability_positive") is not None:
                parts += [f'Positive probability: {row["probability_positive"]:.3f}. Confidence is an uncalibrated model estimate.']
            parts += [f'Input cleaning: {row.get("cleaning", "auto")}. scikit-learn: {row.get("sklearn", "unknown")}.']
        parts += row.get("warnings", [])
        self.review_notes.setPlainText("\n".join(parts))

    def show_benchmark(self, document):
        self.benchmark_rows = sorted(document["models"], key=lambda r: (r["ok"], r.get("accuracy", 0), r.get("f1", 0)), reverse=True)
        successful = [r for r in self.benchmark_rows if r["ok"]]
        self.stats[0].setText(f'{successful[0]["accuracy"]:.2%}' if successful else "—")
        self.stats[1].setText(f'{document["count"]:,}')
        self.stats[2].setText(f'{len(successful)} / {len(self.benchmark_rows)}')
        self.leaderboard.setRowCount(len(self.benchmark_rows))
        for i, row in enumerate(self.benchmark_rows):
            values = [short_name(row), f'{row["correct"]:,} / {row["count"]:,}', f'{row["accuracy"]:.2%}', f'{row["f1"]:.4f}'] if row["ok"] else [short_name(row), "Could not test", "—", "—"]
            table_row(self.leaderboard, i, values)
            self.leaderboard.item(i, 0).setToolTip(row["path"])
            if row["ok"]:
                self.leaderboard.item(i, 2).setForeground(QColor("#219579"))
        self.compare_status.setText(f'Finished. {len(successful)} of {len(self.benchmark_rows)} models tested on {document["count"]:,} identical reviews.')
        self.exam_caption.setText(f'Exam: {Path(document["source"]).name} · seed {document["seed"]}. Some models may have seen these reviews before; small score differences may be chance.')
        if self.benchmark_rows:
            self.benchmark_detail(0, 0)

    def benchmark_detail(self, index, column):
        if not hasattr(self, "benchmark_rows") or index >= len(self.benchmark_rows):
            return
        row = self.benchmark_rows[index]
        self.matrix.clear()
        parts = [row["path"]]
        if not row["ok"]:
            parts.append(row.get("error", "This model could not finish."))
        else:
            matrix = row["confusion_matrix"]
            self.matrix.setText(f'                    Guessed negative    Guessed positive\nActually negative   {matrix[0][0]:>12,}    {matrix[0][1]:>16,}\nActually positive   {matrix[1][0]:>12,}    {matrix[1][1]:>16,}')
            parts += [f'F1: {row["f1"]:.4f} · scikit-learn {row.get("sklearn", "unknown")} · input cleaning: {row.get("cleaning", "auto")}.']
            if row.get("unknown_word_reviews"):
                parts.append(f'{row["unknown_word_reviews"]} reviews had no familiar words; they are still included in the score.')
            for error in row.get("confident_errors") or []:
                parts.append(f'\nConfident mistake · row {error["row_id"]} · {error["confidence"]:.1%} confidence\nActual: {"positive" if error["actual"] else "negative"}; guessed: {"positive" if error["predicted"] else "negative"}.\n{error["text"]}')
            if not row.get("confident_errors"):
                parts.append("No confident mistakes were recorded, or this model does not provide probabilities.")
        parts += row.get("warnings", [])
        self.details.setPlainText("\n".join(parts))

    def build_history(self):
        layout = self.page("Your comparison notebook", "Pick up where you left off.", "Every finished test is saved inside this tester. Open a previous result to see it again.")
        row = QHBoxLayout()
        row.addWidget(action("Refresh results", self.refresh_history))
        row.addWidget(action("Open results folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(HERE / "results")))))
        row.addStretch()
        layout.addLayout(row)
        self.history = QListWidget()
        self.history.setMinimumHeight(350)
        self.history.itemDoubleClicked.connect(lambda item: self.open_history())
        layout.addWidget(self.history)
        layout.addWidget(action("View selected result  →", self.open_history, True))
        self.history_status = text("Double-click a result to open it. JSON, CSV and Markdown files are saved alongside the original terminal reports.", "Muted")
        layout.addWidget(self.history_status)
        layout.addStretch()

    def refresh_history(self):
        self.history.clear()
        paths = list((HERE / "results").glob("review-*.json")) + list((HERE / "results").glob("benchmark-*/results.json"))
        self.history_paths = sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for path in self.history_paths:
            kind = "Model comparison" if path.name == "results.json" else "Review test"
            stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d %b %Y · %H:%M")
            item = QListWidgetItem(f"{kind}    ·    {stamp}\n{path.parent.name if path.name == 'results.json' else path.stem}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.history.addItem(item)
        if self.history.count():
            self.history.setCurrentRow(0)

    def open_history(self):
        item = self.history.currentItem()
        if item is None:
            self.history_status.setText("Run a review test or a model comparison first.")
            return
        try:
            path = Path(item.data(Qt.ItemDataRole.UserRole)).resolve()
            if not path.is_relative_to(HERE / "results"):
                raise ValueError("Only results inside this tester can be opened.")
            document = json.loads(path.read_text(encoding="utf-8"))
            self.result, self.result_path = document, path
            if "text" in document:
                if self.process is None:
                    self.review.setPlainText(document["text"])
                self.show_review(document)
                self.go(0)
            else:
                self.show_benchmark(document)
                self.go(1)
        except (OSError, ValueError, KeyError) as exc:
            self.history_status.setText(f"Could not open this result: {exc}")

    def build_guide(self):
        layout = self.page("The simple version", "Think of a classroom.", "Every model is a different student. This app gives them the same question.")
        for title, description in [
            ("1. Choose the students", "Open Choose models. Tick the models you want to test. New saved models are found automatically, even if they are added later."),
            ("2. Ask one question", "On Try a review, write what you thought of a movie. Each selected model guesses whether you liked it. A confidence number shows how strongly it leans that way; it can still be wrong."),
            ("3. Give everyone the same exam", "On Compare models, choose the original IMDB test reviews or your own file with the right answers. Every selected model gets the same reviews. Accuracy means how many answers it got right."),
            ("4. Keep a notebook", "Finished tests appear in Saved results. Select a model in the comparison table to inspect where it got confused and its most confident wrong answers."),
            ("Saved models stay safe", "The tester reads model files and uses matching library versions when available. It does not teach, retrain or overwrite them. Outputs are saved only in imdb/Nesteruks/tester."),
            ("What a score cannot tell us", "A model might have seen some test reviews before. Small score differences can be chance, and different datasets are different exams. A high score is not a promise that every future answer will be right.")]:
            card, box = panel()
            box.addWidget(text(title, "Heading"))
            box.addWidget(text(description, "Muted"))
            layout.addWidget(card)

    def stop_job(self):
        if not self.process:
            return
        self.cancelled = True
        self.stop_button.setEnabled(False)
        self.review_stop.setEnabled(False)
        self.compare_status.setText("Stopping the test…")
        pid = int(self.process.processId())
        if sys.platform == "win32" and pid:
            try:
                result = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                if result.returncode != 0:
                    self.process.kill()
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
        else:
            self.process.kill()

    def closeEvent(self, event):
        if self.process:
            reply = QMessageBox.question(self, "A test is running", "Stop the test and close Model Studio?")
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.stop_job()
            if self.process:
                self.process.waitForFinished(10000)
        event.accept()


def configure_app(app):
    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf"):
            if (fonts / name).exists():
                QFontDatabase.addApplicationFont(str(fonts / name))
    app.setFont(QFont("Segoe UI", 10))
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in [(QPalette.ColorRole.Window, "#f7f8fb"), (QPalette.ColorRole.Base, "#ffffff"),
        (QPalette.ColorRole.WindowText, "#242735"), (QPalette.ColorRole.Text, "#242735"),
        (QPalette.ColorRole.Button, "#ffffff"), (QPalette.ColorRole.ButtonText, "#242735"),
        (QPalette.ColorRole.Highlight, "#3478f6"), (QPalette.ColorRole.HighlightedText, "#ffffff")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


def main():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("Model Studio")
    app.setOrganizationName("Nesteruks tester")
    configure_app(app)
    window = Studio()
    window.show()
    return app.exec()
