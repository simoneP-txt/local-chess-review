"""The summary of a game: facts, players, classes, chart, key moments, and what one does with the game."""
import copy

import pytest

from tests.ui.conftest import DESKTOP, PHONE, CoreError, choose_lang
from tests.ui.test_list_page import asked
from tests.ui.test_review_page import analysis, open_review, pgn

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

both_sizes = pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
desktop = pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])

LONG_NAMES = {"white": "a" * 30, "black": "W" * 30}
WHITE_CHANCE = [54, 53, 55, 54, 55, 54, 53, 55, 56, 54, 55, 52, 54, 53, 56, 55, 57, 55, 56, 54, 56, 53, 47, 49, 46, 48,
                45, 58, 57, 59, 58, 57, 60, 58, 62, 61, 69, 68, 70, 69, 71, 70, 78, 77, 79, 78, 80, 79, 81, 79, 76, 79,
                66, 68, 65, 67, 66, 69, 70, 68, 71, 88, 89, 90, 89, 91, 92, 93, 92, 94, 95, 96, 97, 98, 99, 100]
KEY_MOVES = {27: ("mistake", "Qd7"), 36: ("brilliant", "Bxf7+"), 42: ("great", "Re1"), 52: ("mistake", "Rd3"),
             61: ("blunder", "Nc4")}
COUNTS = {"brilliant": (1, 0), "great": (2, 0), "best": (14, 11), "excellent": (8, 7), "good": (4, 6), "book": (5, 4),
          "forced": (1, 2), "inaccuracy": (2, 3), "mistake": (1, 2), "miss": (0, 1), "blunder": (0, 2)}
SHUFFLE = pgn(" ".join(f"{n}. Nf3 Nf6 {n + 1}. Ng1 Ng8" for n in range(1, 38, 2)))  # 38 moves


def drawn_game():
    """The game of the drawing: an invented analysis, on moves that can be played."""
    result = copy.deepcopy(analysis(SHUFFLE))
    for i, (move, point, chance) in enumerate(zip(result["moves"], result["wp_series"], WHITE_CHANCE)):
        cls, move["san"] = KEY_MOVES.get(i, ("good", move["san"]))
        move["classification"] = point["classification"] = cls
        point["wp_white"] = chance
        move["phase"] = "opening" if i < 20 else "middlegame" if i < 58 else "endgame"
    result["headers"]["Result"] = "1-0"
    result["opening"] = {"eco": "C50", "name": "Italian Game: Giuoco Pianissimo, Normal"}
    result["accuracy"] = {"white": 86.3, "black": 74.1}
    result["performance_elo"] = {"white": 1496, "black": 1436}
    result["move_counts"] = {color: {cls: count[i] for cls, count in COUNTS.items()}
                             for i, color in enumerate(("white", "black"))}
    labels = {"opening": ("excellent", "good"), "middlegame": ("excellent", "inaccuracy"), "endgame": ("best", "mistake")}
    result["phases"] = {phase: {color: {"label": label, "mean_drop": 0.01, "moves": 5}
                                for color, label in zip(("white", "black"), pair)} for phase, pair in labels.items()}
    return result


def empty_game():
    """A game with no moves, as the core gives it."""
    return {**analysis(pgn("")), "opening": None}


def open_summary(page, base_url, fake, result=None, depth=15, **fields):
    result = result or drawn_game()
    fake.answers.setdefault("saved_review", {"depth": depth, "analysis": result})
    open_review(page, base_url, fake, SHUFFLE, depth=None,
                **{"white": "marta_rossi", "black": "torre_a1", "white_rating": 1251, "black_rating": 1268, **fields})
    page.wait_for_selector("#summary-screen")


def facts(page):
    return " ".join(page.locator("#summary-facts").inner_text().split())


def text(page, selector):
    return page.locator(selector).inner_text()


def choose_again(page):
    """Opens "Rianalizza", from its button or from the ⋯ menu."""
    if page.is_visible("#btn-again"):
        page.click("#btn-again")
    else:
        page.click("#btn-more")
        page.locator("#more-items button").nth(1).click()
    page.wait_for_selector("#again-dialog", state="visible")


def test_a_saved_review_opens_on_the_summary(page, base_url, fake):
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#summary-screen")).to_be_visible()
    expect(page.locator("#loading")).to_be_hidden()
    expect(page.locator("#summary-white-name")).to_have_text("alpha")
    expect(page.locator("#summary-white-meta")).to_contain_text("1510")
    expect(page.locator("#bar-title")).to_have_text("Riepilogo")
    expect(page.locator("#summary-title .summary-narrow")).to_have_text("contro beta")
    assert asked(fake, "saved_review") == [{"id": 1}]
    assert not asked(fake, "analyze") and not asked(fake, "puzzle") and not asked(fake, "players")


@desktop
def test_the_facts_of_the_game(page, base_url, fake):
    open_summary(page, base_url, fake)
    assert " ".join(text(page, "#summary-title").split()) == "marta_rossi contro torre_a1"
    assert facts(page) == ("24 dicembre 2026 · 10 min · Italian Game: Giuoco Pianissimo, Normal · 38 mosse · 1-0")
    assert text(page, "#summary-white-accuracy") == "86,3" and text(page, "#summary-black-elo") == "1436"
    assert page.locator("#summary-white .summary-own-phases dd").all_inner_texts() == ["Eccellente", "Eccellente", "Migliore"]
    choose_lang(page, "en")
    assert " ".join(text(page, "#summary-title").split()) == "marta_rossi vs torre_a1"
    assert text(page, "#summary-white-accuracy") == "86.3"
    assert facts(page).endswith("38 moves · 1-0")


def test_the_phone_has_the_short_facts_and_the_phases_under_the_chart(page, base_url, fake):
    open_summary(page, base_url, fake, user_color="black")
    assert " ".join(text(page, "#summary-title").split()) == "contro marta_rossi"
    assert facts(page) == "24 dic · Italian Game: Giuoco Pianissimo, Normal · 1-0"
    first = page.locator(".summary-phase").first
    assert first.inner_text().split() == ["Apertura", "mosse", "1–10", "Eccellente", "Buona"]


@both_sizes
def test_all_the_classes_are_listed_in_order(page, base_url, fake):
    open_summary(page, base_url, fake)
    rows = page.locator("#summary-counts tr")
    assert rows.count() == 11
    names = ["Brillante", "Ottima", "Migliore", "Eccellente", "Buona", "Teoria", "Forzata", "Imprecisione", "Errore",
             "Occasione mancata", "Svista"]
    for row, name, (white, black) in zip(rows.all(), names, COUNTS.values()):
        assert row.locator("th").inner_text().strip().endswith(name)
        assert row.locator("td").all_inner_texts() == [str(white), str(black)]


@both_sizes
def test_the_way_into_the_moves(page, base_url, fake):
    open_summary(page, base_url, fake)

    def back(ply):
        expect(page.locator("#moves")).to_be_visible()
        assert page.evaluate("currentPly") == ply
        assert page.evaluate("scrollY") == 0
        page.evaluate("fakeBackButton()")
        expect(page.locator("#summary-screen")).to_be_visible()
    page.click("#btn-start-review")
    back(0)
    if page.is_visible("#btn-tab-moves"):
        page.click("#btn-tab-moves")
        back(0)
        moments = page.locator(".moments-row button")
    else:
        page.click(".moments-list summary")
        moments = page.locator(".moments-list button")
    assert moments.count() == 5
    moments.nth(1).click()
    back(37)
    page.evaluate("new Promise((done) => requestAnimationFrame(() => setTimeout(done)))")  # the chart shown again is drawn again
    plot = page.locator(".trend-plot")
    plot.scroll_into_view_if_needed()
    width, height = (plot.bounding_box()[side] for side in ("width", "height"))
    plot.click(position={"x": width - 6, "y": height / 2})
    back(76)


def test_a_game_without_key_moments_has_no_box_for_them(page, base_url, fake):
    open_summary(page, base_url, fake, empty_game())
    assert page.locator(".moments-list").is_hidden() and page.locator(".moments-row").is_hidden()


@both_sizes
def test_a_bare_game(page, base_url, fake):
    """No moves, opening, date, ratings or time control, and not finished."""
    result = empty_game()
    open_summary(page, base_url, fake, result, ended_at=0, white_rating=None, black_rating=None, time_control="",
                 time_class="", white_country="", black_country="")
    assert facts(page) == ("0 mosse · Non finita" if page.is_visible("#btn-copy") else "Non finita")
    for color in ("white", "black"):
        assert text(page, f"#summary-{color}-accuracy") == text(page, f"#summary-{color}-elo") == "–"
        assert text(page, f"#summary-{color}-meta").strip() == "–"
    assert page.locator("#summary-counts .none").count() == 22
    phases = page.locator(".summary-own-phases dd" if page.is_visible("#btn-copy") else ".summary-side")
    assert phases.count() == 6
    for phase in phases.all():
        assert phase.inner_text().split() == ["–", "Non", "giocata"]  # the words are for the screen reader
        assert phase.locator("[aria-hidden]").inner_text() == "–"
    page.click("#btn-start-review")
    expect(page.locator("#moves")).to_be_visible()


@desktop
def test_one_move_is_singular(page, base_url, fake):
    open_summary(page, base_url, fake, analysis(pgn("1. e4")))
    assert "· 1 mossa ·" in facts(page)
    assert text(page, "#summary-black-accuracy") == "–" != text(page, "#summary-white-accuracy")


@both_sizes
@pytest.mark.parametrize("site", ["chesscom", "lichess"])
def test_the_note_names_the_scale_only_for_lichess(page, base_url, fake, site):
    open_summary(page, base_url, fake, site=site)
    page.locator("#summary-black").get_by_role("button").click()
    note = page.locator("#elo-note")
    expect(note).to_be_visible()
    expect(note).to_contain_text("Parte dal tuo Elo e conta la precisione.")
    assert ("È sulla scala di Chess.com." in note.inner_text()) == (site == "lichess")
    page.keyboard.press("Escape")
    expect(page.locator("#summary-black").get_by_role("button")).to_be_focused()


@both_sizes
def test_a_deeper_analysis_starts_from_here(page, base_url, fake):
    open_summary(page, base_url, fake, depth=15)
    choose_again(page)
    expect(page.locator("#again-depth")).to_have_text("Analizzata a profondità 15.")
    expect(page.locator("#again-new")).to_have_value("18")
    assert page.locator("#again-new option").all_inner_texts() == [str(depth) for depth in range(16, 23)]
    page.select_option("#again-new", "20")
    page.click("#btn-again-start")
    page.wait_for_selector("#waiting", state="visible")
    page.wait_for_function("analysis !== null")
    assert [(args["id"], args["depth"]) for args in asked(fake, "analyze")] == [(1, 20)]
    assert page.evaluate("JSON.parse(sessionStorage.review)") == {"id": 1, "account": "alpha", "depth": 20}


@both_sizes
@pytest.mark.parametrize("depth, proposed", [(20, "22"), (21, "22"), (22, None)])
def test_the_deepest_analysis_is_22(page, base_url, fake, depth, proposed):
    open_summary(page, base_url, fake, depth=depth)
    if proposed:
        choose_again(page)
        return expect(page.locator("#again-new")).to_have_value(proposed)
    if page.is_visible("#btn-more"):
        page.click("#btn-more")
        return expect(page.locator("#more-items button").nth(1)).to_be_disabled()
    expect(page.locator("#btn-again")).to_be_disabled()


@both_sizes
@pytest.mark.parametrize("way", ["clipboard", "old command", "refused"])
def test_copying_the_pgn(page, base_url, fake, way):
    open_summary(page, base_url, fake)
    page.evaluate("""(way) => {
        window.copied = [];
        navigator.clipboard.writeText = async (text) => {
            if (way !== "clipboard") throw new Error("no");
            copied.push(text);
        };
        document.execCommand = (command) => {
            if (way === "refused") return false;
            copied.push(document.activeElement.value);
            return command === "copy";
        };
    }""", way)
    if page.is_visible("#btn-copy"):
        page.click("#btn-copy")
        told = page.locator("#btn-copy")
    else:
        page.click("#btn-more")
        page.locator("#more-items button").first.click()
        told = page.locator("#copy-status")
        expect(told).to_be_visible()
    expect(told).to_have_text("Copia non riuscita" if way == "refused" else "Copiato")
    assert page.evaluate("copied") == ([] if way == "refused" else [SHUFFLE])
    assert page.locator("textarea").count() == 0
    page.clock.run_for(2100)
    expect(told).to_have_text("Copia PGN" if page.is_visible("#btn-copy") else "")


def test_the_old_way_to_copy_leaves_the_page_where_it_is(page, base_url, fake):
    open_summary(page, base_url, fake)
    page.focus("#btn-more")  # where the menu leaves the keyboard
    page.evaluate("""() => {
        navigator.clipboard.writeText = async () => { throw new Error("no"); };
        scrollTo({ top: 500, behavior: 'instant' });  // Bootstrap makes it smooth
        return copyPgn();
    }""")
    expect(page.locator("#btn-more")).to_be_focused()
    page.wait_for_timeout(600)  # a smooth scroll of the page would be over
    assert page.evaluate("scrollY") == 500


def test_missing_profiles_are_asked_for(page, base_url, fake):
    fake.answers["players"] = [{"name": "Torre_A1", "country": "FR", "avatar": ""}]
    open_summary(page, base_url, fake, black_country=None, black_avatar=None)
    expect(page.locator("#summary-black .flag")).to_have_attribute("aria-label", "Francia")
    assert asked(fake, "players") == [{"site": "chesscom", "names": ["torre_a1"]}]


def test_the_summary_stays_when_the_profiles_do_not_come(page, base_url, fake):
    def refuse(args):
        raise CoreError("error.offline")
    fake.answers["players"] = refuse
    open_summary(page, base_url, fake, white_country=None, white_avatar=None)
    page.wait_for_function("document.querySelector('#summary-white .avatar').textContent === 'M'")
    assert page.locator("#summary-white .flag").count() == 0


@both_sizes
def test_long_names_and_names_with_html(page, base_url, fake):
    open_summary(page, base_url, fake, white="W" * 30, black='<img src=x onerror="alert(1)">')
    assert page.locator('#summary img[src="x"]').count() == 0
    expect(page.locator("#summary-black-name")).to_have_text('<img src=x onerror="alert(1)">')
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("page", [(1040, 800), (1440, 900)], indirect=True, ids=["1040", "1440"])
@pytest.mark.parametrize("long", ["white", "black"])
def test_a_long_name_leaves_the_short_one_whole(page, base_url, fake, long):
    open_summary(page, base_url, fake, **{"white": "torre_a1", "black": "torre_a1", long: "W" * 30})
    names = page.locator("#summary-title .summary-wide .cut")
    cut = [name.evaluate("el => el.scrollWidth > el.clientWidth") for name in names.all()]
    assert cut == [long == "white", long == "black"]


@desktop
def test_the_elo_row_keeps_to_the_padding(page, base_url, fake):
    open_summary(page, base_url, fake)
    for width in (1040, 1100, 1150, 1160, 1280):
        page.set_viewport_size({"width": width, "height": 800})
        meter, about = (page.locator(f"#summary-white {at}").bounding_box() for at in (".summary-meter", ".summary-elo .button"))
        assert about["x"] + about["width"] <= meter["x"] + meter["width"] + 0.5, width


def test_the_language_keeps_the_open_list(page, base_url, fake):
    open_summary(page, base_url, fake)
    page.click(".moments-list summary")
    choose_lang(page, "en")
    expect(page.locator(".moments-list button").first).to_contain_text("Mistake")
    assert page.locator(".trend svg").get_attribute("aria-label") == "White's chance to win, move by move"
    page.click("#btn-start-review")
    choose_lang(page, "it")
    page.evaluate("fakeBackButton()")
    expect(page.locator(".moments-list button").first).to_contain_text("Errore")
