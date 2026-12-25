"""The summary at the sizes of the drawings, in the two themes: nothing cut, covered, out of the window or too small."""
import pytest

from tests.ui.layout import SIZES, check
from tests.ui.test_summary import LONG_NAMES, choose_again, empty_game, open_summary


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("game", ["normal", "long names", "no moves"])
def test_the_summary_fits_every_window(page, base_url, fake, game, theme):
    page.add_init_script(f"localStorage.setItem('chessreview.theme', '{theme}')")
    open_summary(page, base_url, fake, empty_game() if game == "no moves" else None,
                 **(LONG_NAMES if game == "long names" else {}))
    problems = {}
    for width, height in SIZES:
        page.set_viewport_size({"width": width, "height": height})
        # the chart follows its box a frame later
        page.evaluate("""new Promise((done) => {
            document.querySelector('.moments-list').open = false;
            requestAnimationFrame(() => requestAnimationFrame(done));
        })""")
        problems[width, height] = check(page, scrolls=True)
        page.evaluate("document.querySelector('.moments-list').open = true")
        problems[width, height, "moments"] = check(page, scrolls=True)
        choose_again(page)
        problems[width, height, "again"] = check(page, scrolls=True)
        page.keyboard.press("Escape")
        page.locator("#summary-white").get_by_role("button").click()
        problems[width, height, "elo"] = check(page, scrolls=True)
        page.keyboard.press("Escape")
    assert not any(problems.values()), "\n".join(f"{size}: {found}" for size, found in problems.items() if found)
