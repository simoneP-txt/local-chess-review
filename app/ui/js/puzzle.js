/* =============================================================
   PUZZLES (Lichess), during the analysis or alone
   - `puzzle` gives one near the player's Elo, `save_puzzle` moves the Elo
   - FEN: position BEFORE the opponent's "setup" move
   - moves[0] = setup (auto-play), then alternating: user, opponent, user...
   showPuzzle() draws the texts from the variables below, at every step and when the language changes.
   ============================================================= */
let puzzleBoard = null;
let puzzleChess = null;
let puzzleData = null;           // {id, fen, moves: [], rating, themes, elo}
let puzzleStep = 0;              // index in the moves sequence
let puzzleSolved = false;        // the board takes no more moves
let puzzleDecided = false;       // won or lost: from here on it is practice
let puzzleSeconds = 0;           // the player's thinking time before this turn
let puzzleTurnStart = 0;
let puzzleClock = null;          // the next second to show
let puzzleTimer = null;          // the pending setup, reply or solution move
let puzzleView = "";             // "level", "turn", "right", "wrong", "solved", "finished", "solution", "missing"
let puzzleHint = null;           // the square of the piece to move
let puzzleElo = null;            // {elo}, and once the puzzle is decided {change, speed, moves, right}
let puzzleJoining = null;        // {elo}: the number to show while the points fly to it
let puzzleError = null;

// The themes that say little: shown when a puzzle has no others.
const PLAIN_THEMES = new Set(["oneMove", "short", "long", "veryLong", "opening", "middlegame", "endgame", "mate",
  "pawnEndgame", "knightEndgame", "bishopEndgame", "rookEndgame", "queenEndgame", "queenRookEndgame",
  "crushing", "advantage", "equality", "master", "masterVsMaster", "superGM"]);

/* At most three names, the mate first, as in "Smothered mate, sacrifice"; a theme without a name is left out. */
function themeNames(themes, most) {
  const known = themes.filter((theme) => t(`theme.${theme}`) !== `theme.${theme}`);
  const telling = known.filter((theme) => !PLAIN_THEMES.has(theme))
    .sort((a, b) => b.endsWith("Mate") - a.endsWith("Mate"));
  const names = (telling.length ? telling : known).slice(0, most).map((theme) => t(`theme.${theme}`)).join(", ");
  return names.charAt(0).toUpperCase() + names.slice(1);
}

function puzzleErrorText(err) {
  return err.key === "error.puzzle_db" ? t("puzzle.db_missing") : t("puzzle.error", { msg: errorText(err) });
}

/* The next press of the help button gives the solution: this move had its hint, or a mistake. */
function solutionNext() { return puzzleHint !== null || puzzleView === "wrong"; }

function showPuzzle() {
  if (!puzzleView) return;  // the first one is still loading
  const levels = puzzleView === "level";
  const card = document.querySelector(".puzzle-card");
  card.hidden = false;
  card.classList.toggle("choosing", levels);
  card.classList.toggle("failed", puzzleError !== null && !puzzleData);

  const solver = puzzleData && (puzzleData.fen.split(" ")[1] === "w" ? "black" : "white");
  const title = byId("puzzle-title");
  title.innerHTML = t(puzzleView === "turn" ? `puzzle.turn_${solver}` : `puzzle.${puzzleView}`);
  // Before the title and the note, which are measured: the points take room from them.
  const { elo, change, speed, moves, right } = puzzleJoining ?? puzzleElo ?? {};
  document.querySelector(".puzzle-elo").hidden = !puzzleElo;
  byId("puzzle-elo").textContent = elo ?? "";
  byId("puzzle-change").textContent = change === undefined ? "" : `${change > 0 ? "+" : change < 0 ? "−" : ""}${Math.abs(change)}`;
  byId("puzzle-change").className = change > 0 ? "up" : change < 0 ? "down" : "";
  // Why these points, when there is something to explain.
  byId("puzzle-why").textContent = speed > 0 ? t("puzzle.with_speed", { points: change - speed, speed })
    : change < 0 && right > 0 ? t("puzzle.moves_right", { right, moves }) : t("puzzle.your_elo");
  if (puzzleView === "wrong" && title.scrollWidth > title.clientWidth) title.textContent = t("puzzle.wrong_short");

  showPuzzleTime();
  const note = byId("puzzle-note");
  if (puzzleError) note.textContent = puzzleErrorText(puzzleError);
  else if (levels || !puzzleData) note.textContent = "";
  else {
    let most = 3;
    do {  // fewer themes where they do not fit
      note.textContent = [puzzleHint && t("puzzle.hint", { square: puzzleHint }),
        puzzleDecided && themeNames(puzzleData.themes, most)].filter(Boolean).join(" · ")  // only now: the themes help
        || t("puzzle.difficulty", puzzleData);
    } while (note.scrollHeight > note.clientHeight + 1 && most-- > (puzzleHint ? 0 : 1));
  }
  note.title = note.textContent;  // the full text, since the CSS cuts an endless error

  // One button, so that the focus stays: the hint, then the solution.
  const help = byId("btn-puzzle-help");
  help.innerHTML = solutionNext()
    ? `<span class="long">${t("puzzle.btn_solution")}</span><span class="short">${t("puzzle.btn_solution_short")}</span>`
    : `${icon("bulb", 18)}${t("puzzle.btn_hint")}`;
  help.hidden = puzzleSolved || !puzzleData;
}

/* The time that counts for the points: the player's, without the moves of the other side. */
function puzzleTime() {
  const thinking = !puzzleSolved && puzzleStep % 2 === 1;
  return puzzleSeconds + (thinking ? (performance.now() - puzzleTurnStart) / 1000 : 0);
}

/* Until the puzzle ends, also after a mistake. One write a second: what the page draws takes the cores from the engines. */
function showPuzzleTime() {
  clearTimeout(puzzleClock);
  const seconds = puzzleTime();
  byId("puzzle-time").hidden = !puzzleData || puzzleView === "level";
  byId("puzzle-time").textContent = `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
  if (!puzzleSolved && puzzleStep % 2 === 1) puzzleClock = setTimeout(showPuzzleTime, 1000 - (seconds * 1000) % 1000);
}

function showPuzzleBoard(animate = true, takenBack = false) {
  const last = puzzleChess.history({ verbose: true }).at(-1);
  // Even steps belong to the other side (setup, reply).
  puzzleBoard.show(puzzleChess, {
    last: last ? [last.from, last.to] : null, canMove: !puzzleSolved && puzzleStep % 2 === 1, animate, played: Boolean(last) && !takenBack,
  });
  puzzleBoard.mark({ hint: puzzleHint });
}

/* Gives the focus to a button when the one pressed, now off or away, has lost it. */
function keepFocus(button) {
  const { activeElement } = document;  // the browser takes the focus off a little later
  if (activeElement === document.body || activeElement.disabled || !activeElement.checkVisibility()) button.focus({ preventScroll: true });
}

async function loadPuzzle() {
  const newButton = byId("btn-puzzle-new");
  const pressed = document.activeElement !== document.body;  // not when the page opens
  newButton.disabled = true;
  puzzleError = null;
  try {
    const next = await invoke("puzzle");
    if (next === null) {  // no Elo yet: the player chooses the level first
      puzzleView = "level";
      return showPuzzle();
    }
    clearTimeout(puzzleTimer);  // a pending move of the old puzzle would land on the new one
    stopJoining();
    puzzleData = next;
    puzzleChess = new Chess(next.fen);
    puzzleElo = { elo: next.elo };
    puzzleStep = 0;
    puzzleSolved = false;
    puzzleDecided = false;
    puzzleSeconds = 0;
    puzzleHint = null;
    puzzleView = "turn";
    showPuzzle();
    if (pressed) keepFocus(byId("btn-puzzle-help"));

    const orientation = puzzleChess.turn() === "w" ? "black" : "white";  // the solver answers the setup
    puzzleBoard ??= createBoard(byId("puzzle-board"), { orientation, onMove: playPuzzle });
    puzzleBoard.setOrientation(orientation);
    showPuzzleBoard(false);
    puzzleTimer = setTimeout(playPuzzleMove, 700);
  } catch (err) {
    puzzleError = err;
    puzzleView ||= "missing";
    showPuzzle();
    newButton.disabled = false;
    if (pressed) keepFocus(newButton);
  }
}

async function startPuzzles(event) {
  event.preventDefault();
  try {
    await invoke("start_puzzles", { elo: Number(byId("puzzle-level").value) });
  } catch (err) {
    puzzleError = err;
    return showPuzzle();
  }
  loadPuzzle();
}

/* Solved, a wrong move or a hint: the first of them decides the puzzle and moves the Elo. */
async function decidePuzzle() {
  if (puzzleDecided) return;
  puzzleDecided = true;
  const { id, rating } = puzzleData;
  const moves = puzzleData.moves.length / 2;
  const result = {
    rating,
    moves,
    moves_right: puzzleSolved ? moves : (puzzleStep - 1) / 2,
    seconds: puzzleTime(),
  };
  try {
    puzzleElo = { ...await invoke("save_puzzle", { id, result }), moves, right: result.moves_right };
  } catch (err) {
    puzzleError = err;
  }
  byId("btn-puzzle-new").disabled = false;  // the next one is chosen on the new Elo
  if (puzzleElo.change > 0 && !matchMedia("(prefers-reduced-motion: reduce)").matches) joinPoints();
  else showPuzzle();
  if (puzzleView === "solution") keepFocus(byId("btn-puzzle-new"));
}

/* ---------- the points won, that join the Elo ---------- */

/* Those of the solution come from the last move, then the bonus from the clock. The number is right from the start:
   puzzleElo has it, and the next puzzle ends the flight. */
async function joinPoints() {
  const { elo, change, speed } = puzzleElo, number = byId("puzzle-elo");
  puzzleJoining = { elo: elo - change };
  showPuzzle();
  try {
    await number.animate(null, 200).finished;  // the last move slides
    if (change > speed) await hitElo(change - speed, document.querySelector("#puzzle-board square.last-to"), 1);
    if (speed) await hitElo(speed, byId("puzzle-time"), 1.35);
  } catch (err) {
    if (err.name === "AbortError") return;  // stopJoining()
    throw err;
  }
  const before = number.getBoundingClientRect().x;
  puzzleJoining = null;
  showPuzzle();
  number.animate([{ transform: `translateX(${before - number.getBoundingClientRect().x}px)` }, {}], { duration: 180, easing: "ease-out" });
  for (const id of ["puzzle-change", "puzzle-why"]) byId(id).animate([{ opacity: 0 }, {}], 220);
}

function stopJoining() {
  puzzleJoining = null;
  for (const el of document.querySelectorAll("#puzzle-elo, .points, .points-spark")) {
    for (const animation of el.getAnimations()) animation.cancel();
    if (el.id !== "puzzle-elo") el.remove();
  }
}

/* `points` appear on `source`, fly to the Elo and push it by `force`. */
async function hitElo(points, source, force) {
  const card = document.querySelector(".puzzle-card"), number = byId("puzzle-elo"), home = card.getBoundingClientRect();
  const middle = (el) => {
    const { x, y, width, height } = el.getBoundingClientRect();
    return { x: x + width / 2 - home.x, y: y + height / 2 - home.y, width, height };
  };
  const from = middle(source), to = middle(number);
  const far = Math.hypot(to.x - from.x, to.y - from.y), way = { x: (to.x - from.x) / far, y: (to.y - from.y) / far };
  const add = (tag, name) => {
    const el = document.createElement(tag);
    el.className = name;
    el.dataset.overlay = "";
    el.ariaHidden = "true";
    el.style.cssText = `left:${to.x}px;top:${to.y}px`;
    card.append(el);
    return el;
  };
  /* Where the points are, so many pixels before the middle of the number. */
  const short = (by, scale) => ({ transform: `translate(${-way.x * by}px,${-way.y * by}px) scale(${scale})` });
  const touch = Math.min(far, 1 / Math.max(Math.abs(way.x) / (to.width / 2 + 14), Math.abs(way.y) / (to.height / 2)));

  const flying = add("span", "points");
  flying.textContent = `+${points}`;
  flying.style.fontSize = `max(1.25rem, ${to.height * .42}px)`;
  await flying.animate([
    { ...short(far, .3), opacity: 0, easing: "ease-out" }, { ...short(far, 1.2), opacity: 1, offset: .14 }, { ...short(far, 1), offset: .32 },
    { ...short(far, 1), offset: .53 }, { ...short(far + 9, 1.05), offset: .66, easing: "cubic-bezier(.7, 0, 1, .7)" }, short(touch, 1),
  ], { duration: 620, fill: "forwards" }).finished;

  number.textContent = puzzleJoining.elo += points;
  flying.animate([{ ...short(touch, 1), opacity: 1 }, { ...short(0, .5), opacity: 0 }], { duration: 110, fill: "forwards" }).onfinish = () => flying.remove();
  for (let i = 0; i < 10; i++) {
    const angle = (i + .5) * Math.PI / 5, out = (i % 2 ? 1 : .72) * (to.height * .75 + 14 * force);
    const x = Math.cos(angle) * (to.width + out) / 2, y = Math.sin(angle) * out, spark = add("i", "points-spark");
    spark.animate([{ transform: `translate(${x * .55}px,${y * .55}px)`, opacity: 1 }, { opacity: 1, offset: .5 },
      { transform: `translate(${x}px,${y}px) scale(.3)`, opacity: 0 }], { duration: 380, easing: "cubic-bezier(.15, .7, .4, 1)" }).onfinish = () => spark.remove();
  }
  const push = (by, scale) => `translate(${way.x * by}px,${way.y * by}px) scale(${scale})`, strength = to.height * .15 * force;
  number.animate([{ color: "var(--up)" }, { color: "var(--up)", offset: .5 }, {}], 620);
  await number.animate([{ transform: "none" }, { transform: push(strength, 1 + .2 * force), offset: .28, easing: "ease-in-out" },
    { transform: push(-strength * .3, .98), offset: .66 }, { transform: "none" }], { duration: 400, easing: "ease-out" }).finished;
}

/* A legal move of the player. */
function playPuzzle(uci) {
  const expected = puzzleData.moves[puzzleStep];
  puzzleChess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  const isMate = puzzleChess.in_checkmate();
  if (uci !== expected && !isMate) {
    puzzleChess.undo();
    puzzleView = "wrong";
    decidePuzzle();
  } else {
    puzzleSeconds = puzzleTime();
    puzzleStep++;
    puzzleHint = null;
    // Unless it is mate, the opponent replies automatically if there are more moves in the sequence.
    if (!isMate && puzzleStep < puzzleData.moves.length) {
      puzzleView = "right";
      puzzleTimer = setTimeout(playPuzzleMove, 600);
    } else {
      puzzleSolved = true;
      puzzleView = puzzleDecided ? "finished" : "solved";
      decidePuzzle();
    }
  }
  showPuzzle();
  showPuzzleBoard(true, puzzleView === "wrong");
}

/* Plays the next move of the sequence on the board: the setup, a reply or a move of the solution. */
function playPuzzleMove() {
  const uci = puzzleData.moves[puzzleStep];
  puzzleChess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  puzzleStep++;
  puzzleTurnStart = performance.now();
  showPuzzleTime();
  showPuzzleBoard();
}

function showPuzzleHint() {
  if (puzzleStep % 2 === 0) return;  // the other side is to move
  puzzleHint = puzzleData.moves[puzzleStep].slice(0, 2);
  decidePuzzle();
  showPuzzle();
  puzzleBoard.mark({ hint: puzzleHint });
}

function showPuzzleSolution() {
  puzzleSeconds = puzzleTime();
  puzzleSolved = true;
  puzzleHint = null;
  puzzleView = "solution";
  showPuzzle();
  byId("btn-puzzle-new").focus();  // the button pressed is gone
  const next = () => {
    playPuzzleMove();
    if (puzzleStep < puzzleData.moves.length) puzzleTimer = setTimeout(next, 900);
  };
  next();
}

function bindPuzzleControls() {
  // The waiting screen has an amber button of its own, and one is enough.
  for (const button of [byId("btn-puzzle-new"), byId("puzzle-start").lastElementChild]) {
    button.classList.add(review.puzzles ? "amber" : "petrol");
  }
  byId("puzzle-start").querySelector(".select").insertAdjacentHTML("beforeend", icon("down", 16));
  byId("puzzle-start").addEventListener("submit", startPuzzles);
  byId("btn-puzzle-new").addEventListener("click", loadPuzzle);
  // The solution wants a press of its own: not the second click of a double one, nor Enter still held. Enter held
  // must not press the button that gets the focus either.
  byId("btn-puzzle-help").addEventListener("click", (event) => {
    if (!solutionNext()) showPuzzleHint();
    else if (event.detail < 2) showPuzzleSolution();
  });
  const card = document.querySelector(".puzzle-card");
  card.addEventListener("keydown", (event) => { if (event.repeat && event.key === "Enter") event.preventDefault(); });
  new ResizeObserver(showPuzzle).observe(card);  // the note keeps the themes that fit
  document.addEventListener("langchange", showPuzzle);
}
