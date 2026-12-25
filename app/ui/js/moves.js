/* ============================================================
   REVIEW (move-by-move)
   ============================================================ */
let board = null;
let chess = null;
let currentPly = 0;

let continuationActive = false;
let continuationTimer = null;
let continuationStep = 0;
let continuationMoves = [];

/* "Variation explorer" state: the moves tried on the main board after ply `currentPly`,
   each {uci, san} plus the `answer` or the `error` of `explore`. */
let tried = [];
let exploreTurn = 0;             // the number of the last question: an older answer is dropped
let exploreDepth = 0;            // the depth asked last

function renderPlayerCards() {
  const bottomColor = orientation;
  const topColor = bottomColor === "white" ? "black" : "white";
  document.getElementById("player-bottom").innerHTML = playerCardHtml(bottomColor);
  document.getElementById("player-top").innerHTML = playerCardHtml(topColor);
}

// The Content Security Policy blocks onerror="..." attributes, and "error" does not bubble.
document.addEventListener("error", (e) => {
  if (!e.target.matches(".player-avatar img")) return;
  e.target.parentElement.classList.add("no-image");
  e.target.remove();
}, true);

function playerCardHtml(color) {
  const name = playerName(meta, color);
  const rating = color === "white" ? meta.white_rating : meta.black_rating;
  const country = color === "white" ? meta.white_country : meta.black_country;
  const avatar = color === "white" ? meta.white_avatar : meta.black_avatar;
  const chip = color === "white" ? "white-chip" : "black-chip";
  const colorLabel = color === "white" ? t("review.color_white") : t("review.color_black");
  const initial = escapeHtml(name.charAt(0).toUpperCase());
  // The avatar replaces the old empty color chip. The chip class is kept on the
  // avatar div so the existing `:has(.white-chip|.black-chip)` selectors on the
  // parent card keep working (border-left color + dark background for black).
  const image = avatar?.startsWith("https://") ? `<img src="${escapeHtml(avatar)}" alt="">` : "";
  const noImageClass = image ? "" : "no-image";
  return `
    <div class="player-avatar ${chip} ${noImageClass}">
      ${image}<span class="fallback">${initial}</span>
    </div>
    <div class="player-info">
      <div class="player-name">
        <span class="flag">${flagEmoji(country)}</span>
        <strong>${escapeHtml(name)}</strong>
        <span class="player-elo">(${rating || "—"})</span>
      </div>
      <div class="player-color-label">${colorLabel}</div>
    </div>
    <div class="player-clock" data-clock-color="${color}"></div>
  `;
}

/* Format remaining clock seconds:
   - >= 60s : "MM:SS"
   - <  60s : "SS.cc" (seconds + hundredths) */
function formatClock(seconds) {
  if (seconds === null || seconds === undefined) return "";
  if (seconds < 0) seconds = 0;
  if (seconds >= 60) {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m}:${String(s).padStart(2, "0")}`;
  }
  return seconds.toFixed(2);
}

/* Parse base time (seconds) from a chess platform time_control string. */
function initialClockSeconds(tc) {
  if (!tc) return null;
  if (tc.startsWith("1/")) return parseInt(tc.slice(2), 10) || null;  // daily
  const [base] = tc.split("+");
  return parseInt(base, 10) || null;
}

/* Compute the white/black clocks at a given ply by walking the move list. */
function clocksAtPly(ply) {
  const tc = (analysis && analysis.time_control) || meta.time_control || "";
  const initial = initialClockSeconds(tc);
  let whiteClock = initial;
  let blackClock = initial;
  for (let i = 0; i < ply; i++) {
    const m = analysis.moves[i];
    if (m.clock_after !== null && m.clock_after !== undefined) {
      if (m.color === "white") whiteClock = m.clock_after;
      else blackClock = m.clock_after;
    }
  }
  return { white: whiteClock, black: blackClock };
}

function updatePlayerClocks() {
  if (!analysis) return;
  const clocks = clocksAtPly(currentPly);
  document.querySelectorAll('[data-clock-color]').forEach((el) => {
    const c = el.getAttribute("data-clock-color");
    const s = clocks[c];
    el.textContent = formatClock(s);
  });
}

function setupBoard() {
  chess = new Chess(analysis.start_fen);
  clickSelection.board = null;  // the new board draws the squares without the selection highlight
  if (board) board.destroy();
  board = Chessboard("board", {
    position: chess.fen(),
    orientation,
    pieceTheme: "vendor/pieces/{piece}.png",
    showNotation: true,
    // Drag-and-drop active: serves the "variation explorer" (alternative moves).
    draggable: true,
    snapbackSpeed: 0,    // no snapback animation: avoids flicker on plain clicks
    onDragStart: (source, piece) => {
      // Only allow dragging pieces of the side to move. This also prevents the
      // click-to-move flow from being broken when the user clicks an enemy piece
      // as the capture target.
      if (continuationActive) return false;
      if (!chess) return false;
      if (piece[0] !== chess.turn()) return false;
      // Genuine drag of an own piece: drop any pending click-to-move selection.
      clickSelection.board = null;
      clearClickSelection("board");
    },
    onDrop: handleBoardDrop,
    onSnapEnd: () => board.position(chess.fen(), false),
  });
  installClickToMove("board", "board", () => chess, () => board, handleBoardDrop);
}

window.addEventListener("resize", () => {
  if (!board) return;
  clickSelection.board = null;  // resize() redraws the squares without the selection highlight
  board.resize();
  redrawArrowAndOverlay();
});

/* =============================================================
   CLICK-TO-MOVE (alternative to drag-and-drop)
   Works on both the main review board and the puzzle board.
   ============================================================= */
const clickSelection = { board: null, puzzle: null };

function clearClickSelection(boardId) {
  document.querySelectorAll(
    `#${boardId} .selected-square,
     #${boardId} .legal-target-square,
     #${boardId} .legal-capture-square`
  ).forEach((el) => {
    el.classList.remove("selected-square", "legal-target-square", "legal-capture-square");
  });
}

function showLegalMoves(boardId, chessRef, fromSq) {
  const fromEl = document.querySelector(`#${boardId} [data-square="${fromSq}"]`);
  if (fromEl) fromEl.classList.add("selected-square");
  const moves = chessRef.moves({ square: fromSq, verbose: true });
  for (const m of moves) {
    const toEl = document.querySelector(`#${boardId} [data-square="${m.to}"]`);
    if (!toEl) continue;
    // Captures (incl. en-passant flagged with "e") get the ring style;
    // quiet moves get the dot style.
    if (m.captured || (m.flags && m.flags.indexOf("e") !== -1)) {
      toEl.classList.add("legal-capture-square");
    } else {
      toEl.classList.add("legal-target-square");
    }
  }
}

function handleSquareClick(kind, boardId, chessRef, boardRef, dropHandler, square) {
  if (!chessRef) return;
  const piece = chessRef.get(square);
  const currentSel = clickSelection[kind];

  // No previous selection: select if the square holds a piece of the side to move.
  if (currentSel === null) {
    if (piece && piece.color === chessRef.turn()) {
      clickSelection[kind] = square;
      clearClickSelection(boardId);
      showLegalMoves(boardId, chessRef, square);
    }
    return;
  }

  // Re-click on selected square -> deselect.
  if (currentSel === square) {
    clickSelection[kind] = null;
    clearClickSelection(boardId);
    return;
  }

  // Click on another own piece -> switch selection.
  if (piece && piece.color === chessRef.turn()) {
    clickSelection[kind] = square;
    clearClickSelection(boardId);
    showLegalMoves(boardId, chessRef, square);
    return;
  }

  // Otherwise attempt to play the move via the existing drop handler.
  const isLegal = chessRef
    .moves({ square: currentSel, verbose: true })
    .some((m) => m.to === square);
  clickSelection[kind] = null;
  clearClickSelection(boardId);
  if (isLegal) {
    dropHandler(currentSel, square);
    // The drop handler updates internal state but may not sync the board
    // (e.g. when the puzzle move is the final correct one). Force-sync.
    const b = boardRef();
    if (b) b.position(chessRef.fen(), false);
  }
}

function installClickToMove(kind, boardId, chessRefFn, boardRefFn, dropHandler) {
  // chessboard.js consumes the native `click` event during its drag lifecycle,
  // so we hook into `mousedown` (the same trick used by the official chessboardjs
  // click-to-move example).
  const $b = $(`#${boardId}`);
  $b.off("mousedown.c2m");
  $b.on("mousedown.c2m", "[data-square]", function () {
    const sq = this.getAttribute("data-square");
    handleSquareClick(kind, boardId, chessRefFn(), boardRefFn, dropHandler, sq);
  });
}

/* =============================================================
   VARIATION EXPLORER
   - When the user drags a piece:
     a) if the move matches the actual game and we're NOT already in
        variation, navigate forward normally (natural UX).
     b) otherwise the move joins the tried ones: `explore` gives the eval,
        the best move from there and the class the move would have in the game.
   ============================================================= */
function handleBoardDrop(source, target) {
  if (!analysis) return "snapback";
  if (continuationActive) return "snapback"; // do not interfere with "punishment"
  if (source === target) return "snapback";

  // shortcut: no piece picker; revisit in the Phase 5 redesign
  const gameUci = !tried.length && currentPly < analysis.moves.length ? analysis.moves[currentPly].uci : "";
  const promotion = (gameUci.slice(0, 4) === source + target && gameUci[4]) || "q";
  const moveResult = chess.move({ from: source, to: target, promotion });
  if (moveResult === null) return "snapback";

  const userUci = source + target + (moveResult.promotion || "");

  // a) Match with the actual game move -> standard navigation.
  if (!tried.length && currentPly < analysis.moves.length) {
    const expected = analysis.moves[currentPly];
    if (expected.uci === userUci) {
      goToPly(currentPly + 1);
      return;
    }
  }

  // b) Variation: the move is on the board, its class follows.
  tried.push({ uci: userUci, san: moveResult.san });
  board.position(chess.fen(), false);
  exploreMove(tried.length - 1);
}

/* The answer of the core at the depth of the engine panel. The engine may start, or fail to, just now. */
async function explore(args) {
  exploreDepth = (await appSettings()).explore_depth;
  try { return await invoke("explore", { ...args, depth: exploreDepth }); }
  finally { refreshEngine(); }
}

/* Asks the core about the position after the tried move i. */
async function exploreMove(i) {
  const turn = ++exploreTurn;
  const move = tried[i];
  delete move.answer;
  delete move.error;
  showVariation();
  try {
    const answer = await explore({
      startFen: analysis.start_fen,
      moves: [...analysis.moves.slice(0, currentPly), ...tried.slice(0, i + 1)].map((m) => m.uci),
      ratings: analysis.real_elo,
    });
    if (turn !== exploreTurn) return;
    move.answer = answer;
  } catch (err) {
    if (turn !== exploreTurn) return;
    move.error = err;
  }
  showVariation();
  const left = unanswered();
  if (left >= 0) exploreMove(left);
}

/* A newer move cancels the search of the one before: the last move left without a class, else -1. */
function unanswered() {
  return tried.findLastIndex((m) => !m.answer && !m.error);
}

/* The class of a tried move: "pending" until the answer, none after an error. */
function triedClass(move) {
  if (move.answer) return move.answer.played.classification;
  return move.error ? null : "pending";
}

function triedMoveHtml(move) {
  const cls = triedClass(move);
  const tag = cls
    ? `<span class="badge-circle ${TAG_META[cls].className}" role="img" aria-label="${tagLabel(cls)}"
             title="${tagLabel(cls)}">${TAG_META[cls].symbol}</span>`
    : "";
  return `<span class="tried-move">${move.san}${tag}</span>`;
}

/* The banner, the eval bar and the board overlay of the tried moves. */
function showVariation() {
  document.getElementById("variation-banner").classList.toggle("d-none", !tried.length);
  const list = document.getElementById("variation-moves");
  list.innerHTML = tried.map(triedMoveHtml).join("");
  list.scrollLeft = list.scrollWidth;
  if (review.board) updateCurrentMoveInfo();  // the side to move changes with the tried moves
  if (!tried.length) return;

  const { answer, error } = tried[tried.length - 1];
  let badge = error ? t("variation.error", { msg: errorText(error) }) : t("variation.eval_loading");
  if (answer) {
    const cp = answer.eval_white_cp;
    if (Math.abs(cp) >= 9000) badge = t(cp > 0 ? "variation.eval_mate_w" : "variation.eval_mate_b");
    else badge = t("variation.eval_value", { value: `${cp >= 0 ? "+" : ""}${(cp / 100).toFixed(2)}` });
    setEvalBar(answer.wp_white, cp);
  }
  document.getElementById("variation-eval").textContent = badge;
  document.getElementById("variation-best").textContent =
    answer?.best_move_san ? t("variation.best", { san: answer.best_move_san }) : "";
  redrawArrowAndOverlay();
}

function leaveExplorer() {
  tried = [];
  exploreTurn++;
  showVariation();
}

/* ◀ takes the last tried move away, else it goes back in the game. */
function stepBack() {
  if (!tried.length) return goToPly(currentPly - 1);
  tried.pop();
  if (!tried.length) return goToPly(currentPly);
  exploreTurn++;
  chess.undo();
  board.position(chess.fen(), false);
  // the new last move again if it has no answer, else an earlier one still waiting for its class
  const left = tried[tried.length - 1].answer ? unanswered() : tried.length - 1;
  if (left >= 0) exploreMove(left);
  showVariation();
}

document.addEventListener("settingschange", (e) => {
  if (tried.length && e.detail.explore_depth !== exploreDepth) exploreMove(tried.length - 1);
});

document.getElementById("btn-variation-back").addEventListener("click", () => goToPly(currentPly));

function renderMovesList() {
  const list = document.getElementById("moves-list");
  list.innerHTML = "";
  const grouped = {};
  for (const m of analysis.moves) {
    if (!grouped[m.move_number]) grouped[m.move_number] = {};
    grouped[m.move_number][m.color] = m;
  }
  for (const num of Object.keys(grouped).sort((a, b) => +a - +b)) {
    const pair = grouped[num];
    for (const color of ["white", "black"]) {
      const m = pair[color];
      if (!m) continue;
      const meta_ = TAG_META[m.classification] || TAG_META.good;
      const row = document.createElement("div");
      row.className = "move-row";
      row.dataset.ply = m.ply;
      row.innerHTML = `
        <span class="move-num">${color === "white" ? num + "." : num + "..."}</span>
        <span class="move-san">${m.san}</span>
        <span class="move-tag ${meta_.className}">${meta_.symbol} ${tagLabel(m.classification)}</span>
      `;
      row.addEventListener("click", () => goToPly(m.ply));
      list.appendChild(row);
    }
  }
}

function renderAccuracy() {
  const a = analysis.accuracy || {};
  document.getElementById("accuracy-summary").textContent =
    t("review.accuracy_short", { white: a.white ?? "-", black: a.black ?? "-" });
}

/* ---------- move navigation ---------- */
function goToPly(ply) {
  stopContinuation();
  leaveExplorer();  // any "official" navigation
  currentPly = Math.max(0, Math.min(ply, analysis.moves.length));

  chess = new Chess(analysis.start_fen);
  for (let i = 0; i < currentPly; i++) {
    const m = analysis.moves[i];
    chess.move({ from: m.uci.slice(0, 2), to: m.uci.slice(2, 4), promotion: m.uci[4] });
  }
  board.position(chess.fen(), false);

  highlightActiveRow();
  updateCurrentMoveInfo();
  updateCommentary();
  updateEvalBar();
  updatePlayerClocks();
  setTimeout(redrawArrowAndOverlay, 30);
}

function highlightActiveRow() {
  document.querySelectorAll(".move-row").forEach((r) => r.classList.remove("active"));
  if (currentPly > 0) {
    const row = document.querySelector(`.move-row[data-ply="${currentPly}"]`);
    if (row) {
      row.classList.add("active");
      // only the list moves: scrollIntoView would scroll the page too, away from the board on a phone
      const list = byId("moves-list");
      const [r, l] = [row.getBoundingClientRect(), list.getBoundingClientRect()];
      const top = r.top < l.top ? r.top - l.top : Math.max(0, r.bottom - l.bottom);
      list.scrollBy({ top, behavior: "smooth" });
    }
  }
}

function updateCurrentMoveInfo() {
  const box = document.getElementById("current-move-info");
  if (currentPly === 0) {
    // on the free board who moves is what one needs to know, the tried moves included
    const key = !review.board ? "review.initial_position"
      : chess.turn() === "b" ? "board.black_moves" : "board.white_moves";
    box.innerHTML = `<em>${t(key)}</em>`;
    return;
  }
  const m = analysis.moves[currentPly - 1];
  const meta_ = TAG_META[m.classification] || TAG_META.good;
  const bestNotice = m.is_best
    ? t("review.best_played")
    : t("review.best_was", { san: m.best_move_san, drop: (m.wp_drop * 100).toFixed(1) });
  box.innerHTML = `
    <div>
      <span class="badge ${meta_.className}">${meta_.symbol} ${tagLabel(m.classification)}</span>
      <strong class="ms-2">${m.move_number}${m.color === "white" ? "." : "..."} ${m.san}</strong>
    </div>
    <div class="small mt-1">${bestNotice}</div>
  `;
}

/* ---------- COMMENTARY + PV CONTINUATION ---------- */
function updateCommentary() {
  const wrap = document.getElementById("move-commentary");
  const text = document.getElementById("commentary-text");
  const btnShow = document.getElementById("btn-show-continuation");
  const btnStop = document.getElementById("btn-stop-continuation");
  setContinuationStatus(() => "");
  btnStop.classList.add("d-none");

  if (currentPly === 0) {
    wrap.classList.add("d-none");
    return;
  }

  const m = analysis.moves[currentPly - 1];
  if (!ERRORS.has(m.classification)) {
    wrap.classList.add("d-none");
    return;
  }

  say(text, () => renderTacticalComment(m.comment));
  wrap.classList.remove("d-none");
  // The "punishment" uses the PV after the played move (refutation line).
  btnShow.classList.toggle("d-none", !m.pv_after_uci.length);
}

document.getElementById("btn-show-continuation").addEventListener("click", () => {
  startContinuation();
});

document.getElementById("btn-stop-continuation").addEventListener("click", () => {
  stopContinuation();
  goToPly(currentPly);
});

function setContinuationStatus(text) {
  say(document.getElementById("continuation-status"), text);
}

function startContinuation() {
  const m = analysis.moves[currentPly - 1];
  goToPly(currentPly);  // the punishment PV starts AFTER the played move, out of the explorer
  continuationActive = true;
  continuationMoves = m.pv_after_uci.slice(0, 6);
  continuationStep = 0;

  document.getElementById("btn-show-continuation").classList.add("d-none");
  document.getElementById("btn-stop-continuation").classList.remove("d-none");
  setContinuationStatus(() => t("review.cont_playing"));

  playNextContinuationStep();
}

function playNextContinuationStep() {
  if (!continuationActive) return;
  if (continuationStep >= continuationMoves.length) {
    setContinuationStatus(() => t("review.cont_end", { total: continuationMoves.length }));
    return;
  }
  const uci = continuationMoves[continuationStep++];
  const moveObj = { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] };
  const result = chess.move(moveObj);
  if (!result) {
    setContinuationStatus(() => t("review.cont_diverge"));
    return;
  }
  board.position(chess.fen(), true);
  const step = { n: continuationStep, total: continuationMoves.length, san: result.san };
  setContinuationStatus(() => t("review.cont_step", step));
  continuationTimer = setTimeout(playNextContinuationStep, 1100);
}

function stopContinuation() {
  continuationActive = false;
  if (continuationTimer) {
    clearTimeout(continuationTimer);
    continuationTimer = null;
  }
  document.getElementById("btn-stop-continuation").classList.add("d-none");
}

/* ---------- eval bar ---------- */
function setEvalBar(wpWhite, evalWhiteCp) {
  document.getElementById("eval-bar-white").style.height = `${(wpWhite * 100).toFixed(1)}%`;
  let label;
  if (Math.abs(evalWhiteCp) >= 9000) {
    label = evalWhiteCp > 0 ? "M+" : "M-";
  } else {
    const pawns = (evalWhiteCp / 100).toFixed(1);
    label = (evalWhiteCp >= 0 ? "+" : "") + pawns;
  }
  document.getElementById("eval-bar-text").textContent = label;
}

function updateEvalBar() {
  const m = analysis.moves[currentPly - 1];
  const start = analysis.start;  // a free position comes with its evaluation
  setEvalBar(m ? m.wp_white_after : start?.wp_white ?? 0.5, m ? m.eval_white_cp : start?.eval_white_cp ?? 0);
}

/* ---------- overlay tag + best-move arrow ---------- */
function clearOverlay() {
  document.querySelectorAll(".square-tag-overlay").forEach((n) => n.remove());
  document.querySelectorAll("#board .last-move-square").forEach((n) =>
    n.classList.remove("last-move-square"));
  const svg = document.getElementById("arrow-layer");
  svg.querySelectorAll("line, polygon").forEach((n) => n.remove());
}

function redrawArrowAndOverlay() {
  clearOverlay();
  if (continuationActive) return;
  const trying = tried[tried.length - 1];
  const m = trying || analysis.moves[currentPly - 1];
  if (!m) {
    const best = analysis.start?.best_move_uci;  // only a free position comes with one
    if (best) drawArrow(best.slice(0, 2), best.slice(2, 4));
    return;
  }
  highlightLastMove(m.uci.slice(0, 2), m.uci.slice(2, 4));
  drawTagOverlay(m.uci.slice(2, 4), trying ? triedClass(trying) : m.classification);
  // Game move: what should have been played instead of an error. Tried move: the best move from here.
  const arrow = trying ? trying.answer?.best_move_uci
    : ERRORS.has(m.classification) && m.best_move_uci;
  if (arrow) drawArrow(arrow.slice(0, 2), arrow.slice(2, 4));
}

function highlightLastMove(fromSq, toSq) {
  for (const sq of [fromSq, toSq]) {
    const sqEl = document.querySelector(`#board .square-${sq}`);
    if (sqEl) sqEl.classList.add("last-move-square");
  }
}

function drawTagOverlay(square, classification) {
  const meta_ = TAG_META[classification];
  if (!meta_) return;
  const sqEl = document.querySelector(`#board .square-${square}`);
  if (!sqEl) return;
  const overlay = document.createElement("div");
  overlay.className = `square-tag-overlay ${meta_.className}`;
  overlay.textContent = meta_.symbol;
  overlay.title = tagLabel(classification);
  sqEl.appendChild(overlay);
}

function drawArrow(fromSq, toSq) {
  const svg = document.getElementById("arrow-layer");
  const [fx, fy] = squareToCenter(fromSq);
  const [tx, ty] = squareToCenter(toSq);
  const ns = "http://www.w3.org/2000/svg";
  const line = document.createElementNS(ns, "line");
  line.setAttribute("x1", fx); line.setAttribute("y1", fy);
  line.setAttribute("x2", tx); line.setAttribute("y2", ty);
  line.setAttribute("stroke", "#1976d2");
  line.setAttribute("stroke-width", "2.2");
  line.setAttribute("stroke-linecap", "round");
  line.setAttribute("opacity", "0.85");
  line.setAttribute("marker-end", "url(#arrowhead)");
  svg.appendChild(line);
}

function squareToCenter(square) {
  const file = square.charCodeAt(0) - "a".charCodeAt(0);
  const rank = parseInt(square[1], 10) - 1;
  let col = file, rowFromTop = 7 - rank;
  if (orientation === "black") { col = 7 - file; rowFromTop = rank; }
  return [col * 12.5 + 6.25, rowFromTop * 12.5 + 6.25];
}

/* ---------- buttons / keyboard ---------- */
document.getElementById("btn-prev").addEventListener("click", stepBack);
document.getElementById("btn-next").addEventListener("click", () => goToPly(currentPly + 1));
document.getElementById("btn-start").addEventListener("click", () => goToPly(0));
document.getElementById("btn-end").addEventListener("click", () => goToPly(analysis.moves.length));
document.getElementById("btn-flip").addEventListener("click", () => {
  orientation = orientation === "white" ? "black" : "white";
  clickSelection.board = null;  // orientation() redraws the squares without the selection highlight
  board.orientation(orientation);
  renderPlayerCards();
  setTimeout(redrawArrowAndOverlay, 30);
});

function backToSummary() {
  stopContinuation();
  showScreen("summary");
}
// on the free board it goes back to the composition: there the wide bar has no arrow
document.getElementById("btn-back-summary").addEventListener("click", () => goBack());

document.addEventListener("keydown", (e) => {
  if (!analysis || !chess || e.target.matches("select")) return;  // in a list the arrows pick an option
  if (byId("moves").hidden || document.querySelector("dialog[open]")) return;
  if (e.key === "ArrowLeft")  stepBack();
  // no game to go on with on the free board: it would only drop the tried moves
  if (e.key === "ArrowRight" && !review.board) goToPly(currentPly + 1);
});

document.addEventListener("langchange", () => {
  if (!board) return;  // never opened
  if (!review.board) {
    renderPlayerCards();
    renderMovesList();
    renderAccuracy();
    updatePlayerClocks();
    highlightActiveRow();
  }
  updateCurrentMoveInfo();
  if (tried.length) showVariation();
  else redrawArrowAndOverlay();
});
