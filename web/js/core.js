/* The worker of the core. A message is {id, command, args}, its answer {id, value} or {id, error}. The first command is
   "start" with {phone}: it opens the databases, which only one page at a time can have. */
import init, { Core, open_storage } from "./review_web.js";

let core;

const call = (command, args) => JSON.parse(core.call(JSON.stringify({ command, args })));

/** The puzzles of the app are in small files, that come when they serve. */
async function puzzle() {
  const band = call("puzzle_band", { random: Math.random() });
  if (band === null) return null;
  const file = await fetch(new URL(`../puzzles/${band}.db`, import.meta.url)).catch(() => null);
  if (!file?.ok) throw { key: "error.offline" };
  return JSON.parse(core.puzzle(new Uint8Array(await file.arrayBuffer())));
}

async function run(command, args) {
  if (command === "start") {
    try { await init(); }
    catch { throw { key: "web.files" }; }
    try { await open_storage(); }
    catch (err) { throw { key: "web.storage", params: { detail: String(err) } }; }
    core = new Core(navigator.hardwareConcurrency || 2, args.phone);
    return null;
  }
  return command === "puzzle" ? puzzle() : call(command, args);
}

/** The errors of the core are JSON; anything else is a fault of ours. */
function errorOf(err) {
  if (err?.key) return err;
  try { return JSON.parse(err); }
  catch { return { key: "error.storage", params: { detail: String(err) } }; }
}

onmessage = async ({ data: { id, command, args } }) => {
  try { postMessage({ id, value: await run(command, args) }); }
  catch (err) { postMessage({ id, error: errorOf(err) }); }
};
