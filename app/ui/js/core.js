/* What the pages need to talk to the Rust core and to show what the sites write. */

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
  if (!iso2 || iso2.length !== 2) return "🏳";
  const A = 0x1F1E6;
  const a = "A".charCodeAt(0);
  const codepoints = [...iso2.toUpperCase()].map((c) => A + (c.charCodeAt(0) - a));
  return String.fromCodePoint(...codepoints);
}

/* The name of the "white" or "black" player of a card. Plain text, not HTML. */
function playerName(card, color) {
  const level = card[`${color}_ai`];
  return level == null ? card[color] || "?" : t("player.computer", { level });
}
