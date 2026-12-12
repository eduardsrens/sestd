"""Simple graphical 15 x 15 Tic-Tac-Toe game against the local bot."""

import copy
import threading
import time
import tkinter as tk

from bot import BOT_NAME, get_move


N = 15
EMPTY = "_"
HUMAN = "X"
BOT = "O"
CELL = 38
PAD = 26
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
PINK_BG = "#f8dce9"
CARD = "#fff8fb"
PINK = "#c84f82"
PINK_DARK = "#96365f"
GRID = "#dbaac2"
HUMAN_COLOR = "#b52e70"
BOT_COLOR = "#70549b"


def is_winner(board, row, col, player):
    for row_step, col_step in DIRECTIONS:
        count = 1
        for direction in (-1, 1):
            r = row + direction * row_step
            c = col + direction * col_step
            while 0 <= r < N and 0 <= c < N and board[r][c] == player:
                count += 1
                r += direction * row_step
                c += direction * col_step
        if count >= 5:
            return True
    return False


class TicTacToe:
    def __init__(self, root):
        self.root = root
        self.root.title("Rozā Tic-Tac-Toe")
        self.root.resizable(False, False)
        self.root.configure(bg=PINK_BG)
        self.board = [[EMPTY] * N for _ in range(N)]
        self.phase = "human"
        self.result = None

        top = tk.Frame(root, bg=PINK_BG, padx=18, pady=12)
        top.pack(fill="x")
        tk.Label(
            top,
            text="Rozā Tic-Tac-Toe",
            bg=PINK_BG,
            fg=PINK_DARK,
            font=("Segoe UI", 22, "bold"),
        ).pack(anchor="w")
        tk.Label(
            top,
            text=f"Tu esi X  •  {BOT_NAME} ir O",
            bg=PINK_BG,
            fg="#7d5268",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(2, 0))

        controls = tk.Frame(root, bg=PINK_BG, padx=18, pady=10)
        controls.pack(fill="x")
        self.status = tk.Label(
            controls,
            text="Tavs gājiens",
            bg=CARD,
            fg=PINK_DARK,
            font=("Segoe UI", 12, "bold"),
            padx=14,
            pady=8,
        )
        self.status.pack(side="left", fill="x", expand=True)
        tk.Button(
            controls,
            text="Jauna spēle",
            command=self.new_game,
            bg=PINK,
            fg="white",
            activebackground=PINK_DARK,
            activeforeground="white",
            relief="flat",
            bd=0,
            padx=16,
            pady=8,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="right", padx=(12, 0))

        size = 2 * PAD + CELL * N
        self.canvas = tk.Canvas(
            root,
            width=size,
            height=size,
            bg=PINK_BG,
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack(padx=18, pady=(2, 18))
        self.canvas.bind("<Button-1>", self.on_click)
        self.draw_board()

    def new_game(self):
        self.board = [[EMPTY] * N for _ in range(N)]
        self.phase = "human"
        self.result = None
        self.status.config(text="Tavs gājiens")
        self.draw_board()

    def on_click(self, event):
        if self.phase != "human":
            return

        col = (event.x - PAD) // CELL
        row = (event.y - PAD) // CELL
        if not (0 <= row < N and 0 <= col < N) or self.board[row][col] != EMPTY:
            return

        self.board[row][col] = HUMAN
        self.draw_board()
        if self.finish_if_needed(row, col, HUMAN):
            return

        self.phase = "bot"
        self.status.config(text=f"{BOT_NAME} domā...")
        self.root.after(50, self.start_bot_move)

    def start_bot_move(self):
        if self.phase != "bot":
            return

        started = time.perf_counter()
        result = {}

        def run_bot():
            try:
                result["move"] = get_move(copy.deepcopy(self.board), BOT)
            except Exception as error:
                result["error"] = error
            result["elapsed"] = time.perf_counter() - started

        thread = threading.Thread(target=run_bot, daemon=True)
        thread.start()
        self.root.after(50, lambda: self.check_bot_result(thread, result))

    def check_bot_result(self, thread, result):
        if thread.is_alive():
            self.root.after(50, lambda: self.check_bot_result(thread, result))
            return

        if "error" in result:
            self.phase = "over"
            self.status.config(text=f"Bota kļūda: {result['error']}")
            return

        elapsed = result.get("elapsed", 0)
        move = result.get("move")
        if elapsed > 1.0:
            self.phase = "over"
            self.status.config(text="Bots pārsniedza 1 sekundes taimautu")
            return
        if not isinstance(move, tuple) or len(move) != 2:
            self.phase = "over"
            self.status.config(text="Bots atgrieza nederīgu gājienu")
            return

        row, col = move
        if not (0 <= row < N and 0 <= col < N) or self.board[row][col] != EMPTY:
            self.phase = "over"
            self.status.config(text="Bots atgrieza nelegālu gājienu")
            return

        self.board[row][col] = BOT
        self.draw_board()
        if self.finish_if_needed(row, col, BOT):
            return

        self.phase = "human"
        self.status.config(text="Tavs gājiens")

    def finish_if_needed(self, row, col, player):
        if is_winner(self.board, row, col, player):
            self.phase = "over"
            winner = "Tu uzvarēji!" if player == HUMAN else f"{BOT_NAME} uzvarēja"
            self.status.config(text=winner)
            return True
        if all(cell != EMPTY for line in self.board for cell in line):
            self.phase = "over"
            self.status.config(text="Neizšķirts")
            return True
        return False

    def draw_board(self):
        self.canvas.delete("all")
        size = 2 * PAD + CELL * N
        self.canvas.create_rectangle(0, 0, size, size, fill=PINK_BG, outline="")
        self.canvas.create_rectangle(
            PAD - 5,
            PAD - 5,
            PAD + N * CELL + 5,
            PAD + N * CELL + 5,
            fill=CARD,
            outline="#d98db4",
            width=2,
        )

        for index in range(N + 1):
            position = PAD + index * CELL
            self.canvas.create_line(PAD, position, PAD + N * CELL, position, fill=GRID)
            self.canvas.create_line(position, PAD, position, PAD + N * CELL, fill=GRID)

        for row in range(N):
            for col in range(N):
                player = self.board[row][col]
                if player == EMPTY:
                    continue
                cx = PAD + col * CELL + CELL // 2
                cy = PAD + row * CELL + CELL // 2
                if player == HUMAN:
                    offset = 9
                    self.canvas.create_line(
                        cx - offset, cy - offset, cx + offset, cy + offset,
                        fill=HUMAN_COLOR, width=4,
                    )
                    self.canvas.create_line(
                        cx + offset, cy - offset, cx - offset, cy + offset,
                        fill=HUMAN_COLOR, width=4,
                    )
                else:
                    self.canvas.create_oval(
                        cx - 10, cy - 10, cx + 10, cy + 10,
                        outline=BOT_COLOR, width=4,
                    )


def main():
    root = tk.Tk()
    TicTacToe(root)
    root.mainloop()


if __name__ == "__main__":
    main()
