/* =========================================================================
   i18n - the UI in more languages.

   The texts are in js/lang/: keys grouped by screen, in the same order in every language.

   Usage from any other JS file:
     - t("key", {param: value, ...})  -> returns translated string
     - say(el, () => t("key"))         -> a text that follows the language
     - formatNumber(value, digits)     -> "2,6" in Italian, "2.6" in English
     - formatSize(value, unit)         -> "500 MB", "500 Mo" in French
     - applyI18nToDom()                -> walks the DOM and translates
                                          [data-i18n], [data-i18n-placeholder]
                                          and [data-i18n-label] (aria-label)
     - getCurrentLang() / setLang(L)   -> read/write current language; setLang
                                          translates the page where it is, then
                                          sends "langchange" on document
     - LANG_STORAGE_KEY                -> localStorage key

   The current language is persisted in localStorage so it survives reloads: a choice,
   or else the first one this file finds.
   ========================================================================= */

const LANG_STORAGE_KEY = "chessreview.lang";
const DEFAULT_LANG = "en";  // for a device in a language we do not have, and for a text that is missing

/* The languages, each by its own name: `it` and `en` come first because each has a button of its own. The texts of each one are in js/lang/, loaded right after this file. */
const LANGS = { it: "Italiano", en: "English", es: "Español", fr: "Français", de: "Deutsch" };
const TRANSLATIONS = {};

/* The language when nobody has chosen one. */
function firstLang() {
  if (readStored("chessreview.welcomed")) return "it";  // used the app when it opened in Italian everywhere
  return navigator.languages.map((tag) => tag.split("-")[0]).find((lang) => Object.hasOwn(LANGS, lang)) ?? DEFAULT_LANG;
}

function getCurrentLang() {
  const stored = readStored(LANG_STORAGE_KEY);
  return Object.hasOwn(LANGS, stored) ? stored : firstLang();
}

// at once, before the first opening writes "welcomed": the next one would take a new person for an old one
if (!Object.hasOwn(LANGS, readStored(LANG_STORAGE_KEY))) writeStored(LANG_STORAGE_KEY, firstLang());

function setLang(lang) {
  if (!Object.hasOwn(LANGS, lang)) return;
  writeStored(LANG_STORAGE_KEY, lang);
  applyI18nToDom();
  document.dispatchEvent(new CustomEvent("langchange"));
}

function formatNumber(value, digits) {
  return value.toLocaleString(getCurrentLang(),
    { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false });
}

/* A whole number of "megabyte" or "gigabyte", with the short name of the unit in the language. */
function formatSize(value, unit) {
  return value.toLocaleString(getCurrentLang(), { style: "unit", unit, maximumFractionDigits: 0, useGrouping: false });
}

const said = new Map();  // element -> the function that gives its text

/* The text of an element, given by a function: a change of language calls it again. */
function say(el, text) {
  said.set(el, text);
  el.textContent = text();
}

/* Translate a key, optionally interpolating {param} placeholders. */
function t(key, params) {
  // fallback to default lang, then to the key itself for visibility
  let str = TRANSLATIONS[getCurrentLang()][key] ?? TRANSLATIONS[DEFAULT_LANG][key] ?? key;
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      str = str.replace(new RegExp(`\\{${k}\\}`, "g"), () => String(v));
    }
  }
  return str;
}

/* Walk the DOM and translate every element with [data-i18n]. The element's
   innerHTML is replaced with the translated string (HTML allowed). For
   placeholders, [data-i18n-placeholder] is supported, for aria-label [data-i18n-label]. */
function applyI18nToDom() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    el.innerHTML = t(key);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
  });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nLabel));
  });
  for (const [el, text] of said) {
    if (el.isConnected) el.textContent = text();
    else said.delete(el);
  }
  // <html lang="..."> is updated for accessibility / SEO.
  document.documentElement.setAttribute("lang", getCurrentLang());
}

/* Apply on initial load. */
document.addEventListener("DOMContentLoaded", applyI18nToDom);
