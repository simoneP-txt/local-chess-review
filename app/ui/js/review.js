/* ==========================================
   review.html: what it opens, and the way from one screen to another.
   Each other screen has its own file.
   ========================================== */

// {id, account, depth?} from the list: with a depth the game is analyzed, without the saved review opens.
// {id, account, ply} opens the saved review at the position after `ply` moves.
// {board: true} is the free board: a position composed here, then explored as a game without moves.
// {puzzles: true} is the puzzle card alone.
const review = JSON.parse(sessionStorage.getItem("review"));

let analysis = null;
let meta = null;
let depth = null;                // of the analysis on screen
let orientation = "white";

/* =============================================================
   SCREENS: one <section class="screen"> at a time
   ============================================================= */
let screenIsNew = false;         // until a click of its own

function showScreen(id) {
  screenIsNew = true;
  for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== id;
  showBar();
  // the button pressed is gone with its screen: the keyboard and the screen reader go on from the new one
  if (!document.activeElement.closest("#bar, .screen:not([hidden])")) document.querySelector("main").focus();
}

/* The second tap of a double tap must not press what the new screen has under the finger. */
document.addEventListener("click", (e) => {
  if (e.detail < 2) screenIsNew = false;
  else if (screenIsNew) {
    e.stopPropagation();
    e.preventDefault();
  }
}, true);

/* The bar of the screen shown. Asked again when the language changes. */
function showBar() {
  const { id } = document.querySelector(".screen:not([hidden])");
  if (id === "puzzles") return setBar({ section: "puzzles", title: t("menu.puzzles"), back: goBack });
  const flip = { moves: flipBoard, editor: flipEditor }[id];
  if (review.board) return setBar({ section: "board", title: t("menu.board"), back: goBack, flip });
  const bar = { section: "games", back: goBack, arrow: true };
  if (id === "waiting") {
    const names = meta && { white: playerName(meta, "white"), black: playerName(meta, "black") };
    return setBar({ ...bar, title: waitTitle(), subtitle: names && t("game.versus", names) });
  }
  const opponent = playerName(meta, meta.user_color === "white" ? "black" : "white");
  // the summary has the names in its title
  setBar({ ...bar, title: t(`${id}.bar`), subtitle: id === "moves" ? t("game.against", { name: opponent }) : "", more: gameActions(), flip });
}

/* ---------- start ---------- */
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
    byId("puzzles").append(byId("puzzle"));
    showScreen("puzzles");
    bindPuzzleControls();
    return loadPuzzle();
  }
  showScreen("waiting");
  if (review.depth) return startWaiting();
  try {
    meta = await invoke("game", { id: review.id, account: review.account });
    orientation = meta.user_color;
    showBar();
    ({ analysis, depth } = await invoke("saved_review", { id: review.id }));
    showSummary();  // first also when the moves open: the way back leads there, and it asks for the missing profiles
    if ("ply" in review) openMoves(review.ply);
  } catch (err) {
    failWaiting(err);
  }
}

/* The arrow and Android's back button: from the moves to the summary (on the free board, to the
   composition), else to the list. An analysis still running is cancelled by the page that opens. */
function goBack() {
  if (byId("moves").hidden) window.location.href = "index.html";
  else if (review.board) backToEditor();
  else backToSummary();
}

document.addEventListener("langchange", showBar);

init();
