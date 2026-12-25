/* =============================================================
   PUZZLES (Lichess), during the analysis or alone
   - `puzzle` gives one near the player's Elo, `save_puzzle` moves the Elo
   - FEN: position BEFORE the opponent's "setup" move
   - moves[0] = setup (auto-play), then alternating: user, opponent, user...
   ============================================================= */
let puzzleBoard = null;
let puzzleChess = null;
let puzzleData = null;           // {id, fen, moves: [], rating, themes, elo}
let puzzleStep = 0;              // index in the moves sequence
let puzzleSolved = false;        // all the moves are on the board
let puzzleDecided = false;       // won or lost: from here on it is practice
let puzzleSeconds = 0;           // the player's thinking time before this turn
let puzzleTurnStart = 0;
let puzzleTimer = null;          // the pending setup, reply or solution move

function showPuzzleError(err) {
  setPuzzleStatus(() => err.key === "error.puzzle_db"
    ? t("puzzle.db_missing") : t("puzzle.error", { msg: errorText(err) }), "error");
}

function showPuzzleElo(elo, change) {
  const el = document.getElementById("puzzle-elo");
  const sign = change > 0 ? "+" : change < 0 ? "−" : "";
  say(el, () => t("puzzle.elo", { elo }) + (change === undefined ? "" : ` (${sign}${Math.abs(change)})`));
  el.className = { "+": "puzzle-status-ok", "−": "puzzle-status-error" }[sign] ?? "";
}

async function loadPuzzle() {
  const newButton = document.getElementById("btn-puzzle-new");
  newButton.disabled = true;
  setPuzzleStatus(() => t("puzzle.loading"), "info");

  try {
    const next = await invoke("puzzle");
    // no Elo yet: the player chooses the level first
    document.getElementById("puzzle-start").classList.toggle("d-none", next !== null);
    document.getElementById("puzzle-play").classList.toggle("d-none", next === null);
    if (next === null) return setPuzzleStatus(() => "", "info");
    puzzleData = next;
    puzzleStep = 0;
    puzzleSolved = false;
    puzzleDecided = false;
    puzzleSeconds = 0;
    showPuzzleElo(next.elo);
    say(byId("puzzle-rating"), () => t("puzzle.rating", next));
    document.getElementById("puzzle-themes").textContent = "";
    document.getElementById("btn-puzzle-solution").classList.add("d-none");
    setupPuzzleBoard();
  } catch (err) {
    showPuzzleError(err);
    newButton.disabled = false;
  }
}

async function startPuzzles(event) {
  event.preventDefault();
  try {
    await invoke("start_puzzles", { elo: Number(document.getElementById("puzzle-level").value) });
  } catch (err) {
    return showPuzzleError(err);
  }
  loadPuzzle();
}

/* Solved, a wrong move or a hint: the first of them decides the puzzle and moves the Elo. */
async function decidePuzzle() {
  if (puzzleDecided) return;
  puzzleDecided = true;
  const { id, rating, themes } = puzzleData;
  const moves = puzzleData.moves.length / 2;
  const result = {
    rating,
    moves,
    moves_right: puzzleSolved ? moves : (puzzleStep - 1) / 2,
    seconds: puzzleSeconds + (performance.now() - puzzleTurnStart) / 1000,
  };
  document.getElementById("puzzle-themes").textContent = themes.slice(0, 3).join(", ");  // only now: they help
  document.getElementById("btn-puzzle-solution").classList.toggle("d-none", puzzleSolved);
  try {
    const { elo, change } = await invoke("save_puzzle", { id, result });
    showPuzzleElo(elo, change);
  } catch (err) {
    showPuzzleError(err);
  }
  document.getElementById("btn-puzzle-new").disabled = false;  // the next one is chosen on the new Elo
}

function setupPuzzleBoard() {
  // A pending move of the old puzzle would land on the new one.
  clearTimeout(puzzleTimer);
  clickSelection.puzzle = null;  // the new board draws the squares without the selection highlight
  if (puzzleBoard) { puzzleBoard.destroy(); puzzleBoard = null; }
  puzzleChess = new Chess(puzzleData.fen);

  // The puzzle's solver is the side opposite to the one that just moved (setup).
  // Setup is moves[0]; after applying it, side-to-move will be the user.
  const setupUci = puzzleData.moves[0];
  const setupMove = { from: setupUci.slice(0, 2), to: setupUci.slice(2, 4), promotion: setupUci[4] };

  // Determine orientation AFTER setup (i.e. who moves next).
  const tmp = new Chess(puzzleData.fen);
  tmp.move(setupMove);
  const userColor = tmp.turn() === "w" ? "white" : "black";

  puzzleBoard = Chessboard("puzzle-board", {
    position: puzzleData.fen,
    orientation: userColor,
    pieceTheme: "vendor/pieces/{piece}.png",
    showNotation: true,
    draggable: true,
    snapbackSpeed: 0,
    onDragStart: (source, piece) => {
      if (!puzzleData || puzzleSolved || !puzzleChess) return false;
      if (piece[0] !== puzzleChess.turn()) return false;
      clickSelection.puzzle = null;
      clearClickSelection("puzzle-board");
    },
    onDrop: handlePuzzleDrop,
    onSnapEnd: () => puzzleBoard.position(puzzleChess.fen(), false),
  });
  installClickToMove("puzzle", "puzzle-board", () => puzzleChess, () => puzzleBoard, handlePuzzleDrop);

  // Auto-play setup move after a short pause.
  puzzleTimer = setTimeout(() => {
    puzzleChess.move(setupMove);
    puzzleStep = 1;
    puzzleTurnStart = performance.now();
    puzzleBoard.position(puzzleChess.fen(), true);
    setPuzzleStatus(
      () => t(`puzzle.your_turn_${userColor}`),
      "info"
    );
  }, 700);
}

function handlePuzzleDrop(source, target) {
  if (!puzzleData || puzzleSolved) return "snapback";
  // Even steps belong to the other side (setup, reply): its moves, mates included, never count.
  if (puzzleStep % 2 === 0) return "snapback";
  if (source === target) return "snapback";

  const expected = puzzleData.moves[puzzleStep];
  const isExpected = source === expected.slice(0, 2) && target === expected.slice(2, 4);
  // shortcut: no piece picker; revisit in the Phase 5 redesign
  const promotion = (isExpected && expected[4]) || "q";
  const move = puzzleChess.move({ from: source, to: target, promotion });
  if (move === null) return "snapback";

  const isMate = puzzleChess.in_checkmate();
  if (!isExpected && !isMate) {
    puzzleChess.undo();
    setPuzzleStatus(() => t("puzzle.wrong"), "error");
    decidePuzzle();
    return "snapback";
  }

  puzzleStep++;
  clearPuzzleHint();

  // Unless it is mate, the opponent replies automatically if there are more moves in the sequence.
  if (!isMate && puzzleStep < puzzleData.moves.length) {
    puzzleSeconds += (performance.now() - puzzleTurnStart) / 1000;
    setPuzzleStatus(() => t("puzzle.correct"), "ok");
    puzzleTimer = setTimeout(() => {
      playPuzzleMove();
      puzzleTurnStart = performance.now();
      setPuzzleStatus(() => t("puzzle.continue"), "info");
    }, 600);
  } else {
    puzzleSolved = true;
    const key = puzzleDecided ? "puzzle.finished" : "puzzle.solved";
    setPuzzleStatus(() => t(key), "ok");
    document.getElementById("btn-puzzle-solution").classList.add("d-none");
    decidePuzzle();
  }
}

/* Plays the next move of the sequence on the board. */
function playPuzzleMove() {
  const uci = puzzleData.moves[puzzleStep];
  puzzleChess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  puzzleStep++;
  puzzleBoard.position(puzzleChess.fen(), true);
}

function clearPuzzleHint() {
  document.querySelector("#puzzle-board .hint-square")?.classList.remove("hint-square");
}

function showPuzzleHint() {
  if (!puzzleData || puzzleSolved || puzzleStep % 2 === 0) return;  // even: the other side is to move
  const square = puzzleData.moves[puzzleStep].slice(0, 2);
  document.querySelector(`#puzzle-board [data-square="${square}"]`).classList.add("hint-square");
  setPuzzleStatus(() => t("puzzle.hint", { square }), "info");
  decidePuzzle();
}

function showPuzzleSolution() {
  clearTimeout(puzzleTimer);  // a pending reply: it is the first move played here
  puzzleSolved = true;        // the board takes no more moves
  clickSelection.puzzle = null;
  clearClickSelection("puzzle-board");
  clearPuzzleHint();
  document.getElementById("btn-puzzle-solution").classList.add("d-none");
  setPuzzleStatus(() => t("puzzle.solution"), "info");
  const next = () => {
    playPuzzleMove();
    if (puzzleStep < puzzleData.moves.length) puzzleTimer = setTimeout(next, 900);
  };
  next();
}

function setPuzzleStatus(text, kind) {
  const el = document.getElementById("puzzle-status");
  say(el, text);
  el.classList.remove("puzzle-status-ok", "puzzle-status-error", "puzzle-status-info");
  if (kind === "ok") el.classList.add("puzzle-status-ok");
  else if (kind === "error") el.classList.add("puzzle-status-error");
  else el.classList.add("puzzle-status-info");
}

function bindPuzzleControls() {
  document.getElementById("puzzle-start").addEventListener("submit", startPuzzles);
  document.getElementById("btn-puzzle-new").addEventListener("click", loadPuzzle);
  window.addEventListener("resize", () => {
    clickSelection.puzzle = null;  // resize() redraws the squares without the selection highlight
    const hinted = document.querySelector("#puzzle-board .hint-square")?.dataset.square;
    if (puzzleBoard) puzzleBoard.resize();
    document.querySelector(`#puzzle-board [data-square="${hinted}"]`)?.classList.add("hint-square");
  });
  document.getElementById("btn-puzzle-hint").addEventListener("click", showPuzzleHint);
  document.getElementById("btn-puzzle-solution").addEventListener("click", showPuzzleSolution);
}
