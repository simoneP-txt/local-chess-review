/* =============================================================
   FREE BOARD: the position editor. "Explore" then runs the review screen on the composed
   position, as on a game without moves.
   ============================================================= */
const NO_RATINGS = { white: null, black: null };
const CASTLING = { K: ["e1", "h1"], Q: ["e1", "a1"], k: ["e8", "h8"], q: ["e8", "a8"] };  // homes of king and rook
const NO_EXTRA = ["-", "0", "1"];  // en passant and move counters: only a pasted or saved FEN has others
const PIECE_NAMES = { K: "king", Q: "queen", R: "rook", B: "bishop", N: "knight", P: "pawn" };

let editor = null;               // its chessboard, with the two trays
let tool = null;                 // the piece picked in a tray ("wK", ...), "erase" or nothing
let rights = new Set("KQkq");    // the castling rights wanted: only those with king and rook at home count
let extra = NO_EXTRA;
let cursor = "e1";               // the square the keyboard is on
let composed = "";               // the FEN of the editor as it is
let positionsShown = [];         // the saved positions, as the core answered them

const radio = (name) => document.querySelector(`input[name="${name}"]:checked`).value;
const setRadio = (name, value) => { document.querySelector(`input[name="${name}"][value="${value}"]`).checked = true; };
const castleBoxes = () => [...document.querySelectorAll("#castling input")];

function showEditorStatus(text, isError = false) {
  say(byId("editor-status"), text);
  byId("editor-status").classList.toggle("loading-error", isError);
}

/* Everything that follows from the pieces, the side to move and the view. */
function refreshEditor(position = editor.position()) {
  for (const box of castleBoxes()) {
    const color = box.value === box.value.toUpperCase() ? "w" : "b";
    const [king, rook] = CASTLING[box.value];
    box.disabled = position[king] !== `${color}K` || position[rook] !== `${color}R`;
    box.checked = !box.disabled && rights.has(box.value);
  }
  const castling = castleBoxes().filter((box) => box.checked).map((box) => box.value).join("") || "-";
  composed = [Chessboard.objToFen(position), radio("turn"), castling, ...extra].join(" ");
  byId("fen").value = composed;
  sessionStorage.setItem("board", JSON.stringify({ fen: composed, blackView: radio("view") === "black" }));
  exploreTurn++;  // a check still on its way is about another position
  showEditorStatus(() => "");
  decorateEditor(position);
}

/* chessboard.js draws plain elements: names, keyboard and the picked piece are added here,
   again after every redraw of the squares. */
function decorateEditor(position = editor.position()) {
  const label = (piece) => `${t(`piece.${PIECE_NAMES[piece[1]]}`)}, ${
    t(piece[0] === "w" ? "review.color_white" : "review.color_black").toLowerCase()}`;
  for (const el of document.querySelectorAll("#editor-board [data-square]")) {
    const name = el.dataset.square;
    el.tabIndex = name === cursor ? 0 : -1;  // one tab stop for the board, the arrows move it
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", position[name] ? `${name}, ${label(position[name])}` : name);
  }
  for (const img of document.querySelectorAll("#editor-board [class*=spare-pieces] img")) {
    img.tabIndex = 0;
    img.setAttribute("role", "button");
    img.setAttribute("aria-label", label(img.dataset.piece));
    img.setAttribute("aria-pressed", img.dataset.piece === tool);
  }
  byId("btn-eraser").setAttribute("aria-pressed", tool === "erase");
  byId("btn-eraser").classList.toggle("active", tool === "erase");
}

function pickTool(picked) {
  tool = picked;
  decorateEditor();
}

/* A tap on a square: the picked piece goes there, or leaves if it is there already. */
function applyTool(square) {
  if (!tool) return;
  const position = editor.position();
  if (tool === "erase" || position[square] === tool) delete position[square];
  else position[square] = tool;
  editor.position(position, false);
}

/* Puts a FEN, whole or only its first fields, on the editor; false if it cannot be read. */
function loadFen(text) {
  const [placement, turn = "w", castling = "-", ep = "-", half = "0", full = "1", ...more] = text.trim().split(/\s+/);
  const fields = [placement, turn, castling, ep, half, full === "0" ? "1" : full];  // some tools write 0
  if (more.length || !new Chess().validate_fen(fields.join(" ")).valid) return false;
  editor.position(placement, false);
  setRadio("turn", turn);
  rights = new Set(castling);
  extra = fields.slice(3);
  refreshEditor();
  return true;
}

/* The FEN field may say something the board does not show yet, or cannot. */
function applyFenField() {
  const text = byId("fen").value;
  const accepted = text.trim() === composed || loadFen(text);
  showEditorStatus(() => (accepted ? "" : t("error.invalid_position")), !accepted);
  return accepted;
}

/* The core says whether the position can be played: its answer is also the evaluation. */
async function explorePosition() {
  if (!applyFenField()) return;
  const fen = composed;
  const turn = ++exploreTurn;
  showEditorStatus(() => t("common.loading"));
  try {
    const start = await explore({ startFen: fen, moves: [], ratings: NO_RATINGS });
    if (turn !== exploreTurn) return;
    analysis = { start_fen: fen, start, moves: [], real_elo: NO_RATINGS };
  } catch (err) {
    if (turn === exploreTurn) showEditorStatus(() => errorText(err), true);
    return;
  }
  showEditorStatus(() => "");
  orientation = radio("view");
  showScreen("moves");
  setupBoard();
  goToPly(0);
  byId("btn-prev").focus();  // the button that had it is hidden now
  setTimeout(() => board.resize(), 50);
}

function backToEditor() {
  leaveExplorer();
  showScreen("editor");
  editor.resize();  // the window may have changed while it was hidden
  refreshEditor();
}

function showPositions(positions) {
  positionsShown = positions;
  byId("saved").classList.toggle("d-none", !positions.length);
  byId("saved-list").replaceChildren(...positions.map((saved, index) => {
    const name = saved.name || new Date(saved.created_at * 1000).toLocaleDateString(getCurrentLang());
    const row = document.createElement("li");
    row.className = "d-flex gap-2";
    const open = document.createElement("button");
    open.className = "btn btn-outline-light saved-open";
    open.textContent = name;
    open.addEventListener("click", () => {
      setRadio("view", saved.black_view ? "black" : "white");
      editor.orientation(radio("view"));
      loadFen(saved.fen);
      byId("editor-board").scrollIntoView({ block: "nearest" });  // on a phone the list is far below
    });
    const remove = document.createElement("button");
    remove.className = "btn btn-outline-light";
    remove.textContent = "✕";
    remove.setAttribute("aria-label", t("board.delete", { name }));
    remove.addEventListener("click", async () => {
      if (!(await askPositions("delete_position", { id: saved.id }))) return;
      // the row is gone: the next one, else the one before, else the save button
      const rows = document.querySelectorAll("#saved-list .saved-open");
      (rows[index] || rows[rows.length - 1] || byId("btn-save")).focus();
    });
    row.append(open, remove);
    return row;
  }));
}

/* The three commands of the saved positions answer with the whole list; true when it came. */
async function askPositions(command, args) {
  const asked = composed;  // the status belongs to the position on the board when asking
  try {
    showPositions(await invoke(command, args));
    if (asked === composed) showEditorStatus(() => "");
    return true;
  } catch (err) {
    if (asked === composed) showEditorStatus(() => errorText(err), true);
    return false;
  }
}

function openFreeBoard() {
  document.body.classList.add("free-board");
  byId("move-panel").append(byId("variation-banner"));  // there is no list of moves to stand above
  meta = {};  // no players, no clocks
  byId("btn-back-summary").dataset.i18n = "board.edit";
  byId("btn-variation-back").dataset.i18n = "board.btn_back";  // applied when the page is ready
  let pressed = null;  // the square a tap began on
  editor = Chessboard("editor-board", {
    position: "start",
    sparePieces: true,
    dropOffBoard: "trash",
    pieceTheme: "vendor/pieces/{piece}.png",
    showNotation: true,
    snapbackSpeed: 0,
    snapSpeed: 0,  // a redraw under a finger that just came down would lose the end of its drag
    onChange: (_, position) => {  // editor.position() still answers the old one here
      extra = NO_EXTRA;
      refreshEditor(position);
    },
    onDragMove: (square, _, source) => {
      if (square !== source) pressed = null;  // left its square: not a tap, even if it comes back
    },
    onDrop: (source, target, piece) => {
      // pressed and released on the tray, without reaching the board: the piece is picked
      if (source === "spare" && target === "offboard") pickTool(piece);
      if (source === target) return "snapback";  // a tap: applyTool has it
    },
  });

  // Taps by pointer events: chessboard.js takes the click, and a finger also raises mouse events.
  byId("editor-board").addEventListener("pointerdown", (e) => {
    pressed = e.button === 0 ? e.target.closest("[data-square]")?.dataset.square : null;
  });
  document.addEventListener("pointerup", (e) => {
    // the piece being dragged follows the mouse and takes the event: the square is under it
    const under = document.elementsFromPoint(e.clientX, e.clientY)
      .find((el) => el.matches("#editor-board [data-square]"));
    const square = pressed;
    pressed = null;
    // after the event: a redraw now would take the piece from under chessboard.js's touchend
    if (square && under?.dataset.square === square) setTimeout(applyTool, 0, square);
  });
  byId("editor-board").addEventListener("keydown", (e) => {
    const { square, piece } = e.target.dataset;  // a square, or a piece of a tray
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (square) applyTool(square);
      else if (piece) pickTool(piece);
      return;
    }
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!square || !step) return;
    e.preventDefault();
    const sign = radio("view") === "black" ? -1 : 1;
    const next = String.fromCharCode(square.charCodeAt(0) + sign * step[0]) + (Number(square[1]) + sign * step[1]);
    if (!/^[a-h][1-8]$/.test(next)) return;
    cursor = next;
    decorateEditor();
    document.querySelector(`#editor-board [data-square="${next}"]`).focus();
  });

  byId("btn-eraser").addEventListener("click", () => pickTool(tool === "erase" ? null : "erase"));
  byId("btn-board-start").addEventListener("click", () => loadFen(new Chess().fen()));
  byId("btn-board-clear").addEventListener("click", () => {
    rights = new Set();
    extra = NO_EXTRA;
    editor.position({}, false);
    refreshEditor();
  });
  for (const input of document.querySelectorAll('input[name="turn"]')) {
    input.addEventListener("change", () => { extra = NO_EXTRA; refreshEditor(); });
  }
  for (const input of document.querySelectorAll('input[name="view"]')) {
    input.addEventListener("change", () => { editor.orientation(input.value); refreshEditor(); });
  }
  for (const box of castleBoxes()) {
    box.addEventListener("change", () => {
      if (box.checked) rights.add(box.value);
      else rights.delete(box.value);
      refreshEditor();
    });
  }
  byId("fen").addEventListener("change", applyFenField);
  byId("btn-explore").addEventListener("click", explorePosition);
  byId("btn-save").addEventListener("click", async () => {
    if (!applyFenField()) return;
    const saved = await askPositions("save_position",
      { name: byId("position-name").value.trim(), fen: composed, blackView: radio("view") === "black" });
    if (saved) byId("position-name").value = "";
  });
  window.addEventListener("resize", () => {
    if (byId("editor").hidden) return;
    editor.resize();
    decorateEditor();
  });

  const kept = JSON.parse(sessionStorage.getItem("board"));
  if (kept) {
    setRadio("view", kept.blackView ? "black" : "white");
    editor.orientation(radio("view"));
  }
  if (!kept || !loadFen(kept.fen)) refreshEditor();
  askPositions("positions");
}

document.addEventListener("langchange", () => {
  if (!editor) return;
  decorateEditor();
  showPositions(positionsShown);
});
