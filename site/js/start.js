/* Runs before the page is drawn: the chosen theme, the device, the language. */

const root = document.documentElement;

const LANGS = ["it", "en", "es", "fr", "de"];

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

  // A choice wins: asked in the address (the app does), else remembered. Without one, search engines stay where they are,
  // and the others get the first language of the device that the site has, else English. The Italian page has the main
  // address: from there one goes to the page of that language, unless one comes from another page of the site.
  const lang = [new URLSearchParams(location.search).get("lang"), stored("lang")].find((code) => LANGS.includes(code))
    ?? (/bot/i.test(agent) ? root.lang
      : navigator.languages.map((tag) => tag.split("-")[0]).find((code) => LANGS.includes(code)) ?? "en");
  if (root.lang === "it" && lang !== "it" && !document.referrer.startsWith(location.origin)) {
    location.replace(`${lang}/${location.search}${location.hash}`);
  }
}
