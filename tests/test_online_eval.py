import io
import json
from urllib.error import HTTPError

import chess
import pytest

from scripts import online_eval as oe
from tests.engine_replay import read_engine_json, write_engine_json

START = chess.STARTING_FEN
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
BLACK_FEN = "r1bqkbnr/pppp1ppp/2n5/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 3 3"
CASTLE_FEN = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
MATED_FEN = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"


def lichess_raw(*pvs, depth=40):
    return {"fen": "x", "knodes": 1, "depth": depth, "pvs": [{"moves": m, **s} for m, s in pvs]}


def test_lichess_sign_flips_for_black_to_move():
    raw = lichess_raw(("h7h6 h5e5", {"cp": -243}), ("g8f6 h5e5", {"cp": -100}))
    lines = oe.parse_lichess(raw, chess.Board(BLACK_FEN))
    assert [i["score"] for i in lines] == [{"cp": 243}, {"cp": 100}]
    white = oe.parse_lichess(lichess_raw(("e2e4 e7e5", {"cp": 19}), ("d2d4 d7d5", {"cp": 10})), chess.Board(START))
    assert [i["score"] for i in white] == [{"cp": 19}, {"cp": 10}]
    assert white[0]["multipv"] == 1 and white[1]["depth"] == 40


def test_lichess_mate_sign_and_castling_rewrite():
    raw = lichess_raw(("e1h1 a8a1", {"mate": 3}), ("e1c1", {"cp": 5}))
    lines = oe.parse_lichess(raw, chess.Board(CASTLE_FEN))
    assert lines[0]["score"] == {"mate": 3} and lines[0]["pv"] == ["e1g1", "a8a1"]
    black = oe.parse_lichess(lichess_raw(("a8a1", {"mate": 2})), chess.Board(CASTLE_FEN.replace(" w ", " b ")))
    assert black[0]["score"] == {"mate": -2}


def test_illegal_move_cuts_the_line_and_a_first_illegal_move_drops_it():
    raw = lichess_raw(("e2e4 e2e4 d7d5", {"cp": 1}), ("e2e5", {"cp": 0}))
    lines = oe.parse_lichess(raw, chess.Board(START))
    assert len(lines) == 1 and lines[0]["pv"] == ["e2e4"]


def chessapi_msg(multipv, cp, depth=13, move="e7e5", turn_white=True, tail=""):
    # centipawns/mate are White's side; debug is the mover's side
    mover = cp if turn_white else -cp
    return {"type": "move", "depth": depth, "move": move, "centipawns": str(cp), "mate": None,
            "debug": f"info depth {depth} seldepth 22 multipv {multipv} score cp {mover}{tail} nodes 5 time 100 pv {move} a1a1"}


def test_chessapi_black_to_move_keeps_mover_score_and_last_message_wins():
    raw = [{"type": "info", "info": "queue"},
           chessapi_msg(1, -200, depth=10, move="g8f6", turn_white=False),
           chessapi_msg(2, -50, depth=10, move="d7d6", turn_white=False),
           chessapi_msg(1, -247, depth=13, move="g8f6", turn_white=False),
           chessapi_msg(2, -100, depth=13, move="d7d6", turn_white=False),
           {"type": "bestmove"}]
    # a1a1 is not a move: only the first move survives
    lines = oe.parse_chessapi(raw, chess.Board(BLACK_FEN))
    assert [(i["multipv"], i["score"], i["depth"], i["pv"]) for i in lines] == [
        (1, {"cp": 247}, 13, ["g8f6"]), (2, {"cp": 100}, 13, ["d7d6"])]


def test_chessapi_sign_mismatch_is_an_error():
    bad = chessapi_msg(1, -247, turn_white=False)
    bad["centipawns"] = "247"
    with pytest.raises(ValueError, match="sign"):
        oe.parse_chessapi([bad, chessapi_msg(2, -100, move="d7d6", turn_white=False)], chess.Board(BLACK_FEN))


def test_chessapi_numeric_centipawns_and_mate():
    m = {"type": "move", "depth": 12, "move": "e2e4", "centipawns": 0, "mate": 4,
         "debug": "info depth 12 multipv 1 score mate 4 pv e2e4 e7e5"}
    m2 = {**m, "centipawns": 30, "mate": None, "debug": "info depth 12 multipv 2 score cp 30 pv d2d4"}
    assert oe.parse_chessapi([m, m2], chess.Board(START))[0]["score"] == {"mate": 4}


def write_game(src, gid, fens, pgn="1. e4 *\n", depth=15):
    calls = [{"fen": f, "multipv": 2, "depth": depth,
              "infos": [{"depth": depth, "multipv": k + 1, "score": {"cp": 7 - k}, "pv": [m.uci()],
                         "time": 0.5} for k, m in enumerate(list(chess.Board(f).legal_moves)[:2])]}
             for f in fens]
    write_engine_json(src / f"{gid}.engine.json", {"depth": depth, "engine": "Stockfish 19"}, calls)
    (src / f"{gid}.pgn").write_text(pgn, encoding="utf-8")


def fake_request(log, answers=None):
    def request(fen):
        log.append(fen)
        raw = (answers or {}).get(fen) or lichess_raw(("e2e4 e7e5", {"cp": 19}), ("d2d4 d7d5", {"cp": 10}))
        return ("missing", 5, {"error": "no"}) if raw == "missing" else ("ok", 12, raw)
    return request


def test_fetch_skips_missing_reuses_fens_and_resumes(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    write_game(src, "g1", [START, AFTER_E4, MATED_FEN])
    write_game(src, "g2", [START, BLACK_FEN])
    log = []
    oe.run_fetch("lichess", ["g1", "g2"], fake_request(log, {AFTER_E4: "missing"}), lambda s: None, 0, src, out)
    # the mated position is never asked, START once for both games
    assert sorted(log) == sorted([START, AFTER_E4, BLACK_FEN])
    g1 = json.loads((out / "g1.online.json").read_text())
    assert [(e["fen"] == f, e["status"]) for e, f in zip(g1, [START, AFTER_E4])] == [(True, "ok"), (True, "missing")]
    g2 = json.loads((out / "g2.online.json").read_text())
    assert g2[0].get("reused") is True and "reused" not in g2[1] and g2[0]["raw"] == g1[0]["raw"]
    log.clear()
    oe.run_fetch("lichess", ["g1", "g2"], fake_request(log), lambda s: None, 0, src, out)
    assert log == []  # nothing stored is asked again


def test_fetch_pause_after_each_real_request_only(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    write_game(src, "g1", [START, AFTER_E4])
    write_game(src, "g2", [START])
    sleeps = []
    oe.run_fetch("chessapi", ["g1", "g2"], fake_request([]), sleeps.append, 1.0, src, out)
    assert sleeps == [1.0, 1.0]


def test_fetch_stops_at_refusal_and_keeps_data(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    write_game(src, "g1", [START, AFTER_E4, BLACK_FEN])
    inner = fake_request([])

    def request(fen):
        if fen == BLACK_FEN:
            raise SystemExit("refused: 429")
        return inner(fen)

    with pytest.raises(SystemExit, match="refused"):
        oe.run_fetch("chessapi", ["g1"], request, lambda s: None, 1.0, src, out)
    assert [e["fen"] for e in json.loads((out / "g1.online.json").read_text())] == [START, AFTER_E4]
    assert not list(out.glob("*.tmp"))


def http_error(code):
    return HTTPError("u", code, "x", {}, io.BytesIO(b'{"error": "e"}'))


def test_lichess_429_waits_60_then_retries(monkeypatch):
    answers = [http_error(429), http_error(429), io.BytesIO(json.dumps(lichess_raw(("e2e4", {"cp": 1}))).encode())]

    def urlopen(req, timeout=None):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(oe, "urlopen", urlopen)
    sleeps = []
    status, ms, raw = oe.lichess_request(START, sleeps.append)
    assert (status, sleeps, raw["pvs"][0]["cp"]) == ("ok", [60, 60], 1)


def test_lichess_404_is_missing_and_ten_waits_stop(monkeypatch):
    monkeypatch.setattr(oe, "urlopen", lambda req, timeout=None: (_ for _ in ()).throw(http_error(404)))
    assert oe.lichess_request(START, lambda s: None)[0] == "missing"
    monkeypatch.setattr(oe, "urlopen", lambda req, timeout=None: (_ for _ in ()).throw(http_error(429)))
    sleeps = []
    with pytest.raises(SystemExit, match="429"):
        oe.lichess_request(START, sleeps.append)
    assert len(sleeps) == 10


def two_line_entry(fen):
    return {"fen": fen, "status": "ok", "ms": 9,
            "raw": lichess_raw(("e2e4 e7e5", {"cp": 19}), ("d2d4 d7d5", {"cp": 10}), depth=30)}


def test_merge_replaces_only_with_two_lines_or_one_legal_move(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    one_move = "7k/8/8/8/8/8/6q1/K7 w - - 0 1"  # the queen guards a2 and b2: only Kb1
    assert chess.Board(one_move).legal_moves.count() == 1
    fens = [START, AFTER_E4, one_move, BLACK_FEN]
    write_game(src, "g1", fens, pgn="1. e4 *\n")
    entries = [
        two_line_entry(START),
        {"fen": AFTER_E4, "status": "ok", "ms": 3, "raw": lichess_raw(("e7e5", {"cp": 3}))},  # one line, many moves
        {"fen": one_move, "status": "ok", "ms": 3, "raw": lichess_raw(("a1b1", {"cp": -8}))},
        {"fen": BLACK_FEN, "status": "missing", "ms": 3, "raw": {"error": "x"}},
    ]
    (out / "g1.online.json").write_text(json.dumps(entries))
    stats = oe.merge_game("lichess", "g1", src, out)
    assert stats == (2, 4)
    data = read_engine_json(out / "g1.engine.json")
    local = read_engine_json(src / "g1.engine.json")
    c = data["calls"]
    assert c[0]["depth"] == 15 and c[0]["online_depth"] == 30 and c[0]["multipv"] == 2
    assert [i["score"] for i in c[0]["infos"]] == [{"cp": 19}, {"cp": 10}]
    assert "time" not in c[0]["infos"][0] and c[0]["infos"][0]["pv"] == ["e2e4", "e7e5"]
    assert c[1] == local["calls"][1] and c[3] == local["calls"][3]
    assert c[2]["online_depth"] == 40 and len(c[2]["infos"]) == 1
    assert data["meta"]["online"] == "lichess" and data["meta"]["depth"] == 15
    assert (out / "g1.pgn").read_text() == "1. e4 *\n"
    # the local file is untouched
    assert "online_depth" not in json.dumps(local)


def test_merge_castling_and_unusable_first_move(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    write_game(src, "g1", [CASTLE_FEN, START])
    entries = [
        {"fen": CASTLE_FEN, "status": "ok", "ms": 1,
         "raw": lichess_raw(("e1h1 a8a1", {"cp": 10}), ("e1c1", {"cp": 5}))},
        {"fen": START, "status": "ok", "ms": 1, "raw": lichess_raw(("e2e5", {"cp": 1}), ("d2d4", {"cp": 0}))},
    ]
    (out / "g1.online.json").write_text(json.dumps(entries))
    assert oe.merge_game("lichess", "g1", src, out) == (1, 2)
    c = read_engine_json(out / "g1.engine.json")["calls"]
    assert c[0]["infos"][0]["pv"] == ["e1g1", "a8a1"]


def test_illegal_null_move_cuts_the_line():
    lines = oe.parse_lichess(lichess_raw(("e2e4 0000", {"cp": 1})), chess.Board(START))
    assert lines[0]["pv"] == ["e2e4"]


def test_chessapi_skips_bounds_and_takes_the_deepest_complete_depth():
    raw = [chessapi_msg(1, 30, depth=10, move="e2e4"), chessapi_msg(2, 20, depth=10, move="d2d4"),
           chessapi_msg(1, 31, depth=11, move="e2e4"), chessapi_msg(2, 21, depth=11, move="d2d4", tail=" upperbound"),
           chessapi_msg(1, 32, depth=12, move="e2e4")]  # depth 12 has one line only
    lines = oe.parse_chessapi(raw, chess.Board(START))
    assert [(i["depth"], i["score"]) for i in lines] == [(10, {"cp": 30}), (10, {"cp": 20})]
    assert oe.parse_chessapi([chessapi_msg(1, 5, move="e2e4", tail=" lowerbound")], chess.Board(START)) == []


def test_chessapi_one_legal_move_needs_one_line():
    fen = "7k/8/8/8/8/8/6q1/K7 w - - 0 1"
    m = {"type": "move", "depth": 9, "move": "a1b1", "centipawns": "-900", "mate": None,
         "debug": "info depth 9 multipv 1 score cp -900 pv a1b1"}
    assert [i["pv"] for i in oe.parse_chessapi([m], chess.Board(fen))] == [["a1b1"]]


def test_chessapi_sign_error_names_the_fen():
    bad = chessapi_msg(1, -247, turn_white=False)
    bad["centipawns"] = "247"
    with pytest.raises(ValueError, match="r1bqkbnr"):
        oe.parse_chessapi([bad, chessapi_msg(2, -100, move="d7d6", turn_white=False)], chess.Board(BLACK_FEN))


def test_lichess_200_that_is_not_json_is_retried(monkeypatch):
    answers = [io.BytesIO(b"<html>"), io.BytesIO(b"<html>"), io.BytesIO(b"<html>")]
    monkeypatch.setattr(oe, "urlopen", lambda req, timeout=None: answers.pop(0))
    sleeps = []
    with pytest.raises(SystemExit):
        oe.lichess_request(START, sleeps.append)
    assert sleeps == [10, 10]


class FakePage:
    def __init__(self, result):
        self.result, self.calls = result, []

    def evaluate(self, js, args):
        self.calls.append(args)
        return self.result


def ws_result(messages=(), fail=None, ms=12.4):
    return {"messages": list(messages), "fail": fail, "ms": ms}


def test_chessapi_request_ok_and_message_has_only_four_fields():
    page = FakePage(ws_result([{"type": "move"}, {"type": "bestmove"}]))
    status, ms, raw = oe.chessapi_request_factory(page)(START)
    assert (status, ms, len(raw)) == ("ok", 12, 2)
    assert page.calls[0][1] == {"fen": START, "variants": 2, "depth": 15, "maxThinkingTime": 100}


def test_chessapi_invalid_input_is_missing():
    page = FakePage(ws_result([{"type": "error", "error": "INVALID_INPUT"}]))
    assert oe.chessapi_request_factory(page)(START)[0] == "missing"


@pytest.mark.parametrize("result", [
    ws_result([{"type": "error", "error": "TOO_MANY_REQUESTS"}]),
    ws_result(fail="closed"), ws_result(fail="timeout"), ws_result(fail="error"),
    ws_result(fail="connect", ms=0)])
def test_chessapi_any_other_problem_stops_after_one_call(result):
    page = FakePage(result)
    with pytest.raises(SystemExit, match="stopping"):
        oe.chessapi_request_factory(page)(START)
    assert len(page.calls) == 1


def test_merge_with_chessapi_messages(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    write_game(src, "g1", [START])
    raw = [chessapi_msg(1, 30, depth=12, move="e2e4"), chessapi_msg(2, 20, depth=12, move="d2d4"), {"type": "bestmove"}]
    (out / "g1.online.json").write_text(json.dumps([{"fen": START, "status": "ok", "ms": 1, "raw": raw}]))
    assert oe.merge_game("chessapi", "g1", src, out) == (1, 1)
    call = read_engine_json(out / "g1.engine.json")["calls"][0]
    assert call["online_depth"] == 12 and call["infos"][0]["pv"] == ["e2e4"]


def test_main_takes_ids_after_service_and_merge_defaults_to_stored_files(tmp_path, monkeypatch):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    write_game(src, "g1", [START])
    write_game(src, "g2", [START])
    monkeypatch.setattr(oe, "SRC_DIR", src)
    monkeypatch.setattr(oe, "out_dir", lambda service: out)
    seen = []
    monkeypatch.setattr(oe, "run_fetch", lambda service, ids, *a: seen.append(ids))
    oe.main(["fetch", "--service", "lichess", "g2", "g1"])
    assert seen == [["g2", "g1"]]
    (out / "g2.online.json").write_text(json.dumps([two_line_entry(START)]))  # g1 was never fetched
    oe.main(["merge", "--service", "lichess"])
    assert (out / "g2.engine.json").exists() and not (out / "g1.engine.json").exists()
