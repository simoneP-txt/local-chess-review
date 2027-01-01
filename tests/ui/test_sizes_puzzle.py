"""The Puzzle page at every size, in both themes: nothing cut, covered or too small, and no scrolling."""
import pytest

from tests.ui import boards
from tests.ui.conftest import LANGS
from tests.ui.layout import SIZES, check

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

# The longest names together, and an Elo of four figures with a change of two.
PUZZLE = {"id": "t1", "fen": "r4r1k/6pp/7N/3Q4/8/8/6PP/6K1 b - - 0 1", "moves": ["a8b8", "d5g8", "f8g8", "h6f7"],
          "rating": 1105, "themes": ["attraction", "capturingDefender", "queensideAttack", "discoveredAttack"], "elo": 1240}


def fits(page):
    assert check(page) == []
    assert page.evaluate("[document.scrollingElement.scrollHeight - innerHeight, document.scrollingElement.scrollWidth - innerWidth]") == [0, 0]


@pytest.mark.parametrize("page", SIZES, indirect=True, ids=lambda size: "x".join(map(str, size)))
@pytest.mark.parametrize("theme, lang", [("light", LANGS[0]), ("dark", LANGS[-1])])
def test_the_puzzle_page_fits(page, base_url, fake, theme, lang):
    page.add_init_script(f"""sessionStorage.review = '{{"puzzles": true}}';
        localStorage.setItem("chessreview.theme", "{theme}"); localStorage.setItem("chessreview.lang", "{lang}");""")
    fake.answers.update(puzzle=None, start_puzzles=None, save_puzzle={"elo": 1200, "change": -40})
    page.goto(f"{base_url}/review.html")
    expect(page.locator("#puzzle-level option")).to_have_count(6)
    fits(page)  # the first time

    fake.answers["puzzle"] = PUZZLE
    page.click("#puzzle-start button")
    page.wait_for_function("() => puzzleStep === 1")
    page.wait_for_timeout(250)
    fits(page)  # to play
    board = page.locator("#puzzle-board").bounding_box()
    assert board["width"] >= min(page.viewport_size["width"], page.viewport_size["height"]) * .55

    boards.tap(page, "d5"), boards.tap(page, "d4")
    expect(page.locator("#puzzle-change")).to_have_text("−40")
    page.wait_for_timeout(250)
    fits(page)  # wrong

    page.evaluate("puzzleElo = { elo: 1240, change: 40, speed: 20 }; showPuzzle()")
    fits(page)  # the longest explanation of the points

    boards.tap(page, "d5"), boards.tap(page, "g8")
    page.wait_for_function("() => puzzleStep === 3")
    page.wait_for_timeout(250)
    boards.tap(page, "h6"), boards.tap(page, "f7")
    expect(page.locator("#btn-puzzle-help")).to_be_hidden()
    fits(page)  # solved
