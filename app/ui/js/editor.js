/* ============================================================
   The FREE BOARD: a position composed by hand. "Explore" then opens the screen of the moves on it, as on a game
   without moves.
   ============================================================ */
const NO_RATINGS = { white: null, black: null };
const CASTLING = { K: ["e1", "h1"], Q: ["e1", "a1"], k: ["e8", "h8"], q: ["e8", "a8"] };  // homes of king and rook
const NO_EXTRA = ["-", "0", "1"];  // en passant and move counters: only a pasted or saved FEN has others
const ROLES = { k: "king", q: "queen", r: "rook", b: "bishop", n: "knight", p: "pawn" };

let editorBoard = null;
let tool = null;                 // the piece picked in a tray ("white king", ...), "erase" or nothing
let rights = new Set("KQkq");    // the castling rights wanted: only those with king and rook at home count
let extra = NO_EXTRA;
let cursor = "e1";               // the square the keyboard is on
let composed = "";               // the FEN of the board as it is
let positionsShown = [];         // the saved positions, as the core answered them
let pressed = null;              // the square a tap began on
let lifted = null;               // where in a tray a press began: it becomes a drag once it moves

{
const tray = (color, more = "") => `<div class="tray ${color}">${Object.values(ROLES).map((role) =>
  `<button type="button" data-tool="${color} ${role}"><span class="cg-wrap">${pieceHtml(`${color} ${role}`)}</span></button>`).join("")}${more}</div>`;
const side = (color) => `<i class="dot ${color}"></i><span data-i18n="summary.${color}"></span>`;
const castle = (value, color, text) => `<label><input type="checkbox" value="${value}" /><span class="sr-only" data-i18n="summary.${color}"></span> ${text}</label>`;
const squares = [...Array(64)].map((_, i) => `<button type="button" data-square="${"abcdefgh"[i % 8]}${8 - Math.floor(i / 8)}"></button>`).join("");

byId("editor").innerHTML = `
  <div class="editor-page">
    ${tray("black")}
    <div class="board"><div id="editor-board"></div><div id="editor-squares" role="group" data-i18n-label="menu.board_short">${squares}</div></div>
    ${tray("white", `<button type="button" data-tool="erase" data-i18n-label="board.eraser">${icon("erase", 24)}</button>`)}
    <div class="editor-side">
      <div class="box editor-setup">
        <h1 class="title" data-i18n="menu.board"></h1>
        <div class="editor-turn" role="group" aria-labelledby="turn-label">
          <span class="label" id="turn-label" data-i18n="board.turn"></span>
          <div class="segment">
            <label><input type="radio" class="sr-only" name="turn" value="w" checked />${side("white")}</label>
            <label><input type="radio" class="sr-only" name="turn" value="b" />${side("black")}</label>
          </div>
        </div>
        <div id="editor-details">
          <div id="castling" role="group" aria-labelledby="castling-label">
            <span class="label" id="castling-label" data-i18n="board.castling"></span>
            <div>${side("white")}${castle("K", "white", "O-O")}${castle("Q", "white", "O-O-O")}</div>
            <div>${side("black")}${castle("k", "black", "O-O")}${castle("q", "black", "O-O-O")}</div>
          </div>
          <label class="label" for="fen">FEN</label>
          <input type="text" id="fen" class="field mono" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="editor-status" />
          <p class="editor-status" id="editor-status" role="status"></p>
        </div>
      </div>
      <div class="editor-buttons">
        <div class="editor-tools">
          <div class="editor-reset">
            <button type="button" class="button" id="btn-board-start"><span class="long" data-i18n="board.start"></span><span class="short" data-i18n="board.start_short"></span></button>
            <button type="button" class="button" id="btn-board-clear" data-i18n="board.clear"></button>
          </div>
          <button type="button" class="button" id="btn-details" data-i18n="board.details"></button>
        </div>
        <div class="editor-foot">
          <button type="button" class="button" id="btn-saved" data-i18n="board.saved_short"></button>
          <button type="button" class="button amber" id="btn-explore" data-i18n="board.explore"></button>
          <button type="button" class="button square" id="btn-editor-flip" data-i18n-label="menu.flip">${icon("flip")}</button>
        </div>
      </div>
      <div class="box" id="editor-saved">
        <h2 class="heading" data-i18n="board.saved"></h2>
        <label class="label" for="position-name" data-i18n="board.name"></label>
        <div class="saved-new">
          <input type="text" id="position-name" class="field" autocomplete="off" />
          <button type="button" class="button quiet" id="btn-save" data-i18n="board.save"></button>
        </div>
        <p class="editor-status" id="saved-status" role="status"></p>
        <ul id="saved-list"></ul>
      </div>
    </div>
  </div>`;

document.body.insertAdjacentHTML("beforeend", `
  <dialog class="sheet" id="details-dialog" data-i18n-label="board.details">${sheetHead(heading("board.details"))}</dialog>
  <dialog class="sheet" id="saved-dialog" data-i18n-label="board.saved">${sheetHead(heading("board.saved"))}</dialog>
  <dialog class="sheet narrow" id="delete-dialog" data-i18n-label="board.delete_ask">
    <div class="sheet-head">${heading("board.delete_ask")}</div>
    <div id="delete-what"></div>
    <form method="dialog" id="delete-answers">
      <button class="button" data-i18n="common.cancel"></button>
      <button class="button petrol" id="btn-delete" data-i18n="board.delete_yes"></button>
    </form>
  </dialog>`);
}

function pieceHtml(name, style = "") { return `<piece class="${name}" style="${style}"></piece>`; }

const setTurn = (value) => { document.querySelector(`input[name="turn"][value="${value}"]`).checked = true; };
const castleBoxes = () => [...document.querySelectorAll("#castling input")];

/* A sentence under the FEN, or under the name of the position to save. */
function showStatus(id, text, isError = true) {
  say(byId(id), text);
  byId(id).classList.toggle("failed", isError && byId(id).textContent !== "");
}

/* ---------- the position ---------- */

/* What the core refuses, as far as it can be told here: it has the last word when one explores.
   shortcut: too many pieces and impossible checks are only told on "Explore", if somebody asks for them at once. */
function canBePlayed(fen) {
  const [placement, turn, castling] = fen.split(" ");
  if (!/^[^K]*K[^K]*$/.test(placement) || !/^[^k]*k[^k]*$/.test(placement)) return false;
  if (/p/i.test(placement.split("/")[0] + placement.split("/")[7])) return false;
  return !new Chess(`${placement} ${turn === "w" ? "b" : "w"} ${castling} - 0 1`).in_check();
}

function showValidity() {
  const valid = canBePlayed(composed);
  showStatus("editor-status", () => (valid ? "" : t("board.invalid")));
}

/* Everything that follows from the pieces, the side to move and the view. */
function refreshEditor() {
  const { state, getFen } = editorBoard.ground;
  for (const box of castleBoxes()) {
    const color = box.value < "a" ? "white" : "black";
    const isHome = (square, role) => state.pieces.get(square)?.color === color && state.pieces.get(square).role === role;
    const [king, rook] = CASTLING[box.value];
    box.disabled = !isHome(king, "king") || !isHome(rook, "rook");
    box.checked = !box.disabled && rights.has(box.value);
  }
  const castling = castleBoxes().filter((box) => box.checked).map((box) => box.value).join("") || "-";
  composed = [getFen(), document.querySelector('input[name="turn"]:checked').value, castling, ...extra].join(" ");
  byId("fen").value = composed;
  sessionStorage.setItem("board", JSON.stringify({ fen: composed, blackView: orientation === "black" }));
  exploreTurn++;  // a check still on its way is about another position
  showExploring(false);
  showValidity();
  nameControls();
}

/* The names of the squares and of the pieces to pick, and which one is picked. */
function nameControls() {
  const name = (color, role) => `${t(`piece.${role}`)}, ${t(`summary.${color}`).toLowerCase()}`;
  const squares = byId("editor-squares");
  if ((squares.firstElementChild.dataset.square === "a8") !== (orientation === "white")) squares.append(...[...squares.children].reverse());
  for (const el of squares.children) {
    const { square } = el.dataset, piece = editorBoard.ground.state.pieces.get(square);
    el.tabIndex = square === cursor ? 0 : -1;  // one tab stop for the board, the arrows move it
    el.setAttribute("aria-label", piece ? `${square}, ${name(piece.color, piece.role)}` : square);
  }
  for (const el of document.querySelectorAll("#editor [data-tool]")) {
    if (el.dataset.tool !== "erase") el.setAttribute("aria-label", name(...el.dataset.tool.split(" ")));
    el.setAttribute("aria-pressed", el.dataset.tool === tool);
  }
}

/* A tap on a square: the picked piece goes there, or leaves if it is there already. */
function applyTool(square) {
  if (!tool) return;
  const { state, setPieces } = editorBoard.ground, there = state.pieces.get(square), [color, role] = tool.split(" ");
  const same = there?.color === color && there.role === role;
  setPieces(new Map([[square, tool === "erase" || same ? undefined : { color, role }]]));
  positionChanged();
}

function positionChanged() {
  extra = NO_EXTRA;
  refreshEditor();
}

/* Puts a FEN, whole or only its first fields, on the board; false if it cannot be read, and the board keeps its own. */
function loadFen(text) {
  const [placement, turn = "w", castling = "-", ep = "-", half = "0", full = "1", ...more] = text.trim().split(/\s+/);
  const fields = [placement, turn, castling, ep, half, full === "0" ? "1" : full];  // some tools write 0
  if (more.length || !new Chess().validate_fen(fields.join(" ")).valid) return false;
  setPlacement(placement);
  setTurn(turn);
  rights = new Set(castling);
  extra = fields.slice(3);
  refreshEditor();
  return true;
}

function setPlacement(fen) {
  editorBoard.ground.cancelMove();  // a piece being dragged is of the position before
  editorBoard.ground.set({ fen });
}

/* The FEN field may say something the board does not show yet, or cannot. */
function applyFenField() {
  const text = byId("fen").value;
  const accepted = text.trim() === composed || loadFen(text);
  if (accepted) showValidity();
  else showStatus("editor-status", () => t("board.invalid"));
  return accepted;
}

function flipEditor() {
  orientation = orientation === "white" ? "black" : "white";
  editorBoard.setOrientation(orientation);
  refreshEditor();
}

/* ---------- exploring it ---------- */

function showExploring(on) {
  byId("btn-explore").textContent = on ? "…" : t("board.explore");
  byId("btn-explore").setAttribute("aria-busy", on);
}

/* The core says whether the position can be played: its answer is also the evaluation. */
async function explorePosition() {
  if (!applyFenField()) return refusePosition(() => t("error.invalid_position"));
  const fen = composed;
  const turn = ++exploreTurn;
  showExploring(true);
  showStatus("editor-status", () => t("common.loading"), false);
  try {
    const start = await explore({ startFen: fen, moves: [], ratings: NO_RATINGS });
    if (turn !== exploreTurn) return;
    await closePanels();
    if (turn !== exploreTurn) return;  // what was typed in a panel has changed the position
    dropPointer();
    analysis = { start_fen: fen, start, moves: [], real_elo: NO_RATINGS };
  } catch (err) {
    if (turn === exploreTurn) refusePosition(() => errorText(err));
    return;
  }
  showExploring(false);
  showValidity();
  document.querySelector("#moves .moves-nav").before(byId("editor-saved"));  // in the wide windows it stays at the right
  openMoves(0);
  byId("btn-prev").focus();  // the button that had it is hidden now
}

/* Closes the panels of this page, and waits until they have given back what they hold. */
async function closePanels() {
  for (const dialog of [byId("details-dialog"), byId("saved-dialog")]) {
    if (!dialog.open) continue;
    const closed = new Promise((done) => dialog.addEventListener("close", done, { once: true }));
    dialog.close();
    await closed;
  }
}

/* Why it cannot be explored, under the FEN: where the page has no room for it, in its panel. */
function refusePosition(text) {
  showExploring(false);
  showStatus("editor-status", text);
  if (!byId("fen").getClientRects().length) openDetails(byId("btn-explore"));
}

function backToEditor() {
  leaveExplorer();
  document.querySelector(".editor-side").append(byId("editor-saved"));
  showScreen("editor");
  editorBoard.setOrientation(orientation);  // it may have been turned meanwhile
  refreshEditor();
  byId("btn-explore").focus();
}

/* ---------- the saved positions ---------- */

/* A small board, only to look at. */
function smallBoardHtml(fen, blackView) {
  const letters = [...fen.split(" ")[0].replaceAll("/", "").replace(/\d/g, (count) => " ".repeat(count))].slice(0, 64);
  if (blackView) letters.reverse();
  return `<span class="small-board cg-wrap" aria-hidden="true"><cg-board>${letters.map((letter, i) => {
    const role = ROLES[letter.toLowerCase()];
    return role ? pieceHtml(`${letter < "a" ? "white" : "black"} ${role}`, `left:${i % 8 * 12.5}%;top:${Math.floor(i / 8) * 12.5}%`) : "";
  }).join("")}</cg-board></span>`;
}

function showPositions(positions) {
  positionsShown = positions;
  byId("saved-list").innerHTML = positions.map((saved) => {
    const date = new Date(saved.created_at * 1000).toLocaleDateString(getCurrentLang(), { day: "numeric", month: "short" });
    const name = escapeHtml(saved.name || date);
    return `<li data-id="${Number(saved.id)}"><button type="button" class="saved-open">${smallBoardHtml(saved.fen, saved.black_view)}
      <span class="saved-name"><b>${name}</b> ${saved.name ? `<span class="muted fine">${date}</span>` : ""}</span></button>
      <button type="button" class="saved-delete" aria-label="${escapeHtml(t("board.delete", { name: saved.name || date }))}">${icon("close", 18)}</button></li>`;
  }).join("");
}

function openSaved(saved) {
  byId("saved-dialog").close();
  if (byId("editor").hidden) backToEditor();
  orientation = saved.black_view ? "black" : "white";
  editorBoard.setOrientation(orientation);
  loadFen(saved.fen);
}

/* A deleted position does not come back. `button` is the ✕ of its row. */
function askDelete(saved, button) {
  byId("delete-what").innerHTML = button.previousElementSibling.innerHTML;
  byId("btn-delete").onclick = (e) => {
    if (e.detail < 2) deleteSaved(saved);
    else e.preventDefault();  // the second tap of a double tap on the ✕
  };
  openPanel(byId("delete-dialog"), button);
}

async function deleteSaved(saved) {
  const index = positionsShown.indexOf(saved);
  if (!(await askPositions("delete_position", { id: saved.id }))) return;
  // the row is gone: the next one, else the one before, else the save button
  const rows = document.querySelectorAll("#saved-list .saved-open");
  (rows[index] || rows[rows.length - 1] || byId("btn-save")).focus();
}

/* The three commands of the saved positions answer with the whole list; true when it came. */
async function askPositions(command, args) {
  const asked = composed;  // the status belongs to the position on the board when asking
  try {
    showPositions(await invoke(command, args));
    if (asked === composed) showStatus("saved-status", () => "");
    return true;
  } catch (err) {
    if (asked === composed) showStatus("saved-status", () => errorText(err));
    return false;
  }
}

/* While exploring it is the position after the moves tried. */
async function savePosition() {
  const exploring = byId("editor").hidden;
  if (!exploring && !applyFenField()) return showStatus("saved-status", () => t("error.invalid_position"));
  const saved = await askPositions("save_position",
    { name: byId("position-name").value.trim(), fen: exploring ? chess.fen() : composed, blackView: orientation === "black" });
  if (saved) byId("position-name").value = "";
}

/* ---------- the panels of the small windows ---------- */

/* Castling and FEN, and in the lowest windows also what the page leaves out there. */
function openDetails(opener) {
  const details = byId("editor-details"), dialog = byId("details-dialog");
  const left = [...document.querySelectorAll(".editor-turn, .editor-reset")].filter((el) => !el.lastElementChild.getClientRects().length);
  const homes = left.map((el) => [el.parentElement, el.nextSibling]);
  lend(details, dialog, opener);
  details.prepend(...left);
  dialog.addEventListener("close", () => left.forEach((el, i) => homes[i][0].insertBefore(el, homes[i][1])), { once: true });
}

/* The keyboard of a phone or of a tablet shortens the window: the page keeps the height it had, or it would change
   layout, and take the field away, while one types. */
let heldPage = null;  // {width, height}
function holdPage() {
  const typing = document.activeElement.matches("#fen, #position-name");
  if (heldPage && (innerWidth !== heldPage.width || innerHeight >= heldPage.height)) heldPage = null;
  if (typing) heldPage ??= { width: innerWidth, height: innerHeight };
  byId("editor").style.height = heldPage ? `${heldPage.height}px` : "";
  if (typing && innerHeight < heldPage.height) document.activeElement.scrollIntoView({ block: "center", behavior: "instant" });
}
if (navigator.userAgent.includes("Android")) {
  addEventListener("resize", holdPage);
  document.addEventListener("focusin", holdPage);
}

/* ---------- pointer and keys ---------- */

/* Forgets the tap or the drag under way: Chessground does not notice a touch that is cancelled or a board that goes. */
function dropPointer() {
  pressed = lifted = null;
  editorBoard.ground.cancelMove();
}

function bindEditor() {
  const { ground } = editorBoard;
  const squareAt = (e) => ground.getKeyAtDomPos([e.clientX, e.clientY]);

  // Taps by pointer events: Chessground stops the click of a finger on a piece.
  byId("editor-board").addEventListener("pointerdown", (e) => { pressed = e.button === 0 ? squareAt(e) : null; });
  for (const tray of document.querySelectorAll("#editor .tray")) {
    tray.addEventListener("pointerdown", (e) => {
      const piece = e.target.closest("[data-tool]")?.dataset.tool;
      lifted = e.button === 0 && piece && piece !== "erase" ? { piece, x: e.clientX, y: e.clientY } : null;
    });
    tray.addEventListener("click", (e) => {
      const picked = e.target.closest("[data-tool]")?.dataset.tool;
      if (!picked) return;
      tool = tool === picked ? null : picked;
      nameControls();
    });
  }
  document.addEventListener("pointermove", (e) => {
    if (pressed && squareAt(e) !== pressed) pressed = null;  // left its square: not a tap, even if it comes back
    if (!lifted || Math.hypot(e.clientX - lifted.x, e.clientY - lifted.y) < 4) return;
    const [color, role] = lifted.piece.split(" ");
    lifted = null;
    ground.state.dom.bounds.clear();
    ground.dragNewPiece({ color, role }, e, true);
  });
  document.addEventListener("pointerup", (e) => {
    const square = pressed;
    pressed = lifted = null;
    // after the event: Chessground still has to end the drag that every press on a piece begins
    if (square && squareAt(e) === square) setTimeout(applyTool, 0, square);
  });
  document.addEventListener("pointercancel", dropPointer);

  // The squares under the keys let the pointer through: a click on one comes from Enter, Space or a screen reader.
  byId("editor-squares").addEventListener("click", (e) => { if (e.target.dataset.square) applyTool(e.target.dataset.square); });
  byId("editor-squares").addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!step) return;
    e.preventDefault();
    const sign = orientation === "black" ? -1 : 1;
    const next = String.fromCharCode(cursor.charCodeAt(0) + sign * step[0]) + (Number(cursor[1]) + sign * step[1]);
    if (!/^[a-h][1-8]$/.test(next)) return;
    cursor = next;
    nameControls();
    document.querySelector(`#editor-squares [data-square="${next}"]`).focus();
  });

  byId("btn-board-start").addEventListener("click", () => loadFen(new Chess().fen()));
  byId("btn-board-clear").addEventListener("click", () => {
    setPlacement(NO_PIECES);
    rights = new Set();
    positionChanged();
  });
  for (const input of document.querySelectorAll('input[name="turn"]')) input.addEventListener("change", positionChanged);
  for (const box of castleBoxes()) {
    box.addEventListener("change", () => {
      if (box.checked) rights.add(box.value);
      else rights.delete(box.value);
      refreshEditor();
    });
  }
  byId("fen").addEventListener("change", applyFenField);
  byId("btn-explore").addEventListener("click", explorePosition);
  byId("btn-editor-flip").addEventListener("click", flipEditor);
  // a second click would save again, or act on the row that comes up under the mouse
  byId("btn-save").addEventListener("click", (e) => { if (e.detail < 2) savePosition(); });
  byId("saved-list").addEventListener("click", (e) => {
    if (e.detail > 1) return;
    const row = e.target.closest("li"), saved = row && positionsShown.find(({ id }) => id === Number(row.dataset.id));
    if (e.target.closest(".saved-open")) openSaved(saved);
    if (e.target.closest(".saved-delete")) askDelete(saved, e.target.closest(".saved-delete"));
  });
  byId("btn-details").addEventListener("click", (e) => openDetails(e.currentTarget));
  byId("btn-saved").addEventListener("click", (e) => lend(byId("editor-saved"), byId("saved-dialog"), e.currentTarget));
  for (const query of [sideList, fullBar]) {  // what a panel holds is in the page now, or the other way round
    query.addEventListener("change", () => {
      if (heldPage) return;
      byId("details-dialog").close();
      byId("saved-dialog").close();
      byId("delete-dialog").close();
    });
  }
}

function openFreeBoard() {
  editorBoard = createBoard(byId("editor-board"), { orientation, onChange: positionChanged });
  bindEditor();
  let kept = null;
  try { kept = JSON.parse(sessionStorage.getItem("board")); } catch { /* not ours: as if there were none */ }
  if (kept?.blackView) {
    orientation = "black";
    editorBoard.setOrientation(orientation);
  }
  if (typeof kept?.fen !== "string" || !loadFen(kept.fen)) loadFen(new Chess().fen());
  askPositions("positions");
}

document.addEventListener("langchange", () => {
  if (!editorBoard) return;
  nameControls();
  showExploring(byId("btn-explore").getAttribute("aria-busy") === "true");
  showPositions(positionsShown);
});
