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

// Leaving the loading screen ends its analysis here: a page that closes may not get to say it.
invoke("cancel_analysis");
// a list back from the page cache runs nothing: it loads again, to cancel and to show what is saved now
addEventListener("pageshow", (e) => { if (e.persisted) window.location.reload(); });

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
// Engine panel: depth, engines and space for the reviews, kept by the core. A change is saved at
// once, and the next one waits for the answer: a smaller space limit takes a while to apply.
// =============================================================
const engineDialog = document.getElementById("engine-dialog");
// what Analyze asks for: the depth of the panel, the default one if the settings do not load
let panelDepth = invoke("settings").then((s) => s.depth, () => 15);

(async function bindEngineDialog() {
  const fields = ["engine-depth", "engine-engines", "engine-cache"].map((id) => document.getElementById(id));
  const [depth, engines, cache] = fields;
  const status = document.getElementById("engine-status");
  let limits, settings;
  try {
    [limits, settings] = await Promise.all([invoke("engine_limits"), invoke("settings")]);
  } catch { return; }  // no limits: the button stays disabled

  for (let n = limits.depth.min; n <= limits.depth.max; n++) depth.add(new Option(n, n));
  for (let n = limits.engines.min; n <= limits.engines.max; n++) {
    engines.add(new Option(t("engine.engines_option", { n, cores: limits.cores }), n));
  }
  cache.add(new Option(t("engine.cache_none"), ""));
  cache.add(new Option("1 GB", 1024));
  cache.add(new Option("500 MB", 500));

  function show() {
    depth.value = panelDepth = settings.depth;
    engines.value = settings.engines;
    cache.value = settings.cache_limit_mb ?? "";
    const mb = Math.round(settings.cache_used_bytes / 1048576);
    document.getElementById("engine-used").textContent = t("engine.cache_used", { mb });
  }

  async function ask(command, args) {
    const focused = document.activeElement;
    for (const field of fields) field.disabled = true;
    try {
      settings = await invoke(command, args);
      status.textContent = "";
    } catch (err) {
      status.textContent = errorText(err);
    }
    for (const field of fields) field.disabled = false;
    show();
    if (fields.includes(focused)) focused.focus();  // a disabled field loses the keyboard
  }

  for (const field of fields) {
    field.addEventListener("change", () => {
      panelDepth = +depth.value;
      status.textContent = t("engine.saving");
      // explore_depth is the review page's: it goes back as it came
      const { cache_used_bytes, ...saved } = settings;
      ask("save_settings", { settings: {
        ...saved, depth: +depth.value, engines: +engines.value, cache_limit_mb: +cache.value || null,
      } });
    });
  }

  const button = document.getElementById("btn-engine");
  button.addEventListener("click", () => {
    engineDialog.showModal();
    if (depth.disabled) return;  // a save is on its way: its answer is the one to wait for
    status.textContent = "";
    ask("settings");  // the space used and the explore depth move with the reviews
  });
  show();
  button.disabled = false;
})();

// =============================================================
// Credits and licenses. The full texts are half a megabyte: they load when somebody opens them.
// =============================================================
document.getElementById("btn-credits").addEventListener("click", () => {
  document.getElementById("credits-dialog").showModal();
});
document.getElementById("credits-texts").addEventListener("toggle", async (e) => {
  const texts = await fetch("licenses.txt");
  e.target.querySelector("pre").textContent = await texts.text();
}, { once: true });

// =============================================================
// The depth menu of a card closes with a tap outside it, Esc or the back button.
// =============================================================
const openMenu = () => wrapper.querySelector("details[open]");

// The tap that closes it does nothing else: the card under the finger must not open.
document.addEventListener("click", (e) => {
  const menu = openMenu();
  if (!menu || menu.contains(e.target)) return;
  menu.open = false;
  e.preventDefault();
  e.stopPropagation();
}, true);

document.addEventListener("keydown", (e) => {
  const menu = openMenu();
  if (e.key !== "Escape" || !menu) return;
  if (menu.contains(document.activeElement)) menu.querySelector("summary").focus();
  menu.open = false;
});

// The free board is the review page with no game.
document.getElementById("btn-free-board").addEventListener("click", () => {
  sessionStorage.setItem("review", JSON.stringify({ board: true }));
  window.location.href = "review.html";
});

document.getElementById("btn-puzzles").addEventListener("click", () => {
  sessionStorage.setItem("review", JSON.stringify({ puzzles: true }));
  window.location.href = "review.html";
});

// Android only: the back button of the phone. It closes the dialog or the menu, else the app.
onBackButton(() => {
  const dialog = document.querySelector("dialog[open]");
  if (dialog) dialog.close();
  else if (openMenu()) openMenu().open = false;
  else invoke("quit");
});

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

/** The buttons of a card; `saved` is the deepest depth analyzed, if there is one. */
function actionsHtml(saved) {
  const main = (label) => `<button type="button" class="btn btn-success btn-sm flex-fill">${t(label)}</button>`;
  if (!saved) return `<div class="d-flex">${main("game.analyze_btn")}</div>`;
  let depths = "";
  for (let depth = saved + 1; depth <= 22; depth++) {
    depths += `<button type="button" class="btn btn-outline-dark btn-sm" data-depth="${depth}">
      ${t("game.depth_option", { depth })}</button>`;
  }
  const deeper = depths && `<details class="deeper flex-fill">
    <summary class="btn btn-outline-dark btn-sm dropdown-toggle w-100">${t("game.reanalyze_btn")}</summary>
    <div class="deeper-list">${depths}</div>
  </details>`;
  return `<p class="card-text small mb-2">${t("game.analyzed", { depth: saved })}</p>
    <div class="deeper-row d-flex gap-2">${deeper}${main("game.review_btn")}</div>`;
}

/** Builds the cards once; returns the player lines still without country, by name in lower case. */
function renderGames(username, games) {
  const waiting = new Map();
  const cards = document.createDocumentFragment();
  const open = (game, depth) => {
    sessionStorage.setItem("review", JSON.stringify({ id: game.id, account: username, depth }));
    sessionStorage.setItem("list", JSON.stringify({ ...view, opened: game.id }));
    window.location.href = "review.html";
  };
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
          ${actionsHtml(game.depths.at(-1))}
        </div>
      </div>
    `;
    // without a depth the review page opens the saved review
    col.querySelector(".game-card").addEventListener("click", async (e) => {
      const deeper = e.target.closest("[data-depth]");
      if (deeper) open(game, +deeper.dataset.depth);
      else if (!e.target.closest("details")) open(game, game.depths.length ? undefined : await panelDepth);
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

/** The answer of `games`; `saved` takes a month the app has without asking the site. A search
 *  already in flight is not sent again. */
function askGames(site, username, month, saved) {
  const key = JSON.stringify([site, username.toLowerCase(), month, saved]);
  if (!asking.has(key)) {
    const answer = invoke("games", { site, username, month, saved }).finally(() => asking.delete(key));
    asking.set(key, answer);
  }
  return asking.get(key);
}

/** What is on screen while a list is on its way. */
function showWaiting() {
  wrapper.textContent = "";
  setStatus(t("dashboard.fetching"));
}

async function loadList(site, username, month, saved = false) {
  clearTimeout(tapped);
  const turn = ++latest;
  showWaiting();
  let list;
  try {
    list = await askGames(site, username, month, saved);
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

// Coming back from the review: the same account and month, with its card in view. Else the site of the last account.
(async function start() {
  const saved = JSON.parse(sessionStorage.getItem("list"));
  if (saved) {
    form.elements.site.value = saved.site;
    usernameInput.value = saved.username;
    loadList(saved.site, saved.username, saved.month, true).then(() => {
      wrapper.querySelector(`[data-id="${saved.opened}"]`)?.scrollIntoView({ block: "center" });
    });
  }
  const accounts = await showRecent();
  if (!saved && accounts.length) form.elements.site.value = accounts[0].site;
})();
