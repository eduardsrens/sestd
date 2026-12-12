"""Konveja Dzīvības spēle ar konfigurējamu režģi, rakstiem un saglabāšanu."""

from __future__ import annotations

from collections import Counter
import json
import random
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


ROWS = 30
COLUMNS = 48
CELL_SIZE = 18

BACKGROUND = "#101b1c"
PANEL = "#192728"
BOARD = "#122021"
GRID = "#294041"
ALIVE = "#71e0b0"
ACCENT = "#f2c66d"
TEXT = "#e8f0e9"
MUTED = "#a4b7b2"

RULE_PRESETS = {
    "Conway B3/S23": ({3}, {2, 3}),
    "HighLife B36/S23": ({3, 6}, {2, 3}),
    "Seeds B2/S": ({2}, set()),
    "Life without death B3/S012345678": ({3}, set(range(9))),
}

PATTERNS = {
    "Glider": ("010", "001", "111"),
    "Blinker": ("111",),
    "Toad": ("0111", "1110"),
    "Beacon": ("1100", "1100", "0011", "0011"),
    "Lightweight spaceship": ("01110", "10001", "00001", "10010"),
}


def next_generation(
    alive_cells: set[tuple[int, int]],
    rows: int = ROWS,
    columns: int = COLUMNS,
    birth: set[int] | frozenset[int] = frozenset({3}),
    survival: set[int] | frozenset[int] = frozenset({2, 3}),
    wrap: bool = False,
) -> set[tuple[int, int]]:
    """Aprēķina nākamo paaudzi; visas izmaiņas notiek vienlaikus."""
    if rows < 1 or columns < 1:
        return set()

    neighbors = Counter()
    for row, column in alive_cells:
        for row_offset in (-1, 0, 1):
            for column_offset in (-1, 0, 1):
                if row_offset == column_offset == 0:
                    continue
                neighbor_row = row + row_offset
                neighbor_column = column + column_offset
                if wrap:
                    neighbor_row %= rows
                    neighbor_column %= columns
                elif not (0 <= neighbor_row < rows and 0 <= neighbor_column < columns):
                    continue
                neighbors[neighbor_row, neighbor_column] += 1

    return {
        cell
        for cell, count in neighbors.items()
        if count in birth or (count in survival and cell in alive_cells)
    }


class GameOfLife:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.cells: set[tuple[int, int]] = set()
        self.generation = 0
        self.running = False
        self.timer_id: str | None = None
        self.last_cell: tuple[int, int] | None = None
        self.paint_value: bool | None = None

        root.title("Dzīvības spēle | Conway")
        root.configure(bg=BACKGROUND)
        root.geometry("1240x790")
        root.minsize(1000, 680)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.style = ttk.Style(root)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")
        self.style.configure("TFrame", background=BACKGROUND)
        self.style.configure("Panel.TFrame", background=PANEL)
        self.style.configure("TLabel", background=BACKGROUND, foreground=TEXT, font=("Segoe UI", 10))
        self.style.configure("Muted.TLabel", background=BACKGROUND, foreground=MUTED, font=("Segoe UI", 9))
        self.style.configure("Title.TLabel", background=BACKGROUND, foreground=TEXT, font=("Segoe UI", 21, "bold"))
        self.style.configure("Stat.TLabel", background=BACKGROUND, foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        self.style.configure("TButton", font=("Segoe UI", 10), padding=(10, 7))
        self.style.configure("Accent.TButton", background=ALIVE, foreground="#10201b", font=("Segoe UI", 10, "bold"))
        self.style.map("Accent.TButton", background=[("active", "#8deac0")])
        self.style.configure("TCombobox", padding=5)

        self._build_ui()
        self._bind_keys()
        self._draw_board()
        self._update_status()

    def _build_ui(self) -> None:
        page = ttk.Frame(self.root, padding=(18, 14))
        page.pack(fill="both", expand=True)

        header = ttk.Frame(page)
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text="DZĪVĪBAS SPĒLE", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="CONWAY  /  CELLULAR AUTOMATON", style="Muted.TLabel").pack(
            side="left", padx=(14, 0), pady=(8, 0)
        )
        self.stat_var = tk.StringVar()
        ttk.Label(header, textvariable=self.stat_var, style="Stat.TLabel").pack(side="right", pady=(8, 0))

        workspace = ttk.Frame(page)
        workspace.pack(fill="both", expand=True)

        sidebar = ttk.Frame(workspace, style="Panel.TFrame", padding=14, width=220)
        sidebar.pack(side="left", fill="y", padx=(0, 14))
        sidebar.pack_propagate(False)
        ttk.Label(sidebar, text="SIMULĀCIJA", background=PANEL, foreground=ACCENT, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 8))

        self.run_button = ttk.Button(sidebar, text="Sākt", style="Accent.TButton", command=self.toggle_running)
        self.run_button.pack(fill="x", pady=(0, 6))
        self.step_button = ttk.Button(sidebar, text="Nākamā paaudze", command=self.step)
        self.step_button.pack(fill="x", pady=3)
        ttk.Button(sidebar, text="Nejaušs sākums", command=self.randomize).pack(fill="x", pady=3)
        ttk.Button(sidebar, text="Notīrīt režģi", command=self.clear).pack(fill="x", pady=3)

        ttk.Separator(sidebar).pack(fill="x", pady=13)
        ttk.Label(sidebar, text="ĀTRUMS", background=PANEL, foreground=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.speed = tk.IntVar(value=8)
        self.speed_label = ttk.Label(sidebar, text="8 paaudzes/s", background=PANEL, foreground=TEXT)
        self.speed_label.pack(anchor="w", pady=(3, 0))
        tk.Scale(
            sidebar, from_=1, to=30, orient="horizontal", variable=self.speed,
            command=self._speed_changed, showvalue=False, length=180,
            bg=PANEL, fg=TEXT, troughcolor=GRID, activebackground=ALIVE,
            highlightthickness=0, bd=0,
        ).pack(fill="x", pady=(0, 8))

        ttk.Separator(sidebar).pack(fill="x", pady=10)
        ttk.Label(sidebar, text="NOTEIKUMI", background=PANEL, foreground=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.rule_var = tk.StringVar(value="Conway B3/S23")
        rules = ttk.Combobox(
            sidebar, textvariable=self.rule_var, values=tuple(RULE_PRESETS),
            state="readonly", width=24,
        )
        rules.pack(fill="x", pady=(5, 6))
        rules.bind("<<ComboboxSelected>>", lambda _event: self._update_status())
        self.wrap_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            sidebar, text="Savienot režģa malas", variable=self.wrap_var,
            command=self._update_status,
        ).pack(anchor="w", pady=(0, 8))

        ttk.Separator(sidebar).pack(fill="x", pady=10)
        ttk.Label(sidebar, text="RAKSTI", background=PANEL, foreground=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.pattern_var = tk.StringVar(value="Glider")
        ttk.Combobox(
            sidebar, textvariable=self.pattern_var, values=tuple(PATTERNS),
            state="readonly",
        ).pack(fill="x", pady=(5, 6))
        ttk.Button(sidebar, text="Ievietot rakstu", command=self.insert_pattern).pack(fill="x")

        ttk.Separator(sidebar).pack(fill="x", pady=13)
        ttk.Label(sidebar, text="FAILS", background=PANEL, foreground=MUTED, font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ttk.Button(sidebar, text="Saglabāt stāvokli", command=self.save).pack(fill="x", pady=(5, 3))
        ttk.Button(sidebar, text="Atvērt stāvokli", command=self.load).pack(fill="x", pady=3)
        ttk.Label(
            sidebar, text="Kreisais klikšķis: zīmēt\nLabais klikšķis: dzēst\nSpace: sākt / apturēt",
            background=PANEL, foreground=MUTED, justify="left", wraplength=190,
        ).pack(anchor="w", side="bottom", pady=(16, 0))

        board_panel = ttk.Frame(workspace, style="Panel.TFrame", padding=12)
        board_panel.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(
            board_panel, width=COLUMNS * CELL_SIZE, height=ROWS * CELL_SIZE,
            bg=BOARD, highlightthickness=0, cursor="crosshair",
        )
        self.canvas.pack(expand=True)
        self.canvas.bind("<Button-1>", lambda event: self._begin_paint(event, True))
        self.canvas.bind("<B1-Motion>", self._paint_motion)
        self.canvas.bind("<ButtonRelease-1>", self._end_paint)
        self.canvas.bind("<Button-3>", lambda event: self._begin_paint(event, False))
        self.canvas.bind("<B3-Motion>", self._paint_motion)
        self.canvas.bind("<ButtonRelease-3>", self._end_paint)
        self.canvas.bind("<Leave>", self._end_paint)

        footer = ttk.Frame(page)
        footer.pack(fill="x", pady=(10, 0))
        self.status_var = tk.StringVar()
        ttk.Label(footer, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")
        ttk.Label(footer, text=f"{ROWS} × {COLUMNS}  |  BEZ PAPILDU BIBLIOTĒKĀM", style="Muted.TLabel").pack(side="right")

    def _draw_board(self) -> None:
        self.cell_items: dict[tuple[int, int], int] = {}
        for row in range(ROWS):
            for column in range(COLUMNS):
                x1, y1 = column * CELL_SIZE, row * CELL_SIZE
                self.cell_items[row, column] = self.canvas.create_rectangle(
                    x1, y1, x1 + CELL_SIZE, y1 + CELL_SIZE,
                    fill=BOARD, outline=GRID, width=1,
                )

    def _bind_keys(self) -> None:
        self.root.bind("<space>", lambda _event: self.toggle_running())
        self.root.bind("n", lambda _event: self.step())
        self.root.bind("N", lambda _event: self.step())
        self.root.bind("c", lambda _event: self.clear())
        self.root.bind("C", lambda _event: self.clear())
        self.root.bind("r", lambda _event: self.randomize())
        self.root.bind("R", lambda _event: self.randomize())
        self.root.bind("<Control-s>", lambda _event: self.save())
        self.root.bind("<Control-o>", lambda _event: self.load())

    def _cell_from_event(self, event: tk.Event) -> tuple[int, int] | None:
        row, column = event.y // CELL_SIZE, event.x // CELL_SIZE
        if 0 <= row < ROWS and 0 <= column < COLUMNS:
            return row, column
        return None

    def _begin_paint(self, event: tk.Event, alive: bool) -> None:
        if self.running:
            self.stop()
        self.paint_value = alive
        self.last_cell = None
        self._paint_motion(event)

    def _paint_motion(self, event: tk.Event) -> None:
        if self.paint_value is None:
            return
        cell = self._cell_from_event(event)
        if cell is None:
            self.last_cell = None
            return

        start = self.last_cell or cell
        row_distance = cell[0] - start[0]
        column_distance = cell[1] - start[1]
        steps = max(abs(row_distance), abs(column_distance), 1)
        updated = self.cells.copy()
        for index in range(steps + 1):
            row = round(start[0] + row_distance * index / steps)
            column = round(start[1] + column_distance * index / steps)
            if self.paint_value:
                updated.add((row, column))
            else:
                updated.discard((row, column))
        self.last_cell = cell
        self._replace_cells(updated)

    def _end_paint(self, _event: tk.Event | None = None) -> None:
        self.paint_value = None
        self.last_cell = None

    def _replace_cells(self, new_cells: set[tuple[int, int]]) -> None:
        for cell in self.cells ^ new_cells:
            item = self.cell_items.get(cell)
            if item is not None:
                self.canvas.itemconfigure(item, fill=ALIVE if cell in new_cells else BOARD)
        self.cells = new_cells
        self._update_status()

    def _advance(self) -> None:
        birth, survival = RULE_PRESETS[self.rule_var.get()]
        new_cells = next_generation(
            self.cells, ROWS, COLUMNS, birth, survival, self.wrap_var.get()
        )
        for cell in self.cells ^ new_cells:
            self.canvas.itemconfigure(
                self.cell_items[cell], fill=ALIVE if cell in new_cells else BOARD
            )
        self.cells = new_cells
        self.generation += 1
        self._update_status()

    def step(self) -> None:
        if not self.running:
            self._advance()

    def _tick(self) -> None:
        self.timer_id = None
        if self.running:
            self._advance()
            self.timer_id = self.root.after(max(1, 1000 // max(1, self.speed.get())), self._tick)

    def toggle_running(self) -> None:
        if self.running:
            self.stop()
        else:
            self.running = True
            self.run_button.configure(text="Apturēt")
            self.step_button.state(["disabled"])
            self._update_status()
            self.timer_id = self.root.after(max(1, 1000 // max(1, self.speed.get())), self._tick)

    def stop(self) -> None:
        self.running = False
        if self.timer_id is not None:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        self.run_button.configure(text="Sākt")
        self.step_button.state(["!disabled"])
        self._update_status()

    def clear(self) -> None:
        self.stop()
        self.generation = 0
        self._replace_cells(set())

    def randomize(self) -> None:
        self.stop()
        self.generation = 0
        self._replace_cells({
            (row, column)
            for row in range(ROWS)
            for column in range(COLUMNS)
            if random.random() < 0.25
        })

    def insert_pattern(self) -> None:
        self.stop()
        pattern = PATTERNS[self.pattern_var.get()]
        pattern_rows = len(pattern)
        pattern_columns = max(map(len, pattern))
        top = (ROWS - pattern_rows) // 2
        left = (COLUMNS - pattern_columns) // 2
        updated = self.cells.copy()
        for row, line in enumerate(pattern):
            for column, value in enumerate(line):
                if value == "1":
                    updated.add((top + row, left + column))
        self._replace_cells(updated)

    def save(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Saglabāt spēles stāvokli", defaultextension=".json",
            filetypes=(("Dzīvības spēles stāvoklis", "*.json"), ("Visi faili", "*.*")),
        )
        if not path:
            return
        data = {
            "version": 1,
            "rows": ROWS,
            "columns": COLUMNS,
            "generation": self.generation,
            "rule": self.rule_var.get(),
            "wrap": self.wrap_var.get(),
            "cells": sorted([row, column] for row, column in self.cells),
        }
        try:
            with open(path, "w", encoding="utf-8") as state_file:
                json.dump(data, state_file, indent=2)
        except OSError as error:
            messagebox.showerror("Neizdevās saglabāt", str(error), parent=self.root)

    def load(self) -> None:
        path = filedialog.askopenfilename(
            title="Atvērt spēles stāvokli",
            filetypes=(("Dzīvības spēles stāvoklis", "*.json"), ("Visi faili", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as state_file:
                data = json.load(state_file)
            if not isinstance(data, dict):
                raise ValueError("Faila saturam jābūt spēles stāvokļa objektam.")
            if data.get("version") != 1 or data.get("rows") != ROWS or data.get("columns") != COLUMNS:
                raise ValueError("Failā norādīts neatbilstošs režģa izmērs vai versija.")
            if not isinstance(data.get("cells"), list):
                raise ValueError("Failā nav derīga dzīvo šūnu saraksta.")
            loaded_cells = set()
            for point in data["cells"]:
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError("Nederīga šūnas koordināta.")
                row, column = point
                if type(row) is not int or type(column) is not int or not (0 <= row < ROWS and 0 <= column < COLUMNS):
                    raise ValueError("Šūnas koordināta atrodas ārpus režģa.")
                loaded_cells.add((row, column))
            generation = data.get("generation", 0)
            if type(generation) is not int or generation < 0:
                raise ValueError("Nederīgs paaudzes numurs.")
            rule = data.get("rule", "Conway B3/S23")
            if rule not in RULE_PRESETS:
                raise ValueError("Failā norādīti neatpazīti noteikumi.")
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            messagebox.showerror("Neizdevās atvērt", str(error), parent=self.root)
            return

        self.stop()
        self.generation = generation
        self.rule_var.set(rule)
        self.wrap_var.set(bool(data.get("wrap", False)))
        self._replace_cells(loaded_cells)

    def _speed_changed(self, value: str) -> None:
        self.speed_label.configure(text=f"{int(float(value))} paaudzes/s")

    def _update_status(self) -> None:
        state = "Darbojas" if self.running else "Apturēts"
        edge_mode = "Savienotas malas" if self.wrap_var.get() else "Atvērtas malas"
        self.stat_var.set(f"{self.generation:04d}  /  {len(self.cells)} ŠŪNAS")
        self.status_var.set(
            f"{state}  |  Paaudze {self.generation}  |  {len(self.cells)} dzīvas šūnas  |  "
            f"{self.rule_var.get()}  |  {edge_mode}"
        )

    def close(self) -> None:
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    GameOfLife(window)
    window.mainloop()
