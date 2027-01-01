"""What the website does with its two scripts: the device, the language, the theme, the screens to try, version.json."""
import json
import re

import pytest

from tests.site.conftest import SITE
from tests.site.test_pages import PAGES
from tests.ui.conftest import ANDROID, WINDOWS

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

LINUX = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
CHROMEBOOK = LINUX.replace("Linux x86_64", "CrOS x86_64 14541.0.0")
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
AMBER = "rgb(232, 163, 61)"
VERSION = {"version": "2.0.0", "date": "2027-01-10", "windows": {"size": 84278512, "sha256": "a1" * 32, "downloads": 1040},
           "android": {"size": 138831240, "sha256": "b2" * 32, "downloads": 17}}
NO_STORAGE = """for (const name of ["localStorage", "sessionStorage"])
    Object.defineProperty(window, name, { get() { throw new DOMException("no", "SecurityError"); } });"""
every_browser = pytest.mark.parametrize("engine", ["chromium", "firefox", "webkit"])


def answer(body, status=200):
    """version.json as the server gives it; None: it is not there."""
    def before(page):
        page.route("**/version.json", lambda route: route.fulfill(status=status if body is not None else 404, body=body or ""))
    return before


def amber(page):
    return page.locator("#get > a:visible").evaluate_all(
        f"(all) => all.filter((el) => getComputedStyle(el).backgroundColor === '{AMBER}').map((el) => el.classList[1])")


# ---------- the device ----------

@pytest.mark.parametrize("agent, touch, device", [
    (WINDOWS, False, "windows"), (WINDOWS, True, "windows"), (ANDROID, True, "android"),
    (LINUX, True, "android"),  # a tablet: its Chrome asks for the desktop site
    (LINUX, False, "other"), (CHROMEBOOK, True, "other"), (IPHONE, True, "other"), (MAC, True, "other"), (MAC, False, "other"),
])
def test_each_device_gets_its_button(visit, agent, touch, device):
    page = visit(user_agent=agent, is_mobile=touch, has_touch=touch, size=(820, 1180), color_scheme="light")
    links = page.locator("#get > a:visible")
    expect(links).to_have_count(3 if device == "other" else 2)
    assert amber(page) == [device]
    assert page.locator("#get > p:visible").evaluate_all("(all) => all.map((el) => el.className.split(' ').pop())") == (
        ["other", "other"] if device == "other" else [device])
    for first in (links.first, page.locator("#install > div").first):  # on the screen, and for the keyboard too
        expect(first).to_have_class(re.compile(device))


@pytest.mark.parametrize("path", PAGES)
def test_without_an_app_the_button_opens_the_web_app(visit, site_url, path):
    page = visit(path, user_agent=IPHONE)
    assert page.locator("#get a.other").evaluate("(el) => el.href") == f"{site_url}app/"
    assert page.locator("#install .other a").evaluate("(el) => el.href") == f"{site_url}app/"


# ---------- the language ----------

def test_other_browsers_go_to_english(visit, site_url):
    page = visit("?from=chat#file", locale="pt-PT")
    page.wait_for_url(f"{site_url}en/?from=chat#file")
    assert visit(locale="it-CH").url == site_url
    assert visit("en/", locale="it-IT").url == f"{site_url}en/"  # the address one was given
    assert visit("?lang=it#privacy", locale="en-US").url == f"{site_url}?lang=it#privacy"  # from the app in Italian
    assert visit("?lang=xx", locale="it-IT").url == f"{site_url}?lang=xx"  # a language nobody has is no choice
    second = lambda page: page.add_init_script("Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'it-IT'] });")
    assert visit(locale="pt-BR", before=second).url == site_url  # the first language of the device that the site has
    assert visit(locale="en-US", user_agent=f"{LINUX} (compatible; Googlebot/2.1)").url == site_url  # or it never finds the Italian page


@pytest.mark.parametrize("locale, page_of", [("es-MX", "es/"), ("de-CH", "de/"), ("pt-PT", "en/"), ("fr-FR", "fr/")])
def test_the_device_gets_the_page_of_its_language(visit, site_url, locale, page_of):
    visit("?from=chat#file", locale=locale).wait_for_url(f"{site_url}{page_of}?from=chat#file")


def test_the_first_language_the_site_has_and_the_one_of_the_web_app(visit, site_url):
    second = lambda page: page.add_init_script("Object.defineProperty(navigator, 'languages', { get: () => ['pt-BR', 'fr-CA'] });")
    visit(locale="pt-BR", before=second).wait_for_url(f"{site_url}fr/")
    chosen = lambda page: page.add_init_script("localStorage.setItem('chessreview.lang', 'es')")  # the web-app and the site share it
    visit(locale="it-IT", before=chosen).wait_for_url(f"{site_url}es/")


@pytest.mark.parametrize("before", [None, lambda page: page.add_init_script(NO_STORAGE)], ids=["storage", "no storage"])
def test_from_another_language_the_italian_page_stays(visit, site_url, before):
    page = visit(locale="es-ES", before=before)
    page.wait_for_url(f"{site_url}es/")
    page.click("header nav a[hreflang=it]")
    page.wait_for_url(site_url)
    page.wait_for_timeout(200)
    assert page.url == site_url
    page.click("header summary")
    page.click("header details a[hreflang=de]")
    page.wait_for_url(f"{site_url}de/")
    assert page.evaluate("(() => { try { return localStorage.getItem('chessreview.lang'); } catch { return 'no storage'; } })()") in ("de", "no storage")


@pytest.mark.parametrize("before", [None, lambda page: page.add_init_script(NO_STORAGE)], ids=["storage", "no storage"])
@every_browser
def test_the_language_chosen_stays(visit, site_url, engine, before):
    page = visit("en/", engine, locale="en-US", before=before)
    page.click("header nav a:not([aria-current])")
    page.wait_for_url(site_url)
    page.wait_for_timeout(200)
    assert page.url == site_url
    if not before:
        page.goto("about:blank")
        page.goto(site_url)
        assert page.url == site_url
        page.click("header nav a:not([aria-current])")
        page.wait_for_url(f"{site_url}en/")
        page.goto(site_url)
        page.wait_for_url(f"{site_url}en/")


# ---------- the theme ----------

@pytest.mark.parametrize("device", ["light", "dark"])
@every_browser
def test_the_moon_changes_the_page_and_the_pictures(visit, engine, device):
    page = visit("", engine, size=(390, 844), color_scheme=device)
    ground, hero = page.locator("body"), page.locator("#stage .phone img")
    colours = {"light": "rgb(233, 225, 206)", "dark": "rgb(11, 30, 34)"}
    picture = "([el, dark]) => el.currentSrc.includes('-dark') === dark"
    for theme in ("dark", "light") if device == "light" else ("light", "dark"):
        page.click("#theme")
        expect(ground).to_have_css("background-color", colours[theme])
        page.wait_for_function(picture, arg=[hero.element_handle(), theme == "dark"])
        page.reload()
        expect(ground).to_have_css("background-color", colours[theme])
        page.wait_for_function(picture, arg=[hero.element_handle(), theme == "dark"])
    assert page.evaluate("localStorage.getItem('chessreview.theme')") is None  # back to what the device says


# ---------- the screens to try ----------

def shown(page):
    """The move of each screen that can be seen, from its picture and from its text, and what is said."""
    page.wait_for_function("[...document.querySelectorAll('#stage img')].every((img) => !img.checkVisibility() || (img.complete && img.naturalWidth > 0))")
    return page.evaluate("""() => [...document.querySelectorAll('#stage img')].filter((img) => img.checkVisibility())
        .map((img) => [img.currentSrc.match(/(\\w+-\\d+)/)[1], img.alt.split(': ')[1]])
        .concat([document.getElementById('said').textContent])""")


@pytest.mark.parametrize("way", ["click", "tap", "Enter", "Space"])
@every_browser
def test_next_moves_both_screens(visit, engine, way):
    page = visit("", engine, has_touch=way == "tap", reduced_motion="reduce")

    def press(selector):
        button = page.locator(selector)
        if way in ("click", "tap"):
            getattr(button, way)()
        else:
            button.focus()
            page.keyboard.press(way)
    first = "25… Alfiere f3, migliore"
    assert shown(page) == [["pc-50", first], ["phone-50", first], ""]
    press("#stage .pc .next")
    blunder = "26. Alfiere d4, svista"
    assert shown(page) == [["pc-51", blunder], ["phone-51", blunder], blunder]
    press("#stage .phone .back")
    assert shown(page) == [["pc-50", first], ["phone-50", first], first]
    press("#stage .phone .back")
    last = "27… Torre per e8, scacco, migliore"
    assert shown(page) == [["pc-54", last], ["phone-54", last], last]
    press("#stage .pc .next")
    assert shown(page)[0] == ["pc-50", first]


@pytest.mark.parametrize("path", PAGES)
def test_next_is_called_as_the_page_says(visit, path):
    page = visit(path)
    word = page.locator(".try").inner_text().split()[-1].strip(".„“")  # "press Next": for who speaks to the device too
    expect(page.get_by_role("button", name=word, exact=True)).to_have_count(2)


@pytest.mark.parametrize("theme, ring", [("light", "rgb(20, 38, 43)"), ("dark", "rgb(242, 237, 224)")])
def test_the_ring_shows_on_the_pictures(visit, theme, ring):
    page = visit(color_scheme="dark" if theme == "light" else "light")
    page.click("#theme")  # the picture follows the moon, and so does the ring
    for button in page.locator("#stage button").all():
        button.focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        expect(button).to_be_focused()
        expect(button).to_have_css("outline-color", ring)
        expect(button).to_have_css("outline-offset", "-3px")  # inside: the frame of the phone cuts what is out


@pytest.mark.parametrize("size", [(280, 560), (320, 480), (393, 780), (768, 1024), (1100, 700), (1180, 820), (1440, 900)])
def test_a_finger_finds_the_buttons_of_the_screens(visit, size):
    page = visit(size=size)
    screen = ".pc" if size[0] >= 1100 else ".phone"  # beside the PC the phone is small, and its buttons are there twice
    for button in page.locator(f"#stage {screen} button").all():
        box = button.bounding_box()
        assert min(box["width"], box["height"]) >= 44, box


def test_quick_presses_stay_together(visit):
    held = []
    page = visit(size=(390, 844), before=lambda page: page.route(re.compile(r"phone-5[1-4]"), lambda route: held.append(route)))
    for _ in range(7):
        page.click("#stage .phone .next")
    miss = "26… a4, occasione mancata"
    assert page.locator("#stage .phone img").get_attribute("alt").endswith(miss)
    for route in reversed(held):
        route.continue_()
    assert shown(page) == [["phone-52", miss], miss]


def test_the_other_pictures_wait_for_the_page(visit):
    page = visit(color_scheme="dark")
    page.wait_for_load_state("networkidle")
    loaded = page.evaluate("performance.getEntriesByType('navigation')[0].loadEventStart")
    others = page.evaluate("""performance.getEntriesByType("resource").map((file) => [file.name.split("/").pop(), file.startTime])
        .filter(([name]) => /-5[1-4]/.test(name))""")
    assert sorted(name for name, _ in others) == sorted(
        f"{screen}-{ply}-dark.webp" for screen in ("pc", "phone") for ply in (51, 52, 53, 54))
    assert loaded > 0 and all(start >= loaded for _, start in others)


def test_a_phone_does_not_ask_for_the_screens_of_the_pc(visit):
    asked = []
    page = visit(size=(390, 844), before=lambda page: page.on("request", lambda request: asked.append(request.url)))
    page.wait_for_load_state("networkidle")
    page.evaluate("document.querySelector('footer').scrollIntoView({ behavior: 'instant' })")
    page.wait_for_load_state("networkidle")
    assert not [url for url in asked if "/pc-" in url]


# ---------- version.json ----------

@pytest.mark.parametrize("path, sizes, needs, count", [
    ("", ["Gratis, 84 MB. Come si installa", "Gratis, 139 MB. Come si installa"],
     ["Per Windows 10 o 11 a 64 bit. Versione 2.0.0.", "Da Android 7 in su, ARM a 64 bit. Versione 2.0.0."], "Scaricata 1057 volte"),
    ("en/", ["Free, 84 MB. How to install it", "Free, 139 MB. How to install it"],
     ["For 64-bit Windows 10 or 11. Version 2.0.0.", "For Android 7 or later, 64-bit ARM. Version 2.0.0."], "Downloaded 1,057 times"),
    ("es/", ["Gratis, 84 MB. Cómo se instala", "Gratis, 139 MB. Cómo se instala"],
     ["Para Windows 10 u 11 de 64 bits. Versión 2.0.0.", "Para Android 7 o posterior, ARM de 64 bits. Versión 2.0.0."],
     "Descargada 1057 veces"),
    ("fr/", ["Gratuit, 84 Mo. Comment l’installer", "Gratuit, 139 Mo. Comment l’installer"],  # octets, not bytes
     ["Pour Windows 10 ou 11, 64 bits. Version 2.0.0.", "À partir d’Android 7, ARM 64 bits. Version 2.0.0."],
     "Téléchargements : 1 057"),
    ("de/", ["Kostenlos, 84 MB. Installation", "Kostenlos, 139 MB. Installation"],
     ["Für Windows 10 oder 11 mit 64 Bit. Version 2.0.0.", "Ab Android 7, 64-Bit-ARM. Version 2.0.0."], "1.057-mal heruntergeladen"),
], ids=["it", "en", "es", "fr", "de"])
def test_the_version_fills_the_page(visit, path, sizes, needs, count):
    page = visit(path, before=answer(json.dumps(VERSION)), user_agent=WINDOWS)
    expect(page.locator("#get p:not(.other)")).to_have_text(sizes)
    expect(page.locator("#install > :not(.other) .needs")).to_have_text(needs)
    expect(page.locator("#downloads")).to_have_text(count)
    expect(page.locator("#downloads")).to_be_visible()
    page.click("#file summary")
    expect(page.locator("#hashes dd")).to_have_text(["a1" * 32, "b2" * 32])
    expect(page.locator("#hashes")).to_be_visible()


@pytest.mark.parametrize("body", [
    None, "<html>", "[]", "null", '{"version": 3}', '{"version": "2.0.0"}', '{"version": "2.0.0", "windows": {}, "android": null}',
    '{"version": "<b>2</b>", "windows": {"size": "84", "sha256": 5}, "android": {"size": -1}}',
])
def test_without_a_good_version_the_page_stays_whole(visit, body):
    page = visit(before=answer(body), user_agent=WINDOWS)
    page.wait_for_load_state("networkidle")
    expect(page.locator("#get p.windows")).to_have_text("Gratis. Come si installa")
    expect(page.locator("#install .windows .needs")).to_have_text("Per Windows 10 o 11 a 64 bit.")
    expect(page.locator("#hashes")).to_be_hidden()
    expect(page.locator("#downloads")).to_be_hidden()
    assert not re.search("undefined|NaN|null", page.inner_text("body"))
    assert page.locator("#get > a:visible").evaluate_all("(all) => all.map((el) => el.href.split('/').pop())") == [
        "chess-review-windows.exe", "chess-review-android.apk"]


# ---------- the download ----------

@pytest.mark.parametrize("engine", ["chromium", "firefox"])  # there is no Safari where the app runs
@pytest.mark.parametrize("agent, system, alone", [(ANDROID, "android", True), (WINDOWS, "windows", False)])
def test_a_phone_gets_the_app_without_leaving_the_page(visit, engine, agent, system, alone):
    asked = []

    def before(page):
        def give(route):
            asked.append(route.request.frame != page.main_frame)
            route.fulfill(body="app", headers={"content-type": "application/octet-stream", "content-disposition": "attachment"})
        page.route("https://github.com/**/releases/latest/download/*", give)
    page = visit("", engine, user_agent=agent, before=before)
    for _ in range(2):  # who loses the file asks for it again
        with page.expect_download():
            page.click(f"#get > a.{system}")
    assert asked == [alone, alone]


# ---------- the rest ----------

@pytest.mark.parametrize("agent, system", [(WINDOWS, "windows"), (ANDROID, "android"), (IPHONE, "other")])
def test_the_button_leads_to_the_instructions(visit, agent, system):
    page = visit(user_agent=agent, size=(393, 780))
    page.click(f"#get p.{system} a[href='#install']")
    expect(page.locator(f"#install .{system}")).to_be_in_viewport()


def test_the_bar_is_whole_with_the_text_at_200(visit):
    page = visit(size=(196, 390))  # a phone 393 points wide, enlarged twice
    for part in ("header nav", "#theme"):
        box = page.locator(part).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 196, part
    assert page.locator("header nav").evaluate("(el) => el.scrollWidth <= el.clientWidth")


@every_browser
def test_a_link_opens_what_it_leads_to(visit, engine):
    page = visit("", engine)
    page.click("footer a[href='#privacy']")
    expect(page.locator("#privacy")).to_have_attribute("open", "")
    expect(page.locator("#privacy p").first).to_be_in_viewport()
    expect(visit("#file", engine).locator("#file")).to_have_attribute("open", "")


@every_browser
def test_the_sections_appear_when_one_gets_there(visit, engine):
    page = visit("", engine)
    section = page.locator(".puzzles .reveal").last
    expect(section).to_have_css("opacity", "0")
    section.scroll_into_view_if_needed()
    expect(section).to_have_css("opacity", "1")


def test_a_page_whose_second_script_fails_still_shows_everything(visit):
    page = visit(before=lambda page: page.route("**/site.js", lambda route: route.abort()))
    page.wait_for_timeout(300)
    for section in page.locator(".reveal:not(.pc, .phone)").all():
        expect(section).to_have_css("opacity", "1")


def test_every_page_shares_the_scripts():
    for name in PAGES.values():
        up = "../" * name.count("/")
        head = (SITE / name).read_text(encoding="utf-8").split("</head>")[0]
        assert f'<script src="{up}js/start.js"></script>' in head
        assert f'<script defer src="{up}js/site.js"></script>' in head
