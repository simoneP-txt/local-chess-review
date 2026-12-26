/* =============================================================
   WAITING: the analysis of a game, that `analyze` reports on its channel. The puzzle is in puzzle.js.
   showWaiting() draws all of it from the variables below, and writes only what changed: on a phone what the page
   draws takes the cores from the engines. For the same reason nothing here moves or uses a timer: only the clock of
   the puzzle does, once a second.
   ============================================================= */
let waitStep = "game";    // "game", "waiting", "starting", "searching", "classifying", "done"
let waitCount = null;     // {done, total} positions
let waitOpening;          // undefined until the core answers, null when the game has none
let waitLast = null;      // the last move classified, as its message
let waitUnsaved = false;
let waitError = null;
const waitDrawn = new Map();  // element -> its HTML

function drawWait(el, html) {
  if (waitDrawn.get(el) === html) return;
  waitDrawn.set(el, html);
  el.innerHTML = html;
}

function setWait(target, key, value) {
  if (target[key] !== value) target[key] = value;
}

/* Of the screen: in the bar where it is narrow, else in the state. */
function waitTitle() {
  if (!review.depth) return t("summary.bar");
  return t(waitError ? "waiting.bar_error" : waitStep === "done" ? "waiting.bar_done" : "waiting.bar");
}

function waitStepsHtml() {
  const searching = ["waiting", "starting", "searching"].includes(waitStep);
  const item = (state, text) => `<li class="${state}"${state === "now" ? ` aria-current="step"` : ""}>
    <span class="wait-mark">${state === "done" ? icon("check", 18) : ""}</span><span class="cut">${text}</span></li>`;
  const opening = waitOpening === undefined ? item("next", t("waiting.opening"))
    : waitOpening ? item("done", escapeHtml(t("waiting.opening_name", { name: waitOpening }))) : "";
  return item(waitStep === "game" ? "now" : "done", t("waiting.game")) + opening
    + item(waitStep === "game" ? "next" : searching ? "now" : "done", t(`waiting.${searching ? waitStep : "searching"}`))
    + item(waitStep === "done" ? "done" : waitStep === "classifying" ? "now" : "next", t("waiting.classifying"));
}

function waitFacts() {
  const date = new Date(meta.ended_at * 1000).toLocaleDateString(getCurrentLang(), { day: "numeric", month: "long", year: "numeric" });
  return [meta.ended_at && date, timeText(meta), waitOpening].filter(Boolean).join(" · ");
}

function waitLastHtml({ move_number, color, san, classification, eval_white_cp }) {
  return `<b class="mono">${move_number}${color === "white" ? "." : "…"} ${sanHtml(san)}</b>
    <span class="wait-class"><span aria-hidden="true">${tagHtml(classification, 24)}</span>${tagLabel(classification)}</span>
    <span class="mono">${evalText({ cp: eval_white_cp, mated: san.endsWith("#") })}</span>`;
}

function showWaiting() {
  const running = !waitError && waitStep !== "done";
  const share = waitStep === "done" ? 1 : waitCount ? waitCount.done / waitCount.total : 0;
  const percent = String(Math.floor(100 * share)), { dataset } = byId("waiting"), bar = byId("wait-meter");
  setWait(dataset, "state", waitError ? "error" : running ? "running" : "done");
  setWait(dataset, "unsaved", String(waitUnsaved));

  drawWait(byId("wait-title"), meta ? escapeHtml(t("game.versus", { white: playerName(meta, "white"), black: playerName(meta, "black") })) : "");
  drawWait(byId("wait-facts"), meta ? escapeHtml(waitFacts()) : "");
  drawWait(byId("wait-number"), `${percent}%`);
  setWait(bar, "ariaValueNow", percent);
  setWait(bar.firstElementChild.style, "width", `${Math.round(1000 * share) / 10}%`);
  drawWait(byId("wait-now"), t(`waiting.${waitStep === "done" ? "classifying" : waitStep}`));
  drawWait(byId("wait-count"), waitCount ? t("waiting.count", waitCount) : "");
  drawWait(byId("wait-steps"), waitStepsHtml());
  drawWait(byId("wait-last").lastElementChild, waitLast ? waitLastHtml(waitLast) : "–");

  drawWait(byId("wait-end"), running ? "" : `<span class="wait-wide">${waitTitle()}</span><span class="wait-narrow">${t("waiting.ready")}</span>`);
  const note = waitError ? errorText(waitError) : !running && waitUnsaved ? t("waiting.unsaved") : "";
  drawWait(byId("wait-note"), escapeHtml(note));
  drawWait(byId("wait-status"), running ? "" : escapeHtml(`${waitTitle()}. ${note}`));

  drawWait(byId("btn-leave"), t(running ? "common.cancel" : "menu.games"));
  const open = byId("btn-open-review");
  drawWait(open, t(waitError ? "waiting.retry" : "waiting.open"));
  setWait(open, "disabled", running);
  // Another try would find the same processor, or the same review that is not there.
  setWait(open, "hidden", waitError?.key === "error.old_cpu" || !review.depth);
}

/* The last moves, and what was not saved, may come after the end: they add to the screen without bringing it back. */
function followAnalysis({ step, ...message }) {
  if (step === "unsaved") {
    waitUnsaved = true;
    sessionStorage.setItem("review", JSON.stringify(review));  // nothing to open: a reload analyzes again
  }
  else if (step === "ply") waitLast = message;
  else if (waitStep === "done") return;
  else {
    waitStep = step;
    if (step === "searching") {
      waitCount = message;
      const percent = Math.floor(100 * message.done / message.total);
      if (percent !== analyzing) setAnalysis(percent);
    }
  }
  showWaiting();
}

/* From the start, or again after an error: the positions already searched come back from the cache. */
async function runAnalysis() {
  const onProgress = new window.__TAURI__.core.Channel();
  onProgress.onmessage = followAnalysis;
  waitStep = meta ? "searching" : "game";
  waitCount = waitLast = waitError = null;
  waitUnsaved = false;
  setAnalysis(0);
  showBar();
  showWaiting();
  try {
    if (!meta) {
      meta = await invoke("game", { id: review.id, account: review.account });
      orientation = meta.user_color;
      waitStep = "searching";
      showBar();
      showWaiting();
    }
    analysis = await invoke("analyze", { id: review.id, depth: review.depth, onProgress });
    depth = review.depth;
    if (waitCount) waitCount = { ...waitCount, done: waitCount.total };
    if (!waitUnsaved) sessionStorage.setItem("review", JSON.stringify({ ...review, depth: undefined }));  // a reload opens it, without a new analysis
    waitStep = "done";  // the screen stays: the player may be in the middle of a puzzle
  } catch (err) {
    onProgress.onmessage = () => {};  // a late message must not replace the error
    waitError = err;
  }
  setAnalysis(null);
  showBar();
  showWaiting();
  refreshEngine();
}

async function askOpening() {
  const [details] = await invoke("game_details", { ids: [review.id] }).catch(() => []);
  waitOpening = details?.opening?.split(":")[0] ?? null;
  showWaiting();
}

function startWaiting() {
  document.addEventListener("langchange", showWaiting);
  // The puzzle does not wait: it stays playable if the game or the analysis fails.
  bindPuzzleControls();
  loadPuzzle();
  askOpening();
  runAnalysis();
}

/* A saved review that does not open: only the error, without a puzzle. */
function failWaiting(err) {
  document.addEventListener("langchange", showWaiting);
  byId("puzzle").hidden = true;
  waitError = err;
  showWaiting();
}

byId("wait-last").firstElementChild.insertAdjacentHTML("beforeend", icon("down", 18));
byId("btn-leave").addEventListener("click", () => goBack());
byId("btn-open-review").addEventListener("click", () => {
  if (!waitError) return showSummary();
  byId("wait-state").focus();  // the button goes off
  runAnalysis();
});
