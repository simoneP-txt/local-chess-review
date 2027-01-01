"""The puzzle card of app/ui/, on the waiting screen and alone: the rules, the Elo and the first level, on the fake core."""
import re
import sqlite3

import pytest

from tests.ui import boards
from tests.ui.conftest import DESKTOP, HOLD, ROOT, UI, choose_lang, go_to
from tests.ui.layout import check
from tests.ui.test_list_page import asked
from tests.ui.test_pages_offline import PUZZLE
from tests.ui.test_review_page import fail, open_review, reject, resolve

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

SOLVED = "Risolto!"
FINISHED = "Finito"
WRONG = "Non è questa, riprova"
PUZZLE_DB = ROOT / "engine" / "puzzles.db"
HINT, SOLUTION = "Suggerimento", "Mostra la soluzione"
PROMOTION_FEN = "k7/4P3/8/8/8/7r/8/K7 b - - 0 1"
TWO_MATES_FEN = "7k/6pp/8/3n4/8/8/1R6/R5K1 b - - 0 1"  # after d5-c3, a1-a8 and b2-b8 both mate

both_inputs = pytest.mark.parametrize("how", ["click", "drag"])


def open_waiting(page, base_url, fake, **options):
    """The waiting screen, its analysis never done."""
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake, **options)


def start_puzzle(page, base_url, fake, fen, moves, ready="puzzleStep === 1", themes=("opening",), **options):
    fake.answers["puzzle"] = {**PUZZLE, "fen": fen, "moves": moves, "themes": list(themes)}
    open_waiting(page, base_url, fake, **options)
    page.wait_for_function(f"() => {ready}")


def play(page, how, source, target):
    if how == "click":
        boards.tap(page, source)
        boards.tap(page, target)
    else:
        boards.drag(page, source, target)
    page.clock.run_for(50)  # Chessground tells the move a moment later, and a test may have stopped the clock


def expect_status(page, text):
    expect(page.locator("#puzzle-title")).to_have_text(text)


def expect_note(page, text):
    expect(page.locator("#puzzle-note")).to_have_text(text)


def expect_elo(page, elo, change=""):
    expect(page.locator("#puzzle-elo")).to_have_text(elo)
    expect(page.locator("#puzzle-change")).to_have_text(change)


def help_button(page, name):
    """The button that gives the hint, then the solution. Its name is short or long: the CSS shows one."""
    return page.locator("#btn-puzzle-help").and_(page.get_by_role("button", name=re.compile(f"^({name}|Soluzione)$" if name == SOLUTION else name)))


def expect_piece(page, name, piece):
    page.clock.run_for(300)  # the slide
    expect(page.locator("#puzzle-board piece.anim")).to_have_count(0)
    color, role = {"w": "white", "b": "black"}[piece[0]], {"P": "pawn", "N": "knight", "R": "rook", "Q": "queen", "K": "king"}[piece[1]]
    assert boards.pieces(page).get(name) == f"{color} {role}"


def results(fake):
    """What the page saved, without the seconds."""
    return [{**args["result"], "id": args["id"], "seconds": None} for args in asked(fake, "save_puzzle")]


def saved(moves, moves_right, puzzle=PUZZLE):
    return {"id": puzzle["id"], "rating": puzzle["rating"], "moves": moves, "moves_right": moves_right, "seconds": None}


@pytest.mark.parametrize("lang, labels", [
    ("it", ["Principiante (400)", "Facile (800)", "Intermedio (1200)", "Avanzato (1600)", "Esperto (2000)", "Maestro (2400)"]),
    ("en", ["Beginner (400)", "Easy (800)", "Intermediate (1200)", "Advanced (1600)", "Expert (2000)", "Master (2400)"]),
], ids=["it", "en"])
def test_the_first_time_the_player_chooses_the_level(page, base_url, fake, lang, labels):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["puzzle"] = lambda args: {**PUZZLE, "elo": 800} if asked(fake, "start_puzzles") else None
    fake.answers["start_puzzles"] = None
    open_waiting(page, base_url, fake)
    expect(page.locator("#puzzle-start")).to_be_visible()
    expect(page.locator("#puzzle-board")).to_be_hidden()
    expect_status(page, "Da che livello parti?" if lang == "it" else "What level do you start from?")
    expect_note(page, "")
    expect(page.locator("#puzzle-level option")).to_have_text(labels)
    assert page.input_value("#puzzle-level") == "1200"
    page.select_option("#puzzle-level", "800")
    page.click("#puzzle-start button")
    page.wait_for_function("() => puzzleStep === 1")
    assert asked(fake, "start_puzzles") == [{"elo": 800}]
    expect(page.locator("#puzzle-start")).to_be_hidden()
    expect_elo(page, "800")
    expect_piece(page, "e4", "wP")


def test_a_level_that_is_not_saved_can_be_chosen_again(page, base_url, fake):
    fake.answers["puzzle"] = None
    fake.answers["start_puzzles"] = fail("error.storage", detail="boom")
    open_waiting(page, base_url, fake)
    page.click("#puzzle-start button")
    expect_note(page, "Errore puzzle: Errore nell'archivio dell'app: boom")
    expect(page.locator("#puzzle-start button")).to_be_enabled()


def test_a_solved_puzzle_raises_the_elo(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(800)
    expect_elo(page, "1200")
    expect_status(page, "Muove il Nero")
    expect_note(page, "Difficoltà 1500")  # no themes: they would help
    assert boards.squares(page, "last-from") == {"e2"} and boards.squares(page, "last-to") == {"e4"}
    expect(page.locator("#btn-puzzle-new")).to_be_disabled()
    page.clock.run_for(5_000)
    play(page, "click", "e7", "e5")
    assert results(fake) == []
    expect_status(page, "Giusta, continua")
    page.clock.run_for(600)  # the reply: not the player's time
    page.clock.run_for(3_000)
    play(page, "click", "b8", "c6")
    expect_status(page, SOLVED)
    expect_elo(page, "1213", "+13")
    expect_note(page, "Apertura")
    expect(page.locator("#btn-puzzle-help")).to_be_hidden()
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    assert results(fake) == [saved(2, 2)]
    assert asked(fake, "save_puzzle")[0]["result"]["seconds"] == pytest.approx(8, abs=0.3)


def test_the_clock_shows_the_time_that_counts(page, base_url, fake):
    time = page.locator("#puzzle-time")
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    expect(time).to_have_text("0:00")
    page.clock.run_for(800)  # the setup move, after 700 ms
    page.clock.run_for(64_000)
    expect(time).to_have_text("1:04")
    play(page, "click", "e7", "e5")
    page.clock.run_for(590)  # the reply is not the player's time
    expect(time).to_have_text("1:04")
    page.clock.run_for(5_000)
    expect(time).to_have_text("1:09")
    play(page, "click", "b8", "c6")
    page.clock.run_for(10_000)
    expect(time).to_have_text("1:09")
    assert int(asked(fake, "save_puzzle")[0]["result"]["seconds"]) == 69


@pytest.mark.parametrize("ends", ["finished", "solution"])
def test_after_a_mistake_the_clock_goes_on_until_the_end(page, base_url, fake, ends):
    time = page.locator("#puzzle-time")
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(3_800)
    play(page, "click", "e7", "e6")
    expect_status(page, WRONG)
    page.clock.run_for(4_000)
    expect(time).to_have_text("0:07")
    if ends == "solution":
        help_button(page, SOLUTION).click()
    else:
        play(page, "click", "e7", "e5")
        page.clock.run_for(700)
        play(page, "click", "b8", "c6")
        expect_status(page, FINISHED)
    page.clock.run_for(20_000)
    expect(time).to_have_text("0:07")
    page.click("#btn-puzzle-new")
    expect(time).to_have_text("0:00")
    assert int(asked(fake, "save_puzzle")[0]["result"]["seconds"]) == 3  # the points stop at the mistake


@pytest.mark.parametrize("lang, solved, right, points, why", [
    ("it", True, 2, {"change": 17, "speed": 7}, "+10, +7 bonus tempo"),
    ("en", True, 2, {"change": 17, "speed": 7}, "+10, +7 time bonus"),
    ("it", True, 2, {"change": 9, "speed": 0}, "il tuo Elo"),  # too slow for a bonus
    ("it", False, 1, {"change": -4, "speed": 0}, "giuste 1/2"),
    ("en", False, 1, {"change": -4, "speed": 0}, "1/2 right"),
    ("it", False, 0, {"change": -8, "speed": 0}, "il tuo Elo"),
    ("it", False, 1, {"change": 0, "speed": 0}, "il tuo Elo"),
], ids=["speed", "speed-en", "slow", "one-right", "one-right-en", "none-right", "no-points"])
def test_the_points_are_explained(page, base_url, fake, lang, solved, right, points, why):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["save_puzzle"] = {"elo": 1217, **points}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    expect(page.locator("#puzzle-why")).to_have_text("il tuo Elo" if lang == "it" else "your Elo")
    if right:
        play(page, "click", "e7", "e5")
        page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "b8", "c6" if solved else "a6")
    expect(page.locator("#puzzle-why")).to_have_text(why)
    if not solved and right:  # finished: the same points
        play(page, "click", "b8", "c6")
        expect_status(page, FINISHED if lang == "it" else "Finished")
        expect(page.locator("#puzzle-why")).to_have_text(why)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("lang, fen, side, name", [("it", TWO_MATES_FEN, "white", "Bianco"), ("en", PUZZLE["fen"], "black", "Black")])
def test_the_side_to_move_has_its_colour(page, base_url, fake, theme, lang, fen, side, name):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}"); localStorage.setItem("chessreview.theme", "{theme}");')
    fake.answers["puzzle"] = {**PUZZLE, "fen": fen}
    open_waiting(page, base_url, fake)
    mark = page.locator("#puzzle-title .side")
    expect(mark).to_have_text(name)
    ink, paper = mark.evaluate("el => { const s = getComputedStyle(el); return [s.color, s.backgroundColor].map((c) => c.match(/[0-9]+/g).map(Number)); }")
    assert (min(paper) > 240 and max(ink) < 60) if side == "white" else (max(paper) < 60 and min(ink) > 220)


@pytest.mark.parametrize("right", [0, 1])
def test_the_first_wrong_move_loses_and_the_puzzle_can_be_finished(page, base_url, fake, right):
    fake.answers["save_puzzle"] = {"elo": 1190, "change": -10}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    if right:
        play(page, "click", "e7", "e5")
        page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "a7", "a6")
    expect_status(page, WRONG)
    expect_elo(page, "1190", "−10")
    expect_note(page, "Apertura")
    expect(help_button(page, SOLUTION)).to_be_visible()
    expect_piece(page, "a7", "bP")
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    play(page, "click", "a7", "a5")  # wrong again: already decided
    if not right:
        play(page, "click", "e7", "e5")
        page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "b8", "c6")
    expect_status(page, FINISHED)
    expect(page.locator("#btn-puzzle-help")).to_be_hidden()
    assert results(fake) == [saved(2, right)]


def test_a_puzzle_that_moves_nothing_has_no_sign(page, base_url, fake):
    fake.answers["save_puzzle"] = {"elo": 100, "change": 0}  # lost at the lowest Elo
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    play(page, "click", "a7", "a6")
    expect_elo(page, "100", "0")
    expect(page.locator("#puzzle-change")).to_have_class("")


def test_a_hint_loses_and_colours_the_square(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    help_button(page, HINT).click()  # the opponent is still to move
    assert results(fake) == []
    page.clock.run_for(800)
    help_button(page, HINT).click()
    expect_status(page, "Muove il Nero")
    expect_note(page, "Il pezzo in e7 · Apertura")
    page.clock.run_for(50)
    assert boards.squares(page, "hint") == {"e7"}
    expect(help_button(page, SOLUTION)).to_be_visible()
    play(page, "click", "e7", "e5")
    assert boards.squares(page, "hint") == set()
    assert results(fake) == [saved(2, 0)]
    help_button(page, HINT).click()  # the reply is still to come
    assert boards.squares(page, "hint") == set()
    page.clock.run_for(700)
    page.wait_for_timeout(600)
    help_button(page, HINT).click()  # a hint for each move, and the points once
    page.clock.run_for(50)
    assert boards.squares(page, "hint") == {"b8"}
    expect(help_button(page, SOLUTION)).to_be_visible()
    assert len(results(fake)) == 1


def test_the_solution_is_offered_until_the_right_move(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    play(page, "click", "a7", "a6")
    expect(help_button(page, SOLUTION)).to_be_visible()
    play(page, "click", "e7", "e5")
    expect(help_button(page, HINT)).to_be_visible()


def test_enter_held_on_the_hint_does_not_give_the_solution(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.focus("#btn-puzzle-help")
    for _ in range(4):
        page.keyboard.down("Enter")  # pressed already: a repeat
    assert page.evaluate("[puzzleStep, puzzleSolved]") == [1, False]
    page.keyboard.up("Enter")
    page.keyboard.press("Enter")
    expect_status(page, "La soluzione")


def test_a_double_click_on_the_hint_does_not_give_the_solution(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.dblclick("#btn-puzzle-help")
    expect_note(page, "Il pezzo in e7 · Apertura")
    page.wait_for_timeout(100)
    assert page.evaluate("[puzzleStep, puzzleSolved]") == [1, False]


@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("width", [360, 412, 430, 1024])
def test_the_points_and_the_solution_move_nothing(page, base_url, fake, width, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    page.set_viewport_size({"width": width, "height": 900})
    fake.answers["save_puzzle"] = {"elo": 1160, "change": -40}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    places = lambda: [page.locator(at).bounding_box() for at in ("#puzzle-board", "#btn-puzzle-new", "#btn-puzzle-help")] \
        + [page.evaluate("document.getElementById('puzzle-title').getBoundingClientRect().y")]
    before = places()
    page.click("#btn-puzzle-help")
    expect_elo(page, "1160", "−40")
    assert places() == before


def test_the_hint_and_the_selection_survive_a_resize(page, base_url, fake):
    page.set_viewport_size({"width": 844, "height": 390})  # a phone on its side
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    help_button(page, HINT).click()
    boards.tap(page, "e7")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    assert boards.squares(page, "hint") == {"e7"} == boards.squares(page, "selected")
    page.locator("#puzzle-board").scroll_into_view_if_needed()
    boards.tap(page, "e5")
    page.wait_for_function("() => puzzleStep === 3")


def test_the_solution_plays_the_moves_left(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(800)
    help_button(page, HINT).click()
    page.wait_for_timeout(600)  # not a double click
    help_button(page, SOLUTION).click()
    expect(page.locator("#btn-puzzle-help")).to_be_hidden()
    expect(page.locator("#btn-puzzle-new")).to_be_focused()
    expect_status(page, "La soluzione")
    play(page, "click", "g8", "f6")  # the board takes no more moves
    page.clock.run_for(5_000)
    assert page.evaluate("puzzleChess.history()") == ["e4", "e5", "Nf3", "Nc6"]
    expect_piece(page, "c6", "bN")
    assert results(fake) == [saved(2, 0)]


def test_points_that_are_not_saved_are_said(page, base_url, fake):
    fake.answers["save_puzzle"] = fail("error.storage", detail="boom")
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, "click", "a1", "a8")
    expect_note(page, "Errore puzzle: Errore nell'archivio dell'app: boom")
    expect_elo(page, "1200")
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleStep === 1")


def test_the_next_puzzle_waits_for_the_points(page, base_url, fake):
    fake.answers["save_puzzle"] = HOLD
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, "click", "a1", "a8")
    expect_status(page, SOLVED)
    expect(page.locator("#btn-puzzle-new")).to_be_disabled()
    resolve(page, "save_puzzle", {"elo": 1213, "change": 13, "speed": 0})
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()


# ---------- the points that join the Elo ----------

WATCH_POINTS = """() => {
  window.thrown = [];  // what flies: its text and where it starts
  window.sums = [];
  window.wider = 0;  // how far the page would scroll sideways, at worst
  const card = document.querySelector(".puzzle-card"), elo = byId("puzzle-elo");
  new MutationObserver((list) => {
    for (const { addedNodes } of list) for (const el of addedNodes) if (el.matches?.(".points")) {
      const home = card.getBoundingClientRect(), from = new DOMMatrix(el.getAnimations()[0].effect.getKeyframes()[0].transform);
      thrown.push([el.textContent, home.x + parseFloat(el.style.left) + from.e, home.y + parseFloat(el.style.top) + from.f]);
    }
  }).observe(card, { childList: true });
  new MutationObserver(() => { if (sums.at(-1) !== elo.textContent) sums.push(elo.textContent); }).observe(elo, { childList: true });
  (function frame() {
    wider = Math.max(wider, document.scrollingElement.scrollWidth - innerWidth, document.scrollingElement.scrollHeight - innerHeight);
    requestAnimationFrame(frame);
  })();
}"""


def solve(page, base_url, fake, **points):
    """The puzzle alone, solved with these points."""
    page.add_init_script("""sessionStorage.review = '{"puzzles": true}';""")
    fake.answers.update(puzzle=PUZZLE, save_puzzle=points)
    page.goto(f"{base_url}/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    page.evaluate(WATCH_POINTS)
    play(page, "click", "e7", "e5")
    page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "b8", "c6")


@pytest.mark.parametrize("page", [(390, 844), (1440, 900), (480, 456)], indirect=True, ids=["390x844", "1440x900", "480x456"])
def test_the_points_join_the_elo_one_after_the_other(page, base_url, fake):
    solve(page, base_url, fake, elo=1220, change=20, speed=8)
    page.wait_for_function("() => thrown.length === 1")
    expect_status(page, SOLVED)
    expect_elo(page, "1200")
    expect_elo(page, "1220", "+20")
    expect(page.locator("#puzzle-why")).to_have_text("+12, +8 bonus tempo")
    assert page.evaluate("sums") == ["1200", "1212", "1220"]
    clock = page.locator("#puzzle-time").bounding_box()
    sources = [boards.center(page, "c6"), (clock["x"] + clock["width"] / 2, clock["y"] + clock["height"] / 2)]
    thrown = page.evaluate("thrown")
    assert [text for text, *_ in thrown] == ["+12", "+8"]
    for (_, x, y), source in zip(thrown, sources):
        assert (x, y) == pytest.approx(source, abs=3)
    expect(page.locator(".points, .points-spark")).to_have_count(0)
    assert page.evaluate("wider") == 0


def test_without_a_bonus_only_the_solution_joins(page, base_url, fake):
    solve(page, base_url, fake, elo=1212, change=12, speed=0)
    expect_elo(page, "1212", "+12")
    assert [text for text, *_ in page.evaluate("thrown")] == ["+12"]
    expect(page.locator("#puzzle-why")).to_have_text("il tuo Elo")


@pytest.mark.parametrize("points, change, reduced", [
    ({"elo": 1192, "change": -8, "speed": 0}, "−8", False), ({"elo": 1200, "change": 0, "speed": 0}, "0", False),
    ({"elo": 1220, "change": 20, "speed": 8}, "+20", True)], ids=["lost", "none", "reduced-motion"])
def test_the_points_that_do_not_fly(page, base_url, fake, points, change, reduced):
    if reduced:
        page.emulate_media(reduced_motion="reduce")
    solve(page, base_url, fake, **points)
    expect_elo(page, str(points["elo"]), change)
    assert page.evaluate("thrown") == [] and len(page.evaluate("sums")) <= 2


def test_the_next_puzzle_ends_the_flight_of_the_points(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    solve(page, base_url, fake, elo=1220, change=20, speed=8)
    page.wait_for_function("() => sums.at(-1) === '1212'")
    fake.answers["puzzle"] = {**PUZZLE, "id": "t2", "elo": 1220}
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleData.id === 't2'")
    expect(page.locator(".points, .points-spark")).to_have_count(0)
    page.wait_for_timeout(2500)
    expect_elo(page, "1220")
    assert page.evaluate("[sums, thrown.length]") == [["1200", "1212", "1220"], page.evaluate("thrown.length")]
    assert page.evaluate("thrown.length") <= 2 and errors == []


def test_puzzles_open_from_the_list_without_an_analysis(page, base_url, fake):
    fake.answers.update(recent_accounts=[], puzzle=PUZZLE)
    page.goto(f"{base_url}/index.html")
    go_to(page, "puzzles")
    page.wait_for_url("**/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    expect(page.locator("#bar-title")).to_have_text("Puzzle")
    expect(page.locator("#btn-puzzle-new")).to_have_class(re.compile("amber"))
    expect(page.locator("#wait-state")).to_be_hidden()
    assert asked(fake, "game") == [] and asked(fake, "analyze") == []
    assert asked(fake, "cancel_analysis") == [{}, {}]  # by the list and by this page
    go_to(page, "games")
    page.wait_for_url("**/index.html")


@pytest.mark.parametrize("error, text", [
    (("error.puzzle_db", {}), "Il database dei puzzle manca: reinstalla l'app."),
    (("error.storage", {"detail": "boom"}), "Errore puzzle: Errore nell'archivio dell'app: boom"),
], ids=["no database", "other"])
def test_a_puzzle_that_does_not_load_says_why(page, base_url, fake, error, text):
    fake.answers["puzzle"] = fail(error[0], **error[1])
    open_waiting(page, base_url, fake)
    expect_status(page, "Nessun puzzle")
    expect(page.locator(".puzzle-elo")).to_be_hidden()
    expect_note(page, text)
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()


@pytest.mark.parametrize("piece, name, title", [("n", "Cavallo", SOLVED), ("q", "Donna", WRONG)])
@both_inputs
def test_the_player_chooses_the_promotion(page, base_url, fake, how, piece, name, title):
    start_puzzle(page, base_url, fake, PROMOTION_FEN, ["h3h4", "e7e8n"])
    play(page, how, "e7", "e8")
    assert page.evaluate("puzzleStep") == 1 and results(fake) == []
    page.get_by_role("button", name=name).click()
    expect_status(page, title)
    assert results(fake) == [saved(1, 1 if piece == "n" else 0)]
    expect_piece(page, *(("e8", "wN") if piece == "n" else ("e7", "wP")))


def test_a_promotion_given_up_costs_nothing(page, base_url, fake):
    start_puzzle(page, base_url, fake, PROMOTION_FEN, ["h3h4", "e7e8n"])
    play(page, "click", "e7", "e8")
    page.keyboard.press("Escape")
    expect_piece(page, "e7", "wP")
    expect_status(page, "Muove il Bianco")
    assert results(fake) == []


@both_inputs
def test_another_mate_solves_the_puzzle(page, base_url, fake, how):
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, how, "b2", "b8")
    expect_status(page, SOLVED)
    expect_piece(page, "b8", "wR")


@both_inputs
def test_a_mate_by_another_promotion_solves_the_puzzle(page, base_url, fake, how):
    start_puzzle(page, base_url, fake, "k7/pp2P1P1/8/8/8/7r/5P1P/R5K1 b - - 0 1", ["h3h4", "g7g8n"])
    play(page, how, "e7", "e8")
    page.get_by_role("button", name="Donna").click()
    expect_status(page, SOLVED)
    expect_piece(page, "e8", "wQ")


def test_a_mate_ends_a_longer_puzzle_without_a_reply(page, base_url, fake):
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "g1g2", "h7h6", "a1a8"])
    play(page, "click", "b2", "b8")
    expect_status(page, SOLVED)
    page.clock.run_for(2_000)  # a reply timer would fire here
    expect_status(page, SOLVED)
    assert page.evaluate("puzzleStep") == 2


@both_inputs
def test_a_wrong_move_goes_back_in_a_promotion_puzzle(page, base_url, fake, how):
    start_puzzle(page, base_url, fake, PROMOTION_FEN, ["h3h4", "e7e8n"])
    play(page, how, "a1", "a2")
    expect_status(page, WRONG)
    expect_piece(page, "a1", "wK")
    expect_piece(page, "e7", "wP")
    assert page.evaluate("puzzleStep") == 1
    assert page.evaluate("puzzleSolved") is False


def test_a_taken_piece_breaks_unless_the_move_goes_back(page, base_url, fake):
    fen = "7k/6pp/8/3n4/8/8/1R6/R5K1 b - - 0 1"
    start_puzzle(page, base_url, fake, fen, ["d5c3", "a1a2", "c3a2", "b2a2"])
    boards.watch_effects(page)
    play(page, "click", "b2", "b8")  # a mate
    assert boards.king(page, "black") == "falling" and boards.effects(page) == {}
    page.evaluate("loadPuzzle()")
    page.wait_for_function("() => puzzleStep === 1")
    play(page, "click", "a1", "a2")
    page.wait_for_function("() => puzzleStep === 3")
    assert boards.effects(page) == {"shard rook white": 10}  # the reply
    play(page, "click", "b2", "a2")
    expect_status(page, SOLVED)
    assert boards.effects(page) == {"shard knight black": 10}

    fake.answers["puzzle"] = {**PUZZLE, "fen": "7k/8/8/3n4/8/8/2R5/7K b - - 0 1", "moves": ["d5c3", "h1g1"], "themes": ["opening"]}
    page.evaluate("loadPuzzle()")
    page.wait_for_function("() => puzzleStep === 1")
    play(page, "drag", "c2", "c3")
    expect_status(page, WRONG)
    expect_piece(page, "c3", "bN")
    assert boards.effects(page) == {}


def test_a_wrong_move_from_the_expected_square_goes_back(page, base_url, fake):
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, "click", "a1", "a7")
    expect_status(page, WRONG)
    expect_piece(page, "a1", "wR")


def test_the_setup_side_cannot_solve_the_puzzle(page, base_url, fake):
    # The stopped clock holds the setup timer: White has the move and a1-a8 mates, but
    # White only plays the setup.
    start_puzzle(page, base_url, fake, "7k/6pp/8/8/8/8/1R6/R5K1 w - - 0 1", ["g1g2", "h7h6"],
                 ready="puzzleBoard !== null && puzzleStep === 0", paused=True)
    play(page, "click", "a1", "a8")
    assert page.evaluate("puzzleSolved") is False
    expect_piece(page, "a1", "wR")
    page.clock.run_for(800)
    assert page.evaluate("puzzleStep") == 1
    assert page.evaluate("puzzleChess.get('g2').type") == "k"


def test_the_opponent_cannot_play_its_own_reply(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(800)
    play(page, "click", "e7", "e5")
    play(page, "click", "g1", "f3")  # the reply, before its timer
    assert page.evaluate("puzzleStep") == 2
    page.clock.run_for(700)
    assert page.evaluate("puzzleStep") == 3


def test_new_drops_the_puzzle_selection(page, base_url, fake):
    puzzles = iter([PUZZLE, {**PUZZLE, "id": "t2"}])  # same moves: e7-e5 solves the new one too
    fake.answers["puzzle"] = lambda args: next(puzzles)
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    help_button(page, HINT).click()
    boards.tap(page, "e7")
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 1")
    assert boards.squares(page, "selected") == boards.squares(page, "hint") == set()
    boards.tap(page, "e5")  # a kept selection would play e7-e5
    page.wait_for_timeout(50)
    assert page.evaluate("puzzleStep") == 1
    expect_piece(page, "e7", "bP")


def test_new_cancels_the_pending_reply_of_the_old_puzzle(page, base_url, fake):
    puzzles = iter([PUZZLE, {**PUZZLE, "id": "t2", "moves": ["d2d4", "d7d5"]}])
    fake.answers["puzzle"] = lambda args: next(puzzles)
    open_waiting(page, base_url, fake, paused=True)
    page.wait_for_function("() => puzzleBoard !== null && puzzleStep === 0")
    page.clock.run_for(800)
    help_button(page, HINT).click()
    play(page, "click", "e7", "e5")
    assert page.evaluate("puzzleStep") == 2
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 0")
    expect(help_button(page, HINT)).to_be_visible()
    page.clock.run_for(650)  # past the old reply timer (600 ms), short of the setup timer (700 ms)
    assert page.evaluate("puzzleStep") == 0
    page.clock.run_for(150)
    assert page.evaluate("puzzleStep") == 1
    assert page.evaluate("puzzleChess.fen()") == "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 1"


@pytest.mark.parametrize("themes, note", [
    (["mate", "mateIn2", "short", "smotheredMate"], "Matto affogato, matto in 2"),
    (["fork", "master", "pin", "sacrifice", "skewer"], "Forchetta, inchiodatura, sacrificio"),
    (["endgame", "short"], "Finale, due mosse"),
    (["fork", "pin", "sacrifice", "swallowstailMate"], "Matto a coda di rondine, forchetta, inchiodatura"),
    (["fork", "somethingNew"], "Forchetta"),
    (["somethingNew"], "Difficoltà 1500"),
], ids=["plain ones left out", "three", "only plain ones", "a mate first", "one unknown", "only unknown"])
def test_the_themes_shown(page, base_url, fake, themes, note):
    fake.answers["puzzle"] = {**PUZZLE, "themes": themes}
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    play(page, "click", "a7", "a6")
    expect_note(page, note)


@pytest.mark.parametrize("page, lang, status", [((320, 545), "it", "Non è questa"), ((320, 545), "en", "Not this one"),
                                                ((360, 616), "it", WRONG)], indirect=["page"], ids=["320-it", "320-en", "360-it"])
def test_a_wrong_move_says_to_try_again_where_it_fits(page, base_url, fake, lang, status):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    play(page, "click", "a7", "a6")
    expect_status(page, status)


def test_every_theme_of_the_database_has_a_name():
    with sqlite3.connect(f"{PUZZLE_DB.as_uri()}?mode=ro", uri=True) as db:
        themes = {theme for (row,) in db.execute("SELECT DISTINCT themes FROM puzzles") for theme in (row or "").split()}
    files = list((UI / "js" / "lang").glob("*.js"))
    assert len(files) > 1
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert {theme for theme in themes if f'"theme.{theme}":' not in text} == set(), file.name


@pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
def test_a_decided_puzzle_changes_language(page, base_url, fake):
    fake.answers.update(puzzle={**PUZZLE, "themes": ["fork", "backRankMate"]}, save_puzzle={"elo": 1190, "change": -10})
    page.clock.install()
    page.add_init_script("sessionStorage.review = '{\"puzzles\": true}';")
    page.goto(f"{base_url}/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    play(page, "click", "a7", "a6")
    expect_note(page, "Matto del corridoio, forchetta")
    choose_lang(page, "en")
    expect_status(page, "Not this one, try again")
    expect_note(page, "Back-rank mate, fork")
    expect(page.get_by_role("button", name="Show the solution")).to_be_visible()
    expect(page.get_by_role("button", name="Next puzzle")).to_be_enabled()
    expect_elo(page, "1190", "−10")


def test_the_keyboard_goes_from_one_puzzle_to_the_next(page, base_url, fake):
    """The focus is never lost, though the button pressed goes off or away."""
    helper, other = page.locator("#btn-puzzle-help"), page.locator("#btn-puzzle-new")
    fake.answers.update(puzzle=None, start_puzzles=None, save_puzzle=HOLD)
    open_waiting(page, base_url, fake)
    page.focus("#puzzle-start button")
    fake.answers["puzzle"] = PUZZLE
    page.keyboard.press("Enter")
    expect(helper).to_be_focused()
    page.wait_for_function("() => puzzleStep === 1")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    expect_status(page, "La soluzione")
    expect(other).to_be_disabled()
    resolve(page, "save_puzzle", {"elo": 1190, "change": -10})
    expect(other).to_be_focused()
    page.keyboard.press("Enter")
    expect(helper).to_be_focused()
    fake.answers["puzzle"] = HOLD
    page.wait_for_function("() => puzzleStep === 1")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    resolve(page, "save_puzzle", {"elo": 1190, "change": -10}, index=1)
    expect(other).to_be_focused()
    page.keyboard.press("Enter")
    page.wait_for_timeout(200)  # long enough for the browser to take the focus off
    reject(page, "puzzle", "error.storage", detail="boom")
    expect(other).to_be_focused()


def test_the_first_puzzle_takes_no_focus(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    assert page.evaluate("document.activeElement.tagName") == "MAIN"


# The two or three longest of the database together.
LONGEST = [["capturingDefender", "discoveredAttack", "queensideAttack"], ["attackingF2F7", "blindSwineMate", "kingsideAttack"],
           ["capturingDefender", "swallowstailMate"]]


def whole_note(page):
    return page.locator("#puzzle-note").evaluate("el => el.scrollHeight <= el.clientHeight + 1")


@pytest.mark.parametrize("themes", LONGEST, ids=["1", "2", "3"])
@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("width", [320, 360, 390, 480])
def test_the_note_is_never_cut(page, base_url, fake, width, lang, themes):
    page.set_viewport_size({"width": width, "height": 456 if width == 480 else 700})
    page.add_init_script(f"""localStorage.setItem("chessreview.lang", "{lang}");""")
    fake.answers["save_puzzle"] = {"elo": 1160, "change": -40}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], themes=themes)
    note = page.locator("#puzzle-note")
    page.click("#btn-puzzle-help")
    expect_elo(page, "1160", "−40")  # the points take room from the note
    expect(note).to_contain_text("e7")
    assert whole_note(page), note.text_content()
    play(page, "click", "e7", "e5")
    expect(note).not_to_contain_text("e7")
    assert whole_note(page), note.text_content()
    assert len(note.text_content()) > 10
    assert check(page, scrolls=True) == []


def test_the_note_follows_the_width_of_the_window(page, base_url, fake):
    page.set_viewport_size({"width": 600, "height": 800})
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], themes=LONGEST[0])
    page.click("#btn-puzzle-help")
    expect_note(page, "Il pezzo in e7 · Eliminazione del difensore, attacco di scoperta, attacco sull'ala di donna")
    page.set_viewport_size({"width": 320, "height": 800})
    expect(page.locator("#puzzle-note")).not_to_contain_text("ala di donna")
    assert whole_note(page)
    page.set_viewport_size({"width": 600, "height": 800})
    expect(page.locator("#puzzle-note")).to_contain_text("ala di donna")


@pytest.mark.parametrize("size", [(320, 402), (390, 800)], ids=["320x402", "390x800"])
def test_a_save_that_fails_leaves_the_board_where_it_is(page, base_url, fake, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.add_init_script("""sessionStorage.review = '{"puzzles": true}';""")
    fake.answers.update(puzzle=PUZZLE, save_puzzle=fail("error.storage", detail="boom"))
    page.goto(f"{base_url}/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    before = page.locator("#puzzle-board").bounding_box()
    page.click("#btn-puzzle-help")
    expect_note(page, "Errore puzzle: Errore nell'archivio dell'app: boom")
    assert page.locator("#puzzle-board").bounding_box() == before


def test_a_first_puzzle_that_fails_says_all(page, base_url, fake):
    page.set_viewport_size({"width": 320, "height": 545})
    page.add_init_script("""sessionStorage.review = '{"puzzles": true}';""")
    fake.answers["puzzle"] = fail("error.storage", detail="attempt to write a readonly database: error 8 in the library")
    page.goto(f"{base_url}/review.html")
    expect(page.locator("#puzzle-note")).to_contain_text("in the library")
    assert whole_note(page)


@pytest.mark.parametrize("page", [(1440, 900), (1280, 752), (480, 456)], indirect=True, ids=["1440x900", "1280x752", "480x456"])
def test_the_points_and_their_reason_move_nothing(page, base_url, fake):
    page.add_init_script("""sessionStorage.review = '{"puzzles": true}';""")
    fake.answers.update(puzzle=PUZZLE, save_puzzle={"elo": 1240, "change": 40, "speed": 20})
    page.goto(f"{base_url}/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    tops = lambda: [page.locator(at).bounding_box()["y"] for at in ("#puzzle-elo", "#puzzle-why", "#puzzle-title", "#puzzle-time")]
    before = tops()
    page.click("#btn-puzzle-help")
    expect_elo(page, "1240", "+40")
    expect(page.locator("#puzzle-why")).to_have_text("+20, +20 bonus tempo")
    assert tops() == before


@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("width", [320, 341, 390])
def test_every_theme_fits_beside_the_reason(page, base_url, fake, width, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    page.set_viewport_size({"width": width, "height": 700})
    fake.answers["save_puzzle"] = {"elo": 1240, "change": 40, "speed": 20}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    cut = page.evaluate("""() => {
        puzzleSolved = puzzleDecided = true;
        puzzleSeconds = 633;
        puzzleView = "solved";
        puzzleElo = { elo: 1240, change: 40, speed: 20 };
        const note = document.getElementById("puzzle-note"), themes = Object.keys(TRANSLATIONS.it).filter((key) => key.startsWith("theme."));
        return themes.map((key) => key.slice(6)).filter((theme) => {
            puzzleData.themes = [theme];
            showPuzzle();
            return note.scrollHeight > note.clientHeight + 1 || note.scrollWidth > note.clientWidth;
        });
    }""")
    assert cut == []


def test_tab_held_goes_past_the_help(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.click("#btn-puzzle-help")
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    page.focus("#btn-puzzle-help")
    page.keyboard.down("Tab")
    expect(page.locator("#btn-puzzle-new")).to_be_focused()
    page.keyboard.up("Tab")
    page.focus("#btn-puzzle-help")
    page.evaluate("""() => { window.stopped = !document.activeElement.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Tab", repeat: true, bubbles: true, cancelable: true })); }""")
    assert not page.evaluate("stopped")


def test_enter_held_on_the_solution_does_not_skip_it(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    play(page, "click", "a7", "a6")
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    page.focus("#btn-puzzle-help")
    for _ in range(3):
        page.keyboard.down("Enter")
    page.wait_for_timeout(200)
    expect_status(page, "La soluzione")
    assert len(asked(fake, "puzzle")) == 1
