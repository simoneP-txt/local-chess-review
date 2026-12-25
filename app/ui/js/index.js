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

let shown = null;         // the list on screen, as `games` answered it
let statusHtml = () => "";  // the message above it, asked again when the language changes
let view = null;  // what the month arrows move from: {site, username, month, first, current}
let latest = 0;   // the number of the newest search: an older answer paints nothing
let tapped = 0;   // the timer of the arrows
const asking = new Map();  // the searches being answered: the same one again joins it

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

setBar({ section: "games", title: "Chess Review", back: () => {
  if (openMenu()) openMenu().open = false;
  else invoke("quit");
} });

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
/** `html` is a function: a change of language calls it again. */
function setStatus(html) {
  statusHtml = html;
  statusEl.innerHTML = html();
}

function showError(err) {
  setStatus(() => alertHtml(escapeHtml(errorText(err)), "danger"));
}

const alertHtml = (html, kind = "info") => `<div class="alert alert-${kind} d-inline-block">${html}</div>`;

function resultLabel(r) {
  if (r === "win")  return `<span class="result-win">${t("game.win")}</span>`;
  if (r === "loss") return `<span class="result-loss">${t("game.loss")}</span>`;
  return `<span class="result-draw">${t("game.draw")}</span>`;
}

/** Render a small player block: avatar + flag + name + (Elo). */
function playerBlock(name, country, rating, avatar) {
  return `
    <div class="player-line" data-player="${escapeHtml(name.toLowerCase())}">
      ${avatarHtml(avatar, name)}
      <span class="flag">${flagEmoji(country)}</span>
      <span class="name">${escapeHtml(name)}</span>
      <span class="elo">(${rating || "—"})</span>
    </div>
  `;
}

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

function renderGames(username, games) {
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
      else if (!e.target.closest("details")) open(game, game.depths.length ? undefined : (await appSettings()).depth);
    });
    cards.appendChild(col);
  }
  wrapper.replaceChildren(cards);
}

/** Countries and avatars, a request at a time, until a failure or a newer list. */
async function loadPlayers(turn, site, games) {
  const sides = games.flatMap((game) => ["white", "black"].map((color) => ({ game, color })))
    .filter(({ game, color }) => game[`${color}_country`] === null);
  const waiting = new Map();  // the name as the site writes it, by name in lower case
  for (const { game, color } of sides) {
    const key = game[color].toLowerCase();
    if (!waiting.has(key)) waiting.set(key, game[color]);
  }
  while (waiting.size && turn === latest) {
    let players;
    try {
      players = await invoke("players", { site, names: [...waiting.values()] });
    } catch { return; }  // the flags stay white until the next search
    if (turn !== latest) return;
    const before = waiting.size;
    for (const player of players) {
      const key = player.name.toLowerCase();
      if (!waiting.has(key)) continue;
      // in the games too: a change of language draws the list again
      for (const { game, color } of sides.filter(({ game, color }) => game[color].toLowerCase() === key)) {
        game[`${color}_country`] = player.country;
        game[`${color}_avatar`] = player.avatar;
      }
      for (const line of wrapper.querySelectorAll(`[data-player="${CSS.escape(key)}"]`)) {
        line.querySelector(".flag").textContent = flagEmoji(player.country);
        line.querySelector(".avatar").outerHTML = avatarHtml(player.avatar, line.querySelector(".name").textContent);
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
  shown = null;
  wrapper.textContent = "";
  setStatus(() => alertHtml(t("dashboard.fetching")));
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
  setStatus(() => (list.notice
    ? `<div class="alert alert-warning">${escapeHtml(t("notice.saved_copy", { reason: errorText(list.notice) }))}</div>` : "")
    + alertHtml(list.games.length
      ? t("dashboard.found_games", { count: list.games.length, username: escapeHtml(list.username) })
      : t("month.empty")));
  shown = list;
  renderGames(list.username, list.games);
  showRecent();
  loadPlayers(turn, site, list.games);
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

monthPrev.addEventListener("click", () => step(-1));
monthNext.addEventListener("click", () => step(1));

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const username = usernameInput.value.trim();
  if (username) search(form.elements.site.value, username);
});

document.addEventListener("langchange", () => {
  if (view) showMonth();
  setStatus(statusHtml);
  if (shown) renderGames(shown.username, shown.games);
  showRecent();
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
