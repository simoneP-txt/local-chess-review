"""The core in its worker, without the pages: the commands, the two game sites, the databases."""
import json
import subprocess

import pytest

from tests.web.conftest import PGN, ROOT, month

ASK = """
window.worker = new Worker("/app/web/core.js", { type: "module" });
window.ask = (command, args = {}) => new Promise((done) => {
  worker.onmessage = (e) => done(e.data.error ?? { value: e.data.value });
  worker.onerror = (e) => done({ key: "worker", params: e.message });
  worker.postMessage({ id: 1, command, args });
});
"""


@pytest.fixture
def core(context, server):
    """`core(command, **args)` is the value, or the error of the command as {key, params}."""
    page = context.new_page()

    def start():
        page.goto(f"{server}/empty.html")
        page.evaluate(ASK)
        assert ask("start", phone=True) is None

    def ask(command, **args):
        answer = page.evaluate("([command, args]) => ask(command, args)", [command, args])
        return answer["value"] if "value" in answer else answer

    ask.restart = lambda: (page.evaluate("worker.terminate()"), start())
    start()
    return ask


def test_a_month_of_chesscom(core, sites):
    sites.chesscom("alpha", [("Alpha", "beta", PGN), ("gamma", "Alpha", PGN)])
    answer = core("games", site="chesscom", username=" ALPHA ", month=None, saved=False)
    assert (answer["username"], answer["month"]) == ("Alpha", month().replace("/", "-"))
    assert [(g["white"], g["user_color"], g["result"]) for g in answer["games"]] == [
        ("Alpha", "white", "win"), ("gamma", "black", "loss")]
    found = core("players", site="chesscom", names=["Alpha", "beta"])
    assert found == [{"name": "Alpha", "country": "IT", "avatar": ""}]
    details = core("game_details", ids=[1])
    assert details[0]["opening"].startswith("Italian Game") and details[0]["accuracy"] is None

    # all of it stays, for the next page too
    core.restart()
    sites.offline = True
    assert len(core("games", site="chesscom", username="alpha", month=None, saved=True)["games"]) == 2
    assert core("recent_accounts")[0]["name"] == "Alpha"
    assert core("game", id=1, account="alpha")["pgn"] == PGN
    core("forget_account", site="chesscom", name="Alpha")
    assert core("recent_accounts") == []


def test_a_month_of_lichess(core, sites):
    sites.lichess("delta", [("delta", "epsilon", PGN)])
    answer = core("games", site="lichess", username="delta", month=None, saved=False)
    assert [(g["white"], g["white_rating"], g["time_control"]) for g in answer["games"]] == [("delta", 1700, "180+2")]
    assert core("players", site="lichess", names=["delta"]) == [{"name": "delta", "country": "FR", "avatar": ""}]


@pytest.mark.parametrize("answer, key", [
    (404, "error.user_not_found"), (429, "error.too_many_requests"), (500, "error.site"), ("<html>", "error.site_answer")])
def test_a_site_that_does_not_give_the_games(core, sites, answer, key):
    sites.answers["api.chess.com/pub/player/alpha/games/archives"] = answer
    assert core("games", site="chesscom", username="alpha", month=None, saved=False)["key"] == key


def test_no_network(core, sites):
    sites.offline = True
    assert core("games", site="chesscom", username="alpha", month=None, saved=False)["key"] == "error.offline"


def test_settings_and_positions(core):
    settings = core("settings")
    assert (settings["depth"], settings["engines"], settings["cache_limit_mb"]) == (15, core("engine_limits")["engines"]["default"], None)
    assert core("engine_limits")["version"] == "Stockfish 19 Lite"
    core("save_settings", settings={"depth": 12, "explore_depth": 18, "engines": 1, "cache_limit_mb": 500})
    kings = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
    assert core("save_position", name="Re", fen=kings, blackView=True)[0]["black_view"] is True
    assert core("save_position", name="no", fen="8/8/8/8/8/8/8/8 w - - 0 1", blackView=False)["key"] == "error.invalid_position"
    core.restart()
    assert (core("settings")["depth"], core("settings")["cache_limit_mb"]) == (12, 500)
    saved = core("positions")
    assert [(p["name"], p["fen"]) for p in saved] == [("Re", kings)]
    assert core("delete_position", id=saved[0]["id"]) == []


def test_puzzles_have_an_elo(core):
    core("start_puzzles", elo=1200)
    won = core("save_puzzle", id="p1", result={"rating": 1200, "moves": 1, "moves_right": 1, "seconds": 0})
    assert won["elo"] == 1200 + won["change"] > 1200


def test_an_unknown_command_is_an_error(core):
    assert core("fly")["key"] == "error.storage"


def answer_text(infos):
    """The recorded answer of an engine as Stockfish writes it."""
    lines = []
    for number, info in enumerate(infos, 1):
        (kind, points), = info["score"].items()
        lines.append(f"info depth {info.get('depth', 15)} multipv {number} score {kind} {points} nodes {info.get('nodes', 1)} pv {' '.join(info['pv'])}")
    best = infos[0]["pv"][0] if infos and infos[0]["pv"] else "(none)"
    return "\n".join([*lines, f"bestmove {best}"])


def test_the_same_analysis_as_on_a_pc(core, sites, tmp_path):
    """From the same answers of the engine, that come in the opposite order."""
    data = ROOT / "core/tests/data"
    subprocess.run(["cargo", "run", "--release", "-q", "--manifest-path", str(ROOT / "core/Cargo.toml"), "--bin", "analyze", "--",
                    "--pgn-dir", str(data), "--replay", str(data), "--out", str(tmp_path), "mini"], check=True, cwd=ROOT)
    recorded = json.loads((data / "mini.engine.json").read_text(encoding="utf-8"))["calls"]
    sites.chesscom("alpha", [("Alpha", "beta", PGN)])
    game = core("games", site="chesscom", username="alpha", month=None, saved=False)["games"][0]
    todo = core("analyze_begin", id=game["id"], depth=15)["todo"]
    assert len(todo) == len(recorded)
    for position in reversed(todo):
        core("answer", index=position["index"], text=answer_text(recorded[position["index"]]["infos"]))
    analysis, steps = core("analyze_end").values()
    assert steps == []
    assert analysis == json.loads((tmp_path / "mini.analysis.json").read_text(encoding="utf-8"))
    assert core("saved_review", id=game["id"])["analysis"] == analysis
