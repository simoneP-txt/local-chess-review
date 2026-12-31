/* Keeps the web-app on the device, for when there is no network. All the files are of one version: a new one comes whole
   or not at all, waits, and takes the place of the old one when the list of games opens (keepOnDevice() in web.js). */

// The next two lines are of scripts/web_app.py: the files with their hashes, and the hash of them all.
const FILES = {};
const VERSION = "";

const KEPT = `chess-review ${VERSION}`, PUZZLES = "chess-review puzzles";  // the caches of the whole address, other sites included

addEventListener("install", (e) => e.waitUntil(caches.open(KEPT).then((cache) => cache.addAll(
  // a file of another version, still on its way through the servers, has another hash and stops all of it
  Object.entries(FILES).map(([file, integrity]) => new Request(file, { integrity, cache: "no-cache" }))))));

addEventListener("activate", (e) => e.waitUntil((async () => {
  const old = (await caches.keys()).filter((name) => name.startsWith("chess-review ") && name !== KEPT && name !== PUZZLES);
  await Promise.all(old.map((name) => caches.delete(name)));
  await clients.claim();
})()));

addEventListener("message", ({ data }) => { if (data === "take") skipWaiting(); });

addEventListener("fetch", (e) => {
  const { url, method } = e.request;
  if (method !== "GET" || !url.startsWith(registration.scope)) return;
  const file = url.slice(registration.scope.length).split(/[?#]/)[0] || "index.html";
  if (file in FILES) e.respondWith(kept(file, e.request));
  else if (/^puzzles\/\d+\.db$/.test(file)) e.respondWith(puzzles(e.request));
});

async function kept(file, request) {
  const cache = await caches.open(KEPT);
  return await cache.match(file) ?? fetch(request);
}

/* The files of the puzzles stay from one version to the next, and come one at a time. */
async function puzzles(request) {
  const cache = await caches.open(PUZZLES);
  const found = await cache.match(request);
  if (found) return found;
  const answer = await fetch(request);
  if (answer.ok) cache.put(request, answer.clone()).catch(() => {});  // no space: it comes again next time
  return answer;
}
