"""Setup for the tests of the app pages: app/ui/ behind the app's Content Security Policy, on a fake core.

The server is local and nothing else answers, so a page that needs the internet fails its test.
The tests skip when Playwright or its Chromium is not installed.
"""
import json
import os
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "app" / "ui"
CSP = json.loads((ROOT / "app/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["app"]["security"]["csp"]
# UI_LANG=es runs the measures of the layout in that language; without it they take Italian and English
UI_LANG = os.environ.get("UI_LANG")
LANGS = [UI_LANG] if UI_LANG else ["it", "en"]
if UI_LANG and not (UI / "js" / "lang" / f"{UI_LANG}.js").is_file():  # the app would fall back and the measures pass
    raise pytest.UsageError(f"UI_LANG={UI_LANG}: no such language in {UI / 'js' / 'lang'}")
BROWSER = os.environ.get("UI_BROWSER", "chromium")  # webkit is what Safari shows the web-app with
PHONE, SIDEWAYS, DESKTOP = (390, 844), (844, 360), (1440, 900)
AVATARS = "https://avatars.test/"  # the only remote address a page may ask for; it never answers
WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36"
ANDROID = "Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 Chrome/140.0.0.0 Mobile Safari/537.36"

LIMITS = {"cores": 8, "engines": {"min": 1, "max": 8, "default": 6}, "depth": {"min": 10, "max": 22, "default": 15},
          "version": "Stockfish 19", "error": None}
SETTINGS = {"depth": 15, "explore_depth": 17, "engines": 6, "cache_limit_mb": None, "cache_used_bytes": 3 * 1024 * 1024}
# what the bar of every page asks, and the page of the games when it opens
DEFAULTS = {"engine_limits": LIMITS, "settings": SETTINGS, "cancel_analysis": None, "new_version": None,
            "last_crash": None}


class PageHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        super().end_headers()

    def log_message(self, *args):
        pass


class PageServer(ThreadingHTTPServer):
    request_queue_size = 64  # a page asks for a dozen files at once; the default 5 refuses some on Windows

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a page closed while a file was on its way
            super().handle_error(request, client_address)


HOLD = object()  # an answer the test gives later, from the page: see fake_core.js


class CoreError(Exception):
    """What a command rejects with: a key to translate and its parameters."""

    def __init__(self, key, **params):
        super().__init__(key)
        self.error = {"key": key, "params": params}


class FakeCore:
    """`answers[command]` is HOLD, a value, or a function of the arguments that returns one or raises CoreError.
    The commands of DEFAULTS answer without being set."""

    def __init__(self):
        self.answers, self.calls = {}, []

    def invoke(self, _source, command, args):
        self.calls.append((command, args))
        answer = self.answers[command] if command in self.answers else DEFAULTS[command]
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
            browser = getattr(playwright, BROWSER).launch()
        except sync_api.Error:
            pytest.skip(f"no browser: run python -m playwright install {BROWSER}")
        if BROWSER != "chromium":  # some tests move a finger, or change the monitor, as only Chromium lets them
            sync_api.BrowserContext.new_cdp_session = lambda *_: pytest.skip("only in Chromium")
        yield browser
        browser.close()


@pytest.fixture
def fake():
    return FakeCore()


@pytest.fixture
def page(browser, base_url, fake, request):
    width, height, *touch = getattr(request, "param", PHONE)  # a third value: a touch screen
    windows = width >= 1000 and not touch
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=bool(touch), locale="it-IT",
                                  user_agent=WINDOWS if windows else ANDROID)
    page = context.new_page()
    page.set_default_timeout(15_000)
    page.expose_binding("fakeInvoke", fake.invoke)
    page.add_init_script(path=Path(__file__).with_name("fake_core.js"))
    if UI_LANG:  # unless the test, or the page itself, has chosen one
        page.add_init_script(f'localStorage.getItem("chessreview.lang") || localStorage.setItem("chessreview.lang", "{UI_LANG}");')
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


def open_menu(page, wide):
    """Opens where the choices of the app are: the panel of the button `wide` in the whole bar, else ☰, else ⋯."""
    for button in (wide, "#btn-menu", "#btn-more"):
        if page.is_visible(button):
            page.click(button)
            return page.locator("dialog[open]")
    raise AssertionError("no menu in the bar")


def close_menu(page):
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog[open]", state="detached")


def open_engine(page):
    page.wait_for_selector("#btn-engine:enabled", state="attached")
    if open_menu(page, "#btn-engine").get_attribute("id") != "engine-dialog":
        page.locator("dialog[open] [data-panel=engine-dialog]").click()
    page.wait_for_selector("#engine-dialog", state="visible")


def open_credits(page):
    open_menu(page, "#btn-gear").locator("[data-panel=credits-dialog]").click()


def choose_lang(page, lang):
    menu = open_menu(page, "#btn-gear")
    button = menu.locator(f"[data-lang-choice={lang}]")
    if not button.count():  # the others have a panel of their own, which closes by itself
        menu.locator("[data-panel=lang-dialog]").click()
        button = page.locator(f"#lang-dialog [data-lang-choice={lang}]")
    button.click()
    if page.locator("dialog[open]").count():
        close_menu(page)


def choose_theme(page, theme):
    open_menu(page, "#btn-theme").locator(f"[data-theme-choice={theme}]").click()
    close_menu(page)


def go_to(page, section):
    """"games", "puzzles" or "board", from the bar or from the drawer."""
    link = page.locator(f"#bar [data-section={section}]")
    if not link.is_visible():
        page.click("#btn-menu")
        link = page.locator(f"#drawer [data-section={section}]")
    link.click()
