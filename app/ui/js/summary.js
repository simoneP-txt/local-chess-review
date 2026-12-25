/* ============================================================
   SUMMARY of the game on screen (`meta`, `analysis`, `depth` of review.js), and what the bar's ⋯ menu does with it
   ============================================================ */
const PHASES = ["opening", "middlegame", "endgame"];
const DEEPEST = 22;  // the deepest analysis of the engine panel
const NOTHING = "–";
let summaryDrawn = false;
let copyTimer = 0;

byId("summary").innerHTML = `<div id="summary-screen" class="summary">
  <header class="summary-head">
    <div class="segment" role="group" data-i18n-label="summary.screens">
      <button type="button" aria-pressed="true" data-i18n="summary.bar"></button>
      <button type="button" aria-pressed="false" id="btn-tab-moves" data-i18n="moves.bar"></button>
    </div>
    <div class="summary-titles">
      <h1 class="title big" id="summary-title"></h1>
      <p class="muted" id="summary-facts"></p>
    </div>
    <div class="summary-actions">
      <button type="button" class="button" id="btn-copy">${icon("copy", 18)}<span></span></button>
      <button type="button" class="button" id="btn-again" data-panel="again-dialog"><span data-i18n="summary.again"></span>${icon("down", 16)}</button>
      <div class="summary-start">
        <button type="button" class="button amber" id="btn-start-review"><span data-i18n="summary.start_review"></span>${icon("next", 18)}</button>
      </div>
    </div>
  </header>
  <div class="summary-top">
    <section class="box summary-player" id="summary-white"></section>
    <section class="box summary-counts"><table>
      <thead><tr>
        <th scope="col"><span class="dot white" role="img" data-i18n-label="summary.white"></span></th>
        <th><h2 class="heading" data-i18n="summary.counts"></h2></th>
        <th scope="col"><span class="dot black" role="img" data-i18n-label="summary.black"></span></th>
      </tr></thead>
      <tbody id="summary-counts"></tbody>
    </table></section>
    <section class="box summary-player" id="summary-black"></section>
  </div>
  <section class="box summary-chart">
    <h2 class="heading" data-i18n="summary.chart"></h2>
    <p class="muted fine" data-i18n="summary.chart_note"></p>
    <div id="summary-trend"></div>
    <div id="summary-phases"></div>
  </section>
  <div class="moments-row"><h2 data-i18n="summary.moments"></h2><ul></ul></div>
  <details class="box moments-list">
    <summary><h2 class="heading grow" data-i18n="summary.moments"></h2>${icon("down", 20)}</summary><ul></ul>
  </details>
</div>`;

{
const panel = (id, title, body) => `<dialog class="sheet narrow" id="${id}" data-i18n-label="${title}">${sheetHead(heading(title))}${body}</dialog>`;

// outside the section: the moves have the same ⋯ menu
document.body.insertAdjacentHTML("beforeend", `${panel("elo-dialog", "summary.performance", `<p id="elo-note"></p>`)}
  ${panel("again-dialog", "summary.again", `<p class="muted" id="again-depth"></p>
    <div class="setting"><label for="again-new" data-i18n="summary.again_new"></label>
      <span class="select compact"><select id="again-new"></select>${icon("down", 16)}</span></div>
    <button type="button" class="button amber" id="btn-again-start" data-i18n="summary.again"></button>`)}
  <p id="copy-status" role="status"></p>`);
}

function showSummary() {
  showScreen("summary");
  summaryDrawn = true;
  renderSummary();
  loadProfiles();
}

function renderSummary() {
  renderFacts();
  for (const color of ["white", "black"]) byId(`summary-${color}`).innerHTML = playerHtml(color);
  renderCounts();
  byId("summary-phases").innerHTML = PHASES.map(phaseHtml).join("");
  drawTrend(byId("summary-trend"), { analysis, cursor: null, onPick: (index) => openMoves(index + 1) });
  renderMoments();

  byId("btn-copy").lastElementChild.textContent = t("summary.copy");
  byId("btn-again").disabled = depth >= DEEPEST;
  byId("again-depth").textContent = t("summary.again_depth", { depth });
  byId("again-new").replaceChildren(...Array.from({ length: Math.max(0, DEEPEST - depth) }, (_, i) => new Option(depth + 1 + i)));
  byId("again-new").value = Math.min(depth + 3, DEEPEST);
  byId("elo-note").textContent = t("summary.performance_note") + (meta.site === "lichess" ? ` ${t("summary.scale")}` : "");
}

/* ---------- title and facts: a narrow window leaves out what is in .summary-wide ---------- */
function renderFacts() {
  const name = (color) => `<span class="cut">${escapeHtml(playerName(meta, color))}</span>`;
  const opponent = name(meta.user_color === "white" ? "black" : "white");
  byId("summary-title").innerHTML = `<span class="summary-wide">${t("game.versus", { white: name("white"), black: name("black") })}</span>
    <span class="summary-narrow">${t("game.against", { name: opponent })}</span>`;

  const date = (month, year) => new Date(meta.ended_at * 1000).toLocaleDateString(getCurrentLang(), { day: "numeric", month, year });
  const { moves } = analysis, count = moves.length ? moves.at(-1).move_number - moves[0].move_number + 1 : 0;
  const time = formatTimeControl(meta.time_control) || (meta.time_class ? speedName(meta.time_class) : "");
  const facts = [
    meta.ended_at && ["summary-wide", date("long", "numeric")],
    meta.ended_at && ["summary-narrow", date("short")],
    time && ["summary-wide", time],
    analysis.opening && ["", analysis.opening.name],
    ["summary-wide", t(count === 1 ? "summary.one_move" : "summary.moves", { count })],
  ].filter(Boolean).map(([cls, text]) => `<span class="${cls}">${escapeHtml(text)}\u00a0· </span>`);
  const result = analysis.headers.Result;
  const score = /^(1-0|0-1|1\/2-1\/2)$/.test(result) ? `<b class="mono">${result.replaceAll("1/2", "½")}</b>` : t("summary.unfinished");
  byId("summary-facts").innerHTML = facts.join("") + score;
}

/* ---------- the two players ---------- */
function whoHtml(color) {
  const name = playerName(meta, color);
  return `<div class="summary-who">
    <span class="summary-avatar">${avatarHtml(meta[`${color}_avatar`], name)}<i class="dot ${color}"></i></span>
    <span class="grow"><b class="cut" id="summary-${color}-name" title="${escapeHtml(name)}">${escapeHtml(name)}</b>
      <span class="muted fine" id="summary-${color}-meta">${meta[`${color}_rating`] ?? NOTHING} ${flagHtml(meta[`${color}_country`])}</span></span>
  </div>`;
}

function playerHtml(color) {
  // the core gives 0 to a colour that never moved
  const moved = analysis.moves.some((move) => move.color === color), accuracy = moved ? analysis.accuracy[color] : 0;
  return `<h2 class="sr-only">${t(`summary.${color}`)}</h2>${whoHtml(color)}
    <div><span class="muted fine">${t("summary.precision")}</span>
      <div class="mono summary-accuracy" id="summary-${color}-accuracy">${moved ? formatNumber(accuracy, 1) : NOTHING}</div></div>
    <div class="summary-meter" aria-hidden="true"><i style="width:${accuracy}%"></i></div>
    <div class="summary-elo"><span class="summary-elo-name">${t("summary.performance")}</span>
      <b class="mono" id="summary-${color}-elo">${moved ? formatNumber(analysis.performance_elo[color], 0) : NOTHING}</b>
      <button type="button" class="button square" data-panel="elo-dialog" aria-label="${t("summary.about_performance")}"><span>${t("summary.performance")}</span>${icon("info", 18)}</button></div>
    <div class="summary-own-phases"><h3 class="muted fine">${t("summary.phases")}</h3>
      <dl>${PHASES.map((phase) => `<div><dt>${t(`summary.phase_${phase}`)}</dt><dd>${phaseTag(phase, color, 24)}</dd></div>`).join("")}</dl></div>`;
}

/* Countries and avatars, when the review opened before the list had them. */
async function loadProfiles() {
  const missing = ["white", "black"].filter((color) => meta[`${color}_country`] === null);
  if (!missing.length) return;
  let players;
  try {
    players = await invoke("players", { site: meta.site, names: missing.map((color) => meta[color]) });
  } catch { return; }  // the initials stay
  for (const color of missing) {
    const player = players.find(({ name }) => name.toLowerCase() === meta[color].toLowerCase());
    if (!player) continue;
    meta[`${color}_country`] = player.country;
    meta[`${color}_avatar`] = player.avatar;
    byId(`summary-${color}`).querySelector(".summary-who").outerHTML = whoHtml(color);
  }
  if (board) renderPlayerCards();  // the moves are already open
}

/* ---------- classes and phases ---------- */
const classHtml = (cls, size) => `<span class="summary-class"><span aria-hidden="true">${tagHtml(cls, size)}</span>${tagLabel(cls)}</span>`;

function renderCounts() {
  const cell = (color, cls) => {
    const count = analysis.move_counts[color][cls] ?? 0;
    return `<td class="mono${count ? "" : " none"}">${count}</td>`;
  };
  byId("summary-counts").innerHTML = CLASSES.map(({ cls }) =>
    `<tr data-cls="${cls}">${cell("white", cls)}<th scope="row">${classHtml(cls, 34)}</th>${cell("black", cls)}</tr>`).join("");
}

function phaseTag(phase, color, size) {
  const cls = analysis.phases[phase][color].label;
  return cls ? classHtml(cls, size) : `<span aria-hidden="true">${NOTHING}</span><span class="sr-only">${t("summary.phase_none")}</span>`;
}

/* A phase with both players, under the chart: where there is no room for it in the boxes of the players. */
function phaseHtml(phase) {
  const numbers = analysis.moves.filter((move) => move.phase === phase).map((move) => move.move_number);
  const from = numbers[0], to = numbers.at(-1);
  const range = numbers.length ? t(from === to ? "summary.phase_move" : "summary.phase_moves", { from, to }) : "";
  const side = (color) => `<span class="summary-side"><i class="dot ${color}" role="img" aria-label="${t(`summary.${color}`)}"></i>
    ${phaseTag(phase, color, 22)}</span>`;
  return `<div class="summary-phase"><h3>${t(`summary.phase_${phase}`)} <span class="muted fine">${range}</span></h3>
    <div>${side("white")}${side("black")}</div></div>`;
}

/* ---------- key moments: small buttons in a row, or a list to open on a phone ---------- */
function renderMoments() {
  const moments = keyMoments(analysis);
  byId("summary-screen").classList.toggle("no-moments", !moments.length);
  const fill = (selector, html) => {
    byId("summary-screen").querySelector(selector).replaceChildren(...moments.map((move) => {
      const item = document.createElement("li");
      item.innerHTML = `<button type="button">${html(move)}</button>`;
      item.firstChild.addEventListener("click", () => openMoves(analysis.moves.indexOf(move) + 1));
      return item;
    }));
  };
  const name = (move) => `<span class="mono">${moveHtml(move)}</span>`;
  fill(".moments-row ul", (move) => tagHtml(move.classification, 26) + name(move));
  fill(".moments-list ul", (move) => `<span aria-hidden="true">${tagHtml(move.classification, 26)}</span>${name(move)}
    <span class="muted">${tagLabel(move.classification)}</span>${icon("next", 18)}`);
}

/* ---------- what one does with the game ---------- */
/* The review at the position after `ply` moves. */
function openMoves(ply) {
  showScreen("moves");
  scrollTo(0, 0);
  setupBoard();
  renderPlayerCards();
  renderMovesList();
  renderAccuracy();
  goToPly(ply);
  setTimeout(() => board.resize(), 50);
}
byId("btn-start-review").addEventListener("click", () => openMoves(0));
byId("btn-tab-moves").addEventListener("click", () => openMoves(0));

/* For the ⋯ menu of the summary and of the moves. */
function gameActions() {
  return [
    { key: "summary.copy", icon: "copy", run: copyPgn },
    { key: "summary.again", icon: "search", run: () => openPanel(byId("again-dialog"), byId("btn-more")), disabled: depth >= DEEPEST },
  ];
}

async function copyPgn() {
  let copied = true;
  try {
    await navigator.clipboard.writeText(meta.pgn);
  } catch {
    const field = document.createElement("textarea"), focused = document.activeElement;
    field.value = meta.pgn;
    field.className = "sr-only";
    document.body.append(field);
    field.focus({ preventScroll: true });
    field.select();
    copied = document.execCommand("copy");
    field.remove();
    focused.focus({ preventScroll: true });  // ⋯ is in the sticky bar: the page would go to the top
  }
  const told = [byId("copy-status"), byId("btn-copy").lastElementChild];
  for (const el of told) el.textContent = t(copied ? "summary.copied" : "summary.copy_failed");
  clearTimeout(copyTimer);
  copyTimer = setTimeout(() => {
    told[0].textContent = "";
    told[1].textContent = t("summary.copy");
  }, 2000);
}
byId("btn-copy").addEventListener("click", copyPgn);

/* As the list does it: the waiting screen, with a depth. */
byId("btn-again-start").addEventListener("click", () => {
  sessionStorage.setItem("review", JSON.stringify({ id: review.id, account: review.account, depth: Number(byId("again-new").value) }));
  location.reload();
});

// Hidden too: the way back from the moves does not draw it again.
document.addEventListener("langchange", () => {
  if (summaryDrawn) renderSummary();
});
