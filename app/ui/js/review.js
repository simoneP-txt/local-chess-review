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

let analysis = null;
let meta = null;
let depth = null;                // of the analysis on screen
let orientation = "white";

/* The tags of the screens not redone yet, in the order of the move-counts table; the new screens use icons.js.
   color: the chart dots, as the tag-* CSS classes. */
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
  if (analyzing === null) return;  // late: the answer of `analyze` comes by another way
  if (step === "searching") {
    setProgress(done / total);
    setAnalysis(Math.floor(100 * done / total));
  }
  setLoadingStatus(() => t(step === "searching" ? "review.counter" : `review.${step}`, { done, total }));
}
function setLoadingStatus(text) {
  const el = document.getElementById("loading-status");
  say(el, text);
  el.title = el.textContent;  // the full text, since the CSS clamps it to two lines
}

/* =============================================================
   SCREENS: one <section class="screen"> at a time
   ============================================================= */
function showScreen(id) {
  for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== id;
  showBar();
}

/* The bar of the screen shown. Asked again when the language changes. */
function showBar() {
  const { id } = document.querySelector(".screen:not([hidden])");
  if (id === "puzzles") return setBar({ section: "puzzles", title: t("menu.puzzles"), back: goBack });
  if (review.board) return setBar({ section: "board", title: t("menu.board"), back: goBack });
  const bar = { section: "games", back: goBack, arrow: true };
  if (id === "waiting") {
    const names = meta && { white: playerName(meta, "white"), black: playerName(meta, "black") };
    return setBar({ ...bar, title: t(!review.depth ? "summary.bar" : analysis ? "waiting.bar_done" : "waiting.bar"), subtitle: names && t("game.versus", names) });
  }
  const opponent = playerName(meta, meta.user_color === "white" ? "black" : "white");
  // the summary has the names in its title
  setBar({ ...bar, title: t(`${id}.bar`), subtitle: id === "moves" ? t("game.against", { name: opponent }) : "", more: gameActions() });
}

/* ---------- bootstrap ---------- */
async function init() {
  if (!review) {
    window.location.href = "index.html";
    return;
  }
  // Leaving the waiting screen ends its analysis here: a page that closes may not get to say it.
  if (!review.depth) invoke("cancel_analysis");
  if (review.board) {
    showScreen("editor");
    return openFreeBoard();
  }
  if (review.puzzles) {
    byId("puzzles").append(document.querySelector(".puzzle-card"));
    document.querySelector(".puzzle-card h6").dataset.i18n = "menu.puzzles";  // applied when the page is ready
    showScreen("puzzles");
    bindPuzzleControls();
    return loadPuzzle();
  }
  showScreen("waiting");
  if (review.depth) {
    // The puzzle starts first, so it stays playable if the game or the analysis fails.
    bindPuzzleControls();
    loadPuzzle();   // not awaited: runs in parallel with the analysis
    setAnalysis(0);
  } else {
    document.getElementById("loading").classList.add("reopening");
  }
  const onProgress = new window.__TAURI__.core.Channel();
  onProgress.onmessage = showProgress;
  try {
    meta = await invoke("game", { id: review.id, account: review.account });
    orientation = meta.user_color;
    showBar();

    if (!review.depth) {
      ({ analysis, depth } = await invoke("saved_review", { id: review.id }));
      showSummary();
      return;
    }
    analysis = await invoke("analyze", { id: review.id, depth: review.depth, onProgress });
    depth = review.depth;
    setProgress(1);
    showBar();
    // No screen change: the user may be in the middle of a puzzle. The notice
    // stays until they open the review or dismiss it.
    document.getElementById("loading-status").classList.add("d-none");
    document.getElementById("review-ready").classList.remove("d-none");
  } catch (err) {
    onProgress.onmessage = () => {};  // a late message must not replace the error
    setProgress(1);
    const bar = document.getElementById("loading-progress-bar");
    bar.classList.replace("bg-primary", "bg-danger");
    setLoadingStatus(() => errorText(err));
    document.getElementById("loading-status").classList.add("loading-error");
  }
  if (review.depth) {
    setAnalysis(null);
    refreshEngine();
  }
}

document.getElementById("btn-open-review").addEventListener("click", showSummary);

document.getElementById("btn-dismiss-ready").addEventListener("click", () => {
  document.getElementById("review-ready").classList.add("dismissed");
});

/* The arrow and Android's back button: from the moves to the summary (on the free board, to the
   composition), else to the list. An analysis still running is cancelled by the page that opens. */
function goBack() {
  if (byId("moves").hidden) window.location.href = "index.html";
  else if (review.board) backToEditor();
  else backToSummary();
}

document.addEventListener("langchange", showBar);

init();
