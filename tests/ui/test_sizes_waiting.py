"""The waiting screen at every size, in both themes: nothing cut, covered or too small, and no scrolling."""
import pytest

from tests.ui.conftest import HOLD, LANGS, WINDOWS
from tests.ui.layout import SIZES
from tests.ui.test_list_page import card
from tests.ui.test_review_page import analysis, fail, progress, reject, resolve
from tests.ui.test_sizes_puzzle import PUZZLE, fits

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

OPENING = "Queen's Gambit Declined: Orthodox Defense, Main Line"
MOVE = {"step": "ply", "move_number": 104, "color": "black", "san": "Qa1xb2+", "classification": "miss", "eval_white_cp": -1230}
# The sizes of every screen, and those around the changes of layout.
ALL = [*SIZES, (800, 440), (844, 360), (700, 520), (940, 660), (939, 690), (1920, 1080), (3440, 1360)]

sizes = pytest.mark.parametrize("page", ALL, indirect=True, ids=lambda size: "x".join(map(str, size)))
themes = pytest.mark.parametrize("theme, lang", [("light", LANGS[0]), ("dark", LANGS[-1])])


def open_waiting(page, base_url, fake, theme="light", lang=LANGS[0], names=("marta_rossi", "torre_a1"), **answers):
    page.add_init_script(f"""sessionStorage.review = '{{"id": 1, "account": "marta_rossi", "depth": 15}}';
        localStorage.setItem("chessreview.theme", "{theme}"); localStorage.setItem("chessreview.lang", "{lang}");""")
    fake.answers.update({"game": card(1, *names), "analyze": HOLD, "puzzle": PUZZLE, "save_puzzle": {"elo": 1200, "change": -40},
                         "game_details": [{"id": 1, "opening": OPENING, "accuracy": None}], **answers})
    page.goto(f"{base_url}/review.html")


def state_fits(page):
    fits(page)
    # what leaves its own box without leaving the window
    assert page.evaluate("""() => {
        const state = document.getElementById("wait-state"), box = state.getBoundingClientRect();
        return [...state.querySelectorAll("*")].filter((el) => !el.closest("#wait-note, svg") && el.checkVisibility()).filter((el) => {
            const r = el.getBoundingClientRect();
            return r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1;
        }).map((el) => el.id || el.className); }""") == []


def puzzle_box(page):
    return page.locator("#puzzle-board").bounding_box()


@sizes
@themes
def test_the_waiting_screen_fits(page, base_url, fake, theme, lang):
    open_waiting(page, base_url, fake, theme, lang)
    page.wait_for_function("() => puzzleStep === 1")
    page.wait_for_timeout(250)
    progress(page, step="waiting")
    state_fits(page)
    progress(page, step="starting")
    state_fits(page)
    progress(page, step="searching", done=299, total=301)
    progress(page, **MOVE)
    if page.locator("#wait-last").is_visible():
        page.click("#wait-last summary")
    state_fits(page)
    board = puzzle_box(page)
    window = page.viewport_size
    assert board["width"] >= min(window["width"], window["height"]) * .42

    page.evaluate("puzzleElo = { elo: 1240, change: 40, speed: 20 }; showPuzzle()")
    state_fits(page)  # the longest explanation of the points

    resolve(page, "analyze", analysis())
    expect(page.locator("#btn-open-review")).to_be_enabled()
    state_fits(page)
    progress(page, step="unsaved")
    expect(page.locator("#wait-note")).to_be_visible()
    state_fits(page)
    assert puzzle_box(page) == board


@sizes
@themes
def test_an_error_fits(page, base_url, fake, theme, lang):
    open_waiting(page, base_url, fake, theme, lang, names=("a" * 30, "b" * 30))
    page.wait_for_function("() => puzzleStep === 1")
    page.wait_for_timeout(250)
    board = puzzle_box(page)
    reject(page, "analyze", "error.engine", detail="engine crashed " * 40)
    expect(page.locator("#wait-note")).to_contain_text("engine crashed")
    state_fits(page)
    assert puzzle_box(page) == board


@sizes
@themes
def test_the_first_time_and_an_old_phone_fit(page, base_url, fake, theme, lang):
    open_waiting(page, base_url, fake, theme, lang, puzzle=None, analyze=fail("error.old_cpu"))
    expect(page.locator("#puzzle-start")).to_be_visible()
    expect(page.locator("#wait-note")).to_be_visible()
    state_fits(page)


@pytest.mark.parametrize("lang", LANGS)
def test_the_titles_fit_beside_the_buttons_of_windows(browser, base_url, fake, lang):
    context = browser.new_context(viewport={"width": 320, "height": 545}, user_agent=WINDOWS, locale="it-IT")
    page = context.new_page()
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path=__file__.replace("test_sizes_waiting.py", "fake_core.js"))
    open_waiting(page, base_url, fake, lang=lang)
    cut = "() => { const b = document.getElementById('bar-title'); return [b.scrollWidth - b.clientWidth, b.textContent]; }"
    page.wait_for_selector("#window-close")
    page.evaluate("document.fonts.ready")
    titles = [page.evaluate(cut)]
    reject(page, "analyze", "error.engine", detail="boom")
    expect(page.locator("#wait-note")).to_be_visible()
    titles.append(page.evaluate(cut))
    page.click("#btn-open-review")
    resolve(page, "analyze", analysis(), index=1)
    expect(page.locator("#btn-open-review")).to_be_enabled()
    titles.append(page.evaluate(cut))
    context.close()
    assert [over for over, _ in titles] == [0, 0, 0], titles
