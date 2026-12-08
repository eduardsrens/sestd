"""Animēta mācīšanās: palaid `python live.py` un skaties, kā čūska mācās.

Logā: laukums ar čūsku un ābolu, mācīšanās līkne (āboli katrā spēlē + slīdošais vidējais),
spēles numurs, ε, labākais rezultāts, ātruma izvēle un kartes izvēle.
Kartes maiņa sāk treniņu no jauna (tukša Q tabula). Ātrākajā režīmā 1500 spēles ~1–2 min.
"""
import sys
import time
import tkinter as tk
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from qlearn import TRAIN_SEED_START, QLearner, all_maps, make_env, state_key  # noqa: E402

TOTAL_GAMES = 1500
WINDOW = 50          # slīdošā vidējā logs
CELL = 26
CONFIG = dict(mode="full", alpha=0.1, gamma=0.95, eps_start=1.0, eps_end=0.01, eps_decay=0.995)
SPEEDS = {             # nosaukums: (ms starp soļiem, vai zīmēt katru soli)
    "1 · ļoti lēni": (250, True),
    "2 · lēni": (80, True),
    "3 · vidēji": (15, True),
    "4 · ātri": (0, False),        # zīmē ~25 reizes sekundē
}
COLORS = dict(bg="#ffffff", grid="#efefef", wall="#3d3d3d", body="#257de0", head="#0f4a96",
              food="#ec4647", text="#191919", muted="#666666", dots="#b6d5f8", line="#257de0")


class LiveApp:
    def __init__(self, root):
        self.root = root
        root.title("Čūska, kas mācās — Q-learning")
        root.configure(bg=COLORS["bg"])

        bar = tk.Frame(root, bg=COLORS["bg"])
        bar.pack(fill="x", padx=10, pady=8)
        tk.Label(bar, text="Karte:", bg=COLORS["bg"]).pack(side="left")
        self.map_var = tk.StringVar(value=all_maps()[0])
        tk.OptionMenu(bar, self.map_var, *all_maps(), command=lambda _: self.restart()).pack(side="left", padx=(4, 16))
        tk.Label(bar, text="Ātrums:", bg=COLORS["bg"]).pack(side="left")
        self.speed_var = tk.StringVar(value="2 · lēni")
        for name in SPEEDS:
            tk.Radiobutton(bar, text=name, value=name, variable=self.speed_var, bg=COLORS["bg"]).pack(side="left")
        self.pause_btn = tk.Button(bar, text="Pauze", width=8, command=self.toggle_pause)
        self.pause_btn.pack(side="left", padx=(16, 4))
        tk.Button(bar, text="No jauna", width=8, command=self.restart).pack(side="left")

        body = tk.Frame(root, bg=COLORS["bg"])
        body.pack(padx=10, pady=(0, 10))
        self.board = tk.Canvas(body, width=16 * CELL, height=16 * CELL, bg=COLORS["bg"], highlightthickness=0)
        self.board.grid(row=0, column=0, rowspan=2, padx=(0, 14))
        self.stats = tk.Label(body, justify="left", anchor="w", font=("Consolas", 11),
                              bg=COLORS["bg"], fg=COLORS["text"])
        self.stats.grid(row=0, column=1, sticky="nw")
        self.curve = tk.Canvas(body, width=520, height=300, bg=COLORS["bg"], highlightthickness=0)
        self.curve.grid(row=1, column=1, sticky="s")

        self.paused = False
        self.curve_drawn = 0.0
        self.restart()
        self.tick()

    # --- treniņa stāvoklis ---------------------------------------------------------
    def restart(self):
        self.learner = QLearner(**CONFIG)
        self.scores, self.averages, self.best = [], [], 0
        self.new_game()
        env = self.env
        self.board.config(width=env.width * CELL, height=env.height * CELL)
        self.draw_board(force_walls=True)
        self.draw_curve()

    def new_game(self):
        self.env = make_env(self.map_var.get(), TRAIN_SEED_START + self.learner.games)
        self.view = self.env.view()
        self.key = state_key(self.view, self.learner.mode)

    def step(self):
        """Viens Q-learning solis. Atgriež True, ja spēle beidzās."""
        action = self.learner.choose(self.key)
        new_view, reward, done = self.env.step(action)
        new_key = None if done else state_key(new_view, self.learner.mode)
        self.learner.update(self.key, action, reward, new_key, done)
        self.view, self.key = new_view, new_key
        if done:
            self.scores.append(self.env.score)
            recent = self.scores[-WINDOW:]
            self.averages.append(sum(recent) / len(recent))
            self.best = max(self.best, self.env.score)
            self.learner.end_game()
            if self.learner.games < TOTAL_GAMES:
                self.new_game()
        return done

    # --- cikls --------------------------------------------------------------------
    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.config(text="Turpināt" if self.paused else "Pauze")

    def tick(self):
        delay, draw_each = SPEEDS[self.speed_var.get()]
        finished = self.learner.games >= TOTAL_GAMES
        if not self.paused and not finished:
            if draw_each:
                if self.step():
                    self.draw_curve()
                self.draw_board()
            else:
                deadline = time.perf_counter() + 0.035
                while time.perf_counter() < deadline and self.learner.games < TOTAL_GAMES:
                    self.step()
                self.draw_board()
                now = time.perf_counter()
                if now - self.curve_drawn > 0.3 or self.learner.games >= TOTAL_GAMES:
                    self.draw_curve()   # līkne ir dārga: pārzīmē ~3 reizes sekundē
                    self.curve_drawn = now
        self.draw_stats(finished)
        self.root.after(max(delay, 1), self.tick)

    # --- zīmēšana -----------------------------------------------------------------
    def draw_board(self, force_walls=False):
        c, v = self.board, self.view
        if force_walls:
            c.delete("all")
            for r in range(v.height):
                for col in range(v.width):
                    fill = COLORS["wall"] if (r, col) in v.walls else COLORS["bg"]
                    c.create_rectangle(col * CELL, r * CELL, (col + 1) * CELL, (r + 1) * CELL,
                                       fill=fill, outline=COLORS["grid"], tags="static")
        c.delete("dyn")
        if v.food:
            r, col = v.food
            c.create_oval(col * CELL + 4, r * CELL + 4, (col + 1) * CELL - 4, (r + 1) * CELL - 4,
                          fill=COLORS["food"], outline="", tags="dyn")
        for i, (r, col) in enumerate(v.snake):
            c.create_rectangle(col * CELL + 2, r * CELL + 2, (col + 1) * CELL - 2, (r + 1) * CELL - 2,
                               fill=COLORS["head"] if i == 0 else COLORS["body"], outline="", tags="dyn")

    def draw_curve(self):
        c = self.curve
        c.delete("all")
        w, h, left, bottom, top = 520, 300, 40, 26, 24
        c.create_text(left, 10, text="Āboli katrā spēlē (punkti) un slīdošais vidējais (50 spēles)",
                      anchor="w", fill=COLORS["text"], font=("Segoe UI", 9))
        ymax = max(10, max(self.scores, default=0))
        ymax = (ymax + 9) // 10 * 10
        n = max(TOTAL_GAMES, 1)
        sx = lambda i: left + (w - left - 10) * i / n  # noqa: E731
        sy = lambda y: h - bottom - (h - bottom - top) * y / ymax  # noqa: E731
        for k in range(0, ymax + 1, max(ymax // 5, 1)):
            c.create_line(left, sy(k), w - 10, sy(k), fill=COLORS["grid"])
            c.create_text(left - 6, sy(k), text=str(k), anchor="e", fill=COLORS["muted"], font=("Segoe UI", 8))
        for k in range(0, n + 1, 500):
            c.create_text(sx(k), h - bottom + 12, text=str(k), fill=COLORS["muted"], font=("Segoe UI", 8))
        c.create_line(left, sy(0), w - 10, sy(0), fill=COLORS["muted"])
        for i, s in enumerate(self.scores):
            x, y = sx(i), sy(s)
            c.create_rectangle(x, y - 1, x + 1, y + 1, fill=COLORS["dots"], outline="")
        if len(self.averages) > 1:
            pts = [coord for i, a in enumerate(self.averages) for coord in (sx(i), sy(a))]
            c.create_line(*pts, fill=COLORS["line"], width=2)

    def draw_stats(self, finished):
        last = self.scores[-1] if self.scores else 0
        avg = self.averages[-1] if self.averages else 0
        state = "treniņš pabeigts" if finished else ("pauze" if self.paused else "mācās…")
        self.stats.config(text=(
            f"Spēle:       {self.learner.games + (0 if finished else 1):>5} / {TOTAL_GAMES}\n"
            f"ε:           {self.learner.epsilon:>8.3f}\n"
            f"Āboli tagad: {self.env.score:>5}\n"
            f"Iepriekšējā: {last:>5}\n"
            f"Labākais:    {self.best:>5}\n"
            f"Vidēji (50): {avg:>8.1f}\n"
            f"Stāvokļi Q:  {len(self.learner.q):>5}\n"
            f"Statuss:     {state}"))


if __name__ == "__main__":
    root = tk.Tk()
    LiveApp(root)
    root.mainloop()
