/* Theme and text size. The only script that runs before the body: the page is right from the first paint. */

/* localStorage, or the memory of the page when the browser refuses it. */
const notStored = {};
function readStored(key) {
  if (key in notStored) return notStored[key];
  try { return localStorage.getItem(key); }
  catch { return null; }
}
function writeStored(key, value) {
  try {
    localStorage.setItem(key, value);
    delete notStored[key];
  } catch { notStored[key] = value; }
}

const darkSystem = matchMedia("(prefers-color-scheme: dark)");

/* "dark", "system", or "light" for anything else: the app starts light. */
function getTheme() {
  const theme = readStored("chessreview.theme");
  return theme === "dark" || theme === "system" ? theme : "light";
}

function setTheme(theme) {
  writeStored("chessreview.theme", theme);
  applyTheme();
}

function applyTheme() {
  const theme = getTheme();
  const dark = theme === "system" ? darkSystem.matches : theme === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  window.android?.setTheme(theme);  // for the system bars: Android knows what its own theme is
}

/* Android's larger text: the whole page is laid out larger, down to 320 points of width. `width` is the least width:
   without it a WebView takes 980 points, whatever the scale. */
function applyTextSize() {
  const scale = Math.max(1, Math.min(window.android.fontScale(), outerWidth / 320));
  document.querySelector("meta[name=viewport]").content =
    `width=${scale === 1 ? "device-width" : 320}, initial-scale=${scale.toFixed(3)}`;
}

darkSystem.addEventListener("change", applyTheme);
applyTheme();
if (window.android) {
  addEventListener("resize", applyTextSize);
  document.addEventListener("visibilitychange", applyTextSize);  // back from Android's settings
  applyTextSize();
}
