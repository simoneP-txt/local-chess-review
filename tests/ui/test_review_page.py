"""The review page of app/ui/ on the fake core: what the tests of its screens share."""
import functools
import json

import pytest

from analyzer import GameAnalyzer
from tests.engine_replay import ScriptedEngine, patch_popen
from tests.ui.conftest import SIDEWAYS, CoreError
from tests.ui.test_list_page import card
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


@functools.cache
def _analysis_json(game):
    with patch_popen(lambda path: ScriptedEngine()):
        return json.dumps(GameAnalyzer("scripted", depth=15, threads=1).analyze_pgn(game, 1510, 1498))


def analysis(game=GAME):
    """What `analyze` answers: the Python analyzer's result, with the accuracy of the phases as the core adds it."""
    result = json.loads(_analysis_json(game))
    for phase in result["phases"].values():
        for color, stats in phase.items():
            stats["accuracy"] = result["accuracy"][color] if stats["moves"] else None
    return result


def explored(classification="good", eval_white_cp=35, best=("g8f6", "Nf6"), depth=15):
    """What `explore` answers."""
    played = {**analysis()["moves"][0], "classification": classification}
    return {"eval_white_cp": eval_white_cp, "wp_white": 0.53, "best_move_uci": best[0],
            "best_move_san": best[1], "depth": depth, "played": played}


def fail(key, **params):
    def answer(args):
        raise CoreError(key, **params)
    return answer


def open_review(page, base_url, fake, game=GAME, depth=15, ply=None, paused=False, **fields):
    """Opens review.html as the list does: with a depth the page analyzes, without it reopens, at a move if there is a ply.
    `fake.answers` set before the call win over these."""
    page.clock.install()  # time runs normally until a test calls clock.run_for()
    if paused:
        page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 3600)
    session = {"id": 1, "account": "alpha", **({"depth": depth} if depth else {}),
               **({"ply": ply} if ply is not None else {})}
    page.add_init_script(f"sessionStorage.review ??= {json.dumps(json.dumps(session))};")
    answers = {
        "game_details": [{"id": 1, "opening": "Italian Game: Two Knights Defense", "accuracy": None}],
        "game": {**card(**{"white_country": "IT", "black_country": "FR", **fields}), "pgn": game},
        "analyze": analysis(game), "saved_review": {"depth": 15, "analysis": analysis(game)},
        "puzzle": PUZZLE, "save_puzzle": {"elo": 1213, "change": 13, "speed": 0}, "settings": SETTINGS, "recent_accounts": [],
    }
    for command, answer in answers.items():
        fake.answers.setdefault(command, answer)
    page.goto(f"{base_url}/review.html")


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


@pytest.mark.parametrize("page", [SIDEWAYS], indirect=True, ids=["844x360"])
def test_the_puzzle_shows_whole_on_a_phone_held_sideways(page, base_url, fake):
    open_review(page, base_url, fake)
    page.wait_for_selector("#puzzle-board piece", state="attached")
    assert page.locator("#puzzle-board").bounding_box()["height"] <= 360
