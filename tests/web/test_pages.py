"""The web-app as a person uses it: the pages of the app on the real core and the real engine."""
import re

import pytest
from playwright.sync_api import expect

from tests.web.conftest import PGN, SHORT


@pytest.fixture
def page(context, server, sites):
    """The list, with two games of Alpha: a short one and one of 23 moves. The analyses are at depth 10."""
    sites.chesscom("alpha", [("Alpha", "gamma", SHORT), ("Alpha", "beta", PGN)])
    context.add_init_script("""localStorage.setItem("chessreview.welcomed", "yes");
        window.counted = (least) => { try { return waitCount?.done >= least; } catch { return false; } };""")  # a page still loading
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{server}/app/index.html")
    expect(page.locator("#btn-engine")).to_be_attached()
    set_engine(page, depth=10, engines=2)
    page.reload()
    yield page
    assert not errors


def set_engine(page, depth, engines):
    page.evaluate("""async ([depth, engines]) => {
        const { cache_used_bytes, ...settings } = await invoke("settings");
        await invoke("save_settings", { settings: { ...settings, depth, explore_depth: 10, engines } });
    }""", [depth, engines])


def search(page):
    page.fill("#username", "alpha")
    page.click("#btn-search")
    expect(page.locator(".game")).to_have_count(2)


def open_game(page, opponent):
    page.locator(".game", has_text=opponent).get_by_role("button").click()


def wait_for_review(page):
    expect(page.locator("#btn-open-review")).to_be_enabled()
    expect(page.locator("#wait-note")).to_be_empty()


def engines(page):
    return sum("stockfish" in worker.url for worker in page.workers)


def positions(page):
    """The positions done and all of them, as the waiting screen says."""
    return [int(n) for n in re.findall(r"\d+", page.locator("#wait-count").inner_text())]


def test_from_the_search_to_the_moves(page, sites):
    search(page)
    open_game(page, "gamma")
    wait_for_review(page)
    assert engines(page) == 2
    page.click("#btn-open-review")
    expect(page.locator("#summary")).to_be_visible()
    moves = page.evaluate("analysis.moves.map((m) => [m.san, m.classification])")
    assert [san for san, _ in moves] == ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]
    assert moves[5][1] in ("mistake", "blunder") and moves[6][1] not in ("mistake", "blunder")
    accuracy = page.evaluate("analysis.accuracy")
    assert accuracy["white"] > accuracy["black"]

    # a reload opens the review from the cache, without an engine
    page.reload()
    expect(page.locator("#summary")).to_be_visible()
    assert page.evaluate("analysis.moves.map((m) => [m.san, m.classification])") == moves
    assert engines(page) == 0

    # a move of one's own gets its class, from one engine
    tried = page.evaluate("""() => invoke("explore", { startFen: analysis.start_fen, moves: ["e2e4", "e7e5", "d1h5", "e8e7"],
                                                       ratings: { white: 1500, black: 1480 }, depth: 10 })""")
    assert tried["played"]["classification"] in ("mistake", "blunder")
    assert engines(page) == 1

    # the list knows the accuracy
    page.click("#btn-back-nav")
    expect(page.locator(".game.analyzed .precision b")).to_have_text(re.compile(r"\d"))


def test_back_with_the_browser_finds_a_list_that_works(page):
    search(page)
    open_game(page, "gamma")
    wait_for_review(page)
    page.go_back()
    expect(page.locator(".game.analyzed")).to_have_count(1)
    open_game(page, "gamma")
    expect(page.locator("#summary")).to_be_visible()


def test_a_reload_goes_on_from_the_positions_already_searched(page):
    set_engine(page, depth=16, engines=1)
    page.reload()
    search(page)
    open_game(page, "beta")
    page.wait_for_function("() => window.counted(6)")
    page.reload()
    page.wait_for_function("() => window.counted(0)")
    done, total = positions(page)
    assert 6 <= done < total == 24
    # and so does the game opened again from the list
    page.click("#btn-back-nav")
    open_game(page, "beta")
    page.wait_for_function("() => window.counted(0)")
    assert done <= positions(page)[0] < total


def test_another_game_takes_the_place_of_the_one_under_way(page):
    """On one page too, as a second tap may do: the older one ends, and leaves no move in the newer."""
    search(page)
    ids = page.evaluate("shown.games.map((game) => game.id)")
    first, second = page.evaluate("""async (ids) => {
        const run = async (id) => {
            const steps = [], onProgress = new window.__TAURI__.core.Channel();
            onProgress.onmessage = ({ step, san }) => steps.push(san ?? step);
            try { return { steps, moves: (await invoke("analyze", { id, depth: 14, onProgress })).moves.length }; }
            catch (err) { return { steps, error: err.key }; }
        };
        const first = run(ids[1]);
        await new Promise((done) => setTimeout(done, 700));  // the engines search by then
        return Promise.all([first, run(ids[0])]);
    }""", ids)
    assert first["error"] == "error.cancelled"
    assert second["moves"] == 7 and second["steps"][0] == "waiting"
    steps = {"waiting", "starting", "searching", "classifying"}
    assert [step for step in second["steps"] if step not in steps] == ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]


def test_an_engine_that_does_not_come_can_be_asked_again(page, sites):
    sites.missing = {"stockfish-19-lite-single.wasm"}
    search(page)
    open_game(page, "gamma")
    retry = page.get_by_role("button", name="Riprova")
    expect(retry).to_be_enabled()
    expect(page.locator("#wait-note")).to_contain_text("Stockfish")
    assert page.evaluate("invoke('engine_limits').then((limits) => limits.error.key)") == "error.engine"
    sites.missing = set()
    retry.click()
    wait_for_review(page)
    assert page.evaluate("invoke('engine_limits').then((limits) => limits.error)") is None


def test_the_puzzles_have_their_elo(page):
    page.evaluate("sessionStorage.setItem('review', JSON.stringify({ puzzles: true }))")
    page.goto(page.url.replace("index", "review"))
    page.select_option("#puzzle-level", index=1)
    level = int(page.input_value("#puzzle-level"))
    page.click("#puzzle-start button")
    expect(page.locator("#puzzle-elo")).to_have_text(str(level))
    page.wait_for_function("() => puzzleStep === 1")
    puzzle = page.evaluate("puzzleData")
    assert level - 200 <= puzzle["rating"] <= level + 100
    # solved, the Elo goes up and stays
    for _ in puzzle["moves"][1::2]:
        page.wait_for_function("() => puzzleStep % 2 === 1 || puzzleSolved")
        page.evaluate("playPuzzle(puzzleData.moves[puzzleStep])")
    page.wait_for_function("() => puzzleElo.change > 0")
    elo = page.evaluate("puzzleElo.elo")
    assert elo > level
    page.reload()
    expect(page.locator("#puzzle-elo")).to_have_text(str(elo))


def test_a_puzzle_that_does_not_come_leaves_the_analysis_alone(page, sites):
    page.evaluate("invoke('start_puzzles', { elo: 1200 })")
    sites.missing = {f"{band}.db" for band in range(400, 2800, 100)}
    search(page)
    open_game(page, "gamma")
    expect(page.locator("#puzzle-note")).to_contain_text("Nessuna connessione")
    wait_for_review(page)
    sites.missing = set()
    page.click("#btn-puzzle-new")
    expect(page.locator("#puzzle-elo")).to_have_text("1200")


def test_the_feedback_says_version_and_system(page, context, browser):
    context.route("https://tally.so/**", lambda route: route.fulfill(body="form"))
    page.click("#btn-menu")
    with page.expect_popup() as opened:
        page.click("#drawer [data-feedback]")
    opened.value.wait_for_url("https://tally.so/**")
    name = browser.browser_type.name.capitalize().replace("Chromium", "Chrome")
    assert re.fullmatch(rf"https://tally\.so/r/2jLXQb\?app=\d+\.\d+\.\d+%2Bweb&system=\w+%2C\+{name}\+\d+", opened.value.url)
    assert opened.value.evaluate("window.opener") is None


@pytest.mark.parametrize("locale, title", [("it-IT", "Rivedi le tue partite"), ("pt-PT", "Review your games"),
                                           ("es-MX", "Revisa tus partidas"), ("fr-CA", "Revoyez vos parties"), ("de-AT", "Analysiere deine Partien")])
def test_the_first_time_language_and_theme_are_those_of_the_device(browser, server, sites, locale, title):
    context = browser.new_context(locale=locale, color_scheme="dark")
    page = context.new_page()
    page.goto(f"{server}/app/index.html")
    expect(page.locator("h1")).to_have_text(title)
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    # a choice stays
    page.evaluate("setTheme('light'); setLang('it')")
    page.reload()
    expect(page.locator("h1")).to_have_text("Rivedi le tue partite")
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    context.close()
