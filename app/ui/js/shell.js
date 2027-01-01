/* What the two pages share: the bar, the drawer, the panels, the state of the engine, theme and language. */

/* The windows with the whole bar (D and E of the design): there a panel drops from the button that opens it. */
const fullBar = matchMedia("(aspect-ratio > 1) and (min-width: 940px) and (min-height: 660px)");

/* The top of a <dialog class="sheet">: the title and its ✕. HTML added after the page is ready needs applyI18nToDom(). */
const sheetHead = (title) => `<div class="sheet-head">${title}
  <button type="button" class="sheet-close" data-i18n-label="common.close">${icon("close", 24)}</button></div>`;
const heading = (key) => `<h2 class="heading grow" data-i18n="${key}"></h2>`;

/* The bar and the panels, built here so the two pages have the same ones. */
{
const LOGO = `<svg width="1.75rem" height="1.75rem" viewBox="0 0 28 28" aria-hidden="true">
  <rect x="1" y="1" width="12" height="12" rx="2.5" fill="#FBF8F0"/><rect x="15" y="1" width="12" height="12" rx="2.5" fill="#4A8590"/>
  <rect x="1" y="15" width="12" height="12" rx="2.5" fill="#4A8590"/>
  <rect x="15.75" y="15.75" width="10.5" height="10.5" rx="2" fill="#E8A33D" stroke="#14262B" stroke-width="1.5"/></svg>`;

const ENGINE_STATE = `<span class="engine-state"><span class="led"></span><span></span></span>`;

const themeChoice = `<div class="segment" role="group" data-i18n-label="theme.title">${["system", "light", "dark"].map((theme) =>
  `<button type="button" data-theme-choice="${theme}" data-i18n="theme.${theme}"></button>`).join("")}</div>`;
// Italian and English have a button each; the third one opens the panel of the others and shows which of them is on.
const langChoice = () => `<div class="segment lang-choice" role="group" data-i18n-label="lang.title">${Object.entries(LANGS).slice(0, 2).map(([lang, name]) =>
  `<button type="button" data-lang-choice="${lang}" lang="${lang}" aria-label="${name}">${lang.toUpperCase()}</button>`).join("")}
  <button type="button" data-panel="lang-dialog"><span></span>${icon("down", 16)}</button></div>`;
const themeRow = `<div class="setting"><span data-i18n="theme.title"></span>${themeChoice}</div>`;
const langRow = `<div class="setting"><span data-i18n="lang.title"></span>${langChoice()}</div>`;

const engineRow = (id, label, note = "") => `<div class="setting"><span><label for="${id}" data-i18n="${label}"></label>${note}</span>
  <span class="select compact"><select id="${id}"></select>${icon("down", 16)}</span></div>`;

const link = (cls, section, href, content) => `<a class="${cls}" data-section="${section}" href="${href}">${content}</a>`;

byId("bar").innerHTML = `
  <button type="button" class="bar-icon bar-narrow" id="btn-menu" data-panel="drawer" data-i18n-label="menu.title">${icon("menu", 24)}</button>
  <button type="button" class="bar-icon bar-narrow" id="btn-back-nav" data-i18n-label="common.back" hidden>${icon("back", 24)}</button>
  <span class="logo bar-wide">${LOGO}Chess Review</span>
  <nav class="bar-wide" data-i18n-label="menu.title">
    ${link("bar-link", "games", "index.html", `${icon("back", 18)}<span data-i18n="menu.games"></span>`)}
    ${link("bar-link", "puzzles", "review.html", `<span data-i18n="menu.puzzles"></span>`)}
    <a class="bar-link" data-section="board" href="review.html" data-i18n-label="menu.board" data-i18n="menu.board_short"></a>
  </nav>
  <span class="bar-title bar-narrow grow"><b id="bar-title" class="cut"></b><small id="bar-subtitle" class="cut"></small></span>
  <span class="bar-wide grow"></span>
  <button type="button" class="bar-icon bar-narrow" id="btn-bar-flip" data-i18n-label="menu.flip" hidden>${icon("flip", 22)}</button>
  <button type="button" class="bar-icon bar-narrow" id="btn-more" data-panel="more-dialog" data-i18n-label="menu.more" hidden>${icon("more", 24)}</button>
  <button type="button" class="bar-state bar-wide" id="btn-engine" data-panel="engine-dialog" disabled>${ENGINE_STATE}${icon("down", 16)}</button>
  <button type="button" class="bar-icon bar-wide" id="btn-gear" data-panel="gear-dialog" data-i18n-label="menu.settings">${icon("gear", 22)}</button>
  <button type="button" class="bar-icon bar-wide" id="btn-theme" data-panel="theme-dialog" data-i18n-label="theme.title">${icon("moon", 22)}</button>`;

// The licenses are in English whatever the language of the app. The full texts are in licenses.txt, written by scripts/licenses.py.
document.body.insertAdjacentHTML("beforeend", `
  <dialog class="drawer" id="drawer" data-i18n-label="menu.title">
    <span class="logo">${LOGO}Chess Review</span>
    <nav>
      ${link("drawer-item", "games", "index.html", `${icon("list", 22)}<span data-i18n="menu.games"></span>`)}
      ${link("drawer-item", "puzzles", "review.html", `${icon("puzzle", 22)}<span class="grow" data-i18n="menu.puzzles"></span><span class="drawer-note mono" id="drawer-elo"></span>`)}
      ${link("drawer-item", "board", "review.html", `${icon("board", 22)}<span data-i18n="menu.board"></span>`)}
    </nav>
    <hr>
    <button type="button" class="drawer-item" data-panel="engine-dialog" disabled>${icon("gear", 22)}<span class="grow" data-i18n="engine.title"></span><span class="drawer-note">${ENGINE_STATE}</span></button>
    <div class="drawer-item drawer-choice">${icon("moon", 22)}<span class="grow" data-i18n="theme.title"></span>${themeChoice}</div>
    <div class="drawer-item drawer-choice">${icon("lang", 22)}<span class="grow" data-i18n="lang.title"></span>${langChoice()}</div>
    <button type="button" class="drawer-item" data-panel="credits-dialog">${icon("info", 22)}<span data-i18n="credits.title"></span></button>
    <button type="button" class="drawer-item" data-feedback>${icon("feedback", 22)}<span data-i18n="feedback.give"></span></button>
  </dialog>

  <dialog class="sheet narrow" id="more-dialog" data-i18n-label="menu.more">
    ${sheetHead(heading("menu.more"))}
    <div id="more-items"></div>
    <button type="button" class="setting" data-panel="engine-dialog" disabled>${icon("gear", 22)}<span data-i18n="engine.title"></span>${ENGINE_STATE}</button>
    ${themeRow}${langRow}
  </dialog>

  <dialog class="sheet narrow" id="gear-dialog" data-i18n-label="menu.settings">
    ${sheetHead(heading("menu.settings"))}${langRow}
    <button type="button" class="setting" data-panel="credits-dialog"><span data-i18n="credits.title"></span>${icon("next", 18)}</button>
    <button type="button" class="setting" data-feedback><span data-i18n="feedback.give"></span>${icon("arrow", 18)}</button>
  </dialog>

  <dialog class="sheet narrow" id="lang-dialog" data-i18n-label="lang.others">
    ${sheetHead(heading("lang.others"))}
    ${Object.entries(LANGS).slice(2).map(([lang, name]) =>
      `<button type="button" class="setting" data-lang-choice="${lang}" lang="${lang}"><span>${name}</span>${icon("check", 18)}</button>`).join("")}
  </dialog>

  <dialog class="sheet narrow" id="theme-dialog" data-i18n-label="theme.title">${sheetHead(heading("theme.title"))}${themeChoice}</dialog>

  <dialog class="sheet" id="engine-dialog" data-i18n-label="engine.title">
    ${sheetHead(`<h2 class="heading grow" id="engine-title">${ENGINE_STATE}</h2><span class="muted" id="engine-version"></span>`)}
    <p id="engine-error"></p>
    ${engineRow("engine-depth", "engine.depth")}
    ${engineRow("engine-explore-depth", "engine.explore_depth")}
    ${engineRow("engine-engines", "engine.engines")}
    ${engineRow("engine-cache", "engine.cache", `<span class="muted fine" id="engine-used"></span>`)}
    <p class="fine" id="engine-status" role="status"></p>
  </dialog>

  <dialog class="sheet" id="credits-dialog" aria-labelledby="credits-title">
    ${sheetHead(`<h2 class="heading grow" id="credits-title" data-i18n="credits.title"></h2>`)}
    <div lang="en">
      <p>Chess Review is free software under the GNU GPL 3, with no warranty. The code is at
        github.com/simoneP-txt/local-chess-review.</p>
      <p>It is an independent project, not affiliated with Chess.com or Lichess: their names only say where the games
        come from.</p>
      <ul>
        <li>Engine: Stockfish 19 (GNU GPL 3)</li>
        <li>Accuracy: formula adapted from Lichess (GNU AGPL 3)</li>
        <li>Opening names and puzzles: Lichess (CC0)</li>
        <li>Lichess rating conversion: data by Théophile Wallez (CC BY 4.0)</li>
        <li>Board: Chessground (GNU GPL 3)</li>
        <li>Pieces: our own drawings (GNU GPL 3)</li>
        <li>Fonts: Fraunces, Instrument Sans, IBM Plex Mono, Noto (OFL)</li>
        <li>Flags: Twemoji (CC BY 4.0)</li>
      </ul>
      <details id="credits-texts"><summary><span class="grow">License texts and libraries used</span>${icon("down", 18)}</summary><pre></pre></details>
    </div>
  </dialog>`);
}

/* ---------- the bar ---------- */
let barNow = {};  // what the page passed last to setBar

/* section: "games", "puzzles" or "board". back: what the back button of Android does; with `arrow` the narrow bar
   has the arrow, that calls it, in the place of the menu, and the whole bar has one beside "Games".
   more: [{key, icon, run, disabled}] for the ⋯ menu. flip: turns the board, from the narrow bar. The texts do not
   change by themselves: a page calls it again at every "langchange". */
function setBar(options) {
  barNow = options;
  for (const el of document.querySelectorAll("[data-section]")) {
    if (el.dataset.section === barNow.section) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  }
  byId("bar-title").textContent = barNow.title;
  byId("bar-subtitle").textContent = barNow.subtitle ?? "";
  byId("btn-menu").hidden = Boolean(barNow.arrow);
  byId("btn-back-nav").hidden = !barNow.arrow;
  document.querySelector("#bar [data-section=games] svg").toggleAttribute("hidden", !barNow.arrow);
  byId("btn-bar-flip").hidden = !barNow.flip;
  byId("btn-more").hidden = !barNow.more;
  byId("more-items").replaceChildren(...(barNow.more ?? []).map((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "setting";
    button.disabled = Boolean(item.disabled);
    button.innerHTML = `${icon(item.icon, 22)}<span>${t(item.key)}</span>`;
    button.addEventListener("click", () => {
      byId("more-dialog").close();
      item.run();
    });
    return button;
  }));
}

byId("btn-back-nav").addEventListener("click", () => barNow.back());
byId("btn-bar-flip").addEventListener("click", () => barNow.flip());
// Android only. A panel, the drawer or the choice of a promotion closes first, whichever page opened it.
onBackButton(() => {
  const open = [...document.querySelectorAll("dialog[open]")].pop();
  if (open) open.close();
  else if (document.querySelector(".promotion")) document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
  else barNow.back();
});

/* ---------- the panels ---------- */
let panelOpener = null;  // the button of the open panel

/* Shows a <dialog class="sheet">: under `from` in the wide windows, else from the bottom. It takes the place of the
   open panel, unless `from` is in that one. */
function openPanel(dialog, from) {
  for (const open of document.querySelectorAll("dialog[open]")) if (!open.contains(from)) open.close();
  panelOpener = from;
  from.focus();  // where the browser takes the keyboard back to when the panel closes
  dialog.showModal();
  if (dialog.autofocus) dialog.focus();  // or Chromium gives it to the first button
  placePanel();
}

function placePanel() {
  const dialog = document.querySelector("dialog.sheet[open]");
  if (!dialog) return;
  dialog.style.inset = dialog.style.maxHeight = "";
  if (!fullBar.matches) return;
  // a button of the narrow bar is not there any more once the window has grown
  const from = (panelOpener.getClientRects().length ? panelOpener : byId("btn-theme")).getBoundingClientRect();
  const { width, height } = dialog.getBoundingClientRect();
  const within = (value, most) => Math.max(8, Math.min(value, most - 8));
  const top = within(from.bottom + 8, innerHeight - height);
  const left = within(from.left + from.right < innerWidth ? from.left : from.right - width, innerWidth - width);
  dialog.style.inset = `${top}px auto auto ${left}px`;
  dialog.style.maxHeight = `${innerHeight - top - 8}px`;  // what opens inside it scrolls
}
addEventListener("resize", placePanel);
fullBar.addEventListener("change", placePanel);  // in Safari it changes after the resize

function isIn(el, { clientX, clientY }) {
  const box = el.getBoundingClientRect();
  return clientX >= box.left && clientX <= box.right && clientY >= box.top && clientY <= box.bottom;
}
/* What is around an open panel counts as the panel itself. */
function isOutside(e) { return e.target.matches("dialog") && !isIn(e.target, e); }
let pressedOutside = false;  // a drag that starts in the panel, to select its text, may end outside
document.addEventListener("pointerdown", (e) => { pressedOutside = isOutside(e); });

document.addEventListener("click", (e) => {
  const at = (selector) => e.target.closest(selector);
  const section = at("a[data-section]")?.dataset.section;
  if (section && section !== "games") sessionStorage.setItem("review", JSON.stringify({ [section]: true }));  // read by review.html

  const panel = at("[data-panel]")?.dataset.panel;
  if (panel) {
    // a button inside another panel closes with it: the keyboard goes back to the one in the bar
    openPanel(byId(panel), at("dialog") ? panelOpener : at("[data-panel]"));
    if (panel === "drawer") showDrawerElo();
    if (panel === "engine-dialog") openEngine();
  }

  const theme = at("[data-theme-choice]")?.dataset.themeChoice;
  if (theme) setTheme(theme);
  const lang = at("[data-lang-choice]")?.dataset.langChoice;
  if (lang) {
    setLang(lang);
    at("#lang-dialog")?.close();
  }
  if (theme) showChoices();

  if (at("[data-feedback]")) giveFeedback(at("[data-feedback]"));
  if (at(".sheet-close")) at("dialog").close();
  if (pressedOutside && e.detail < 2 && isOutside(e)) {  // not the second click on the button that opened it
    e.target.close();
    // the open panel kept the click from the buttons of the window
    [...document.querySelectorAll(".window-button")].find((button) => isIn(button, e))?.click();
  }
});

async function systemName() {
  if (window.android) return window.android.system();
  // the browser part of Windows 11 says 13 or more
  const { platformVersion } = await navigator.userAgentData?.getHighEntropyValues(["platformVersion"]) ?? {};
  return platformVersion ? `Windows ${parseInt(platformVersion, 10) >= 13 ? 11 : 10}` : "Windows";
}

/* The form opens in the browser. Without one the button says the address. */
async function giveFeedback(button) {
  const text = button.querySelector("span");
  try {
    await invoke("give_feedback", { lang: getCurrentLang(), system: await systemName() });
    say(text, () => t("feedback.give"));
    button.closest("dialog")?.close();
  } catch (err) { say(text, () => errorText(err)); }
}

function showChoices() {
  for (const button of document.querySelectorAll("[data-theme-choice]")) {
    button.setAttribute("aria-pressed", button.dataset.themeChoice === getTheme());
  }
  for (const button of document.querySelectorAll("[data-lang-choice]")) {
    button.setAttribute("aria-pressed", button.dataset.langChoice === getCurrentLang());
  }
  const lang = getCurrentLang();
  const other = Object.keys(LANGS).indexOf(lang) > 1;
  for (const button of document.querySelectorAll("[data-panel=lang-dialog]")) {
    button.setAttribute("aria-pressed", other);
    button.setAttribute("aria-label", other ? `${t("lang.others")}${lang === "fr" ? "\u00a0" : ""}: ${LANGS[lang]}` : t("lang.others"));
    button.firstElementChild.textContent = other ? LANGS[lang] : t("lang.others");
  }
}
showChoices();
document.addEventListener("langchange", showChoices);

/* The Elo comes with a puzzle: asking for one leaves no trace until it is played. */
async function showDrawerElo() {
  const next = await invoke("puzzle").catch(() => null);
  byId("drawer-elo").textContent = next ? t("puzzle.elo", next) : "";
}

// Half a megabyte: it loads when somebody opens it.
byId("credits-texts").addEventListener("toggle", async (e) => {
  const texts = await fetch("licenses.txt");
  e.target.querySelector("pre").textContent = await texts.text();
}, { once: true });

/* ---------- the engine: its state, and the settings the core keeps. A change is saved at once, and the next one waits
   for the answer: a smaller space limit takes a while to apply. ---------- */
const engineFields = ["engine-depth", "engine-explore-depth", "engine-engines", "engine-cache"].map(byId);
let engineLimits = null;     // what `engine_limits` answers
let engineSettings = null;   // what `settings` answered last
let analyzing = null;        // the percentage of the analysis of this page
let savingSettings = false;
const firstSettings = invoke("settings");
let nextSettings = firstSettings.catch(() => ({ depth: 15, explore_depth: 15 }));

/* The settings as they are now, a change still being saved included. */
function appSettings() { return nextSettings; }

function showEngine() {
  const state = analyzing !== null ? "busy" : engineLimits?.error ? "down" : "ready";
  for (const el of document.querySelectorAll(".engine-state")) {
    el.dataset.state = state;
    el.lastElementChild.textContent = t(`engine.${state}`, { percent: analyzing });
  }
  for (const field of engineFields) field.disabled = !engineSettings || savingSettings || analyzing !== null;
  byId("engine-version").textContent = engineLimits?.version ?? "";
  byId("engine-error").textContent = engineLimits?.error ? errorText(engineLimits.error) : "";
}

function setAnalysis(percent) {
  analyzing = percent;
  showEngine();
}

/* The engines start with the first search: only after one is it known whether they do. */
async function refreshEngine() {
  try { engineLimits = await invoke("engine_limits"); }
  catch { return; }  // the state of before
  showEngine();
}

function showSettings() {
  const [depth, exploreDepth, engines, cache] = engineFields;
  const fill = (field, options, value) => {
    field.replaceChildren(...options.map(([text, key]) => new Option(text, key)));
    field.value = value;
  };
  const numbers = ({ min, max }, text) => Array.from({ length: max - min + 1 }, (_, i) => [text(min + i), min + i]);
  fill(depth, numbers(engineLimits.depth, String), engineSettings.depth);
  fill(exploreDepth, numbers(engineLimits.depth, String), engineSettings.explore_depth);
  fill(engines, numbers(engineLimits.engines, (n) => t("engine.engines_option", { n, cores: engineLimits.cores })), engineSettings.engines);
  fill(cache, [[t("engine.cache_none"), ""], [formatSize(1, "gigabyte"), 1024], [formatSize(500, "megabyte"), 500]], engineSettings.cache_limit_mb ?? "");
  byId("engine-used").textContent = t("engine.cache_used", { size: formatSize(engineSettings.cache_used_bytes / 1048576, "megabyte") });
}

/* Asks the core and shows what it keeps, whether it took the change or not. */
async function askSettings(command, args) {
  const focused = document.activeElement;
  savingSettings = true;
  showEngine();
  try {
    engineSettings = await invoke(command, args);
    say(byId("engine-status"), () => "");
  } catch (err) {
    say(byId("engine-status"), () => errorText(err));
  }
  savingSettings = false;
  nextSettings = Promise.resolve(engineSettings);
  showSettings();
  showEngine();
  if (engineFields.includes(focused)) focused.focus();  // a disabled field loses the keyboard
}

async function saveSettings() {
  const [depth, exploreDepth, engines, cache] = engineFields.map((field) => Number(field.value));
  const { cache_used_bytes, ...kept } = engineSettings;
  const changed = { ...kept, depth, explore_depth: exploreDepth, engines, cache_limit_mb: cache || null };
  nextSettings = Promise.resolve(changed);
  say(byId("engine-status"), () => t("engine.saving"));
  await askSettings("save_settings", { settings: changed });
  document.dispatchEvent(new CustomEvent("settingschange", { detail: engineSettings }));
}
for (const field of engineFields) field.addEventListener("change", saveSettings);

function openEngine() {
  if (savingSettings) return;  // its answer is the one to wait for
  askSettings("settings");  // the space used moves with the reviews
}

(async function startEngine() {
  showEngine();
  try {
    [engineLimits, engineSettings] = await Promise.all([invoke("engine_limits"), firstSettings]);
  } catch { return; }  // nothing to choose from: the buttons stay disabled
  showSettings();
  showEngine();
  for (const button of document.querySelectorAll("[data-panel=engine-dialog]")) button.disabled = false;
})();

document.addEventListener("langchange", () => {
  showEngine();
  if (engineSettings) showSettings();
});

/* ---------- Windows has no frame: its three buttons are here. The empty parts of the bar move the window. ---------- */
if (navigator.userAgent.includes("Windows") && window.__TAURI__.window) {  // not in a browser
  const appWindow = window.__TAURI__.window.getCurrentWindow();
  const buttons = [["min", () => appWindow.minimize()], ["max", () => appWindow.toggleMaximize()], ["close", () => appWindow.close()]];
  for (const [name, run] of buttons) {
    byId("bar").insertAdjacentHTML("beforeend",
      `<button type="button" class="window-button" id="window-${name}" data-i18n-label="window.${name}">${icon(name, 14)}</button>`);
    byId(`window-${name}`).addEventListener("click", run);
  }
  const showMaximized = async () => {
    const max = await appWindow.isMaximized();
    const button = byId("window-max");
    button.innerHTML = icon(max ? "restore" : "max", 14);
    button.dataset.i18nLabel = max ? "window.restore" : "window.max";
    button.setAttribute("aria-label", t(button.dataset.i18nLabel));
  };
  showMaximized();
  appWindow.onResized(showMaximized);
  // what scrolls is <main>: Space and Page down reach it only from inside
  if (document.activeElement === document.body) document.querySelector("main").focus();
}
