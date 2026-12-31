"""The review move by move of app/ui/, and the moves tried from there, on the fake core."""
import copy
import json

import pytest

from tests.ui.boards import center, click_last_move, drag, effects, king, pieces, settle, squares, tap, turned, watch_effects
from tests.ui.conftest import (BROWSER, DESKTOP, HOLD, PHONE, SIDEWAYS, choose_lang, close_menu, open_engine)
from tests.ui.test_list_page import asked
from tests.ui.test_review_page import (GAME, SETTINGS, SETTINGS_SENT, analysis, box, explored, fail, held, open_review, pgn,
                                       reject, resolve)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

BOARD = "#board"
both_sizes = pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
desktop = pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])

FEN_GAME = pgn("1. e4 Kd7 2. e5", "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
BLACK_FEN_GAME = pgn("1... e5 2. Kd2 Kd7", "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1")
CAPTURES = pgn("1. e4 d5 2. exd5 Qxd5 3. Nc3")
MATE = pgn("1. f3 e5 2. g4 Qh4#")
UNDERPROMOTION_GAME = pgn("1. h4 g5 2. hxg5 Nf6 3. g6 Rg8 4. gxh7 a6 5. hxg8=N")

DRAWN = pgn("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d3 a6 6. O-O Ba7 7. Re1 O-O 8. Bb3 d6 9. h3 h6 10. Nbd2 Re8 "
            "11. Nf1 Be6 12. Bc2 d5 13. exd5 Bxd5 14. Ng3 {[%clk 0:06:41]} e4 {[%clk 0:05:58]} 15. dxe4 Bc4 16. Bd2 Bb6 "
            "17. Nf5 Ne7 18. Nxe7+ Qxe7 19. Nd4 Rad8")
MISTAKE = 28  # the ply of 14… e4
CLASSES = ["book"] * 16 + ["good", "best", "best", "excellent", "excellent", "best", "good", "best", "forced", "best",
                           "excellent", "mistake", "best", "excellent", "best", "best", "excellent", "good", "best", "best",
                           "good", "best"]


def drawn_game():
    """The game of the drawing: invented, with an invented analysis."""
    result = copy.deepcopy(analysis(DRAWN))
    for i, (move, point, cls) in enumerate(zip(result["moves"], result["wp_series"], CLASSES, strict=True)):
        cp = [262, 240][i % 2] if i >= MISTAKE - 1 else [-5, 12, 20][i % 3]
        white = [.51, .49, .53][i % 3] if i < MISTAKE - 1 else .69 + .01 * (i % 3)
        move |= {"classification": cls, "eval_white_cp": cp, "wp_white_after": white}
        point |= {"classification": cls, "wp_white": round(100 * white, 1)}
    result["moves"][MISTAKE - 1] |= {
        "best_move_uci": "d8d6", "best_move_san": "Qd6", "wp_drop": 0.18, "is_best": False,
        "pv_uci": ["d8d6", "f3h4", "c6e7", "c1e3", "a7e3", "e1e3"],
        "pv_after_uci": ["d3e4", "d5c4", "c1d2", "a7b6", "g3f5", "c6e7"]}
    result["headers"]["Result"] = "1-0"
    result["opening"] = {"eco": "C50", "name": "Italian Game: Giuoco Pianissimo, Normal"}
    result["accuracy"] = {"white": 86.3, "black": 74.1}
    return result


def start_review(page, base_url, fake, game=GAME, ply=0, result=None, **fields):
    """Opens the review of this game at this ply, as "Riprendi revisione" does."""
    fake.answers.setdefault("saved_review", {"depth": 15, "analysis": result or analysis(game)})
    open_review(page, base_url, fake, game, depth=None, ply=ply, **fields)
    page.wait_for_selector("#moves cg-board piece", state="attached")


def open_drawn(page, base_url, fake, ply=MISTAKE, **fields):
    start_review(page, base_url, fake, DRAWN, ply, drawn_game(), **{
        "white": "marta_rossi", "black": "torre_a1", "white_rating": 1251, "black_rating": 1268, "white_country": "IT",
        "black_country": "ES", "time_control": "600", **fields})


def seen(page, selector):
    """The text one sees: without what only the screen reader gets, a space at a time."""
    return page.eval_on_selector(selector, """(el) => {
        const copy = el.cloneNode(true);
        for (const hidden of copy.querySelectorAll(".sr-only")) hidden.remove();
        return copy.textContent.trim().replace(/\\s+/g, " ");
    }""")


def tagged(page, wait=True):
    """(square, class) of the tag on the board, or None. With the clock paused no frame comes: do not wait for one."""
    if wait:
        settle(page)
    tag = page.evaluate("""() => {
        const tag = document.querySelector("#board .board-tag");
        return tag && [Number(tag.style.getPropertyValue("--x")) - 1, Number(tag.style.getPropertyValue("--y")),
                       tag.firstElementChild.dataset.cls];
    }""")
    if not tag:
        return None
    col, row, cls = tag
    if turned(page, BOARD):
        col, row = 7 - col, 7 - row
    return "abcdefgh"[col] + str(8 - row), cls


def arrows(page):
    return page.locator("#board .board-arrow")


def on(page, *names):
    """The pieces on these squares of the board."""
    settle(page)
    there = pieces(page, BOARD)
    return [there.get(name) for name in names]


def play(page, source, target, how="click"):
    settle(page)
    if how == "click":
        tap(page, source, BOARD)
        tap(page, target, BOARD)
    else:
        drag(page, source, target, BOARD)
    page.evaluate("() => new Promise((done) => setTimeout(done, 10))")  # Chessground tells of the move a moment later


def press(page, button):
    """Clicks a button that may be off: aria-disabled stops Playwright, not the user."""
    page.click(button, force=True)


def ply(page):
    return page.evaluate("now.ply")


def by_move(**classes):
    """`explore` answers the class given for the last move, "good" for the others."""
    return lambda args: explored(classes.get(args["moves"][-1], "good"), depth=args["depth"])


def tried(page):
    """[(move, class), ...] of the moves tried, from the strip of a phone or from the comment of a wide window."""
    return page.evaluate("""() => {
        const wide = document.querySelectorAll("#tried-moves li");
        const items = wide.length ? wide : document.querySelectorAll("#strip span.chip");
        return [...items].map((item) => {
            const move = item.querySelector(".mono").cloneNode(true);
            for (const hidden of move.querySelectorAll(".sr-only")) hidden.remove();
            return [move.textContent.trim().replace(/\\s+/g, " "), item.querySelector(".tag")?.dataset.cls ?? null];
        });
    }""")


def last_review(page):
    return json.loads(page.evaluate("localStorage.getItem('chessreview.last')"))


# ---------- opening ----------

def test_the_review_opens_at_a_move_and_remembers_it(page, base_url, fake):
    open_drawn(page, base_url, fake)
    assert seen(page, "#coach-title") == "14… e4 è un errore"
    assert last_review(page) == {"id": 1, "account": "alpha", "ply": MISTAKE}
    page.click("#btn-next")
    assert last_review(page)["ply"] == MISTAKE + 1
    expect(page.locator("#bar-title")).to_have_text("Revisione")
    expect(page.locator("#bar-subtitle")).to_have_text("contro torre_a1")
    page.evaluate("fakeBackButton()")
    expect(page.locator("#summary-screen")).to_be_visible()  # though it opened on the moves
    page.evaluate("fakeBackButton()")
    page.wait_for_url("**/index.html")


@pytest.mark.parametrize("where", [99, -3, 1.5, "7"], ids=str)
def test_a_ply_out_of_the_game_is_the_start(page, base_url, fake, where):
    start_review(page, base_url, fake, ply=where)
    assert ply(page) == 0
    assert seen(page, "#coach-title") == "Posizione iniziale"


def test_missing_flags_come_after_the_moves_opened(page, base_url, fake):
    fake.answers["players"] = HOLD
    open_drawn(page, base_url, fake, white_country=None, white_avatar=None, site="chesscom")
    expect(page.locator("#moves .bottom .flag")).to_have_count(0)
    resolve(page, "players", [{"name": "marta_rossi", "country": "IT", "avatar": None}])
    expect(page.locator("#moves .bottom .flag")).to_have_attribute("aria-label", "Italia")
    assert len(asked(fake, "players")) == 1


def test_names_with_html_stay_text(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)">'
    start_review(page, base_url, fake, white=evil, black="Stockfish", black_ai=3, black_rating=None,
                 white_avatar="javascript:alert(1)", white_country="<b>")
    expect(page.locator("#moves .bottom .who-name b")).to_have_text(evil)
    expect(page.locator("#bar-subtitle")).to_have_text("contro Stockfish livello 3")
    expect(page.locator("#moves .top .who-name b")).to_have_text("Stockfish livello 3")
    assert page.locator('#moves img, #moves b b').count() == 0


# ---------- the comment ----------

VERDICTS = {
    "brilliant": ("è brillante", "is brilliant"), "great": ("è ottima", "is a great move"),
    "best": ("è la migliore", "is the best move"), "excellent": ("è eccellente", "is excellent"),
    "good": ("è buona", "is good"), "book": ("è teoria", "is a book move"), "forced": ("è l'unica mossa", "is the only move"),
    "inaccuracy": ("è un'imprecisione", "is an inaccuracy"), "mistake": ("è un errore", "is a mistake"),
    "miss": ("è un'occasione mancata", "is a miss"), "blunder": ("è una svista", "is a blunder"),
}
FOUR = {"inaccuracy", "mistake", "miss", "blunder"}


@both_sizes
def test_each_class_has_its_words_and_its_commands(page, base_url, fake):
    game = drawn_game()
    for move, cls in zip(game["moves"][27:], VERDICTS):
        move |= {"classification": cls, "best_move_uci": "a2a4", "best_move_san": "a4"}
    start_review(page, base_url, fake, DRAWN, MISTAKE, game)
    wide = page.viewport_size["width"] == 1440
    for lang in (0, 1):
        page.evaluate("goToPly(28)")
        for cls, words in VERDICTS.items():
            title = seen(page, "#coach-title")
            assert title.endswith(words[lang]), cls
            better = cls in FOUR | {"excellent", "good"}
            assert (seen(page, "#coach-note") == ("Meglio era a4", "Better was a4")[lang]) == better, cls
            expect(arrows(page)).to_have_count(int(better))
            assert tagged(page)[1] == cls
            if wide:
                assert page.is_visible("#btn-retry") == (cls in FOUR), cls
                assert page.is_visible("#btn-arrow") == page.is_visible("#engine-line") == better, cls
            else:
                assert page.is_visible("#btn-why") == better, cls
            press(page, "#btn-next")
        if lang == 0:
            choose_lang(page, "en")


@both_sizes
def test_the_arrow_is_hidden_until_wanted(page, base_url, fake):
    fake.answers["explore"] = explored()
    open_drawn(page, base_url, fake)
    wide = page.is_visible("#commands")

    def toggle(name):
        if not wide:
            page.click("#btn-why")
        page.get_by_role("button", name=name).click()
        expect(page.locator("dialog[open]")).to_have_count(0)
    expect(arrows(page)).to_have_count(1)
    toggle("Nascondi freccia migliore")
    expect(arrows(page)).to_have_count(0)
    page.reload()
    page.wait_for_selector("#moves cg-board piece", state="attached")
    expect(arrows(page)).to_have_count(0)
    play(page, "a2", "a4")
    expect(page.locator("#coach-note")).to_contain_text("Ora il motore giocherebbe")
    expect(arrows(page)).to_have_count(0)  # everywhere
    page.get_by_role("button", name="Mostra freccia migliore").click()
    expect(arrows(page)).to_have_count(1)
    page.click("#btn-next")
    expect(arrows(page)).to_have_count(1)


@desktop
def test_the_engine_line(page, base_url, fake):
    open_drawn(page, base_url, fake)
    line = page.locator("#engine-line")
    expect(line.locator("dl")).to_be_hidden()
    page.get_by_text("Linea del motore").click()
    assert seen(page, "#engine-line dl") == ("Meglio14… ♛d6Poi15. ♞h4 ♞e7 16. ♝e3 ♝xe3 17. ♜xe3"
                                             "Costo18% di probabilità di vittoria")
    page.evaluate("analysis.moves[27].wp_drop = 0.003; analysis.moves[27].pv_uci = ['d8d6', 'a1h8']; renderMoves()")
    assert seen(page, "#engine-line dl") == "Meglio14… ♛d6Costo<1% di probabilità di vittoria"


# ---------- the continuation and the retry ----------

def open_command(page, button):
    if page.is_visible("#btn-why"):
        page.click("#btn-why")
    page.click(button)


def after_the_mouse(page, selector):
    """The keyboard is on this button after a click. In Safari a click gives it to none: Tab brings it there."""
    if BROWSER == "webkit":
        page.focus(selector)
    expect(page.locator(selector)).to_be_focused()


@both_sizes
@pytest.mark.parametrize("leave", ["#btn-prev", "#btn-next", "ArrowLeft", "ArrowRight"])
def test_the_continuation(page, base_url, fake, leave):
    open_drawn(page, base_url, fake)
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)
    open_command(page, "#btn-continue")
    assert seen(page, "#coach-title") == "Ecco perché"
    line = page.locator("#coach-note .line-move")
    assert seen(page, "#coach-note .line") == "15. dxe4 ♝c4 16. ♝d2 ♝b6 17. ♞f5 ♞e7"
    expect(line.nth(0)).to_have_class("line-move on")
    page.clock.run_for(100)  # the frames come from the clock too
    assert tagged(page, wait=False) is None and arrows(page).count() == 0
    assert squares(page, "last-to", BOARD) == {"e4"} and squares(page, "last-from", BOARD) == {"d3"}
    expect(page.locator("#btn-next")).to_have_text("Torna alla partita")
    after_the_mouse(page, "#btn-next")  # the button pressed is gone
    page.clock.run_for(1100)
    expect(line.nth(1)).to_have_class("line-move on")
    page.clock.run_for(20_000)
    expect(line.nth(5)).to_have_class("line-move on")
    page.clock.run_for(300)
    there = pieces(page, BOARD)
    assert (there["e7"], there["f5"], "c6" in there) == ("black knight", "white knight", False)
    tap(page, "d1", BOARD), tap(page, "e2", BOARD)  # the board only shows
    assert page.evaluate("now.tried.length") == 0
    page.keyboard.press(leave) if leave.startswith("Arrow") else page.click(leave)
    assert (ply(page), seen(page, "#coach-title")) == (MISTAKE, "14… e4 è un errore")
    page.clock.run_for(5000)
    assert seen(page, "#coach-title") == "14… e4 è un errore"


def test_leaving_the_continuation_midway_stops_it(page, base_url, fake):
    open_drawn(page, base_url, fake)
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)
    open_command(page, "#btn-continue")
    page.click("#btn-start")
    page.clock.run_for(5000)
    assert ply(page) == 0 and pieces(page, BOARD)["e2"] == "white pawn"
    page.evaluate("goToPly(28)")
    open_command(page, "#btn-continue")
    page.evaluate("fakeBackButton()")
    page.clock.run_for(5000)
    expect(page.locator("#summary-screen")).to_be_visible()


@both_sizes
def test_trying_again_from_before_the_mistake(page, base_url, fake):
    fake.answers["explore"] = explored("best")
    open_drawn(page, base_url, fake)
    open_command(page, "#btn-retry")
    assert seen(page, "#coach-title") == "Riprova"
    assert seen(page, "#coach-note") == "Tocca al Nero. Cerca una mossa migliore di 14… e4."
    assert on(page, "e5", "e4") == ["black pawn", None]
    assert tagged(page) is None and arrows(page).count() == 0
    expect(page.locator("#btn-next")).to_have_text("Torna alla partita")
    page.keyboard.press("ArrowLeft")  # nothing tried yet: back to the mistake
    assert (ply(page), seen(page, "#coach-title")) == (MISTAKE, "14… e4 è un errore")

    open_command(page, "#btn-retry")
    play(page, "d8", "d6")
    assert tagged(page) == ("d6", "best")
    assert asked(fake, "explore")[-1]["moves"][-2:] == ["f1g3", "d8d6"]
    page.click("#btn-prev")
    assert seen(page, "#coach-title") == "Riprova"
    play(page, "d8", "d6")
    page.keyboard.press("ArrowRight")
    assert (ply(page), seen(page, "#coach-title")) == (MISTAKE, "14… e4 è un errore")

    open_command(page, "#btn-retry")
    play(page, "e5", "e4")  # the same mistake
    assert (ply(page), seen(page, "#coach-title")) == (MISTAKE, "14… e4 è un errore")
    assert tagged(page) == ("e4", "mistake")


# ---------- the moves that go on by themselves ----------

PLAY = "#btn-play"


def plays(page, running=True):
    expect(page.locator(PLAY)).to_have_accessible_name("Pausa" if running else "Avvio")


def start_playing(page, base_url, fake, ply, **fields):
    open_drawn(page, base_url, fake, ply=ply, **fields)
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)
    plays(page, False)
    page.click(PLAY)


@both_sizes
def test_the_moves_go_on_by_themselves_up_to_a_mistake(page, base_url, fake):
    start_playing(page, base_url, fake, MISTAKE - 4)
    assert ply(page) == MISTAKE - 3  # the first one at once
    plays(page)
    page.clock.run_for(900)
    assert ply(page) == MISTAKE - 3
    page.clock.run_for(200)
    assert ply(page) == MISTAKE - 2
    page.clock.run_for(2000)
    assert ply(page) == MISTAKE
    plays(page, False)
    after_the_mouse(page, PLAY)
    page.clock.run_for(5000)
    assert (ply(page), last_review(page)["ply"]) == (MISTAKE, MISTAKE)

    page.keyboard.press("Enter")  # on from there, to the end of the game
    assert ply(page) == MISTAKE + 1
    page.clock.run_for(20_000)
    assert ply(page) == 38
    plays(page, False)
    expect(page.locator(PLAY)).to_have_attribute("aria-disabled", "true")
    press(page, PLAY)
    page.clock.run_for(5000)
    assert ply(page) == 38


def test_a_pause_pressed_as_the_moves_stop_does_not_start_them_again(page, base_url, fake):
    start_playing(page, base_url, fake, MISTAKE - 2)
    page.clock.run_for(1100)
    assert ply(page) == MISTAKE
    page.click(PLAY)
    page.clock.run_for(3000)
    assert ply(page) == MISTAKE
    page.click(PLAY)
    assert ply(page) == MISTAKE + 1


def test_the_moves_stop_from_an_inaccuracy_down_and_from_a_great_move_up(page, base_url, fake):
    open_drawn(page, base_url, fake, ply=0)
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)
    stops = []
    for cls in ("brilliant", "great", "best", "excellent", "good", "book", "forced", "inaccuracy", "mistake", "miss", "blunder"):
        page.evaluate("cls => { goToPly(0); analysis.moves[1].classification = cls; }", cls)
        page.click(PLAY)
        page.clock.run_for(3100)
        if ply(page) == 2:
            stops.append(cls)
    assert stops == ["brilliant", "great", "inaccuracy", "mistake", "miss", "blunder"]


@pytest.mark.parametrize("act, there", [
    (lambda page: page.click(PLAY), 18), (lambda page: page.click("#btn-next"), 19), (lambda page: page.click("#btn-prev"), 17),
    (lambda page: page.keyboard.press("ArrowRight"), 19), (lambda page: page.click("#btn-end"), 38),
    (lambda page: page.click("#strip [data-ply='17']"), 17), (lambda page: page.click("#btn-all"), 18),
    (lambda page: page.click("#btn-bar-flip"), 18), (lambda page: page.evaluate("fakeBackButton()"), 18),
], ids=["pause", "next", "back", "arrow", "end", "chip", "list", "flip", "leave"])
def test_whatever_else_one_does_is_a_pause(page, base_url, fake, act, there):
    start_playing(page, base_url, fake, 16)
    page.clock.run_for(1100)
    assert ply(page) == 18
    act(page)
    page.clock.run_for(5000)
    assert ply(page) == there
    assert page.evaluate("playing") is False


def test_a_piece_in_the_hand_pauses_the_moves(page, base_url, fake):
    fake.answers["explore"] = explored("best")
    start_playing(page, base_url, fake, 16)
    page.mouse.move(*center(page, "h2", BOARD))
    page.mouse.down()
    page.clock.run_for(5000)
    assert ply(page) == 17
    plays(page, False)
    page.mouse.up()
    page.evaluate("playOnBoard('a7b8')")
    page.wait_for_function("() => now.tried[0]?.answer")
    page.click(PLAY)  # what was tried is gone, the game goes on
    assert (ply(page), page.evaluate("now.tried.length")) == (18, 0)
    plays(page)


def test_the_moves_go_on_after_the_screen_is_opened_again_only_if_asked(page, base_url, fake):
    start_playing(page, base_url, fake, 16)
    page.evaluate("fakeBackButton()")
    page.click("#btn-start-review")
    page.clock.run_for(5000)
    assert ply(page) == 0
    plays(page, False)


# ---------- keys and buttons ----------

def test_many_quick_taps_on_the_amber_button(page, base_url, fake):
    open_drawn(page, base_url, fake, ply=0)
    page.evaluate("() => { for (let i = 0; i < 20; i++) document.querySelector('#btn-next').click(); }")
    assert ply(page) == 20
    assert on(page, "e8") == ["black rook"]
    for _ in range(25):
        page.keyboard.press("ArrowRight")
    assert ply(page) == 38
    expect(page.locator("#btn-next")).to_have_attribute("aria-disabled", "true")
    press(page, "#btn-next")
    assert ply(page) == 38
    page.click("#btn-prev")
    expect(page.locator("#btn-next")).to_have_attribute("aria-disabled", "false")


def test_the_arrow_keys_wait_behind_a_panel(page, base_url, fake):
    open_drawn(page, base_url, fake)
    for opener in ("#btn-why", "#btn-all", "#btn-more"):
        page.click(opener)
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("ArrowRight")
        assert ply(page) == MISTAKE
        close_menu(page)
    page.evaluate("document.querySelector('main').insertAdjacentHTML('beforeend', '<input id=field>')")
    page.focus("#field")
    page.keyboard.press("ArrowLeft")
    assert ply(page) == MISTAKE
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("Alt+ArrowLeft")
    assert ply(page) == MISTAKE
    page.keyboard.press("ArrowLeft")
    assert ply(page) == MISTAKE - 1


def test_the_focus_stays_on_the_chip_of_the_move(page, base_url, fake):
    open_drawn(page, base_url, fake)
    page.focus("#strip .chip:nth-child(3)")
    for there in (MISTAKE + 1, MISTAKE + 1):  # the second Enter finds it again
        page.keyboard.press("Enter")
        assert ply(page) == there
        expect(page.locator(f"#strip [data-ply='{there}']")).to_be_focused()
    page.click("#btn-all")
    close_menu(page)
    expect(page.locator("#btn-all")).to_be_focused()
    fake.answers["explore"] = explored()
    page.evaluate("playOnBoard('a6a5')")  # "Tutte" goes
    expect(page.locator("#btn-next")).to_be_focused()


@desktop
@pytest.mark.parametrize("button", ["#btn-continue", "#btn-retry", "#btn-arrow"])
def test_the_focus_of_a_command_that_goes_moves_on(page, base_url, fake, button):
    open_drawn(page, base_url, fake)
    page.focus(button)
    page.keyboard.press("ArrowRight")  # a best move, without commands
    expect(page.locator("#btn-next")).to_be_focused()
    page.keyboard.press("Enter")
    assert ply(page) == MISTAKE + 2


def test_a_render_leaves_the_focus_of_a_panel_alone(page, base_url, fake):
    open_drawn(page, base_url, fake)
    page.click("#btn-why")
    page.focus("#btn-retry")
    page.evaluate("renderMoves()")
    expect(page.locator("#btn-retry")).to_be_focused()


@desktop
def test_the_tab_goes_back_to_the_move_and_the_button_to_the_start(page, base_url, fake):
    open_drawn(page, base_url, fake)
    page.click("#btn-tab-summary")
    page.click("#btn-tab-moves")
    assert (ply(page), last_review(page)["ply"]) == (MISTAKE, MISTAKE)
    page.click("#btn-tab-summary")
    page.click("#btn-start-review")
    assert (ply(page), last_review(page)["ply"]) == (0, 0)


# ---------- the list, the chart, the strip ----------

def test_the_page_stays_on_the_board_from_move_to_move(page, base_url, fake):
    """Only the list scrolls to the current move, whatever its length."""
    moves = " ".join(f"{n}. Nf3 Nf6 {n + 1}. Ng1 Ng8" for n in range(1, 40, 2))
    page.set_viewport_size({"width": 1000, "height": 640})
    start_review(page, base_url, fake, pgn(moves))
    for move in ("#btn-next", "#btn-end", "#btn-prev"):
        page.click(move)
        page.wait_for_function("""() => {
            const row = document.querySelector(".move-row[aria-current]").getBoundingClientRect();
            const list = document.getElementById("moves-list").getBoundingClientRect();
            return row.top >= list.top - 1 && row.bottom <= list.bottom + 1; }""")
        assert page.locator(".move-row[aria-current]").count() == 1
        assert page.evaluate("[scrollY, document.querySelector('#moves').scrollTop]") == [0, 0]


def slides(page, act):
    """Whether a piece slides on the board after `act`."""
    settle(page)
    page.evaluate("""() => {
        window.slid = false;
        new MutationObserver(() => { window.slid ||= !!document.querySelector("#board piece.anim"); })
            .observe(document.querySelector("#board"), { subtree: true, childList: true, attributes: true });
    }""")
    act()
    settle(page)
    return page.evaluate("slid")


def test_a_piece_slides_for_one_move_and_not_for_a_jump(page, base_url, fake):
    start_review(page, base_url, fake)
    assert slides(page, lambda: page.click("#btn-next"))
    assert on(page, "e2", "e4") == [None, "white pawn"]
    assert slides(page, lambda: page.keyboard.press("ArrowRight"))
    assert slides(page, lambda: page.click("#btn-prev"))
    assert on(page, "e7", "e5") == ["black pawn", None]
    assert not slides(page, lambda: page.click("#btn-end"))
    assert not slides(page, lambda: page.click("#btn-start"))
    page.emulate_media(reduced_motion="reduce")
    assert not slides(page, lambda: page.click("#btn-next"))
    assert on(page, "e2", "e4") == [None, "white pawn"]


def test_a_tried_move_slides_unless_it_is_dragged(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    assert slides(page, lambda: play(page, "d2", "d4"))
    assert on(page, "d2", "d4") == [None, "white pawn"]
    assert slides(page, lambda: page.click("#btn-prev"))
    assert on(page, "d2", "d4") == ["white pawn", None]
    assert not slides(page, lambda: play(page, "d2", "d4", "drag"))
    assert on(page, "d2", "d4") == [None, "white pawn"]


def test_a_move_far_from_what_was_tried_is_a_jump(page, base_url, fake):
    """The same number of moves, or one more, but not the same moves."""
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, CAPTURES, ply=1)
    watch_effects(page, BOARD)
    play(page, "a7", "a6")  # instead of 1... d5
    assert not slides(page, lambda: page.evaluate("pickPly(3)"))
    assert on(page, "a7", "d5") == ["black pawn", "white pawn"]
    assert effects(page) == {}


def test_opening_the_screen_again_moves_nothing(page, base_url, fake):
    start_review(page, base_url, fake, ply=1)
    page.click("#btn-tab-summary") if page.is_visible("#btn-tab-summary") else page.evaluate("backToSummary()")
    assert not slides(page, lambda: page.evaluate("openMoves(2)"))
    page.evaluate("backToSummary()")
    page.evaluate("openMoves(2)")  # where it was
    assert slides(page, lambda: page.evaluate("stepOn()"))


def test_a_piece_breaks_when_the_move_that_takes_it_is_played(page, base_url, fake):
    start_review(page, base_url, fake, CAPTURES, ply=1)
    watch_effects(page, BOARD)
    seen = []
    for act in (*["ArrowRight"] * 4, *["ArrowLeft"] * 4):  # d5 exd5 Qxd5 Nc3, and back
        page.keyboard.press(act)
        settle(page)
        seen.append(effects(page))
    assert seen == [{}, {"shard pawn black": 10}, {"shard pawn white": 10}, {}, {}, {}, {}, {}]
    page.evaluate("goToPly(4)")
    assert effects(page) == {}


@pytest.mark.parametrize("cls", ["great", "brilliant"])
def test_a_special_move_of_the_game_has_its_effect(page, base_url, fake, cls):
    result = copy.deepcopy(analysis(CAPTURES))
    for move in result["moves"][2:]:
        move["classification"] = cls
    start_review(page, base_url, fake, CAPTURES, ply=2, result=result)
    watch_effects(page, BOARD)
    page.click("#btn-next")
    assert effects(page) == {"ring": 1}
    page.evaluate("goToPly(4)")
    effects(page)
    page.click("#btn-next")
    assert effects(page) == {"spark": 8}
    toggle = "document.dispatchEvent(new Event('langchange'))"
    page.evaluate(toggle)  # drawn again
    page.click("#btn-prev")
    page.evaluate("goToPly(0)")
    page.evaluate("goToPly(5)")
    assert effects(page) == {} and tagged(page) == ("c3", cls)


def test_the_effect_of_a_tried_move_waits_for_its_class(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake, CAPTURES, ply=2)
    watch_effects(page, BOARD)
    page.evaluate("goToPly(0)")
    play(page, "d2", "d4")
    assert effects(page) == {}
    resolve(page, "explore", explored("great"))
    assert tagged(page) == ("d4", "great") and effects(page) == {"spark": 8}
    page.evaluate("goToPly(3)")
    effects(page)
    play(page, "d8", "d5")  # the move of the game
    assert effects(page) == {"shard pawn white": 10}
    play(page, "c2", "c4")
    play(page, "d5", "c4", "drag")
    assert effects(page) == {"shard pawn white": 10}
    resolve(page, "explore", explored("brilliant"), index=2)
    assert tagged(page) == ("c4", "brilliant") and effects(page) == {"ring": 1}


def test_the_king_falls_at_the_mate(page, base_url, fake):
    start_review(page, base_url, fake, MATE, ply=0)
    page.click("#btn-end")
    settle(page)
    assert king(page, "white", BOARD) == "lying" and squares(page, "mated", BOARD) == {"e1"}
    page.click("#btn-prev")
    settle(page)
    assert king(page, "white", BOARD) == "up" and squares(page, "mated", BOARD) == set()
    page.click("#btn-next")
    assert king(page, "white", BOARD) == "falling"
    assert king(page, "black", BOARD) == "up"


def test_reduced_motion_moves_the_list_at_once(page, base_url, fake):
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": 1000, "height": 640})
    open_drawn(page, base_url, fake, ply=0)
    settle(page)
    tops = page.evaluate("""() => { goToPly(30); const list = document.querySelector("#moves-list");
        const now = list.scrollTop; return new Promise((done) => setTimeout(() => done([now, list.scrollTop]), 400)); }""")
    assert tops[0] == tops[1] > 0


def test_three_hundred_plies_stay_quick(page, base_url, fake):
    page.set_viewport_size({"width": 1440, "height": 900})
    moves = " ".join(f"{n}. Nf3 Nf6 {n + 1}. Ng1 Ng8" for n in range(1, 151, 2))
    start_review(page, base_url, fake, pgn(moves))
    page.click("#btn-end")
    assert ply(page) == 300
    row = page.locator(".move-row").first
    row.evaluate("row => { row.dataset.kept = 'yes'; }")
    spent = page.evaluate("""() => { const from = performance.now(); for (let i = 0; i < 50; i++) goToPly(100 + i);
        return performance.now() - from; }""")
    assert spent < 1500  # 30 ms a move, ten times what a quick PC takes
    expect(row).to_have_attribute("data-kept", "yes")


@desktop
def test_the_list_and_the_chart_lead_to_a_move(page, base_url, fake):
    open_drawn(page, base_url, fake)
    row = page.locator(".move-row[aria-current]")
    assert seen(page, ".move-row[aria-current]") == "14…e4?Errore"
    page.locator(".move-row", has_text="g3").click()
    assert ply(page) == MISTAKE - 1
    expect(row).to_have_count(1)
    page.click("#btn-tab-trend")
    expect(page.locator("#moves-list")).to_be_hidden()
    before = page.locator("#moves-trend .trend-cursor").get_attribute("d")
    click_last_move(page, "#moves-trend .trend-plot")
    assert ply(page) == 38
    assert page.locator("#moves-trend .trend-cursor").get_attribute("d") != before
    page.click("#btn-tab-list")
    expect(row).to_be_visible()  # followed while it was hidden
    page.click("#btn-tab-summary")
    expect(page.locator("#summary-screen")).to_be_visible()


def test_the_strip_and_the_list_of_a_phone(page, base_url, fake):
    open_drawn(page, base_url, fake)
    chips = page.locator("#strip .chip")
    expect(chips).to_have_count(3)
    assert [seen(page, f"#strip .chip:nth-child({i})") for i in (1, 2, 3)] == ["14. ♞g3", "14… e4?", "15. dxe4"]
    expect(chips.nth(1)).to_have_attribute("aria-pressed", "true")
    chips.nth(2).click()
    assert ply(page) == MISTAKE + 1
    page.evaluate("goToPly(0)")
    expect(chips).to_have_count(1)
    page.evaluate("goToPly(38)")
    expect(chips).to_have_count(2)

    page.get_by_role("button", name="Tutte").click()
    dialog = page.locator("#list-dialog")
    expect(dialog.locator(".move-row[aria-current]")).to_be_in_viewport()
    dialog.get_by_role("button", name="Andamento").click()
    expect(dialog.locator(".trend-plot")).to_be_visible()
    dialog.get_by_role("button", name="Mosse", exact=True).click()
    dialog.locator(".move-row[data-ply='30']").click()
    expect(dialog).to_be_hidden()
    assert ply(page) == 30
    expect(page.get_by_role("button", name="Tutte")).to_be_focused()


@both_sizes
def test_a_panel_gives_back_what_it_borrowed(page, base_url, fake):
    """A window that grows with a panel open has the commands and the list in their place."""
    open_drawn(page, base_url, fake)
    page.set_viewport_size({"width": 390, "height": 844})
    for opener in ("#btn-why", "#btn-all"):
        page.click(opener)
        page.set_viewport_size({"width": 1440, "height": 900})
        expect(page.locator("dialog[open]")).to_have_count(0)
        expect(page.locator("#coach #btn-continue")).to_be_visible()
        expect(page.locator(".moves-side .move-row[aria-current]")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})


# ---------- players, clocks, material, evaluation ----------

def test_the_clocks_follow_the_moves(page, base_url, fake):
    start_review(page, base_url, fake, pgn("1. e4 {[%clk 0:09:50]} e5 {[%clk 0:00:07.4]} 2. Nf3 {[%clk 1:02:03]}"),
                 time_control="600")
    white, black = page.locator("#moves .bottom .who-clock"), page.locator("#moves .top .who-clock")
    expect(white).to_have_text("10:00")
    expect(white).to_have_class("who-clock mono running")
    play(page, "e2", "e4")
    expect(white).to_have_text("9:50")
    expect(black).to_have_text("10:00")
    expect(black).to_have_class("who-clock mono running")
    page.click("#btn-next")
    expect(black).to_have_text("7,4")
    page.click("#btn-next")
    expect(white).to_have_text("1:02:03")


def test_a_game_without_clocks_shows_none(page, base_url, fake):
    start_review(page, base_url, fake, time_control="600")
    page.click("#btn-next")
    expect(page.locator("#moves .who-clock:visible")).to_have_count(0)


def test_the_material_after_a_promotion(page, base_url, fake):
    start_review(page, base_url, fake, UNDERPROMOTION_GAME, ply=8)
    white, black = page.locator("#moves .bottom .who-material"), page.locator("#moves .top .who-material")
    expect(white).to_have_text("+2")  # 4. gxh7: two pawns up
    page.click("#btn-next")
    expect(white).to_have_text("+9")  # 5. hxg8=N: a rook taken, a pawn become a knight
    expect(white.locator("span")).to_have_attribute("aria-label", "Vantaggio di materiale 9")
    expect(black).to_have_text("")


def test_the_evaluation_bar(page, base_url, fake):
    game = drawn_game()
    values = [(-950, .03, "−9,5", "Valutazione −9,5"), (4, .5, "0,0", "Valutazione 0,0"), (1240, .99, "+12", "Valutazione +12"),
              (9960, 1, "M5", "Matto in 5 per il Bianco"), (-9990, 0, "−M2", "Matto in 2 per il Nero")]
    for move, (cp, white, _, _) in zip(game["moves"], values):
        move |= {"eval_white_cp": cp, "wp_white_after": white}
    game["moves"][5] |= {"eval_white_cp": -10000, "wp_white_after": 0, "san": "Qh4#"}
    start_review(page, base_url, fake, DRAWN, 0, game)
    bar = page.locator("#eval")
    expect(bar).to_have_attribute("aria-label", "Valutazione +0,1")  # the start, from the first search
    for _, share, text, name in values:
        page.click("#btn-next")
        expect(bar).to_have_text(text)
        expect(bar).to_have_attribute("aria-label", name)
        inside = page.locator("#eval").evaluate("(el) => el.firstChild.offsetWidth / el.clientWidth")
        assert inside == pytest.approx(share, abs=.01)
    page.click("#btn-next")
    expect(bar).to_have_text("0-1")
    expect(bar).to_have_attribute("aria-label", "Scacco matto")


@both_sizes
def test_everything_turns_with_the_board(page, base_url, fake):
    open_drawn(page, base_url, fake)
    ends = """() => { const bar = document.querySelector("#eval").getBoundingClientRect();
        const white = document.querySelector(".eval-white").getBoundingClientRect();
        return bar.width > bar.height ? white.left - bar.left < 3 : bar.bottom - white.bottom < 3; }"""
    assert page.evaluate(ends)
    expect(page.locator("#moves .bottom .who-name b").first).to_have_text("marta_rossi")
    flip = "#btn-flip" if page.is_visible("#btn-flip") else "#btn-bar-flip"
    page.click(flip)
    assert turned(page, BOARD)
    assert not page.evaluate(ends)
    expect(page.locator("#moves .bottom .who-name b").first).to_have_text("torre_a1")
    assert tagged(page) == ("e4", "mistake")
    expect(arrows(page)).to_have_count(1)


@desktop
def test_the_accuracy_only_with_three_columns(page, base_url, fake):
    open_drawn(page, base_url, fake)
    assert page.locator("#moves .who-accuracy").all_inner_texts() == ["Precisione\n74,1", "Precisione\n86,3"]
    page.set_viewport_size({"width": 1280, "height": 752})
    assert page.locator("#moves .who-accuracy:visible").count() == 0


# ---------- odd games ----------

def test_review_starts_from_the_game_fen(page, base_url, fake):
    start_review(page, base_url, fake, FEN_GAME)
    start = ["white king", None, "white pawn", "black king"]
    assert on(page, "e1", "a1", "e2", "e8") == start
    page.click("#btn-next")
    page.click("#btn-next")
    assert on(page, "d7", "e4", "e8") == ["black king", "white pawn", None]
    page.click("#btn-start")
    assert on(page, "e1", "a1", "e2", "e8") == start
    # The continuation plays its first move at once: Kf8, the first legal move, so the fake engine's line.
    page.evaluate("goToPly(1); startContinuation()")
    assert seen(page, "#coach-note .line") == "1… ♚f8"
    page.wait_for_timeout(300)  # the move is animated
    assert on(page, "f8") == ["black king"]


def test_review_starts_from_a_fen_with_black_to_move(page, base_url, fake):
    start_review(page, base_url, fake, BLACK_FEN_GAME, time_control="60", white_rating=None)
    start = ["black king", "black pawn", "white king", None, None]
    assert on(page, "e8", "e7", "e1", "e5", "a1") == start
    assert page.evaluate("chess.fen()") == "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1"
    assert [seen(page, f"#moves-list li:nth-child({i}) .move-number") for i in (1, 2, 3)] == ["1…", "2.", "2…"]
    page.click("#btn-next")
    assert seen(page, "#coach-title").startswith("1… e5 ")
    page.click("#btn-next")
    assert on(page, "e5", "d2", "e1", "e7") == ["black pawn", "white king", None, None]
    page.click("#btn-start")
    assert on(page, "e8", "e7", "e1", "e5", "a1") == start


@both_sizes
def test_a_game_without_moves(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, pgn(""))
    assert seen(page, "#coach-title") == "Posizione iniziale"
    for button in ("#btn-start", "#btn-prev", "#btn-play", "#btn-next", "#btn-end"):
        press(page, button)
    page.keyboard.press("ArrowRight")
    assert ply(page) == 0
    play(page, "d2", "d4")
    assert tagged(page) == ("d4", "good")
    page.click("#btn-next")
    assert tagged(page) is None
    if page.is_visible("#btn-all"):
        page.click("#btn-all")
        page.click("#btn-tab-trend")
        close_menu(page)
    assert errors == []


def test_a_forced_move(page, base_url, fake):
    game = analysis()
    game["moves"][0] |= {"classification": "forced", "is_best": True}
    start_review(page, base_url, fake, result=game, ply=1)
    assert tagged(page) == ("e4", "forced")
    assert seen(page, "#coach-title") == "1. e4 è l'unica mossa"
    assert seen(page, "#moves-list li") == "1.e4Forzata"
    expect(page.locator("#btn-why")).to_be_hidden()
    expect(arrows(page)).to_have_count(0)


@pytest.mark.parametrize("page", [SIDEWAYS], indirect=True, ids=["844x360"])
def test_a_whole_board_shows_on_a_phone_held_sideways(page, base_url, fake):
    open_drawn(page, base_url, fake)
    bar = page.locator("#bar").bounding_box()["height"]
    assert 270 <= page.locator(BOARD).bounding_box()["height"] <= 360 - bar


# ---------- moves on the board ----------

@pytest.mark.parametrize("how", ["click", "drag"])
def test_replaying_an_underpromotion_moves_forward(page, base_url, fake, how):
    start_review(page, base_url, fake, UNDERPROMOTION_GAME, ply=8)
    play(page, "h7", "g8", how)  # 5. hxg8=N, the game move
    page.get_by_role("button", name="Cavallo", exact=True).click()
    assert (ply(page), page.evaluate("now.tried.length")) == (9, 0)
    assert on(page, "g8") == ["white knight"]


@pytest.mark.parametrize("piece, letter", [("Donna", "q"), ("Torre", "r")])
def test_another_promotion_is_a_tried_move(page, base_url, fake, piece, letter):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, UNDERPROMOTION_GAME, ply=8)
    play(page, "h7", "g8")
    page.keyboard.press("ArrowRight")  # the choice has the arrows: the game does not go on
    page.click("#btn-bar-flip")  # it closes the choice, and the pawn is where it was
    assert on(page, "h7", "g8") == ["white pawn", "black rook"]
    play(page, "h7", "g8")
    page.get_by_role("button", name=piece, exact=True).click()
    assert asked(fake, "explore")[-1]["moves"][-1] == f"h7g8{letter}"
    assert ply(page) == 8 and len(tried(page)) == 1


def test_leaving_with_the_choice_of_the_promotion_open_frees_the_arrows(page, base_url, fake):
    start_review(page, base_url, fake, UNDERPROMOTION_GAME, ply=8)
    play(page, "h7", "g8")
    expect(page.locator(".promotion")).to_be_visible()
    page.evaluate("fakeBackButton()")  # as a panel, the choice closes first
    expect(page.locator(".promotion")).to_have_count(0)
    expect(page.locator("#moves")).to_be_visible()
    play(page, "h7", "g8")
    page.evaluate("goBack()")
    expect(page.locator("#summary")).to_be_visible()
    assert page.evaluate("""document.body.dispatchEvent(
        new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true }))""")  # false: somebody took it
    page.evaluate("openMoves(8)")
    assert on(page, "h7") == ["white pawn"]
    page.keyboard.press("ArrowLeft")
    assert ply(page) == 7
    page.keyboard.press("ArrowRight")
    play(page, "h7", "g8")  # and the pieces still move
    expect(page.locator(".promotion")).to_be_visible()


def test_a_drop_after_the_last_move_is_tried(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, UNDERPROMOTION_GAME, ply=9)
    play(page, "a6", "a5")
    assert tagged(page) == ("a5", "good")
    page.click("#btn-next")
    assert (ply(page), tagged(page)[0]) == (9, "g8")


@pytest.mark.parametrize("buttons", [["#btn-bar-flip"], ["#btn-back-nav", "#btn-start-review"]], ids=["flip", "start-review-again"])
def test_a_turned_or_reopened_board_drops_the_selection(page, base_url, fake, buttons):
    start_review(page, base_url, fake)
    settle(page)
    tap(page, "e2", BOARD)
    settle(page)
    assert squares(page, "selected", BOARD) == {"e2"}
    for button in buttons:
        page.click(button)
    settle(page)
    tap(page, "e4", BOARD)  # e2-e4 is the game move: a kept selection would play it
    assert ply(page) == 0
    assert on(page, "e2", "e4") == ["white pawn", None]


def test_a_resized_board_still_takes_the_moves(page, base_url, fake):
    start_review(page, base_url, fake)
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_timeout(100)
    play(page, "e2", "e4")
    assert ply(page) == 1


# ---------- tried moves ----------

@both_sizes
def test_a_tried_move_leaves_the_board_where_it_is(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    before = [box(page, fixed) for fixed in (BOARD, "#btn-next", "#btn-play", "#btn-prev")]
    play(page, "d2", "d4")
    assert tagged(page) == ("d4", "good")
    assert [box(page, fixed) for fixed in (BOARD, "#btn-next", "#btn-play", "#btn-prev")] == before
    expect(page.locator("#btn-next")).to_have_text("Torna alla partita")


@both_sizes
@pytest.mark.parametrize("how", ["click", "drag"])
def test_explored_moves_get_their_tags(page, base_url, fake, how):
    fake.answers["explore"] = by_move(d2d4="inaccuracy", a2a3="forced")
    start_review(page, base_url, fake)
    play(page, "d2", "d4", how)
    assert tagged(page) == ("d4", "inaccuracy")
    assert tried(page) == [["1. d4", "inaccuracy"]]
    wide = page.is_visible("#commands")
    assert seen(page, "#coach-title") == ("Stai provando" if wide else "1. d4 è un'imprecisione")
    assert seen(page, "#coach-note") == "Ora il motore giocherebbe ♞f6"
    expect(page.locator("#coach-eval")).to_have_text("+0,4")
    expect(page.locator("#eval")).to_have_text("+0,4")
    expect(arrows(page)).to_have_count(1)
    assert asked(fake, "explore") == [{"startFen": analysis()["start_fen"], "moves": ["d2d4"],
                                       "ratings": {"white": 1510, "black": 1498}, "depth": 15}]

    play(page, "d7", "d5", how)
    assert tagged(page) == ("d5", "good")
    assert tried(page) == [["1. d4", "inaccuracy"], ["1… d5", "good"]]
    assert asked(fake, "explore")[-1]["moves"] == ["d2d4", "d7d5"]
    page.click("#btn-flip" if wide else "#btn-bar-flip")
    assert tagged(page) == ("d5", "good")
    page.click("#btn-next")
    assert tried(page) == [] and tagged(page) is None
    assert on(page, "d2", "d4") == ["white pawn", None]

    page.evaluate("goToPly(2)")
    play(page, "a2", "a3", how)  # from a later ply: the game moves up to it come first
    assert tagged(page) == ("a3", "forced")
    assert tried(page) == [["2. a3", "forced"]]
    assert asked(fake, "explore")[-1]["moves"] == ["e2e4", "e7e5", "a2a3"]
    page.evaluate("document.querySelector('#btn-start').click()")
    assert (ply(page), tried(page)) == (0, [])


@pytest.mark.parametrize("page", [(*PHONE, "touch")], indirect=True, ids=["390x844"])
def test_a_finger_drags_the_pieces(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    settle(page)
    touch = page.context.new_cdp_session(page)
    (x, y), (_, end) = center(page, "d2", BOARD), center(page, "d4", BOARD)
    for kind, at in [("touchStart", y), *[("touchMove", y + (end - y) * step / 5) for step in range(1, 6)], ("touchEnd", None)]:
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if at is None else [{"x": x, "y": at}]})
        page.wait_for_timeout(20)
    assert tagged(page) == ("d4", "good")
    assert page.evaluate("scrollY") == 0


@both_sizes
def test_the_screen_reader_hears_the_class_of_a_tried_move_once(page, base_url, fake):
    fake.answers["explore"] = explored("inaccuracy")
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    page.wait_for_function("() => now.tried[0].answer")
    heard = page.locator("#moves [aria-live]")
    assert "".join(heard.all_text_contents()).count("1. d4 è un'imprecisione") == 1


@both_sizes
def test_no_arrow_button_without_an_arrow(page, base_url, fake):
    fake.answers["explore"] = fail("error.engine", detail="boom")
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    expect(page.locator("#coach-note")).to_contain_text("boom")
    expect(page.locator("#btn-arrow:visible, #btn-arrow-short:visible")).to_have_count(0)
    fake.answers["explore"] = explored(best=(None, None))  # mate: nothing to play
    play(page, "d7", "d5")
    page.wait_for_function("() => now.tried[1].answer")
    expect(page.locator("#btn-arrow:visible, #btn-arrow-short:visible")).to_have_count(0)


def test_a_dashed_tag_until_the_answer(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    assert tagged(page) == ("d4", "pending")
    assert tried(page) == [["1. d4", "pending"]]
    assert (seen(page, "#coach-title"), seen(page, "#coach-note")) == ("1. d4", "In calcolo")
    expect(page.locator("#coach-eval")).to_have_text("…")
    assert page.locator("#coach .tag").evaluate("el => getComputedStyle(el).borderStyle") == "dashed"
    resolve(page, "explore", explored("blunder"))
    assert tagged(page) == ("d4", "blunder")

    play(page, "d7", "d5")
    limits = len(asked(fake, "engine_limits"))
    reject(page, "explore", "error.engine", index=1, detail="boom")
    expect(page.locator("#coach-note")).to_have_text("Stockfish si è fermato con un errore: boom")
    assert tagged(page) is None
    assert tried(page) == [["1. d4", "blunder"], ["1… d5", None]]
    page.wait_for_timeout(100)
    assert len(asked(fake, "engine_limits")) == limits + 1  # the bar knows of the engine that does not start


def test_the_language_changes_while_a_move_is_searched(page, base_url, fake):
    fake.answers["explore"] = HOLD
    open_drawn(page, base_url, fake, ply=MISTAKE - 1)
    play(page, "d8", "d6")
    held(page, "explore")
    choose_lang(page, "en")
    assert seen(page, "#coach-note") == "Calculating"
    assert on(page, "d6") == ["black queen"]
    resolve(page, "explore", explored("best"))
    assert seen(page, "#coach-title") == "14… ♛d6 is the best move"
    assert page.locator("#btn-next").inner_text() == "Back to the game"
    assert len(asked(fake, "explore")) == 1
    page.click("#btn-next")
    assert ply(page) == MISTAKE - 1
    assert seen(page, "#moves-list li:nth-child(28)") == "14…e4?Mistake"


def test_the_explorer_depth_is_saved_and_recomputes(page, base_url, fake):
    fake.answers["settings"] = {**SETTINGS, "explore_depth": 18}
    fake.answers["save_settings"] = lambda args: {**args["settings"], "cache_used_bytes": 0}
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    resolve(page, "explore", explored(depth=18))
    open_engine(page)
    expect(page.locator("#engine-explore-depth")).to_have_value("18")

    page.select_option("#engine-explore-depth", "12")
    held(page, "explore", 1)  # the last move is asked again
    assert tagged(page) == ("d4", "pending")
    assert asked(fake, "save_settings") == [{"settings": {**SETTINGS_SENT, "explore_depth": 12}}]
    assert [(args["moves"], args["depth"]) for args in asked(fake, "explore")] == [(["d2d4"], 18), (["d2d4"], 12)]

    page.focus("#engine-dialog .sheet-close")
    page.keyboard.press("ArrowLeft")  # with a panel open the arrow is not ‹
    assert len(tried(page)) == 1
    resolve(page, "explore", explored(depth=12), index=1)
    page.wait_for_selector("#engine-depth:enabled")
    page.select_option("#engine-depth", "20")  # the depth of the analysis asks nothing again
    page.wait_for_selector("#engine-depth:enabled")
    close_menu(page)
    assert len(asked(fake, "explore")) == 2


def test_back_takes_one_explored_move_away(page, base_url, fake):
    fake.answers["explore"] = by_move(d2d4="inaccuracy")
    start_review(page, base_url, fake, ply=2)
    play(page, "d2", "d4")
    play(page, "d7", "d5")
    assert tagged(page) == ("d5", "good")
    page.click("#btn-prev")
    assert tried(page) == [["2. d4", "inaccuracy"]]
    assert tagged(page) == ("d4", "inaccuracy")
    assert on(page, "d7", "d5") == ["black pawn", None]
    assert len(asked(fake, "explore")) == 2  # the answer of d4 is still there
    page.keyboard.press("ArrowLeft")
    assert (ply(page), tried(page)) == (2, [])
    assert on(page, "d2", "d4", "e4") == ["white pawn", None, "white pawn"]
    page.click("#btn-prev")
    assert ply(page) == 1


def test_a_late_answer_does_not_tag_a_newer_move(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    held(page, "explore")
    play(page, "d7", "d5")
    held(page, "explore", 1)
    resolve(page, "explore", explored("blunder"), index=0)  # the answer for d4, late
    assert tagged(page) == ("d5", "pending")

    resolve(page, "explore", explored("good"), index=1)
    assert tagged(page) == ("d5", "good")
    # d4 was left without a class: it is asked again, and its answer leaves the newer move alone
    resolve(page, "explore", explored("excellent", eval_white_cp=-200), index=2)
    assert asked(fake, "explore")[2]["moves"] == ["d2d4"]
    assert tried(page) == [["1. d4", "excellent"], ["1… d5", "good"]]
    assert tagged(page) == ("d5", "good")
    expect(page.locator("#coach-eval")).to_have_text("+0,4")

    play(page, "c2", "c4")
    held(page, "explore", 3)
    page.click("#btn-next")
    resolve(page, "explore", explored("blunder"), index=3)  # after the way back to the game
    assert tried(page) == [] and tagged(page) is None
    expect(page.locator("#eval")).to_have_text("+0,1")


def test_back_still_asks_for_a_move_left_without_a_class(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    for index, (source, target) in enumerate([("d2", "d4"), ("d7", "d5"), ("c2", "c4")]):
        play(page, source, target)
        held(page, "explore", index)
    resolve(page, "explore", explored(), index=2)
    resolve(page, "explore", explored(), index=3)  # d5, asked again
    held(page, "explore", 4)  # d4, asked again
    page.click("#btn-prev")
    held(page, "explore", 5)
    assert asked(fake, "explore")[5]["moves"] == ["d2d4"]
    resolve(page, "explore", explored("blunder"), index=5)
    assert tried(page) == [["1. d4", "blunder"], ["1… d5", "good"]]


def test_an_answer_does_not_take_the_piece_from_the_hand(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    held(page, "explore")
    settle(page)
    page.mouse.move(*center(page, "d7", BOARD))
    page.mouse.down()
    page.mouse.move(*center(page, "d6", BOARD), steps=4)
    resolve(page, "explore", explored())
    page.mouse.move(*center(page, "d5", BOARD), steps=4)
    page.mouse.up()
    assert on(page, "d5") == ["black pawn"]
    assert len(tried(page)) == 2


def test_a_converted_rating_reaches_only_the_explorer(page, base_url, fake):
    """A Lichess card has the site's rating, the analysis the one on the Chess.com scale."""
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, white_rating=1900)
    expect(page.locator("#moves .bottom .who-elo")).to_have_text("1900")
    play(page, "d2", "d4")
    assert tagged(page) == ("d4", "good")
    assert asked(fake, "explore")[0]["ratings"]["white"] == 1510


@pytest.mark.parametrize("page", [PHONE], indirect=True, ids=["390x844"])
def test_a_double_tap_opens_the_review_at_its_start(page, base_url, fake):
    open_review(page, base_url, fake, depth=None)
    page.dblclick("#btn-start-review")  # Avanti comes up under the finger
    assert page.evaluate("now.ply") == 0
    page.dblclick("#btn-next")
    assert page.evaluate("now.ply") == 2
