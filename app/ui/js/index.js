/* ==========================================
   Games - account search, months, the list and the last review
   ========================================== */

const page = byId("games");
const form = byId("search-form");
const usernameInput = byId("username");
const monthNav = byId("month-nav");
const monthSelect = byId("month");
const monthPrev = byId("month-prev");
const monthNext = byId("month-next");
const statusEl = byId("status");
const gameList = byId("game-list");
const lastBox = byId("last-review");

const SITES = { chesscom: "Chess.com", lichess: "Lichess" };

// Leaving the loading screen ends its analysis here: a page that closes may not get to say it.
invoke("cancel_analysis");
// a list back from the page cache runs nothing: it loads again, to cancel and to show what is saved now
addEventListener("pageshow", (e) => { if (e.persisted) window.location.reload(); });

let shown = null;         // the list on screen, as `games` answered it
let statusHtml = () => "";  // the message above it, asked again when the language changes
let view = null;  // what the months move from: {site, username, month, first, current}
let filter = "all";       // or "analyzed", "missing"
let latest = 0;   // the number of the newest search: an older answer paints nothing
let tapped = 0;   // the timer of the months
const asking = new Map();  // the searches being answered: the same one again joins it
const details = new Map();  // what `game_details` answered, by id
let lastReview = null;    // {id, account, ply}, and the `game` and `accuracy` of it once they are known
let newVersion = null;    // newer than this one, once told
let formInUse = false;    // somebody is writing in the form since the last request: its answer does not fold it

setBar({ section: "games", title: "Chess Review", back: () => window.android.leave() });
if (window.android) usernameInput.removeAttribute("list");  // it covers the keyboard, and the same names are below

byId("btn-change").insertAdjacentHTML("afterbegin", icon("search", 18));
byId("btn-search").insertAdjacentHTML("afterbegin", icon("search", 18));
monthPrev.innerHTML = icon("back");
monthNext.innerHTML = icon("next");
monthSelect.insertAdjacentHTML("afterend", icon("down", 18));

/** Opens the review page, which reads `review`; the list comes back as it is now. */
function openReview(review) {
  sessionStorage.setItem("review", JSON.stringify(review));
  if (view) remember(review.id);
  window.location.href = "review.html";
}

function remember(opened) {
  sessionStorage.setItem("list", JSON.stringify({ ...view, filter, opened }));
}

// =============================================================
// Recent accounts, kept by the app: chips that start a search, and the
// <datalist> for autocomplete.
// =============================================================
async function showRecent() {
  let accounts = [];
  try { accounts = await invoke("recent_accounts"); }
  catch (err) { showError(err); }

  const recentButtons = () => [...byId("recent-list").querySelectorAll("button")];
  const place = recentButtons().indexOf(document.activeElement);
  const focused = document.activeElement.outerHTML;
  byId("recents").hidden = !accounts.length;
  byId("recent-usernames").innerHTML = [...new Set(accounts.map((a) => a.name))]
    .map((n) => `<option value="${escapeHtml(n)}"></option>`).join("");
  byId("recent-list").replaceChildren(...accounts.map(({ site, name }) => {
    const chip = document.createElement("div");
    chip.className = "chip recent-chip";
    chip.innerHTML = `<button type="button" class="recent-open"><b class="cut">${escapeHtml(name)}</b>
        <span class="muted fine">${SITES[site]}</span></button>
      <button type="button" class="recent-remove" aria-label="${escapeHtml(t("games.remove_recent", { name }))}">${icon("close", 16)}</button>`;
    const [open, remove] = chip.children;
    open.addEventListener("click", () => {
      form.elements.site.value = site;
      usernameInput.value = name;
      search(site, name);
    });
    remove.addEventListener("click", async (e) => {
      if (e.detail > 1) return;  // the next search is under the mouse now
      try { await invoke("forget_account", { site, name }); }
      catch (err) { showError(err); return; }
      showRecent();
    });
    return chip;
  }));
  if (place >= 0) {  // the keyboard stays on its button, or goes to the next one when that is gone
    const now = recentButtons();
    (now.find((button) => button.outerHTML === focused) ?? now[Math.min(place, now.length - 1)] ?? usernameInput).focus();
  }
  return accounts;
}

// =============================================================
// A newer version of the app: what the core already knows, then what the site says
// =============================================================
async function loadNews(ask) {
  const version = await invoke("new_version", { ask }).catch(() => null);
  if (!version || version === newVersion || version === readStored("chessreview.hidden-version")) return;
  newVersion = version;
  const late = ask && byId("news").hidden;
  if (late) page.append(byId("news"));  // at the bottom of the window: nothing moves from under a finger
  showNews();
  if (late) page.ariaNotify?.(t("news.out", { version }));
}

// The app back in front, maybe after days: a phone tells the page that it is visible, Windows only that it has the focus.
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") loadNews(true); });
addEventListener("focus", () => loadNews(true));

function showNews() {
  const news = byId("news");
  news.innerHTML = `<span class="grow">${escapeHtml(t("news.out", { version: newVersion }))}</span>
    <button type="button" class="button quiet">${t("news.download")}</button>
    <button type="button" class="button square" aria-label="${escapeHtml(t("news.hide"))}">${icon("close", 22)}</button>`;
  const [download, hide] = news.querySelectorAll("button");
  download.addEventListener("click", () => openSite(false));
  hide.addEventListener("click", () => {
    writeStored("chessreview.hidden-version", newVersion);
    news.hidden = true;
    page.focus({ preventScroll: true });
  });
  news.hidden = false;
}

// =============================================================
// Last review: the game the review page wrote down
// =============================================================
async function loadLastReview() {
  try {
    const { id, account, ply } = JSON.parse(readStored("chessreview.last"));
    if (!Number.isInteger(id) || typeof account !== "string" || !Number.isInteger(ply)) return;
    lastReview = { id, account, ply };
    showLastReview();
    const [game, [found]] = await Promise.all([invoke("game", { id, account }), invoke("game_details", { ids: [id] })]);
    if (!found?.accuracy) throw { key: "error.game_not_found" };
    lastReview = { id, account, ply, game, accuracy: found.accuracy };
    const focused = lastBox.contains(document.activeElement);
    showLastReview();
    if (focused) lastBox.querySelector("button").focus();
  } catch (err) {  // nothing written, or a game that is not saved any more
    lastReview = null;
    lastBox.hidden = true;
    if (err.key === "error.game_not_found") writeStored("chessreview.last", "");  // no place kept for it next time
  }
}

/** Without the game yet, its box has the same height and no figures. */
function showLastReview() {
  const { game, accuracy, ...review } = lastReview;
  const score = (color) => `<div>
    <dt><span class="dot ${color}" role="img" aria-label="${t(`game.${color}`)}"></span><span class="cut">${game ? escapeHtml(playerName(game, color)) : "&nbsp;"}</span></dt>
    <dd class="mono">${game ? formatNumber(accuracy[color], 1) : "&nbsp;"}</dd></div>`;
  lastBox.innerHTML = `<p class="fine"><b>${t("games.last")}</b></p>
    <h2 class="heading cut" id="last-title">${game ? escapeHtml(t("game.against", { name: opponent(game) })) : "&nbsp;"}</h2>
    <dl>${score("white")}${score("black")}</dl>
    <button type="button" class="button petrol">${t("games.resume")}${icon("next", 16)}</button>`;
  lastBox.querySelector("button").addEventListener("click", () => openReview(review));
  lastBox.hidden = false;
}

// =============================================================
// Games list
// =============================================================
/** `html` is a function: a change of language calls it again. */
function setStatus(html) {
  byId("results").hidden = false;
  statusHtml = html;
  statusEl.innerHTML = html();
}

function showError(err) {
  setStatus(() => noticeHtml(escapeHtml(errorText(err)), true));
  statusEl.scrollIntoView({ block: "nearest" });  // on a phone it comes after the recent searches
}

const noticeHtml = (html, mark) => `<p class="notice">${mark ? icon("info", 22) : ""}<span>${html}</span></p>`;

const opponent = (game) => playerName(game, game.user_color === "white" ? "black" : "white");

function countText(count) {
  return t(count === 1 ? "games.count_one" : "games.count", { count });
}

function playerHtml(game, color) {
  const name = playerName(game, color);
  return `<span class="player" data-player="${escapeHtml(name.toLowerCase())}">
    <span class="portrait">${avatarHtml(game[`${color}_avatar`], name)}<span class="dot ${color}" role="img" aria-label="${t(`game.${color}`)}"></span></span>
    <b class="cut">${escapeHtml(name)}</b> <span class="muted">${game[`${color}_rating`] ?? ""}</span>
    <span class="flag-place">${flagHtml(game[`${color}_country`])}</span></span>`;
}

function openingHtml(game) {
  const name = details.get(game.id)?.opening;
  return name ? ` · ${escapeHtml(name.split(":")[0])}` : "";
}

/** The accuracy of the account searched. */
function precisionHtml(game) {
  const accuracy = game.depths.length && details.get(game.id)?.accuracy;
  return accuracy
    ? `<span class="word">${t("game.accuracy")}</span> <b class="mono">${formatNumber(accuracy[game.user_color], 1)}</b>` : "";
}

function gameHtml(game, dayMonth) {
  const analyzed = game.depths.length > 0;
  const [result, action] = [t(`game.${game.result}`), t(analyzed ? "game.open" : "game.analyze")];
  return `<li class="game${analyzed ? " analyzed" : ""}" data-id="${game.id}">
    <span class="out ${game.result}"><span aria-hidden="true">${result[0]}</span><span class="sr-only">${result}</span></span>
    <span class="players">${playerHtml(game, "white")}${playerHtml(game, "black")}</span>
    <span class="line"><span class="about muted fine cut">${dayMonth.format(game.ended_at * 1000)} · ${escapeHtml(formatTimeControl(game.time_control) || speedName(game.time_class))}<span class="opening">${openingHtml(game)}</span></span>
      <span class="precision">${precisionHtml(game)}</span></span>
    <button type="button" class="button ${analyzed ? "petrol" : "quiet"}" aria-label="${escapeHtml(`${action} ${t("game.against", { name: opponent(game) })}`)}"><span>${action}</span>${icon("next", 22)}</button>
  </li>`;
}

function showGames() {
  const { username, games } = shown;
  byId("found").hidden = !games.length;
  byId("found-title").innerHTML = `${countText(games.length)}<span class="of"> ${escapeHtml(t("games.of", { name: username }))}</span>`;
  const dayMonth = new Intl.DateTimeFormat(getCurrentLang(), { day: "numeric", month: "short" });  // one for the list: making it is slow
  gameList.innerHTML = games.map((game) => gameHtml(game, dayMonth)).join("");
  showFilter();
}

function showFilter() {
  const all = shown.games.length, analyzed = shown.games.filter((game) => game.depths.length).length;
  const counts = { all, analyzed, missing: all - analyzed };
  const focused = document.activeElement.dataset.filter;
  byId("filters").innerHTML = Object.entries(counts).map(([key, count]) =>
    `<button type="button" class="chip" data-filter="${key}" aria-pressed="${key === filter}">${t(`games.${key}`)} · ${count}</button>`).join("");
  if (focused) byId("filters").querySelector(`[data-filter=${focused}]`).focus();
  gameList.dataset.filter = filter;
  byId("filter-empty").textContent = counts[filter] ? "" : t(`games.no_${filter}`);
}

byId("filters").addEventListener("click", (e) => {
  const chosen = e.target.closest("[data-filter]")?.dataset.filter;
  if (!chosen) return;
  filter = chosen;
  remember();
  showFilter();
});

gameList.addEventListener("click", async (e) => {
  const id = Number(e.target.closest(".game")?.dataset.id);
  if (!id) return;
  const { username, games } = shown;
  const analyzed = games.find((game) => game.id === id).depths.length > 0;
  // without a depth the review page opens the saved review
  openReview({ id, account: username, depth: analyzed ? undefined : (await appSettings()).depth });
});

/** Openings and accuracies, ten games at a time, until a failure or a newer list. */
async function loadDetails(turn, games) {
  const missing = games.filter((game) => !details.has(game.id));
  while (missing.length && turn === latest) {
    const group = missing.splice(0, 10);
    let answer;
    try { answer = await invoke("game_details", { ids: group.map((game) => game.id) }); }
    catch { return; }  // the list does without until the next search
    for (const found of answer) details.set(found.id, found);
    if (turn !== latest) return;
    for (const game of group) {
      const row = gameList.querySelector(`[data-id="${game.id}"]`);
      row.querySelector(".opening").innerHTML = openingHtml(game);
      row.querySelector(".precision").innerHTML = precisionHtml(game);
    }
  }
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
    } catch { return; }  // no flags until the next search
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
      for (const line of gameList.querySelectorAll(`[data-player="${CSS.escape(key)}"]`)) {
        line.querySelector(".flag-place").innerHTML = flagHtml(player.country);
        line.querySelector(".avatar").outerHTML = avatarHtml(player.avatar, line.querySelector("b").textContent);
      }
      waiting.delete(key);
    }
    if (waiting.size === before) return;
  }
}

// =============================================================
// Months
// =============================================================
function monthAfter(month, months) {
  const [year, number] = month.split("-").map(Number);
  return new Date(Date.UTC(year, number - 1 + months)).toISOString().slice(0, 7);
}

function monthName(month) {
  // joined here: Spanish would put a "de" in between, and the list of the months is narrow on a phone
  const name = new Date(`${month}-01`).toLocaleDateString(getCurrentLang(), { month: "long", timeZone: "UTC" });
  return `${name[0].toUpperCase()}${name.slice(1)} ${month.slice(0, 4)}`;
}

function showMonth() {
  const { site, username, month, first, current } = view;
  byId("account-name").textContent = username;
  byId("account-site").textContent = SITES[site];
  const options = [];
  for (let m = current; m >= first; m = monthAfter(m, -1)) options.push(new Option(monthName(m), m));
  monthSelect.replaceChildren(...options);
  monthSelect.value = month;
  const focused = document.activeElement;
  monthSelect.disabled = false;
  monthPrev.disabled = month <= first;
  monthNext.disabled = month >= current;
  monthNav.hidden = false;
  // an arrow that turns off loses the keyboard: the other one takes it
  if (focused === monthPrev && monthPrev.disabled) monthNext.focus();
  if (focused === monthNext && monthNext.disabled) monthPrev.focus();
}

/** Moves from the month chosen last, not from the one on screen, and asks when the taps stop. */
function goToMonth(month) {
  formInUse = false;
  view.month = month;
  showMonth();
  latest++;  // what is in flight belongs to a month no longer wanted
  showWaiting();
  clearTimeout(tapped);
  const asked = { ...view };
  tapped = setTimeout(() => loadList(asked.site, asked.username, asked.month), 300);
}

monthPrev.addEventListener("click", () => goToMonth(monthAfter(view.month, -1)));
monthNext.addEventListener("click", () => goToMonth(monthAfter(view.month, 1)));
monthSelect.addEventListener("change", () => goToMonth(monthSelect.value));

// =============================================================
// Search
// =============================================================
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
  byId("found").hidden = true;
  gameList.textContent = "";
  setStatus(() => noticeHtml(t("games.fetching")));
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
    } else if (!view) monthNav.hidden = true;
    return;
  }
  if (turn !== latest) return;
  await showRecent();  // first, as it is above the list
  if (turn !== latest) return;

  view = { site, username: list.username, month: list.month,
           first: list.first_month, current: list.current_month };
  remember();
  showMonth();
  if (!formInUse) fold();
  setStatus(() => (list.notice
    ? noticeHtml(escapeHtml(t("notice.saved_copy", { reason: errorText(list.notice) })), true) : "")
    + (list.games.length ? `<span class="sr-only">${countText(list.games.length)}</span>` : noticeHtml(t("month.empty"))));
  shown = list;
  showGames();
  loadDetails(turn, list.games);
  loadPlayers(turn, site, list.games);
}

/** On a phone only the account and the month stay. The keyboard does not stay on what is hidden. */
function fold() {
  page.classList.add("folded");
  const focused = document.activeElement;
  if (focused !== document.body && !focused.checkVisibility()) byId("btn-change").focus();
}

/** A new account: the months come back with its first answer. */
function search(site, username) {
  view = null;
  filter = "all";
  formInUse = false;
  page.classList.remove("folded");
  for (const control of [monthPrev, monthSelect, monthNext]) control.disabled = true;
  loadList(site, username, null);
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (window.android) usernameInput.blur();  // the keyboard goes: it would cover the answer
  const username = usernameInput.value.trim();
  if (username) search(form.elements.site.value, username);
});

byId("btn-change").addEventListener("click", () => {
  page.classList.remove("folded");
  usernameInput.focus();
  usernameInput.select();  // a new name takes its place
});
for (const type of ["focusin", "input"]) {
  form.addEventListener(type, (e) => { if (e.target.matches("input")) formInUse = true; });
}

document.addEventListener("langchange", () => {
  if (view) showMonth();
  if (!byId("results").hidden) setStatus(statusHtml);
  if (shown) showGames();
  if (lastReview) showLastReview();
  if (!byId("news").hidden) showNews();
  showRecent();
});

/* The first time the app opens: the two choices of the engine panel that change the wait. */
function welcome() {
  if (readStored("chessreview.welcomed")) return false;
  writeStored("chessreview.welcomed", "yes");
  document.body.insertAdjacentHTML("beforeend", `
    <dialog class="sheet narrow question" id="welcome-dialog" data-i18n-label="welcome.title" tabindex="-1" autofocus>
      ${sheetHead(heading("welcome.title"))}
      <p><b data-i18n="engine.depth"></b><span data-i18n="welcome.depth"></span></p>
      <p><b data-i18n="engine.engines"></b><span data-i18n="welcome.engines"></span></p>
      <p class="muted bar-narrow" data-i18n="welcome.where"></p>
      <form method="dialog">
        <button class="button" data-i18n="welcome.keep"></button>
        <button type="button" class="button petrol" data-panel="engine-dialog" data-i18n="welcome.choose" ${byId("btn-engine").disabled ? "disabled" : ""}></button>
      </form>
    </dialog>`);
  applyI18nToDom();
  openPanel(byId("welcome-dialog"), byId(fullBar.matches ? "btn-engine" : "btn-menu"));
  return true;
}

function openSite(privacy) {
  invoke("open_site", { lang: getCurrentLang(), privacy }).catch(showError);
}

/* After a crash, once: a form to report it, that the person sees before sending. */
async function askAboutCrash() {
  // "": Android knows that nothing went wrong. Nothing at all, where the system does not say: the core may know.
  const reason = window.android?.lastExit?.();
  await window.__TAURI__.web?.firstPanel();  // only in a browser: how to add it to the Home Screen
  if (welcome() || reason === "") return;
  const error = [await invoke("last_crash").catch(() => null), reason].filter(Boolean).join("; ");
  if (!error) return;
  document.body.insertAdjacentHTML("beforeend", `
    <dialog class="sheet narrow question" id="crash-dialog" data-i18n-label="crash.title" tabindex="-1" autofocus>
      ${sheetHead(heading("crash.title"))}
      <p data-i18n="crash.ask"></p>
      <form method="dialog">
        <button class="button" data-i18n="crash.no"></button>
        <button class="button petrol" value="report" data-i18n="crash.report"></button>
        <button class="button quiet" type="button" data-i18n="crash.privacy"></button>
      </form>
    </dialog>`);
  applyI18nToDom();
  const panel = byId("crash-dialog");
  panel.querySelector(".quiet").addEventListener("click", () => openSite(true));
  panel.addEventListener("close", async () => {
    if (panel.returnValue !== "report") return;
    try { await invoke("report_crash", { lang: getCurrentLang(), system: await systemName(), error }); }
    catch (err) { showError(err); }
  });
  openPanel(panel, byId(fullBar.matches ? "btn-gear" : "btn-menu"));
}

document.fonts.ready.then(askAboutCrash);  // a panel hangs from its button, which is as wide as its text

// Coming back from the review: the same account, month and filter, with its row in view. Else the site of the last account.
(async function start() {
  const saved = JSON.parse(sessionStorage.getItem("list"));
  if (saved) {
    form.elements.site.value = saved.site;
    usernameInput.value = saved.username;
    filter = saved.filter ?? "all";
    if (saved.first) {
      const { site, username, month, first, current } = saved;
      view = { site, username, month, first, current };
      showMonth();
      fold();
    }
  }
  // from the top down, so that nothing is pushed away from under a finger
  const accounts = await showRecent();
  if (!saved && accounts.length) form.elements.site.value = accounts[0].site;
  await loadNews(false);
  loadNews(true);  // not waited for: without a good network it takes long
  loadLastReview();
  if (!saved || latest) return;  // somebody has already asked for something else
  await loadList(saved.site, saved.username, saved.month, true);
  // its analysis may have taken it out of the filter: the next row then, or the one before
  const rows = [...gameList.children].filter((row) => row.checkVisibility() || row.dataset.id === String(saved.opened));
  const at = rows.findIndex((row) => row.dataset.id === String(saved.opened));
  const row = [rows[at], rows[at + 1], rows[at - 1]].find((near) => near?.checkVisibility());
  if (at >= 0) row?.scrollIntoView({ block: "center" });
})();
