"""The web-app in the real Safari, from the first opening to a new version: on a Mac, or in the simulator of the iPhone.

  python -m tests.web.safari <mac | iphone | chromium | firefox> <a build of scripts/web_app.py> <folder for the pictures>

Every step runs, also after one that failed; the exit code says at the end if one did. Playwright's browsers are for
trying these steps on a PC: Safari only runs on Apple's computers, those of .github/workflows/safari.yml.
"""
import base64
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from tests.ui.conftest import PageServer
from tests.ui.layout import check
from tests.web.conftest import PGN, SHORT, Handler, Sites, ask_the_tests, make_newer

DRIVER = "http://127.0.0.1:4444"
PORT = 8765
# what goes wrong in a page, kept from one page to the next
WATCH = """(function () {
  function keep(text) { sessionStorage.setItem("test.failures", (sessionStorage.getItem("test.failures") || "") + "\\n" + text); }
  addEventListener("error", function (e) { if (e.message) keep(e.message + " " + e.filename + ":" + e.lineno); });
  addEventListener("unhandledrejection", function (e) { keep(String(e.reason && (e.reason.stack || e.reason.key) || e.reason)); });
})();
"""
CALL = """(async () => { const made = (%s); return typeof made === "function" ? made(arg) : made; })()
  .then((value) => done({ value: value ?? null }), (err) => done({ error: err?.key ?? String(err) }));"""
# the page asks the server of the tests what to do, one script after the other
ASKS = """(function () {
  var page = Math.random(), asked = 0;
  function next() {
    var script = document.createElement("script");
    script.src = "/drive/next.js?" + page + "&" + ++asked;
    script.onload = function () { script.remove(); next(); };
    script.onerror = function () { script.remove(); setTimeout(next, 500); };
    document.head.appendChild(script);
  }
  addEventListener("load", next);
})();
"""


class Safari:
    """The few commands of WebDriver the steps need. `evaluate` is as Playwright's: the text of a function, or of a value."""

    def __init__(self):
        self.driver = subprocess.Popen(["safaridriver", "-p", "4444"])
        for _ in range(60):
            try:
                self.session = self.send("POST", "", capabilities={"alwaysMatch": {"browserName": "safari"}})["sessionId"]
                break
            except urllib.error.URLError:
                time.sleep(1)
        self.send("POST", "/timeouts", script=60_000, pageLoad=60_000)

    def send(self, method, path, **body):
        session = getattr(self, "session", None)
        request = urllib.request.Request(f"{DRIVER}/session{f'/{session}' if session else ''}{path}", method=method,
                                         data=json.dumps(body).encode() if method == "POST" else None,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=180) as answer:
                return json.load(answer)["value"]
        except urllib.error.HTTPError as err:
            value = json.load(err)["value"]
            raise RuntimeError(f"{value['error']}: {value['message']}") from None

    def evaluate(self, source, arg=None):
        answer = self.send("POST", "/execute/async", script=f"const [arg, done] = arguments; {CALL % source}", args=[arg])
        if "error" in answer:
            raise RuntimeError(answer["error"])
        return answer["value"]

    @property
    def viewport_size(self):
        return self.evaluate("({ width: innerWidth, height: innerHeight })")

    def goto(self, url):
        self.send("POST", "/url", url=url)

    def reload(self):
        self.send("POST", "/refresh")

    def go_back(self):
        self.send("POST", "/back")

    def picture(self, path):
        path.write_bytes(base64.b64decode(self.send("GET", "/screenshot")))

    def resize(self, width, height):
        self.send("POST", "/window/rect", width=width, height=height)

    @contextmanager
    def second_tab(self):
        first = self.send("GET", "/window")
        self.send("POST", "/window", handle=self.send("POST", "/window/new", type="tab")["handle"])
        try:
            yield self
        finally:
            self.send("DELETE", "/window")
            self.send("POST", "/window", handle=first)

    def close(self):
        self.send("DELETE", "")
        self.driver.terminate()


class Driven:
    """A browser that only opens an address: its page asks for the commands (ASKS) and sends the answers back."""

    def __init__(self):
        self.turn = threading.Condition()
        self.page = self.command = self.given = None
        self.number, self.answers = 0, {}

    def next(self, page):
        """The script for `page`. One that never answered goes to the page after it too."""
        with self.turn:
            self.page = page
            self.turn.notify_all()
            self.turn.wait_for(lambda: self.page != page or (self.command and self.given != (self.number, page)), 10)
            if self.page != page or not self.command or self.given == (self.number, page):
                return ""
            self.given = (self.number, page)
            return self.command

    def answer(self, number, answer):
        with self.turn:
            if number == self.number:
                self.command, self.answers = None, {number: answer}
                self.turn.notify_all()

    def evaluate(self, source, arg=None):
        with self.turn:
            self.number += 1
            self.command = f"""{{
              const arg = {json.dumps(arg)};
              const done = (answer) => navigator.sendBeacon("/drive/answer", JSON.stringify([{self.number}, answer]));
              {CALL % source}
            }}"""
            self.turn.notify_all()
            if not self.turn.wait_for(lambda: self.number in self.answers, 60):
                raise TimeoutError("the page does not answer")
            answer = self.answers.pop(self.number)
        if "error" in answer:
            raise RuntimeError(answer["error"])
        return answer["value"]

    def leave(self, how):
        old = self.page
        if old is not None:
            self.evaluate(f"() => {{ setTimeout(() => {{ {how}; }}); }}")
        with self.turn:
            if not self.turn.wait_for(lambda: self.page != old, 60):
                raise TimeoutError("no other page came")

    @property
    def viewport_size(self):
        return self.evaluate("({ width: innerWidth, height: innerHeight })")

    def goto(self, url):
        if self.page is None:
            self.open(url)
        self.leave(f"location.href = {json.dumps(url)}")

    def reload(self):
        self.leave("location.reload()")

    def go_back(self):
        self.leave("history.back()")


class Phone(Driven):
    """The simulator, without safaridriver: on GitHub it did not find the Safari it had opened."""

    def __init__(self):
        super().__init__()
        listed = self.simctl("list", "devices", "available", "--json")
        devices = json.loads(listed.stdout)["devices"]
        phone = next(d for system in sorted(devices, reverse=True) if "iOS" in system
                     for d in devices[system] if d["name"].startswith("iPhone"))
        print("simulator:", phone["name"], flush=True)
        self.udid = phone["udid"]
        self.simctl("bootstatus", self.udid, "-b")

    def simctl(self, *args):
        return subprocess.run(["xcrun", "simctl", *args], check=True, capture_output=True)

    def open(self, url):
        for left in (2, 1, 0):  # a simulator just started may be too slow to answer
            try:
                return self.simctl("openurl", self.udid, url)
            except subprocess.CalledProcessError as err:
                print("openurl:", err.stderr.decode().strip(), flush=True)
                if not left:
                    raise

    def picture(self, path):
        self.simctl("io", self.udid, "screenshot", str(path))

    def close(self):
        pass


class TourHandler(Handler):
    driven = None

    def do_GET(self):
        if self.path.startswith("/drive/"):  # also "without a network"
            self.reply(200, self.driven.next(self.path.split("?")[1].split("&")[0]), "text/javascript")
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/drive/answer":
            self.driven.answer(*json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.reply(200, "", "text/plain")
        else:
            super().do_POST()


class Playwright:
    def __init__(self, name):
        from playwright.sync_api import sync_playwright
        self.playwright = sync_playwright().start()
        self.context = getattr(self.playwright, name).launch().new_context(viewport={"width": 1280, "height": 800})
        self.page = self.context.new_page()

    def __getattr__(self, name):
        return getattr(self.page, name)

    def picture(self, path):
        self.page.screenshot(path=path)

    def resize(self, width, height):
        self.page.set_viewport_size({"width": width, "height": height})

    @contextmanager
    def second_tab(self):
        first, self.page = self.page, self.context.new_page()
        try:
            yield self
        finally:
            self.page.close()
            self.page = first

    def close(self):
        self.playwright.stop()


class Tour:
    def __init__(self, page, sites, base, newer, pictures):
        self.page, self.sites, self.base, self.newer, self.pictures = page, sites, base, newer, pictures
        self.failed = 0

    def say(self, line):
        print(line, flush=True)
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as file:
                file.write(f"- {line}\n")

    @contextmanager
    def step(self, name):
        start = time.monotonic()
        problem = None
        try:
            yield
        except Exception as err:
            problem = f"{type(err).__name__}: {err}"
        self.failed += problem is not None
        self.say(f"{'FAILED' if problem else 'ok'} {name}, {time.monotonic() - start:.1f} s{f': {problem}' if problem else ''}")
        try:
            self.look(name, layout=False)
            if failures := self.page.evaluate("() => { const text = sessionStorage['test.failures']; delete sessionStorage['test.failures']; return text; }"):
                self.failed += 1
                self.say(f"FAILED errors of the page in {name}: {failures.strip()}")
        except Exception as err:
            self.say(f"no picture of {name}: {err}")

    def look(self, name, layout=True, scrolls=False):
        """A picture, and what is cut, covered or too small."""
        self.page.picture(self.pictures / f"{name.replace(' ', '-')}.png")
        if layout and (problems := check(self.page, scrolls=scrolls)):
            self.failed += 1
            self.say(f"FAILED layout of {name}: {'; '.join(problems)}")

    def wait(self, source, seconds=60):
        """Until `source` is true; a page on its way out answers with an error."""
        end, last = time.monotonic() + seconds, None
        while time.monotonic() < end:
            try:
                if last := self.page.evaluate(source):
                    return last
            except Exception as err:
                last = err
            time.sleep(0.2)
        raise TimeoutError(f"{source} is still {last!r}")

    def press(self, selector):
        self.wait(f"document.querySelector({json.dumps(selector)})?.checkVisibility()")
        self.page.evaluate("(selector) => document.querySelector(selector).click()", selector)

    def set_engine(self, **settings):
        self.page.evaluate("""async (changed) => {
            const { cache_used_bytes, ...settings } = await invoke("settings");
            await invoke("save_settings", { settings: { ...settings, ...changed } });
        }""", settings)
        self.page.reload()  # the page keeps the settings it read
        self.wait("engineSettings")

    def open_list(self):
        self.page.goto(f"{self.base}/index.html")
        self.wait("document.querySelectorAll('.game').length === 2")

    def open_game(self, opponent):
        self.page.evaluate("""(opponent) => [...document.querySelectorAll(".game")].find((game) => game.textContent.includes(opponent))
                                              .querySelector(".button").click()""", opponent)

    def run(self, where):
        page, sites = self.page, self.sites
        with self.step("the first opening"):
            page.goto(f"{self.base}/")
            self.say(page.evaluate("`${navigator.userAgent}, ${innerWidth} x ${innerHeight}, secure: ${isSecureContext}`"))
            self.wait("engineSettings")
            self.say("engines: " + json.dumps(page.evaluate("engineLimits")))
            if where in ("mac", "iphone"):
                self.wait("document.querySelector('#install-dialog')?.open")
                self.look("the panel of the icon")
                self.press("#install-dialog form button")
            self.wait("document.querySelector('#welcome-dialog')?.open")
            self.look("the welcome")
            self.press("#welcome-dialog form button")
            self.look("the empty list", scrolls=True)
        with self.step("the search"):
            page.evaluate("() => { document.querySelector('#username').value = 'alpha'; document.querySelector('#btn-search').click(); }")
            self.wait("document.querySelectorAll('.game').length === 2")
            self.look("the list", scrolls=True)
        with self.step("the speed at depth 15"):
            start = time.monotonic()
            self.open_game("beta")
            self.wait("waitStep === 'searching' && waitCount?.done > 3")
            self.look("the analysis")
            self.wait("waitStep === 'done'", 180)
            self.say(f"24 positions in {time.monotonic() - start:.1f} s, engines and page included")
        with self.step("the review"):
            self.press("#btn-open-review")
            self.wait("!document.querySelector('#summary').hidden")
            self.look("the summary", scrolls=True)
            page.evaluate("openMoves(8)")
            self.wait("!document.querySelector('#moves').hidden")
            self.look("the moves")
            page.evaluate("() => { document.documentElement.dataset.theme = 'dark'; }")
            self.look("the moves in dark")
        with self.step("a move tried"):
            tried = page.evaluate("""() => invoke("explore", { startFen: analysis.start_fen, moves: ["e2e4", "e7e5", "d1h5", "e8e7"],
                                                               ratings: { white: 1500, black: 1480 }, depth: 10 })""")
            assert tried["played"]["classification"] in ("mistake", "blunder"), tried["played"]
        with self.step("back with the browser"):
            page.go_back()
            self.wait("document.querySelectorAll('.game.analyzed').length === 1")
            self.open_game("beta")
            self.wait("!document.querySelector('#summary').hidden")
        with self.step("a reload during an analysis"):
            self.open_list()
            self.set_engine(depth=16, engines=1)
            self.wait("document.querySelectorAll('.game').length === 2")
            self.open_game("gamma")
            done = self.wait("waitCount?.done > 2 && waitCount.done")
            page.reload()
            assert self.wait("waitCount?.done") >= done
            self.wait("waitStep === 'done'", 180)
        with self.step("the puzzles"):
            page.evaluate("invoke('start_puzzles', { elo: 1200 })")
            page.evaluate("() => { sessionStorage.setItem('review', JSON.stringify({ puzzles: true })); }")
            page.goto(f"{self.base}/review.html")
            self.wait("puzzleStep === 1")
            self.look("a puzzle")
        with self.step("the free board"):
            page.evaluate("() => { sessionStorage.setItem('review', JSON.stringify({ board: true })); }")
            page.goto(f"{self.base}/review.html")
            self.wait("!document.querySelector('#editor').hidden")
            self.look("the editor")
        if where != "iphone":  # one size, and no way to close a tab
            with self.step("other sizes"):
                self.open_list()
                for size in ((1440, 900), (1280, 752), (673, 780)):
                    page.resize(*size)
                    self.look(f"the list at {size[0]}", scrolls=True)
            with self.step("a second tab"):
                with page.second_tab():
                    page.goto(f"{self.base}/index.html")
                    self.wait("document.querySelector('#stop-dialog')?.open")
                    self.look("the second tab")
        with self.step("without a network"):
            self.open_list()
            self.wait("navigator.serviceWorker.ready.then(() => Boolean(navigator.serviceWorker.controller))")
            sites.offline = True
            page.reload()
            self.wait("document.querySelectorAll('.game').length === 2")
            self.open_game("gamma")
            self.wait("!document.querySelector('#summary').hidden")
        sites.offline = False
        with self.step("a new version"):
            sites.folder = self.newer
            page.reload()
            self.wait("navigator.serviceWorker.getRegistration().then((registration) => Boolean(registration.waiting))")
            assert page.evaluate("document.title") == "Chess Review"
            page.goto(f"{self.base}/index.html")
            self.wait("document.title === 'Newer' && document.querySelectorAll('.game').length === 2")


def main(where, build, pictures):
    build, pictures = Path(build).resolve(), Path(pictures).resolve()
    pictures.mkdir(parents=True, exist_ok=True)
    first = build / "web/first.js"
    if WATCH not in first.read_text(encoding="utf-8"):
        added = WATCH + (ASKS if where == "iphone" else "")
        first.write_text(added + first.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        ask_the_tests(build)
    newer = build.with_name("newer")
    if not newer.exists():
        make_newer(build, newer)
    Handler.sites = sites = Sites()
    sites.chesscom("alpha", [("Alpha", "gamma", SHORT), ("Alpha", "beta", PGN)])
    server = PageServer(("127.0.0.1", PORT), partial(TourHandler, directory=build))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page = {"mac": Safari, "iphone": Phone}[where]() if where in ("mac", "iphone") else Playwright(where)
    TourHandler.driven = page
    try:
        tour = Tour(page, sites, f"http://127.0.0.1:{PORT}/app", newer, pictures)
        tour.run(where)
    finally:
        page.close()
    tour.say(f"{tour.failed} problems")
    return 1 if tour.failed else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
