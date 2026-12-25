/* What the pages need to talk to the Rust core and to show what the sites write. */

const byId = (id) => document.getElementById(id);

const invoke = (cmd, args) => window.__TAURI__.core.invoke(cmd, args);

/* The back button of the phone; Windows has none and refuses the listener. */
function onBackButton(handler) {
  window.__TAURI__.app.onBackButtonPress(handler).catch(() => {});
}

/* The text of an error of the core, {key, params}. Plain text, not HTML. */
function errorText(err) {
  return err?.key ? t(err.key, err.params) : String(err);
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/**
 * Convert an ISO-2 country code (e.g. "IT") into the Unicode flag emoji.
 * Works because 🇮 = U+1F1EE and each capital letter is offset 'A' = U+1F1E6.
 */
function flagEmoji(iso2) {
  const A = 0x1F1E6;
  const a = "A".charCodeAt(0);
  const codepoints = [...iso2.toUpperCase()].map((c) => A + (c.charCodeAt(0) - a));
  return String.fromCodePoint(...codepoints);
}

const countryNames = {};  // one per language: making it is slow

/** The flag with the name of its country for the screen reader; nothing for a code that has no flag. */
function flagHtml(iso2) {
  // X codes other than Kosovo are free for anyone to use: Chess.com has XE for England, the browser names some of its own
  if (!/^(?!X[^K]|ZZ)[A-Z]{2}$/i.test(iso2 ?? "")) return "";
  const lang = getCurrentLang();
  countryNames[lang] ??= new Intl.DisplayNames([lang], { type: "region", fallback: "none" });
  const country = countryNames[lang].of(iso2.toUpperCase());
  return country ? `<span class="flag" role="img" aria-label="${escapeHtml(country)}">${flagEmoji(iso2)}</span>` : "";
}

/* The name of the "white" or "black" player of a card. Plain text, not HTML. */
function playerName(card, color) {
  const level = card[`${color}_ai`];
  return level == null ? card[color] || "?" : t("player.computer", { level });
}

const AVATAR_COLORS = ["#CFE3DF", "#F3D9A4", "#E8CFC0", "#D5DCEB", "#E3DAC4", "#D9E6CC", "#EAD3DE"];

/** The avatar, or the initial of the name when there is no https address. */
function avatarHtml(avatar, name) {
  const initial = escapeHtml(name.charAt(0).toUpperCase());
  const color = AVATAR_COLORS[[...name].reduce((sum, c) => sum + c.codePointAt(0), 0) % AVATAR_COLORS.length];
  return avatar?.startsWith("https://")
    ? `<img class="avatar" src="${escapeHtml(avatar)}" data-initial="${initial}" alt="" loading="lazy" style="background:${color}">`
    : `<span class="avatar" aria-hidden="true" style="background:${color}">${initial}</span>`;
}

// The Content Security Policy blocks onerror="..." attributes, and "error" does not bubble.
document.addEventListener("error", (e) => {
  if (!e.target.matches("img.avatar")) return;
  const initial = document.createElement("span");
  initial.className = "avatar";
  initial.ariaHidden = "true";
  initial.style.cssText = e.target.style.cssText;
  initial.textContent = e.target.dataset.initial;
  e.target.replaceWith(initial);
}, true);

/**
 * Format chess platform time_control string into a human readable cadence.
 *   "60"        -> "1 min"
 *   "180+2"     -> "3 + 2"
 *   "300+0"     -> "5 min"
 *   "30"        -> "30 s"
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
  const minutes = baseSec / 60;
  const start = baseSec < 60 ? `${baseSec} s` : Number.isInteger(minutes) ? `${minutes}` : formatNumber(minutes, 1);
  if (incSec) return `${start} + ${incSec}`;
  return baseSec < 60 ? start : `${start} min`;
}

/** For a game without a time control: Lichess's unlimited ones are "correspondence". */
function speedName(timeClass) {
  return timeClass === "correspondence" ? t("time.daily") : timeClass || "?";
}

function timeText(game) {
  return formatTimeControl(game.time_control) || (game.time_class ? speedName(game.time_class) : "");
}

/** The result of a finished game, else nothing. */
function scoreText(result) {
  return /^(1-0|0-1|1\/2-1\/2)$/.test(result) ? result.replaceAll("1/2", "½") : "";
}

const FIGURINES = { K: "♚", Q: "♛", R: "♜", B: "♝", N: "♞" };

/** A move with the drawing of the piece, whose name only the screen reader gets. */
function sanHtml(san) {
  return escapeHtml(san).replace(/[KQRBN]/g, (piece) =>
    `<span aria-hidden="true">${FIGURINES[piece]}</span><span class="sr-only">${t(`san.${piece}`)} </span>`);
}

/* "+2,6", "M5" for a mate in five, "1-0" when it is on the board. Points from White's side, as the core writes them. */
function evalText({ cp, mated }) {
  if (Math.abs(cp) >= 9000) return mated ? (cp > 0 ? "1-0" : "0-1") : `${cp < 0 ? "−" : ""}M${mateMoves(cp)}`;
  const tenths = Math.round(Math.abs(cp) / 10);
  return `${!tenths ? "" : cp > 0 ? "+" : "−"}${formatNumber(tenths / 10, tenths < 100 ? 1 : 0)}`;
}

function mateMoves(cp) { return (10000 - Math.abs(cp)) / 10 + 1; }
