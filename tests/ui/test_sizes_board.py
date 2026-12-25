"""The free board at the sizes of the drawings, in the two themes: nothing cut, covered, out of the window or small, and no scrolling."""
import pytest

from tests.ui import boards
from tests.ui.conftest import HOLD
from tests.ui.layout import SIZES, check
from tests.ui.test_free_board import NOON, START, library, open_board
from tests.ui.test_moves import play
from tests.ui.test_review_page import held

MATED = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"
SAVED = [{"id": i, "name": name, "fen": START, "black_view": i % 2 == 1, "created_at": NOON}
         for i, name in enumerate(["finale alpha", "W" * 30, "", "beta", "gamma"])]
PANELS = {"castling and FEN": "#btn-details", "saved": "#btn-saved", "deleting": "#btn-saved"}


def explored(page, fake):
    """Three moves: two have their class, the last waits for it."""
    page.click("#btn-explore")
    play(page, "e2", "e4"), play(page, "e7", "e5")
    page.wait_for_function("() => now.tried.length === 2 && now.tried.every((move) => move.answer)")
    fake.answers["explore"] = HOLD
    play(page, "g1", "f3")
    held(page, "explore")


def mated(page, fake):
    fake.answers["explore"] = {"eval_white_cp": -10000, "wp_white": 0, "best_move_uci": None, "best_move_san": None, "depth": 15,
                               "played": None}
    page.evaluate("fen => loadFen(fen)", MATED)
    page.click("#btn-explore")
    page.wait_for_selector("#moves:not([hidden])")


STATES = {
    "start": lambda page, fake: None,
    "picked": lambda page, fake: page.click('#editor [data-tool="black knight"]'),
    "empty": lambda page, fake: page.click("#btn-board-clear"),
    "invalid": lambda page, fake: page.evaluate("byId('fen').value = 'not a position'"),
    "castling and FEN": lambda page, fake: None,
    "saved": lambda page, fake: None,
    "deleting": lambda page, fake: None,
    "explored": explored,
    "mated": mated,
}


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("state", STATES)
def test_the_free_board_fits_every_window(page, base_url, fake, state, theme, lang):
    page.add_init_script(f"localStorage.setItem('chessreview.theme', '{theme}'); localStorage.setItem('chessreview.lang', '{lang}')")
    page.set_viewport_size({"width": 1440, "height": 900})
    library(fake, SAVED)
    open_board(page, base_url, fake)
    page.wait_for_function("() => positionsShown.length")
    STATES[state](page, fake)
    problems = {}
    for width, height in SIZES:
        page.set_viewport_size({"width": width, "height": height})
        boards.settle(page)
        if state == "invalid":
            page.click("#btn-explore")  # in the small windows it opens the panel
            page.wait_for_selector("#editor-status.failed")
        if state in PANELS and page.is_visible(PANELS[state]):
            page.click(PANELS[state])
        if state == "deleting":
            page.locator(".saved-delete").nth(1).click()
        board = page.locator("#moves:not([hidden]) #board, #editor:not([hidden]) .board").bounding_box()["width"]
        problems[width, height] = check(page) + ([] if board >= min(width, height) * .6 else [f"the board is {board}px"])
        while page.locator("dialog[open]").count():
            page.keyboard.press("Escape")
    assert not any(problems.values()), "\n".join(f"{size}: {found}" for size, found in problems.items() if found)
