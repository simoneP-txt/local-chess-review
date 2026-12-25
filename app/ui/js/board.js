/* The board one plays on: Chessground, plus the arrow, the tag, the hint and the choice of the promotion. */

const NO_PIECES = "8/8/8/8/8/8/8/8";
const PROMOTIONS = { q: "queen", n: "knight", r: "rook", b: "bishop" };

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
  let choice = null;    // the open promotion: { layer, listeners, focused }, the last what had the focus before

  const overlay = document.createElement("div");
  overlay.className = "board-marks";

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
        container.append(overlay);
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

  function place(animate) {
    const dests = new Map();
    for (const { from, to } of moves) dests.set(from, [...(dests.get(from) ?? []), to]);
    ground.set({
      fen, turnColor: turn,
      animation: { enabled: animate && !matchMedia("(prefers-reduced-motion: reduce)").matches, duration: 200 },
      movable: { color: moves.length ? turn : undefined, dests },
    });
    el.classList.toggle("can-move", moves.length > 0);
  }

  function colourSquares() {
    const classes = new Map();
    const add = (square, name) => classes.set(square, classes.has(square) ? `${classes.get(square)} ${name}` : name);
    if (last) { add(last[0], "last-from"); add(last[1], "last-to"); }
    if (marks.hint) add(marks.hint, "hint");
    ground.set({ highlight: { custom: classes } });
    const [file, rank] = ground.state.orientation === "white" ? "a1" : "h8";
    for (const coord of el.querySelectorAll("coord")) {
      const name = coord.textContent;
      coord.classList.toggle("coloured", classes.has(name < "a" ? file + name : name + rank));
    }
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
    show(chess, { last: lastMove = null, canMove = false, animate = false } = {}) {
      closeChoice();
      ground.cancelMove();
      fen = chess.fen();
      turn = chess.turn() === "w" ? "white" : "black";
      moves = canMove ? chess.moves({ verbose: true }) : [];
      last = lastMove;
      // The slide of the move just played may end; one towards a position left behind may not.
      if (!animate && ground.getFen() !== fen.split(" ")[0]) ground.state.animation.current = undefined;
      place(animate);
      colourSquares();
    },
    mark(next) {
      marks = next;
      colourSquares();
      drawMarks();
    },
    setOrientation(color) {
      cancelChoice();
      ground.cancelMove();
      ground.set({ orientation: color });
      colourSquares();
      drawMarks();
    },
    destroy() {
      closeChoice();
      moves = [];
      resized.disconnect();
      ground.destroy();
      el.replaceChildren();
    },
  };
}
