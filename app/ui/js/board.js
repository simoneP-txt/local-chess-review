/* The board one plays on: Chessground, plus the arrow, the tag, the hint, the choice of the promotion and what flies
   when a piece is taken or a move is great. */

const NO_PIECES = "8/8/8/8/8/8/8/8";
const PROMOTIONS = { q: "queen", n: "knight", r: "rook", b: "bishop" };
const FLY_OUT = "cubic-bezier(.15, .7, .4, 1)";

/* The side of a board is a multiple of 8 device pixels: css/board.css rounds it with --dpr. */
const setScale = () => document.documentElement.style.setProperty("--dpr", devicePixelRatio);
function followScale() {
  setScale();
  matchMedia(`(resolution: ${devicePixelRatio}dppx)`).addEventListener("change", followScale, { once: true });
}
followScale();
addEventListener("resize", setScale);  // the zoom, or a monitor with another scale: this may come first

/* With onChange it is a board to compose on: a piece goes to any square, or away when it is dropped off the board, and
   onChange is told. What such a board holds is read and set through `ground`, Chessground itself. */
function createBoard(el, { orientation, onMove, onChange }) {
  const free = Boolean(onChange);
  let fen = NO_PIECES;
  let turn = "white";
  let moves = [];       // the legal ones, empty when nobody can move
  let last = null;
  let marks = {};
  let shown = new Map();  // the pieces of the position shown last: a move made on the board is not among them yet
  let taken = null;     // the piece the move just played took, { square, role, color }, until mark() breaks it
  let mated = null;     // the square of the mated king
  let jump = {};        // of the piece that made a great move: { frame, animation }
  let choice = null;    // the open promotion: { layer, listeners, focused }, the last what had the focus before

  const overlay = document.createElement("div");
  overlay.className = "board-marks";
  const effects = document.createElement("div");
  effects.className = "board-effects";

  const ground = Chessground(el, {
    fen, orientation, ranksPosition: "left", addDimensionsCssVarsTo: el,
    highlight: { lastMove: false },  // one class for two colours: colourSquares() gives its own
    autoCastle: !free, selectable: { enabled: !free }, draggable: { deleteOnDropOff: free }, animation: { enabled: false },
    movable: { free, showDests: !free, events: { after: free ? undefined : moved } },
    premovable: { enabled: false },
    drawable: { enabled: false, visible: false },
    events: {
      change: onChange,
      insert({ container, board }) {  // again at every flip: Chessground builds its elements anew
        container.append(effects, overlay);
        // Chessground remembers where the board is, and misses a page that moves it without scrolling.
        board.addEventListener("pointerdown", () => ground.state.dom.bounds.clear());
        board.addEventListener("touchcancel", () => ground.cancelMove());  // it leaves the piece where the finger was
      },
    },
  });
  el.classList.toggle("can-move", free);
  const resized = new ResizeObserver(drawMarks);
  resized.observe(el);

  /* Column and row of a square as seen, from the top left. */
  function at(square) {
    const x = square.charCodeAt(0) - 97, y = 8 - square[1];
    return ground.state.orientation === "white" ? [x, y] : [7 - x, 7 - y];
  }

  const canAnimate = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;

  function place(animate) {
    const dests = new Map();
    for (const { from, to } of moves) dests.set(from, [...(dests.get(from) ?? []), to]);
    const motion = canAnimate();
    // The slide of the move just played may end; one towards a position left behind may not.
    if (!animate && ground.getFen() !== fen.split(" ")[0]) ground.state.animation.current = undefined;
    ground.set({
      fen, turnColor: turn,
      animation: { enabled: animate && motion, duration: 200 },
      movable: { color: moves.length ? turn : undefined, dests },
    });
    ground.state.animation.enabled = motion;  // for the next move, if it is made with two taps
    el.classList.toggle("can-move", moves.length > 0);
  }

  function colourSquares() {
    const classes = new Map();
    const add = (square, name) => classes.set(square, classes.has(square) ? `${classes.get(square)} ${name}` : name);
    if (last) { add(last[0], "last-from"); add(last[1], "last-to"); }
    if (marks.hint) add(marks.hint, "hint");
    if (mated) add(mated, "mated");
    ground.set({ highlight: { custom: classes } });
    const [file, rank] = ground.state.orientation === "white" ? "a1" : "h8";
    for (const coord of el.querySelectorAll("coord")) {
      const name = coord.textContent;
      const square = name < "a" ? file + name : name + rank;
      coord.classList.toggle("coloured", classes.has(square));
      coord.classList.toggle("mated", square === mated);
    }
  }

  /* The mated king lies where it stood: css/board.css turns it around the middle of its square. */
  function layKing(falling) {
    for (const color of ["white", "black"]) el.classList.toggle(`mated-${color}`, Boolean(mated) && turn === color);
    el.classList.toggle("falling", falling);
    if (!mated) return;
    const [x, y] = at(mated);
    el.style.setProperty("--king-x", x + .5);
    el.style.setProperty("--king-y", y + .5);
  }

  /* How long until the piece that slides is there, in ms. The CSS waits for it too, in --landing. */
  function landing() {
    const slide = ground.state.animation.current;
    return slide ? Math.max(0, slide.start + 1 / slide.frequency - performance.now()) : 0;
  }

  /* Elements over a square that fly once and go, each with its style and its keyframes. */
  function fly(square, name, flights, timing) {
    const [x, y] = at(square);
    for (const { style, frames } of flights) {
      const flying = document.createElement("i");
      flying.className = name;
      flying.style.cssText = `left:${x * 12.5}%;top:${y * 12.5}%;${style}`;
      effects.append(flying);
      flying.animate(frames, timing).onfinish = () => flying.remove();
    }
  }

  function clearEffects() {
    effects.replaceChildren();
    cancelAnimationFrame(jump.frame);
    jump.animation?.cancel();
    jump = {};
    taken = null;
  }

  /* The taken piece breaks a little before the other one is there. */
  function shatter({ square, role, color }) {
    const side = el.clientWidth / 8, turn = Math.PI / 5;
    const rim = (angle) => `${50 + 71 * Math.cos(angle)}% ${50 + 71 * Math.sin(angle)}%`;
    fly(square, `shard ${role} ${color}`, Array.from({ length: 10 }, (_, i) => {
      const angle = (i + .5) * turn, far = (.55 + i * 37 % 40 / 100) * side;
      const [x, y, spin] = [Math.cos(angle) * far, Math.sin(angle) * far + .18 * side, (i % 2 ? 1 : -1) * (40 + i * 13 % 60)];
      return {
        style: `clip-path:polygon(50% 55%,${rim(i * turn)},${rim((i + 1) * turn)})`,
        frames: [{ transform: "none", opacity: 1 }, { opacity: 1, offset: .45 },
          { transform: `translate(${x}px,${y}px) rotate(${spin}deg) scale(.7)`, opacity: 0 }],
      };
    }), { delay: landing() * .6, duration: 320, easing: FLY_OUT });
  }

  /* A great or brilliant move: a ring if it took a piece ("hit"), else the piece jumps and throws sparks. */
  function celebrate({ square, cls, effect }) {
    const side = el.clientWidth / 8, wait = landing(), style = `--tag:var(--tag-${cls})`;
    if (effect === "hit") {
      fly(square, "ring", [{ style, frames: [{ transform: "scale(.5)", opacity: 1 },
        { transform: "scale(1.35)", opacity: 1, offset: .55 }, { transform: "scale(1.6)", opacity: 0 }] }],
      { delay: wait * .85, duration: 360, easing: "cubic-bezier(.2, .7, .3, 1)" });
    } else {
      fly(square, "spark", Array.from({ length: 8 }, (_, i) => {
        const angle = (i + .5) * Math.PI / 4, far = (i % 2 ? .88 : .66) * side;
        return { style, frames: [{ transform: "scale(.4)", opacity: 1 }, { opacity: 1, offset: .55 },
          { transform: `translate(${Math.cos(angle) * far}px,${Math.sin(angle) * far}px) rotate(90deg) scale(1.1)`, opacity: 0 }] };
      }), { delay: wait + 280, duration: 420, easing: FLY_OUT });
    }
    const [x, y] = at(square), there = `translate(${x * side}px,${y * side}px)`;
    const top = effect === "hit" ? "scale(1.12)" : `translateY(${-.26 * side}px) scale(1.12)`;
    jump.frame = requestAnimationFrame(() => {  // Chessground, that asked for this frame before, has drawn the piece
      const piece = [...el.querySelectorAll("piece")].find((piece) => piece.cgKey === square && !piece.matches(".fading"));
      jump.animation = piece?.animate([{ transform: there, easing: "cubic-bezier(.2, .7, .4, 1)" },
        { transform: `${there} ${top}`, offset: .5, easing: "cubic-bezier(.6, 0, .9, .5)" }, { transform: there }], { delay: wait, duration: 280 });
    });
  }

  function drawMarks() {
    const { arrow, tag } = marks;
    let html = "";
    if (arrow) {
      const [[ax, ay], [bx, by]] = arrow.map(at);
      // The arrow lies along the x axis, 72 units a square, then turns. On a small board it is thicker.
      const length = Math.hypot(bx - ax, by - ay) * 72, width = el.clientWidth < 480 ? 18 : 14;
      const start = width * .6, tip = length - 4, neck = tip - width * 1.9, half = width / 2, wing = width * 1.15;
      const points = `${start},${-half} ${neck},${-half} ${neck},${-wing} ${tip},0 ${neck},${wing} ${neck},${half} ${start},${half}`;
      const angle = Math.atan2(by - ay, bx - ax) * 180 / Math.PI;
      html += `<svg class="board-arrow" viewBox="0 0 576 576" aria-hidden="true">
        <g transform="translate(${ax * 72 + 36} ${ay * 72 + 36}) rotate(${angle})">
        ${["outline", "halo", "fill"].map((name) => `<polygon class="${name}" points="${points}"/>`).join("")}</g></svg>`;
    }
    if (tag) {
      const [x, y] = at(tag.square);
      html += `<span class="board-tag" data-overlay style="--x:${x + 1};--y:${y}">${tagHtml(tag.cls)}</span>`;
    }
    overlay.innerHTML = html;
  }

  function moved(from, to) {  // a moment after the drop: show() may have changed the position since
    const options = moves.filter((move) => move.from === from && move.to === to);
    if (options.length) options[0].promotion ? choosePromotion(from, to) : play(from, to, "");
  }

  function play(from, to, promotion) {
    closeChoice();
    const next = new Chess(fen);
    next.move({ from, to, promotion });
    fen = next.fen();  // Chessground does not know en passant and promotion
    moves = [];
    last = [from, to];
    place(false);
    colourSquares();
    onMove(from + to + promotion);
  }

  function choosePromotion(from, to) {
    const [x, y] = at(to);
    const layer = document.createElement("div");
    layer.className = "promotion";
    layer.dataset.overlay = "";
    layer.setAttribute("role", "group");
    layer.setAttribute("aria-label", t("promotion.title"));
    const buttons = Object.entries(PROMOTIONS).map(([letter, role], i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `${role} ${turn}`;
      button.setAttribute("aria-label", t(`promotion.${role}`));
      button.style.left = `${x * 12.5}%`;
      button.style.top = `${(y ? 7 - i : i) * 12.5}%`;
      button.addEventListener("click", () => play(from, to, letter));
      return button;
    });
    layer.append(...buttons);

    const listeners = new AbortController();
    const listen = (event, run) => document.addEventListener(event, run, { capture: true, signal: listeners.signal });
    // The press that opened the choice ends with a click too: only one that starts now can close it.
    let pressed = false;
    listen("pointerdown", () => { pressed = true; });
    listen("click", (event) => { if (pressed && !buttons.includes(event.target)) cancelChoice(); });
    listen("keydown", (event) => {  // before the page, whose arrows go through the game
      const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
      if (!step && event.key !== "Escape") return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!step) return cancelChoice();
      const current = Math.max(buttons.indexOf(document.activeElement), 0);
      buttons[(current + (y ? -step : step) + 4) % 4].focus();
    });
    choice = { layer, listeners, focused: document.activeElement };
    ground.state.dom.elements.container.append(layer);
    buttons[0].focus({ preventScroll: true });
  }

  function closeChoice() {
    if (!choice) return;
    const { layer, listeners, focused } = choice;
    choice = null;
    listeners.abort();
    const lost = layer.contains(document.activeElement) || document.activeElement === document.body;
    layer.remove();
    // shortcut: Enter still held presses the button that gets the focus, stop it at the keyup if a page suffers from it
    if (lost) focused.focus({ preventScroll: true });
  }

  function cancelChoice() {
    if (!choice) return;
    closeChoice();
    place(false);
  }

  return {
    ground,
    /* With `played` the position comes from the one shown before with the move `last`: what it took breaks at mark(). */
    show(chess, { last: lastMove = null, canMove = false, animate = false, played = false } = {}) {
      closeChoice();
      clearEffects();
      ground.cancelMove();
      fen = chess.fen();
      turn = chess.turn() === "w" ? "white" : "black";
      moves = canMove ? chess.moves({ verbose: true }) : [];
      last = lastMove;
      place(animate);
      const lively = played && canAnimate();
      if (lively) {
        const [from, to] = last, enPassant = shown.get(from)?.role === "pawn" && from[0] !== to[0] && !shown.has(to);
        const square = enPassant ? to[0] + from[1] : to;
        taken = shown.has(square) ? { square, ...shown.get(square) } : null;
      }
      shown = new Map(ground.state.pieces);
      mated = chess.in_checkmate() ? [...shown].find(([, { role, color }]) => role === "king" && color === turn)[0] : null;
      el.style.setProperty("--landing", `${landing()}ms`);
      layKing(lively);
      colourSquares();
    },
    /* `effect` of the tag, for a move that has just got it: see celebrate(). */
    mark(next) {
      marks = next;
      colourSquares();
      drawMarks();
      const effect = canAnimate() && next.tag?.effect;
      if (taken && !effect) shatter(taken);
      taken = null;
      if (!effect) return;
      celebrate(next.tag);
      const tag = overlay.querySelector(".board-tag");
      tag.classList.add("pop");
      tag.style.setProperty("--landing", `${landing()}ms`);  // its own: the king may be falling already
    },
    setOrientation(color) {
      cancelChoice();
      clearEffects();
      ground.cancelMove();
      ground.set({ orientation: color });
      layKing(false);
      colourSquares();
      drawMarks();
    },
    destroy() {
      closeChoice();
      clearEffects();
      moves = [];
      resized.disconnect();
      ground.destroy();
      el.replaceChildren();
    },
  };
}
