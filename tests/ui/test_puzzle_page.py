"""The rules of the mini-puzzle on the loading screen of app/ui/, on the fake core."""
import pytest

from tests.ui.conftest import HOLD
from tests.ui.test_pages_offline import PUZZLE
from tests.ui.test_review_page import asked, fail, open_review

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

SOLVED = "Puzzle risolto!"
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


@pytest.mark.parametrize("lang, labels", [
    ("it", ["Principiante (400-800)", "Facile (800-1200)", "Intermedio (1200-1600)",
            "Avanzato (1600-2000)", "Esperto (2000-2400)", "Maestro (2400-2800)"]),
    ("en", ["Beginner (400-800)", "Easy (800-1200)", "Intermediate (1200-1600)",
            "Advanced (1600-2000)", "Expert (2000-2400)", "Master (2400-2800)"]),
], ids=["it", "en"])
def test_puzzle_difficulty_selector(page, base_url, fake, lang, labels):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    open_loading(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    assert page.input_value("#puzzle-difficulty") == "intermediate"
    options = page.locator("#puzzle-difficulty option")
    expect(options).to_have_text(labels)
    assert options.evaluate_all("els => els.map(el => el.value)") == [
        "beginner", "easy", "intermediate", "advanced", "expert", "master"]
    page.select_option("#puzzle-difficulty", "master")
    page.wait_for_function("() => puzzleStep === 1")
    assert asked(fake, "puzzle") == [{"difficulty": "intermediate"}, {"difficulty": "master"}]


@pytest.mark.parametrize("error, text", [
    (("error.puzzle_db", {}), "Il database dei puzzle manca: reinstalla l'app."),
    (("error.storage", {"detail": "boom"}), "Errore puzzle: Errore nell'archivio dell'app: boom"),
], ids=["no database", "other"])
def test_a_puzzle_that_does_not_load_says_why(page, base_url, fake, error, text):
    fake.answers["puzzle"] = fail(error[0], **error[1])
    open_loading(page, base_url, fake)
    expect(page.locator("#puzzle-status")).to_have_text(text)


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
    page.click(square("e7"))
    page.click("#btn-puzzle-new")  # the new board draws its squares without the selection highlight
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 1")
    page.click(square("e5"))  # a kept selection would play e7-e5
    assert page.evaluate("puzzleStep") == 1
    expect_piece(page, "e7", "bP")


@pytest.mark.parametrize("pending", ["setup", "reply"])
def test_new_cancels_the_pending_move_of_the_old_puzzle(page, base_url, fake, pending):
    puzzles = iter([PUZZLE, {**PUZZLE, "id": "t2", "moves": ["d2d4", "d7d5"]}])
    fake.answers["puzzle"] = lambda args: next(puzzles)
    open_loading(page, base_url, fake, paused=True)
    page.wait_for_function("() => puzzleBoard !== null && puzzleStep === 0")
    if pending == "reply":
        page.clock.run_for(800)
        play(page, "click", "e7", "e5")
        assert page.evaluate("puzzleStep") == 2
    page.click("#btn-puzzle-new")
    page.wait_for_function("() => puzzleData.id === 't2' && puzzleStep === 0")
    page.clock.run_for(650)  # past the old reply timer (600 ms), short of the setup timers (700 ms)
    assert page.evaluate("puzzleStep") == 0
    page.clock.run_for(150)
    assert page.evaluate("puzzleStep") == 1
    assert page.evaluate("puzzleChess.fen()") == "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 1"
