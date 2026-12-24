"""The free board of app/ui/: composing a position, saving it and exploring it, on the fake core."""
import json
import re
from datetime import datetime, timezone

import pytest

from tests.ui.conftest import HOLD, PHONE, SIDEWAYS
from tests.ui.test_review_page import (SETTINGS, arrows, asked, explored, fail, held, overlay, play, reject, resolve,
                                       touch_drag)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
EMPTY = "8/8/8/8/8/8/8/8 w - - 0 1"
ENDGAME = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
NOBODY = {"white": None, "black": None}
INVALID = "Questa posizione non si può giocare"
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


def square(name):
    return f'#editor-board [data-square="{name}"]'


def tray(piece):
    return f'#editor-board [class*="spare-pieces"] img[data-piece="{piece}"]'


def fen(page):
    return page.locator("#fen")


def paste(page, text):
    page.fill("#fen", text)
    page.press("#fen", "Enter")


def choose(page, text):
    page.get_by_text(text, exact=True).click()


def boxes(page):
    """{"K": (enabled, checked), ...} of the four castling rights."""
    return {key: (box.is_enabled(), box.is_checked())
            for key in "KQkq" for box in [page.locator(f'#editor input[value="{key}"]')]}


def first_square(page, board):
    """The square at the top left: a8 for White's view, h1 for Black's."""
    return page.locator(f"{board} [data-square]").first.get_attribute("data-square")


# ---------- composing ----------

def test_compose_by_dragging(page, base_url, fake):
    open_board(page, base_url, fake)
    expect(fen(page)).to_have_value(START)
    page.click("#btn-board-clear")
    expect(fen(page)).to_have_value(EMPTY)
    page.drag_and_drop(tray("wK"), square("e1"))
    page.drag_and_drop(tray("bK"), square("e8"))
    page.drag_and_drop(tray("wP"), square("e2"))
    expect(fen(page)).to_have_value(ENDGAME)
    page.drag_and_drop(square("e2"), square("e3"))
    expect(fen(page)).to_have_value("4k3/8/8/8/8/4P3/8/4K3 w - - 0 1")
    page.drag_and_drop(square("e3"), "#game-title")  # off the board
    expect(fen(page)).to_have_value("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    page.drag_and_drop(tray("wP"), square("e3"))
    choose(page, "Muove il Nero")
    composed = "4k3/8/8/8/8/4P3/8/4K3 b - - 0 1"
    expect(fen(page)).to_have_value(composed)
    page.click("#btn-explore")
    expect(page.locator("#main")).to_be_visible()
    expect(page.locator("#editor")).to_be_hidden()
    assert asked(fake, "explore") == [{"startFen": composed, "moves": [], "ratings": NOBODY, "depth": 15}]


def test_compose_by_tapping(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-board-clear")
    page.click(square("a1"))  # nothing chosen yet
    expect(fen(page)).to_have_value(EMPTY)
    page.click(tray("wP"))
    expect(page.locator(tray("wP"))).to_have_attribute("aria-pressed", "true")
    for name in ("e2", "e3", "d4"):
        page.click(square(name))
    expect(fen(page)).to_have_value("8/8/8/8/3P4/4P3/4P3/8 w - - 0 1")
    page.click(square("e3"))  # a second tap on the same piece frees the square
    expect(fen(page)).to_have_value("8/8/8/8/3P4/8/4P3/8 w - - 0 1")
    page.click(tray("bN"))
    expect(page.locator(tray("wP"))).to_have_attribute("aria-pressed", "false")
    page.click(square("e2"))  # another piece takes the square
    expect(fen(page)).to_have_value("8/8/8/8/3P4/8/4n3/8 w - - 0 1")
    eraser = page.get_by_role("button", name="Gomma")
    eraser.click()
    expect(eraser).to_have_attribute("aria-pressed", "true")
    for name in ("d4", "h8"):
        page.click(square(name))
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/8 w - - 0 1")
    page.click("#btn-board-start")
    expect(fen(page)).to_have_value(START)


def test_compose_with_the_keyboard(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click("#btn-board-clear")
    page.locator(tray("wK")).focus()
    page.keyboard.press("Enter")
    page.locator(square("e1")).focus()  # the one square in the tab order
    assert page.locator('#editor-board [data-square][tabindex="0"]').count() == 1
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowRight")
    page.keyboard.press(" ")
    expect(fen(page)).to_have_value("8/8/8/8/8/8/5K2/4K3 w - - 0 1")
    expect(page.locator(square("f2"))).to_be_focused()
    expect(page.locator(square("f2"))).to_have_attribute("aria-label", "f2, il re, bianco")
    choose(page, "Vista del Nero")
    page.locator(square("f2")).focus()
    page.keyboard.press("ArrowUp")  # up on the screen is down the ranks
    expect(page.locator(square("f1"))).to_be_focused()


def test_paste_a_fen(page, base_url, fake):
    open_board(page, base_url, fake)
    pasted = "r3k2r/8/8/8/8/8/8/R3K2R b Kq - 3 40"
    paste(page, pasted)
    expect(fen(page)).to_have_value(pasted)
    expect(page.locator(f'{square("a8")} img')).to_have_attribute("data-piece", "bR")
    expect(page.get_by_role("radio", name="Muove il Nero")).to_be_checked()
    assert boxes(page) == {"K": (True, True), "Q": (True, False), "k": (True, False), "q": (True, True)}
    paste(page, "4k3/8/8/8/8/8/8/4K3")  # the placement alone
    expect(fen(page)).to_have_value("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    paste(page, "4k3/8/8/3Pp3/8/8/8/4K3 w - e6 0 2")
    page.click(tray("wN"))
    page.click("#btn-explore")
    expect(page.locator("#main")).to_be_visible()
    assert asked(fake, "explore")[0]["startFen"] == "4k3/8/8/3Pp3/8/8/8/4K3 w - e6 0 2"
    page.click("#btn-back-nav")
    page.click(square("a1"))  # another position: en passant and the counters are gone
    expect(fen(page)).to_have_value("4k3/8/8/3Pp3/8/8/8/N3K3 w - - 0 1")


def test_a_bad_fen_or_position_stays_on_the_editor(page, base_url, fake):
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    fake.answers["save_position"] = fail("error.invalid_position", detail="x")
    fake.answers["positions"] = []
    open_board(page, base_url, fake)
    status = page.locator("#editor-status")
    for bad in ("not a position", "8/8/8 w - - 0 1", START + " again"):
        paste(page, bad)
        expect(status).to_contain_text(INVALID)
        expect(page.locator(f'{square("e1")} img')).to_have_attribute("data-piece", "wK")
        page.click("#btn-explore")  # the field says something else than the board
        page.click("#btn-save")
        expect(status).to_contain_text(INVALID)
    assert not asked(fake, "explore") and not asked(fake, "save_position")
    paste(page, START)  # what the board shows: nothing is wrong any more
    expect(status).to_have_text("")
    paste(page, "bad")
    expect(status).to_contain_text(INVALID)

    paste(page, "8/8/8/8/8/8/8/4K3 w - - 0 1")  # one king: the core refuses it
    expect(status).to_have_text("")
    page.click("#btn-explore")
    expect(status).to_contain_text(INVALID)
    page.click("#btn-save")
    expect(status).to_contain_text(INVALID)
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#main")).to_be_hidden()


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


def test_a_command_that_works_takes_the_old_error_away(page, base_url, fake):
    fake.answers["positions"] = fail("error.storage", detail="boom")
    fake.answers["save_position"] = []
    open_board(page, base_url, fake)
    status = page.locator("#editor-status")
    expect(status).to_contain_text("boom")
    page.click("#btn-save")
    expect(status).to_have_text("")


def test_an_old_answer_of_a_save_stays_off_a_newer_position(page, base_url, fake):
    fake.answers["positions"] = []
    fake.answers["save_position"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-save")
    held(page, "save_position")
    page.click("#btn-board-clear")
    reject(page, "save_position", "error.storage", detail="boom")
    page.wait_for_timeout(100)
    expect(page.locator("#editor-status")).to_have_text("")


def test_a_fen_with_move_number_0_counts_as_1(page, base_url, fake):
    open_board(page, base_url, fake)
    paste(page, ENDGAME[:-1] + "0")
    expect(fen(page)).to_have_value(ENDGAME)
    expect(page.locator("#editor-status")).to_have_text("")


def test_a_drag_back_to_its_square_is_not_a_tap(page, base_url, fake):
    open_board(page, base_url, fake)
    page.click(tray("wQ"))
    home, away = (page.locator(square(name)).bounding_box() for name in ("e2", "e4"))
    page.mouse.move(home["x"] + home["width"] / 2, home["y"] + home["height"] / 2)
    page.mouse.down()
    for where in (away, home):
        page.wait_for_timeout(50)  # chessboard.js throttles the moves of a drag
        page.mouse.move(where["x"] + where["width"] / 2, where["y"] + where["height"] / 2)
    page.wait_for_timeout(50)
    page.mouse.up()
    page.wait_for_timeout(100)
    expect(fen(page)).to_have_value(START)


def test_one_resize_listener_redraws_the_explorer(page, base_url, fake):
    open_board(page, base_url, fake)
    for _ in range(2):
        page.click("#btn-explore")
        page.click("#btn-back-nav")
    page.click("#btn-explore")
    expect(page.locator("#main")).to_be_visible()
    page.wait_for_timeout(200)  # past the redraw that follows the opening
    assert page.evaluate("""() => {
        let redrawn = 0;
        const resize = board.resize;
        board.resize = () => { redrawn++; resize(); };
        window.dispatchEvent(new Event("resize"));
        return redrawn;
    }""") == 1


def test_a_late_check_does_not_open_the_explorer(page, base_url, fake):
    fake.answers["explore"] = HOLD
    open_board(page, base_url, fake)
    page.click("#btn-explore")
    held(page, "explore")
    page.click("#btn-board-clear")
    resolve(page, "explore", explore()({"moves": [], "depth": 15}))
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#main")).to_be_hidden()
    expect(page.locator("#editor-status")).to_have_text("")


def test_castling_follows_king_and_rooks(page, base_url, fake):
    open_board(page, base_url, fake)
    every, none = (True, True), (False, False)
    assert boxes(page) == dict.fromkeys("KQkq", every)
    page.drag_and_drop(square("e1"), "#game-title")
    assert boxes(page) == {"K": none, "Q": none, "k": every, "q": every}
    expect(fen(page)).to_have_value(re.compile(" w kq "))
    page.drag_and_drop(tray("wK"), square("e1"))  # home again: the rights come back
    assert boxes(page) == dict.fromkeys("KQkq", every)
    page.drag_and_drop(square("h8"), square("h6"))
    assert boxes(page)["k"] == none
    page.locator('#editor input[value="Q"]').uncheck()
    expect(fen(page)).to_have_value(re.compile(" w Kq "))

    page.click("#btn-board-clear")
    assert boxes(page) == dict.fromkeys("KQkq", none)
    page.drag_and_drop(tray("wK"), square("e1"))
    page.drag_and_drop(tray("wR"), square("h1"))
    assert boxes(page)["K"] == (True, False)  # composed, so not granted until asked
    page.get_by_label("BIANCO O-O", exact=True).check()
    expect(fen(page)).to_have_value("8/8/8/8/8/8/8/4K2R w K - 0 1")


def test_black_view_and_black_to_move_reach_the_explorer(page, base_url, fake):
    open_board(page, base_url, fake)
    assert first_square(page, "#editor-board") == "a8"
    choose(page, "Vista del Nero")
    choose(page, "Muove il Nero")
    assert first_square(page, "#editor-board") == "h1"
    composed = START.replace(" w ", " b ")
    page.click("#btn-explore")
    expect(page.locator("#main")).to_be_visible()
    assert asked(fake, "explore")[0]["startFen"] == composed
    assert first_square(page, "#board") == "h1"
    expect(page.locator("#current-move-info")).to_have_text("Muove il Nero")

    page.click("#btn-back-nav")
    expect(page.get_by_role("radio", name="Vista del Nero")).to_be_checked()
    expect(page.get_by_role("radio", name="Muove il Nero")).to_be_checked()
    assert first_square(page, "#editor-board") == "h1"
    page.click("#btn-save")
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert asked(fake, "save_position") == [{"name": "", "fen": composed, "blackView": True}]

    choose(page, "Vista del Bianco")
    choose(page, "Muove il Bianco")
    page.get_by_role("button", name="24/12/2026", exact=True).click()
    expect(fen(page)).to_have_value(composed)
    expect(page.get_by_role("radio", name="Vista del Nero")).to_be_checked()
    assert first_square(page, "#editor-board") == "h1"
    page.reload()  # the composition as it was
    expect(fen(page)).to_have_value(composed)
    expect(page.get_by_role("radio", name="Vista del Nero")).to_be_checked()


def test_save_open_and_delete_a_position(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)"> $& {name}'
    library(fake, [{"id": 7, "name": evil, "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    open_board(page, base_url, fake)
    expect(page.get_by_text("Posizioni salvate")).to_be_visible()
    page.get_by_role("button", name=evil, exact=True).click()
    expect(fen(page)).to_have_value(ENDGAME)
    assert page.locator('img[src="x"]').count() == 0

    page.get_by_label("Nome (facoltativo)").fill("  finale alpha ")
    page.click("#btn-board-start")
    page.click("#btn-save")
    expect(page.locator("#saved-list li")).to_have_count(2)
    expect(page.locator("#position-name")).to_have_value("")
    assert asked(fake, "save_position") == [{"name": "finale alpha", "fen": START, "blackView": False}]

    page.get_by_role("button", name=f"Elimina {evil}", exact=True).press("Enter")  # the last of the two
    expect(page.locator("#saved-list li")).to_have_count(1)
    assert asked(fake, "delete_position") == [{"id": 7}]
    expect(page.get_by_role("button", name="finale alpha", exact=True)).to_be_focused()
    page.get_by_role("button", name="Elimina finale alpha", exact=True).press("Enter")
    expect(page.get_by_text("Posizioni salvate")).to_be_hidden()
    expect(page.locator("#btn-save")).to_be_focused()


# ---------- explorer ----------

TOP = "document.getElementById('board').getBoundingClientRect().top + scrollY"  # of the board, on the page


def test_explored_moves_get_tags_from_a_free_position(page, base_url, fake):
    fake.answers["explore"] = explore(e2e4="great", e8d7="blunder")
    open_board(page, base_url, fake)
    paste(page, ENDGAME)
    page.click("#btn-explore")
    expect(page.locator("#btn-prev")).to_be_focused()
    expect(page.locator("#game-title")).to_have_text("Scacchiera libera")
    box = page.locator("#current-move-info")
    expect(box).to_have_text("Muove il Bianco")
    expect(arrows(page)).to_have_count(1)  # the best move of the position itself
    expect(page.locator("#eval-bar-text")).to_have_text("+0.8")  # the position's own evaluation
    for hidden in ("#player-top", "#player-bottom", "#moves-column", "#btn-start", "#btn-next", "#btn-end",
                   "#btn-back-summary", "#variation-banner"):
        expect(page.locator(hidden)).to_be_hidden()

    fixed = page.evaluate(TOP)
    play(page, "e2", "e4", "drag")
    expect(page.locator("#variation-banner")).to_be_visible()
    assert page.evaluate(TOP) == fixed
    expect(box).to_have_text("Muove il Nero")
    expect(overlay(page, "e4")).to_have_class(re.compile("tag-great"))
    assert asked(fake, "explore")[-1] == {"startFen": ENDGAME, "moves": ["e2e4"], "ratings": NOBODY, "depth": 15}
    expect(arrows(page)).to_have_count(1)
    play(page, "e8", "d7")
    expect(overlay(page, "d7")).to_have_class(re.compile("tag-blunder"))
    page.keyboard.press("ArrowRight")  # no game to go on with: the tried moves stay
    expect(page.locator(".tried-move")).to_have_count(2)
    page.keyboard.press("ArrowLeft")
    expect(page.locator(".tried-move")).to_have_count(1)
    page.click("#btn-prev")
    expect(page.locator("#variation-banner")).to_be_hidden()
    expect(page.locator("#eval-bar-text")).to_have_text("+0.8")
    expect(page.locator('#board [data-square="e2"] img')).to_have_count(1)
    expect(box).to_have_text("Muove il Bianco")
    expect(arrows(page)).to_have_count(1)

    play(page, "e2", "e3")
    page.get_by_role("button", name="Torna alla posizione").click()
    expect(page.locator("#variation-banner")).to_be_hidden()
    expect(page.locator('#board [data-square="e2"] img')).to_have_count(1)
    page.click("#btn-flip")
    assert first_square(page, "#board") == "h1"


@pytest.mark.parametrize("how", ["arrow", "back button"])
def test_back_returns_to_the_position_and_then_to_the_list(page, base_url, fake, how):
    fake.answers.update(recent_accounts=[], cancel_analysis=None, settings=SETTINGS, explore=explore(),
                        engine_limits={"cores": 4, "engines": {"min": 1, "max": 4, "default": 4},
                                       "depth": {"min": 10, "max": 22, "default": 15}})
    library(fake)

    def back():
        page.click("#btn-back-nav") if how == "arrow" else page.evaluate("fakeBackButton()")

    page.goto(f"{base_url}/index.html")
    page.get_by_role("button", name="Scacchiera libera").click()
    page.wait_for_url("**/review.html")
    paste(page, ENDGAME)
    page.click("#btn-explore")
    play(page, "e2", "e4")
    back()
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#main")).to_be_hidden()
    expect(fen(page)).to_have_value(ENDGAME)
    page.click("#btn-explore")  # from the position again, without the moves tried before
    expect(page.locator("#variation-banner")).to_be_hidden()
    expect(page.locator('#board [data-square="e2"] img')).to_have_count(1)
    back()
    back()
    page.wait_for_url("**/index.html")
    page.get_by_role("button", name="Scacchiera libera").click()
    expect(fen(page)).to_have_value(ENDGAME)


def test_the_free_board_in_english(page, base_url, fake):
    page.add_init_script('localStorage.setItem("chessreview.lang", "en");')
    open_board(page, base_url, fake)
    for name in ("Eraser", "Starting position", "Clear", "Explore", "Save"):
        expect(page.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(page.locator("#game-title")).to_have_text("Free board")
    expect(page.locator(tray("bQ"))).to_have_attribute("aria-label", "the queen, black")
    page.click("#btn-explore")
    expect(page.get_by_role("button", name="Back to position")).to_be_hidden()
    play(page, "e2", "e4")
    expect(page.get_by_role("button", name="Back to position")).to_be_visible()


# ---------- phone ----------

@pytest.mark.parametrize("page", [SIDEWAYS], indirect=True, ids=["844x360"])
def test_board_and_trays_show_on_a_phone_held_sideways(page, base_url, fake):
    open_board(page, base_url, fake)
    boxes = [page.locator(where).bounding_box() for where in (tray("bK"), tray("wK"))]
    top, bottom = sorted(boxes, key=lambda box: box["y"])
    assert 320 <= bottom["y"] + bottom["height"] - top["y"] <= 360


@pytest.mark.parametrize("page", [(*PHONE, "touch")], indirect=True, ids=["390x844"])
def test_the_editor_fits_a_phone(page, base_url, fake):
    open_board(page, base_url, fake)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert page.evaluate("document.documentElement.scrollHeight") > 844  # there is something to scroll
    size = page.locator(square("a1")).bounding_box()
    assert size["width"] >= 40

    page.tap("#btn-board-clear")
    page.tap(tray("wP"))
    expect(page.locator(tray("wP"))).to_have_attribute("aria-pressed", "true")
    page.tap(square("e2"))
    page.tap(square("d2"))
    expect(fen(page)).to_have_value("8/8/8/8/8/8/3PP3/8 w - - 0 1")
    page.tap(square("d2"))  # a finger raises mouse events too: still one tap
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4P3/8 w - - 0 1")
    page.tap(tray("bN"))
    page.tap(square("e2"))
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/8 w - - 0 1")

    touch_drag(page, tray("wK"), square("e1"))
    expect(fen(page)).to_have_value("8/8/8/8/8/8/4n3/4K3 w - - 0 1")
    touch_drag(page, square("e2"), square("e8"))
    expect(fen(page)).to_have_value("4n3/8/8/8/8/8/8/4K3 w - - 0 1")
    touch_drag(page, square("e1"), square("e4"))
    expect(fen(page)).to_have_value("4n3/8/8/8/4K3/8/8/8 w - - 0 1")
    assert page.evaluate("scrollY") == 0

    paste(page, ENDGAME)
    page.tap("#btn-explore")
    expect(page.locator("#main")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.wait_for_timeout(200)  # the page redraws the board once more, 50 ms after showing it
    touch_drag(page, '#board [data-square="e2"]', '#board [data-square="e4"]')
    expect(overlay(page, "e4")).to_be_visible()
    assert page.evaluate("scrollY") == 0


def test_the_free_board_is_readable(page, base_url, fake):
    """WCAG contrast 4.5:1 of the editor's text, checked and unchecked, and of its two outlines."""
    library(fake, [{"id": 1, "name": "alpha", "fen": ENDGAME, "black_view": False, "created_at": NOON}])
    fake.answers["explore"] = fail("error.invalid_position", detail="x")
    page.emulate_media(reduced_motion="reduce")  # else Bootstrap's buttons are read in mid-transition
    open_board(page, base_url, fake)
    page.click(tray("wK"))
    page.click("#btn-eraser")
    page.click("#btn-explore")
    expect(page.locator("#editor-status")).to_contain_text(INVALID)
    low = page.evaluate("""() => {
        const light = (css) => {
            const [r, g, b] = css.match(/[\\d.]+/g).map(Number).map((v) => v / 255)
                .map((v) => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        const behind = (el) => getComputedStyle(el).backgroundColor === "rgba(0, 0, 0, 0)"
            ? behind(el.parentElement) : getComputedStyle(el).backgroundColor;
        const low = [];
        const check = (name, a, b, least) => {
            const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x);
            const ratio = (hi + 0.05) / (lo + 0.05);
            if (ratio < least) low.push(`${name}: ${ratio.toFixed(2)}`);
        };
        for (const el of document.querySelectorAll(
                "#editor .btn, #editor label, #editor legend, #editor h6, #editor input[type=text], #editor-status")) {
            if (el.offsetParent) check(el.id || el.textContent.trim(), getComputedStyle(el).color, behind(el), 4.5);
        }
        document.querySelector('#editor-board [class*=spare-pieces] img').setAttribute("aria-pressed", "true");
        const picked = document.querySelector('#editor-board img[aria-pressed="true"]');
        check("picked", getComputedStyle(picked).outlineColor, behind(picked.parentElement), 4.5);
        return low;
    }""")
    assert low == []
