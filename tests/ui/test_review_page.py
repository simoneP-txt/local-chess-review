"""The review page of app/ui/: the loading screen, the summary, the moves and the explorer, on the fake core."""
import functools
import json
import re

import pytest

from analyzer import GameAnalyzer
from tests.engine_replay import ScriptedEngine, patch_popen
from tests.ui.conftest import DESKTOP, HOLD, PHONE, SIDEWAYS, CoreError, close_menu, open_engine
from tests.ui.test_list_page import asked, card
from tests.ui.test_pages_offline import PUZZLE

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

ACTIVE = "document.activeElement.tagName + '#' + document.activeElement.id"
SETTINGS = {"depth": 15, "explore_depth": 15, "engines": 4, "cache_limit_mb": None, "cache_used_bytes": 0}
SETTINGS_SENT = {key: value for key, value in SETTINGS.items() if key != "cache_used_bytes"}


def pgn(moves, fen=None):
    setup = f'[SetUp "1"]\n[FEN "{fen}"]\n' if fen else ""
    return f'[Event "Test"]\n[White "alpha"]\n[Black "beta"]\n[Result "*"]\n{setup}\n{moves} *\n'


GAME = pgn("1. e4 e5 2. Nf3 Nc6")
FEN_GAME = pgn("1. e4 Kd7 2. e5", "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
BLACK_FEN_GAME = pgn("1... e5 2. Kd2 Kd7", "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1")
UNDERPROMOTION_GAME = pgn("1. h4 g5 2. hxg5 Nf6 3. g6 Rg8 4. gxh7 a6 5. hxg8=N")


@functools.cache
def _analysis_json(game):
    with patch_popen(lambda path: ScriptedEngine()):
        return json.dumps(GameAnalyzer("scripted", depth=15, threads=1).analyze_pgn(game, 1510, 1498))


def analysis(game=GAME):
    """What `analyze` answers: the Python analyzer's result, which has the core's keys."""
    return json.loads(_analysis_json(game))


def explored(classification="good", eval_white_cp=35, best=("g8f6", "Nf6"), depth=15):
    """What `explore` answers."""
    played = {**analysis()["moves"][0], "classification": classification}
    return {"eval_white_cp": eval_white_cp, "wp_white": 0.53, "best_move_uci": best[0],
            "best_move_san": best[1], "depth": depth, "played": played}


def fail(key, **params):
    def answer(args):
        raise CoreError(key, **params)
    return answer


def open_review(page, base_url, fake, game=GAME, depth=15, paused=False, **fields):
    """Opens review.html as the list does: with a depth the page analyzes, without it reopens.
    `fake.answers` set before the call win over these."""
    page.clock.install()  # time runs normally until a test calls clock.run_for()
    if paused:
        page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 3600)
    session = {"id": 1, "account": "alpha", **({"depth": depth} if depth else {})}
    page.add_init_script(f"sessionStorage.review = {json.dumps(json.dumps(session))};")
    answers = {
        "game": {**card(**{"white_country": "IT", "black_country": "FR", **fields}), "pgn": game},
        "analyze": analysis(game), "saved_review": {"depth": 15, "analysis": analysis(game)},
        "puzzle": PUZZLE, "save_puzzle": {"elo": 1213, "change": 13}, "settings": SETTINGS, "recent_accounts": [],
    }
    for command, answer in answers.items():
        fake.answers.setdefault(command, answer)
    page.goto(f"{base_url}/review.html")


def start_review(page, base_url, fake, game=GAME, **fields):
    """Opens the move-by-move review of this game, from its saved analysis."""
    open_review(page, base_url, fake, game, depth=None, **fields)
    page.click("#btn-start-review")


def held(page, command, index=0):
    page.wait_for_function(f"() => fakeHeld.{command}?.length > {index}")


def resolve(page, command, value, index=0):
    held(page, command, index)
    page.evaluate("async ([c, i, v]) => { fakeHeld[c][i].resolve(v); await new Promise((done) => setTimeout(done)); }",
                  [command, index, value])


def reject(page, command, key, index=0, **params):
    held(page, command, index)
    page.evaluate("([c, i, e]) => fakeHeld[c][i].reject(e)", [command, index, {"key": key, "params": params}])


def progress(page, **message):
    page.wait_for_function("() => window.fakeChannel")
    page.evaluate("message => fakeChannel.onmessage(message)", message)


def box(page, selector):
    """[x, y, width, height] in document coordinates, so scrolling does not change it."""
    return page.evaluate(
        """selector => {
            const r = document.querySelector(selector).getBoundingClientRect();
            return [r.x + scrollX, r.y + scrollY, r.width, r.height];
        }""",
        selector,
    )


def overlaps(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def piece_on(page, square):
    """data-piece of the piece on this square of the main board, None when the square is empty."""
    return page.evaluate("sel => document.querySelector(sel)?.dataset.piece ?? null",
                         f'#board [data-square="{square}"] img')


def play(page, source, target, how="click"):
    source, target = (f'#board [data-square="{name}"]' for name in (source, target))
    if how == "click":
        page.click(source)
        page.click(target)
    else:
        page.drag_and_drop(source, target)


def touch_drag(page, source, target):
    """A finger from one element to another, as the browser gets it: it scrolls what may scroll."""
    def centre(selector):
        x, y, width, height = page.eval_on_selector(
            selector, "el => { const r = el.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }")
        return {"x": x + width / 2, "y": y + height / 2}

    start, end = centre(source), centre(target)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [start]})
    for step in range(1, 11):
        point = {key: start[key] + (end[key] - start[key]) * step / 10 for key in start}
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [point]})
        page.wait_for_timeout(30)  # chessboard.js throttles the moves of a drag
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def overlay(page, square):
    return page.locator(f'#board [data-square="{square}"] .square-tag-overlay')


def arrows(page):
    return page.locator("#arrow-layer line")


# ---------- loading screen ----------

@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
@pytest.mark.parametrize("dismiss_first", [False, True], ids=["open", "dismiss-then-open"])
def test_ready_notice_leaves_the_puzzle_alone(page, base_url, fake, dismiss_first):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    # Half-solve the puzzle: the setup move plays itself, the test plays e7-e5 by
    # click-to-move, the reply plays itself.
    page.wait_for_function("() => puzzleStep === 1")
    page.click('#puzzle-board [data-square="e7"]')
    page.click('#puzzle-board [data-square="e5"]')
    page.wait_for_function("() => puzzleStep === 3")
    fen = page.evaluate("puzzleChess.fen()")
    board_box = box(page, "#puzzle-board")
    focused = page.evaluate(ACTIVE)

    resolve(page, "analyze", analysis())  # the analysis ends now
    expect(page.locator("#review-ready")).to_be_visible()
    # Fire every pending timer: none may switch the screen or hide the notice.
    page.clock.run_for(60_000)
    expect(page.get_by_text("Revisione pronta")).to_be_visible()
    expect(page.locator("#loading-status")).to_be_hidden()
    expect(page.locator("#summary-screen")).to_be_hidden()
    expect(page.locator("#loading")).to_be_visible()
    assert page.evaluate("puzzleChess.fen()") == fen
    assert page.evaluate("puzzleStep") == 3
    assert box(page, "#puzzle-board") == board_box
    assert not overlaps(box(page, "#review-ready"), box(page, ".puzzle-card"))
    assert page.evaluate(ACTIVE) == focused
    row = page.locator("#loading-row")
    expect(row).to_have_attribute("aria-live", "polite")
    expect(row.locator("#btn-open-review")).to_be_visible()
    expect(row.get_by_role("button", name="Chiudi")).to_have_attribute("id", "btn-dismiss-ready")
    assert "progress-bar-animated" not in page.get_attribute("#loading-progress-bar", "class")

    if dismiss_first:
        page.click("#btn-dismiss-ready")
        expect(page.get_by_text("Revisione pronta")).to_be_hidden()
        expect(page.locator("#btn-dismiss-ready")).to_be_hidden()
        expect(page.locator("#btn-open-review")).to_be_visible()
        expect(page.locator("#summary-screen")).to_be_hidden()
        assert box(page, "#puzzle-board") == board_box

    page.click("#btn-open-review")
    expect(page.locator("#summary-screen")).to_be_visible()
    expect(page.locator("#loading")).to_be_hidden()


@pytest.mark.parametrize("detail", ["boom", "engine crashed " * 25], ids=["short", "long"])
def test_analysis_error_shows_in_the_status_row_and_keeps_the_puzzle(page, base_url, fake, detail):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    puzzle_card = box(page, ".puzzle-card")
    reject(page, "analyze", "error.engine", detail=detail)
    status = page.locator("#loading-status")
    expect(status).to_contain_text(f"Stockfish si è fermato con un errore: {detail}".strip())
    expect(status).to_have_class(re.compile("loading-error"))
    assert detail in status.get_attribute("title")  # the text is clamped to two lines
    progress(page, step="starting")  # a message that arrives late
    expect(status).to_contain_text("Stockfish si è fermato")
    bar = page.locator("#loading-progress-bar")
    expect(bar).to_have_class(re.compile("bg-danger"))
    expect(bar).not_to_have_class(re.compile("progress-bar-animated|bg-primary"))
    expect(page.locator("#puzzle-board")).to_be_visible()
    assert box(page, ".puzzle-card") == puzzle_card


@pytest.mark.parametrize("lang, text", [("it", "troppo vecchio"), ("en", "too old")])
def test_a_phone_too_old_for_stockfish_is_told(page, base_url, fake, lang, text):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    reject(page, "analyze", "error.old_cpu")
    expect(page.locator("#loading-status")).to_contain_text(text)


def test_ready_notice_in_english(page, base_url, fake):
    page.add_init_script('localStorage.setItem("chessreview.lang", "en");')
    open_review(page, base_url, fake)
    expect(page.get_by_text("Review ready")).to_be_visible()
    expect(page.get_by_role("button", name="Open review")).to_be_visible()
    expect(page.locator("#review-unsaved")).to_be_hidden()


@pytest.mark.parametrize("lang, text", [
    ("it", "La revisione è pronta ma non si è potuta salvare: quando esci, andrà rifatta."),
    ("en", "The review is ready but could not be saved: once you leave, it has to be run again."),
], ids=["it", "en"])
def test_a_review_that_could_not_be_saved_says_so(page, base_url, fake, lang, text):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    progress(page, step="searching", done=1, total=5)
    counter = page.locator("#loading-status").inner_text()
    progress(page, step="ply", move_number=1, color="white", san="e4", classification="book", eval_white_cp=20)
    expect(page.locator("#loading-status")).to_have_text(counter)  # a classified move says nothing yet
    progress(page, step="unsaved")
    expect(page.locator("#loading-status")).to_have_text(counter)  # the counter stays
    unsaved = page.locator("#review-unsaved")
    expect(unsaved).to_be_hidden()  # there is no review yet
    resolve(page, "analyze", analysis())
    expect(page.locator("#review-ready")).to_be_visible()
    expect(unsaved).to_have_text(text)


def test_arrow_keys_on_the_loading_screen_raise_nothing(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    open_review(page, base_url, fake)
    expect(page.locator("#review-ready")).to_be_visible()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowRight")
    assert errors == []


def test_missing_game_shows_the_error_and_the_puzzle_still_starts(page, base_url, fake):
    fake.answers["game"] = fail("error.game_not_found")
    open_review(page, base_url, fake)
    expect(page.locator("#loading-status")).to_have_text("Partita non trovata.")
    page.wait_for_function("() => puzzleStep === 1")


def test_the_counter_follows_the_positions(page, base_url, fake):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake, depth=18)
    status, bar = page.locator("#loading-status"), page.locator("#loading-progress-bar")
    for message, text, width in [
        ({"step": "waiting"}, "Aspetto che Stockfish finisca la ricerca di prima...", "0%"),
        ({"step": "starting"}, "Avvio di Stockfish...", "0%"),
        ({"step": "searching", "done": 1, "total": 5}, "Stockfish: 1 di 5 posizioni", "20%"),
        ({"step": "searching", "done": 5, "total": 5}, "Stockfish: 5 di 5 posizioni", "100%"),
        ({"step": "classifying"}, "Calcolo classi e precisione...", "100%"),
    ]:
        progress(page, **message)
        expect(status).to_have_text(text)
        assert bar.evaluate("el => el.style.width") == width
    assert asked(fake, "analyze") == [{"id": 1, "depth": 18}]
    assert asked(fake, "game") == [{"id": 1, "account": "alpha"}]
    assert not asked(fake, "saved_review")
    # light on the dark page (Bootstrap's text-muted is for a light one)
    assert status.evaluate("el => getComputedStyle(el).color") == "rgb(201, 197, 191)"


def test_the_loading_screen_draws_nothing_while_it_waits(page, base_url, fake):
    """On a phone an animation takes the cores from the engines: the analysis was two to three times slower."""
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    progress(page, step="searching", done=1, total=5)
    page.wait_for_function("() => puzzleStep === 1")
    page.wait_for_timeout(300)
    assert page.evaluate("document.getAnimations().map((a) => a.effect.target.id)") == []


def test_the_counter_starts_from_the_saved_positions(page, base_url, fake):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    progress(page, step="searching", done=20, total=34)
    expect(page.locator("#loading-status")).to_have_text("Stockfish: 20 di 34 posizioni")
    assert page.evaluate("parseFloat(document.getElementById('loading-progress-bar').style.width)") == pytest.approx(58.8)


@pytest.mark.parametrize("lang", ["it", "en"])
def test_the_status_row_keeps_its_height(page, base_url, fake, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    page.wait_for_function("() => puzzleStep === 1")
    boxes = lambda: (box(page, "#loading-row"), box(page, ".puzzle-card")[:2])
    before = boxes()
    for message in [{"step": "waiting"}, {"step": "starting"}, {"step": "searching", "done": 100, "total": 200},
                    {"step": "classifying"}]:
        progress(page, **message)
        assert boxes() == before, message
    resolve(page, "analyze", analysis())
    expect(page.locator("#review-ready")).to_be_visible()
    assert boxes() == before


def test_the_eval_bar_shows_the_sign_on_a_phone(page, base_url, fake):
    start_review(page, base_url, fake)
    page.evaluate("setEvalBar(0.02, -950)")
    text = page.locator("#eval-bar-text")
    expect(text).to_have_text("-9.5")
    assert page.evaluate("getComputedStyle(document.getElementById('eval-bar')).overflow") == "visible"


def test_the_page_stays_on_the_board_from_move_to_move(page, base_url, fake):
    """On a phone the list of the moves is below the board: it scrolls alone to the current move."""
    moves = " ".join(f"{n}. Nf3 Nf6 {n + 1}. Ng1 Ng8" for n in range(1, 40, 2))
    start_review(page, base_url, fake, pgn(moves))
    page.wait_for_selector("#board img")
    for move in ("#btn-next", "#btn-end"):  # clicked by script: Playwright would scroll to the button
        page.locator(move).evaluate("button => button.click()")
        page.wait_for_function("""() => {
            const row = document.querySelector(".move-row.active").getBoundingClientRect();
            const list = document.getElementById("moves-list").getBoundingClientRect();
            return row.top >= list.top - 1 && row.bottom <= list.bottom + 1; }""")
        page.wait_for_timeout(600)  # a smooth scroll of the page would be over
        assert page.evaluate("scrollY") == 0


@pytest.mark.parametrize("page", [SIDEWAYS], indirect=True, ids=["844x360"])
def test_a_whole_board_shows_on_a_phone_held_sideways(page, base_url, fake):
    open_review(page, base_url, fake)
    page.wait_for_selector("#puzzle-board img")
    assert page.locator("#puzzle-board").bounding_box()["height"] <= 360
    page.click("#btn-open-review")
    page.click("#btn-start-review")
    page.wait_for_selector("#board img")
    bar = page.locator("#bar").bounding_box()["height"]
    assert 270 <= page.locator("#board").bounding_box()["height"] <= 360 - bar


def test_a_saved_review_opens_on_the_summary(page, base_url, fake):
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#summary-screen")).to_be_visible()
    expect(page.locator("#loading")).to_be_hidden()
    expect(page.locator("#summary-white-name")).to_have_text("alpha")
    expect(page.locator("#summary-white-meta")).to_contain_text("Elo 1510")
    expect(page.locator("#bar-title")).to_have_text("Riepilogo")
    expect(page.locator("#bar-subtitle")).to_have_text("contro beta")
    assert asked(fake, "saved_review") == [{"id": 1}]
    assert not asked(fake, "analyze") and not asked(fake, "puzzle")


def test_a_lichess_summary_names_the_scale(page, base_url, fake):
    open_review(page, base_url, fake, depth=None, site="lichess")
    expect(page.locator("#summary-scale")).to_have_text("Sulla scala di Chess.com")


def test_a_chesscom_summary_needs_no_scale(page, base_url, fake):
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#summary-screen")).to_be_visible()
    expect(page.locator("#summary-scale")).to_be_hidden()


def test_a_missing_saved_review_says_so(page, base_url, fake):
    fake.answers["saved_review"] = fail("error.no_review")
    open_review(page, base_url, fake, depth=None)
    expect(page.locator("#loading-status")).to_have_text("Nessuna analisi salvata per questa partita.")
    expect(page.locator("#summary-screen")).to_be_hidden()
    for hidden in ("#loading h4", "#loading .progress", ".puzzle-card"):
        expect(page.locator(hidden)).to_be_hidden()


@pytest.mark.parametrize("leave", ["arrow", "back button"])
def test_leaving_the_loading_screen(page, base_url, fake, leave):
    fake.answers["analyze"] = HOLD
    open_review(page, base_url, fake)
    held(page, "analyze")
    page.click("#btn-back-nav") if leave == "arrow" else page.evaluate("fakeBackButton()")
    page.wait_for_url("**/index.html")


def test_the_back_button_goes_one_screen_back(page, base_url, fake):
    start_review(page, base_url, fake)
    page.evaluate("fakeBackButton()")
    expect(page.locator("#summary-screen")).to_be_visible()
    expect(page.locator("#main")).to_be_hidden()
    page.evaluate("fakeBackButton()")
    page.wait_for_url("**/index.html")


def test_a_forced_move(page, base_url, fake):
    result = analysis()
    result["moves"][0] |= {"classification": "forced", "is_best": True}
    result["move_counts"] = {"white": {"forced": 1, "best": 1}, "black": {"best": 2}}
    fake.answers["saved_review"] = {"depth": 15, "analysis": result}
    open_review(page, base_url, fake, depth=None)
    expect(page.locator(".stat-move-row", has_text="Forzata")).to_contain_text("□")
    page.click("#btn-start-review")
    page.click("#btn-next")
    expect(overlay(page, "e4")).to_have_text("□")
    expect(overlay(page, "e4")).to_have_class(re.compile("tag-forced"))
    expect(page.locator("#current-move-info")).to_contain_text("□ Forzata")
    expect(page.locator(".move-row").first).to_contain_text("□ Forzata")
    expect(page.locator("#move-commentary")).to_be_hidden()
    expect(arrows(page)).to_have_count(0)


def test_names_with_html_stay_text(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)">'
    start_review(page, base_url, fake, white=evil, black="Stockfish", black_ai=3, black_rating=None,
                 white_avatar="javascript:alert(1)", white_country="<b>")
    expect(page.locator("#player-bottom .player-name")).to_contain_text(evil)
    expect(page.locator("#bar-subtitle")).to_have_text("contro Stockfish livello 3")
    expect(page.locator("#player-top .player-name")).to_contain_text("Stockfish livello 3")
    assert page.locator('#main img[src="x"], #main .player-avatar img, #main .player-name b').count() == 0
    page.click("#btn-back-summary")
    expect(page.locator("#summary-white-name")).to_have_text(evil)
    expect(page.locator("#summary-black-name")).to_have_text("Stockfish livello 3")


def test_what_the_explorer_adds_is_readable(page, base_url, fake):
    """WCAG contrast of the new tags and of the explorer's row: 3:1 for a lone symbol, 4.5:1 for text."""
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    expect(page.locator("#variation-eval")).to_have_text("eval +0.35")
    low = page.evaluate("""() => {
        const light = (css) => {
            const [r, g, b] = css.match(/[\\d.]+/g).map(Number).map((v) => v / 255)
                .map((v) => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        const behind = (el) => getComputedStyle(el).backgroundColor === "rgba(0, 0, 0, 0)"
            ? behind(el.parentElement) : getComputedStyle(el).backgroundColor;
        const low = [];
        const check = (name, el, least) => {
            const [a, b] = [light(getComputedStyle(el).color), light(behind(el))].sort((x, y) => y - x);
            const ratio = (a + 0.05) / (b + 0.05);
            if (ratio < least) low.push(`${name}: ${ratio.toFixed(2)}`);
        };
        for (const [tag, base, row, least] of [
            ["forced", "square-tag-overlay", "", 3], ["forced", "badge-circle", "", 3], ["forced", "badge", "", 4.5],
            ["forced", "move-tag", "move-row", 4.5], ["forced", "move-tag", "move-row active", 4.5],
            ["pending", "square-tag-overlay", "", 3], ["pending", "badge-circle", "", 3],
        ]) {
            const holder = document.body.appendChild(document.createElement("div"));
            holder.className = row;
            const el = holder.appendChild(document.createElement("span"));
            el.className = `${base} tag-${tag}`;
            check(`${tag} ${base} ${row}`, el, least);
            holder.remove();
        }
        for (const text of ["#variation-banner strong", ".tried-move", "#variation-eval", "#variation-best",
                            "#btn-variation-back"]) {
            check(text, document.querySelector(text), 4.5);
        }
        return low;
    }""")
    assert low == []


# ---------- board ----------

def test_review_starts_from_the_game_fen(page, base_url, fake):
    start_review(page, base_url, fake, FEN_GAME)
    fen_squares, fen_pieces = ("e1", "a1", "e2", "e8"), ["wK", None, "wP", "bK"]
    assert [piece_on(page, name) for name in fen_squares] == fen_pieces
    page.click("#btn-next")
    page.click("#btn-next")
    assert [piece_on(page, name) for name in ("d7", "e4", "e8")] == ["bK", "wP", None]
    page.click("#btn-start")
    assert [piece_on(page, name) for name in fen_squares] == fen_pieces
    # The continuation plays its first move at once: Kf8, the first legal move, so the fake engine's line.
    status = page.evaluate(
        "goToPly(1); startContinuation(); document.getElementById('continuation-status').textContent")
    assert status == "Mossa 1/1: Kf8"
    expect(page.locator('#board [data-square="f8"] img[data-piece="bK"]')).to_have_count(1)  # the move is animated


def test_review_starts_from_a_fen_with_black_to_move(page, base_url, fake):
    start_review(page, base_url, fake, BLACK_FEN_GAME)
    fen_squares, fen_pieces = ("e8", "e7", "e1", "e5", "a1"), ["bK", "bP", "wK", None, None]
    assert [piece_on(page, name) for name in fen_squares] == fen_pieces
    assert page.evaluate("chess.fen()") == "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1"
    expect(page.locator(".move-row").first).to_contain_text("1... e5")
    page.click("#btn-next")
    page.click("#btn-next")
    assert [piece_on(page, name) for name in ("e5", "d2", "e1", "e7")] == ["bP", "wK", None, None]
    page.click("#btn-start")
    assert [piece_on(page, name) for name in fen_squares] == fen_pieces
    status = page.evaluate(
        "goToPly(1); startContinuation(); document.getElementById('continuation-status').textContent")
    assert status == "Mossa 1/1: Kf2"


@pytest.mark.parametrize("how", ["click", "drag"])
def test_replaying_an_underpromotion_moves_forward(page, base_url, fake, how):
    start_review(page, base_url, fake, UNDERPROMOTION_GAME)
    page.evaluate("goToPly(8)")
    play(page, "h7", "g8", how)  # 5. hxg8=N, the game move
    assert page.evaluate("currentPly") == 9
    expect(page.locator("#variation-banner")).to_be_hidden()
    assert piece_on(page, "g8") == "wN"


def test_playing_the_game_move_on_the_board_moves_the_clocks(page, base_url, fake):
    start_review(page, base_url, fake, pgn("1. e4 {[%clk 0:09:50]} e5 {[%clk 0:09:57]}"))
    clock = page.locator('[data-clock-color="white"]')
    before = clock.inner_text()
    play(page, "e2", "e4")
    expect(clock).to_have_text("9:50")
    assert before != "9:50"


def test_a_converted_rating_reaches_only_the_explorer(page, base_url, fake):
    """A Lichess card has the site's rating, the analysis the one on the Chess.com scale."""
    fake.answers["explore"] = explored()
    open_review(page, base_url, fake, depth=None, white_rating=1900)
    expect(page.locator("#summary-white-meta")).to_contain_text("1900")
    page.click("#btn-start-review")
    expect(page.locator("#player-bottom")).to_contain_text("(1900)")
    play(page, "d2", "d4")
    expect(overlay(page, "d4")).to_have_text("✓")
    assert asked(fake, "explore")[0]["ratings"]["white"] == 1510


def test_a_promotion_on_other_squares_takes_a_queen(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, UNDERPROMOTION_GAME)
    page.evaluate("goToPly(8)")
    play(page, "h7", "h8")
    expect(page.locator("#variation-banner")).to_be_visible()
    assert piece_on(page, "h8") == "wQ"


def test_a_promotion_inside_a_variation_takes_a_queen(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, UNDERPROMOTION_GAME)
    page.evaluate("goToPly(8)")
    play(page, "a2", "a3")  # out of the game: the variation starts
    play(page, "a6", "a5")
    play(page, "h7", "g8")  # the squares of the game move 5. hxg8=N
    assert piece_on(page, "g8") == "wQ"


def test_a_drop_after_the_last_move_starts_a_variation(page, base_url, fake):
    errors = []
    page.on("pageerror", lambda err: errors.append(err))
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake, UNDERPROMOTION_GAME)
    page.evaluate("goToPly(9)")
    play(page, "a6", "a5")
    expect(page.locator("#variation-banner")).to_be_visible()
    assert errors == []


def test_a_resize_drops_the_board_selection(page, base_url, fake):
    start_review(page, base_url, fake)
    page.click('#board [data-square="e2"]')
    page.set_viewport_size({"width": 844, "height": 390})  # the redraw removes the highlight
    page.wait_for_timeout(300)
    page.click('#board [data-square="e4"]')  # e2-e4 is the game move: a kept selection would play it
    assert page.evaluate("currentPly") == 0
    assert [piece_on(page, name) for name in ("e2", "e4")] == ["wP", None]
    expect(page.locator("#variation-banner")).to_be_hidden()


# Flip and a second Start review draw the squares again, without the selection highlight.
@pytest.mark.parametrize("buttons", [["#btn-flip"], ["#btn-back-summary", "#btn-start-review"]],
                         ids=["flip", "start-review-again"])
def test_a_redrawn_board_drops_the_selection(page, base_url, fake, buttons):
    start_review(page, base_url, fake)
    page.click('#board [data-square="e2"]')
    for button in buttons:
        page.click(button)
    page.click('#board [data-square="e4"]')  # e2-e4 is the game move: a kept selection would play it
    assert page.evaluate("currentPly") == 0
    assert [piece_on(page, name) for name in ("e2", "e4")] == ["wP", None]


# ---------- explorer ----------

def by_move(**classes):
    """`explore` answers the class given for the last move, "good" for the others."""
    return lambda args: explored(classes.get(args["moves"][-1], "good"), depth=args["depth"])


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_a_tried_move_leaves_the_board_where_it_is(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    page.wait_for_selector("#board img")
    before = [box(page, fixed) for fixed in ("#board", "#btn-next")]
    play(page, "d2", "d4")
    expect(page.locator("#variation-eval")).to_have_text("eval +0.35")
    assert [box(page, fixed) for fixed in ("#board", "#btn-next")] == before
    expect(page.locator("#btn-variation-back")).to_be_in_viewport()  # the way out needs no scrolling


@pytest.mark.parametrize("how", ["click", "drag"])
def test_explored_moves_get_their_tags(page, base_url, fake, how):
    fake.answers["explore"] = by_move(d2d4="inaccuracy", a2a3="forced")
    start_review(page, base_url, fake)
    play(page, "d2", "d4", how)
    expect(overlay(page, "d4")).to_have_text("?!")
    expect(overlay(page, "d4")).to_have_class(re.compile("tag-inaccuracy"))
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4?!"])
    expect(page.locator("#variation-eval")).to_have_text("eval +0.35")
    expect(page.locator("#variation-best")).to_have_text("best: Nf6")
    expect(page.locator("#eval-bar-text")).to_have_text("+0.3")
    expect(arrows(page)).to_have_count(1)
    assert asked(fake, "explore") == [{"startFen": analysis()["start_fen"], "moves": ["d2d4"],
                                       "ratings": {"white": 1510, "black": 1498}, "depth": 15}]

    play(page, "d7", "d5", how)
    expect(overlay(page, "d5")).to_have_text("✓")
    expect(page.locator("#board .square-tag-overlay")).to_have_count(1)
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4?!", "d5✓"])
    assert asked(fake, "explore")[-1]["moves"] == ["d2d4", "d7d5"]

    page.click("#btn-flip")  # the squares are drawn again, the tag comes back
    expect(overlay(page, "d5")).to_have_text("✓")
    expect(arrows(page)).to_have_count(1)

    page.click("#btn-variation-back")
    expect(page.locator("#variation-banner")).to_be_hidden()
    expect(page.locator("#board .square-tag-overlay")).to_have_count(0)
    expect(page.locator("#eval-bar-text")).to_have_text("+0.0")
    assert [piece_on(page, name) for name in ("d2", "d4")] == ["wP", None]

    page.evaluate("goToPly(2)")
    play(page, "a2", "a3", how)  # from a later ply: the game moves up to it come first
    expect(overlay(page, "a3")).to_have_text("□")
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["a3□"])
    assert asked(fake, "explore")[-1]["moves"] == ["e2e4", "e7e5", "a2a3"]


@pytest.mark.parametrize("page", [(*PHONE, "touch")], indirect=True, ids=["390x844"])
def test_a_finger_drags_the_pieces_and_scrolls_from_the_rest(page, base_url, fake):
    fake.answers["explore"] = explored()
    start_review(page, base_url, fake)
    page.wait_for_timeout(200)  # the board is drawn once more, 50 ms after it shows
    touch_drag(page, '#board [data-square="d2"]', '#board [data-square="d4"]')
    expect(overlay(page, "d4")).to_have_text("✓")
    assert page.evaluate("scrollY") == 0
    touch_drag(page, '#board [data-square="e6"]', '#board [data-square="e8"]')
    assert page.evaluate("scrollY") > 0


def test_a_question_mark_until_the_answer(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    pending = overlay(page, "d4")
    expect(pending).to_have_text("?")
    expect(pending).to_have_class(re.compile("tag-pending"))
    expect(pending).to_have_attribute("title", "In calcolo")
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4?"])
    assert pending.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(138, 143, 152)"
    assert pending.evaluate("el => getComputedStyle(el).animationName") != "none"
    page.emulate_media(reduced_motion="reduce")
    assert pending.evaluate("el => getComputedStyle(el).animationName") == "none"

    resolve(page, "explore", explored("blunder"))
    expect(overlay(page, "d4")).to_have_text("??")
    expect(overlay(page, "d4")).not_to_have_class(re.compile("tag-pending"))

    play(page, "d7", "d5")
    reject(page, "explore", "error.engine", index=1, detail="boom")
    expect(page.locator("#variation-eval")).to_have_text("errore: Stockfish si è fermato con un errore: boom")
    expect(page.locator("#board .square-tag-overlay")).to_have_count(0)
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4??", "d5"])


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
    expect(overlay(page, "d4")).to_have_text("?")
    assert asked(fake, "save_settings") == [{"settings": {**SETTINGS_SENT, "explore_depth": 12}}]
    assert [(args["moves"], args["depth"]) for args in asked(fake, "explore")] == [(["d2d4"], 18), (["d2d4"], 12)]

    page.focus("#engine-dialog .sheet-close")
    page.keyboard.press("ArrowLeft")  # with a panel open the arrow is not ◀
    expect(page.locator("#variation-moves .tried-move")).to_have_count(1)
    resolve(page, "explore", explored(depth=12), index=1)
    page.wait_for_selector("#engine-depth:enabled")
    page.select_option("#engine-depth", "20")  # the depth of the analysis asks nothing again
    page.wait_for_selector("#engine-depth:enabled")
    close_menu(page)
    assert len(asked(fake, "explore")) == 2


def test_back_takes_one_explored_move_away(page, base_url, fake):
    fake.answers["explore"] = by_move(d2d4="inaccuracy")
    start_review(page, base_url, fake)
    page.click("#btn-next")
    page.click("#btn-next")
    play(page, "d2", "d4")
    play(page, "d7", "d5")
    expect(overlay(page, "d5")).to_have_text("✓")
    page.click("#btn-prev")
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4?!"])
    expect(overlay(page, "d4")).to_have_text("?!")
    assert [piece_on(page, name) for name in ("d7", "d5")] == ["bP", None]
    assert len(asked(fake, "explore")) == 2  # the answer of d4 is still there
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#variation-banner")).to_be_hidden()
    assert page.evaluate("currentPly") == 2
    assert [piece_on(page, name) for name in ("d2", "d4", "e4")] == ["wP", None, "wP"]
    page.click("#btn-prev")
    assert page.evaluate("currentPly") == 1


def test_a_late_answer_does_not_tag_a_newer_move(page, base_url, fake):
    fake.answers["explore"] = HOLD
    start_review(page, base_url, fake)
    play(page, "d2", "d4")
    held(page, "explore")
    play(page, "d7", "d5")
    held(page, "explore", 1)
    resolve(page, "explore", explored("blunder"), index=0)  # the answer for d4, late
    expect(overlay(page, "d5")).to_have_text("?")
    expect(page.locator("#variation-eval")).to_have_text("eval ...")

    resolve(page, "explore", explored("good"), index=1)
    expect(overlay(page, "d5")).to_have_text("✓")
    # d4 was left without a class: it is asked again, and its answer leaves the newer move alone
    resolve(page, "explore", explored("excellent", eval_white_cp=-200), index=2)
    assert asked(fake, "explore")[2]["moves"] == ["d2d4"]
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4👍", "d5✓"])
    expect(overlay(page, "d5")).to_have_text("✓")
    expect(page.locator("#variation-eval")).to_have_text("eval +0.35")

    play(page, "c2", "c4")
    held(page, "explore", 3)
    page.click("#btn-variation-back")
    resolve(page, "explore", explored("blunder"), index=3)  # after the way back to the game
    expect(page.locator("#variation-banner")).to_be_hidden()
    expect(page.locator("#board .square-tag-overlay")).to_have_count(0)
    expect(page.locator("#eval-bar-text")).to_have_text("+0.0")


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
    expect(page.locator("#variation-moves .tried-move")).to_have_text(["d4??", "d5✓"])
