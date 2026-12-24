/* ==========================================
   Dashboard - account search, months and games list with flags/Elo
   ========================================== */

const form = document.getElementById("search-form");
const usernameInput = document.getElementById("username");
const statusEl = document.getElementById("status");
const wrapper = document.getElementById("games-wrapper");
const recentBox = document.getElementById("recent-list");
const datalist = document.getElementById("recent-usernames");
const monthNav = document.getElementById("month-nav");
const monthLabel = document.getElementById("month-label");
const monthPrev = document.getElementById("month-prev");
const monthNext = document.getElementById("month-next");

const SITES = { chesscom: "Chess.com", lichess: "Lichess" };
// shortcut: Analyze asks for the default depth, until the engine panel saves the settings (task 9)
const DEPTH = 15;

let view = null;  // what the month arrows move from: {site, username, month, first, current}
let latest = 0;   // the number of the newest search: an older answer paints nothing
let tapped = 0;   // the timer of the arrows
const asking = new Map();  // the searches being answered: the same one again joins it

// =============================================================
// Language toggle (IT default, EN optional)
// =============================================================
(function bindLangToggle() {
  const select = document.getElementById("lang-select");
  if (!select) return;
  select.value = getCurrentLang();
  select.addEventListener("change", (e) => {
    setLang(e.target.value);
    // Reload re-applies translations everywhere on the page (period notice,
    // games already rendered, etc.). Simpler than rewiring each piece.
    window.location.reload();
  });
})();

// =============================================================
// Engine settings panel (depth, Threads). The limits come from the machine that
// runs Stockfish (GET /api/engine), not from this browser. A choice is saved at
// once; the review page reads it when it starts the analysis.
// =============================================================
(async function bindEngineDialog() {
  let limits;
  try {
    const resp = await fetch("/api/engine");
    if (!resp.ok) throw new Error(resp.status);
    limits = await resp.json();
  } catch { return; }  // no limits: the button stays disabled

  const depthSelect = document.getElementById("engine-depth");
  const threadsSelect = document.getElementById("engine-threads");
  for (let n = limits.depth.min; n <= limits.depth.max; n++) {
    depthSelect.add(new Option(n, n));
  }
  for (let n = limits.threads.min; n <= limits.threads.max; n++) {
    threadsSelect.add(new Option(t("engine.threads_option", { n, cores: limits.cores }), n));
  }
  const settings = loadEngineSettings(limits);
  depthSelect.value = settings.depth;
  threadsSelect.value = settings.threads;

  const save = () => saveEngineSettings({ depth: +depthSelect.value, threads: +threadsSelect.value });
  depthSelect.addEventListener("change", save);
  threadsSelect.addEventListener("change", save);

  const button = document.getElementById("btn-engine");
  button.addEventListener("click", () => document.getElementById("engine-dialog").showModal());
  button.disabled = false;
})();

// =============================================================
// Recent accounts, kept by the app: chips that start a search, and the
// <datalist> for autocomplete.
// =============================================================
async function showRecent() {
  let accounts = [];
  try { accounts = await invoke("recent_accounts"); }
  catch (err) {
    showError(err);
    recentBox.textContent = "";
    return accounts;
  }

  datalist.innerHTML = [...new Set(accounts.map((a) => a.name))]
    .map((n) => `<option value="${escapeHtml(n)}"></option>`).join("");
  recentBox.innerHTML = accounts.length
    ? "" : `<span class="small text-muted">${t("dashboard.no_recent")}</span>`;

  for (const { site, name } of accounts) {
    const chip = document.createElement("div");
    chip.className = "btn-group recent-chip";
    chip.innerHTML = `<button type="button" class="btn btn-primary recent-open"></button>
      <button type="button" class="btn btn-primary recent-remove">&times;</button>`;
    const [open, remove] = chip.children;
    open.textContent = `${name} · ${SITES[site]}`;
    remove.title = t("dashboard.remove_recent");
    remove.setAttribute("aria-label", `${t("dashboard.remove_recent")} ${name}`);
    open.addEventListener("click", () => {
      form.elements.site.value = site;
      usernameInput.value = name;
      search(site, name);
    });
    remove.addEventListener("click", async () => {
      try { await invoke("forget_account", { site, name }); }
      catch (err) { showError(err); return; }
      showRecent();
    });
    recentBox.appendChild(chip);
  }
  return accounts;
}

// =============================================================
// Games list
// =============================================================
function setStatus(html, kind = "info") {
  statusEl.innerHTML = html ? `<div class="alert alert-${kind} d-inline-block">${html}</div>` : "";
}

function showError(err) {
  setStatus(escapeHtml(errorText(err)), "danger");
}

function resultLabel(r) {
  if (r === "win")  return `<span class="result-win">${t("game.win")}</span>`;
  if (r === "loss") return `<span class="result-loss">${t("game.loss")}</span>`;
  return `<span class="result-draw">${t("game.draw")}</span>`;
}

/**
 * Format chess platform time_control string into a human readable cadence.
 *   "60"        -> "1+0"
 *   "180+2"     -> "3+2"
 *   "300+0"     -> "5+0"
 *   "30"        -> "30s+0"
 *   "1/86400"   -> "Daily 1d"
 */
function formatTimeControl(tc) {
  if (!tc) return "";
  if (tc.startsWith("1/")) {
    const secPerMove = parseInt(tc.slice(2), 10);
    const days = Math.round(secPerMove / 86400) || 0;
    return days > 0 ? t("time.daily_days", { days }) : t("time.daily");
  }
  const [base, inc] = tc.split("+");
  const baseSec = parseInt(base, 10) || 0;
  const incSec = parseInt(inc || "0", 10) || 0;
  if (baseSec >= 60) {
    const mins = baseSec / 60;
    const baseDisplay = Number.isInteger(mins) ? `${mins}` : mins.toFixed(1);
    return `${baseDisplay}+${incSec}`;
  }
  return `${baseSec}s+${incSec}`;
}

/** For a game without a time control: Lichess's unlimited ones are "correspondence". */
function speedName(timeClass) {
  return timeClass === "correspondence" ? t("time.daily") : timeClass || "?";
}

/** The avatar, or the initial of the name when there is no https address. */
function avatarHtml(avatar, name) {
  const initial = escapeHtml(name.charAt(0).toUpperCase());
  return avatar?.startsWith("https://")
    ? `<img class="card-avatar" src="${escapeHtml(avatar)}" data-initial="${initial}" alt="" loading="lazy">`
    : `<span class="card-avatar card-avatar-fallback">${initial}</span>`;
}

/** Render a small player block: avatar + flag + name + (Elo). */
function playerBlock(name, country, rating, avatar) {
  return `
    <div class="player-line">
      ${avatarHtml(avatar, name)}
      <span class="flag">${flagEmoji(country)}</span>
      <span class="name">${escapeHtml(name)}</span>
      <span class="elo">(${rating || "—"})</span>
    </div>
  `;
}

// The Content Security Policy blocks onerror="..." attributes, and "error" does not bubble.
document.addEventListener("error", (e) => {
  if (!e.target.matches("img.card-avatar")) return;
  const fallback = document.createElement("span");
  fallback.className = "card-avatar card-avatar-fallback";
  fallback.textContent = e.target.dataset.initial;
  e.target.replaceWith(fallback);
}, true);

/** Builds the cards once; returns the player lines still without country, by name in lower case. */
function renderGames(username, games) {
  const waiting = new Map();
  const cards = document.createDocumentFragment();
  for (const game of games) {
    const date = new Date(game.ended_at * 1000)
      .toLocaleDateString(getCurrentLang(), { day: "numeric", month: "short" });
    const [white, black] = ["white", "black"].map((color) => playerBlock(
      playerName(game, color), game[`${color}_country`], game[`${color}_rating`], game[`${color}_avatar`]));
    const col = document.createElement("div");
    col.className = "col-12 col-md-6 col-lg-4";
    col.innerHTML = `
      <div class="card game-card bg-light text-dark h-100" data-id="${game.id}">
        <div class="card-body">
          <div class="game-players mb-2">
            ${white}
            <div class="vs-label">vs</div>
            ${black}
          </div>
          <p class="card-text small mb-1 text-muted">
            ${date} · ${escapeHtml(formatTimeControl(game.time_control) || speedName(game.time_class))}
          </p>
          <p class="card-text mb-2">${t("game.result_label")} ${resultLabel(game.result)}</p>
          <button class="btn btn-success btn-sm w-100">${t("game.analyze_btn")}</button>
        </div>
      </div>
    `;
    col.querySelector(".game-card").addEventListener("click", () => {
      sessionStorage.setItem("review", JSON.stringify({ id: game.id, account: username, depth: DEPTH }));
      window.location.href = "review.html";
    });
    col.querySelectorAll(".player-line").forEach((line, i) => {
      const color = i ? "black" : "white";
      if (game[`${color}_country`] !== null) return;
      const key = game[color].toLowerCase();
      if (!waiting.has(key)) waiting.set(key, { name: game[color], lines: [] });
      waiting.get(key).lines.push(line);
    });
    cards.appendChild(col);
  }
  wrapper.appendChild(cards);
  return waiting;
}

/** Countries and avatars, a request at a time, until a failure or a newer list. */
async function loadPlayers(turn, site, waiting) {
  while (waiting.size && turn === latest) {
    let players;
    try {
      players = await invoke("players", { site, names: [...waiting.values()].map((w) => w.name) });
    } catch { return; }  // the flags stay white until the next search
    if (turn !== latest) return;
    const before = waiting.size;
    for (const player of players) {
      const key = player.name.toLowerCase();
      for (const line of waiting.get(key)?.lines ?? []) {
        line.querySelector(".flag").textContent = flagEmoji(player.country);
        line.querySelector(".card-avatar").outerHTML =
          avatarHtml(player.avatar, line.querySelector(".name").textContent);
      }
      waiting.delete(key);
    }
    if (waiting.size === before) return;
  }
}

function showMonth() {
  const [year, month] = view.month.split("-").map(Number);
  monthLabel.textContent = `${t(`month.${month - 1}`)} ${year}`;
  const focused = document.activeElement;
  monthPrev.disabled = view.month <= view.first;
  monthNext.disabled = view.month >= view.current;
  monthNav.classList.remove("d-none");
  // an arrow that turns off loses the keyboard: the other one takes it
  if (focused === monthPrev && monthPrev.disabled) monthNext.focus();
  if (focused === monthNext && monthNext.disabled) monthPrev.focus();
}

/** The answer of `games`. A search already in flight is not sent again. */
function askGames(site, username, month) {
  const key = JSON.stringify([site, username.toLowerCase(), month]);
  if (!asking.has(key)) {
    const answer = invoke("games", { site, username, month }).finally(() => asking.delete(key));
    asking.set(key, answer);
  }
  return asking.get(key);
}

/** What is on screen while a list is on its way. */
function showWaiting() {
  wrapper.textContent = "";
  setStatus(t("dashboard.fetching"));
}

async function loadList(site, username, month) {
  clearTimeout(tapped);
  const turn = ++latest;
  showWaiting();
  let list;
  try {
    list = await askGames(site, username, month);
  } catch (err) {
    if (turn !== latest) return;
    showError(err);
    // the site failed for an account the app knows: its saved months are one arrow away
    const { first_month: first, current_month: current } = err?.params ?? {};
    if (first) {
      view = { site, username, month: month ?? current, first, current };
      showMonth();
    }
    return;
  }
  if (turn !== latest) return;

  view = { site, username: list.username, month: list.month,
           first: list.first_month, current: list.current_month };
  sessionStorage.setItem("list", JSON.stringify({ site, username: list.username, month: list.month }));
  showMonth();
  setStatus(list.games.length
    ? t("dashboard.found_games", { count: list.games.length, username: escapeHtml(list.username) })
    : t("month.empty"));
  if (list.notice) {
    const text = t("notice.saved_copy", { reason: errorText(list.notice) });
    statusEl.insertAdjacentHTML("afterbegin", `<div class="alert alert-warning">${escapeHtml(text)}</div>`);
  }
  const waiting = renderGames(list.username, list.games);
  showRecent();
  loadPlayers(turn, site, waiting);
}

/** A new account: the arrows come back with its first answer. */
function search(site, username) {
  view = null;
  monthNav.classList.add("d-none");
  loadList(site, username, null);
}

/** Moves from the month tapped last, not from the one on screen, and asks when the taps stop. */
function step(months) {
  const [year, month] = view.month.split("-").map(Number);
  view.month = new Date(Date.UTC(year, month - 1 + months)).toISOString().slice(0, 7);
  showMonth();
  latest++;  // what is in flight belongs to a month no longer wanted
  showWaiting();
  clearTimeout(tapped);
  const asked = { ...view };
  tapped = setTimeout(() => loadList(asked.site, asked.username, asked.month), 300);
}

form.querySelector("[role=group]").setAttribute("aria-label", t("dashboard.site"));
monthPrev.setAttribute("aria-label", t("month.prev"));
monthNext.setAttribute("aria-label", t("month.next"));
monthPrev.addEventListener("click", () => step(-1));
monthNext.addEventListener("click", () => step(1));

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const username = usernameInput.value.trim();
  if (username) search(form.elements.site.value, username);
});

// Coming back from the review: the same account and month. Else the site of the last account.
(async function start() {
  const saved = JSON.parse(sessionStorage.getItem("list"));
  if (saved) {
    form.elements.site.value = saved.site;
    usernameInput.value = saved.username;
    loadList(saved.site, saved.username, saved.month);
  }
  const accounts = await showRecent();
  if (!saved && accounts.length) form.elements.site.value = accounts[0].site;
})();
