"""Setup for the tests of the app pages: app/ui/ behind the app's Content Security Policy, on a fake core.

The server is local and nothing else answers, so a page that needs the internet fails its test.
The tests skip when Playwright or its Chromium is not installed.
"""
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "app" / "ui"
CSP = json.loads((ROOT / "app/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["app"]["security"]["csp"]
PHONE, SIDEWAYS, DESKTOP = (390, 844), (844, 360), (1440, 900)
AVATARS = "https://avatars.test/"  # the only remote address a page may ask for; it never answers


class PageHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        super().end_headers()

    def log_message(self, *args):
        pass


class PageServer(ThreadingHTTPServer):
    request_queue_size = 64  # a page asks for a dozen files at once; the default 5 refuses some on Windows


HOLD = object()  # an answer the test gives later, from the page: see fake_core.js


class CoreError(Exception):
    """What a command rejects with: a key to translate and its parameters."""

    def __init__(self, key, **params):
        super().__init__(key)
        self.error = {"key": key, "params": params}


class FakeCore:
    """`answers[command]` is HOLD, a value, or a function of the arguments that returns one or raises CoreError."""

    def __init__(self):
        self.answers, self.calls = {}, []

    def invoke(self, _source, command, args):
        self.calls.append((command, args))
        answer = self.answers[command]
        try:
            value = answer(args) if callable(answer) else answer
            return {"hold": True} if value is HOLD else {"value": value}
        except CoreError as err:
            return {"error": err.error}


@pytest.fixture(scope="session")
def base_url():
    server = PageServer(("127.0.0.1", 0), partial(PageHandler, directory=UI))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except sync_api.Error:
            pytest.skip("Chromium for Playwright is not installed: run python -m playwright install chromium")
        yield browser
        browser.close()


@pytest.fixture
def fake():
    return FakeCore()


@pytest.fixture
def page(browser, base_url, fake, request):
    width, height, *touch = getattr(request, "param", PHONE)  # a third value: a touch screen
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=bool(touch))
    page = context.new_page()
    page.set_default_timeout(15_000)
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path=Path(__file__).with_name("fake_core.js"))
    problems = []

    def refuse(route):
        if not route.request.url.startswith(AVATARS):
            problems.append(f"asked for {route.request.url}")
        route.abort()

    page.route(lambda url: not url.startswith((base_url, "data:")), refuse)
    page.on("console", lambda message: "Content Security Policy" in message.text and problems.append(message.text))
    yield page
    context.close()
    assert not problems, "\n".join(problems)
