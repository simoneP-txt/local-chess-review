/* Runs before the page is drawn: the chosen theme, the device, the language. */

const root = document.documentElement;

/* What the browser remembers of the choices; nothing where it refuses to. */
function stored(key) {
  try { return localStorage.getItem(`chessreview.${key}`); } catch { return null; }
}
function store(key, value) {
  try {
    if (value) localStorage.setItem(`chessreview.${key}`, value);
    else localStorage.removeItem(`chessreview.${key}`);
  } catch { /* the choice lasts as long as the page */ }
}

if (/^(light|dark)$/.test(stored("theme"))) root.dataset.theme = stored("theme");

{
  const agent = navigator.userAgent;
  // on a tablet Chrome asks for the desktop site and says it is a Linux PC: the finger gives it away
  const tablet = /Linux/.test(agent) && matchMedia("(pointer: coarse)").matches;
  root.dataset.device = /Android/.test(agent) || tablet ? "android" : /Windows/.test(agent) ? "windows" : "other";

  // The Italian page has the main address: other browsers go to the English one, unless one comes from there, has chosen
  // or comes from the app in Italian.
  const chosen = new URLSearchParams(location.search).get("lang") ?? stored("lang");
  const english = chosen ? chosen === "en" : !/^it\b/i.test(navigator.language) && !/bot/i.test(agent);
  if (root.lang === "it" && english && !document.referrer.startsWith(location.origin)) {
    location.replace(`en/${location.search}${location.hash}`);
  }
}
