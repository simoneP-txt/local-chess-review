"""Ask two online services about the positions of the fixture games. Subcommands: fetch, merge.

fetch writes tests/fixtures-<service>/<id>.online.json (one entry per position, resumable);
merge writes <id>.engine.json there: the local answers with the service's where it has two lines.
One request at a time, only the FEN in a request.
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import chess  # noqa: E402
import chess.engine  # noqa: E402

from tests.engine_replay import info_to_json, read_engine_json, write_engine_json  # noqa: E402

SRC_DIR = PROJECT_ROOT / "tests" / "fixtures"
LICHESS_URL = "https://lichess.org/api/cloud-eval"
LICHESS_UA = "ChessReviewLocal/1.0 (contact: https://github.com/simoneP-txt/local-chess-review)"
CHESSAPI_WS = "wss://chess-api.com/v1"
CHESSAPI_UA = "ChessReviewLocal/1.0"
# Seconds between a response and the next request. Lichess answers 429 after about 600 requests, whatever the pause.
PAUSE = {"lichess": 1.5, "chessapi": 1.0}
RESPONSE_TIMEOUT_MS = 60_000


def out_dir(service: str) -> Path:
    return PROJECT_ROOT / "tests" / f"fixtures-{service}"


def _legal_prefix(board: chess.Board, ucis: list[str]) -> list[str]:
    """The line up to its first illegal move, castling as the standard e1g1 (Lichess sends e1h1)."""
    board, out = board.copy(stack=False), []
    for u in ucis:
        try:
            move = board.parse_uci(u)
        except ValueError:
            break
        if not move:  # parse_uci accepts the null move 0000
            break
        out.append(move.uci())
        board.push(move)
    return out


def _lines(board: chess.Board, rows: list[tuple[int, dict, int, list[str]]]) -> list[dict]:
    """rows: (multipv, score from the mover, depth, moves). Lines without a legal first move are dropped."""
    infos = []
    for multipv, score, depth, ucis in sorted(rows, key=lambda r: r[0]):
        pv = _legal_prefix(board, ucis)
        if pv:
            infos.append({"depth": depth, "multipv": multipv, "score": score, "pv": pv})
    return infos


def parse_lichess(raw: dict, board: chess.Board) -> list[dict]:
    sign = 1 if board.turn == chess.WHITE else -1  # cp and mate are White's side
    rows = []
    for k, pv in enumerate(raw["pvs"], 1):
        score = {"mate": sign * pv["mate"]} if "mate" in pv else {"cp": sign * pv["cp"]}
        rows.append((k, score, raw["depth"], pv["moves"].split()))
    return _lines(board, rows)


def parse_chessapi(raw: list[dict], board: chess.Board) -> list[dict]:
    # The 100 ms limit cuts the last iteration: keep only exact scores (no bound) and the deepest
    # depth that has every line, with the last message of each multipv at that depth.
    need = min(2, board.legal_moves.count())
    by_depth: dict[int, dict[int, tuple[dict, dict]]] = {}
    for m in raw:
        if m.get("type") == "move" and "debug" in m and not {"upperbound", "lowerbound"} & set(m["debug"].split()):
            info = chess.engine._parse_uci_info(m["debug"].split(None, 1)[1], board)
            by_depth.setdefault(info["depth"], {})[info.get("multipv", 1)] = (m, info)
    full = [d for d, lines in by_depth.items() if all(k in lines for k in range(1, need + 1))]
    rows = []
    for multipv, (m, info) in by_depth[max(full)].items() if full else []:
        mate = m.get("mate")
        expected = (chess.engine.Mate(int(mate)) if mate not in (None, "", 0, "0")
                    else chess.engine.Cp(int(float(m["centipawns"]))))
        if info["score"].white() != expected:
            raise ValueError(f"score sign mismatch at {board.fen()}: debug {info['score']} vs message {expected}")
        pv = m["debug"].split(" pv ", 1)[1].split() if " pv " in m["debug"] else []
        rows.append((multipv, info_to_json(info)["score"], info["depth"], pv))
    return _lines(board, rows)


PARSERS = {"lichess": parse_lichess, "chessapi": parse_chessapi}


def usable(infos: list[dict], board: chess.Board) -> bool:
    return len(infos) >= 2 or (len(infos) == 1 and board.legal_moves.count() == 1)


def _body(data: bytes):
    try:
        return json.loads(data)
    except ValueError:
        return data.decode("utf-8", "replace")


def lichess_request(fen: str, sleep=time.sleep) -> tuple[str, int, object]:
    req = Request(f"{LICHESS_URL}?fen={quote(fen)}&multiPv=2", headers={"User-Agent": LICHESS_UA})
    waits = errors = 0
    while True:
        start = time.perf_counter()
        try:
            with urlopen(req, timeout=30) as r:
                raw = json.loads(r.read())
            return "ok", round((time.perf_counter() - start) * 1000), raw
        except HTTPError as e:
            ms = round((time.perf_counter() - start) * 1000)
            if e.code == 404:  # position not covered
                return "missing", ms, _body(e.read())
            if e.code == 429:
                waits += 1
                if waits > 10:
                    raise SystemExit("lichess: 10 waits of 60 s on 429 without an answer, stopping") from None
                sleep(60)
                continue
            problem = f"HTTP {e.code}"
        except (OSError, ValueError) as e:  # network trouble, or a 200 that is not JSON
            problem = str(e)
        errors += 1
        if errors >= 3:
            raise SystemExit(f"lichess: {problem}, stopping")
        sleep(10)


_WS_JS = """async ([url, msg, timeout]) => {
  const out = {messages: [], fail: null, ms: 0};
  await new Promise(resolve => {
    let sent = false, t0 = 0;  // ms counts from the send: an app would keep the socket open
    const ws = new WebSocket(url);
    const done = fail => { out.fail = out.fail || fail; out.ms = sent ? performance.now() - t0 : 0; resolve(); try { ws.close(); } catch (e) {} };
    const timer = setTimeout(() => done(sent ? 'timeout' : 'connect'), timeout);
    ws.onopen = () => { sent = true; t0 = performance.now(); ws.send(JSON.stringify(msg)); };
    ws.onmessage = e => {
      const m = JSON.parse(e.data); out.messages.push(m);
      if (m.type === 'bestmove') { clearTimeout(timer); done(null); }
      if (m.type === 'error') { clearTimeout(timer); done(null); }
    };
    ws.onerror = () => { clearTimeout(timer); done(sent ? 'error' : 'connect'); };
    ws.onclose = () => { clearTimeout(timer); done(sent ? 'closed' : 'connect'); };
  });
  return out;
}"""


def chessapi_request_factory(page):
    def request(fen: str) -> tuple[str, int, object]:
        # No retry, even on "connect": a 429 at the handshake looks the same. Rerun by hand.
        res = page.evaluate(_WS_JS, [CHESSAPI_WS, {"fen": fen, "variants": 2, "depth": 15, "maxThinkingTime": 100},
                                     RESPONSE_TIMEOUT_MS])
        msgs, ms = res["messages"], round(res["ms"])
        if res["fail"]:
            raise SystemExit(f"chess-api.com: {res['fail']}, stopping. Check first whether it is a refusal "
                             "(429 at the handshake), then rerun: the command resumes")
        errors = [m for m in msgs if m.get("type") == "error"]
        if errors:
            if errors[0].get("error") == "INVALID_INPUT":
                return "missing", ms, msgs
            raise SystemExit(f"chess-api.com: refused, {errors[0]}, stopping")
        return "ok", ms, msgs
    return request


def _save(path: Path, entries: list[dict]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(entries), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _game_fens(src: Path, gid: str) -> list[str]:
    return list(dict.fromkeys(c["fen"] for c in read_engine_json(src / f"{gid}.engine.json")["calls"]))


def run_fetch(service: str, ids: list[str], request, sleep, pause: float, src: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    known = {}  # fen -> entry, from every game already stored: a FEN is asked once
    for p in sorted(out.glob("*.online.json")):
        for e in json.loads(p.read_text(encoding="utf-8")):
            known.setdefault(e["fen"], e)
    for gid in ids:
        path = out / f"{gid}.online.json"
        fens = _game_fens(src, gid)
        done = {e["fen"]: e for e in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}
        for n, fen in enumerate(fens, 1):
            if fen in done or not chess.Board(fen).legal_moves:  # no legal move: the local answer stays
                continue
            if fen in known:
                done[fen] = {**known[fen], "reused": True}
            else:
                status, ms, raw = request(fen)
                done[fen] = known[fen] = {"fen": fen, "status": status, "ms": ms, "raw": raw}
                if pause:
                    sleep(pause)
            _save(path, [done[f] for f in fens if f in done])
            print(f"{gid} {n}/{len(fens)}", end="\r", flush=True)
        print(f"{gid}: {len(done)} positions stored")


def merge_game(service: str, gid: str, src: Path, out: Path) -> tuple[int, int]:
    local = read_engine_json(src / f"{gid}.engine.json")
    entries = {e["fen"]: e for e in json.loads((out / f"{gid}.online.json").read_text(encoding="utf-8"))}
    calls, replaced = [], 0
    for c in local["calls"]:
        e, board = entries.get(c["fen"]), chess.Board(c["fen"])
        infos = PARSERS[service](e["raw"], board) if e and e["status"] == "ok" and c["multipv"] == 2 else []
        if usable(infos, board):
            infos = infos[:2]
            c = {"fen": c["fen"], "multipv": c["multipv"], "depth": c["depth"],
                 "online_depth": min(i["depth"] for i in infos), "infos": infos}
            replaced += 1
        calls.append(c)
    out.mkdir(parents=True, exist_ok=True)
    write_engine_json(out / f"{gid}.engine.json", {**local["meta"], "online": service}, calls)
    shutil.copyfile(src / f"{gid}.pgn", out / f"{gid}.pgn")
    return replaced, len(calls)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["fetch", "merge"])
    ap.add_argument("--service", choices=list(PARSERS), required=True)
    ap.add_argument("ids", nargs="*")
    args = ap.parse_intermixed_args(argv)
    out = out_dir(args.service)
    if args.command == "merge":
        # a stopped fetch leaves some games without an online.json: merge only the stored ones
        ids = args.ids or sorted(p.name.removesuffix(".online.json") for p in out.glob("*.online.json"))
        total = [0, 0]
        for gid in ids:
            r, n = merge_game(args.service, gid, SRC_DIR, out)
            print(f"{gid}: {r}/{n} replaced")
            total[0] += r
            total[1] += n
        print(f"total: {total[0]}/{total[1]} replaced")
        return
    ids = args.ids or sorted(p.name.removesuffix(".engine.json") for p in SRC_DIR.glob("*.engine.json"))
    if args.service == "lichess":
        run_fetch("lichess", ids, lichess_request, time.sleep, PAUSE["lichess"], SRC_DIR, out)
    else:
        # Playwright is a dev dependency: imported here so the tests run without it
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(user_agent=CHESSAPI_UA).new_page()
            try:
                run_fetch("chessapi", ids, chessapi_request_factory(page), time.sleep, PAUSE["chessapi"], SRC_DIR, out)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
