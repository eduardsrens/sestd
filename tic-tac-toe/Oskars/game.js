"use strict";

const SIZE = 15;
const DIRECTIONS = [[0, 1], [1, 0], [1, 1], [1, -1]];
const WINDOW_SCORE = [0, 2, 15, 180, 100000, 10000000];
const boardElement = document.querySelector("#board");
const statusElement = document.querySelector("#status");
const detailElement = document.querySelector("#detail");
const moveCountElement = document.querySelector("#move-count");
const humanPlayer = document.querySelector("#human-player");
const botPlayer = document.querySelector("#bot-player");
const opponentSelect = document.querySelector("#opponent");
const scores = { X: 0, O: 0, draw: 0 };

let board = createBoard();
let turn = "X";
let gameOver = false;
let moveCount = 0;
let winningCells = [];
let gameId = 0;

function createBoard() {
  return Array.from({ length: SIZE }, () => Array(SIZE).fill("_"));
}

function opponentName() {
  return opponentSelect.selectedOptions[0].dataset.name;
}

function renderBoard() {
  const fragment = document.createDocumentFragment();
  for (let row = 0; row < SIZE; row += 1) {
    for (let col = 0; col < SIZE; col += 1) {
      const cell = document.createElement("button");
      cell.type = "button";
      cell.className = "cell";
      cell.dataset.row = row;
      cell.dataset.col = col;
      cell.setAttribute("role", "gridcell");
      cell.setAttribute("aria-label", `${row + 1}. rinda, ${col + 1}. kolonna${board[row][col] === "_" ? ", tukša" : `, ${board[row][col]}`}`);
      cell.tabIndex = row === 7 && col === 7 ? 0 : -1;
      if ([3, 7, 11].includes(row) && [3, 7, 11].includes(col)) {
        cell.classList.add("star");
      }
      if (winningCells.some(([winRow, winCol]) => winRow === row && winCol === col)) {
        cell.classList.add("winning");
      }
      if (board[row][col] !== "_") {
        const stone = document.createElement("span");
        stone.className = `stone stone-${board[row][col].toLowerCase()}`;
        stone.textContent = board[row][col];
        cell.append(stone);
      }
      cell.disabled = gameOver || turn !== "X" || board[row][col] !== "_";
      fragment.append(cell);
    }
  }
  boardElement.replaceChildren(fragment);
  moveCountElement.textContent = `${moveCount} ${moveCount === 1 ? "gājiens" : "gājieni"}`;
  humanPlayer.classList.toggle("active", !gameOver && turn === "X");
  botPlayer.classList.toggle("active", !gameOver && turn === "O");
}

function lineFrom(row, col, player) {
  for (const [dr, dc] of DIRECTIONS) {
    const line = [[row, col]];
    for (const sign of [-1, 1]) {
      let r = row + sign * dr;
      let c = col + sign * dc;
      while (r >= 0 && r < SIZE && c >= 0 && c < SIZE && board[r][c] === player) {
        line.push([r, c]);
        r += sign * dr;
        c += sign * dc;
      }
    }
    if (line.length >= 5) return line;
  }
  return null;
}

function placeStone(row, col, player) {
  if (board[row][col] !== "_") return false;
  board[row][col] = player;
  moveCount += 1;
  const line = lineFrom(row, col, player);
  if (line) {
    winningCells = line;
    gameOver = true;
    scores[player] += 1;
    document.querySelector(player === "X" ? "#human-score" : "#bot-score").textContent = scores[player];
    statusElement.textContent = player === "X" ? "Tu uzvarēji!" : `${opponentName()} uzvarēja`;
    detailElement.textContent = `${player} salika piecus pēc kārtas.`;
  } else if (moveCount === SIZE * SIZE) {
    gameOver = true;
    scores.draw += 1;
    document.querySelector("#draw-score").textContent = scores.draw;
    statusElement.textContent = "Neizšķirts";
    detailElement.textContent = "Laukums ir pilns.";
  }
  return true;
}

function emptyCells() {
  const cells = [];
  for (let row = 0; row < SIZE; row += 1) {
    for (let col = 0; col < SIZE; col += 1) {
      if (board[row][col] === "_") cells.push([row, col]);
    }
  }
  return cells;
}

function winsAt(row, col, player) {
  for (const [dr, dc] of DIRECTIONS) {
    let count = 1;
    for (const sign of [-1, 1]) {
      let r = row + sign * dr;
      let c = col + sign * dc;
      while (r >= 0 && r < SIZE && c >= 0 && c < SIZE && board[r][c] === player) {
        count += 1;
        r += sign * dr;
        c += sign * dc;
      }
    }
    if (count >= 5) return true;
  }
  return false;
}

function findWinningMove(player, cells) {
  return cells.find(([row, col]) => winsAt(row, col, player));
}

function candidateCells(cells = emptyCells()) {
  const nearby = new Uint8Array(SIZE * SIZE);
  let hasPieces = false;
  for (let row = 0; row < SIZE; row += 1) {
    for (let col = 0; col < SIZE; col += 1) {
      if (board[row][col] === "_") continue;
      hasPieces = true;
      for (let r = Math.max(0, row - 2); r <= Math.min(SIZE - 1, row + 2); r += 1) {
        for (let c = Math.max(0, col - 2); c <= Math.min(SIZE - 1, col + 2); c += 1) {
          if (board[r][c] === "_") nearby[r * SIZE + c] = 1;
        }
      }
    }
  }
  if (!hasPieces) return [[7, 7]];
  return cells.filter(([row, col]) => nearby[row * SIZE + col]);
}

function scoreMove(row, col, player = "O") {
  let score = 0;
  const opponent = player === "X" ? "O" : "X";
  for (const [dr, dc] of DIRECTIONS) {
    for (let offset = -4; offset <= 0; offset += 1) {
      const startRow = row + offset * dr;
      const startCol = col + offset * dc;
      const endRow = startRow + 4 * dr;
      const endCol = startCol + 4 * dc;
      if (startRow < 0 || startRow >= SIZE || startCol < 0 || startCol >= SIZE || endRow < 0 || endRow >= SIZE || endCol < 0 || endCol >= SIZE) continue;

      let own = 0;
      let enemy = 0;
      for (let step = 0; step < 5; step += 1) {
        const cell = board[startRow + step * dr][startCol + step * dc];
        if (cell === player) own += 1;
        else if (cell === opponent) enemy += 1;
      }
      if (enemy === 0) score += WINDOW_SCORE[own + 1];
      if (own === 0 && enemy > 0) score += WINDOW_SCORE[enemy] * 1.1;
    }
  }
  return score - Math.abs(row - 7) - Math.abs(col - 7);
}

function greedyScore(row, col) {
  let total = 0;
  for (const [dr, dc] of DIRECTIONS) {
    for (const symbol of ["O", "X"]) {
      let forward = 0;
      let backward = 0;
      for (let sign = 1; sign >= -1; sign -= 2) {
        let r = row + sign * dr;
        let c = col + sign * dc;
        let count = 0;
        while (r >= 0 && r < SIZE && c >= 0 && c < SIZE && board[r][c] === symbol) {
          count += 1;
          r += sign * dr;
          c += sign * dc;
        }
        if (sign === 1) forward = count;
        else backward = count;
      }
      const length = forward + backward;
      if (symbol === "O" && length >= 1) total += (length + 1) ** 5;
      if (symbol === "X" && length >= 1) total += (length + 1) ** 4;
    }
  }
  return total + Math.max(0, 20 - Math.abs(row - 7) - Math.abs(col - 7));
}

function testOneMove(cells) {
  const moves = candidateCells(cells);
  return moves[Math.floor(Math.random() * moves.length)] || cells[0];
}

function evaluateBoard() {
  let score = 0;
  for (const [dr, dc] of DIRECTIONS) {
    for (let row = 0; row < SIZE; row += 1) {
      for (let col = 0; col < SIZE; col += 1) {
        const endRow = row + 4 * dr;
        const endCol = col + 4 * dc;
        if (endRow < 0 || endRow >= SIZE || endCol < 0 || endCol >= SIZE) continue;
        let own = 0;
        let enemy = 0;
        for (let step = 0; step < 5; step += 1) {
          const value = board[row + step * dr][col + step * dc];
          if (value === "O") own += 1;
          else if (value === "X") enemy += 1;
        }
        if (enemy === 0) score += WINDOW_SCORE[own];
        else if (own === 0) score -= WINDOW_SCORE[enemy] * 1.1;
      }
    }
  }
  return score;
}

function searchMove(maxDepth, width, nodeLimit) {
  const rootMoves = candidateCells().sort((a, b) => scoreMove(b[0], b[1]) - scoreMove(a[0], a[1])).slice(0, width);
  if (!rootMoves.length) return emptyCells()[0];
  let bestMove = rootMoves[0];
  let nodes = 0;
  const limitReached = {};

  function negamax(depth, player, alpha, beta, ply) {
    nodes += 1;
    if (nodes > nodeLimit) throw limitReached;
    if (depth === 0) {
      const evaluation = evaluateBoard();
      return player === "O" ? evaluation : -evaluation;
    }

    const moves = candidateCells().sort((a, b) => scoreMove(b[0], b[1], player) - scoreMove(a[0], a[1], player)).slice(0, Math.min(width, 7));
    if (!moves.length) return 0;
    let best = -Infinity;
    for (const [row, col] of moves) {
      board[row][col] = player;
      let value;
      try {
        if (winsAt(row, col, player)) {
          value = 10000000 - ply;
        } else {
          value = -negamax(depth - 1, player === "O" ? "X" : "O", -beta, -alpha, ply + 1);
        }
      } finally {
        board[row][col] = "_";
      }
      best = Math.max(best, value);
      alpha = Math.max(alpha, value);
      if (alpha >= beta) break;
    }
    return best;
  }

  for (let depth = 1; depth <= maxDepth; depth += 1) {
    let iterationBest = bestMove;
    let iterationScore = -Infinity;
    try {
      let alpha = -Infinity;
      for (const [row, col] of rootMoves) {
        board[row][col] = "O";
        let value;
        try {
          if (winsAt(row, col, "O")) value = 10000000;
          else value = -negamax(depth - 1, "X", -Infinity, -alpha, 1);
        } finally {
          board[row][col] = "_";
        }
        if (value > iterationScore) {
          iterationScore = value;
          iterationBest = [row, col];
        }
        alpha = Math.max(alpha, value);
      }
      bestMove = iterationBest;
    } catch (error) {
      if (error !== limitReached) throw error;
      break;
    } finally {
      for (const [row, col] of rootMoves) {
        if (board[row][col] === "O") board[row][col] = "_";
      }
    }
  }
  return bestMove;
}

function chooseBotMove() {
  const cells = emptyCells();
  const win = findWinningMove("O", cells);
  if (win) return win;
  const block = findWinningMove("X", cells);
  if (block) return block;

  switch (opponentSelect.value) {
    case "test1":
      return testOneMove(cells);
    case "test2":
      return cells.reduce((best, move) => !best || greedyScore(...move) > greedyScore(...best) ? move : best, null);
    case "test3":
      return searchMove(3, 8, 900);
    case "test4":
      return searchMove(5, 11, 2400);
    default:
      return candidateCells(cells).reduce((best, move) => {
        if (!best || scoreMove(...move) > scoreMove(...best)) return move;
        return best;
      }, null);
  }
}

function handleBoardClick(event) {
  const cell = event.target.closest(".cell");
  if (!cell || gameOver || turn !== "X") return;
  const row = Number(cell.dataset.row);
  const col = Number(cell.dataset.col);
  if (!placeStone(row, col, "X")) return;
  if (gameOver) {
    renderBoard();
    return;
  }

  turn = "O";
  statusElement.textContent = `${opponentName()} domā...`;
  detailElement.textContent = "";
  renderBoard();
  const scheduledGame = gameId;
  window.setTimeout(() => {
    if (scheduledGame !== gameId) return;
    const move = chooseBotMove();
    if (move) placeStone(move[0], move[1], "O");
    turn = "X";
    if (!gameOver) {
      statusElement.textContent = "Tavs gājiens";
      detailElement.textContent = `Tu spēlē ar X. ${opponentName()} spēlē ar O.`;
    }
    renderBoard();
  }, 280);
}

function startNewGame() {
  gameId += 1;
  board = createBoard();
  turn = "X";
  gameOver = false;
  moveCount = 0;
  winningCells = [];
  statusElement.textContent = "Tavs gājiens";
  detailElement.textContent = `Tu spēlē ar X. ${opponentName()} spēlē ar O.`;
  renderBoard();
}

boardElement.addEventListener("click", handleBoardClick);
document.querySelector("#new-game").addEventListener("click", startNewGame);
opponentSelect.addEventListener("change", () => {
  scores.X = 0;
  scores.O = 0;
  scores.draw = 0;
  document.querySelector("#human-score").textContent = "0";
  document.querySelector("#bot-score").textContent = "0";
  document.querySelector("#draw-score").textContent = "0";
  document.querySelector("#bot-name").textContent = opponentName();
  document.querySelector("#top-note").textContent = `${opponentName()} izaicinājums`;
  startNewGame();
});
renderBoard();