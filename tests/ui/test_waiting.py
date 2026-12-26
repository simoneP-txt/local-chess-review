"""The waiting screen of app/ui/: the steps of an analysis, its end, its errors, and the puzzle left alone, on the fake core."""
import re

import pytest

from tests.ui import boards
from tests.ui.conftest import DESKTOP, HOLD, PHONE, choose_lang, go_to
from tests.ui.test_list_page import asked
from tests.ui.test_review_page import ACTIVE, analysis, box, fail, held, open_review, overlaps, pgn, progress, reject, resolve

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

both = pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
desktop = pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
PLY = {"step": "ply", "move_number": 1, "color": "white", "san": "e4", "classification": "book", "eval_white_cp": 20}


def open_waiting(page, base_url, fake, lang="it", **options):
    """The analysis never ends by itself."""
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers.setdefault("analyze", HOLD)
    open_review(page, base_url, fake, **options)


def steps(page):
    """[state, text] of each step."""
    return page.evaluate("[...document.querySelectorAll('#wait-steps li')].map((li) => [li.className, li.textContent.trim()])")


def is_ready(page):
    expect(page.locator("#btn-open-review")).to_be_visible()
    expect(page.locator("#btn-open-review")).to_be_enabled()
    expect(page.locator("#btn-open-review")).to_have_text("Apri il riepilogo")


@both
def test_the_end_leaves_the_puzzle_alone(page, base_url, fake):
    open_waiting(page, base_url, fake)
    # Half-solve the puzzle: the setup and the reply play themselves.
    page.wait_for_function("() => puzzleStep === 1")
    boards.tap(page, "e7"), boards.tap(page, "e5")
    page.wait_for_function("() => puzzleStep === 3")
    fen = page.evaluate("puzzleChess.fen()")
    card, board = box(page, ".puzzle-card"), box(page, "#puzzle-board")
    focused = page.evaluate(ACTIVE)
    state = box(page, "#wait-state")

    resolve(page, "analyze", analysis())  # the analysis ends now
    is_ready(page)
    # Fire every pending timer: none may switch the screen or hide the button.
    page.clock.run_for(60_000)
    is_ready(page)
    expect(page.locator("#summary-screen")).to_be_hidden()
    assert page.evaluate("[puzzleChess.fen(), puzzleStep]") == [fen, 3]
    assert (box(page, ".puzzle-card"), box(page, "#puzzle-board"), box(page, "#wait-state")) == (card, board, state)
    assert not overlaps(state, card)
    assert page.evaluate(ACTIVE) == focused
    page.click("#btn-open-review")
    expect(page.locator("#summary-screen")).to_be_visible()
    assert page.evaluate("document.activeElement.tagName") == "MAIN"  # the keyboard follows the screen
    expect(page.locator("#waiting")).to_be_hidden()


def test_the_end_on_a_phone(page, base_url, fake):
    open_waiting(page, base_url, fake)
    expect(page.locator("#bar-title")).to_have_text("Analisi in corso")
    expect(page.locator("#btn-open-review")).to_be_hidden()
    expect(page.locator("#btn-leave")).to_be_hidden()  # the arrow does it
    resolve(page, "analyze", analysis())
    expect(page.get_by_text("Revisione pronta")).to_be_visible()
    expect(page.locator("#bar-title")).to_have_text("Analisi finita")
    expect(page.locator("#btn-open-review")).to_have_class(re.compile("amber"))
    expect(page.locator("#wait-number")).to_be_hidden()
    assert page.evaluate("localStorage.getItem('chessreview.last')") is None


@desktop
def test_the_end_on_a_pc(page, base_url, fake):
    open_waiting(page, base_url, fake)
    expect(page.locator("#btn-open-review")).to_be_visible()
    expect(page.locator("#btn-open-review")).to_be_disabled()
    expect(page.locator("#wait-title")).to_have_text("alpha contro beta")
    expect(page.locator("#wait-facts")).to_have_text("24 dicembre 2026 · 10 min · Italian Game")
    progress(page, step="searching", done=2, total=5)
    resolve(page, "analyze", analysis())
    expect(page.locator("#wait-end")).to_have_text("Analisi finita", use_inner_text=True)
    expect(page.locator("#wait-count")).to_have_text("posizione 5 di 5")
    expect(page.get_by_role("progressbar", name="Posizioni in analisi")).to_be_visible()  # true at the end too
    assert {state for state, _ in steps(page)} == {"done"}
    expect(page.locator("#wait-steps [aria-current]")).to_have_count(0)
    page.click("#btn-leave")
    page.wait_for_url("**/index.html")


@desktop
def test_cancel_goes_back_to_the_games(page, base_url, fake):
    open_waiting(page, base_url, fake)
    held(page, "analyze")
    page.get_by_role("button", name="Annulla").click()
    page.wait_for_url("**/index.html")
    page.wait_for_function("() => document.getElementById('bar')")
    assert asked(fake, "cancel_analysis")


@pytest.mark.parametrize("leave", ["arrow", "back button"])
def test_leaving_the_waiting_screen(page, base_url, fake, leave):
    open_waiting(page, base_url, fake)
    held(page, "analyze")
    page.click("#btn-back-nav") if leave == "arrow" else page.evaluate("fakeBackButton()")
    page.wait_for_url("**/index.html")


@desktop
def test_the_steps_follow_the_messages(page, base_url, fake):
    fake.answers.update(game=HOLD, game_details=HOLD)
    open_waiting(page, base_url, fake, depth=18)
    assert steps(page) == [["now", "Partita scaricata"], ["next", "Apertura"], ["next", "Posizioni in analisi"],
                           ["next", "Mosse classificate"]]
    # the last words are the current step, for the screen reader too
    current = page.locator("#wait-steps [aria-current=step]")
    expect(current).to_have_text("Partita scaricata")
    resolve(page, "game", {"white": "alpha", "black": "beta", "user_color": "white", "ended_at": 0})
    held(page, "analyze")
    assert steps(page)[1] == ["next", "Apertura"]  # no name until it is known
    resolve(page, "game_details", [{"id": 1, "opening": "Italian Game: Two Knights Defense", "accuracy": None}])
    assert steps(page)[1] == ["done", "Apertura: Italian Game"]
    for message, step, number, width in [
        ({"step": "waiting"}, "In attesa di un'altra ricerca", "0%", "0%"),
        ({"step": "starting"}, "Avvio dei motori", "0%", "0%"),
        ({"step": "searching", "done": 1, "total": 5}, "Posizioni in analisi", "20%", "20%"),
        (PLY, "Posizioni in analisi", "20%", "20%"),
        ({"step": "searching", "done": 5, "total": 5}, "Posizioni in analisi", "100%", "100%"),
        ({"step": "classifying"}, "Mosse classificate", "100%", "100%"),
        ({**PLY, "san": "e5", "color": "black"}, "Mosse classificate", "100%", "100%"),  # the last one comes after
    ]:
        progress(page, **message)
        expect(current).to_have_text(step)
        expect(page.locator("#wait-number")).to_have_text(number)
        expect(page.locator("#wait-meter")).to_have_attribute("aria-valuenow", number[:-1])
        assert page.locator("#wait-meter i").evaluate("el => el.style.width") == width
    assert asked(fake, "analyze") == [{"id": 1, "depth": 18}]
    assert asked(fake, "game") == [{"id": 1, "account": "alpha"}]
    assert asked(fake, "game_details") == [{"ids": [1]}]
    assert not asked(fake, "saved_review")


@desktop
@pytest.mark.parametrize("details", [[{"id": 1, "opening": None, "accuracy": None}], [], fail("error.storage", detail="boom")],
                         ids=["none", "no answer", "error"])
def test_a_game_without_an_opening_has_three_steps(page, base_url, fake, details):
    fake.answers["game_details"] = details
    open_waiting(page, base_url, fake)
    held(page, "analyze")
    expect(page.locator("#wait-steps li")).to_have_count(3)
    expect(page.locator("#wait-steps")).not_to_contain_text("Apertura")
    expect(page.locator("#wait-facts")).to_have_text("24 dicembre 2026 · 10 min")


def test_the_band_says_the_step_and_the_positions(page, base_url, fake):
    open_waiting(page, base_url, fake)
    progress(page, step="starting")
    expect(page.locator("#wait-now")).to_have_text("Avvio dei motori")
    progress(page, step="searching", done=47, total=76)
    expect(page.locator("#wait-now")).to_have_text("Posizioni in analisi")
    expect(page.locator("#wait-count")).to_have_text("47 di 76", use_inner_text=True)
    expect(page.locator("#wait-number")).to_have_text("61%")  # from the saved positions, when it starts there
    assert page.evaluate("parseFloat(document.querySelector('#wait-meter i').style.width)") == pytest.approx(61.8)


@desktop
def test_the_last_position(page, base_url, fake):
    open_waiting(page, base_url, fake)
    last = page.locator("#wait-last p")
    expect(last).to_be_hidden()
    page.click("#wait-last summary")
    expect(last).to_have_text("–")
    progress(page, step="ply", move_number=14, color="black", san="Nf6", classification="mistake", eval_white_cp=264)
    expect(last).to_have_text(re.compile(r"14… ♞cavallo f6\s+\?Errore\s+\+2,6"))
    for cp, san, text in [(-9980, "Qd8", "−M3"), (10000, "Qxf7#", "1-0"), (-3, "a3", "0,0")]:
        progress(page, step="ply", move_number=15, color="white", san=san, classification="best", eval_white_cp=cp)
        expect(last).to_have_text(re.compile(f"15\\. .*Migliore\\s+{text}", re.S))
    resolve(page, "analyze", analysis())
    progress(page, **{**PLY, "move_number": 40})  # the channel may come after the answer
    expect(last).to_contain_text("40. e4")
    is_ready(page)


@both
@pytest.mark.parametrize("detail", ["boom", "engine crashed " * 25], ids=["short", "long"])
def test_an_error_takes_the_place_of_the_state(page, base_url, fake, detail):
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    card, state = box(page, ".puzzle-card"), box(page, "#wait-state")
    reject(page, "analyze", "error.engine", detail=detail)
    note = page.locator("#wait-note")
    expect(note).to_have_text(f"Stockfish si è fermato con un errore: {detail}".strip())
    for message in ({"step": "starting"}, {"step": "searching", "done": 1, "total": 2}, PLY, {"step": "unsaved"}):
        progress(page, **message)  # late
    expect(note).to_contain_text("Stockfish si è fermato")
    for gone in ("#wait-number", "#wait-meter", "#wait-count", "#wait-steps", "#wait-last"):
        expect(page.locator(gone)).to_be_hidden()
    expect(page.locator("#btn-open-review")).to_have_text("Riprova")
    expect(page.locator("#puzzle-board")).to_be_visible()
    assert (box(page, ".puzzle-card"), box(page, "#wait-state")) == (card, state)
    assert asked(fake, "engine_limits")[1:] == [{}]  # whether the engines work


@both
def test_trying_again_after_an_error(page, base_url, fake):
    open_waiting(page, base_url, fake)
    progress(page, step="searching", done=3, total=5)
    page.evaluate("window.firstChannel = fakeChannel")
    progress(page, step="unsaved")
    reject(page, "analyze", "error.engine", detail="boom")
    page.wait_for_function("() => puzzleStep === 1")
    page.get_by_role("button", name="Riprova").click()
    held(page, "analyze", 1)
    expect(page.locator("#wait-number")).to_have_text("0%")
    expect(page.locator("#wait-note")).to_be_hidden()
    expect(page.locator("#bar-title")).to_have_text("Analisi in corso")
    page.evaluate("firstChannel.onmessage({step: 'searching', done: 5, total: 5})")  # of the analysis that failed
    expect(page.locator("#wait-number")).to_have_text("0%")
    progress(page, step="searching", done=4, total=5)
    expect(page.locator("#wait-number")).to_have_text("80%")
    resolve(page, "analyze", analysis(), index=1)
    is_ready(page)
    expect(page.locator("#wait-note")).to_be_hidden()  # this time it was saved
    assert page.evaluate("puzzleStep") == 1 and len(asked(fake, "puzzle")) == 1
    assert len(asked(fake, "game")) == 1
    page.click("#btn-open-review")
    expect(page.locator("#summary-screen")).to_be_visible()


def test_a_missing_game_says_so_and_the_puzzle_still_starts(page, base_url, fake):
    fake.answers.update(game=fail("error.game_not_found"), game_details=[])
    open_waiting(page, base_url, fake)
    expect(page.locator("#wait-note")).to_have_text("Partita non trovata.")
    page.wait_for_function("() => puzzleStep === 1")
    del fake.answers["game"]
    fake.answers["game"] = {"white": "alpha", "black": "beta", "user_color": "white", "ended_at": 0}
    page.click("#btn-open-review")
    held(page, "analyze")
    expect(page.locator("#bar-subtitle")).to_have_text("alpha contro beta")


@both
@pytest.mark.parametrize("lang, text", [("it", "troppo vecchio"), ("en", "too old")])
def test_a_phone_too_old_for_stockfish_is_told(page, base_url, fake, lang, text):
    open_waiting(page, base_url, fake, lang)
    reject(page, "analyze", "error.old_cpu")
    expect(page.locator("#wait-note")).to_contain_text(text)
    expect(page.locator("#btn-open-review")).to_be_hidden()  # trying again would change nothing


@both
@pytest.mark.parametrize("lang, text", [
    ("it", "Non salvata: se esci, andrà rifatta."), ("en", "Not saved: once you leave, it is lost."),
], ids=["it", "en"])
@pytest.mark.parametrize("late", [False, True], ids=["before the end", "after the end"])
def test_a_review_that_could_not_be_saved_says_so(page, base_url, fake, lang, text, late):
    open_waiting(page, base_url, fake, lang)
    progress(page, step="searching", done=1, total=5)
    note = page.locator("#wait-note")
    if late:
        resolve(page, "analyze", analysis())
        expect(page.locator("#btn-open-review")).to_be_enabled()
        expect(note).to_be_hidden()
        progress(page, step="unsaved")
    else:
        progress(page, step="unsaved")
        expect(note).to_be_hidden()  # there is no review yet
        resolve(page, "analyze", analysis())
    expect(note).to_have_text(text)
    expect(note).to_be_visible()
    expect(page.locator("#wait-status")).to_contain_text(text)
    assert page.evaluate("JSON.parse(sessionStorage.review).depth") == 15  # a reload has to analyze again


def test_the_end_is_heard_once_and_the_progress_never(page, base_url, fake):
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => window.fakeChannel")
    page.evaluate("""() => { window.heard = []; const status = document.getElementById("wait-status");
        new MutationObserver(() => heard.push(status.textContent)).observe(status, { childList: true, subtree: true, characterData: true }); }""")
    assert page.evaluate("[...document.querySelectorAll('#wait-state, #wait-state *')].filter((el) => el.ariaLive || el.role === 'status').length") == 0
    expect(page.locator("#wait-status")).to_have_attribute("role", "status")
    for done in range(1, 6):
        progress(page, step="searching", done=done, total=5)
    progress(page, step="classifying")
    resolve(page, "analyze", analysis())
    is_ready(page)
    progress(page, **PLY)
    assert page.evaluate("heard.map((text) => text.trim())") == ["Analisi finita."]


@both
def test_the_language_changes_at_the_end(page, base_url, fake):
    open_waiting(page, base_url, fake)
    resolve(page, "analyze", analysis())
    is_ready(page)
    page.evaluate("setLang('en')")
    expect(page.locator("#btn-open-review")).to_have_text("Open the summary")
    expect(page.locator("#wait-end")).to_have_text("Review ready" if page.viewport_size["width"] == 390 else "Analysis done",
                                                   use_inner_text=True)


def test_a_game_without_moves_ends_at_once(page, base_url, fake):
    nothing = {**analysis(), "moves": []}
    fake.answers["analyze"] = nothing
    open_waiting(page, base_url, fake, game=pgn(""))
    is_ready(page)
    assert page.evaluate("document.getElementById('wait-meter').ariaValueNow") == "100"


def test_the_arrow_keys_raise_nothing(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    open_waiting(page, base_url, fake)
    resolve(page, "analyze", analysis())
    is_ready(page)
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowRight")
    assert errors == []


@pytest.mark.parametrize("page, shown", [((1440, 900), True), ((390, 844), True), ((341, 708), True), ((320, 545), False)],
                         indirect=["page"], ids=["1440x900", "390x844", "341x708", "320x545"])
def test_the_phrase_over_the_puzzle(page, base_url, fake, shown):
    phrase, board = page.locator(".puzzle-intro"), page.locator("#puzzle-board")
    open_waiting(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    expect(phrase).to_be_visible(visible=shown)
    before = board.bounding_box()
    resolve(page, "analyze", analysis())
    is_ready(page)
    expect(phrase).to_be_hidden()  # nothing to wait for any more
    assert board.bounding_box() == before


@desktop
def test_the_puzzle_page_has_no_phrase(page, base_url, fake):
    open_waiting(page, base_url, fake)
    go_to(page, "puzzles")
    expect(page.locator("#puzzles .puzzle-card")).to_be_visible()
    expect(page.locator(".puzzle-intro")).to_be_hidden()


@both
def test_the_waiting_screen_draws_nothing_while_it_waits(page, base_url, fake):
    """On a phone an animation takes the cores from the engines: the analysis was two to three times slower."""
    open_waiting(page, base_url, fake)
    progress(page, step="searching", done=1, total=5)
    page.wait_for_function("() => puzzleStep === 1")
    page.wait_for_timeout(300)
    page.evaluate("""() => { window.writes = [];
        new MutationObserver((list) => writes.push(...list.map((change) => change.target.id || change.target.className)))
            .observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true }); }""")
    animated = "document.getAnimations().map((a) => a.effect.target.id)"
    assert page.evaluate(animated) == []
    drawn = lambda: [at for at in page.evaluate("writes") if at != "puzzle-time"]
    page.wait_for_timeout(1500)
    assert drawn() == []  # between two messages
    assert len(page.evaluate("writes")) in (1, 2)  # the clock of the puzzle, once a second
    progress(page, step="searching", done=1, total=5)
    assert drawn() == []  # a message that changes nothing
    progress(page, step="searching", done=2, total=5)
    assert page.evaluate(animated) == []
    written = page.evaluate("writes")
    assert "wait-count" in written and not {"wait-steps", "wait-title", "wait-status", "btn-open-review"} & set(written)
    assert page.evaluate("""[...document.querySelectorAll("#waiting, #wait-state, #wait-state *")].every((el) =>
        ["", "::before", "::after"].every((part) => { const s = getComputedStyle(el, part);
            return s.animationName === "none" && s.transitionDuration === "0s"; }))""")


@both
def test_a_saved_review_that_is_not_there_says_so(page, base_url, fake):
    fake.answers["saved_review"] = fail("error.no_review")
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#wait-note")).to_have_text("Nessuna analisi salvata per questa partita.")
    expect(page.locator("#wait-note")).to_be_visible()
    expect(page.locator("#bar-title")).to_have_text("Riepilogo", use_inner_text=False)
    expect(page.locator("#summary-screen")).to_be_hidden()
    for hidden in ("#wait-number", "#wait-meter", ".puzzle-card", "#btn-open-review"):
        expect(page.locator(hidden)).to_be_hidden()


def test_a_saved_review_shows_no_analysis_while_it_opens(page, base_url, fake):
    fake.answers["saved_review"] = HOLD
    open_review(page, base_url, fake, depth=None)
    held(page, "saved_review")
    expect(page.locator("#wait-number")).to_be_hidden()
    # there before the error: a screen reader says what changes in it, not what appears with it
    assert page.locator("#wait-status").evaluate("el => el.checkVisibility({ visibilityProperty: true })")
    reject(page, "saved_review", "error.no_review")
    expect(page.locator("#wait-status")).to_contain_text("Nessuna analisi salvata")


@pytest.mark.parametrize("page, column", [((855, 475), True), ((854, 475), False), ((760, 400), False)],
                         indirect=["page"], ids=["9:5", "just under", "too narrow for a column"])
def test_a_low_window_has_the_column_or_the_low_band(page, base_url, fake, column):
    open_waiting(page, base_url, fake)
    progress(page, step="unsaved")
    resolve(page, "analyze", analysis())
    is_ready(page)
    title = page.locator("#wait-end")
    expect(title).to_be_visible() if column else expect(title).to_be_hidden()  # the low band has room for the notice only
    expect(page.locator("#wait-note")).to_be_visible()
    height = box(page, "#wait-state")[3]
    assert height == (page.viewport_size["height"] - 44 if column else 56)
