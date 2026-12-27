/* ============================================================
   The review MOVE BY MOVE, and the moves one tries from there. On the free board there is no game:
   the position composed is `analysis.start_fen`, its evaluation `analysis.start`.
   ============================================================ */
const MISTAKES = new Set(["inaccuracy", "mistake", "miss", "blunder"]);
const NOT_BEST = new Set([...MISTAKES, "excellent", "good"]);  // the classes with a better move to show

let board = null;
let chess = null;                // the position on the board
/* What the screen shows: renderMoves() draws it.
   ply: the position of the game. retry: one looks for a better move than the one that led there, from the position before.
   tried: the moves tried from here, each {uci, san, move_number, color} plus the `answer` or the `error` of `explore`.
   line: the continuation, moves of the same kind; `step` of them are on the board. */
const now = { ply: 0, retry: false, tried: [], line: null, step: 0 };
let lineTimer = null;            // the next move of the continuation, or of the game that plays
let playing = false;             // the game goes on by itself
let stoppedAt = 0;               // when it last stopped by itself

let exploreTurn = 0;             // the number of the last question: an older answer is dropped
let exploreDepth = 0;            // the depth asked last

{
const NAV = [["btn-start", "moves.first", "first", "ends"], ["btn-prev", "moves.prev", "back", ""], ["btn-play", "", "", "play"], ["btn-next", "", "", "amber"],
  ["btn-end", "moves.last", "last", "ends"], ["btn-list", "moves.all", "list", "list"], ["btn-flip", "menu.flip", "flip", "flip"]];

byId("moves").innerHTML = `
  <div class="who top"></div>
  <div class="eval mono" id="eval" role="img"></div>
  <div class="board" id="board"></div>
  <div class="who bottom"></div>
  <div class="moves-side">
    <div class="moves-left">
      <div class="box moves-head">
        <div class="segment" role="group" data-i18n-label="summary.screens">
          <button type="button" aria-pressed="false" id="btn-tab-summary" data-i18n="summary.bar"></button>
          <button type="button" aria-pressed="true" data-i18n="moves.bar"></button>
        </div>
        <h1 class="title" id="moves-title"></h1>
        <p class="muted" id="moves-facts"></p>
      </div>
      <div class="box petrol coach" id="coach">
        <span id="coach-tag" aria-hidden="true"></span>
        <div class="coach-text" aria-live="polite" aria-atomic="true"><h2 id="coach-title"></h2><p id="coach-note"></p></div>
        <span class="coach-eval mono" id="coach-eval"></span>
        <ol id="tried-moves"></ol>
        <button type="button" class="button" id="btn-why" data-i18n="moves.why"></button>
        <button type="button" class="button square" id="btn-arrow-short">${icon("arrow", 18)}</button>
        <div class="commands" id="commands">
          <button type="button" class="button" id="btn-continue">${icon("play", 16)}<span data-i18n="moves.continue"></span></button>
          <button type="button" class="button" id="btn-retry" data-i18n="moves.retry"></button>
          <button type="button" class="button" id="btn-arrow">${icon("arrow", 16)}<span></span></button>
          <details id="engine-line"><summary><span class="grow" data-i18n="moves.engine_line"></span>${icon("down", 18)}</summary><dl></dl></details>
        </div>
      </div>
    </div>
    <div class="box moves-panel" id="moves-panel">
      <div class="segment" role="group" data-i18n-label="moves.views">
        <button type="button" aria-pressed="true" id="btn-tab-list" data-i18n="moves.list"></button>
        <button type="button" aria-pressed="false" id="btn-tab-trend" data-i18n="moves.trend"></button>
      </div>
      <ol id="moves-list"></ol>
      <div id="moves-trend" hidden></div>
    </div>
    <div class="moves-nav">${NAV.map(([id, label, name, cls]) =>
      `<button type="button" class="button ${cls}" id="${id}" ${label && `data-i18n-label="${label}"`}>${name && icon(name)}</button>`).join("")}</div>
  </div>
  <div class="strip"><div id="strip"></div><button type="button" class="button" id="btn-all" data-i18n="moves.all_short"></button></div>`;

for (const who of document.querySelectorAll("#moves .who")) {
  who.innerHTML = `<div class="who-name"></div><span class="who-material mono"></span><span class="who-accuracy"></span><span class="who-clock mono"></span>`;
}

document.body.insertAdjacentHTML("beforeend", `
  <dialog class="sheet petrol" id="why-dialog" aria-labelledby="why-title">${sheetHead(`<h2 class="heading grow" id="why-title"></h2>`)}<p id="why-note"></p></dialog>
  <dialog class="sheet" id="list-dialog" data-i18n-label="moves.all">${sheetHead(heading("moves.all"))}</dialog>`);
}

/* ---------- the moves ---------- */

/* Plays a move and names it as the analysis names those of the game; null if it cannot be played there. */
function playMove(position, uci) {
  const number = Number(position.fen().split(" ")[5]), color = position.turn() === "w" ? "white" : "black";
  const move = position.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  return move && { uci, san: move.san, move_number: number, color };
}

/* The moves of a line, up to the first that cannot be played. */
function playLine(fen, ucis) {
  const position = new Chess(fen), line = [];
  for (const uci of ucis) {
    const move = playMove(position, uci);
    if (!move) break;
    line.push(move);
  }
  return line;
}

/* "14… ♛d6 15. ♞h4 ♞e7": the number before White's moves, and before the first. */
function lineHtml(moves, mark = () => "") {
  return moves.map((move, i) => {
    const html = i && move.color === "black" ? sanHtml(move.san) : moveHtml(move);
    return `<span class="line-move ${mark(i)}">${html}</span>`;
  }).join(" ");
}

/* How many moves of the game are on the board, under those tried or shown. */
function basePly() { return now.retry ? now.ply - 1 : now.ply; }

/* The position after `ply` moves of the game. */
function gameFen(ply) { return ply ? analysis.moves[ply - 1].fen_after : analysis.start_fen; }

/* Any way through the game: what was tried or shown is gone. With `on` the game plays from there, a move a second,
   up to one worth a stop. */
function goToPly(ply, on = false) {
  clearTimeout(lineTimer);
  exploreTurn++;
  Object.assign(now, { ply: Math.max(0, Math.min(ply, analysis.moves.length)), retry: false, tried: [], line: null, step: 0 });
  playing = on && now.ply < analysis.moves.length && !STOPS.has(analysis.moves[now.ply - 1]?.classification);
  if (playing) lineTimer = setTimeout(playOn, 1000);
  else if (on) stoppedAt = performance.now();
  if (review.id !== undefined) {
    writeStored("chessreview.last", JSON.stringify({ id: review.id, account: review.account, ply: now.ply }));
  }
  renderMoves();
}

function playOn() { goToPly(now.ply + 1, true); }

/* Opens the screen at the position after `ply` moves; from the start if there is no such position. */
function openMoves(ply) {
  showScreen("moves");
  board ??= createBoard(byId("board"), { orientation, onMove: playOnBoard });
  board.setOrientation(orientation);
  renderMovesList();
  shownPath = null;  // another position may be there now: nothing slides
  goToPly(Number.isInteger(ply) && ply <= analysis.moves.length ? ply : 0);
}

/* Before the screen goes: nothing plays, searches or listens to the keys behind another one. */
function leaveExplorer() {
  board?.setOrientation(orientation);  // closes the choice of a promotion
  clearTimeout(lineTimer);
  playing = false;
  exploreTurn++;
  Object.assign(now, { retry: false, tried: [], line: null, step: 0 });
}

function backToSummary() {
  leaveExplorer();
  showScreen("summary");
}

/* A legal move made on the board: the one of the game goes on, any other is tried. */
function playOnBoard(uci) {
  const base = basePly();
  if (!now.tried.length && analysis.moves[base]?.uci === uci) return goToPly(base + 1);
  now.tried.push(playMove(chess, uci));
  exploreMove(now.tried.length - 1);
}

/* ‹ takes the last tried move away, or leaves the continuation or the retry, else goes back in the game. */
function stepBack() {
  if (now.line || (now.retry && !now.tried.length)) return goToPly(now.ply);
  if (!now.tried.length) return goToPly(now.ply - 1);
  now.tried.pop();
  exploreTurn++;
  // the new last move again if it has no answer, else an earlier one still waiting for its class
  const last = now.tried.at(-1);
  const left = !last ? -1 : last.answer ? unanswered() : now.tried.length - 1;
  if (left >= 0) exploreMove(left);
  else renderMoves();
}

/* The amber button: back to the game when one has left it, else on. */
function stepOn() {
  goToPly(isAway() ? now.ply : now.ply + 1);
}

function isAway() { return Boolean(now.line || now.retry || now.tried.length); }

/* How the opponent answers the wrong move, one move after the other. */
function startContinuation() {
  now.line = playLine(gameFen(now.ply), analysis.moves[now.ply - 1].pv_after_uci.slice(0, 6));
  (function next() {
    now.step++;
    renderMoves();
    if (now.step < now.line.length) lineTimer = setTimeout(next, 1100);
  })();
}

function startRetry() {
  now.retry = true;
  renderMoves();
}

/* ---------- what the engine says of the moves tried ---------- */

/* The answer of the core at the depth of the engine panel. The engine may start, or fail to, just now. */
async function explore(args) {
  exploreDepth = (await appSettings()).explore_depth;
  try { return await invoke("explore", { ...args, depth: exploreDepth }); }
  finally { refreshEngine(); }
}

/* Asks the core about the position after the tried move i. */
async function exploreMove(i) {
  const turn = ++exploreTurn;
  const move = now.tried[i];
  delete move.answer;
  delete move.error;
  renderMoves();
  try {
    const answer = await explore({
      startFen: analysis.start_fen,
      moves: [...analysis.moves.slice(0, basePly()), ...now.tried.slice(0, i + 1)].map(({ uci }) => uci),
      ratings: analysis.real_elo,
    });
    if (turn !== exploreTurn) return;
    move.answer = answer;
  } catch (err) {
    if (turn !== exploreTurn) return;
    move.error = err;
  }
  renderMoves();
  const left = unanswered();
  if (left >= 0) exploreMove(left);
}

/* A newer move cancels the search of the one before: the last move left without a class, else -1. */
function unanswered() {
  return now.tried.findLastIndex((move) => !move.answer && !move.error);
}

/* The class of a tried move: "pending" until the answer, none after an error. */
function triedClass({ answer, error }) {
  return answer ? answer.played.classification : error ? null : "pending";
}

document.addEventListener("settingschange", (e) => {
  if (now.tried.length && e.detail.explore_depth !== exploreDepth) exploreMove(now.tried.length - 1);
});

/* ---------- drawing ---------- */
const drawn = new WeakMap();  // element -> its HTML: what did not change keeps its images, its focus and its place
function put(el, html) {
  if (drawn.get(el) === html) return;
  drawn.set(el, html);
  el.innerHTML = html;
}

const SPECIAL = new Set(["great", "brilliant"]);
const STOPS = new Set([...SPECIAL, ...MISTAKES]);
let shownPosition = "", shownPath = null, shownClass = null;  // the path: the moves that led there, a space before each

/* The path without its last move. */
function beforeLast(path) { return path.slice(0, Math.max(0, path.lastIndexOf(" "))); }

function renderMoves() {
  const focused = document.activeElement?.closest("#moves *");
  chess = new Chess(gameFen(basePly()));
  for (const { uci } of now.line?.slice(0, now.step) ?? now.tried) playMove(chess, uci);

  const last = now.line?.[now.step - 1] ?? now.tried.at(-1) ?? analysis.moves[basePly() - 1];
  const position = `${chess.fen()} ${last?.uci} ${Boolean(now.line)}`;
  const cls = now.line || (now.retry && !now.tried.length) ? null : now.tried.length ? triedClass(last) : last?.classification;
  const path = [...analysis.moves.slice(0, basePly()), ...(now.line?.slice(0, now.step) ?? now.tried)].map(({ uci }) => ` ${uci}`).join("");
  let news = shownClass === "pending";  // the class of a tried move comes after the move
  if (position !== shownPosition) {  // showing it again would drop a piece being dragged
    const played = path !== "" && beforeLast(path) === shownPath;
    // one move, on or back, slides; after a jump the pieces are there at once
    const animate = played || Boolean(shownPath) && beforeLast(shownPath) === path;
    shownPosition = position;
    news = played;
    board.show(chess, { last: last && [last.uci.slice(0, 2), last.uci.slice(2, 4)], canMove: !now.line, animate, played });
  }
  shownPath = path;
  shownClass = cls;
  const arrow = arrowShown() && bestMove();
  board.mark({
    tag: cls && { square: last.uci.slice(2, 4), cls, effect: news && SPECIAL.has(cls) && (last.san.includes("x") ? "hit" : "sparks") },
    arrow: arrow ? [arrow.slice(0, 2), arrow.slice(2, 4)] : null,
  });

  renderHead();
  renderPlayerCards();
  renderEval();
  renderCoach();
  renderStrip();
  renderNav();
  followMove();
  renderTrend();
  if (focused && !focused.getClientRects().length) {  // the button that had it is gone, or drawn again
    (byId("strip").querySelector(`[data-ply="${focused.dataset.ply}"]`) ?? byId("btn-next")).focus();
  }
}

function arrowShown() { return readStored("chessreview.arrow") !== "off"; }

/* The arrow: from a move of the game what was better, from a tried one, or on the free board, what the engine plays now. */
function bestMove() {
  if (now.line) return null;
  if (now.tried.length) return now.tried.at(-1).answer?.best_move_uci;
  if (now.retry) return null;
  if (!now.ply) return analysis.start?.best_move_uci;
  const move = analysis.moves[now.ply - 1];
  return NOT_BEST.has(move.classification) ? move.best_move_uci : null;
}

/* ---------- names, clocks, material, evaluation ---------- */

/* The title of the game, that only the three columns have. */
function renderHead() {
  byId("moves").classList.toggle("free", Boolean(review.board));
  if (review.board) return;
  const facts = [
    meta.ended_at && new Date(meta.ended_at * 1000).toLocaleDateString(getCurrentLang(), { day: "numeric", month: "short" }),
    analysis.opening?.name.split(":")[0],
  ].filter(Boolean).map((text) => `${escapeHtml(text)} · `).join("");
  const score = scoreText(analysis.headers.Result);
  put(byId("moves-title"), escapeHtml(t("game.versus", { white: playerName(meta, "white"), black: playerName(meta, "black") })));
  put(byId("moves-facts"), score ? `${facts}<b class="mono">${score}</b>` : facts.replace(/ · $/, ""));
}

function renderPlayerCards() {
  const clocks = clocksNow(), lead = materialLead(), turn = chess.turn() === "w" ? "white" : "black";
  for (const who of document.querySelectorAll("#moves .who")) {
    const color = who.matches(".bottom") ? orientation : orientation === "white" ? "black" : "white";
    const [name, material, accuracy, clock] = who.children;
    put(name, review.board ? `<i class="dot ${color}"></i><b class="cut">${t(`summary.${color}`)}</b>` : playerCardHtml(color));
    const ahead = color === "white" ? lead : -lead;
    put(material, ahead > 0 ? `<span role="img" aria-label="${t("moves.material", { points: ahead })}">+${ahead}</span>` : "");
    const moved = analysis.moves.some((move) => move.color === color);  // the core gives 0 to a colour that never moved
    put(accuracy, moved ? `<span class="muted fine">${t("summary.precision")}</span> <b class="mono">${formatNumber(analysis.accuracy[color], 1)}</b>` : "");
    clock.hidden = clocks[color] == null;
    clock.classList.toggle("running", color === turn);
    clock.textContent = clocks[color] == null ? "" : formatClock(clocks[color]);
  }
}

function playerCardHtml(color) {
  const name = playerName(meta, color);
  return `<span class="who-avatar">${avatarHtml(meta[`${color}_avatar`], name)}<i class="dot ${color}" role="img" aria-label="${t(`summary.${color}`)}"></i></span>
    <b class="cut" title="${escapeHtml(name)}">${escapeHtml(name)}</b><span class="muted who-elo">${meta[`${color}_rating`] ?? ""}</span>${flagHtml(meta[`${color}_country`])}`;
}

/* The points White has more than Black on the board. */
function materialLead() {
  const points = { p: 1, n: 3, b: 3, r: 5, q: 9 };
  return [...chess.fen().split(" ")[0]].reduce((sum, letter) =>
    sum + (points[letter.toLowerCase()] ?? 0) * (letter < "a" ? 1 : -1), 0);
}

/* The clock of each side after its last move of the game, or the time it started with; none in a game without clocks. */
function clocksNow() {
  if (!analysis.moves.some((move) => move.clock_after != null)) return {};
  const start = initialClockSeconds(analysis.time_control || meta.time_control);
  const past = analysis.moves.slice(0, basePly());
  const left = (color) => past.findLast((move) => move.color === color && move.clock_after != null)?.clock_after ?? start;
  return { white: left("white"), black: left("black") };
}

/* The base time, in seconds, of a time control as the sites write it: "600", "180+2", "1/86400". */
function initialClockSeconds(tc) {
  return parseInt((tc ?? "").replace("1/", ""), 10) || null;
}

function formatClock(seconds) {
  if (seconds < 60) return formatNumber(Math.max(0, seconds), 1);
  const [hours, minutes, rest] = [seconds / 3600, seconds / 60 % 60, seconds % 60].map(Math.floor);
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}` : `${minutes}:${String(rest).padStart(2, "0")}`;
}

/* {cp, white, mated} of the position on the board; while a move is being searched, of the last one known before it. */
function evaluation() {
  const tried = now.tried.findLast((move) => move.answer), base = analysis.moves[basePly() - 1], first = analysis.moves[0];
  if (tried || (!base && analysis.start)) {
    const answer = tried?.answer ?? analysis.start;
    return { cp: answer.eval_white_cp, white: answer.wp_white, mated: !answer.best_move_uci };
  }
  if (base) return { cp: base.eval_white_cp, white: base.wp_white_after, mated: base.san.endsWith("#") };
  const cp = first ? first.eval_before_cp * (first.color === "white" ? 1 : -1) : 0;
  return { cp, white: 1 / (1 + Math.exp(-0.00368208 * cp)) };  // the core's curve of the bar: it gives no share for the start
}

function evalName(found) {
  if (Math.abs(found.cp) < 9000) return t("moves.eval", { value: evalText(found) });
  return found.mated ? t("moves.mated") : t(found.cp > 0 ? "moves.mate_white" : "moves.mate_black", { count: mateMoves(found.cp) });
}

/* White's share, at White's end of the bar; the number stands in the larger part. */
function renderEval() {
  const el = byId("eval"), found = evaluation(), text = evalText(found), whiteLeads = found.white >= .5;
  el.classList.toggle("turned", orientation === "black");
  el.setAttribute("aria-label", evalName(found));
  put(el, `<i class="eval-white" style="flex-basis:${(found.white * 100).toFixed(1)}%">${whiteLeads ? text : ""}</i><i class="eval-black">${whiteLeads ? "" : text}</i>`);
}

/* ---------- the comment ---------- */
function renderCoach() {
  const { line, retry, tried } = now, last = tried.at(-1), move = analysis.moves[now.ply - 1], wide = fullBar.matches;
  const turn = chess.turn() === "w" ? "white" : "black";
  const verdict = (played, cls) => `${moveHtml(played)}${cls && cls !== "pending" ? ` ${t(`verdict.${cls}`)}` : ""}`;
  const san = (text) => `<span class="mono">${text}</span>`;
  let view, title, note = "", cls = null, value = evalText(evaluation());

  if (line) {
    view = "line";
    title = t("moves.line_title");
    note = `<span class="mono line">${lineHtml(line, (i) => (i === now.step - 1 ? "on" : i < now.step ? "" : "next"))}</span>
      <span class="line-step">${t("moves.line_step", { step: now.step, total: line.length })}</span>`;
  } else if (last) {
    view = "trying";
    cls = triedClass(last);
    // the class is in the list below, that the screen reader is not told of
    title = wide ? `${t("moves.trying")}<span class="sr-only">. ${verdict(last, cls)}. </span>` : verdict(last, cls);
    if (last.error) note = escapeHtml(errorText(last.error));
    else if (!last.answer) note = tagLabel("pending");
    else if (last.answer.best_move_san) note = t("moves.engine_now", { move: san(sanHtml(last.answer.best_move_san)) });
    if (!last.answer) value = last.error ? "" : "…";
  } else if (retry) {
    view = "retry";
    title = t("moves.retry_title");
    note = `${t(`moves.turn_${turn}`)}. ${t("moves.retry_note", { move: san(moveHtml(move)) })}`;
    value = "";
  } else if (move) {
    view = "move";
    cls = move.classification;
    title = verdict(move, cls);
    if (NOT_BEST.has(cls) && move.best_move_san) note = t("moves.better", { move: san(sanHtml(move.best_move_san)) });
  } else {
    view = "start";
    title = t(review.board ? `moves.turn_${turn}` : "moves.start");
    if (analysis.start?.best_move_san) note = t("moves.engine_first", { move: san(sanHtml(analysis.start.best_move_san)) });
  }

  const coach = byId("coach");
  coach.dataset.view = view;
  coach.classList.toggle("failed", Boolean(last?.error));
  put(byId("coach-tag"), cls && !(wide && last) ? tagHtml(cls, 36) : "");
  put(byId("coach-title"), title);
  put(byId("coach-note"), note);
  byId("coach-eval").textContent = value;
  byId("coach-eval").hidden = !value;
  put(byId("tried-moves"), wide ? tried.map(triedMoveHtml).join("") : "");
  byId("tried-moves").scrollTop = byId("tried-moves").scrollHeight;
  put(byId("why-title"), title);
  put(byId("why-note"), note);

  const mistake = view === "move" && MISTAKES.has(cls), better = view === "move" && NOT_BEST.has(cls);
  const waiting = view === "trying" && cls === "pending";  // the button keeps its place until the answer
  const arrow = better || waiting || Boolean(["trying", "start"].includes(view) && bestMove());
  byId("btn-why").hidden = !better;
  byId("btn-arrow-short").hidden = !arrow || better;
  byId("btn-continue").hidden = !mistake || !playLine(gameFen(now.ply), move.pv_after_uci.slice(0, 1)).length;
  byId("btn-retry").hidden = !mistake;
  byId("btn-arrow").hidden = !arrow;
  const arrowText = t(arrowShown() ? "moves.arrow_hide" : "moves.arrow_show");
  byId("btn-arrow").lastElementChild.textContent = arrowText;
  byId("btn-arrow-short").setAttribute("aria-label", arrowText);
  byId("btn-arrow-short").setAttribute("aria-pressed", arrowShown());
  byId("commands").hidden = !arrow;
  byId("engine-line").hidden = !better;
  if (better) put(byId("engine-line").lastElementChild, engineLineHtml(move));
}

function triedMoveHtml(move) {
  const cls = triedClass(move);
  return `<li><span class="mono">${moveHtml(move)}</span>${cls ? classHtml(cls, 26) : ""}</li>`;
}

/* The best move, what follows it, and what the move played cost. */
function engineLineHtml(move) {
  const [best, ...then] = playLine(gameFen(now.ply - 1), move.pv_uci.slice(0, 6));
  const points = Math.round(move.wp_drop * 100) || "<1";
  const rows = [["best", best && lineHtml([best])], ["then", then.length && lineHtml(then)]].filter(([, html]) => html)
    .map(([key, html]) => `<dt>${t(`moves.${key}`)}</dt><dd class="mono">${html}</dd>`);
  return `${rows.join("")}<dt>${t("moves.cost")}</dt><dd>${escapeHtml(t("moves.points", { points }))}</dd>`;
}

/* ---------- the list, the chart, the strip, the buttons ---------- */

/* Written once for a game and a language: from move to move only the mark changes. */
function renderMovesList() {
  put(byId("moves-list"), analysis.moves.map((move, i) => `<li><button type="button" class="move-row" data-ply="${i + 1}">
    <span class="mono move-number">${move.move_number}${move.color === "white" ? "." : "…"}</span><span class="mono move-san">${sanHtml(move.san)}</span>${classHtml(move.classification, 28)}</button></li>`).join(""));
}

/* Marks the move on the board and brings it to the middle of the list. Only the list moves, never the page. */
function followMove(behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth") {
  const list = byId("moves-list"), row = list.children[basePly() - 1]?.firstChild;
  const marked = list.querySelector("[aria-current]");
  if (marked !== row) marked?.removeAttribute("aria-current");
  row?.setAttribute("aria-current", "true");
  list.scrollTo({ top: row ? row.offsetTop - (list.clientHeight - row.offsetHeight) / 2 : 0, behavior });
}
new ResizeObserver(() => followMove("instant")).observe(byId("moves-list"));  // also when it shows

function renderTrend() {
  if (byId("moves-trend").hidden || review.board) return;
  drawTrend(byId("moves-trend"), { analysis, cursor: basePly() - 1, onPick: (index) => pickPly(index + 1) });
}

/* The moves around the one on the board or, away from the game, those tried. */
function renderStrip() {
  const strip = byId("strip"), base = basePly();
  const chip = (move, cls, on, ply) => {
    const content = `<span class="mono">${moveHtml(move)}</span>${cls ? tagHtml(cls, 24) : ""}`;
    return ply ? `<button type="button" class="chip" data-ply="${ply}" ${on ? `aria-pressed="true"` : ""}>${content}</button>`
      : `<span class="chip ${on ? "on" : ""}">${content}</span>`;
  };
  if (now.tried.length) put(strip, now.tried.map((move, i) => chip(move, triedClass(move), i === now.tried.length - 1)).join(""));
  else {
    const from = Math.max(0, base - 2);
    put(strip, analysis.moves.slice(from, base + 1).map((move, i) => chip(move, move.classification, from + i + 1 === base, from + i + 1)).join(""));
  }
  const on = strip.querySelector(".on, [aria-pressed]");
  strip.scrollLeft = on ? on.offsetLeft - (strip.clientWidth - on.offsetWidth) / 2 : 0;
  byId("btn-all").hidden = Boolean(review.board || now.tried.length);
}

function renderNav() {
  const { ply } = now, count = analysis.moves.length, away = isAway();
  put(byId("btn-next"), review.board ? t("board.edit") : away ? t("moves.to_game") : `${t("moves.next")}${icon("next", 18)}`);
  put(byId("btn-play"), icon(playing ? "pause" : "play"));
  byId("btn-play").setAttribute("aria-label", t(playing ? "moves.pause" : "moves.play"));
  // still in the order of the keys, and the focus stays: the last press of many leads here
  const off = { "btn-start": !ply && !away, "btn-prev": !ply && !away, "btn-play": ply === count && !away, "btn-end": ply === count && !away,
    "btn-next": ply === count && !away && !review.board };
  for (const [id, value] of Object.entries(off)) byId(id).setAttribute("aria-disabled", value);
}

/* ---------- buttons and keys ---------- */
byId("btn-start").addEventListener("click", () => goToPly(0));
byId("btn-prev").addEventListener("click", stepBack);
byId("btn-play").addEventListener("click", () => {
  if (playing) goToPly(now.ply);
  else if (performance.now() - stoppedAt > 300) playOn();  // sooner, it was meant to pause
});
byId("btn-next").addEventListener("click", () => (review.board ? goBack() : stepOn()));
byId("btn-end").addEventListener("click", () => goToPly(analysis.moves.length));
byId("btn-flip").addEventListener("click", flipBoard);
byId("btn-tab-summary").addEventListener("click", backToSummary);

/* Whatever else one presses is a pause: a piece too, that the next move would take from the hand. */
for (const event of ["pointerdown", "click"]) {
  document.addEventListener(event, ({ target }) => {
    if (playing && target.closest("button, summary, .board") && !target.closest("#btn-play")) goToPly(now.ply);
  }, { capture: true });
}

function flipBoard() {
  orientation = orientation === "white" ? "black" : "white";
  board.setOrientation(orientation);
  renderMoves();
}

function toggleArrow() {
  writeStored("chessreview.arrow", arrowShown() ? "off" : "on");
  renderMoves();
}
byId("btn-arrow-short").addEventListener("click", toggleArrow);

// From the panel of a phone too: it closes, what the command does is on the board.
for (const [id, run] of [["btn-continue", startContinuation], ["btn-retry", startRetry], ["btn-arrow", toggleArrow]]) {
  byId(id).addEventListener("click", () => {
    byId("why-dialog").close();
    run();
  });
}

function pickPly(ply) {
  byId("list-dialog").close();
  goToPly(ply);
}
for (const id of ["moves-list", "strip"]) {
  byId(id).addEventListener("click", (e) => {
    const ply = e.target.closest("[data-ply]")?.dataset.ply;
    if (ply) pickPly(Number(ply));
  });
}

for (const tab of ["list", "trend"]) {
  byId(`btn-tab-${tab}`).addEventListener("click", () => {
    for (const other of ["list", "trend"]) {
      byId(`btn-tab-${other}`).setAttribute("aria-pressed", other === tab);
      byId(`moves-${other}`).hidden = other !== tab;
    }
    renderTrend();
  });
}

/* The commands and the list exist once: where the window has no room for them, a panel takes them while it is open. */
function lend(el, dialog, opener) {
  const home = el.parentElement, next = el.nextSibling;
  dialog.append(el);
  dialog.addEventListener("close", () => home.insertBefore(el, next), { once: true });
  openPanel(dialog, opener);
}
byId("btn-why").addEventListener("click", (e) => lend(byId("commands"), byId("why-dialog"), e.currentTarget));
for (const id of ["btn-all", "btn-list"]) {
  byId(id).addEventListener("click", (e) => lend(byId("moves-panel"), byId("list-dialog"), e.currentTarget));
}
const sideList = matchMedia("(aspect-ratio > 1) and (min-width: 700px) and (min-height: 520px)");  // C, D and E
for (const query of [sideList, fullBar]) {
  query.addEventListener("change", () => {
    byId("why-dialog").close();
    byId("list-dialog").close();
    if (board) renderMoves();  // the comment has other words in the wide windows
  });
}

document.addEventListener("keydown", (e) => {
  if (byId("moves").hidden || document.querySelector("dialog[open]")) return;
  if (e.altKey || e.ctrlKey || e.metaKey || e.target.matches("input, select, textarea")) return;
  if (e.key === "ArrowLeft") stepBack();
  if (e.key === "ArrowRight" && !review.board) stepOn();
});

document.addEventListener("langchange", () => {
  if (!board) return;  // never opened
  renderMovesList();
  renderMoves();
});
