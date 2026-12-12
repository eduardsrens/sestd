"""Tkinter interface for the toroidal Game of Life."""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Dict, Optional

from life_model import Cell, Coordinate, LifeModel, named_patterns

CELL_SIZE = 6
DEFAULT_WIDTH = 100
DEFAULT_HEIGHT = 100
PLAYER_COLORS = {
    1: ("#bfdbfe", "#1d4ed8"),
    2: ("#fed7aa", "#c2410c"),
}


def cell_color(cell: Cell, two_player: bool) -> str:
    """Map a cell's owner and age to a gradually darkening fill color."""
    owner = cell.owner if two_player else 1
    start, end = PLAYER_COLORS[owner]
    progress = min(1.0, max(0.0, (cell.age - 1) / 30.0))
    start_rgb = tuple(int(start[index:index + 2], 16) for index in (1, 3, 5))
    end_rgb = tuple(int(end[index:index + 2], 16) for index in (1, 3, 5))
    channels = tuple(
        round(begin + (finish - begin) * progress)
        for begin, finish in zip(start_rgb, end_rgb)
    )
    return "#{:02x}{:02x}{:02x}".format(*channels)


class GameOfLifeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.model = LifeModel(DEFAULT_WIDTH, DEFAULT_HEIGHT)
        self.patterns = named_patterns()
        self.running = False
        self.after_id: Optional[str] = None
        self.cell_items: Dict[Coordinate, int] = {}

        self.root.title("Game of Life — Odrija M.")
        self.root.minsize(850, 710)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        self._build_controls()
        self._build_board()
        self._update_status()

    def _build_controls(self) -> None:
        toolbar = ttk.Frame(self.root, padding=(8, 8, 8, 4))
        toolbar.pack(fill="x")
        self.run_button = ttk.Button(toolbar, text="Sākt", command=self._toggle_run)
        self.run_button.pack(side="left", padx=(0, 5))
        ttk.Button(toolbar, text="Viens solis", command=self._step_once).pack(
            side="left", padx=5
        )
        ttk.Button(toolbar, text="Notīrīt", command=self._clear).pack(
            side="left", padx=5
        )
        ttk.Button(toolbar, text="Nejaušs laukums", command=self._randomize).pack(
            side="left", padx=5
        )
        ttk.Button(toolbar, text="Saglabāt", command=self._save).pack(
            side="left", padx=5
        )
        ttk.Button(toolbar, text="Ielādēt", command=self._load).pack(
            side="left", padx=5
        )

        body = ttk.Frame(self.root, padding=(8, 4, 8, 8))
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(
            body,
            width=self.model.width * CELL_SIZE,
            height=self.model.height * CELL_SIZE,
            background="#f8fafc",
            highlightthickness=1,
            highlightbackground="#94a3b8",
        )
        self.canvas.pack(side="left", anchor="nw")
        self.canvas.bind("<Button-1>", self._left_click)
        self.canvas.bind("<B1-Motion>", self._paint)
        self.canvas.bind("<Button-3>", self._erase)
        self.canvas.bind("<B3-Motion>", self._erase)

        panel = ttk.Frame(body, padding=(12, 0, 0, 0))
        panel.pack(side="left", fill="both", expand=True)
        self.status_var = tk.StringVar()
        ttk.Label(panel, textvariable=self.status_var, justify="left").pack(
            anchor="w", pady=(0, 10)
        )

        ttk.Label(panel, text="Simulācijas ātrums (ms paaudzē)").pack(anchor="w")
        self.speed_scale = tk.Scale(
            panel,
            from_=20,
            to=1000,
            resolution=10,
            orient="horizontal",
            length=210,
        )
        self.speed_scale.set(100)
        self.speed_scale.pack(anchor="w", pady=(0, 10))

        ttk.Label(panel, text="Nejaušo šūnu blīvums (%)").pack(anchor="w")
        self.density_scale = tk.Scale(
            panel,
            from_=5,
            to=80,
            resolution=1,
            orient="horizontal",
            length=210,
        )
        self.density_scale.set(30)
        self.density_scale.pack(anchor="w", pady=(0, 10))

        ttk.Label(panel, text="Noteikumi (dzimšana/izdzīvošana)").pack(anchor="w")
        rules_row = ttk.Frame(panel)
        rules_row.pack(anchor="w", fill="x", pady=(3, 10))
        self.rules_var = tk.StringVar(value=self.model.rule_text)
        ttk.Entry(rules_row, textvariable=self.rules_var, width=11).pack(side="left")
        ttk.Button(rules_row, text="Lietot", command=self._apply_rules).pack(
            side="left", padx=(5, 0)
        )

        ttk.Label(panel, text="Zīmēšana un figūras").pack(anchor="w")
        self.pattern_var = tk.StringVar(value="Zīmē ar peli")
        pattern_options = ["Zīmē ar peli"] + list(self.patterns)
        ttk.Combobox(
            panel,
            textvariable=self.pattern_var,
            values=pattern_options,
            state="readonly",
            width=28,
        ).pack(anchor="w", pady=(3, 10))
        ttk.Label(
            panel,
            text="Kreisā poga: zīmēt / ievietot figūru\n"
                 "Labā poga: dzēst; var vilkt ar peli.",
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        ttk.Separator(panel).pack(fill="x", pady=5)
        self.two_player_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            panel,
            text="Divu spēlētāju režīms (200 paaudzes)",
            variable=self.two_player_var,
            command=self._toggle_two_player,
        ).pack(anchor="w", pady=(5, 4))
        self.owner_var = tk.IntVar(value=1)
        self.player_one_radio = ttk.Radiobutton(
            panel, text="Spēlētājs 1 (zils)", variable=self.owner_var, value=1
        )
        self.player_two_radio = ttk.Radiobutton(
            panel, text="Spēlētājs 2 (oranžs)", variable=self.owner_var, value=2
        )
        self.player_one_radio.pack(anchor="w")
        self.player_two_radio.pack(anchor="w")
        self.player_two_radio.state(["disabled"])

        self.footer_var = tk.StringVar()
        ttk.Label(
            self.root, textvariable=self.footer_var, anchor="w", padding=(8, 4)
        ).pack(fill="x")

    def _build_board(self) -> None:
        for x in range(0, self.model.width * CELL_SIZE + 1, CELL_SIZE):
            self.canvas.create_line(
                x, 0, x, self.model.height * CELL_SIZE,
                fill="#dbe3eb", tags=("grid",),
            )
        for y in range(0, self.model.height * CELL_SIZE + 1, CELL_SIZE):
            self.canvas.create_line(
                0, y, self.model.width * CELL_SIZE, y,
                fill="#dbe3eb", tags=("grid",),
            )

    def _cell_from_event(self, event: tk.Event) -> Optional[Coordinate]:
        x, y = event.x // CELL_SIZE, event.y // CELL_SIZE
        if 0 <= x < self.model.width and 0 <= y < self.model.height:
            return x, y
        return None

    def _left_click(self, event: tk.Event) -> None:
        coordinate = self._cell_from_event(event)
        if coordinate is None:
            return
        selected = self.pattern_var.get()
        if selected in self.patterns:
            self.model.place_pattern(
                self.patterns[selected],
                coordinate[0],
                coordinate[1],
                self.owner_var.get(),
            )
            self._render_all()
            self.pattern_var.set("Zīmē ar peli")
            self._update_status()
            return
        self._paint(event)

    def _paint(self, event: tk.Event) -> None:
        if self.pattern_var.get() != "Zīmē ar peli":
            return
        coordinate = self._cell_from_event(event)
        if coordinate is None or coordinate in self.model.cells:
            return
        self.model.set_cell(
            coordinate[0], coordinate[1], True, owner=self.owner_var.get()
        )
        self._draw_cell(coordinate, self.model.cells[coordinate])
        self._update_status()

    def _erase(self, event: tk.Event) -> None:
        coordinate = self._cell_from_event(event)
        if coordinate is None or coordinate not in self.model.cells:
            return
        self.model.set_cell(coordinate[0], coordinate[1], False)
        item = self.cell_items.pop(coordinate)
        self.canvas.delete(item)
        self._update_status()

    def _draw_cell(self, coordinate: Coordinate, cell: Cell) -> None:
        x, y = coordinate
        item = self.canvas.create_rectangle(
            x * CELL_SIZE + 1,
            y * CELL_SIZE + 1,
            (x + 1) * CELL_SIZE,
            (y + 1) * CELL_SIZE,
            fill=cell_color(cell, self.model.two_player),
            outline="",
            tags=("cell",),
        )
        self.cell_items[coordinate] = item

    def _render_all(self) -> None:
        self.canvas.delete("cell")
        self.cell_items.clear()
        for coordinate, cell in self.model.cells.items():
            self._draw_cell(coordinate, cell)

    def _render_changes(self, previous: Dict[Coordinate, Cell]) -> None:
        for coordinate in previous.keys() - self.model.cells.keys():
            self.canvas.delete(self.cell_items.pop(coordinate))
        for coordinate, cell in self.model.cells.items():
            item = self.cell_items.get(coordinate)
            fill = cell_color(cell, self.model.two_player)
            if item is None:
                self._draw_cell(coordinate, cell)
            else:
                self.canvas.itemconfigure(item, fill=fill)

    def _toggle_run(self) -> None:
        if self.running:
            self._pause()
            return
        if self.two_player_var.get() and self.model.generation >= 200:
            self._show_winner()
            return
        self.running = True
        self.run_button.configure(text="Pauze")
        self._schedule_step()

    def _pause(self) -> None:
        self.running = False
        self.run_button.configure(text="Sākt")
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def _schedule_step(self) -> None:
        if self.running:
            self.after_id = self.root.after(
                int(self.speed_scale.get()), self._tick
            )

    def _tick(self) -> None:
        self.after_id = None
        if not self.running:
            return
        self._advance()
        if self.running:
            self._schedule_step()

    def _advance(self) -> None:
        previous = self.model.cells.copy()
        self.model.step()
        self._render_changes(previous)
        self._update_status()
        if self.two_player_var.get() and self.model.generation >= 200:
            self._pause()
            self._show_winner()

    def _step_once(self) -> None:
        if self.running:
            self._pause()
        if self.two_player_var.get() and self.model.generation >= 200:
            self._show_winner()
            return
        self._advance()

    def _clear(self) -> None:
        self._pause()
        self.model.clear()
        self._render_all()
        self._update_status()

    def _randomize(self) -> None:
        self._pause()
        self.model.randomize(
            self.density_scale.get() / 100.0,
            two_player=self.two_player_var.get(),
        )
        self._render_all()
        self._update_status()

    def _apply_rules(self) -> None:
        try:
            self.model.set_rules(self.rules_var.get())
        except ValueError as error:
            messagebox.showerror("Nederīgi noteikumi", str(error), parent=self.root)
            return
        self.rules_var.set(self.model.rule_text)
        self._update_status()

    def _toggle_two_player(self) -> None:
        enabled = self.two_player_var.get()
        self.model.two_player = enabled
        if not enabled:
            self.model.cells = {
                coordinate: Cell(cell.age, 1)
                for coordinate, cell in self.model.cells.items()
            }
        state = "!disabled" if enabled else "disabled"
        self.player_one_radio.state([state])
        self.player_two_radio.state([state])
        self._render_all()
        self._update_status()

    def _show_winner(self) -> None:
        scores = self.model.player_counts()
        if scores[1] == scores[2]:
            result = "Neizšķirts"
        else:
            result = "Uzvar spēlētājs {}!".format(
                1 if scores[1] > scores[2] else 2
            )
        self.footer_var.set(
            "{} Pēc 200 paaudzēm: zilais {} | oranžais {}.".format(
                result, scores[1], scores[2]
            )
        )

    def _update_status(self) -> None:
        if self.two_player_var.get():
            scores = self.model.player_counts()
            self.status_var.set(
                "Paaudze: {} / 200\nDzīvās šūnas: {}\n"
                "Spēlētājs 1: {} | Spēlētājs 2: {}\nNoteikumi: {}".format(
                    self.model.generation,
                    len(self.model.cells),
                    scores[1],
                    scores[2],
                    self.model.rule_text,
                )
            )
        else:
            self.status_var.set(
                "Paaudze: {}\nDzīvās šūnas: {}\nNoteikumi: {}".format(
                    self.model.generation,
                    len(self.model.cells),
                    self.model.rule_text,
                )
            )
        self.footer_var.set(
            "Laukums {} × {} · malas savienotas".format(
                self.model.width, self.model.height
            )
        )

    def _save(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Saglabāt laukumu",
            defaultextension=".json",
            filetypes=(("Game of Life laukums", "*.json"), ("Visi faili", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as file:
                json.dump(self.model.to_dict(), file, ensure_ascii=False, indent=2)
        except OSError as error:
            messagebox.showerror("Saglabāšanas kļūda", str(error), parent=self.root)
            return
        self.footer_var.set("Laukums saglabāts: {}".format(path))

    def _load(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Ielādēt laukumu",
            filetypes=(("Game of Life laukums", "*.json"), ("Visi faili", "*.*")),
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as file:
                loaded_model = LifeModel.from_dict(json.load(file))
        except (OSError, ValueError, TypeError) as error:
            messagebox.showerror("Ielādes kļūda", str(error), parent=self.root)
            return

        self._pause()
        self.model = loaded_model
        self.two_player_var.set(self.model.two_player)
        self.rules_var.set(self.model.rule_text)
        state = "!disabled" if self.model.two_player else "disabled"
        self.player_one_radio.state([state])
        self.player_two_radio.state([state])
        self.canvas.configure(
            width=self.model.width * CELL_SIZE,
            height=self.model.height * CELL_SIZE,
        )
        self.canvas.delete("grid")
        self._build_board()
        self._render_all()
        self._update_status()
        self.footer_var.set("Laukums ielādēts: {}".format(path))

    def _close(self) -> None:
        self._pause()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    GameOfLifeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
