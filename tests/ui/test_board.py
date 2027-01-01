"""The board one plays on (js/board.js): moves by mouse and touch, marks at the right place, promotion."""
import math
import re
from collections import Counter

import pytest

from tests.ui import boards
from tests.ui.conftest import CSP, PHONE

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
WHITE_PROMOTES = "1n4k1/P4ppp/8/8/8/8/5PPP/6K1 w - - 0 1"
BLACK_PROMOTES = "6k1/5ppp/8/8/8/8/p4PPP/6K1 b - - 0 1"
EN_PASSANT = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"
CASTLING = "4k3/8/8/8/8/8/8/4K2R w K - 0 1"
TAKES = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
MATES = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"  # with a1-a8
SIDES = (240, 392, 640)
LETTERS = {"king": "k", "queen": "q", "rook": "r", "bishop": "b", "knight": "n", "pawn": "p"}
NAMES = {"queen": "Donna", "knight": "Cavallo", "rook": "Torre", "bishop": "Alfiere"}

PAGE = """<!DOCTYPE html><html lang="it"><meta charset="utf-8"><title>Board</title>
<script src="js/theme.js"></script>
<link rel="stylesheet" href="css/app.css"><link rel="stylesheet" href="css/board.css">
<style>body { padding: 20px; }</style>
<div id="board" class="board"></div><button id="elsewhere">Avanti</button>
<script src="js/theme.js"></script><script defer src="vendor/chess.js"></script><script defer src="js/i18n.js"></script><script defer src="js/lang/it.js"></script><script defer src="js/lang/en.js"></script><script defer src="js/icons.js"></script>
<script type="module" src="js/chessground.js"></script><script defer src="js/board.js"></script></html>"""


class Board:
    def __init__(self, page):
        self.page = page
        self.el = page.locator("#board")
        self.choice = page.locator(".promotion")

    def open(self, fen=START, orientation="white", side=392, **options):
        self.page.evaluate("""([fen, orientation, side, options]) => {
          document.getElementById("board").style.setProperty("--side", side + "px");
          window.played = [];
          window.board = createBoard(document.getElementById("board"), { orientation, onMove: (uci) => played.push(uci) });
          board.show(new Chess(fen), options);
        }""", [fen, orientation, side, {"canMove": True, **options}])
        self.settle()

    def show(self, fen, **options):
        self.page.evaluate("([fen, options]) => board.show(new Chess(fen), options)", [fen, options])

    def call(self, script):
        self.page.evaluate(script)

    def settle(self):
        boards.settle(self.page)

    def side(self):
        return self.page.locator("cg-board").bounding_box()["width"]

    def center(self, square):
        return boards.center(self.page, square, "#board")

    def drag(self, start, end):
        boards.drag(self.page, start, end, "#board")

    def tap(self, square):
        boards.tap(self.page, square, "#board")

    def played(self, *moves):
        self.page.wait_for_timeout(50)  # Chessground tells the move a moment after the drop
        assert self.page.evaluate("played") == list(moves)

    def nothing_played(self):
        self.page.wait_for_timeout(50)
        assert self.page.evaluate("played") == []

    def pieces(self):
        """The FEN placement read from where the pieces are drawn."""
        expect(self.page.locator("piece.anim, piece.fading, piece.dragging")).to_have_count(0)
        self.settle()
        found = boards.pieces(self.page, "#board")
        names = {square: LETTERS[name.split()[1]] for square, name in found.items()}
        letters = {square: names[square].upper() if name.startswith("white") else names[square] for square, name in found.items()}
        rows = ["".join(letters.get(f"{file}{rank}", "1") for file in "abcdefgh") for rank in "87654321"]
        return re.sub("1+", lambda empty: str(len(empty[0])), "/".join(rows))

    def squares(self, name):
        return boards.squares(self.page, name, "#board")


@pytest.fixture
def board(page, base_url):
    page.route(f"{base_url}/board.html", lambda route: route.fulfill(
        body=PAGE, content_type="text/html", headers={"Content-Security-Policy": CSP}))
    page.goto(f"{base_url}/board.html")
    return Board(page)


def placement(fen):
    return fen.split()[0]


# --- the board where a position is composed ---

@pytest.fixture
def composer(board):
    board.open()
    board.page.evaluate("""fen => {
      window.board.destroy();
      window.changes = [];
      window.board = createBoard(document.getElementById("board"), {
        orientation: "white", onChange: () => changes.push(window.board.ground.getFen()) });
      window.board.ground.set({ fen });
    }""", CASTLING)
    board.settle()
    return board


def test_on_a_free_board_the_pieces_go_anywhere(composer):
    changes = ["4k3/8/8/8/8/8/8/6KR", "8/8/8/8/8/8/8/6KR", "8/8/8/8/8/8/8/6R1", "8/8/7R/8/8/8/8/8"]
    composer.drag("e1", "g1")  # two squares, and still no castling
    composer.page.mouse.move(*composer.center("e8"))
    composer.page.mouse.down()
    composer.page.mouse.move(5, 5, steps=5)  # off the board
    composer.page.mouse.up()
    composer.drag("h1", "g1")  # a rook takes its own king
    composer.drag("g1", "h6")
    composer.page.wait_for_timeout(50)
    assert composer.page.evaluate("changes") == changes
    assert composer.pieces() == changes[-1]
    composer.tap("h6")
    composer.tap("a1")  # a tap moves nothing
    composer.page.wait_for_timeout(50)
    assert len(composer.page.evaluate("changes")) == 4
    assert composer.squares("selected") == set()


# --- moves ---

@pytest.mark.parametrize("flipped", [False, True])
def test_a_piece_is_dragged(board, flipped):
    board.open(orientation="black" if flipped else "white")
    board.drag("e2", "e4")
    board.played("e2e4")
    assert board.pieces() == placement(AFTER_E4)


def test_a_piece_is_moved_with_two_taps(board):
    board.open()
    board.tap("g1")
    board.settle()
    assert board.squares("selected") == {"g1"}
    assert board.squares("move-dest") == {"f3", "h3"}
    board.tap("f3")
    board.played("g1f3")


@pytest.mark.parametrize("page", [(*PHONE, True)], indirect=True)
def test_a_piece_is_moved_with_two_touches(board):
    board.open(side=350)
    board.page.touchscreen.tap(*board.center("e2"))
    board.settle()
    assert board.squares("move-dest") == {"e3", "e4"}
    board.page.touchscreen.tap(*board.center("e4"))
    board.played("e2e4")


@pytest.mark.parametrize("page", [(*PHONE, True)], indirect=True)
def test_a_piece_is_dragged_with_a_finger(board):
    board.open(side=350)
    touch = board.page.context.new_cdp_session(board.page)

    def send(kind, *points):
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in points]})

    send("touchStart", board.center("d2"))
    send("touchMove", board.center("d3"))
    send("touchMove", board.center("d4"))
    board.settle()
    send("touchEnd")
    board.played("d2d4")


def test_a_square_with_a_piece_to_take_has_a_ring(board):
    board.open("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    board.tap("e4")
    board.settle()
    assert board.squares("move-dest") == {"e5", "d5"}
    assert board.squares("oc") == {"d5"}


def test_an_illegal_move_goes_back(board):
    board.open()
    board.drag("e2", "e5")
    board.drag("e7", "e5")  # not Black's turn
    board.nothing_played()
    assert board.pieces() == placement(START)


def test_nobody_moves_without_can_move(board):
    board.open(canMove=False)
    board.drag("e2", "e4")
    board.tap("g1")
    board.settle()
    assert board.squares("selected") == set()
    board.nothing_played()
    assert board.pieces() == placement(START)


def test_a_second_move_waits_for_show(board):
    board.open()
    board.drag("e2", "e4")
    board.played("e2e4")
    board.drag("e7", "e5")
    board.drag("d2", "d4")
    board.played("e2e4")


@pytest.mark.parametrize("fen, start, end, after", [
    (EN_PASSANT, "e5", "d6", "4k3/8/3P4/8/8/8/8/4K3"),
    (CASTLING, "e1", "g1", "4k3/8/8/8/8/8/8/5RK1"),
], ids=["en passant", "castling"])
def test_a_special_move_is_drawn_whole(board, fen, start, end, after):
    board.open(fen)
    board.drag(start, end)
    board.played(start + end)
    assert board.pieces() == after


def test_a_refused_move_goes_back_with_show(board):
    board.open()
    board.drag("e2", "e4")
    board.played("e2e4")
    board.show(START, canMove=True, animate=True)
    assert board.pieces() == placement(START)
    board.drag("d2", "d4")
    board.played("e2e4", "d2d4")


def test_the_board_plays_where_it_is_now(board):
    """A line that appears above the board moves it with no scroll and no resize."""
    board.open()
    board.tap("e2")
    board.call("document.body.style.paddingTop = '120px'")
    board.tap("e4")
    board.played("e2e4")


def test_destroy_leaves_an_empty_element(board):
    board.open()
    board.call("board.destroy()")
    board.settle()
    assert board.el.inner_html() == ""
    board.open()
    board.drag("e2", "e4")
    board.played("e2e4")


# --- positions ---

def test_ten_quick_positions_end_on_the_last(board):
    board.open(canMove=False)
    last = board.page.evaluate("""() => {
      const chess = new Chess();
      for (const san of ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5", "d4", "Nf6", "Nf3", "Bg4"]) {
        const { from, to } = chess.move(san);
        board.show(chess, { last: [from, to], animate: true });
      }
      return chess.fen();
    }""")
    assert board.pieces() == placement(last)
    assert (board.squares("last-from"), board.squares("last-to")) == ({"c8"}, {"g4"})


@pytest.mark.parametrize("shown", [AFTER_E4, "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"], ids=["piece gone", "piece there"])
def test_a_position_shown_during_a_drag_cancels_it(board, shown):
    board.open()
    board.page.mouse.move(*board.center("e2"))
    board.page.mouse.down()
    board.page.mouse.move(*board.center("e4"), steps=4)
    board.settle()
    expect(board.page.locator("piece.dragging")).to_have_count(1)
    board.show(shown, canMove=True)
    assert board.pieces() == placement(shown)
    expect(board.page.locator("piece.ghost")).to_be_hidden()
    board.page.mouse.up()
    board.nothing_played()
    assert board.pieces() == placement(shown)


def test_a_position_shown_right_after_the_drop_wins(board):
    errors = []
    board.page.on("pageerror", lambda error: errors.append(error))
    board.open()
    board.call("document.addEventListener('mouseup', () => board.show(new Chess()))")
    board.drag("e2", "e4")
    board.nothing_played()
    assert board.pieces() == placement(START) and errors == []


@pytest.mark.parametrize("animate, motion, moving", [
    (True, "no-preference", True), (False, "no-preference", False), (True, "reduce", False)])
def test_pieces_slide_only_when_asked_and_allowed(board, animate, motion, moving):
    board.page.emulate_media(reduced_motion=motion)
    board.open(canMove=False)
    slides = board.page.evaluate("""async ([fen, animate]) => {
      let slides = false;
      const seen = new MutationObserver(() => { slides ||= !!document.querySelector("piece.anim"); });
      seen.observe(document.querySelector("cg-board"), { subtree: true, childList: true, attributes: true });
      board.show(new Chess(fen), { animate });
      await new Promise((done) => setTimeout(done, 400));
      return slides;
    }""", [AFTER_E4, animate])
    assert slides is moving
    assert board.pieces() == placement(AFTER_E4)


def test_a_still_position_does_not_go_on_with_the_slide_before_it(board):
    board.open("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1", canMove=False)
    slid = board.page.evaluate("""async () => {
      board.show(new Chess("4k3/8/8/8/4R3/8/8/4K3 b - - 0 1"), { animate: true });
      await new Promise((done) => setTimeout(done, 60));
      board.show(new Chess("k7/8/8/8/4R3/8/8/4K3 w - - 0 1"));
      let slid = false;
      const seen = new MutationObserver(() => { slid ||= !!document.querySelector("piece.anim"); });
      await new Promise(requestAnimationFrame);
      await new Promise(requestAnimationFrame);
      seen.observe(document.querySelector("cg-board"), { subtree: true, childList: true, attributes: true });
      slid ||= !!document.querySelector("piece.anim");
      await new Promise((done) => setTimeout(done, 200));
      return slid;
    }""")
    assert not slid


# --- what flies when a piece is taken or a move is great, and the king that falls ---

def move(board, uci, tag=None, **options):
    """Plays a move on the position shown, and tells what flies: {(class, square): how many}."""
    flying = board.page.evaluate("""([uci, tag, options]) => {
      const chess = new Chess(window.position), [from, to] = [uci.slice(0, 2), uci.slice(2, 4)];
      chess.move({ from, to, promotion: uci[4] });
      window.position = chess.fen();
      board.show(chess, { last: [from, to], animate: true, played: true, ...options });
      board.mark({ tag: tag && { square: to, ...tag } });
      return [...document.querySelectorAll(".board-effects i")].map((el) => {
        const [x, y] = [el.style.left, el.style.top].map((at) => parseFloat(at) / 12.5);
        return [el.className, "abcdefgh"[x] + (8 - y)];
      });
    }""", [uci, tag, options])
    return dict(Counter(map(tuple, flying)))


def open_at(board, fen, **options):
    board.open(fen, canMove=False, **options)
    board.page.evaluate("fen => { window.position = fen; }", fen)


def nothing_flies(board):
    expect(board.page.locator(".board-effects i")).to_have_count(0)


@pytest.mark.parametrize("fen, uci, taken", [
    (TAKES, "e4d5", ("shard pawn black", "d5")),
    (EN_PASSANT, "e5d6", ("shard pawn black", "d5")),
    ("1n4k1/P7/8/8/8/8/8/6K1 w - - 0 1", "a7b8q", ("shard knight black", "b8")),
    (TAKES, "e4e5", None), (CASTLING, "e1g1", None),
], ids=["pawn", "en passant", "promotion", "quiet", "castling"])
def test_a_taken_piece_breaks(board, fen, uci, taken):
    open_at(board, fen)
    assert move(board, uci) == ({taken: 10} if taken else {})
    nothing_flies(board)
    assert board.pieces() == placement(board.page.evaluate("position"))


@pytest.mark.parametrize("motion, options", [("reduce", {}), ("no-preference", {"played": False})], ids=["reduced", "not played"])
def test_nothing_flies_unless_a_move_is_played_and_motion_allowed(board, motion, options):
    board.page.emulate_media(reduced_motion=motion)
    open_at(board, TAKES)
    if motion == "reduce":
        assert move(board, "e4d5", {"cls": "great", "effect": "hit"}) == {}
        expect(board.page.locator(".board-tag.pop")).to_have_count(0)
    else:
        assert move(board, "e4d5", **options) == {}


def hopping(board):
    """The squares of the pieces that jump."""
    board.page.evaluate("() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
    return board.page.evaluate("[...document.querySelectorAll('#board piece:not(.fading)')].filter((el) => el.getAnimations().length).map((el) => el.cgKey)")


@pytest.mark.parametrize("uci, effect, flying", [("e4d5", "hit", {"ring": 1}), ("e4e5", "sparks", {"spark": 8})])
def test_a_special_move_has_its_own_effect(board, uci, effect, flying):
    open_at(board, TAKES)
    square = uci[2:]
    assert move(board, uci, {"cls": "brilliant", "effect": effect}) == {(name, square): n for name, n in flying.items()}
    assert hopping(board) == [square]
    colour = board.page.evaluate("""() => { const style = getComputedStyle(document.querySelector(".board-effects i"));
        return style.borderTopWidth === "0px" ? style.backgroundColor : style.borderTopColor; }""")
    assert colour == "rgb(232, 163, 61)"  # amber: the petrol of the tags does not show on the squares
    expect(board.page.locator(".board-tag.pop")).to_have_count(1)
    nothing_flies(board)
    assert hopping(board) == [] and board.pieces() == placement(board.page.evaluate("position"))
    board.call(f"board.mark({{ tag: {{ square: '{square}', cls: 'brilliant' }} }})")  # drawn again, as when the arrow goes
    expect(board.page.locator(".board-tag")).to_have_count(1)
    expect(board.page.locator(".board-tag.pop, .board-effects i")).to_have_count(0)


def test_a_class_that_comes_later_adds_its_effect(board):
    open_at(board, TAKES)
    assert move(board, "e4d5", {"cls": "pending"}) == {("shard pawn black", "d5"): 10}
    nothing_flies(board)
    board.call("board.mark({ tag: { square: 'd5', cls: 'great', effect: 'hit' } })")
    assert board.page.locator(".board-effects i").evaluate_all("list => list.map((el) => el.className)") == ["ring"]


def test_the_next_position_ends_the_effects_of_the_one_before(board):
    open_at(board, "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    move(board, "e4d5", {"cls": "great", "effect": "hit"})
    assert hopping(board) == ["d5"]
    assert move(board, "e8e7") == {}
    assert hopping(board) == []
    move(board, "e1e2", {"cls": "great", "effect": "sparks"})
    board.call("board.setOrientation('black')")
    nothing_flies(board)
    assert hopping(board) == []


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_the_mated_king_falls_and_stays_down(board, motion):
    board.page.emulate_media(reduced_motion=motion)
    open_at(board, MATES)
    assert boards.king(board.page, "black", "#board") == "up" and board.squares("mated") == set()
    before = board.page.evaluate("position")
    move(board, "a1a8")
    assert boards.king(board.page, "black", "#board") == ("falling" if motion == "no-preference" else "lying")
    board.page.wait_for_function("() => !document.querySelector('#board piece.king.black').getAnimations().length")
    after = board.page.evaluate("position")
    for color in ("black", "white"):
        board.call(f"board.setOrientation('{color}')")
        board.settle()
        assert [boards.king(board.page, side, "#board") for side in ("black", "white")] == ["lying", "up"]
        assert board.squares("mated") == {"g8"} and board.pieces() == placement(after)
    board.show(before)
    board.settle()
    assert boards.king(board.page, "black", "#board") == "up" and board.squares("mated") == set()
    board.show(after)  # there with a jump
    board.settle()
    assert boards.king(board.page, "black", "#board") == "lying" and board.squares("mated") == {"g8"}


def test_a_class_that_comes_later_leaves_the_falling_king_alone(board):
    open_at(board, MATES)
    move(board, "a1a8", {"cls": "pending"})
    delays = board.page.evaluate("""async () => {
      const delay = () => document.querySelector("piece.king.black").getAnimations()[0].effect.getTiming().delay;
      const before = delay();
      await new Promise((done) => setTimeout(done, 300));
      board.mark({ tag: { square: "a8", cls: "great", effect: "sparks" } });
      return [before, delay()];
    }""")
    assert delays[0] == delays[1] > 0


@pytest.mark.parametrize("page", [(*PHONE, True)], indirect=True)
def test_a_touch_the_system_cancels_puts_the_piece_back(board):
    board.open(side=350)
    touch = board.page.context.new_cdp_session(board.page)
    for kind, square in (("touchStart", "e2"), ("touchMove", "e3"), ("touchMove", "e4")):
        x, y = board.center(square)
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y}]})
    board.settle()
    expect(board.page.locator("piece.dragging")).to_have_count(1)
    touch.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    assert board.pieces() == placement(START)
    board.nothing_played()


def test_the_board_has_no_empty_strip_at_any_scale(board):
    """And when the window goes to a monitor with another one."""
    board.open(side=395)
    screen = board.page.context.new_cdp_session(board.page)
    for step, scale in enumerate((1.25, 1.5, 1.75, 2.625, 1)):
        screen.send("Emulation.setDeviceMetricsOverride",
                    {"width": 800 + step, "height": 700, "deviceScaleFactor": scale, "mobile": False})
        board.page.wait_for_timeout(200)
        assert board.page.evaluate("devicePixelRatio") == scale
        given, squares = board.el.bounding_box()["width"], board.side()
        assert abs(given - squares) * scale <= .5, scale
        assert squares * scale / 8 == pytest.approx(round(squares * scale / 8), abs=.02)
        assert 395 - squares < 8 / scale + .1
        assert board.pieces() == placement(START)


# --- marks ---

@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("flipped", [False, True])
@pytest.mark.parametrize("arrow", [("g1", "f3"), ("a8", "h1"), ("d8", "d6"), ("h4", "a4")])
def test_the_arrow_joins_its_squares(board, side, flipped, arrow):
    board.open(side=side, orientation="black" if flipped else "white")
    board.page.evaluate("(arrow) => board.mark({ arrow })", arrow)
    ends = board.page.evaluate("""() => {
      const fill = document.querySelector(".board-arrow .fill"), matrix = fill.getScreenCTM();
      const p = [...fill.points].map((point) => point.matrixTransform(matrix));
      return [(p[0].x + p[6].x) / 2, (p[0].y + p[6].y) / 2, p[3].x, p[3].y];
    }""")
    (ax, ay), (bx, by) = (board.center(square) for square in arrow)
    length = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / length, (by - ay) / length
    unit = side / 576  # the drawing is in squares of 72: it starts a little past the centre and stops 4 before the other
    start = (18 if side < 480 else 14) * .6 * unit
    wanted = [ax + ux * start, ay + uy * start, bx - ux * 4 * unit, by - uy * 4 * unit]
    assert ends == pytest.approx(wanted, abs=1)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("flipped", [False, True])
@pytest.mark.parametrize("square", ["e4", "b7", "h4", "a4", "d8", "d1", "h8", "a1"])
def test_the_tag_is_on_the_corner_and_inside(board, side, flipped, square):
    board.open(side=side, orientation="black" if flipped else "white")
    board.page.evaluate("(square) => board.mark({ tag: { square, cls: 'mistake' } })", square)
    tag = board.page.locator(".board-tag .tag").bounding_box()
    edge = board.page.locator("cg-board").bounding_box()
    size = max(18, side * .066)
    assert (tag["width"], tag["height"]) == pytest.approx((size, size), abs=.1)
    x, y = board.center(square)
    reach = size / 2 + 1.5  # its pale ring stays inside too
    corner = (min(x + side / 16, edge["x"] + side - reach), max(y - side / 16, edge["y"] + reach))
    assert (tag["x"] + size / 2, tag["y"] + size / 2) == pytest.approx(corner, abs=1)


@pytest.mark.parametrize("flipped", [False, True])
def test_everything_follows_a_new_size(board, flipped):
    board.open(side=640, orientation="black" if flipped else "white")
    board.call("""board.show(new Chess(), { last: ["e2", "e4"], canMove: true });
      board.mark({ tag: { square: "e4", cls: "best" }, arrow: ["e4", "e5"] });""")
    for side, wanted in ((395, 392), (247.9, 240)):
        board.page.evaluate("(side) => document.getElementById('board').style.setProperty('--side', side + 'px')", side)
        board.settle()
        assert board.side() == wanted
        assert board.pieces() == placement(START)
        lit, tag = (board.page.locator(css).bounding_box() for css in ("square.last-to", ".board-tag .tag"))
        assert (lit["x"] + wanted / 16, lit["y"] + wanted / 16) == pytest.approx(board.center("e4"), abs=1)
        corner = (lit["x"] + lit["width"], lit["y"])
        assert (tag["x"] + tag["width"] / 2, tag["y"] + tag["height"] / 2) == pytest.approx(corner, abs=1)
    points = board.page.locator(".board-arrow .fill").get_attribute("points")
    assert points.startswith("10.799999999999999,-9 ")  # thicker, now that the board is small
    board.drag("e2", "e4")
    board.played("e2e4")


def test_a_board_made_while_hidden_appears_whole(board):
    board.call("document.getElementById('board').hidden = true")
    board.open()
    board.call("board.mark({ tag: { square: 'e4', cls: 'best' } })")
    board.call("document.getElementById('board').hidden = false")
    board.settle()
    assert board.side() == 392
    assert board.pieces() == placement(START)
    assert board.page.locator(".board-tag .tag").bounding_box()["width"] == pytest.approx(392 * .066, abs=.1)


def test_a_mark_left_out_disappears(board):
    board.open()
    board.call("board.mark({ arrow: ['e2', 'e4'], tag: { square: 'e4', cls: 'best' }, hint: 'g1' })")
    board.settle()
    assert board.squares("hint") == {"g1"}
    expect(board.page.locator(".board-arrow")).to_have_count(1)
    board.call("board.mark({ hint: 'b1' })")
    board.settle()
    assert board.squares("hint") == {"b1"}
    expect(board.page.locator(".board-arrow, .board-tag")).to_have_count(0)
    board.call("board.mark({})")
    board.settle()
    assert board.squares("hint") == set()


def test_the_marks_do_not_take_the_mouse(board):
    board.open()
    board.call("board.mark({ arrow: ['e2', 'e4'], tag: { square: 'd1', cls: 'best' }, hint: 'e2' })")
    board.drag("e2", "e4")
    board.played("e2e4")


@pytest.mark.parametrize("flipped", [False, True])
def test_the_coordinates_are_on_their_squares_and_readable(board, flipped):
    board.open(orientation="black" if flipped else "white", last=["a1", "h8"])
    coords = board.page.evaluate("""() => [...document.querySelectorAll("coord")].map((el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      const r = range.getBoundingClientRect();
      return [el.textContent, r.x + r.width / 2, r.y + r.height / 2, getComputedStyle(el).color];
    })""")
    assert len(coords) == 16
    for text, x, y, color in coords:
        square = ("h" if flipped else "a") + text if text.isdigit() else text + ("8" if flipped else "1")
        cx, cy = board.center(square)
        assert abs(x - cx) < 392 / 16 and abs(y - cy) < 392 / 16, (text, square)
        light = (ord(square[0]) - 97 + int(square[1])) % 2 == 0
        ink = light or square in ("a1", "h8")
        assert color == ("rgb(20, 38, 43)" if ink else "rgb(0, 0, 0)"), square


# --- promotion ---

def options(board):
    return [button.get_attribute("aria-label") for button in board.choice.locator("button").all()]


@pytest.mark.parametrize("fen, start, end, flipped", [
    (WHITE_PROMOTES, "a7", "a8", False), (WHITE_PROMOTES, "a7", "a8", True),
    (BLACK_PROMOTES, "a2", "a1", False), (BLACK_PROMOTES, "a2", "a1", True),
], ids=["white", "white turned", "black", "black turned"])
def test_the_four_pieces_start_at_the_arrival_square(board, fen, start, end, flipped):
    board.open(fen, orientation="black" if flipped else "white")
    board.drag(start, end)
    expect(board.choice).to_have_attribute("data-overlay", "")
    assert options(board) == ["Donna", "Cavallo", "Torre", "Alfiere"]
    inwards = -1 if end[1] == "8" else 1
    for i, button in enumerate(board.choice.locator("button").all()):
        box = button.bounding_box()
        square = f"{end[0]}{int(end[1]) + inwards * i}"
        assert (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2) == pytest.approx(board.center(square), abs=1)
    board.nothing_played()
    board.choice.get_by_role("button", name="Cavallo").click()
    board.played(f"{start}{end}n")
    expect(board.choice).to_have_count(0)
    assert ("N" if fen is WHITE_PROMOTES else "n") in board.pieces()


def test_a_capture_promotes_with_two_taps(board):
    board.open(WHITE_PROMOTES)
    board.tap("a7")
    board.page.mouse.move(*board.center("b8"))
    board.page.mouse.down()
    expect(board.choice).to_be_visible()  # the pieces open under the finger that is still down
    board.page.mouse.up()
    board.nothing_played()
    expect(board.choice).to_be_visible()
    board.tap("b8")
    board.played("a7b8q")
    assert board.pieces() == "1Q4k1/5ppp/8/8/8/8/5PPP/6K1"


@pytest.mark.parametrize("page", [(*PHONE, True)], indirect=True)
def test_a_promotion_by_touch(board):
    board.open(WHITE_PROMOTES, side=350)
    for square in ("a7", "a8"):
        board.page.touchscreen.tap(*board.center(square))
    expect(board.choice).to_be_visible()
    board.nothing_played()
    board.page.touchscreen.tap(*board.center("a6"))
    board.played("a7a8r")


CANCELS = {
    "tap on the board": lambda board: board.tap("e4"),
    "tap on the pawn": lambda board: board.tap("h2"),
    "tap elsewhere": lambda board: board.page.locator("#elsewhere").click(),
    "Escape": lambda board: board.page.keyboard.press("Escape"),
    "turned": lambda board: board.call("board.setOrientation('black')"),
    "shown again": lambda board: board.show(WHITE_PROMOTES, canMove=True),
}


@pytest.mark.parametrize("cancel", CANCELS.values(), ids=CANCELS.keys())
def test_the_choice_closes_without_playing(board, cancel):
    board.open(WHITE_PROMOTES)
    board.drag("a7", "b8")
    expect(board.choice).to_be_visible()
    cancel(board)
    expect(board.choice).to_have_count(0)
    board.nothing_played()
    assert board.pieces() == placement(WHITE_PROMOTES)
    assert not board.squares("selected")
    board.drag("a7", "a8")  # and the pawn can try again
    expect(board.choice).to_be_visible()


def test_the_choice_goes_with_the_board(board):
    board.open(WHITE_PROMOTES)
    board.drag("a7", "a8")
    expect(board.choice).to_be_visible()
    board.call("board.destroy()")
    board.page.keyboard.press("Enter")
    board.page.keyboard.press("Escape")
    board.nothing_played()
    assert board.el.inner_html() == ""


@pytest.mark.parametrize("key", ["Enter", "Escape"])
def test_the_focus_goes_back_where_it_was(board, key):
    board.open(WHITE_PROMOTES)
    board.page.focus("#elsewhere")
    board.drag("a7", "a8")
    expect(board.choice.get_by_role("button", name="Donna")).to_be_focused()
    board.page.keyboard.press(key)
    expect(board.choice).to_have_count(0)
    expect(board.page.locator("#elsewhere")).to_be_focused()


def test_nothing_else_moves_while_choosing(board):
    board.open(WHITE_PROMOTES)
    board.drag("a7", "a8")
    expect(board.choice).to_be_visible()
    board.drag("g1", "f1")
    board.nothing_played()


@pytest.mark.parametrize("fen, start, end, down", [
    (WHITE_PROMOTES, "a7", "a8", ("knight", "bishop")), (BLACK_PROMOTES, "a2", "a1", ("bishop", "knight"))])
def test_the_keyboard_chooses(board, fen, start, end, down):
    """The arrows follow the eye, and the page, which uses them too, does not hear them."""
    board.open(fen)
    board.call("window.heard = []; document.addEventListener('keydown', (e) => heard.push(e.key))")
    board.drag(start, end)
    button = lambda name: board.choice.get_by_role("button", name=NAMES[name])
    expect(button("queen")).to_be_focused()
    board.page.keyboard.press("ArrowDown")
    expect(button(down[0])).to_be_focused()
    board.page.keyboard.press("ArrowUp")
    board.page.keyboard.press("ArrowUp")
    expect(button(down[1])).to_be_focused()
    assert board.page.evaluate("heard") == []
    board.page.keyboard.press("Enter")
    board.played(start + end + {"knight": "n", "bishop": "b"}[down[1]])
    board.page.keyboard.press("ArrowLeft")
    assert board.page.evaluate("heard")[-1] == "ArrowLeft"  # closed, it gives the keys back
