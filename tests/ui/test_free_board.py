"""The free board of app/ui/: composing a position, saving it and exploring it, on the fake core."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests.ui import boards
from tests.ui.conftest import DESKTOP, HOLD, LANGS, PHONE, SIDEWAYS, WINDOWS, choose_lang, close_menu, go_to
from tests.ui.layout import check
from tests.ui.test_contrast import READ, ratio
from tests.ui.test_list_page import asked
from tests.ui.test_moves import BOARD, arrows, on, play, seen, tagged, tried
from tests.ui.test_review_page import SETTINGS, explored, fail, held, reject, resolve

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
EMPTY = "8/8/8/8/8/8/8/8 w - - 0 1"
ENDGAME = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
NOBODY = {"white": None, "black": None}
INVALID = "Questa posizione non si può giocare"
SHORT = "Posizione non valida"
NOON = int(datetime(2026, 12, 24, 12, tzinfo=timezone.utc).timestamp())


def explore(**classes):
    """`explore` as the core answers it: the position alone, or the class given for the last move."""
    def answer(args):
        if not args["moves"]:
            return {"eval_white_cp": 80, "wp_white": 0.57, "best_move_uci": "e2e4", "best_move_san": "e4",
                    "depth": args["depth"], "played": None}
        return explored(classes.get(args["moves"][-1], "good"), depth=args["depth"])
    return answer


def library(fake, saved=()):
    """The three commands of the saved positions, on a list in memory."""
    rows = list(saved)

    def save(args):
        rows.insert(0, {"id": len(rows) + 1, "name": args["name"], "fen": args["fen"],
                        "black_view": args["blackView"], "created_at": NOON})
        return rows

    def delete(args):
        rows[:] = [row for row in rows if row["id"] != args["id"]]
        return rows

    fake.answers.update(positions=lambda args: rows, save_position=save, delete_position=delete)


def open_board(page, base_url, fake):
    """Opens review.html as the button of the list does. `fake.answers` set before the call win."""
    page.add_init_script("""sessionStorage.review = '{"board": true}';""")
    if "positions" not in fake.answers:
        library(fake)
    fake.answers.setdefault("settings", SETTINGS)
    fake.answers.setdefault("explore", explore())
    page.goto(f"{base_url}/review.html")
    expect(page.locator("#editor")).to_be_visible()


EDITOR = "#editor-board"
WIDE = pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])


def asked_first(page):
    """The panel that asks before a position is deleted."""
    return page.get_by_role("dialog", name="Eliminare la posizione?")


def square(name):
    """The button of a square: the keyboard and the screen reader use it, the pointer goes through."""
    return f'#editor-squares [data-square="{name}"]'


def tap(page, name):
    boards.tap(page, name, EDITOR)
    page.wait_for_timeout(20)  # the piece goes down a moment after the tap


def tray(piece):
    return f'#editor [data-tool="{piece}"]'


def middle(page, selector):
    box = page.locator(selector).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def carry(page, start, end):
    """Drags with the mouse between two points."""
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=5)
    page.mouse.up()
    boards.settle(page)


def from_tray(page, piece, name):
    carry(page, middle(page, tray(piece)), boards.center(page, name, EDITOR))


def between(page, start, end):
    carry(page, boards.center(page, start, EDITOR), boards.center(page, end, EDITOR))


def off_the_board(page, name):
    carry(page, boards.center(page, name, EDITOR), middle(page, "#bar"))


def finger(page, start, end, last="touchEnd"):
    """A finger from one point to another, as the browser gets it: it scrolls what may scroll."""
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": start[0], "y": start[1]}]})
    for step in range(1, 11):
        point = {key: start[i] + (end[i] - start[i]) * step / 10 for i, key in enumerate("xy")}
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [point]})
        page.wait_for_timeout(20)
    cdp.send("Input.dispatchTouchEvent", {"type": last, "touchPoints": []})
    boards.settle(page)


def there(page, name):
    """The piece drawn on a square of the board one composes on."""
    boards.settle(page)
    return boards.pieces(page, EDITOR).get(name)


def flip(page):
    page.locator("#btn-bar-flip:visible, #btn-editor-flip:visible").click()


def fen(page):
    return page.locator("#fen")


def paste(page, text):
    panel = not fen(page).is_visible()
    if panel:
        page.click("#btn-details")
    page.fill("#fen", text)
    page.press("#fen", "Enter")
    if panel:
        close_menu(page)


def choose(page, text):
    """Who moves."""
    page.locator(".editor-turn").get_by_text(text, exact=True).click()


def boxes(page):
    """{"K": (enabled, checked), ...} of the four castling rights."""
    return {key: (box.is_enabled(), box.is_checked())
            for key in "KQkq" for box in [page.locator(f'#castling input[value="{key}"]')]}


def saved_names(page):
    return page.locator("#saved-list .saved-name b").all_text_contents()


# ---------- composing ----------

@WIDE
def test_compose_by_dragging(page, base_url, fake):
    open_board(page, base_url, fake)
    expect(fen(page)).to_have_value(START)
    page.click("#btn-board-clear")
    expect(fen(page)).to_have_value(EMPTY)
    from_tray(page, "white king", "e1")
    from_tray(page, "black king", "e8")
    from_tray(page, "white pawn", "e2")
    expect(fen(page)).to_have_value(ENDGAME)
    between(page, "e2", "e3")
    expect(fen(page)).to_have_value("4k3/8/8/8/8/4P3/8/4K3 w - - 0 1")
    off_the_board(page, "e3")
    expect(fen(page)).to_have_value("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    from_tray(page, "white pawn", "e3")
    choose(page, "Nero")
    composed = "4k3/8/8/8/8/4P3/8/4K3 b - - 0 1"
    expect(fen(page)).to_have_value(composed)
    page.click("#btn-explore")
    expect(page.locator("#moves")).to_be_visible()
    expect(page.locator("#editor")).to_be_hidden()
    assert asked(fake, "explore") == [{"startFen": composed, "moves": [], "ratings": NOBODY, "depth": 15}]


@WIDE
def test_compose_by_tapping(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-board-clear")
    tap(page, "a1")  # nothing chosen yet
    expect(fen(page)).to_have_value(EMPTY)
    page.click(tray("white pawn"))
    expect(page.locator(tray("white pawn"))).to_have_attribute("aria-pressed", "true")
    for name in ("e2", "e3", "d4"):
        tap(page, name)
    expect(fen(page)).to_have_value("8/8/8/8/3P4/4P3/4P3/8 w - - 0 1")
    tap(page, "e3")  # a second tap on the same piece frees the square
    expect(fen(page)).to_have_value("8/8/8/8/3P4/8/4P3/8 w - - 0 1")
    page.click(tray("black knight"))
    expect(page.locator(tray("white pawn"))).to_have_attribute("aria-pressed", "false")
    tap(page, "e2")  # another piece takes the square
    expect(fen(page)).to_have_value("8/8/8/8/3P4/8/4n3/8 w - - 0 1")
    eraser = page.get_by_role("button", name="Gomma")
    eraser.click()
    expect(eraser).to_have_attribute("aria-pressed", "true")
    for name in ("d4", "h8"):
        tap(page, name)
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/8 w - - 0 1")
    page.click("#btn-board-start")
    expect(fen(page)).to_have_value(START)


@WIDE
def test_compose_with_the_keyboard(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-board-clear")
    page.locator(tray("white king")).focus()
    page.keyboard.press("Enter")
    page.locator(square("e1")).focus()  # the one square in the tab order
    assert page.locator('#editor-squares [tabindex="0"]').count() == 1
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowRight")
    page.keyboard.press(" ")
    expect(fen(page)).to_have_value("8/8/8/8/8/8/5K2/4K3 w - - 0 1")
    expect(page.locator(square("f2"))).to_be_focused()
    expect(page.locator(square("f2"))).to_have_attribute("aria-label", "f2, il re, bianco")
    flip(page)
    page.locator(square("f2")).focus()
    page.keyboard.press("ArrowUp")  # up on the screen is down the ranks
    expect(page.locator(square("f1"))).to_be_focused()


@WIDE
def test_the_colour_of_a_piece_is_not_the_one_of_the_summary(page, base_url, fake):
    open_board(page, base_url, fake)
    # Spanish and French have a plural there: "Blancas", "Blancs"
    page.evaluate("TRANSLATIONS.it['summary.white'] = 'Bianchi'; nameControls()")
    expect(page.locator(tray("white king"))).to_have_attribute("aria-label", "il re, bianco")


@WIDE
def test_paste_a_fen(page, base_url, fake):
    open_board(page, base_url, fake)
    pasted = "r3k2r/8/8/8/8/8/8/R3K2R b Kq - 3 40"
    paste(page, pasted)
    expect(fen(page)).to_have_value(pasted)
    assert there(page, "a8") == "black rook"
    expect(page.get_by_role("radio", name="Nero")).to_be_checked()
    assert boxes(page) == {"K": (True, True), "Q": (True, False), "k": (True, False), "q": (True, True)}
    paste(page, "4k3/8/8/8/8/8/8/4K3")  # the placement alone
    expect(fen(page)).to_have_value("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    paste(page, "4k3/8/8/3Pp3/8/8/8/4K3 w - e6 0 2")
    page.click(tray("white knight"))
    page.click("#btn-explore")
    expect(page.locator("#moves")).to_be_visible()
    assert asked(fake, "explore")[0]["startFen"] == "4k3/8/8/3Pp3/8/8/8/4K3 w - e6 0 2"
    page.click("#btn-next")
    tap(page, "a1")  # another position: en passant and the counters are gone
    expect(fen(page)).to_have_value("4k3/8/8/3Pp3/8/8/8/N3K3 w - - 0 1")


@WIDE
def test_a_bad_fen_or_position_stays_on_the_editor(page, base_url, fake):
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    fake.answers["save_position"] = fail("error.invalid_position", detail="x")
    fake.answers["positions"] = []
    open_board(page, base_url, fake)
    status, saved = page.locator("#editor-status"), page.locator("#saved-status")
    for bad in ("not a position", "8/8/8 w - - 0 1", START + " again", '<img src="x"> w - - 0 1'):
        paste(page, bad)
        expect(status).to_have_text(SHORT)
        assert there(page, "e1") == "white king"
        expect(fen(page)).to_have_value(bad)
        page.click("#btn-explore")  # the field says something else than the board
        expect(status).to_contain_text(INVALID)
        page.click("#btn-save")
        expect(saved).to_contain_text(INVALID)
    assert not asked(fake, "explore") and not asked(fake, "save_position")
    paste(page, START)  # what the board shows: nothing is wrong any more
    expect(status).to_have_text("")
    paste(page, "bad")
    expect(status).to_have_text(SHORT)

    paste(page, "8/8/8/8/8/8/8/4K3 w - - 0 1")  # one king: the board shows it, the core refuses it
    boards.settle(page)
    assert boards.pieces(page, EDITOR) == {"e1": "white king"}
    expect(status).to_have_text(SHORT)
    page.click("#btn-explore")
    expect(status).to_contain_text(INVALID)
    page.click("#btn-save")
    expect(saved).to_contain_text(INVALID)
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#moves")).to_be_hidden()


@pytest.mark.parametrize("lang, sentence", [
    ("it", "Questa posizione non si può giocare: controlla i re, i pedoni, chi muove e che non ci siano troppi pezzi."),
    ("en", "This position cannot be played: check the kings, the pawns, the side to move "
           "and that there are not too many pieces."),
])
def test_a_refused_position_names_what_to_check(page, base_url, fake, lang, sentence):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    expect(page.locator("#editor-status")).to_have_text(sentence)


def test_a_position_that_cannot_be_played_says_so_at_once(page, base_url, fake):
    open_board(page, base_url, fake)
    for position, valid in [
        (START, True), (EMPTY, False), ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", True),
        ("4k3/8/8/8/8/8/8/3KK3 w - - 0 1", False), ("4k2P/8/8/8/8/8/8/4K3 w - - 0 1", False),
        ("4k3/8/8/8/8/8/8/p3K3 w - - 0 1", False), ("4k3/8/8/8/8/8/8/4KR2 w - - 0 1", True),
        ("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1", False),  # Black is in check and White moves
        ("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1", True),
    ]:
        paste(page, position)
        expect(page.locator("#editor-status")).to_have_text("" if valid else SHORT)
        expect(fen(page)).to_have_value(position)


@pytest.mark.parametrize("page", [PHONE, (320, 402), (1000, 420)], indirect=True, ids=lambda size: "x".join(map(str, size)))
def test_a_small_window_opens_the_panel_with_the_reason(page, base_url, fake):
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    expect(page.locator("#details-dialog #editor-status")).to_contain_text(INVALID)
    expect(page.locator("#details-dialog #btn-board-clear")).to_have_count(1 if page.viewport_size["width"] == 320 else 0)
    if page.viewport_size["width"] == 320:  # what the page has no room for
        page.locator("#details-dialog").get_by_text("Nero", exact=True).first.click()
        expect(fen(page)).to_have_value(START.replace(" w ", " b "))
        page.click("#details-dialog #btn-board-clear")
    page.evaluate("fakeBackButton()")
    expect(page.locator("#details-dialog")).to_be_hidden()
    expect(page.locator("#btn-explore")).to_be_focused()
    page.wait_for_function("""() => [...document.querySelectorAll('.editor-setup > *, .editor-tools > *')]
        .map((el) => el.id || el.className).join() === 'title,editor-turn,editor-details,editor-reset,btn-details'""")


@WIDE
def test_a_command_that_works_takes_the_old_error_away(page, base_url, fake):
    fake.answers["positions"] = fail("error.storage", detail="boom")
    fake.answers["save_position"] = []
    open_board(page, base_url, fake)
    status = page.locator("#saved-status")
    expect(status).to_contain_text("boom")
    page.click("#btn-save")
    expect(status).to_have_text("")


@WIDE
def test_an_old_answer_of_a_save_stays_off_a_newer_position(page, base_url, fake):
    fake.answers["positions"] = []
    fake.answers["save_position"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-save")
    held(page, "save_position")
    page.click("#btn-board-clear")
    reject(page, "save_position", "error.storage", detail="boom")
    page.wait_for_timeout(100)
    expect(page.locator("#saved-status")).to_have_text("")


@WIDE
@pytest.mark.parametrize("kept", ["{", "{}", '{"fen": 5, "blackView": true}', "5"])
def test_a_kept_position_that_cannot_be_read_gives_the_start(page, base_url, fake, kept):
    page.add_init_script(f"sessionStorage.setItem('board', {json.dumps(kept)})")
    library(fake, [{"id": 7, "name": "alpha", "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    open_board(page, base_url, fake)
    expect(fen(page)).to_have_value(START)
    assert there(page, "d1") == "white queen"
    expect(page.locator("#saved-list li")).to_have_count(1)


def test_a_fen_with_move_number_0_counts_as_1(page, base_url, fake):
    open_board(page, base_url, fake)
    paste(page, ENDGAME[:-1] + "0")
    expect(fen(page)).to_have_value(ENDGAME)
    expect(page.locator("#editor-status")).to_have_text("")


def test_a_drag_back_to_its_square_is_not_a_tap(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click(tray("white queen"))
    home, away = (boards.center(page, name, EDITOR) for name in ("e2", "e4"))
    page.mouse.move(*home)
    page.mouse.down()
    page.mouse.move(*away, steps=5)
    page.mouse.move(*home, steps=5)
    page.mouse.up()
    page.wait_for_timeout(100)
    expect(fen(page)).to_have_value(START)


@pytest.mark.parametrize("page", [(*PHONE, "touch")], indirect=True, ids=["390x844"])
def test_a_cancelled_touch_drops_no_piece(page, base_url, fake):
    open_board(page, base_url, fake)
    for start in (middle(page, tray("white queen")), boards.center(page, "d1", EDITOR)):
        finger(page, start, boards.center(page, "e5", EDITOR), last="touchCancel")
        assert (there(page, "d1"), there(page, "e5")) == ("white queen", None)
        page.touchscreen.tap(*middle(page, "#btn-details"))
        expect(fen(page)).to_have_value(START)
        page.keyboard.press("Escape")


def test_the_explorer_keeps_its_one_board(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    page.locator(f"{BOARD} cg-board").evaluate("el => { el.dataset.kept = 'yes'; }")
    for _ in range(2):
        page.click("#btn-next")
        page.click("#btn-explore")
    expect(page.locator(f"{BOARD} cg-board")).to_have_attribute("data-kept", "yes")
    play(page, "e2", "e4")
    assert tagged(page) == ("e4", "good")


def test_a_late_check_does_not_open_the_explorer(page, base_url, fake):
    fake.answers["explore"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    held(page, "explore")
    expect(page.locator("#btn-explore")).to_have_attribute("aria-busy", "true")
    page.click("#btn-board-clear")
    expect(page.locator("#btn-explore")).to_have_text("Esplora")
    resolve(page, "explore", explore()({"moves": [], "depth": 15}))
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#moves")).to_be_hidden()
    expect(page.locator("#editor-status")).to_have_text(SHORT)  # of the empty board


@pytest.mark.parametrize("opener, dialog", [("#btn-saved", "#saved-dialog"), ("#btn-details", "#details-dialog")])
def test_the_explorer_closes_the_panel_opened_meanwhile(page, base_url, fake, opener, dialog):
    library(fake, [{"id": 7, "name": "alpha", "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    fake.answers["explore"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    held(page, "explore")
    page.click(opener)
    resolve(page, "explore", explore()({"moves": [], "depth": 15}))
    expect(page.locator("#moves")).to_be_visible()
    expect(page.locator(dialog)).to_be_hidden()
    expect(page.locator("#btn-prev")).to_be_focused()
    page.wait_for_timeout(50)  # a panel gives back what it holds a moment after it closes
    page.set_viewport_size({"width": 1440, "height": 900})
    expect(page.locator("#moves #saved-list li")).to_be_visible()
    page.click("#btn-next")
    expect(page.locator("#editor #saved-list li")).to_be_visible()
    expect(page.locator("#editor #fen")).to_have_value(START)


@WIDE
@pytest.mark.parametrize("start", ["board", "tray", "pressed on the tray"])
def test_the_explorer_opens_while_a_piece_is_held(page, base_url, fake, start):
    fake.answers["explore"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    held(page, "explore")
    page.mouse.move(*(boards.center(page, "d1", EDITOR) if start == "board" else middle(page, tray("white queen"))))
    page.mouse.down()
    if start != "pressed on the tray":
        page.mouse.move(*boards.center(page, "d4", EDITOR), steps=5)
    resolve(page, "explore", explore()({"moves": [], "depth": 15}))
    expect(page.locator("#moves")).to_be_visible()
    page.evaluate("() => { dragged = 0; editorBoard.ground.dragNewPiece = () => { dragged++; }; }")
    page.mouse.move(*boards.center(page, "d5", BOARD), steps=5)
    page.mouse.up()
    boards.settle(page)
    assert page.evaluate("[composed, JSON.parse(sessionStorage.board).fen, dragged]") == [START, START, 0]
    page.click("#btn-next")
    assert (there(page, "d1"), there(page, "d4"), there(page, "d5")) == ("white queen", None, None)


@WIDE
def test_castling_follows_king_and_rooks(page, base_url, fake):
    open_board(page, base_url, fake)
    every, none = (True, True), (False, False)
    assert boxes(page) == dict.fromkeys("KQkq", every)
    off_the_board(page, "e1")
    assert boxes(page) == {"K": none, "Q": none, "k": every, "q": every}
    expect(fen(page)).to_have_value(re.compile(" w kq "))
    from_tray(page, "white king", "e1")  # home again: the rights come back
    assert boxes(page) == dict.fromkeys("KQkq", every)
    between(page, "h8", "h6")
    assert boxes(page)["k"] == none
    page.locator('#castling input[value="Q"]').uncheck()
    expect(fen(page)).to_have_value(re.compile(" w Kq "))

    page.click("#btn-board-clear")
    assert boxes(page) == dict.fromkeys("KQkq", none)
    from_tray(page, "white king", "e1")
    from_tray(page, "white rook", "h1")
    assert boxes(page)["K"] == (True, False)  # composed, so not granted until asked
    page.get_by_label("Bianco O-O", exact=True).check()
    expect(fen(page)).to_have_value("8/8/8/8/8/8/8/4K2R w K - 0 1")


@WIDE
def test_black_view_and_black_to_move_reach_the_explorer(page, base_url, fake):
    open_board(page, base_url, fake)
    assert not boards.turned(page, EDITOR)
    flip(page)
    choose(page, "Nero")
    assert boards.turned(page, EDITOR)
    composed = START.replace(" w ", " b ")
    page.click("#btn-explore")
    expect(page.locator("#moves")).to_be_visible()
    assert asked(fake, "explore")[0]["startFen"] == composed
    assert boards.turned(page, BOARD)
    assert seen(page, "#coach-title") == "Tocca al Nero"

    page.click("#btn-next")
    expect(page.get_by_role("radio", name="Nero")).to_be_checked()
    assert boards.turned(page, EDITOR)
    page.click("#btn-save")
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert asked(fake, "save_position") == [{"name": "", "fen": composed, "blackView": True}]

    flip(page)
    choose(page, "Bianco")
    page.get_by_role("button", name="24 dic", exact=True).click()
    expect(fen(page)).to_have_value(composed)
    assert boards.turned(page, EDITOR)
    page.reload()  # the composition as it was
    expect(fen(page)).to_have_value(composed)
    assert boards.turned(page, EDITOR)
    page.click("#btn-explore")
    page.click("#btn-flip")  # one view for the two screens
    page.click("#btn-next")
    assert not boards.turned(page, EDITOR)


@WIDE
def test_save_open_and_delete_a_position(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)"> $& {name}'
    library(fake, [{"id": 7, "name": evil, "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    open_board(page, base_url, fake)
    expect(page.get_by_role("heading", name="Posizioni salvate")).to_be_visible()
    assert saved_names(page) == [evil]
    drawn = page.evaluate("[...document.querySelectorAll('#saved-list piece')].map((el) => [el.className, el.style.left, el.style.top])")
    assert drawn == [["black king", "50%", "0%"], ["white pawn", "50%", "75%"], ["white king", "50%", "87.5%"]]
    page.click("#saved-list .saved-open")
    expect(fen(page)).to_have_value(ENDGAME)
    assert page.locator('img[src="x"]').count() == 0

    page.get_by_label("Nome (facoltativo)").fill("  finale alpha ")
    page.click("#btn-board-start")
    page.click("#btn-save")
    expect(page.locator("#saved-list li")).to_have_count(2)
    expect(page.locator("#position-name")).to_have_value("")
    assert asked(fake, "save_position") == [{"name": "finale alpha", "fen": START, "blackView": False}]

    page.get_by_role("button", name=f"Elimina {evil}", exact=True).press("Enter")  # the last of the two
    expect(asked_first(page).locator("b")).to_have_text(evil)
    expect(page.get_by_role("button", name="Annulla")).to_be_focused()
    page.keyboard.press("Enter")
    expect(asked_first(page)).to_be_hidden()
    expect(page.get_by_role("button", name=f"Elimina {evil}", exact=True)).to_be_focused()
    assert asked(fake, "delete_position") == []
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Elimina", exact=True).press("Enter")
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert asked(fake, "delete_position") == [{"id": 7}]
    expect(page.get_by_role("button", name="finale alpha 24 dic", exact=True)).to_be_focused()
    page.get_by_role("button", name="Elimina finale alpha", exact=True).press("Enter")
    page.get_by_role("button", name="Elimina", exact=True).press("Enter")
    expect(page.locator("#saved-list li")).to_have_count(0)
    expect(page.locator("#btn-save")).to_be_focused()


@WIDE
def test_a_double_click_saves_or_deletes_one_position(page, base_url, fake):
    library(fake, [{"id": i, "name": name, "fen": START, "black_view": False, "created_at": NOON}
                   for i, name in enumerate(["alpha", "beta", "gamma"])])
    open_board(page, base_url, fake)
    page.locator(".saved-delete").first.dblclick()  # the second click falls outside the panel, and leaves it open
    page.get_by_role("button", name="Elimina", exact=True).dblclick()  # and here on the list
    expect(page.locator("#saved-list li")).to_have_count(2)
    expect(asked_first(page)).to_be_hidden()
    expect(fen(page)).to_have_value(START)
    page.dblclick("#btn-save")
    expect(page.locator("#saved-list li")).to_have_count(3)
    assert (len(asked(fake, "delete_position")), len(asked(fake, "save_position"))) == (1, 1)


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_the_saved_positions_from_a_phone_and_while_exploring(page, base_url, fake):
    library(fake, [{"id": 7, "name": "finale alpha", "fen": ENDGAME, "black_view": True, "created_at": NOON}])
    open_board(page, base_url, fake)
    if page.viewport_size == {"width": 390, "height": 844}:
        page.click("#btn-saved")
        expect(page.locator("#saved-dialog #position-name")).to_be_visible()
        page.fill("#position-name", "inizio")
        page.click("#btn-save")
        assert saved_names(page) == ["inizio", "finale alpha"]
        page.get_by_role("button", name="Elimina inizio").click()
        page.get_by_role("button", name="Elimina", exact=True).dispatch_event("click", {"detail": 2})
        assert asked(fake, "delete_position") == []  # the second tap of a double tap on the ✕
        page.evaluate("fakeBackButton()")
        expect(asked_first(page)).to_be_hidden()
        expect(page.locator("#saved-dialog")).to_be_visible()  # one panel at a time
        page.click("#saved-list li:last-child .saved-open")
        expect(page.locator("#saved-dialog")).to_be_hidden()  # to show the board
    else:
        page.click("#btn-explore")
        expect(page.locator("#moves #saved-list")).to_be_visible()
        page.click("#saved-list .saved-open")
        expect(page.locator("#editor #saved-list")).to_be_visible()
    expect(fen(page)).to_have_value(ENDGAME)
    assert boards.turned(page, EDITOR)


@WIDE
def test_saving_while_exploring_keeps_the_position_on_the_board(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    for start, end in [("e2", "e4"), ("a7", "a6"), ("e1", "e2"), ("d7", "d5"), ("e4", "e5"), ("f7", "f5")]:
        play(page, start, end)
    page.click("#btn-save")
    after = "rnbqkbnr/1pp1p1pp/p7/3pPp2/8/8/PPPPKPPP/RNBQ1BNR w kq f6 0 4"
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert asked(fake, "save_position") == [{"name": "", "fen": after, "blackView": False}]
    assert len(tried(page)) == 6  # still exploring
    page.click("#saved-list .saved-open")
    expect(page.locator("#editor")).to_be_visible()
    expect(fen(page)).to_have_value(after)


# ---------- explorer ----------

def test_explored_moves_get_tags_from_a_free_position(page, base_url, fake):
    fake.answers["explore"] = explore(e2e4="great", e8d7="blunder")
    open_board(page, base_url, fake)
    paste(page, ENDGAME)
    page.click("#btn-explore")
    expect(page.locator("#btn-prev")).to_be_focused()
    expect(page.locator("#bar-title")).to_have_text("Scacchiera libera")
    assert (seen(page, "#coach-title"), seen(page, "#coach-note")) == ("Tocca al Bianco", "Il motore giocherebbe e4")
    expect(arrows(page)).to_have_count(1)  # the best move of the position itself
    expect(page.locator("#eval")).to_have_text("+0,8")  # the position's own evaluation
    expect(page.locator("#btn-next")).to_have_text("Modifica posizione")
    for hidden in (".moves-head", "#moves-panel", "#btn-play", "#btn-list", "#btn-all", ".who-clock", ".who-accuracy"):
        expect(page.locator(f"#moves {hidden}:visible")).to_have_count(0)

    fixed = page.locator(BOARD).bounding_box()
    play(page, "e2", "e4", "drag")
    assert tagged(page) == ("e4", "great")
    assert page.locator(BOARD).bounding_box() == fixed
    assert seen(page, "#coach-title") == "1. e4 è ottima"
    assert asked(fake, "explore")[-1] == {"startFen": ENDGAME, "moves": ["e2e4"], "ratings": NOBODY, "depth": 15}
    expect(arrows(page)).to_have_count(1)
    play(page, "e8", "d7")
    assert tagged(page) == ("d7", "blunder")
    page.keyboard.press("ArrowRight")  # no game to go on with: the tried moves stay
    assert len(tried(page)) == 2
    page.keyboard.press("ArrowLeft")
    assert len(tried(page)) == 1
    page.click("#btn-prev")
    assert tried(page) == []
    expect(page.locator("#eval")).to_have_text("+0,8")
    assert on(page, "e2") == ["white pawn"]
    assert seen(page, "#coach-title") == "Tocca al Bianco"
    expect(arrows(page)).to_have_count(1)

    play(page, "e2", "e3")
    page.click("#btn-start")  # all the tried moves at once
    assert tried(page) == [] and on(page, "e2") == ["white pawn"]
    page.click("#btn-bar-flip")
    assert boards.turned(page, BOARD)
    page.reload()
    assert page.evaluate("localStorage.getItem('chessreview.last')") is None  # nothing to go on with from the list


@pytest.mark.parametrize("how", ["button", "back button"])
def test_back_returns_to_the_position_and_then_to_the_list(page, base_url, fake, how):
    fake.answers.update(recent_accounts=[], settings=SETTINGS, explore=explore())
    library(fake)

    def back():
        page.click("#btn-next") if how == "button" else page.evaluate("fakeBackButton()")

    page.goto(f"{base_url}/index.html")
    go_to(page, "board")
    page.wait_for_url("**/review.html")
    paste(page, ENDGAME)
    page.click("#btn-explore")
    play(page, "e2", "e4")
    back()
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#moves")).to_be_hidden()
    expect(fen(page)).to_have_value(ENDGAME)
    page.click("#btn-explore")  # from the position again, without the moves tried before
    assert tried(page) == [] and on(page, "e2") == ["white pawn"]
    back()
    page.evaluate("fakeBackButton()")
    page.wait_for_url("**/index.html")
    go_to(page, "board")
    expect(fen(page)).to_have_value(ENDGAME)


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_leaving_the_explorer_with_the_choice_of_the_promotion_open(page, base_url, fake):
    page.add_init_script("""sessionStorage.board = '{"fen": "k7/6P1/8/8/8/8/8/K7 w - - 0 1"}'""")
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    expect(page.locator("#moves cg-board piece")).to_have_count(3)
    boards.tap(page, "g7", "#board")
    boards.tap(page, "g8", "#board")
    expect(page.locator(".promotion")).to_be_visible()
    page.evaluate("goBack()")
    expect(page.locator("#editor")).to_be_visible()
    assert page.evaluate("""document.body.dispatchEvent(
        new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true }))""")  # false: somebody took it
    expect(fen(page)).to_have_value("k7/6P1/8/8/8/8/8/K7 w - - 0 1")


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_many_moves_tried_do_not_make_the_page_scroll(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    expect(page.locator("#moves cg-board piece")).to_have_count(32)
    page.evaluate("""() => { for (let i = 0; i < 6; i++) for (const uci of ["g1f3", "g8f6", "f3g1", "f6g8"]) playOnBoard(uci); }""")
    page.wait_for_function("() => now.tried.length === 24 && now.tried.every((move) => move.answer)")
    assert check(page) == []


@WIDE
def test_the_free_board_in_english(page, base_url, fake):
    page.add_init_script('localStorage.setItem("chessreview.lang", "en");')
    open_board(page, base_url, fake)
    for name in ("Eraser", "Starting position", "Clear", "Explore", "Save", "Flip the board"):
        expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(page.locator("#editor h1")).to_have_text("Free board")
    expect(page.locator(tray("black queen"))).to_have_attribute("aria-label", "the queen, black")
    page.click("#btn-explore")
    expect(page.get_by_role("button", name="Edit position")).to_be_visible()
    assert seen(page, "#coach-title") == "White to move"
    choose_lang(page, "it")
    assert seen(page, "#coach-title") == "Tocca al Bianco"


# ---------- phone ----------

@pytest.mark.parametrize("page", [SIDEWAYS], indirect=True, ids=["844x360"])
def test_board_and_trays_show_on_a_phone_held_sideways(page, base_url, fake):
    open_board(page, base_url, fake)
    board = page.locator("#editor .board").bounding_box()
    assert board["height"] >= 288
    for piece in ("black king", "white pawn", "erase"):
        box = page.locator(tray(piece)).bounding_box()
        assert box["x"] >= board["x"] + board["width"] and box["y"] + box["height"] <= 360


@pytest.mark.parametrize("page", [(*PHONE, "touch")], indirect=True, ids=["390x844"])
def test_the_editor_fits_a_phone(page, base_url, fake):
    open_board(page, base_url, fake)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert page.evaluate("document.documentElement.scrollHeight") == 844
    assert page.locator("#editor .board").bounding_box()["width"] >= 376

    def touch(name):
        page.touchscreen.tap(*boards.center(page, name, EDITOR))
        page.wait_for_timeout(20)

    page.tap("#btn-board-clear")
    page.tap(tray("white pawn"))
    expect(page.locator(tray("white pawn"))).to_have_attribute("aria-pressed", "true")
    touch("e2")
    touch("d2")
    expect(fen(page)).to_have_value("8/8/8/8/8/8/3PP3/8 w - - 0 1")
    touch("d2")  # a finger raises mouse events too: still one tap
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4P3/8 w - - 0 1")
    page.tap(tray("black knight"))
    touch("e2")
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/8 w - - 0 1")

    finger(page, middle(page, tray("white king")), boards.center(page, "e1", EDITOR))
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/4K3 w - - 0 1")
    finger(page, boards.center(page, "e2", EDITOR), boards.center(page, "e8", EDITOR))
    expect(fen(page)).to_have_value("4n3/8/8/8/8/8/8/4K3 w - - 0 1")
    finger(page, boards.center(page, "e1", EDITOR), boards.center(page, "e4", EDITOR))
    expect(fen(page)).to_have_value("4n3/8/8/8/4K3/8/8/8 w - - 0 1")
    assert page.evaluate("scrollY") == 0

    paste(page, ENDGAME)
    page.tap("#btn-explore")
    expect(page.locator("#moves")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    play(page, "e2", "e4")
    assert tagged(page) == ("e4", "good")
    assert page.evaluate("scrollY") == 0


@pytest.mark.parametrize("page", [(*PHONE, "touch"), (1280, 752, "touch")], indirect=True, ids=["390x844", "1280x752"])
def test_the_keyboard_of_a_phone_leaves_the_page_as_it_was(page, base_url, fake):
    """Android shortens the window while its keyboard is open: wider than tall, it would be another layout."""
    open_board(page, base_url, fake)
    width, height = page.viewport_size["width"], page.viewport_size["height"]
    places = "[...document.querySelectorAll('.tray, #editor .board, .editor-turn, .editor-buttons')].map((el) => { const r = el.getBoundingClientRect(); return [r.x, r.width, r.height]; })"
    before = page.evaluate(places)
    if width == 390:
        page.tap("#btn-details")
    page.tap("#fen")
    page.set_viewport_size({"width": width, "height": height // 2 - 60})
    boards.settle(page)
    expect(fen(page)).to_be_focused()
    box = fen(page).bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= height // 2 - 60
    kept = page.evaluate(places)
    assert [now[:1] + now[2:] for now in kept[:3]] == [then[:1] + then[2:] for then in before[:3]] or abs(kept[1][1] - before[1][1]) <= 16
    page.fill("#fen", ENDGAME)
    page.press("#fen", "Enter")
    page.set_viewport_size({"width": width, "height": height})
    boards.settle(page)
    if width == 390:
        page.tap("#details-dialog .sheet-close")
    assert page.evaluate(places) == before
    assert there(page, "e2") == "white pawn"
    page.set_viewport_size({"width": 700, "height": 500})  # a real change of the window counts
    boards.settle(page)
    assert page.locator("#editor").bounding_box()["height"] == 500


@pytest.mark.parametrize("lang", LANGS)
def test_the_narrowest_window_of_windows_has_the_whole_title(browser, base_url, fake, lang):
    context = browser.new_context(viewport={"width": 320, "height": 402}, user_agent=WINDOWS, locale="it-IT")
    page = context.new_page()
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path=Path(__file__).with_name("fake_core.js"))
    page.add_init_script(f"localStorage.setItem('chessreview.lang', '{lang}')")
    open_board(page, base_url, fake)
    for button in ("#btn-editor-flip", "#btn-flip"):
        assert page.evaluate("byId('bar-title').scrollWidth <= byId('bar-title').clientWidth")
        expect(page.locator("#btn-bar-flip")).to_be_hidden()
        page.click(button)
        assert check(page, touch=36) == []
        page.click("#btn-explore") if button == "#btn-editor-flip" else None
    assert not boards.turned(page, BOARD)
    context.close()


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_the_free_board_is_readable(page, base_url, fake, theme):
    """4.5:1 for every text of the editor, and 3:1 for the pieces to pick on their tray."""
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}");')
    page.emulate_media(reduced_motion="reduce")
    library(fake, [{"id": 1, "name": "alpha", "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    open_board(page, base_url, fake)
    low = []

    def read(state):
        places = ["#editor .button", "#editor .segment *", "#editor .label", "#castling *", ".saved-name *", "#editor-status", "#editor h1", "#editor h2"]
        low.extend((state, text, round(ratio(ink, ground), 2)) for text, ink, ground in page.evaluate(READ, places)
                   if ratio(ink, ground) < 4.5)
    read("start")
    page.click("#btn-board-clear")
    read("empty")
    page.click("#btn-explore")
    expect(page.locator("#editor-status")).to_contain_text(INVALID)
    read("refused")
    assert low == []
    ground = page.evaluate("getComputedStyle(document.querySelector('.tray.black')).backgroundColor")
    assert ratio("#14262B", ground) >= 3


@pytest.mark.parametrize("page", [PHONE], indirect=True, ids=["390x844"])
def test_a_double_tap_changes_screen_once(page, base_url, fake):
    fake.answers["explore"] = explore()
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    expect(page.locator("#moves")).to_be_visible()
    page.dblclick("#btn-next")  # Modifica posizione: Esplora comes up under the finger
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#btn-explore")).to_have_text("Esplora")
    assert len(asked(fake, "explore")) == 1
