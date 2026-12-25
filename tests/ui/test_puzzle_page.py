"""The puzzle card of app/ui/, on the loading screen and alone: the rules, the Elo and the first level, on the fake core."""
import pytest

from tests.ui.conftest import HOLD, go_to
from tests.ui.test_pages_offline import PUZZLE
from tests.ui.test_review_page import asked, fail, open_review, resolve

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

SOLVED = "Puzzle risolto!"
FINISHED = "Puzzle finito."
WRONG = "Sbagliato!"
PROMOTION_FEN = "k7/4P3/8/8/8/7r/8/K7 b - - 0 1"
TWO_MATES_FEN = "7k/6pp/8/3n4/8/8/1R6/R5K1 b - - 0 1"  # after d5-c3, a1-a8 and b2-b8 both mate

both_inputs = pytest.mark.parametrize("how", ["click", "drag"])


def square(name):
    return f'#puzzle-board [data-square="{name}"]'


def open_loading(page, base_url, fake, **options):
    """The loading screen, its analysis never done."""
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake, **options)


def start_puzzle(page, base_url, fake, fen, moves, ready="puzzleStep === 1", **options):
    fake.answers["puzzle"] = {**PUZZLE, "fen": fen, "moves": moves}
    open_loading(page, base_url, fake, **options)
    page.wait_for_function(f"() => {ready}")


def play(page, how, source, target):
    if how == "click":
        page.click(square(source))
        page.click(square(target))
    else:
        page.drag_and_drop(square(source), square(target))


def expect_status(page, text):
    expect(page.locator("#puzzle-status")).to_contain_text(text)


def expect_piece(page, name, piece):
    expect(page.locator(f'{square(name)} img[data-piece="{piece}"]')).to_have_count(1)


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
    open_loading(page, base_url, fake)
    expect(page.locator("#puzzle-start")).to_be_visible()
    expect(page.locator("#puzzle-play")).to_be_hidden()
    expect(page.locator("#puzzle-status")).to_have_text("")
    expect(page.locator("#puzzle-level option")).to_have_text(labels)
    assert page.input_value("#puzzle-level") == "1200"
    page.select_option("#puzzle-level", "800")
    page.click("#puzzle-start button")
    page.wait_for_function("() => puzzleStep === 1")
    assert asked(fake, "start_puzzles") == [{"elo": 800}]
    expect(page.locator("#puzzle-start")).to_be_hidden()
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 800")
    expect_piece(page, "e4", "wP")


def test_a_level_that_is_not_saved_can_be_chosen_again(page, base_url, fake):
    fake.answers["puzzle"] = None
    fake.answers["start_puzzles"] = fail("error.storage", detail="boom")
    open_loading(page, base_url, fake)
    page.click("#puzzle-start button")
    expect_status(page, "Errore puzzle: Errore nell'archivio dell'app: boom")
    expect(page.locator("#puzzle-start button")).to_be_enabled()


def test_a_solved_puzzle_raises_the_elo(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(700)
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 1200")
    expect(page.locator("#puzzle-rating")).to_have_text("Difficoltà del puzzle: 1500")
    expect(page.locator("#puzzle-themes")).to_have_text("")  # they would help
    expect(page.locator("#btn-puzzle-new")).to_be_disabled()
    page.clock.run_for(5_000)
    play(page, "click", "e7", "e5")
    assert results(fake) == []
    page.clock.run_for(600)  # the reply: not the player's time
    page.clock.run_for(3_000)
    play(page, "click", "b8", "c6")
    expect_status(page, SOLVED)
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 1213 (+13)")
    expect(page.locator("#puzzle-themes")).to_have_text("opening")
    expect(page.locator("#btn-puzzle-solution")).to_be_hidden()
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    assert results(fake) == [saved(2, 2)]
    assert asked(fake, "save_puzzle")[0]["result"]["seconds"] == pytest.approx(8, abs=0.1)


@pytest.mark.parametrize("right", [0, 1])
def test_the_first_wrong_move_loses_and_the_puzzle_can_be_finished(page, base_url, fake, right):
    fake.answers["save_puzzle"] = {"elo": 1190, "change": -10}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    if right:
        play(page, "click", "e7", "e5")
        page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "a7", "a6")
    expect_status(page, WRONG)
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 1190 (−10)")
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()
    play(page, "click", "a7", "a5")  # wrong again, then a hint: already decided
    page.click("#btn-puzzle-hint")
    if not right:
        play(page, "click", "e7", "e5")
        page.wait_for_function("() => puzzleStep === 3")
    play(page, "click", "b8", "c6")
    expect_status(page, FINISHED)
    expect(page.locator("#btn-puzzle-solution")).to_be_hidden()
    assert results(fake) == [saved(2, right)]


def test_a_puzzle_that_moves_nothing_has_no_sign(page, base_url, fake):
    fake.answers["save_puzzle"] = {"elo": 100, "change": 0}  # lost at the lowest Elo
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    play(page, "click", "a7", "a6")
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 100 (0)")
    expect(page.locator("#puzzle-elo")).to_have_class("")


def test_a_hint_loses_and_colours_the_square(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.click("#btn-puzzle-hint")  # the opponent is still to move
    assert results(fake) == []
    page.clock.run_for(800)
    expect(page.locator("#btn-puzzle-solution")).to_be_hidden()
    page.click("#btn-puzzle-hint")
    expect_status(page, "e7")
    expect(page.locator("#puzzle-board .hint-square")).to_have_attribute("data-square", "e7")
    expect(page.locator("#btn-puzzle-solution")).to_be_visible()
    play(page, "click", "e7", "e5")
    expect(page.locator("#puzzle-board .hint-square")).to_have_count(0)
    assert results(fake) == [saved(2, 0)]


@pytest.mark.parametrize("lang", ["it", "en"])
@pytest.mark.parametrize("width", [360, 412, 430, 1024])
def test_the_points_and_the_solution_move_nothing(page, base_url, fake, width, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    page.set_viewport_size({"width": width, "height": 900})
    fake.answers["save_puzzle"] = {"elo": 1160, "change": -40}
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    places = lambda: [page.locator(at).bounding_box() for at in ("#puzzle-board", "#btn-puzzle-new", "#btn-puzzle-hint")]
    before = places()
    page.click("#btn-puzzle-hint")
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 1160 (−40)")
    expect(page.locator("#btn-puzzle-solution")).to_be_visible()
    assert places() == before


def test_the_hint_survives_a_resize_and_shows_the_selection(page, base_url, fake):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.set_viewport_size({"width": 844, "height": 390})
    page.click("#btn-puzzle-hint")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    expect(page.locator("#puzzle-board .hint-square")).to_have_attribute("data-square", "e7")
    colour = lambda: page.locator(square("e7")).evaluate("el => getComputedStyle(el).boxShadow")
    hinted = colour()
    page.click(square("e7"))
    assert colour() != hinted


@pytest.mark.parametrize("pending", [False, True], ids=["on the player's turn", "before the reply"])
def test_the_solution_plays_the_moves_left(page, base_url, fake, pending):
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"], ready="puzzleBoard !== null", paused=True)
    page.clock.run_for(800)
    page.click("#btn-puzzle-hint")
    if pending:
        play(page, "click", "e7", "e5")
    page.click("#btn-puzzle-solution")
    expect(page.locator("#btn-puzzle-solution")).to_be_hidden()
    play(page, "click", "g8", "f6")  # the board takes no more moves
    page.clock.run_for(5_000)
    assert page.evaluate("puzzleChess.history()") == ["e4", "e5", "Nf3", "Nc6"]
    expect_piece(page, "c6", "bN")
    assert results(fake) == [saved(2, 0)]


def test_points_that_are_not_saved_are_said(page, base_url, fake):
    fake.answers["save_puzzle"] = fail("error.storage", detail="boom")
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, "click", "a1", "a8")
    expect_status(page, "Errore puzzle: Errore nell'archivio dell'app: boom")
    expect(page.locator("#puzzle-elo")).to_have_text("Elo 1200")
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleStep === 1")


def test_the_next_puzzle_waits_for_the_points(page, base_url, fake):
    fake.answers["save_puzzle"] = HOLD
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, "click", "a1", "a8")
    expect_status(page, SOLVED)
    expect(page.locator("#btn-puzzle-new")).to_be_disabled()
    resolve(page, "save_puzzle", {"elo": 1213, "change": 13})
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()


def test_puzzles_open_from_the_list_without_an_analysis(page, base_url, fake):
    fake.answers.update(recent_accounts=[], puzzle=PUZZLE)
    page.goto(f"{base_url}/index.html")
    go_to(page, "puzzles")
    page.wait_for_url("**/review.html")
    page.wait_for_function("() => puzzleStep === 1")
    expect(page.locator(".puzzle-card h6")).to_have_text("Puzzle")
    expect(page.locator("#loading-progress-bar")).to_be_hidden()
    expect(page.locator("#loading h4")).to_be_hidden()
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
    open_loading(page, base_url, fake)
    expect(page.locator("#puzzle-status")).to_have_text(text)
    expect(page.locator("#btn-puzzle-new")).to_be_enabled()


@both_inputs
def test_underpromotion_gets_the_expected_piece(page, base_url, fake, how):
    start_puzzle(page, base_url, fake, PROMOTION_FEN, ["h3h4", "e7e8n"])
    play(page, how, "e7", "e8")
    expect_status(page, SOLVED)
    expect_piece(page, "e8", "wN")
    assert page.evaluate("puzzleChess.get('e8').type") == "n"


@both_inputs
def test_another_mate_solves_the_puzzle(page, base_url, fake, how):
    start_puzzle(page, base_url, fake, TWO_MATES_FEN, ["d5c3", "a1a8"])
    play(page, how, "b2", "b8")
    expect_status(page, SOLVED)
    expect_piece(page, "b8", "wR")


@both_inputs
def test_a_mate_on_other_squares_promotes_to_a_queen(page, base_url, fake, how):
    # The expected move underpromotes on purpose: with a plain one, this passes even if
    # the code applies the expected piece on every square.
    start_puzzle(page, base_url, fake, "k7/pp2P1P1/8/8/8/7r/5P1P/R5K1 b - - 0 1", ["h3h4", "g7g8n"])
    play(page, how, "e7", "e8")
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


def test_the_puzzle_board_follows_a_resize(page, base_url, fake):
    page.set_viewport_size({"width": 844, "height": 390})  # a phone on its side
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.set_viewport_size({"width": 390, "height": 844})  # turned upright during the analysis
    page.wait_for_timeout(300)
    board, wrapper, page_width = page.evaluate("""[
        document.querySelector('#puzzle-board .board-b72b1').offsetWidth,
        document.getElementById('puzzle-board').clientWidth,
        document.documentElement.scrollWidth]""")
    assert board <= wrapper and page_width <= 390


def test_a_resize_drops_the_puzzle_selection(page, base_url, fake):
    page.set_viewport_size({"width": 844, "height": 390})
    start_puzzle(page, base_url, fake, PUZZLE["fen"], PUZZLE["moves"])
    page.click(square("e7"))
    page.set_viewport_size({"width": 390, "height": 844})  # the redraw removes the highlight
    page.wait_for_timeout(300)
    page.click(square("e5"))  # e7-e5 is the solution: a kept selection would play it
    assert page.evaluate("puzzleStep") == 1
    expect_piece(page, "e7", "bP")


def test_new_drops_the_puzzle_selection(page, base_url, fake):
    puzzles = iter([PUZZLE, {**PUZZLE, "id": "t2"}])  # same moves: e7-e5 solves the new one too
    fake.answers["puzzle"] = lambda args: next(puzzles)
    open_loading(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    page.click("#btn-puzzle-hint")
    page.click(square("e7"))
    page.click("#btn-puzzle-new")  # the new board draws its squares without the selection highlight
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 1")
    page.click(square("e5"))  # a kept selection would play e7-e5
    assert page.evaluate("puzzleStep") == 1
    expect_piece(page, "e7", "bP")


def test_new_cancels_the_pending_reply_of_the_old_puzzle(page, base_url, fake):
    puzzles = iter([PUZZLE, {**PUZZLE, "id": "t2", "moves": ["d2d4", "d7d5"]}])
    fake.answers["puzzle"] = lambda args: next(puzzles)
    open_loading(page, base_url, fake, paused=True)
    page.wait_for_function("() => puzzleBoard !== null && puzzleStep === 0")
    page.clock.run_for(800)
    page.click("#btn-puzzle-hint")
    play(page, "click", "e7", "e5")
    assert page.evaluate("puzzleStep") == 2
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 0")
    expect(page.locator("#btn-puzzle-solution")).to_be_hidden()
    page.clock.run_for(650)  # past the old reply timer (600 ms), short of the setup timer (700 ms)
    assert page.evaluate("puzzleStep") == 0
    page.clock.run_for(150)
    assert page.evaluate("puzzleStep") == 1
    assert page.evaluate("puzzleChess.fen()") == "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 1"
