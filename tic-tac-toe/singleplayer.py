"""Spēle pret jebkuru botu (15x15, 5 pēc kārtas) ar draudu treniņu.

Cilvēks vienmēr spēlē ar X un sāk pirmais, bots spēlē ar O.
Pieejami visi turnīra boti (tic-tac-toe/<mape>/bot.py un studenti/<mape>/bot.py).

Treniņa režīmā tiek iekrāsoti pretinieka (O) draudi:
  * četrinieks — 4 no 5 rūtiņām līnijā, nākamajā gājienā var uzvarēt;
  * atvērtais trijnieks — 3 figūras, no kurām var izveidot atvērto četrinieku.

Palaišana: python singleplayer.py
"""

import threading
import tkinter as tk
from tkinter import ttk

from tournament import BOARD_SIZE as N
from tournament import BotError, Player, Stopped, check_move, discover
from tournament import new_board as create_board

EMPTY, HUMAN, BOT = "_", "X", "O"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

CELL = 38                  # rūtiņas izmērs pikseļos
PAD = 28                   # atstarpe ap laukumu (koordinātu numuriem)

# Krāsu paletes: board, line, label, x, o, last_fill, last_outline, win,
# four_fill (četrinieks), four_mark (kur bloķēt), three_fill (trijnieks), three_mark
PALETTES = {
    "Modernā": dict(app_bg="#edf2f7", panel="#ffffff", board="#dce7ef", line="#9bb0c2", label="#60758a",
                    x="#d1495b", o="#168aad", last_fill="#fff1bd", last_outline="#e3a008", win="#b7dfb5",
                    four_fill="#f5c2c7", four_mark="#c9184a", three_fill="#ffe2a8", three_mark="#f48c06"),
    "Gaišā": dict(app_bg="#eef1f5", panel="#f8fafc", board="#dfe7ee", line="#7d8fa3", label="#4a5a6c",
                  x="#c0392b", o="#1d6f6a", last_fill="#fff3c4", last_outline="#e08a00", win="#a8dba0",
                  four_fill="#f4a6a6", four_mark="#d62828", three_fill="#ffd59a", three_mark="#e67e22"),
    "Koks": dict(app_bg="#ede2cf", panel="#f7f0e4", board="#e8c99b", line="#8a6436", label="#6b4a22",
                 x="#1b1b1b", o="#1f3f8a", last_fill="#f7e3bd", last_outline="#b03a2e", win="#9ccc8c",
                 four_fill="#e98f86", four_mark="#b71c1c", three_fill="#f5d36b", three_mark="#c25e00"),
    "Tumšā": dict(app_bg="#1c2529", panel="#263238", board="#30414a", line="#58717e", label="#b8c7cf",
                  x="#ff7b7b", o="#55d6d0", last_fill="#455a64", last_outline="#ffca28", win="#3d8063",
                  four_fill="#7a2e36", four_mark="#ff5252", three_fill="#6b5a24", three_mark="#ffb74d"),
}


# ---------------------------------------------------------------------------
# Botu ielāde
# ---------------------------------------------------------------------------
def load_bot_options() -> dict[str, dict]:
    """Atgriež {etiķete: bots} visiem pieejamajiem botiem."""
    return {b.label: b for b in discover()[0]}


# ---------------------------------------------------------------------------
# Noteikumu un draudu palīgfunkcijas
# ---------------------------------------------------------------------------
def five_line(board, r, c):
    """Ja gājiens (r, c) izveidoja >= 5 pēc kārtas, atgriež līnijas galus, citādi None."""
    p = board[r][c]
    for dr, dc in DIRECTIONS:
        ends = []
        for sgn in (1, -1):
            rr, cc = r, c
            while 0 <= rr + sgn * dr < N and 0 <= cc + sgn * dc < N \
                    and board[rr + sgn * dr][cc + sgn * dc] == p:
                rr += sgn * dr
                cc += sgn * dc
            ends.append((rr, cc))
        (r1, c1), (r2, c2) = ends
        if max(abs(r1 - r2), abs(c1 - c2)) + 1 >= 5:
            return ends
    return None


def is_full(board):
    return all(cell != EMPTY for row in board for cell in row)


def windows(length):
    """Visi `length` garie nogriežņi laukumā visos 4 virzienos (rūtiņu saraksti)."""
    for dr, dc in DIRECTIONS:
        for r in range(N):
            for c in range(N):
                er, ec = r + dr * (length - 1), c + dc * (length - 1)
                if 0 <= er < N and 0 <= ec < N:
                    yield [(r + dr * i, c + dc * i) for i in range(length)]


WINDOWS_5 = list(windows(5))
WINDOWS_6 = list(windows(6))


def find_threats(board, p):
    """
    Atrod spēlētāja `p` draudus.
    Atgriež (četrinieku_figūras, četrinieku_bloķēšanas_rūtiņas,
             trijnieku_figūras, trijnieku_svarīgās_rūtiņas).
    """
    four_stones, four_blocks = set(), set()
    three_stones, three_marks = set(), set()

    # Četrinieks: 5 rūtiņu nogrieznis ar 4 figūrām un 1 tukšu (arī "OO_OO")
    for win in WINDOWS_5:
        vals = [board[r][c] for r, c in win]
        if vals.count(p) == 4 and vals.count(EMPTY) == 1:
            four_stones.update(cell for cell, v in zip(win, vals) if v == p)
            four_blocks.update(cell for cell, v in zip(win, vals) if v == EMPTY)

    # Atvērtais trijnieks: _ [4 rūtiņas: 3 figūras + 1 tukša] _
    # (ietver "_OOO__", "__OOO_", "_OO_O_", "_O_OO_")
    for win in WINDOWS_6:
        vals = [board[r][c] for r, c in win]
        if vals[0] != EMPTY or vals[5] != EMPTY:
            continue
        inner = vals[1:5]
        if inner.count(p) == 3 and inner.count(EMPTY) == 1:
            stones = {cell for cell, v in zip(win, vals) if v == p}
            if stones <= four_stones:
                continue  # jau ir daļa no četrinieka
            three_stones.update(stones)
            three_marks.update(cell for cell, v in zip(win, vals) if v == EMPTY)

    three_marks -= four_blocks
    return four_stones, four_blocks, three_stones, three_marks


def cell_name(r, c):
    """Rūtiņas nosaukums 1..15 numerācijā: (rinda, kolonna)."""
    return f"({r + 1}, {c + 1})"


# ---------------------------------------------------------------------------
# Grafiskais interfeiss
# ---------------------------------------------------------------------------
class SinglePlayerGUI:
    def __init__(self, root, bot_options):
        self.root = root
        root.title("Gomoku — 5 pēc kārtas")
        root.resizable(False, False)
        root.geometry("720x780")
        self.bot_options = bot_options
        self.bot = None

        style = ttk.Style(root)
        style.theme_use("clam")

        top = tk.Frame(root, padx=16, pady=10)
        self.top = top
        top.pack(fill="x")
        tk.Label(top, text="GOMOKU", font=("Segoe UI Semibold", 20), fg="#168aad").pack(side="left", padx=(0, 18))
        tk.Label(top, text="Pretinieks:", font=("Segoe UI", 10)).pack(side="left")
        labels = list(bot_options)
        self.bot_choice = tk.StringVar(value=labels[0] if labels else "")
        ttk.Combobox(top, textvariable=self.bot_choice, values=labels,
                     state="readonly", width=30).pack(side="left", padx=(4, 10))
        tk.Label(top, text="Krāsas:", font=("Segoe UI", 10)).pack(side="left")
        self.palette_choice = tk.StringVar(value=next(iter(PALETTES)))
        palette_box = ttk.Combobox(top, textvariable=self.palette_choice, values=list(PALETTES),
                                   state="readonly", width=8)
        palette_box.pack(side="left", padx=(4, 10))
        palette_box.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        tk.Button(top, text="Jauna spēle", command=self.new_game,
                  font=("Segoe UI", 10), padx=10).pack(side="right")

        self.show_threats = tk.BooleanVar(value=True)
        self.threat_check = tk.Checkbutton(root, text="Rādīt pretinieka trijniekus un četriniekus",
                                           variable=self.show_threats, command=self.redraw,
                                           font=("Segoe UI", 10), padx=16, anchor="w")
        self.threat_check.pack(fill="x")

        self.status = tk.Label(root, font=("Segoe UI", 13, "bold"), anchor="w", padx=16, pady=5)
        self.status.pack(fill="x")
        self.info = tk.Label(root, font=("Segoe UI", 10), fg="#60758a", anchor="w", padx=16)
        self.info.pack(fill="x")

        size = 2 * PAD + CELL * N
        self.canvas = tk.Canvas(root, width=size, height=size, bg=self.pal["board"], highlightthickness=1,
                                highlightbackground="#91a4b5")
        self.canvas.pack(padx=16, pady=8)
        self.canvas.bind("<Button-1>", self.on_click)

        legend = tk.Frame(root, padx=16, pady=8)
        self.legend = legend
        legend.pack(fill="x")
        self.four_swatch = tk.Label(legend, width=2)
        self.four_swatch.pack(side="left", padx=(0, 4))
        tk.Label(legend, text="četrinieks — bloķē apvilkto rūtiņu!",
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        self.three_swatch = tk.Label(legend, width=2)
        self.three_swatch.pack(side="left", padx=(0, 4))
        tk.Label(legend, text="atvērtais trijnieks — punkti ir svarīgās rūtiņas",
                 font=("Segoe UI", 9)).pack(side="left")

        self.game_id = 0
        self.player = None         # bota process (tournament.Player) pašreizējai spēlei
        self.stop = threading.Event()
        self.board = create_board()
        self.phase = "idle"        # idle | human | bot | over
        self.last = None
        self.win_ends = None
        self.redraw()
        self.say("Izvēlies pretinieku un nospied “Jauna spēle”")
        self.info.config(text="Tu spēlē ar X un sāc pirmais. Uzvar tas, kurš saliek 5 pēc kārtas.")

    # ------------------------------------------------------- spēles gaita
    def new_game(self):
        label = self.bot_choice.get()
        if label not in self.bot_options:
            self.say("Neviens bots nav ielādēts")
            return
        self.bot = self.bot_options[label]
        self.end_bot()
        self.stop = threading.Event()
        self.player = Player(self.bot)   # bots darbojas savā procesā
        self.game_id += 1          # atceļ iepriekšējās spēles bota atbildi
        self.board = create_board()
        self.last = None
        self.win_ends = None
        self.phase = "human"
        self.redraw()
        self.info.config(text=f"Tu: X    {self.bot.name}: O")
        self.say("Tavs gājiens (X)")

    def on_click(self, event):
        c = (event.x - PAD) // CELL
        r = (event.y - PAD) // CELL
        if self.phase != "human" or not (0 <= r < N and 0 <= c < N) \
                or self.board[r][c] != EMPTY:
            return
        if self.make_move(r, c, HUMAN):
            return
        self.phase = "bot"
        self.say(f"{self.bot.name} (O) domā...")
        self.start_bot_move()

    def start_bot_move(self):
        """Palaiž bota gājienu fona pavedienā, lai logs neuzkārtos."""
        result = {}
        gid = self.game_id
        board = [row[:] for row in self.board]
        player, stop = self.player, self.stop

        def worker():
            try:
                result["move"], _ = player.move(board, BOT, stop)
                check_move(board, result["move"])
            except Stopped:
                pass
            except BotError as e:
                result["error"] = str(e)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.root.after(30, self.poll_bot, thread, result, gid)

    def poll_bot(self, thread, result, gid):
        if gid != self.game_id:
            return
        if thread.is_alive():
            self.root.after(30, self.poll_bot, thread, result, gid)
            return
        if "error" in result:
            self.bot_forfeit(result["error"])
            return
        if "move" not in result:
            return
        r, c = result["move"]
        if self.make_move(r, c, BOT):
            return
        self.phase = "human"
        self.say(f"Bots: {cell_name(r, c)}. Tavs gājiens (X)" + self.threat_hint())

    def make_move(self, r, c, p):
        """Uzliek figūru. Atgriež True, ja spēle beigusies."""
        self.board[r][c] = p
        self.last = (r, c)
        self.win_ends = five_line(self.board, r, c)
        self.redraw()
        if self.win_ends:
            who = "Tu uzvarēji" if p == HUMAN else f"{self.bot.name} uzvarēja"
            self.finish(f"{who} — 5 pēc kārtas!")
            return True
        if is_full(self.board):
            self.finish("Neizšķirts — laukums ir pilns.")
            return True
        return False

    def threat_hint(self):
        if not self.show_threats.get():
            return ""
        fours, _, threes, _ = find_threats(self.board, BOT)
        if fours:
            return "  —  UZMANĪBU: četrinieks!"
        if threes:
            return "  —  pretiniekam ir atvērtais trijnieks"
        return ""

    def end_bot(self):
        self.stop.set()
        if self.player is not None:
            threading.Thread(target=self.player.close, daemon=True).start()
            self.player = None

    def finish(self, msg):
        self.phase = "over"
        self.end_bot()
        self.say(msg)

    def bot_forfeit(self, reason):
        self.end_bot()
        self.phase = "over"
        self.say("Tehniskā uzvara tev!")
        self.info.config(text=f"{self.bot.name} {reason}")

    def say(self, text):
        self.status.config(text=text)

    # ------------------------------------------------------- zīmēšana
    @property
    def pal(self):
        return PALETTES[self.palette_choice.get()]

    def rect(self, r, c, inset, **kw):
        x0, y0 = PAD + c * CELL, PAD + r * CELL
        return self.canvas.create_rectangle(x0 + inset, y0 + inset,
                                            x0 + CELL - inset, y0 + CELL - inset, **kw)

    def redraw(self):
        cv = self.canvas
        pal = self.pal
        self.root.configure(bg=pal["app_bg"])
        self.top.configure(bg=pal["panel"])
        for widget in self.top.winfo_children():
            if isinstance(widget, tk.Label):
                widget.configure(bg=pal["panel"])
        for widget in self.legend.winfo_children():
            if isinstance(widget, tk.Label):
                widget.configure(bg=pal["panel"])
        self.threat_check.configure(bg=pal["panel"], fg=pal["label"],
                                    selectcolor=pal["panel"], activebackground=pal["panel"])
        self.status.configure(bg=pal["panel"], fg=pal["label"])
        self.info.configure(bg=pal["panel"], fg=pal["label"])
        self.legend.configure(bg=pal["panel"])
        cv.delete("all")
        cv.config(bg=pal["board"])
        self.four_swatch.config(bg=pal["four_fill"])
        self.three_swatch.config(bg=pal["three_fill"])
        end = PAD + CELL * N
        for i in range(N + 1):
            x = PAD + i * CELL
            cv.create_line(x, PAD, x, end, fill=pal["line"])
            cv.create_line(PAD, x, end, x, fill=pal["line"])
        for i in range(N):
            mid = PAD + i * CELL + CELL // 2
            cv.create_text(mid, PAD // 2, text=str(i + 1), fill=pal["label"], font=("Segoe UI", 8))
            cv.create_text(PAD // 2, mid, text=str(i + 1), fill=pal["label"], font=("Segoe UI", 8))

        # Pretinieka draudi (zem figūrām)
        if self.show_threats.get() and not self.win_ends:
            fours, blocks, threes, marks = find_threats(self.board, BOT)
            for r, c in threes:
                self.rect(r, c, 1, fill=pal["three_fill"], outline="")
            for r, c in fours:
                self.rect(r, c, 1, fill=pal["four_fill"], outline="")
            for r, c in marks:
                x, y = self.center(r, c)
                cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill=pal["three_mark"], outline="")
            for r, c in blocks:
                self.rect(r, c, 3, outline=pal["four_mark"], width=2)

        if self.win_ends:                  # uzvaras līnijas fons
            for r, c in self.win_cells():
                self.rect(r, c, 1, fill=pal["win"], outline="")

        if self.last:                      # pēdējais gājiens
            r, c = self.last
            covered = self.win_ends or (self.show_threats.get() and self.cell_highlighted(r, c))
            fill = "" if covered else pal["last_fill"]
            self.rect(r, c, 1, fill=fill, outline=pal["last_outline"], width=2)

        m = 8
        for r in range(N):
            for c in range(N):
                s = self.board[r][c]
                if s == EMPTY:
                    continue
                x0, y0 = PAD + c * CELL + m, PAD + r * CELL + m
                x1, y1 = x0 + CELL - 2 * m, y0 + CELL - 2 * m
                if s == HUMAN:
                    cv.create_line(x0, y0, x1, y1, fill=pal["x"], width=4, capstyle="round")
                    cv.create_line(x0, y1, x1, y0, fill=pal["x"], width=4, capstyle="round")
                else:
                    cv.create_oval(x0, y0, x1, y1, outline=pal["o"], width=4)


    def win_cells(self):
        """Visas uzvaras līnijas rūtiņas starp abiem galiem."""
        (r1, c1), (r2, c2) = self.win_ends
        steps = max(abs(r2 - r1), abs(c2 - c1))
        dr, dc = (r2 > r1) - (r2 < r1), (c2 > c1) - (c2 < c1)
        return [(r1 + dr * i, c1 + dc * i) for i in range(steps + 1)]

    def cell_highlighted(self, r, c):
        fours, _, threes, _ = find_threats(self.board, BOT)
        return (r, c) in fours or (r, c) in threes

    @staticmethod
    def center(r, c):
        return PAD + c * CELL + CELL // 2, PAD + r * CELL + CELL // 2


def main():
    options = load_bot_options()
    if not options:
        print("Neviens bots netika atrasts.")
    root = tk.Tk()
    SinglePlayerGUI(root, options)
    root.mainloop()


if __name__ == "__main__":
    main()
