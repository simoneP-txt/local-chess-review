/* ==========================================
   Review - full flow:
   1) SUMMARY screen (chart + stats + phases)
   2) Move-by-move REVIEW screen with commentary and PV continuation

   Bilingual UI (IT default, EN optional). All user-facing strings come from
   i18n.js via t(...). Tactical comments returned by the analyzer use
   structured keys + params and are rendered locally with the current language.
   ========================================== */

// {id, account, depth?} from the list: with a depth the game is analyzed, without the saved review opens.
// {board: true} is the free board: a position composed here, then explored as a game without moves.
// {puzzles: true} is the puzzle card alone.
const review = JSON.parse(sessionStorage.getItem("review"));

let board = null;
let chess = null;
let analysis = null;
let meta = null;
let currentPly = 0;
let orientation = "white";
let wpChart = null;

let continuationActive = false;
let continuationTimer = null;
let continuationStep = 0;
let continuationMoves = [];

/* "Variation explorer" state: the moves tried on the main board after ply `currentPly`,
   each {uci, san} plus the `answer` or the `error` of `explore`. */
let tried = [];
let exploreTurn = 0;             // the number of the last question: an older answer is dropped
let settings = { explore_depth: 15 };  // replaced by what `settings` answers

/* Puzzle card state */
let puzzleBoard = null;
let puzzleChess = null;
let puzzleData = null;           // {id, fen, moves: [], rating, themes, elo}
let puzzleStep = 0;              // index in the moves sequence
let puzzleSolved = false;        // all the moves are on the board
let puzzleDecided = false;       // won or lost: from here on it is practice
let puzzleSeconds = 0;           // the player's thinking time before this turn
let puzzleTurnStart = 0;
let puzzleTimer = null;          // the pending setup, reply or solution move

/* Classification labels: symbol stays language-independent, label is
   resolved via i18n at render time. */
/* The order of the move-counts table. color: the chart dots, as the tag-* CSS classes. */
const TAG_META = {
  brilliant:  { symbol: "‼",  className: "tag-brilliant",  color: "#1ba1a1" },
  great:      { symbol: "!",  className: "tag-great",      color: "#5b9be0" },
  best:       { symbol: "★",  className: "tag-best",       color: "#81b64c" },
  excellent:  { symbol: "👍", className: "tag-excellent",  color: "#95c771" },
  good:       { symbol: "✓",  className: "tag-good",       color: "#a3a3a3" },
  book:       { symbol: "📖", className: "tag-book",       color: "#b58863" },
  forced:     { symbol: "□",  className: "tag-forced",     color: "#6b7a8f" },
  inaccuracy: { symbol: "?!", className: "tag-inaccuracy", color: "#f7c12a" },
  mistake:    { symbol: "?",  className: "tag-mistake",    color: "#e58a3a" },
  miss:       { symbol: "❌", className: "tag-miss",       color: "#d36e52" },
  blunder:    { symbol: "??", className: "tag-blunder",    color: "#ca3431" },
  pending:    { symbol: "?",  className: "tag-pending"    },  // a tried move still being searched
};
function tagLabel(cls) { return t(`tag.${cls}`); }

const ERRORS = new Set(["inaccuracy", "mistake", "blunder", "miss"]);

/* The core's tactical comment, {key, params}, in the chosen language. */
function renderTacticalComment({ key, params }) {
  return t(`comment.${key}`, { ...params, piece: t(`piece.${params.piece}`) });
}

/* =============================================================
   PROGRESS of the analysis, as `analyze` reports it on its channel
   ============================================================= */
function setProgress(share) {
  document.getElementById("loading-progress-bar").style.width = `${(share * 100).toFixed(1)}%`;
}
function showProgress({ step, done, total }) {
  if (step === "ply") return;  // one a move, nothing to show on this waiting page
  // the counter stays: the sentence shows with the notice, hidden by the CSS until then
  if (step === "unsaved") return document.getElementById("review-unsaved").classList.remove("d-none");
  if (step === "searching") setProgress(done / total);
  setLoadingStatus(t(step === "searching" ? "review.counter" : `review.${step}`, { done, total }));
}
function setLoadingStatus(msg) {
  const el = document.getElementById("loading-status");
  if (el) {
    el.textContent = msg;
    el.title = msg;  // the full text, since the CSS clamps it to two lines
  }
}

/* =============================================================
   PUZZLES (Lichess), during the analysis or alone
   - `puzzle` gives one near the player's Elo, `save_puzzle` moves the Elo
   - FEN: position BEFORE the opponent's "setup" move
   - moves[0] = setup (auto-play), then alternating: user, opponent, user...
   ============================================================= */
function showPuzzleError(err) {
  setPuzzleStatus(err.key === "error.puzzle_db"
    ? t("puzzle.db_missing") : t("puzzle.error", { msg: errorText(err) }), "error");
}

function showPuzzleElo(elo, change) {
  const el = document.getElementById("puzzle-elo");
  const sign = change > 0 ? "+" : change < 0 ? "−" : "";
  el.textContent = t("puzzle.elo", { elo }) + (change === undefined ? "" : ` (${sign}${Math.abs(change)})`);
  el.className = { "+": "puzzle-status-ok", "−": "puzzle-status-error" }[sign] ?? "";
}

async function loadPuzzle() {
  const newButton = document.getElementById("btn-puzzle-new");
  newButton.disabled = true;
  setPuzzleStatus(t("puzzle.loading"), "info");

  try {
    const next = await invoke("puzzle");
    // no Elo yet: the player chooses the level first
    document.getElementById("puzzle-start").classList.toggle("d-none", next !== null);
    document.getElementById("puzzle-play").classList.toggle("d-none", next === null);
    if (next === null) return setPuzzleStatus("", "info");
    puzzleData = next;
    puzzleStep = 0;
    puzzleSolved = false;
    puzzleDecided = false;
    puzzleSeconds = 0;
    showPuzzleElo(next.elo);
    document.getElementById("puzzle-rating").textContent = t("puzzle.rating", next);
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
      userColor === "white" ? t("puzzle.your_turn_white") : t("puzzle.your_turn_black"),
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
    setPuzzleStatus(t("puzzle.wrong"), "error");
    decidePuzzle();
    return "snapback";
  }

  puzzleStep++;
  clearPuzzleHint();

  // Unless it is mate, the opponent replies automatically if there are more moves in the sequence.
  if (!isMate && puzzleStep < puzzleData.moves.length) {
    puzzleSeconds += (performance.now() - puzzleTurnStart) / 1000;
    setPuzzleStatus(t("puzzle.correct"), "ok");
    puzzleTimer = setTimeout(() => {
      playPuzzleMove();
      puzzleTurnStart = performance.now();
      setPuzzleStatus(t("puzzle.continue"), "info");
    }, 600);
  } else {
    puzzleSolved = true;
    setPuzzleStatus(t(puzzleDecided ? "puzzle.finished" : "puzzle.solved"), "ok");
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
  setPuzzleStatus(t("puzzle.hint", { square }), "info");
  decidePuzzle();
}

function showPuzzleSolution() {
  clearTimeout(puzzleTimer);  // a pending reply: it is the first move played here
  puzzleSolved = true;        // the board takes no more moves
  clickSelection.puzzle = null;
  clearClickSelection("puzzle-board");
  clearPuzzleHint();
  document.getElementById("btn-puzzle-solution").classList.add("d-none");
  setPuzzleStatus(t("puzzle.solution"), "info");
  const next = () => {
    playPuzzleMove();
    if (puzzleStep < puzzleData.moves.length) puzzleTimer = setTimeout(next, 900);
  };
  next();
}

function setPuzzleStatus(msg, kind) {
  const el = document.getElementById("puzzle-status");
  if (!el) return;
  el.textContent = msg;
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

/* ---------- bootstrap ---------- */
async function init() {
  if (!review) {
    window.location.href = "index.html";
    return;
  }
  onBackButton(goBack);
  bindExplorer();
  if (review.board) return openFreeBoard();
  if (review.puzzles) {
    document.getElementById("loading").classList.add("only-puzzles");
    document.querySelector(".puzzle-card h6").dataset.i18n = "puzzle.btn";  // applied when the page is ready
    bindPuzzleControls();
    return loadPuzzle();
  }
  if (review.depth) {
    // The puzzle starts first, so it stays playable if the game or the analysis fails.
    bindPuzzleControls();
    loadPuzzle();   // not awaited: runs in parallel with the analysis
  } else {
    document.getElementById("loading").classList.add("reopening");
  }
  const onProgress = new window.__TAURI__.core.Channel();
  onProgress.onmessage = showProgress;
  try {
    meta = await invoke("game", { id: review.id, account: review.account });

    const date = new Date(meta.ended_at * 1000).toLocaleDateString(getCurrentLang());
    document.getElementById("game-title").textContent =
      `${playerName(meta, "white")} (${t("review.color_white")[0]}) vs ` +
      `${playerName(meta, "black")} (${t("review.color_black")[0]}) · ${date}`;
    orientation = meta.user_color;

    if (!review.depth) {
      ({ analysis } = await invoke("saved_review", { id: review.id }));
      showSummary();
      return;
    }
    analysis = await invoke("analyze", { id: review.id, depth: review.depth, onProgress });
    setProgress(1);
    // No screen change: the user may be in the middle of a puzzle. The notice
    // stays until they open the review or dismiss it.
    document.getElementById("loading-status").classList.add("d-none");
    document.getElementById("review-ready").classList.remove("d-none");
  } catch (err) {
    onProgress.onmessage = () => {};  // a late message must not replace the error
    setProgress(1);
    const bar = document.getElementById("loading-progress-bar");
    bar.classList.replace("bg-primary", "bg-danger");
    setLoadingStatus(errorText(err));
    document.getElementById("loading-status").classList.add("loading-error");
  }
}

document.getElementById("btn-open-review").addEventListener("click", showSummary);

document.getElementById("btn-dismiss-ready").addEventListener("click", () => {
  document.getElementById("review-ready").classList.add("dismissed");
});

/* ============================================================
   SUMMARY
   ============================================================ */
function showSummary() {
  document.getElementById("loading").classList.add("d-none");
  document.getElementById("main").classList.add("d-none");
  document.getElementById("summary-screen").classList.remove("d-none");

  // the card's ratings: analysis.real_elo is converted to the Chess.com scale
  document.getElementById("summary-white-name").textContent = playerName(meta, "white");
  document.getElementById("summary-black-name").textContent = playerName(meta, "black");
  document.getElementById("summary-white-meta").innerHTML =
    `${flagEmoji(meta.white_country)} Elo ${meta.white_rating || "—"}`;
  document.getElementById("summary-black-meta").innerHTML =
    `Elo ${meta.black_rating || "—"} ${flagEmoji(meta.black_country)}`;

  document.getElementById("summary-white-accuracy").textContent = analysis.accuracy.white.toFixed(1);
  document.getElementById("summary-black-accuracy").textContent = analysis.accuracy.black.toFixed(1);
  document.getElementById("summary-white-elo").textContent = analysis.performance_elo.white;
  document.getElementById("summary-black-elo").textContent = analysis.performance_elo.black;
  document.getElementById("summary-scale").classList.toggle("d-none", meta.site !== "lichess");

  renderPhases();
  renderMoveStats();
  renderChart();
}

function renderPhases() {
  const target = document.getElementById("phases-rows");
  target.innerHTML = "";
  const phases = analysis.phases || {};
  const phaseLabels = {
    opening:    t("summary.phase_opening"),
    middlegame: t("summary.phase_middlegame"),
    endgame:    t("summary.phase_endgame"),
  };
  for (const phaseKey of ["opening", "middlegame", "endgame"]) {
    const ph = phases[phaseKey] || {};
    const w = ph.white || {};
    const b = ph.black || {};

    const icon = (label) => label
      ? `<span class="phase-icon ${TAG_META[label].className}" title="${tagLabel(label)}">${TAG_META[label].symbol}</span>`
      : `<span class="phase-icon empty">—</span>`;

    const row = document.createElement("div");
    row.className = "phase-row";
    row.innerHTML = `
      <div>${icon(w.label)}</div>
      <div class="phase-name">${phaseLabels[phaseKey]}</div>
      <div>${icon(b.label)}</div>
    `;
    target.appendChild(row);
  }
}

function renderMoveStats() {
  const target = document.getElementById("moves-stats");
  target.innerHTML = "";
  const counts = analysis.move_counts;

  for (const cls of Object.keys(TAG_META)) {
    const w = counts.white[cls] || 0;
    const b = counts.black[cls] || 0;
    if (w === 0 && b === 0) continue;
    const meta_ = TAG_META[cls];
    const row = document.createElement("div");
    row.className = "stat-move-row";
    row.innerHTML = `
      <div class="stat-move-count white-bg">${w}</div>
      <div class="stat-move-tag">
        <span class="badge-circle ${meta_.className}">${meta_.symbol}</span>
        <span>${tagLabel(cls)}</span>
      </div>
      <div class="stat-move-count black-bg">${b}</div>
    `;
    target.appendChild(row);
  }
}

/* ============================================================
   EVAL CHART (split area chart)
   ============================================================ */
function renderChart() {
  if (wpChart) { wpChart.destroy(); wpChart = null; }

  const labels = [0, ...analysis.wp_series.map((p) => p.ply)];
  const values = [50, ...analysis.wp_series.map((p) => p.wp_white)];
  const dotColors = ["transparent", ...analysis.wp_series.map((p) => TAG_META[p.classification]?.color || "#888")];
  const dotRadii = [0, ...analysis.wp_series.map((p) =>
    ["blunder", "mistake", "miss", "brilliant", "great"].includes(p.classification) ? 5 : 3.2
  )];

  const ctx = document.getElementById("wp-chart").getContext("2d");

  // Plugin that draws the clean zero line (50%) at the chart center.
  const zeroLinePlugin = {
    id: "zeroLine",
    beforeDatasetsDraw(chart) {
      const { ctx, chartArea, scales } = chart;
      if (!chartArea) return;
      const y = scales.y.getPixelForValue(50);
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(chartArea.left, y);
      ctx.lineTo(chartArea.right, y);
      ctx.strokeStyle = "rgba(180,180,180,0.55)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    },
  };

  wpChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "WP White",
        data: values,
        borderColor: "rgba(180,180,180,0.85)",
        borderWidth: 1.2,
        tension: 0.18,
        pointRadius: dotRadii,
        pointHoverRadius: 7,
        pointBackgroundColor: dotColors,
        pointBorderColor: "#ffffff",
        pointBorderWidth: 1,
        // Two-color fill: solid WHITE above 50%, dark/black BELOW.
        fill: {
          target: { value: 50 },
          above: "rgba(245,243,238,0.96)",
          below: "rgba(20,18,16,0.96)",
        },
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 4, bottom: 4, left: 2, right: 2 } },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const idx = ctx.dataIndex;
              if (idx === 0) return t("review.initial_position");
              const p = analysis.wp_series[idx - 1];
              const sym = TAG_META[p.classification]?.symbol || "";
              return `Ply ${p.ply} (${p.color === "white" ? "W" : "B"}): WP ${p.wp_white}% · ${sym} ${tagLabel(p.classification)}`;
            },
          },
        },
      },
      scales: {
        // No grid, no ticks. The zero line is drawn by the plugin.
        y: { min: 0, max: 100, display: false, grid: { display: false } },
        x: { display: false, grid: { display: false } },
      },
    },
    plugins: [zeroLinePlugin],
  });
}

document.getElementById("btn-start-review").addEventListener("click", () => {
  document.getElementById("summary-screen").classList.add("d-none");
  document.getElementById("main").classList.remove("d-none");
  setupBoard();
  renderPlayerCards();
  renderMovesList();
  renderAccuracy();
  goToPly(0);
  setTimeout(() => board.resize(), 50);
});

/* ============================================================
   REVIEW (move-by-move)
   ============================================================ */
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

/* Asks the core about the position after the tried move i. */
async function exploreMove(i) {
  const turn = ++exploreTurn;
  const move = tried[i];
  delete move.answer;
  delete move.error;
  showVariation();
  try {
    const answer = await invoke("explore", {
      startFen: analysis.start_fen,
      moves: [...analysis.moves.slice(0, currentPly), ...tried.slice(0, i + 1)].map((m) => m.uci),
      ratings: analysis.real_elo,
      depth: settings.explore_depth,
    });
    if (turn !== exploreTurn) return;
    move.answer = answer;
  } catch (err) {
    if (turn !== exploreTurn) return;
    move.error = errorText(err);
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
  let badge = error ? t("variation.error", { msg: error }) : t("variation.eval_loading");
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

function bindExplorer() {
  const depth = document.getElementById("explore-depth");
  for (let n = 10; n <= 22; n++) depth.add(new Option(n, n));
  depth.value = settings.explore_depth;
  depth.addEventListener("change", () => {
    settings.explore_depth = Number(depth.value);
    invoke("save_settings", { settings }).catch(() => {});  // not saved: it still holds on this page
    if (tried.length) exploreMove(tried.length - 1);
  });
  invoke("settings").then((saved) => {
    settings = saved;
    depth.value = saved.explore_depth;
  }).catch(() => {});  // the default depth
}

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
  const status = document.getElementById("continuation-status");
  status.textContent = "";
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

  text.textContent = renderTacticalComment(m.comment);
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

function startContinuation() {
  const m = analysis.moves[currentPly - 1];
  goToPly(currentPly);  // the punishment PV starts AFTER the played move, out of the explorer
  continuationActive = true;
  continuationMoves = m.pv_after_uci.slice(0, 6);
  continuationStep = 0;

  document.getElementById("btn-show-continuation").classList.add("d-none");
  document.getElementById("btn-stop-continuation").classList.remove("d-none");
  document.getElementById("continuation-status").textContent = t("review.cont_playing");

  playNextContinuationStep();
}

function playNextContinuationStep() {
  if (!continuationActive) return;
  if (continuationStep >= continuationMoves.length) {
    document.getElementById("continuation-status").textContent =
      t("review.cont_end", { total: continuationMoves.length });
    return;
  }
  const uci = continuationMoves[continuationStep++];
  const moveObj = { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] };
  const result = chess.move(moveObj);
  if (!result) {
    document.getElementById("continuation-status").textContent = t("review.cont_diverge");
    return;
  }
  board.position(chess.fen(), true);
  document.getElementById("continuation-status").textContent =
    t("review.cont_step", { n: continuationStep, total: continuationMoves.length, san: result.san });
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
  document.getElementById("main").classList.add("d-none");
  document.getElementById("summary-screen").classList.remove("d-none");
}
document.getElementById("btn-back-summary").addEventListener("click", backToSummary);

/* The arrow and Android's back button: from the moves to the summary (on the free board, to the
   composition), else to the list. An analysis still running is cancelled by the list, when it opens. */
function goBack() {
  if (document.getElementById("main").classList.contains("d-none")) window.location.href = "index.html";
  else if (review.board) backToEditor();
  else backToSummary();
}
document.getElementById("btn-back-nav").addEventListener("click", (e) => {
  e.preventDefault();
  goBack();
});

document.addEventListener("keydown", (e) => {
  if (!analysis || !chess || e.target.matches("select")) return;  // in a list the arrows pick an option
  if (document.getElementById("main").classList.contains("d-none")) return;  // no board on screen
  if (e.key === "ArrowLeft")  stepBack();
  // no game to go on with on the free board: it would only drop the tried moves
  if (e.key === "ArrowRight" && !review.board) goToPly(currentPly + 1);
});

/* =============================================================
   FREE BOARD: the position editor. "Explore" then runs the review screen on the composed
   position, as on a game without moves.
   ============================================================= */
const NO_RATINGS = { white: null, black: null };
const CASTLING = { K: ["e1", "h1"], Q: ["e1", "a1"], k: ["e8", "h8"], q: ["e8", "a8"] };  // homes of king and rook
const NO_EXTRA = ["-", "0", "1"];  // en passant and move counters: only a pasted or saved FEN has others
const PIECE_NAMES = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight", P: "pawn" };

let editor = null;               // its chessboard, with the two trays
let tool = null;                 // the piece picked in a tray ("wK", ...), "erase" or nothing
let rights = new Set("KQkq");    // the castling rights wanted: only those with king and rook at home count
let extra = NO_EXTRA;
let cursor = "e1";               // the square the keyboard is on
let composed = "";               // the FEN of the editor as it is

const byId = (id) => document.getElementById(id);
const radio = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
const setRadio = (name, value) => { document.querySelector(`input[name="${name}"][value="${value}"]`).checked = true; };
const castleBoxes = () => [...document.querySelectorAll("#castling input")];

function showEditorStatus(text, isError = false) {
  byId("editor-status").textContent = text;
  byId("editor-status").classList.toggle("loading-error", isError);
}

/* Everything that follows from the pieces, the side to move and the view. */
function refreshEditor(position = editor.position()) {
  for (const box of castleBoxes()) {
    const color = box.value === box.value.toUpperCase() ? "w" : "b";
    const [king, rook] = CASTLING[box.value];
    box.disabled = position[king] !== `${color}K` || position[rook] !== `${color}R`;
    box.checked = !box.disabled && rights.has(box.value);
  }
  const castling = castleBoxes().filter((box) => box.checked).map((box) => box.value).join("") || "-";
  composed = [Chessboard.objToFen(position), radio("turn"), castling, ...extra].join(" ");
  byId("fen").value = composed;
  sessionStorage.setItem("board", JSON.stringify({ fen: composed, blackView: radio("view") === "black" }));
  exploreTurn++;  // a check still on its way is about another position
  showEditorStatus("");
  decorateEditor(position);
}

/* chessboard.js draws plain elements: names, keyboard and the picked piece are added here,
   again after every redraw of the squares. */
function decorateEditor(position = editor.position()) {
  const label = (piece) => `${t(`piece.${PIECE_NAMES[piece[1]]}`)}, ${
    t(piece[0] === "w" ? "review.color_white" : "review.color_black").toLowerCase()}`;
  for (const el of document.querySelectorAll("#editor-board [data-square]")) {
    const name = el.dataset.square;
    el.tabIndex = name === cursor ? 0 : -1;  // one tab stop for the board, the arrows move it
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", position[name] ? `${name}, ${label(position[name])}` : name);
  }
  for (const img of document.querySelectorAll("#editor-board [class*=spare-pieces] img")) {
    img.tabIndex = 0;
    img.setAttribute("role", "button");
    img.setAttribute("aria-label", label(img.dataset.piece));
    img.setAttribute("aria-pressed", img.dataset.piece === tool);
  }
  byId("btn-eraser").setAttribute("aria-pressed", tool === "erase");
  byId("btn-eraser").classList.toggle("active", tool === "erase");
}

function pickTool(picked) {
  tool = picked;
  decorateEditor();
}

/* A tap on a square: the picked piece goes there, or leaves if it is there already. */
function applyTool(square) {
  if (!tool) return;
  const position = editor.position();
  if (tool === "erase" || position[square] === tool) delete position[square];
  else position[square] = tool;
  editor.position(position, false);
}

/* Puts a FEN, whole or only its first fields, on the editor; false if it cannot be read. */
function loadFen(text) {
  const [placement, turn = "w", castling = "-", ep = "-", half = "0", full = "1", ...more] = text.trim().split(/\s+/);
  const fields = [placement, turn, castling, ep, half, full === "0" ? "1" : full];  // some tools write 0
  if (more.length || !new Chess().validate_fen(fields.join(" ")).valid) return false;
  editor.position(placement, false);
  setRadio("turn", turn);
  rights = new Set(castling);
  extra = fields.slice(3);
  refreshEditor();
  return true;
}

/* The FEN field may say something the board does not show yet, or cannot. */
function applyFenField() {
  const text = byId("fen").value;
  const accepted = text.trim() === composed || loadFen(text);
  showEditorStatus(accepted ? "" : t("error.invalid_position"), !accepted);
  return accepted;
}

/* The core says whether the position can be played: its answer is also the evaluation. */
async function explorePosition() {
  if (!applyFenField()) return;
  const fen = composed;
  const turn = ++exploreTurn;
  showEditorStatus(t("common.loading"));
  try {
    const start = await invoke("explore",
      { startFen: fen, moves: [], ratings: NO_RATINGS, depth: settings.explore_depth });
    if (turn !== exploreTurn) return;
    analysis = { start_fen: fen, start, moves: [], real_elo: NO_RATINGS };
  } catch (err) {
    if (turn === exploreTurn) showEditorStatus(errorText(err), true);
    return;
  }
  showEditorStatus("");
  orientation = radio("view");
  byId("editor").classList.add("d-none");
  byId("main").classList.remove("d-none");
  setupBoard();
  goToPly(0);
  byId("btn-prev").focus();  // the button that had it is hidden now
  setTimeout(() => board.resize(), 50);
}

function backToEditor() {
  leaveExplorer();
  byId("main").classList.add("d-none");
  byId("editor").classList.remove("d-none");
  editor.resize();  // the window may have changed while it was hidden
  refreshEditor();
}

function showPositions(positions) {
  byId("saved").classList.toggle("d-none", !positions.length);
  byId("saved-list").replaceChildren(...positions.map((saved, index) => {
    const name = saved.name || new Date(saved.created_at * 1000).toLocaleDateString(getCurrentLang());
    const row = document.createElement("li");
    row.className = "d-flex gap-2";
    const open = document.createElement("button");
    open.className = "btn btn-outline-light saved-open";
    open.textContent = name;
    open.addEventListener("click", () => {
      setRadio("view", saved.black_view ? "black" : "white");
      editor.orientation(radio("view"));
      loadFen(saved.fen);
      byId("editor-board").scrollIntoView({ block: "nearest" });  // on a phone the list is far below
    });
    const remove = document.createElement("button");
    remove.className = "btn btn-outline-light";
    remove.textContent = "✕";
    remove.setAttribute("aria-label", t("board.delete", { name }));
    remove.addEventListener("click", async () => {
      if (!(await askPositions("delete_position", { id: saved.id }))) return;
      // the row is gone: the next one, else the one before, else the save button
      const rows = document.querySelectorAll("#saved-list .saved-open");
      (rows[index] || rows[rows.length - 1] || byId("btn-save")).focus();
    });
    row.append(open, remove);
    return row;
  }));
}

/* The three commands of the saved positions answer with the whole list; true when it came. */
async function askPositions(command, args) {
  const asked = composed;  // the status belongs to the position on the board when asking
  try {
    showPositions(await invoke(command, args));
    if (asked === composed) showEditorStatus("");
    return true;
  } catch (err) {
    if (asked === composed) showEditorStatus(errorText(err), true);
    return false;
  }
}

function openFreeBoard() {
  document.body.classList.add("free-board");
  byId("move-panel").append(byId("variation-banner"));  // there is no list of moves to stand above
  meta = {};  // no players, no clocks
  byId("loading").classList.add("d-none");
  byId("editor").classList.remove("d-none");
  byId("game-title").textContent = t("board.btn");
  byId("btn-variation-back").dataset.i18n = "board.btn_back";  // applied when the page is ready
  let pressed = null;  // the square a tap began on
  editor = Chessboard("editor-board", {
    position: "start",
    sparePieces: true,
    dropOffBoard: "trash",
    pieceTheme: "vendor/pieces/{piece}.png",
    showNotation: true,
    snapbackSpeed: 0,
    snapSpeed: 0,  // a redraw under a finger that just came down would lose the end of its drag
    onChange: (_, position) => {  // editor.position() still answers the old one here
      extra = NO_EXTRA;
      refreshEditor(position);
    },
    onDragMove: (square, _, source) => {
      if (square !== source) pressed = null;  // left its square: not a tap, even if it comes back
    },
    onDrop: (source, target, piece) => {
      // pressed and released on the tray, without reaching the board: the piece is picked
      if (source === "spare" && target === "offboard") pickTool(piece);
      if (source === target) return "snapback";  // a tap: applyTool has it
    },
  });

  // Taps by pointer events: chessboard.js takes the click, and a finger also raises mouse events.
  byId("editor-board").addEventListener("pointerdown", (e) => {
    pressed = e.button === 0 ? e.target.closest("[data-square]")?.dataset.square : null;
  });
  document.addEventListener("pointerup", (e) => {
    // the piece being dragged follows the mouse and takes the event: the square is under it
    const under = document.elementsFromPoint(e.clientX, e.clientY)
      .find((el) => el.matches("#editor-board [data-square]"));
    const square = pressed;
    pressed = null;
    // after the event: a redraw now would take the piece from under chessboard.js's touchend
    if (square && under?.dataset.square === square) setTimeout(applyTool, 0, square);
  });
  byId("editor-board").addEventListener("keydown", (e) => {
    const { square, piece } = e.target.dataset;  // a square, or a piece of a tray
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (square) applyTool(square);
      else if (piece) pickTool(piece);
      return;
    }
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!square || !step) return;
    e.preventDefault();
    const sign = radio("view") === "black" ? -1 : 1;
    const next = String.fromCharCode(square.charCodeAt(0) + sign * step[0]) + (Number(square[1]) + sign * step[1]);
    if (!/^[a-h][1-8]$/.test(next)) return;
    cursor = next;
    decorateEditor();
    document.querySelector(`#editor-board [data-square="${next}"]`).focus();
  });

  byId("btn-eraser").addEventListener("click", () => pickTool(tool === "erase" ? null : "erase"));
  byId("btn-board-start").addEventListener("click", () => loadFen(new Chess().fen()));
  byId("btn-board-clear").addEventListener("click", () => {
    rights = new Set();
    extra = NO_EXTRA;
    editor.position({}, false);
    refreshEditor();
  });
  for (const input of document.querySelectorAll('input[name="turn"]')) {
    input.addEventListener("change", () => { extra = NO_EXTRA; refreshEditor(); });
  }
  for (const input of document.querySelectorAll('input[name="view"]')) {
    input.addEventListener("change", () => { editor.orientation(input.value); refreshEditor(); });
  }
  for (const box of castleBoxes()) {
    box.addEventListener("change", () => {
      if (box.checked) rights.add(box.value);
      else rights.delete(box.value);
      refreshEditor();
    });
  }
  byId("fen").addEventListener("change", applyFenField);
  byId("btn-explore").addEventListener("click", explorePosition);
  byId("btn-save").addEventListener("click", async () => {
    if (!applyFenField()) return;
    const saved = await askPositions("save_position",
      { name: byId("position-name").value.trim(), fen: composed, blackView: radio("view") === "black" });
    if (saved) byId("position-name").value = "";
  });
  window.addEventListener("resize", () => {
    if (byId("editor").classList.contains("d-none")) return;
    editor.resize();
    decorateEditor();
  });

  const kept = JSON.parse(sessionStorage.getItem("board"));
  if (kept) {
    setRadio("view", kept.blackView ? "black" : "white");
    editor.orientation(radio("view"));
  }
  if (!kept || !loadFen(kept.fen)) refreshEditor();
  askPositions("positions");
}

init();
