"""Play Gomoku or run local bot competitions. Start with Play.bat."""

import tkinter as tk
from tkinter import messagebox, ttk

from arena import HOME, Player, Score, discover, record, schedule
from bot import EMPTY, SIZE, winning_line

NAVY = "#172b43"
BLUE = "#1269aa"
RED = "#bf462d"
PAPER = "#fff9ec"
MINT = "#9ce5c5"
BG = "#eef3f8"
FONT = "Segoe UI"


def table(parent, columns, height, selectmode="none"):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    view = ttk.Treeview(frame, show="headings", columns=[key for key, _ in columns],
                        selectmode=selectmode, height=height)
    bar = ttk.Scrollbar(frame, command=view.yview)
    view.configure(yscrollcommand=bar.set)
    for key, width in columns:
        anchor = "center" if width < 70 else "w"
        view.heading(key, text=key, anchor=anchor)
        view.column(key, width=width, minwidth=25, anchor=anchor, stretch=width >= 80)
    bar.pack(side="right", fill="y")
    view.pack(side="left", fill="both", expand=True)
    view.tag_configure("home", foreground=BLUE)
    return view


class Board(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=360, height=420, bg=BG, highlightthickness=0)
        self.bind("<Configure>", lambda event: self.draw())
        self.reset()

    def reset(self, moves=()):
        self.cells = [[EMPTY] * SIZE for _ in range(SIZE)]
        self.history = list(moves)
        for i, (row, col) in enumerate(moves):
            self.cells[row][col] = "XO"[i % 2]
        self.last = moves[-1] if moves else None
        self.line = (winning_line(self.cells, self.last) or ()) if self.last else ()
        self.draw()

    @property
    def moves(self):
        return len(self.history)

    def place(self, move, symbol):
        row, col = move
        self.cells[row][col] = symbol
        self.last = move
        self.history.append(move)
        self.line = winning_line(self.cells, move) or ()
        self.draw()

    def square(self, event):
        r = (event.y - self.top) // self.cell
        c = (event.x - self.left) // self.cell
        if 0 <= r < SIZE and 0 <= c < SIZE and self.cells[r][c] == EMPTY:
            return r, c

    def draw(self):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        s = self.cell = max(1, min(width, height) // SIZE)
        self.left = (width - SIZE * s) // 2
        self.top = (height - SIZE * s) // 2
        for r, row in enumerate(self.cells):
            for c, mark in enumerate(row):
                x, y = self.left + c * s, self.top + r * s
                fill = MINT if (r, c) in self.line else "#ffdf8a" if (r, c) == self.last else PAPER
                self.create_rectangle(x, y, x + s, y + s, fill=fill, outline="#d6ccba")
                if mark != EMPTY:
                    self.create_text(x + s / 2, y + s / 2, text=mark,
                                     font=(FONT, -max(1, int(s * .67)), "bold"),
                                     fill=BLUE if mark == "X" else RED)


class MatchView(ttk.Frame):
    """Common move loop for human games and automatic matches."""

    def __init__(self, parent):
        super().__init__(parent, padding=12)
        self.left = ttk.Frame(self)
        self.left.pack(side="left", fill="both", expand=True, padx=(0, 16))
        self.side = ttk.Frame(self)
        self.side.pack(side="right", fill="both")
        self.labels = []
        for symbol, color in (("X", BLUE), ("O", RED)):
            label = ttk.Label(self.left, foreground=color, font=(FONT, 11, "bold"), width=1)
            label.pack(fill="x")
            self.labels.append(label)
        self.board = Board(self.left)
        self.board.pack(fill="both", expand=True, pady=6)
        self.status = ttk.Label(self.left, text="Ready", width=1, wraplength=460,
                                font=(FONT, 10, "bold"))
        self.status.pack(fill="x")
        self.active = False
        self.pending = None
        self.players = {}

    def cancel(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        for player in self.players.values():
            player.close()
        self.players.clear()
        self.active = False

    def begin(self, pair):
        self.cancel()
        self.show_pair(pair)
        self.board.reset()
        self.active = True
        self.next_move()

    def show_pair(self, pair):
        self.pair = pair
        for symbol, label, bot in zip("XO", self.labels, pair):
            label.configure(text=f"{symbol}    {bot.label if bot else 'You'}")

    def next_move(self):
        self.pending = None
        self.turn = self.board.moves % 2
        bot = self.pair[self.turn]
        if bot is None:
            self.status.configure(text="Your turn as X. Click an empty square.")
            return
        self.status.configure(text=f"Move {self.board.moves + 1}   /   {'XO'[self.turn]} is thinking…")
        try:
            if bot not in self.players:
                self.players[bot] = Player(bot)
            self.players[bot].request(self.board.cells, "XO"[self.turn])
        except (OSError, EOFError, RuntimeError) as error:
            self.forfeit(error)
            return
        self.pending = self.after(15, self.poll)

    def poll(self):
        self.pending = None
        try:
            move = self.players[self.pair[self.turn]].poll()
        except (OSError, EOFError, RuntimeError) as error:
            self.forfeit(error)
            return
        if move is None:
            self.pending = self.after(15, self.poll)
        else:
            self.play(move)

    def forfeit(self, error):
        self.finish(1 - self.turn, f"{'XO'[self.turn]} forfeited — {error or 'Bot exited'}", True)

    def play(self, move):
        self.board.place(move, "XO"[self.turn])
        if self.board.line:
            self.finish(self.turn, f"Five in a row in {self.board.moves} moves")
        elif self.board.moves == SIZE * SIZE:
            self.finish(None, "Board full")
        else:
            self.next_move()

    def finish(self, winner, reason, forfeit=False):
        self.cancel()
        result = "Draw"
        if winner is not None:
            bot = self.pair[winner]
            result = f"{bot.name} wins" if bot else "You win"
        self.status.configure(text=f"{result}  ·  {reason}")


class Play(MatchView):
    def __init__(self, parent):
        super().__init__(parent)
        self.board.bind("<Button-1>", self.click)
        self.board.configure(cursor="hand2")
        ttk.Label(self.side, text="Choose an opponent", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.side, text="Select a bot and start a new game. You go first.").pack(
            anchor="w", pady=(2, 12))
        self.listing = table(self.side, [("Bot", 205), ("Folder", 232)], 8, "browse")
        self.listing.bind("<Double-1>", lambda event: self.start())
        self.listing.bind("<Return>", lambda event: self.start())
        ttk.Button(self.side, text="New game", style="Primary.TButton",
                   command=self.start).pack(fill="x", pady=12)
        ttk.Label(self.side, text="How to play", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.side, wraplength=410, text=(
            "Connect five or more marks horizontally, vertically or diagonally. "
            "Gold marks the last move. Green marks the winning line."
        )).pack(anchor="w", pady=(4, 8))

    def populate(self, bots):
        self.bots = {bot.folder: bot for bot in bots}
        previous = self.listing.selection()
        self.listing.delete(*self.listing.get_children())
        for bot in bots:
            self.listing.insert("", "end", iid=bot.folder, values=(bot.name, bot.folder))
        if not bots:
            self.status.configure(text="No bots found. Add a bot.py and refresh.")
            return
        choice = previous[0] if previous and previous[0] in self.bots else HOME
        if choice not in self.bots:
            choice = bots[0].folder
        self.listing.selection_set(choice)
        self.listing.focus(choice)
        self.listing.see(choice)
        if not hasattr(self, "pair"):
            self.start()

    def start(self):
        selection = self.listing.selection()
        if selection:
            self.begin((None, self.bots[selection[0]]))

    def click(self, event):
        if self.active and self.turn == 0:
            move = self.board.square(event)
            if move is not None:
                self.play(move)


class Tournament(MatchView):
    def __init__(self, parent, refresh_button):
        super().__init__(parent)
        self.refresh_button = refresh_button
        self.running = False
        self.selected = set()
        self.rounds = tk.StringVar(value="1")
        self.home_only = tk.BooleanVar()
        header = ttk.Frame(self.side)
        header.pack(fill="x", pady=(0, 4))
        ttk.Label(header, text="Participants", style="Title.TLabel").pack(side="left")
        self.clear = ttk.Button(header, text="Clear", command=lambda: self.select(False))
        self.all = ttk.Button(header, text="Select all", command=lambda: self.select(True))
        for button in (self.clear, self.all):
            button.pack(side="right", padx=2)
        self.listing = table(self.side, [("Play", 48), ("Bot", 180), ("Folder", 210)], 6)
        self.listing.bind("<Button-1>", self.toggle)
        self.listing.bind("<space>", self.toggle)
        settings = ttk.Frame(self.side)
        settings.pack(fill="x", pady=6)
        self.only = ttk.Checkbutton(settings, text=f"Only games with {HOME}",
                                    variable=self.home_only, command=self.update_count)
        self.only.pack(side="left")
        self.spin = ttk.Spinbox(settings, from_=1, to=20, textvariable=self.rounds,
                               width=4, state="readonly", command=self.update_count)
        self.spin.pack(side="right")
        ttk.Label(settings, text="Rounds  ").pack(side="right")
        self.summary = ttk.Label(self.side)
        self.summary.pack(anchor="w")
        commands = ttk.Frame(self.side)
        commands.pack(fill="x", pady=6)
        self.stop_button = ttk.Button(commands, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="right", padx=(8, 0))
        self.start_button = ttk.Button(commands, text="Start tournament", command=self.start,
                                       style="Primary.TButton")
        self.start_button.pack(fill="x")
        self.progress = ttk.Progressbar(self.side)
        self.progress.pack(fill="x", pady=(0, 8))
        results = ttk.Notebook(self.side)
        results.pack(fill="both", expand=True)
        standings, games = ttk.Frame(results), ttk.Frame(results)
        results.add(standings, text="Standings")
        results.add(games, text="Match history")
        self.standings = table(standings, [("Bot / folder", 215), ("Pts", 44), ("W", 36),
                                            ("D", 36), ("L", 36), ("Forfeit", 70)], 6)
        self.history = table(games, [("X folder", 130), ("O folder", 130),
                                      ("Winner", 125), ("Moves", 55)], 4, "browse")
        self.detail = ttk.Label(games, text="Select a match for details.", wraplength=425)
        self.detail.pack(fill="x")
        self.replay = ttk.Scale(games, from_=0, to=1, state="disabled", command=self.review)
        self.replay.pack(fill="x")
        self.archive = {}
        self.history.bind("<<TreeviewSelect>>", self.show_detail)
        self.status.configure(text="Select two or more bots. Each pair swaps sides.")
        self.controls = (self.clear, self.all, self.only, self.spin, self.refresh_button)

    def populate(self, bots):
        self.bots = {bot.folder: bot for bot in bots}
        self.listing.delete(*self.listing.get_children())
        for bot in bots:
            self.listing.insert("", "end", iid=bot.folder, values=("", bot.name, bot.folder))
        self.select(True)

    def select(self, all_bots):
        self.selected = set(self.bots) if all_bots else set()
        self.update_count()

    def toggle(self, event):
        if self.running:
            return
        item = self.listing.focus() if event.keysym == "space" else self.listing.identify_row(event.y)
        if item:
            self.listing.focus(item)
            self.selected.symmetric_difference_update([item])
            self.update_count()

    def update_count(self):
        if self.home_only.get() and HOME in self.bots:
            self.selected.add(HOME)
        for folder in self.bots:
            self.listing.set(folder, "Play", "✓" if folder in self.selected else "–")
        n = len(self.selected)
        pairs = (n - 1 if HOME in self.selected else 0) if self.home_only.get() else n * (n - 1) // 2
        self.total = pairs * 2 * int(self.rounds.get())
        self.summary.configure(text=f"{n} bots   ·   {self.total} games   ·   Each pair swaps sides")
        self.start_button.configure(state="normal" if self.total else "disabled")

    def start(self):
        if self.running or not self.total:
            return
        bots = [bot for folder, bot in self.bots.items() if folder in self.selected]
        self.queue = schedule(bots, int(self.rounds.get()), self.home_only.get())
        self.scores = {bot: Score() for bot in bots}
        self.completed = 0
        self.running = True
        self.history.delete(*self.history.get_children())
        self.archive.clear()
        self.replay.state(["disabled"])
        self.detail.configure(text="Replay is available after the tournament stops.")
        self.progress.configure(maximum=self.total, value=0)
        for control in self.controls + (self.start_button,):
            control.state(["disabled"])
        self.stop_button.state(["!disabled"])
        self.render_scores()
        self.advance()

    def advance(self):
        self.pending = None
        self.summary.configure(text=f"Game {self.completed + 1} of {self.total}")
        self.begin(next(self.queue))

    def finish(self, winner, reason, forfeit=False):
        super().finish(winner, reason, forfeit)
        record(self.scores, self.pair, winner, forfeit)
        self.completed += 1
        self.progress.configure(value=self.completed)
        self.render_scores()
        label = "Draw" if winner is None else self.pair[winner].folder
        row = self.history.insert("", "end", values=(self.pair[0].folder, self.pair[1].folder,
                                                     label, self.board.moves))
        self.archive[row] = (self.pair, tuple(self.board.history), reason)
        self.history.see(row)
        if self.completed == self.total:
            self.stop()
        else:
            self.pending = self.after(350, self.advance)

    def render_scores(self):
        self.standings.delete(*self.standings.get_children())
        for bot, score in sorted(self.scores.items(), key=lambda item: item[1].rank, reverse=True):
            self.standings.insert("", "end", tags=("home",) if bot.folder == HOME else (),
                                  values=(bot.label, score.points, score.wins, score.draws,
                                          score.losses, score.forfeits))

    def show_detail(self, event=None):
        selected = self.history.selection()
        if selected:
            pair, moves, reason = self.archive[selected[0]]
            self.detail.configure(text=reason)
            if not self.running:
                self.show_pair(pair)
                self.replay.configure(to=max(1, len(moves)))
                self.replay.state(["!disabled"] if moves else ["disabled"])
                self.replay.set(len(moves))
                self.review(len(moves))

    def review(self, value):
        selected = self.history.selection()
        if self.running or not selected:
            return
        _, moves, _ = self.archive[selected[0]]
        step = round(float(value))
        self.board.reset(moves[:step])
        self.status.configure(text=f"Replay   ·   Move {step} of {len(moves)}")

    def stop(self):
        self.cancel()
        self.running = False
        for control in self.controls:
            control.state(["!disabled"])
        self.stop_button.state(["disabled"])
        self.update_count()
        if self.completed < self.total:
            self.status.configure(text=f"Stopped after {self.completed} of {self.total} games.")
        else:
            self.summary.configure(text=f"Finished all {self.total} games")
        self.detail.configure(text="Select a match and drag the slider to replay it.")
        self.show_detail()


class Game:
    def __init__(self, root):
        self.root = root
        root.title("Five in a row")
        root.configure(bg=NAVY)
        root.minsize(910, 630)
        root.geometry(f"1040x{min(740, root.winfo_screenheight() - 92)}")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), background=BG, foreground=NAVY)
        style.configure("Title.TLabel", font=(FONT, 13, "bold"))
        style.configure("TButton", padding=(9, 5))
        style.configure("Primary.TButton", background=BLUE, foreground="white",
                        font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("disabled", "#8194a8"), ("active", NAVY)])
        style.configure("TNotebook.Tab", padding=(14, 6), font=(FONT, 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "white")])
        style.configure("Treeview", background="white", fieldbackground="white", rowheight=23)
        style.map("Treeview", background=[("selected", BLUE)], foreground=[("selected", "white")])
        style.configure("Horizontal.TProgressbar", background=BLUE, thickness=6)
        header = tk.Frame(root, bg=NAVY)
        header.pack(fill="x", padx=16, pady=8)
        tk.Label(header, text="Five in a row", font=(FONT, 17, "bold"), bg=NAVY,
                 fg="white").pack(side="left")
        refresh = ttk.Button(header, text="Refresh bots", command=self.refresh)
        refresh.pack(side="right")
        self.count = tk.Label(header, bg=NAVY, fg="white", font=(FONT, 10))
        self.count.pack(side="right", padx=14)
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True)
        self.play = Play(tabs)
        self.tournament = Tournament(tabs, refresh)
        tabs.add(self.play, text="Play vs bot")
        tabs.add(self.tournament, text="Bot tournament")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def refresh(self):
        bots, skipped = discover()
        self.count.configure(text=f"{len(bots)} bots found")
        self.play.populate(bots)
        self.tournament.populate(bots)
        if skipped:
            messagebox.showwarning("Skipped bots", "\n".join(skipped))

    def close(self):
        self.play.cancel()
        self.tournament.cancel()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Game(window)
    window.mainloop()
