"""The engine panel: the depths, the engines and the space for the reviews, kept by the core."""
import pytest

from tests.ui.conftest import DESKTOP, HOLD, LIMITS, PHONE, SETTINGS, CoreError, close_menu, open_engine
from tests.ui.test_list_page import asked, open_list

FIELDS = ("#engine-depth", "#engine-explore-depth", "#engine-engines", "#engine-cache")


def keeping(fake):
    """A core that keeps what it is told."""
    saved = dict(SETTINGS)
    fake.answers["settings"] = lambda args: dict(saved)

    def save(args):
        saved.update(args["settings"])
        return dict(saved)
    fake.answers["save_settings"] = save


def open_panel(page, base_url, fake):
    open_list(page, base_url, fake)
    open_engine(page)
    page.wait_for_selector("#engine-depth:enabled")


def values(page):
    return tuple(page.input_value(field) for field in FIELDS)


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_engine_panel_opens_inside_the_viewport_and_suits_touch(page, base_url, fake):
    open_panel(page, base_url, fake)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")  # the bar fits
    for selector in ("#engine-dialog", *FIELDS, "#engine-dialog .sheet-close"):
        box = page.locator(selector).bounding_box()
        assert 0 <= box["x"] and 0 <= box["y"], selector
        assert box["x"] + box["width"] <= page.viewport_size["width"], selector
        assert box["y"] + box["height"] <= page.viewport_size["height"], selector
    for selector in (*FIELDS, "#engine-dialog .sheet-close"):
        assert page.locator(selector).bounding_box()["height"] >= 44, selector


def test_engine_panel_closes_with_escape_and_with_the_close_button(page, base_url, fake):
    open_panel(page, base_url, fake)
    page.evaluate("window.sameDocument = true")
    page.keyboard.press("Escape")
    page.wait_for_selector("#engine-dialog", state="hidden")
    open_engine(page)
    page.click("#engine-dialog .sheet-close")
    page.wait_for_selector("#engine-dialog", state="hidden")
    assert page.evaluate("window.sameDocument")  # closing did not reload the page


@pytest.mark.parametrize("cores, engines", [(8, 6), (2, 1)])
def test_engine_panel_offers_what_the_host_allows(page, base_url, fake, cores, engines):
    fake.answers["engine_limits"] = {**LIMITS, "cores": cores, "engines": {"min": 1, "max": cores, "default": engines}}
    fake.answers["settings"] = {**SETTINGS, "engines": engines}
    open_panel(page, base_url, fake)
    options = page.locator("#engine-engines option")
    assert options.count() == cores
    assert options.last.inner_text() == f"{cores} su {cores} core"
    assert page.locator("#engine-depth option").count() == 13  # 10 to 22
    assert values(page) == ("15", "17", str(engines), "")
    assert page.locator("#engine-cache option").all_inner_texts() == ["Nessun limite", "1 GB", "500 MB"]


@pytest.mark.parametrize("lang, texts", [
    ("it", ["Pronto", "Stockfish 19", "Profondità dell'analisi", "Profondità delle mosse provate", "Motori insieme",
            "Spazio per le analisi", "4 su 8 core", "Usati 3 MB"]),
    ("en", ["Ready", "Stockfish 19", "Analysis depth", "Depth of the moves you try", "Engines at once",
            "Space for the reviews", "4 of 8 cores", "3 MB used"]),
])
def test_engine_panel_speaks_the_chosen_language(page, base_url, fake, lang, texts):
    page.add_init_script(f"localStorage.setItem('chessreview.lang', '{lang}')")
    open_panel(page, base_url, fake)
    assert [page.inner_text(selector) for selector in (
        "#engine-title", "#engine-version", "label[for=engine-depth]", "label[for=engine-explore-depth]",
        "label[for=engine-engines]", "label[for=engine-cache]", "#engine-engines option >> nth=3",
        "#engine-used")] == texts


@pytest.mark.parametrize("lang, written", [("it", ["500 MB", "1 GB", "1234 MB"]), ("en", ["500 MB", "1 GB", "1234 MB"]),
                                           ("fr", ["500\u202fMo", "1\u202fGo", "1234\u202fMo"])])
def test_sizes_are_written_by_the_language(page, base_url, fake, lang, written):
    page.add_init_script(f"localStorage.setItem('chessreview.lang', '{lang}')")
    open_panel(page, base_url, fake)
    sizes = page.evaluate("[[500, 'megabyte'], [1, 'gigabyte'], [1234, 'megabyte']].map((s) => formatSize(...s))")
    assert sizes == written


def test_engine_choice_survives_a_reload(page, base_url, fake):
    keeping(fake)
    open_panel(page, base_url, fake)
    page.select_option("#engine-depth", "18")
    page.wait_for_selector("#engine-depth:enabled")
    page.select_option("#engine-explore-depth", "12")
    page.wait_for_selector("#engine-depth:enabled")
    page.select_option("#engine-engines", "3")
    page.wait_for_selector("#engine-depth:enabled")
    page.reload()
    open_engine(page)
    page.wait_for_selector("#engine-depth:enabled")
    assert values(page) == ("18", "12", "3", "")


def test_the_space_limit_and_the_space_used(page, base_url, fake):
    keeping(fake)
    open_panel(page, base_url, fake)
    assert page.inner_text("#engine-used") == "Usati 3 MB"
    fake.answers["save_settings"] = lambda args: {**args["settings"], "cache_used_bytes": 2 * 1024 * 1024}
    page.select_option("#engine-cache", "500")
    page.wait_for_selector("#engine-used >> text=Usati 2 MB")
    sent = {"depth": 15, "explore_depth": 17, "engines": 6, "cache_limit_mb": 500}
    assert asked(fake, "save_settings") == [{"settings": sent}]
    page.select_option("#engine-cache", "")
    page.wait_for_selector("#engine-cache:enabled")
    assert asked(fake, "save_settings")[-1] == {"settings": {**sent, "cache_limit_mb": None}}


def test_the_panel_reads_the_settings_each_time_it_opens(page, base_url, fake):
    open_panel(page, base_url, fake)
    close_menu(page)
    fake.answers["settings"] = {**SETTINGS, "cache_used_bytes": 9 * 1024 * 1024}
    open_engine(page)
    page.wait_for_selector("#engine-used >> text=Usati 9 MB")


def test_the_panel_waits_while_the_limit_is_applied(page, base_url, fake):
    fake.answers["save_settings"] = HOLD
    open_panel(page, base_url, fake)
    assert page.inner_text("#engine-status") == ""
    page.focus("#engine-cache")
    page.select_option("#engine-cache", "1024")
    page.wait_for_function("() => fakeHeld.save_settings?.length === 1")
    assert all(page.is_disabled(field) for field in FIELDS)
    assert page.inner_text("#engine-status") == "Salvataggio..."
    # the answer is what counts: the core keeps the values in range
    page.evaluate("answer => fakeHeld.save_settings[0].resolve(answer)",
                  {**SETTINGS, "depth": 22, "cache_limit_mb": 1024, "cache_used_bytes": 0})
    page.wait_for_selector("#engine-cache:enabled")
    assert values(page) == ("22", "17", "6", "1024")
    assert page.inner_text("#engine-status") == ""
    assert page.evaluate("document.activeElement.id") == "engine-cache"  # the keyboard stays where it was


def test_reopening_the_panel_does_not_end_the_wait(page, base_url, fake):
    fake.answers["save_settings"] = HOLD
    open_panel(page, base_url, fake)
    page.select_option("#engine-cache", "500")
    page.wait_for_function("() => fakeHeld.save_settings?.length === 1")
    read = len(asked(fake, "settings"))
    close_menu(page)
    open_engine(page)
    page.wait_for_timeout(200)
    assert all(page.is_disabled(field) for field in FIELDS)
    assert page.inner_text("#engine-status") == "Salvataggio..."
    assert len(asked(fake, "settings")) == read


def test_a_setting_that_is_not_saved_is_said(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["save_settings"] = fail
    open_panel(page, base_url, fake)
    page.select_option("#engine-depth", "18")
    page.wait_for_selector("#engine-status >> text=Errore nell'archivio dell'app: locked")
    assert values(page) == ("15", "17", "6", "")
    assert page.is_enabled("#engine-depth")


def test_engine_button_stays_disabled_without_the_limits(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["engine_limits"] = fail
    open_list(page, base_url, fake)
    page.wait_for_function("() => performance.getEntriesByType('navigation')[0].loadEventEnd")
    page.click("#btn-menu")
    assert page.is_disabled("#drawer [data-panel=engine-dialog]")
