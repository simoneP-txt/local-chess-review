"""Credits and licenses, at the bottom of the list: they must be readable in the app, with no network."""
import pytest

from tests.ui.conftest import DESKTOP, PHONE
from tests.ui.test_list_page import asked, open_list


@pytest.mark.parametrize("page", [PHONE, (320, 568), DESKTOP], indirect=True, ids=["390x844", "320x568", "1440x900"])
def test_the_credits_fit_the_screen_with_the_full_texts_open(page, base_url, fake):
    open_list(page, base_url, fake)
    assert page.locator("#btn-credits").bounding_box()["height"] >= 44
    page.click("#btn-credits")
    page.click("#credits-texts summary")
    page.wait_for_function("() => document.querySelector('#credits-texts pre').textContent.length > 100000")
    box = page.locator("#credits-dialog").bounding_box()
    assert 0 <= box["x"] and box["x"] + box["width"] <= page.viewport_size["width"]
    assert 0 <= box["y"] and box["y"] + box["height"] <= page.viewport_size["height"]
    assert page.evaluate("(d => d.scrollWidth <= d.clientWidth)(document.querySelector('#credits-dialog'))")
    for scrolled in (0, 5000):  # the close button stays in sight, whatever the size of the screen
        page.evaluate("y => document.querySelector('#credits-dialog').scrollTo(0, y)", scrolled)
        button = page.locator("#btn-credits-close").bounding_box()
        assert box["y"] < button["y"] and button["y"] + button["height"] <= box["y"] + box["height"], scrolled
    texts = page.text_content("#credits-texts pre")
    for part in ("GNU GENERAL PUBLIC LICENSE", "GNU AFFERO GENERAL PUBLIC LICENSE", "Théophile Wallez", "shakmaty"):
        assert part in texts, part
    page.click("#btn-credits-close")
    page.wait_for_selector("#credits-dialog", state="hidden")


@pytest.mark.parametrize("lang, title", [("it", "Crediti e licenze"), ("en", "Credits and licenses")])
def test_the_credits_are_in_english_under_a_translated_title(page, base_url, fake, lang, title):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    open_list(page, base_url, fake)
    assert page.inner_text("#btn-credits") == title
    page.click("#btn-credits")
    assert page.inner_text("#credits-title") == title
    shown = page.inner_text("#credits-dialog")
    for words in ("free software under the GNU GPL 3", "github.com/simoneP-txt/local-chess-review", "Stockfish 19",
                  "Colin M.L. Burnett", "Lichess", "Théophile Wallez"):
        assert words in shown, words


def test_the_back_button_closes_the_credits(page, base_url, fake):
    fake.answers["quit"] = None
    open_list(page, base_url, fake)
    page.click("#btn-credits")
    page.evaluate("fakeBackButton()")
    page.wait_for_selector("#credits-dialog", state="hidden")
    assert not asked(fake, "quit")
