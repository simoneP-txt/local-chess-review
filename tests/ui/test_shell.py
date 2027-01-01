"""What the two pages share: the bar, the drawer, the panels, the engine's state, theme, language and the window."""
import json
import re
from pathlib import Path

import pytest

from tests.ui import boards
from tests.ui.conftest import DESKTOP, HOLD, LANGS, LIMITS, PHONE, CoreError, choose_lang, choose_theme, close_menu, go_to, open_credits, open_engine, open_menu
from tests.ui.layout import SIZES, check
from tests.ui.test_free_board import ENDGAME, library, open_board, paste
from tests.ui.test_list_page import asked, card, month_list, month_shown, open_list, search
from tests.ui.test_moves import on, play, seen, start_review, tagged, tried
from tests.ui.test_pages_offline import PUZZLE
from tests.ui.test_review_page import analysis, explored, fail, held, open_review, progress, resolve
from tests.ui.test_texts import LANGS as ALL_LANGS

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

THEME = "document.documentElement.dataset.theme"
DOWN = {**LIMITS, "error": {"key": "error.engine", "params": {"detail": "boom"}}}
both_pages = pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])


def shown_state(page):
    """The engine's state in the wide bar, or in the drawer."""
    return page.locator("#btn-engine .engine-state" if page.is_visible("#btn-engine") else "#drawer .engine-state")


# ---------- theme ----------

def test_the_chosen_theme_holds_before_the_body_exists(page, base_url, fake):
    page.add_init_script("""localStorage.setItem("chessreview.theme", "dark");
        new MutationObserver((_, observer) => {
            if (!document.body) return;
            window.themeAtBody = document.documentElement.dataset.theme;
            observer.disconnect();
        }).observe(document, { childList: true, subtree: true });""")
    open_list(page, base_url, fake)
    assert page.evaluate("themeAtBody") == "dark"


@pytest.mark.parametrize("stored", [None, "{broken"], ids=["none", "broken"])
def test_the_theme_is_light_until_one_is_chosen(page, base_url, fake, stored):
    if stored:
        page.add_init_script(f'localStorage.setItem("chessreview.theme", "{stored}");')
    page.emulate_media(color_scheme="dark")
    open_list(page, base_url, fake)
    assert page.evaluate(THEME) == "light"
    assert page.evaluate("getTheme()") == "light"


def test_the_theme_follows_the_system_if_asked(page, base_url, fake):
    page.add_init_script('localStorage.setItem("chessreview.theme", "system");')
    page.emulate_media(color_scheme="light")
    open_list(page, base_url, fake)
    assert page.evaluate(THEME) == "light"
    assert page.evaluate("getTheme()") == "system"
    page.emulate_media(color_scheme="dark")
    page.wait_for_function(f"() => {THEME} === 'dark'")


@both_pages
def test_the_theme_is_chosen_from_the_menu_and_kept(page, base_url, fake):
    page.emulate_media(color_scheme="light")
    open_list(page, base_url, fake)
    choose_theme(page, "dark")
    assert page.evaluate(THEME) == "dark"
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(11, 30, 34)"
    page.reload()
    assert page.evaluate(THEME) == "dark"
    pressed = open_menu(page, "#btn-theme").locator("[data-theme-choice][aria-pressed=true]")
    expect(pressed).to_have_text("Scuro")


def test_without_a_storage_the_choices_last_as_long_as_the_page(page, base_url, fake):
    page.add_init_script("Object.defineProperty(window, 'localStorage', { get() { throw new Error('off'); } });")
    page.emulate_media(color_scheme="light")
    open_list(page, base_url, fake)
    assert page.evaluate(THEME) == "light"
    page.wait_for_selector("#welcome-dialog", state="visible")  # nothing says that it is not the first time
    close_menu(page)
    choose_theme(page, "dark")
    assert page.evaluate(THEME) == "dark"
    choose_lang(page, "en")
    expect(page.locator("#drawer [data-section=games]")).to_have_text("Games", use_inner_text=False)


# ---------- Android: the system bars and the larger text ----------

ANDROID_SIDE = """window.fontScale = %s; window.themes = [];
    window.android = { fontScale: () => fontScale, setTheme: (theme) => { themes.push(theme); } };"""


def android_page(browser, base_url, fake, width, scale):
    context = browser.new_context(viewport={"width": width, "height": 800}, is_mobile=True, has_touch=True, locale="it-IT")
    page = context.new_page()
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path="tests/ui/fake_core.js")
    page.add_init_script(ANDROID_SIDE % scale)
    fake.answers["recent_accounts"] = []
    page.goto(f"{base_url}/index.html")
    return page


@pytest.mark.parametrize("width, scale, expected", [(390, 1, 390), (390, 0.85, 390), (416, 1.3, 320), (520, 1.3, 400),
                                                    (360, 1.3, 320)])
def test_a_larger_text_lays_the_page_out_narrower(browser, base_url, fake, width, scale, expected):
    page = android_page(browser, base_url, fake, width, scale)
    assert page.evaluate("innerWidth") == pytest.approx(expected, abs=1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # a WebView, not this browser, lays out at 980 points a page that has a scale and no width
    assert page.locator("meta[name=viewport]").get_attribute("content").startswith("width=")
    page.context.close()


def test_the_text_size_is_read_again_when_the_page_comes_back(browser, base_url, fake):
    page = android_page(browser, base_url, fake, 520, 1)
    assert page.evaluate("innerWidth") == 520
    page.evaluate("fontScale = 1.3; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("() => innerWidth === 400")
    page.evaluate("fontScale = 1; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("() => innerWidth === 520")
    page.context.close()


def test_android_is_told_the_theme(browser, base_url, fake):
    page = android_page(browser, base_url, fake, 390, 1)
    assert page.evaluate("themes") == ["light"]
    page.evaluate("setTheme('dark')")
    assert page.evaluate("themes") == ["light", "dark"]
    page.reload()
    assert page.evaluate("themes") == ["dark"]
    page.context.close()


# ---------- language ----------

NEW = "if (!sessionStorage.seen) { sessionStorage.seen = 1; localStorage.removeItem('chessreview.welcomed'); }"
LIST = "Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'it-IT', 'en-US'] });"
SPANISH = "Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'es-419'] });"


def open_in(browser, base_url, fake, locale, before):
    """The list in a browser of `locale`; `before` runs after fake_core.js, that says the app was used before."""
    context = browser.new_context(locale=locale)
    page = context.new_page()
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path=Path(__file__).with_name("fake_core.js"))
    page.add_init_script(before)
    fake.answers["recent_accounts"] = []
    page.goto(f"{base_url}/index.html")
    return page


@pytest.mark.parametrize("locale, before, lang", [
    ("it-CH", NEW, "it"), ("en-US", NEW, "en"), ("pt-BR", NEW, "en"), ("pt-BR", NEW + LIST, "it"),
    ("es-MX", NEW, "es"), ("pt-BR", NEW + SPANISH, "es"), ("fr-CA", NEW, "fr"), ("de-AT", NEW, "de"),
    ("en-US", "", "it"),  # who used the app before, and never chose
    ("it-IT", "localStorage.setItem('chessreview.lang', 'en');", "en"),
    ("it-IT", NEW + "localStorage.setItem('chessreview.lang', 'toString');", "it"),
])
def test_the_language_of_the_first_time(browser, base_url, fake, locale, before, lang):
    page = open_in(browser, base_url, fake, locale, before)
    for _ in range(2):  # and it stays
        assert page.evaluate("[getCurrentLang(), localStorage['chessreview.lang'], document.documentElement.lang]") == [lang] * 3
        page.reload()
    page.context.close()


@both_pages
@pytest.mark.parametrize("lang, text, name", [("it", "Altre lingue", "Altre lingue"), ("en", "Other languages", "Other languages"),
                                              ("es", "Español", "Otros idiomas: Español"),
                                              ("fr", "Français", "Autres langues\u00a0: Français"),
                                              ("de", "Deutsch", "Weitere Sprachen: Deutsch")])
def test_the_third_button_says_the_language(page, base_url, fake, lang, text, name):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    open_list(page, base_url, fake)
    button = open_menu(page, "#btn-gear").locator("[data-panel=lang-dialog]")
    expect(button).to_have_text(text)
    expect(button).to_have_accessible_name(name)
    assert button.get_attribute("aria-label") == name  # the line above takes a hard space for a plain one
    expect(button).to_have_attribute("aria-pressed", str(lang not in ("it", "en")).lower())


@both_pages
def test_another_language_is_chosen_from_its_panel(page, base_url, fake):
    open_list(page, base_url, fake)
    open_menu(page, "#btn-gear").locator("[data-panel=lang-dialog]").press("Enter")
    panel = page.locator("#lang-dialog")
    expect(panel.get_by_role("heading")).to_have_text("Altre lingue")
    row = panel.locator("[data-lang-choice=es]")
    expect(row).to_have_attribute("lang", "es")
    row.press("Enter")
    expect(panel).to_be_hidden()
    assert page.evaluate("[getCurrentLang(), document.documentElement.lang]") == ["es", "es"]
    menu = open_menu(page, "#btn-gear")
    third = menu.locator("[data-panel=lang-dialog]")
    expect(third).to_have_text("Español")
    expect(third).to_have_attribute("aria-pressed", "true")
    expect(menu.locator("[data-lang-choice=it]")).to_have_attribute("aria-pressed", "false")
    expect(row).to_have_attribute("aria-pressed", "true")


def test_back_closes_only_the_panel_of_the_languages(page, base_url, fake):
    open_list(page, base_url, fake)
    open_menu(page, "#btn-gear").locator("[data-panel=lang-dialog]").click()
    page.evaluate("fakeBackButton()")
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert page.url.endswith("index.html")


@both_pages
def test_the_language_changes_without_a_reload(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(1, black_country=None, black_avatar=None, depths=[15])])
    fake.answers["players"] = [{"name": "beta", "country": "FR", "avatar": ""}]
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game >> text=🇫🇷")
    origin = page.evaluate("performance.timeOrigin")
    choose_lang(page, "en")
    assert page.evaluate("performance.timeOrigin") == origin
    assert page.evaluate("document.documentElement.lang") == "en"
    assert month_shown(page) == "December 2026"
    assert page.text_content("#found-title") == "1 game by alpha"
    assert "Win" in page.text_content(".game") and "Open" in page.text_content(".game")
    assert "🇫🇷" in page.inner_text(".game")  # what came after the list is still there
    assert page.get_attribute("#month-prev", "aria-label") == "Previous month"
    expect(page.locator("#filters button").first).to_have_text("All · 1")
    assert page.locator("#drawer [data-section=games]").text_content().strip() == "Games"
    assert len(asked(fake, "games")) == 1 and len(asked(fake, "players")) == 1
    choose_lang(page, "it")
    assert month_shown(page) == "Dicembre 2026"
    choose_lang(page, "es")
    assert month_shown(page) == "Diciembre 2026"  # without the "de" of Spanish: it does not fit a phone


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_the_language_changes_during_an_analysis(page, base_url, fake):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    progress(page, step="searching", done=31, total=50)
    page.wait_for_function("() => puzzleStep === 1")
    boards.tap(page, "e7"), boards.tap(page, "e5")
    page.wait_for_function("() => puzzleStep === 3")
    fen = page.evaluate("puzzleChess.fen()")
    origin = page.evaluate("performance.timeOrigin")
    choose_lang(page, "en")
    expect(shown_state(page)).to_have_text("Analyzing · 62%")
    expect(page.locator("#wait-count")).to_have_text("position 31 of 50")
    expect(page.locator("#wait-steps")).to_contain_text("Analyzing positions")
    expect(page.locator("#wait-facts")).to_have_text("December 24, 2026 · 10 min · Italian Game")
    expect(page.locator("#puzzle-title")).to_have_text("Right, go on")
    expect(page.locator("#puzzle-note")).to_have_text("Difficulty 1500")
    assert page.evaluate("puzzleChess.fen()") == fen
    progress(page, step="searching", done=40, total=50)
    expect(page.locator("#wait-count")).to_have_text("position 40 of 50")
    resolve(page, "analyze", analysis())
    expect(page.locator("#wait-end")).to_have_text("Analysis done", use_inner_text=True)
    assert page.evaluate("performance.timeOrigin") == origin
    assert len(asked(fake, "analyze")) == 1 and not asked(fake, "cancel_analysis")


def test_the_language_keeps_the_move_and_the_tried_ones(page, base_url, fake):
    fake.answers["explore"] = explored("blunder")
    start_review(page, base_url, fake, ply=2)
    play(page, "d2", "d4")
    assert tagged(page) == ("d4", "blunder")
    choose_lang(page, "en")
    expect(page.locator("#bar-title")).to_have_text("Review")
    expect(page.locator("#bar-subtitle")).to_have_text("vs beta")
    expect(page.locator(".move-row").first).to_contain_text(re.compile("Best|Excellent|Good|Book|Miss|Mistake|Blunder"))
    assert tried(page) == [["2. d4", "blunder"]]
    assert seen(page, "#coach-title") == "2. d4 is a blunder"
    assert page.evaluate("now.ply") == 2
    assert on(page, "d4") == ["white pawn"]
    assert len(asked(fake, "explore")) == 1
    page.click("#btn-back-nav")
    expect(page.locator("#summary-screen")).to_contain_text("Accuracy by phase")


def test_the_language_keeps_the_composed_position(page, base_url, fake):
    library(fake, [{"id": 1, "name": "alpha", "fen": ENDGAME, "black_view": False, "created_at": 0}])
    open_board(page, base_url, fake)
    paste(page, ENDGAME)
    choose_lang(page, "en")
    expect(page.locator("#fen")).to_have_value(ENDGAME)
    expect(page.locator("#bar-title")).to_have_text("Free board")
    expect(page.locator('#editor-squares [data-square="e1"]')).to_have_attribute("aria-label", "e1, the king, white")
    page.click("#btn-saved")
    expect(page.get_by_role("button", name="Delete alpha")).to_be_visible()


# ---------- bar, drawer and panels ----------

@pytest.mark.parametrize("how", ["Escape", "outside", "back button"])
def test_the_drawer_opens_and_closes(page, base_url, fake, how):
    fake.answers["puzzle"] = PUZZLE
    open_list(page, base_url, fake)
    page.click("#btn-menu")
    drawer = page.locator("#drawer")
    expect(drawer).to_be_visible()
    expect(page.locator("#drawer-elo")).to_have_text("Elo 1200")
    expect(drawer.locator("[aria-current]")).to_have_text("Partite")
    if how == "Escape":
        page.keyboard.press("Escape")
    elif how == "outside":
        page.mouse.click(380, 700)
    else:
        page.evaluate("fakeBackButton()")
    expect(drawer).to_be_hidden()
    expect(page.locator("#btn-menu")).to_be_focused()


@both_pages
@pytest.mark.parametrize("how", ["Escape", "outside", "close button", "back button"])
def test_a_panel_closes_and_gives_the_keyboard_back(page, base_url, fake, how):
    open_list(page, base_url, fake)
    open_engine(page)
    panel = page.locator("#engine-dialog")
    box = panel.bounding_box()
    page.mouse.click(box["x"] + 30, box["y"] + 40)  # inside: it stays
    expect(panel).to_be_visible()
    if how == "Escape":
        page.keyboard.press("Escape")
    elif how == "outside":
        page.mouse.click(5, 100)
    elif how == "close button":
        panel.locator(".sheet-close").click()
    else:
        page.evaluate("fakeBackButton()")
    expect(panel).to_be_hidden()
    expect(page.locator("#btn-engine" if page.is_visible("#btn-engine") else "#btn-menu")).to_be_focused()


@both_pages
def test_a_drag_that_ends_outside_keeps_the_panel(page, base_url, fake):
    open_list(page, base_url, fake)
    open_credits(page)
    text = page.locator("#credits-dialog p").first.bounding_box()
    page.mouse.move(text["x"] + 40, text["y"] + 10)
    page.mouse.down()
    page.mouse.move(5, 100)
    page.mouse.up()
    expect(page.locator("#credits-dialog")).to_be_visible()


def test_the_panels_have_the_text_of_the_page(page, base_url, fake):
    open_list(page, base_url, fake)
    sizes = page.locator("dialog").evaluate_all("dialogs => dialogs.map((el) => getComputedStyle(el).fontSize)")
    assert set(sizes) == {"16px"}


def test_a_screen_makes_a_panel_of_its_own(page, base_url, fake):
    open_list(page, base_url, fake)
    page.evaluate("""() => {
        document.body.insertAdjacentHTML("beforeend",
            `<dialog class="sheet narrow" id="own" data-i18n-label="menu.puzzles">${sheetHead(heading("menu.puzzles"))}</dialog>`);
        applyI18nToDom();
        openPanel(byId("own"), byId("btn-menu"));
    }""")
    panel = page.get_by_role("dialog", name="Puzzle")
    expect(panel.get_by_role("heading")).to_have_text("Puzzle")
    panel.get_by_role("button", name="Chiudi").click()
    expect(panel).to_be_hidden()


def test_the_back_button_closes_only_the_panel(page, base_url, fake):
    start_review(page, base_url, fake)
    open_engine(page)
    page.evaluate("fakeBackButton()")
    expect(page.locator("#engine-dialog")).to_be_hidden()
    expect(page.locator("#moves")).to_be_visible()
    page.evaluate("fakeBackButton()")
    expect(page.locator("#summary-screen")).to_be_visible()


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_a_panel_drops_from_its_button_and_follows_the_window(page, base_url, fake):
    open_list(page, base_url, fake)
    open_engine(page)
    button, panel = (page.locator(at).bounding_box() for at in ("#btn-engine", "#engine-dialog"))
    assert panel["y"] == pytest.approx(button["y"] + button["height"] + 8, abs=1)
    assert panel["x"] + panel["width"] == pytest.approx(button["x"] + button["width"], abs=1)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function("""() => {
        const { left, bottom } = document.querySelector("#engine-dialog").getBoundingClientRect();
        return left === 0 && bottom === 844;  // from the bottom
    }""")


@both_pages
def test_the_menu_leads_everywhere(page, base_url, fake):
    fake.answers["puzzle"] = PUZZLE
    library(fake)
    open_list(page, base_url, fake)
    go_to(page, "puzzles")
    page.wait_for_url("**/review.html")
    expect(page.locator("#puzzles .puzzle-card")).to_be_visible()
    assert page.locator("[aria-current]").evaluate_all("links => links.map((a) => a.dataset.section)") == ["puzzles", "puzzles"]
    go_to(page, "board")
    expect(page.locator("#editor")).to_be_visible()
    go_to(page, "games")
    page.wait_for_url("**/index.html")


@pytest.mark.parametrize("page", [DESKTOP], indirect=True)
def test_in_a_game_the_whole_bar_shows_the_way_back_to_the_list(page, base_url, fake):
    arrow = page.locator("#bar [data-section=games] .icon-back")
    start_review(page, base_url, fake)
    expect(arrow).to_be_visible()
    page.click("#btn-tab-summary")
    expect(arrow).to_be_visible()
    arrow.click()
    page.wait_for_url("**/index.html")
    expect(arrow).to_be_hidden()


@pytest.mark.parametrize("page", [*SIZES, (940, 660), (2560, 1400)], indirect=True, ids=lambda size: "x".join(map(str, size)))
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("windows", [False, True], ids=["", "windows"])
def test_the_bar_stays_on_one_line(page, base_url, fake, lang, windows):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    if windows:
        page.add_init_script("Object.defineProperty(navigator, 'userAgent', { value: 'Windows' });")
    touch = 36 if windows else 48  # a window with those buttons is used with a mouse
    open_list(page, base_url, fake)
    page.evaluate("""() => {
        document.querySelector("main").hidden = true;  // only the bar
        setAnalysis(100);
    }""")
    assert check(page, touch=touch) == []
    page.evaluate("""name => setBar({ section: "games", title: t("moves.bar"), subtitle: name, back() {}, arrow: true, more: [],
                                     flip() {} })""", "Abcdefghij" * 3)
    assert check(page, touch=touch) == []
    assert page.evaluate("""() => {
        const bar = document.getElementById("bar").getBoundingClientRect();
        return [...document.querySelectorAll("#bar > *, #bar nav > *")].filter((el) => el.getClientRects().length)
            .every((el) => el.getBoundingClientRect().bottom <= bar.bottom);
    }""")
    assert page.evaluate("""() => ["summary.bar", "moves.bar"].filter((key) => {
        const title = document.getElementById("bar-title");
        title.textContent = t(key);
        return title.scrollWidth > title.clientWidth;
    })""") == []  # the whole title, not its dots


@pytest.mark.parametrize("page", [*SIZES, (940, 660), (2560, 1400)], indirect=True, ids=lambda size: "x".join(map(str, size)))
@pytest.mark.parametrize("lang", LANGS)
def test_the_drawer_and_the_panels_fit_every_window(page, base_url, fake, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["puzzle"] = PUZZLE
    fake.answers["engine_limits"] = DOWN
    start_review(page, base_url, fake)
    page.evaluate("""() => setBar({ section: "games", title: "x", back() {}, arrow: true,
                                    more: [{ key: "board.save", icon: "copy", run() {} }] })""")
    for dialog in page.locator("dialog").all():
        page.evaluate("dialog => openPanel(dialog, document.querySelector('#bar button:not([hidden], [disabled])'))",
                      dialog.element_handle())
        assert check(page) == [], dialog.get_attribute("id")
        page.keyboard.press("Escape")


def test_the_state_of_an_engine_down_does_not_cover_its_name(page, base_url, fake):
    fake.answers["engine_limits"] = DOWN
    page.set_viewport_size({"width": 320, "height": 640})
    open_list(page, base_url, fake)
    page.click("#btn-menu")
    row = page.locator("#drawer [data-panel=engine-dialog]")
    cut = {}
    for lang in ALL_LANGS:
        page.evaluate("lang => setLang(lang)", lang)
        expect(row.locator(".drawer-note")).to_have_text(page.evaluate("t('engine.down')"))
        # how far the name, which does not shrink its letters, goes over the state
        cut[lang] = row.evaluate("""row => { const [name, state] = row.querySelectorAll("span");
            return name.getBoundingClientRect().left + name.scrollWidth - state.getBoundingClientRect().left; }""")
    assert all(over <= 0 for over in cut.values()), cut


def test_the_more_menu_of_a_screen(page, base_url, fake):
    open_list(page, base_url, fake)
    page.evaluate("""() => {
        window.ran = [];
        setBar({ section: "games", title: "x", arrow: true, back: () => ran.push("back"), flip: () => ran.push("flip"), more: [
            { key: "board.save", icon: "copy", run: () => ran.push("one") },
            { key: "board.clear", icon: "copy", run: () => ran.push("two"), disabled: true }] });
    }""")
    page.click("#btn-more")
    items = page.locator("#more-items button")
    expect(items).to_have_text(["Salva", "Svuota"])
    expect(items.nth(1)).to_be_disabled()
    items.first.click()
    expect(page.locator("#more-dialog")).to_be_hidden()
    page.click("#btn-bar-flip")
    page.click("#btn-back-nav")
    assert page.evaluate("ran") == ["one", "flip", "back"]
    expect(page.locator("#btn-menu")).to_be_hidden()


@both_pages
@pytest.mark.parametrize("open_page, lang, name", [(open_list, "it", "Dammi un feedback"), (open_board, "en", "Give feedback")], ids=["games", "board"])
def test_the_menu_asks_for_feedback(page, base_url, fake, open_page, lang, name):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["give_feedback"] = None
    open_page(page, base_url, fake)
    menu = open_menu(page, "#btn-gear")
    menu.get_by_role("button", name=name).click()
    expect(menu).to_be_hidden()
    [sent] = asked(fake, "give_feedback")
    assert sent["lang"] == lang and sent["system"].startswith("Windows")


@both_pages
def test_feedback_without_a_browser_says_the_address(page, base_url, fake):
    def give_feedback(args):
        raise CoreError("error.browser", url="https://example.test/")
    fake.answers["give_feedback"] = give_feedback
    open_board(page, base_url, fake)
    menu = open_menu(page, "#btn-gear")
    button = menu.locator("[data-feedback]")
    button.click()
    expect(button).to_contain_text("https://example.test/")
    assert check(page) == []
    fake.answers["give_feedback"] = None
    button.click()
    expect(menu).to_be_hidden()
    expect(open_menu(page, "#btn-gear").locator("[data-feedback]")).to_have_text("Dammi un feedback")


# ---------- the state of the engine ----------

@both_pages
def test_an_engine_that_does_not_start_says_why(page, base_url, fake):
    fake.answers["engine_limits"] = DOWN
    fake.answers["explore"] = fail("error.engine", detail="boom")
    start_review(page, base_url, fake)
    expect(page.locator("#btn-engine .engine-state")).to_have_text("Non parte")
    open_engine(page)
    expect(page.locator("#engine-title")).to_have_text("Non parte")
    expect(page.locator("#engine-error")).to_have_text("Stockfish si è fermato con un errore: boom")
    page.keyboard.press("Escape")
    fake.answers["engine_limits"] = LIMITS
    fake.answers["explore"] = explored()
    play(page, "d2", "d4")  # the engine starts: the page asks again by itself
    expect(page.locator("#btn-engine .engine-state")).to_have_text("Pronto")
    expect(page.locator("#engine-error")).to_have_text("")


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_the_bar_follows_the_analysis(page, base_url, fake):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    expect(shown_state(page)).to_have_text("In analisi · 0%")
    progress(page, step="searching", done=31, total=50)
    expect(shown_state(page)).to_have_text("In analisi · 62%")
    open_engine(page)
    page.wait_for_function("() => document.getElementById('engine-used').textContent")
    page.wait_for_timeout(100)
    fields = page.locator("#engine-dialog select")
    assert fields.count() == 4 and all(field.is_disabled() for field in fields.all())
    states = len(asked(fake, "engine_limits"))
    resolve(page, "analyze", analysis())
    expect(shown_state(page)).to_have_text("Pronto")
    assert all(field.is_enabled() for field in fields.all())
    assert len(asked(fake, "engine_limits")) == states + 1
    progress(page, step="searching", done=50, total=50)  # the channel may come after the answer
    expect(shown_state(page)).to_have_text("Pronto")


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_a_failed_analysis_frees_the_panel(page, base_url, fake):
    fake.answers["analyze"] = fail("error.engine", detail="boom")
    fake.answers["engine_limits"] = DOWN
    open_review(page, base_url, fake)
    expect(page.locator("#wait-note")).to_contain_text("boom")
    expect(shown_state(page)).to_have_text("Non parte")
    open_engine(page)
    page.wait_for_selector("#engine-depth:enabled")


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
@pytest.mark.parametrize("section", ["puzzles", "board"])
def test_leaving_an_analysis_from_the_menu_cancels_it(page, base_url, fake, section):
    fake.answers["analyze"] = HOLD
    library(fake)
    open_review(page, base_url, fake)
    held(page, "analyze")
    assert not asked(fake, "cancel_analysis")
    # the init script of open_review would open the game again
    page.add_init_script(f"sessionStorage.review = {json.dumps(json.dumps({section: True}))};")
    go_to(page, section)
    page.wait_for_selector(f"#{ {'puzzles': 'puzzles', 'board': 'editor'}[section] }", state="visible")
    assert asked(fake, "cancel_analysis") == [{}]


def test_a_saved_review_cancels_what_was_running(page, base_url, fake):
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#summary-screen")).to_be_visible()
    assert asked(fake, "cancel_analysis") == [{}]


# ---------- the window of Windows ----------

@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_the_window_buttons_of_windows(page, base_url, fake):
    open_list(page, base_url, fake)
    for name in ("Riduci", "Ingrandisci", "Chiudi"):
        page.locator("#bar").get_by_role("button", name=name, exact=True).click()
    assert page.evaluate("fakeWindow.calls") == ["minimize", "toggleMaximize", "close"]
    page.mouse.move(700, 500)
    page.evaluate("document.getElementById('window-max').classList.add('is-hovered')")  # what the native side does
    assert page.evaluate("getComputedStyle(document.getElementById('window-max')).backgroundColor") == "rgb(21, 92, 104)"
    page.evaluate("fakeWindow.resize(true)")
    expect(page.locator("#window-max")).to_have_attribute("aria-label", "Ripristina")
    choose_lang(page, "en")
    expect(page.locator("#window-max")).to_have_attribute("aria-label", "Restore")
    page.evaluate("fakeWindow.resize(false)")
    expect(page.locator("#window-max")).to_have_attribute("aria-label", "Maximize")


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_the_window_buttons_work_with_a_panel_open(page, base_url, fake):
    open_list(page, base_url, fake)
    for name in ("min", "close"):
        open_engine(page)
        at = page.locator(f"#window-{name}").bounding_box()
        page.mouse.click(at["x"] + 10, at["y"] + 10)
        expect(page.locator("#engine-dialog")).to_be_hidden()
    assert page.evaluate("fakeWindow.calls") == ["minimize", "close"]


def test_a_phone_has_no_window_buttons(page, base_url, fake):
    open_list(page, base_url, fake)
    assert page.locator(".window-button").count() == 0


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_a_browser_on_windows_has_no_window_buttons(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    page.add_init_script("delete window.__TAURI__.window")  # as in the web-app
    open_list(page, base_url, fake)
    expect(page.locator("#btn-engine")).to_be_enabled()
    assert page.locator(".window-button").count() == 0 and not errors


# ---------- the texts all the screens share ----------

def test_numbers_moves_and_flags(page, base_url, fake):
    open_list(page, base_url, fake)
    assert page.evaluate("[formatNumber(2.61, 1), formatNumber(-1240, 0)]") == ["2,6", "-1240"]
    assert page.evaluate("sanHtml('Nxf3+')") == \
        '<span aria-hidden="true">♞</span><span class="sr-only">cavallo </span>xf3+'
    assert page.evaluate("sanHtml('O-O')") == "O-O"
    assert page.evaluate("sanHtml('exd8=Q#')").startswith("exd8=<span")
    assert 'aria-label="Italia"' in page.evaluate("flagHtml('IT')")
    assert page.evaluate("['XE', 'XA', 'ZZ', '', null, '<b>', 'QQ'].map(flagHtml)") == [""] * 7
    assert "🇽🇰" in page.evaluate("flagHtml('XK')")
    choose_lang(page, "en")
    assert page.evaluate("formatNumber(2.61, 1)") == "2.6"


def test_every_class_has_its_tag(page, base_url, fake):
    open_list(page, base_url, fake)
    page.evaluate("document.body.insertAdjacentHTML('beforeend', CLASSES.map(({ cls }) => tagHtml(cls)).join('') + tagHtml('pending'))")
    names = ["Brillante", "Ottima", "Migliore", "Eccellente", "Buona", "Teoria", "Forzata", "Imprecisione", "Errore",
             "Occasione mancata", "Svista", "In calcolo"]
    tags = page.locator(".tag")
    assert [tag.get_attribute("aria-label") for tag in tags.all()] == names
    assert all(tag.get_attribute("role") == "img" for tag in tags.all())
    assert tags.nth(10).evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(191, 39, 28)"
