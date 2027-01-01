/* The web-app: in the place of Tauri, the commands that the pages of the app call. The core answers from its worker
   (core.js), the engines search in theirs (engines.js). Both live as long as the page. */
import { endEngines, engineCount, search, startEngines } from "./engines.js";
import { askToInstall, stopPage } from "./panels.js";

const TAKE_SECONDS = 5;  // for the page before this one to leave the databases
const FORMS = {  // FEEDBACK in crash.rs
  it: "https://tally.so/r/2jLXQb", en: "https://tally.so/r/xV2rO9", es: "https://tally.so/r/9NO0ZV", fr: "https://tally.so/r/e5LOrk",
  de: "https://tally.so/r/WJPbRv",
};

const agent = navigator.userAgent;
const touchMac = /Macintosh/.test(agent) && navigator.maxTouchPoints > 1;  // an iPad says it is a Mac
const apple = touchMac || /iPhone|iPad/.test(agent);
const phone = apple || /Android/.test(agent);
const safari = navigator.vendor.startsWith("Apple");  // and every browser of an iPhone

/* ---------- the core ---------- */
let worker, core;
let leave = () => {};   // gives the databases up
const asked = new Map();  // what the worker has not answered yet, by number
let lastAsked = 0;

function send(command, args) {
  const { promise, resolve, reject } = Promise.withResolvers();
  asked.set(++lastAsked, { resolve, reject });
  worker.postMessage({ id: lastAsked, command, args });
  return promise;
}

function startWorker() {
  worker = new Worker(new URL("core.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data: { id, value, error } }) => {
    const { resolve, reject } = asked.get(id);
    asked.delete(id);
    if (error) reject(error);
    else resolve(value);
  };
  worker.onerror = (e) => {  // the files of the core did not come
    e.preventDefault();
    for (const { reject } of asked.values()) reject({ key: "web.files" });
    asked.clear();
  };
  return send("start", { phone });
}

/* One page at a time can have the databases, and the one before this may still be on its way out. */
async function startCore() {
  const signal = AbortSignal.timeout(1000 * TAKE_SECONDS);
  await new Promise((taken, refused) => {
    navigator.locks.request("chess-review", { signal }, () => {
      taken();
      return new Promise((done) => { leave = done; });
    }).catch(refused);
  }).catch(() => { throw { key: "web.other_page" }; });
  for (;;) {
    try { return await startWorker(); }
    catch (err) {
      worker.terminate();
      const busy = /NoModificationAllowed|InvalidState/.test(err.params?.detail);  // Safari frees the files a little later
      if (!busy) throw err;
      if (signal.aborted) throw { key: "web.other_page" };
      await new Promise((done) => setTimeout(done, 200));
    }
  }
}

async function ask(command, args = {}) {
  core ??= startCore().catch((err) => {
    stopPage(err.key);
    throw err;
  });
  await core;
  return send(command, args);
}

// Safari keeps the page one leaves, with its workers and its databases: nothing would be left for the next one
addEventListener("pagehide", () => {
  worker?.terminate();
  endEngines();
  leave();
});
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });

/* ---------- the searches, with the rules of the app (review.rs): one at a time, a newer one cancels the older ---------- */
let analysisNow = 0, exploreNow = 0;  // the number of the last one
let searching = 0;
let before = Promise.resolve();       // the search before the next one
let startError = null;                // why the engines did not start the last time

const engineError = (err) => (err.key ? err : { key: "error.engine", params: { detail: err.message } });

function stop() {
  exploreNow++;
  return ++analysisNow;
}

/** Runs `run` after the searches before it. */
async function inTurn(run) {
  const mine = before.then(run);
  before = mine.catch(() => {});
  searching++;
  try { return await mine; }
  finally { searching--; }
}

async function start(count) {
  try {
    await startEngines(count);
    startError = null;
  } catch (err) { throw startError = engineError(err); }
}

async function searchAll(todo, tell, check) {
  try {
    await search(todo, async (index, text) => tell(await ask("answer", { index, text })), check);
  } catch (err) {
    if (!err.key) endEngines();  // one failed: the next search starts them again
    throw engineError(err);
  }
}

const checkOf = (isLast) => () => { if (!isLast()) throw { key: "error.cancelled" }; };

function analyze({ id, depth, onProgress }) {
  const number = stop();
  const check = checkOf(() => number === analysisNow);
  const tell = (steps) => steps.forEach((step) => onProgress.onmessage(step));
  if (searching) tell([{ step: "waiting" }]);
  return inTurn(async () => {
    check();
    const { steps, todo } = await ask("analyze_begin", { id, depth });
    const { engines } = await ask("settings");
    if (todo.length && engineCount() !== engines) {
      tell([{ step: "starting" }]);
      await start(engines);
    }
    tell(steps);
    await searchAll(todo, tell, check);
    const { analysis, steps: last } = await ask("analyze_end");
    tell(last);
    return analysis;
  });
}

function explore(args) {
  const number = ++exploreNow;
  const check = checkOf(() => number === exploreNow);
  return inTurn(async () => {
    check();
    const { todo } = await ask("explore_begin", args);
    // one position after the other: more engines wait for the next analysis
    if (todo.length && !engineCount()) await start(1);
    await searchAll(todo, () => {}, check);
    return ask("explore_end");
  });
}

/* ---------- the feedback: the pages would say that every computer has Windows ---------- */
function systemName() {
  const device = touchMac ? "iPad" : /iPhone|iPad|Android|Windows|Mac/.exec(agent)?.[0] ?? "Linux";
  const browsers = { "Edg(?:iOS|A)?": "Edge", "FxiOS|Firefox": "Firefox", "CriOS|Chrome": "Chrome", "Version": "Safari" };
  for (const [sign, name] of Object.entries(browsers)) {
    const version = new RegExp(`(?:${sign})/(\\d+)`).exec(agent)?.[1];
    if (version) return `${device}, ${name} ${version}`;
  }
  return device;
}

function giveFeedback({ lang }) {
  const version = document.querySelector("meta[name=version]").content;
  const form = FORMS[lang] ?? FORMS.en;
  const opened = window.open(`${form}?${new URLSearchParams({ app: version, system: systemName() })}`);
  if (!opened) throw { key: "error.browser", params: { url: form } };
  opened.opener = null;
}

/* ---------- on the device: without a network, with an icon ---------- */
async function keepOnDevice() {
  if (safari) navigator.storage.persist?.();  // elsewhere it may ask the person
  const { serviceWorker } = navigator;
  if (!serviceWorker) return;  // a private window
  // the files of this page first
  if (document.readyState !== "complete") await new Promise((done) => addEventListener("load", done, { once: true }));
  const waiting = (await serviceWorker.getRegistration())?.waiting;
  // A new version takes over with the list, and never during a review: neither here nor in another tab, that would have the core.
  const alone = () => core.then(() => true, (err) => err.key !== "web.other_page");
  if (waiting && document.querySelector("script[src='js/index.js']") && await alone()) {
    serviceWorker.addEventListener("controllerchange", () => location.reload(), { once: true });
    waiting.postMessage("take");
    return;
  }
  await serviceWorker.register("sw.js");
}
keepOnDevice().catch(() => {});  // without it, the web-app needs the network and nothing else

/* Ends when the panels of the app may come: never, where the core does not start. */
async function firstPanel() {
  if (!await core.then(() => true, () => false)) return new Promise(() => {});
  const icon = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  return askToInstall(icon ? null : apple ? "phone" : safari ? "mac" : null);
}

/* ---------- what the pages see ---------- */
const commands = {
  analyze,
  explore,
  cancel_analysis: stop,
  engine_limits: async () => ({ ...await ask("engine_limits"), error: startError }),
  give_feedback: giveFeedback,
  new_version: () => null,  // the website updates the web-app by itself
  last_crash: () => null,
};

window.__TAURI__ = {
  core: {
    Channel: class { onmessage = () => {}; },
    invoke: async (command, args) => (command in commands ? commands[command](args) : ask(command, args)),
  },
  app: { onBackButtonPress: async () => {} },
  web: { firstPanel },
};
