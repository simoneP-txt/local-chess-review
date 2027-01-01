"""What the web-app does to stay on a device: without a network, a new version, the icon, one page at a time, the browsers it refuses."""
import pytest
from playwright.sync_api import expect

from tests.ui.layout import check
from tests.web.conftest import PGN, SHORT, make_newer, new_context
from tests.web.test_pages import open_game, search, set_engine, wait_for_review

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/"
SAFARI, SAFARI_PHONE, CHROME_PHONE = "Version/26.1 Safari/605.1.15", "Version/26.1 Mobile/15E148 Safari/604.1", "CriOS/140.0.0.0 Mobile/15E148 Safari/604.1"
READY = "() => navigator.serviceWorker.ready.then(() => Boolean(navigator.serviceWorker.controller))"


@pytest.fixture
def context(browser, sites):
    """With the offline worker, and without the panels of the first time."""
    sites.chesscom("alpha", [("Alpha", "gamma", SHORT), ("Alpha", "beta", PGN)])
    context = new_context(browser)
    context.add_init_script("localStorage.setItem('chessreview.welcomed', 'yes')")
    yield context
    context.close()


@pytest.fixture
def page(context, server):
    page = context.new_page()
    page.goto(f"{server}/app/")
    page.wait_for_function(READY)
    return page


def test_it_works_without_a_network(page, sites):
    set_engine(page, depth=10, engines=1)
    search(page)
    sites.offline = True
    page.reload()
    expect(page.locator(".game")).to_have_count(2)
    open_game(page, "gamma")
    wait_for_review(page)
    page.click("#btn-open-review")
    expect(page.locator("#summary")).to_be_visible()
    page.goto(page.url.replace("review.html", ""))  # the address of the icon
    expect(page.locator(".game")).to_have_count(2)


def test_a_puzzle_comes_back_without_a_network(page, sites):
    page.evaluate("invoke('start_puzzles', { elo: 100 })")  # one file only: from 400 to 500
    assert page.evaluate("invoke('puzzle').then((puzzle) => puzzle.rating)") <= 500
    sites.offline = True
    page.reload()
    assert page.evaluate("invoke('puzzle').then((puzzle) => puzzle.rating)") <= 500


@pytest.fixture
def newer(app_dir, tmp_path):
    return make_newer(app_dir, tmp_path / "app")


WAITING = "() => navigator.serviceWorker.getRegistration().then((registration) => Boolean(registration.waiting))"


def test_a_new_version_comes_with_the_list_and_never_during_a_review(page, sites, newer):
    set_engine(page, depth=14, engines=1)
    search(page)
    sites.folder = newer
    open_game(page, "beta")
    page.wait_for_function(WAITING)
    page.evaluate("window.same = true")
    wait_for_review(page)
    assert page.title() == "Chess Review" and page.evaluate("window.same")
    page.reload()
    expect(page.locator("#summary")).to_be_visible()
    assert page.title() == "Chess Review"
    page.click("#btn-back-nav")
    expect(page).to_have_title("Newer")
    expect(page.locator(".game.analyzed")).to_have_count(1)
    assert len(page.evaluate("caches.keys()")) == 1


def test_a_new_version_waits_for_the_review_of_another_tab(page, context, server, sites, newer):
    set_engine(page, depth=10, engines=1)
    search(page)
    open_game(page, "gamma")
    wait_for_review(page)
    sites.folder = newer
    page.evaluate("navigator.serviceWorker.getRegistration().then((registration) => registration.update())")
    page.wait_for_function(WAITING)
    second = context.new_page()
    second.goto(f"{server}/app/")
    expect(second.locator("#stop-dialog")).to_contain_text("È già aperta")
    assert second.title() == "Chess Review" and page.evaluate(WAITING)
    page.close()
    second.click("#stop-dialog button")  # the only one now
    expect(second).to_have_title("Newer")


def test_files_of_two_versions_do_not_mix(page, sites, newer):
    (newer / "css/app.css").write_text("/* of a third version */", encoding="utf-8")
    sites.folder = newer
    page.evaluate("navigator.serviceWorker.getRegistration().then((registration) => registration.update()).catch(() => {})")
    page.wait_for_function("() => navigator.serviceWorker.getRegistration().then((r) => !r.installing && !r.waiting)")
    page.reload()
    assert page.title() == "Chess Review"
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(233, 225, 206)"


def check_sizes(page):
    for width, height in ((390, 844), (320, 402), (844, 360), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("new Promise((done) => requestAnimationFrame(() => setTimeout(done, 100)))")  # Firefox moves the panel a little later
        assert not check(page), (width, height)


def test_a_second_tab_waits_for_the_first(page, context, server):
    second = context.new_page()
    second.goto(f"{server}/app/")
    dialog = second.locator("#stop-dialog")
    expect(dialog).to_contain_text("È già aperta")
    check_sizes(second)
    second.keyboard.press("Escape")
    expect(dialog).to_be_visible()
    search(page)
    page.close()
    dialog.get_by_role("button", name="Riprova").click()
    expect(second.locator("#recent-list")).to_contain_text("Alpha")


def test_a_private_window_says_why_it_does_not_work(context, server, sites):
    sites.private = True
    context.add_init_script("localStorage.removeItem('chessreview.welcomed')")
    page = context.new_page()
    page.goto(f"{server}/app/")
    expect(page.locator("#stop-dialog")).to_contain_text("navigazione privata")
    assert page.locator("dialog[open]").count() == 1  # not the panel of the first time
    assert not check(page)


@pytest.mark.parametrize("name", ["review_web.js", "review_web_bg.wasm"])
def test_a_file_that_does_not_come_can_be_asked_again(context, server, sites, name):
    sites.missing = {name}
    page = context.new_page()
    page.goto(f"{server}/app/")
    expect(page.locator("#stop-dialog")).to_contain_text("Controlla la connessione")
    sites.missing = set()
    page.click("#stop-dialog button")
    search(page)


def test_an_old_browser_gets_a_page_that_says_so(context, server):
    context.add_init_script("delete Promise.withResolvers")
    page = context.new_page()
    page.goto(f"{server}/app/")
    page.wait_for_url("**/old.html")
    expect(page.get_by_role("heading", name="Questo browser è troppo vecchio")).to_be_visible()
    expect(page.get_by_role("heading", name="This browser is too old")).to_be_visible()
    expect(page.get_by_role("heading", name="Este navegador es demasiado antiguo")).to_be_visible()
    expect(page.get_by_role("heading", name="Ce navigateur est trop ancien")).to_be_visible()
    expect(page.get_by_role("heading", name="Dieser Browser ist zu alt")).to_be_visible()


def first_time(browser, server, agent, vendor="Apple Computer, Inc.", touch=0, icon=False, **options):
    context = new_context(browser, user_agent=agent, **options)
    context.add_init_script(f"""Object.defineProperty(navigator, "vendor", {{ get: () => "{vendor}" }});
        Object.defineProperty(navigator, "maxTouchPoints", {{ get: () => {touch} }});
        if ({str(icon).lower()}) navigator.standalone = true;""")
    page = context.new_page()
    page.goto(f"{server}/app/")
    return page


@pytest.mark.parametrize("agent, touch, title", [
    (IPHONE + SAFARI_PHONE, 5, "Aggiungila alla schermata Home"), (IPHONE + CHROME_PHONE, 5, "Aggiungila alla schermata Home"),
    (MAC + SAFARI, 5, "Aggiungila alla schermata Home"), (MAC + SAFARI, 0, "Aggiungila al Dock")],
    ids=["iPhone", "Chrome on iPhone", "iPad", "Mac"])
def test_the_first_time_apple_devices_hear_about_the_icon(browser, server, sites, agent, touch, title):
    page = first_time(browser, server, agent, touch=touch)
    panel = page.locator("#install-dialog")
    expect(panel).to_contain_text(title)
    expect(page.locator("#welcome-dialog")).to_have_count(0)
    for lang in ("it", "es", "fr", "de", "en"):  # "en" last: the button below
        page.evaluate("(lang) => setLang(lang)", lang)
        check_sizes(page)
    panel.get_by_role("button", name="Stay here").click()
    expect(page.locator("#welcome-dialog")).to_be_visible()  # then that of the app
    page.reload()
    expect(page.locator("#btn-menu, #btn-engine").first).to_be_attached()
    page.wait_for_timeout(500)
    assert page.locator("dialog[open]").count() == 0
    page.context.close()


@pytest.mark.parametrize("agent, options", [
    (IPHONE + SAFARI_PHONE, {"icon": True}), (MAC + "537.36 Chrome/140.0.0.0 Safari/537.36", {"vendor": "Google Inc."}),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36", {"vendor": "Google Inc."})],
    ids=["from the icon", "Chrome on Mac", "Windows"])
def test_the_others_do_not(browser, server, sites, agent, options):
    page = first_time(browser, server, agent, **options)
    expect(page.locator("#welcome-dialog")).to_be_visible()
    assert page.locator("#install-dialog").count() == 0
    page.context.close()
