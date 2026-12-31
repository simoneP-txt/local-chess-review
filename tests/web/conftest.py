"""Setup for the tests of the web-app, the app in a browser: built by scripts/web_app.py, with its real core and engine.

Chess.com and Lichess are the `sites` fixture: the server of the tests answers in their place, with invented players.
Everything skips without the tools of the build (rustup target add wasm32-unknown-unknown, clang) or without Playwright.
"""
import json
import re
import shutil
import subprocess
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import pytest

from scripts import web_app
from tests.ui.conftest import PageServer

ROOT = Path(__file__).resolve().parents[2]
SECONDS = 60  # what a test waits for: the engines are slow on a busy PC
PGN = (ROOT / "core/tests/data/mini.pgn").read_text(encoding="utf-8")
SHORT = """[White "Alpha"]
[Black "gamma"]
[Result "1-0"]
[WhiteElo "1500"]
[BlackElo "1480"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""
# before the first line of the worker of the core: what it asks to the game sites comes here
REDIRECT = """{
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    return open.call(this, method, url.replace(/^https:\\/\\/(api\\.chess\\.com|lichess\\.org)\\//, "/sites/$1/"), ...rest);
  };
}
"""
PRIVATE = """navigator.storage.getDirectory = async () => { throw new DOMException("not here", "SecurityError"); };
"""


def month():
    return time.strftime("%Y/%m", time.gmtime())


class Sites:
    """`answers[path]` is a status, or a text or something to write in JSON; any other path is a 404.
    `asked` has the paths in order. `offline`: the server answers nobody. `missing`: files of the web-app that do not come.
    `folder`: another build, in the place of the one of all the tests. `private`: the browser keeps nothing, as in a private window."""

    def __init__(self):
        self.offline, self.missing, self.asked, self.answers = False, set(), [], {}
        self.folder, self.private = None, False

    def chesscom(self, name, games):
        """An account with `games`, all of this month: (white, black, pgn)."""
        base = f"api.chess.com/pub/player/{name}"
        self.answers[f"{base}/games/archives"] = {"archives": [f"https://{base}/games/{month()}"]}
        self.answers[f"{base}/games/{month()}"] = {"games": [
            {"url": f"https://www.chess.com/game/live/{i}", "pgn": pgn, "end_time": int(time.time()) - 60 * i, "rules": "chess",
             "time_class": "rapid", "time_control": "600", "white": {"username": white, "rating": 1500, "result": "win"},
             "black": {"username": black, "rating": 1480, "result": "resigned"}}
            for i, (white, black, pgn) in enumerate(games, 1)]}
        self.answers[base] = {"username": name, "country": "https://api.chess.com/pub/country/IT"}

    def lichess(self, name, games):
        now = int(time.time() * 1000)
        self.answers[f"lichess.org/api/user/{name}"] = {"id": name, "createdAt": now}
        self.answers[f"lichess.org/api/games/user/{name}"] = "\n".join(json.dumps(
            {"id": f"game{i}", "variant": "standard", "speed": "blitz", "status": "mate", "createdAt": now, "lastMoveAt": now,
             "winner": "white", "moves": "e4 e5", "pgn": pgn, "clock": {"initial": 180, "increment": 2},
             "players": {"white": {"user": {"id": white, "name": white}, "rating": 1700},
                         "black": {"user": {"id": black, "name": black}, "rating": 1650}}})
            for i, (white, black, pgn) in enumerate(games, 1))
        self.answers["lichess.org/api/users"] = [{"id": name, "profile": {"flag": "FR"}}]


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm"}
    sites = None  # of the test that is running

    def do_GET(self):
        path = self.path.split("?")[0]
        if self.sites.offline or Path(path).name in self.sites.missing:
            self.close_connection = True  # nothing: as without a network
        elif path.startswith("/sites/"):
            self.site(path.removeprefix("/sites/"))
        elif path == "/empty.html":
            self.reply(200, "<!DOCTYPE html><title>empty</title>", "text/html")
        elif path == "/app/web/core.js" and self.sites.private:
            self.reply(200, PRIVATE + Path(self.translate_path(path)).read_text(encoding="utf-8"), "text/javascript")
        else:
            del self.headers["If-Modified-Since"]  # it counts in seconds: two versions made in the same one are different
            super().do_GET()

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.do_GET()

    def translate_path(self, path):
        if self.sites.folder:
            self.directory = str(self.sites.folder)
        return super().translate_path(re.sub("^/app/", "/", path))

    def site(self, path):
        self.sites.asked.append(path)
        answer = self.sites.answers.get(path, 404)
        if isinstance(answer, int):
            self.reply(answer, "{}", "application/json")
        else:
            self.reply(200, answer if isinstance(answer, str) else json.dumps(answer), "application/json")

    def reply(self, status, text, kind):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def ask_the_tests(folder):
    """The build in `folder` asks the game sites to the server of the tests."""
    core = folder / "web/core.js"
    core.write_text(REDIRECT + core.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    web_app.service_worker(folder)  # the hash of core.js is another one


def make_newer(folder, out):
    """A copy of the build with another title."""
    shutil.copytree(folder, out)
    for name in ("index.html", "review.html"):
        page = out / name
        page.write_text(page.read_text(encoding="utf-8").replace("<title>Chess Review<", "<title>Newer<"), encoding="utf-8", newline="\n")
    web_app.service_worker(out)
    return out


@pytest.fixture(scope="session")
def app_dir(tmp_path_factory):
    if not shutil.which("cargo") or web_app.TARGET not in subprocess.run(
            ["rustup", "target", "list", "--installed"], capture_output=True, text=True, cwd=ROOT).stdout:
        pytest.skip(f"no Rust for the browser: run rustup target add {web_app.TARGET}")
    if not shutil.which(web_app.compilers()["CC_wasm32_unknown_unknown"]):
        pytest.skip("no clang for SQLite: NDK_HOME says where the Android one is")
    out = tmp_path_factory.mktemp("web") / "app"
    web_app.build(out)
    ask_the_tests(out)
    return out


@pytest.fixture(scope="session")
def server(app_dir):
    server = PageServer(("127.0.0.1", 0), partial(Handler, directory=app_dir))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def sites(server):
    Handler.sites = Sites()
    return Handler.sites


# The WebKit of Playwright for Windows has no private storage: Safari itself is tried by safari.py.
@pytest.fixture(scope="module", params=["chromium", "firefox"])
def browser(request):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = getattr(playwright, request.param).launch()
        except sync_api.Error:
            pytest.skip(f"no browser: run python -m playwright install {request.param}")
        sync_api.expect.set_options(timeout=SECONDS * 1000)
        yield browser
        sync_api.expect.set_options(timeout=5000)  # Playwright's
        browser.close()


def new_context(browser, **options):
    context = browser.new_context(**{"viewport": {"width": 390, "height": 844}, "locale": "it-IT", **options})
    context.set_default_timeout(SECONDS * 1000)
    return context


@pytest.fixture
def context(browser, sites):
    """Without the offline worker: what comes from the server and what does not is up to the test."""
    context = new_context(browser, service_workers="block")
    yield context
    context.close()
