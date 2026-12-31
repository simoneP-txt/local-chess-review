/* Stockfish in the browser: workers with one thread each, that search the positions of a game. */

const HASH_MB = 16;  // the name of the answers in the cache says it: BUNDLED_ENGINE_ID in core/src/uci.rs
const START_SECONDS = 60;

const file = (name) => new URL(`stockfish-19-lite-single.${name}`, import.meta.url);

class Engine {
  #worker = new Worker(file("js"));
  #lines = [];
  #waiting = null;  // {end, resolve, reject}

  constructor() {
    this.#worker.onmessage = ({ data }) => {
      for (const line of data.split("\n")) {
        this.#lines.push(line);
        if (this.#waiting && line.startsWith(this.#waiting.end)) this.#waiting.resolve(this.#lines.splice(0).join("\n"));
      }
    };
    this.#worker.onerror = (e) => {
      e.preventDefault();
      this.#waiting?.reject(new Error(e.message || "the engine ended"));
    };
  }

  /** Gives what the engine writes, up to the line that starts with `end`. */
  #say(commands, end) {
    return new Promise((resolve, reject) => {
      this.#waiting = { end, resolve, reject };
      for (const command of commands) this.#worker.postMessage(command);
    });
  }

  async start() {
    // a file that does not compile, for the lack of memory, is an error that the worker keeps to itself
    const late = setTimeout(() => this.#waiting.reject(new Error("the engine does not start")), 1000 * START_SECONDS);
    try {
      await this.#say(["uci"], "uciok");
      await this.#say([`setoption name Hash value ${HASH_MB}`, "setoption name MultiPV value 2", "isready"], "readyok");
    } finally { clearTimeout(late); }
  }

  /** On an empty memory, so that an answer does not depend on the searches before it. */
  async search(position, depth) {
    await this.#say(["ucinewgame", "isready"], "readyok");
    return this.#say([position, `go depth ${depth}`], "bestmove");
  }

  end() { this.#worker.terminate(); }
}

let engines = [];

export const engineCount = () => engines.length;

/** `count` new engines in the place of the ones there. */
export async function startEngines(count) {
  endEngines();
  // once for all of them, that take it from the memory of the browser; and here a download that fails is an error
  const answer = await fetch(file("wasm"));
  if (!answer.ok) throw new Error(`status ${answer.status}`);
  await answer.arrayBuffer();
  engines = Array.from({ length: count }, () => new Engine());
  try { await Promise.all(engines.map((engine) => engine.start())); }
  catch (err) {
    endEngines();
    throw err;
  }
}

export function endEngines() {
  for (const engine of engines.splice(0)) engine.end();
}

/** Searches the positions of `todo` in order, each on the first free engine. `onAnswer(index, text)` gets each answer.
    The first error, or `check()` that throws before a position, stops the handing out: the searches under way end first. */
export async function search(todo, onAnswer, check) {
  const waiting = [...todo], errors = [];
  await Promise.all(engines.map(async (engine) => {
    while (waiting.length && !errors.length) {
      try {
        check();
        const { index, position, depth } = waiting.shift();
        await onAnswer(index, await engine.search(position, depth));
      } catch (err) { errors.push(err); }
    }
  }));
  if (errors.length) throw errors[0];
}
