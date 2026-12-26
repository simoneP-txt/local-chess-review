"""Setup for the tests of the website: site/ under the address GitHub Pages gives it, in three browsers.

Nothing else answers, so a page that asks another address fails its test. The tests skip without Playwright and its browsers:
python -m playwright install chromium firefox webkit

With SITE_URL=https://simonep-txt.github.io/local-chess-review/ they open the published pages instead.
"""
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler

import pytest

from tests.ui.conftest import ROOT, PageServer

SITE = ROOT / "site"
FOLDER = "/local-chess-review/"


class SiteHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):  # out of its folder there is nothing
        return super().translate_path(f"/{path.removeprefix(FOLDER)}" if path.startswith(FOLDER) else "/nothing/here")

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def site_url():
    if published := os.environ.get("SITE_URL"):
        yield published
        return
    server = PageServer(("127.0.0.1", 0), partial(SiteHandler, directory=SITE))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}{FOLDER}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browsers():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        opened = {}

        def browser(engine):
            if engine not in opened:
                try:
                    opened[engine] = getattr(playwright, engine).launch()
                except sync_api.Error:
                    pytest.skip(f"{engine} for Playwright is not installed: run python -m playwright install {engine}")
            return opened[engine]
        yield browser
        for browser in opened.values():
            browser.close()


@pytest.fixture
def visit(browsers, site_url):
    """visit("en/", "webkit", size=(390, 844), before=lambda page: ..., **options of the browser context)"""
    contexts, problems = [], []

    def open_page(path="", engine="chromium", size=(1440, 900), before=None, **options):
        context = browsers(engine).new_context(**{"viewport": {"width": size[0], "height": size[1]}, "locale": "it-IT", **options})
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(15_000)

        def refuse(route):
            problems.append(f"asked for {route.request.url}")
            route.abort()
        page.route(lambda url: not url.startswith((site_url, "data:")), refuse)
        page.on("pageerror", lambda error: problems.append(str(error)))
        if before:
            before(page)
        page.goto(site_url + path)
        return page
    yield open_page
    for context in contexts:
        context.close()
    assert not problems, "\n".join(problems)
