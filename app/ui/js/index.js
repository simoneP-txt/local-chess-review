/* ==========================================
   Dashboard - username search + games list with flags/Elo
   ========================================== */

const form = document.getElementById("search-form");
const usernameInput = document.getElementById("username");
const statusEl = document.getElementById("status");
const wrapper = document.getElementById("games-wrapper");
const btnSearch = document.getElementById("btn-search");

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
// MRU cache of searched usernames (localStorage)
// - Stores up to RECENT_MAX unique names, MRU order.
// - Populates both the native <datalist> (for browser autocomplete)
// - And the row of clickable chips below the search bar.
// =============================================================
const RECENT_KEY = "chessreview.recent_usernames";
const RECENT_MAX = 6;

function loadRecent() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); }
  catch { return []; }
}
function saveRecent(list) {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, RECENT_MAX))); }
  catch { /* storage full or disabled: ignore */ }
}
function pushRecent(name) {
  const norm = name.trim();
  if (!norm) return;
  const current = loadRecent().filter((n) => n.toLowerCase() !== norm.toLowerCase());
  current.unshift(norm);
  saveRecent(current);
  renderRecent();
}
function removeRecent(name) {
  const filtered = loadRecent().filter((n) => n.toLowerCase() !== name.toLowerCase());
  saveRecent(filtered);
  renderRecent();
}
function renderRecent() {
  const datalist = document.getElementById("recent-usernames");
  const chipBox = document.getElementById("recent-list");
  if (!datalist || !chipBox) return;
  const items = loadRecent();

  datalist.innerHTML = items.map((n) => `<option value="${n}"></option>`).join("");

  if (!items.length) {
    chipBox.innerHTML = `<span class="small text-muted">${t("dashboard.no_recent")}</span>`;
    return;
  }
  chipBox.innerHTML = items.map((n) => `
    <span class="badge bg-primary recent-chip" data-name="${n}" role="button">
      ${n} <span class="recent-chip-x ms-1" data-name="${n}" title="${t("dashboard.remove_recent")}">&times;</span>
    </span>
  `).join("");

  chipBox.querySelectorAll(".recent-chip").forEach((el) => {
    el.addEventListener("click", (e) => {
      // click on x -> removes; click elsewhere -> selects
      if (e.target.classList.contains("recent-chip-x")) {
        e.stopPropagation();
        removeRecent(e.target.dataset.name);
      } else {
        usernameInput.value = el.dataset.name;
        usernameInput.focus();
      }
    });
  });
}
renderRecent();

// =============================================================
// Period notice: the upstream public API only returns games
// from the 1st of the current month. The user must know this so
// they don't expect older games.
// =============================================================
(function showPeriodNotice() {
  const noticeEl = document.getElementById("period-notice");
  if (!noticeEl) return;
  const now = new Date();
  const monthName = t(`month.${now.getMonth()}`);
  const year = now.getFullYear();
  noticeEl.innerHTML = t("dashboard.period_notice", { month: monthName, year });
})();

function setStatus(msg, isError = false) {
  statusEl.innerHTML = msg
    ? `<div class="alert ${isError ? "alert-danger" : "alert-info"} d-inline-block">${msg}</div>`
    : "";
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
    if (!secPerMove) return "Daily";
    const days = Math.round(secPerMove / 86400);
    return days > 0 ? `Daily ${days}d` : "Daily";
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

/**
 * Convert an ISO-2 country code (e.g. "IT") into the Unicode flag emoji.
 * Works because 🇮 = U+1F1EE and each capital letter is offset 'A' = U+1F1E6.
 */
function flagEmoji(iso2) {
  if (!iso2 || iso2.length !== 2) return "🏳";
  const A = 0x1F1E6;
  const a = "A".charCodeAt(0);
  const codepoints = [...iso2.toUpperCase()].map((c) => A + (c.charCodeAt(0) - a));
  return String.fromCodePoint(...codepoints);
}

/** Render a small player block: avatar + flag + name + (Elo). */
function playerBlock(name, country, rating, avatar) {
  const safeName = name || "?";
  const initial = safeName.charAt(0).toUpperCase();
  const avatarHtml = avatar
    ? `<img class="card-avatar" src="${avatar}" data-initial="${initial}" alt="">`
    : `<span class="card-avatar card-avatar-fallback">${initial}</span>`;
  return `
    <div class="player-line">
      ${avatarHtml}
      <span class="flag">${flagEmoji(country)}</span>
      <span class="name">${safeName}</span>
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

function renderGames(username, games) {
  wrapper.innerHTML = "";
  if (!games.length) {
    setStatus(t("dashboard.no_games"), true);
    return;
  }
  setStatus(t("dashboard.found_games", { count: games.length, username }));

  for (const g of games) {
    const col = document.createElement("div");
    col.className = "col-12 col-md-6 col-lg-4";
    col.innerHTML = `
      <div class="card game-card bg-light text-dark h-100" data-id="${g.id}">
        <div class="card-body">
          <div class="game-players mb-2">
            ${playerBlock(g.white, g.white_country, g.white_rating, g.white_avatar)}
            <div class="vs-label">vs</div>
            ${playerBlock(g.black, g.black_country, g.black_rating, g.black_avatar)}
          </div>
          <p class="card-text small mb-1 text-muted">
            ${g.date || t("game.no_date")} · ${formatTimeControl(g.time_control) || g.time_class || "?"}
          </p>
          <p class="card-text mb-2">${t("game.result_label")} ${resultLabel(g.result)}</p>
          <button class="btn btn-success btn-sm w-100">${t("game.analyze_btn")}</button>
        </div>
      </div>
    `;
    col.querySelector(".game-card").addEventListener("click", () => {
      sessionStorage.setItem("review_username", username);
      sessionStorage.setItem("review_game_id", g.id);
      window.location.href = "review.html";
    });
    wrapper.appendChild(col);
  }
}

async function runSearch(username) {
  if (!username) return;
  btnSearch.disabled = true;
  setStatus(t("dashboard.fetching"));
  wrapper.innerHTML = "";

  try {
    const resp = await fetch(`/api/games?username=${encodeURIComponent(username)}`);
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "unknown error");
    pushRecent(data.username);
    renderGames(data.username, data.games);
  } catch (err) {
    setStatus(`${t("common.error")}: ${err.message}`, true);
  } finally {
    btnSearch.disabled = false;
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  runSearch(usernameInput.value.trim());
});

// Auto-load: when the user comes back to the dashboard from the review via
// the "Back" arrow, review.js sets `autoload_username` in sessionStorage.
// We consume it here to repopulate the profile's list automatically,
// without forcing the user to retype the name.
(function autoloadFromBack() {
  const auto = sessionStorage.getItem("autoload_username");
  if (!auto) return;
  sessionStorage.removeItem("autoload_username");
  usernameInput.value = auto;
  runSearch(auto);
})();
