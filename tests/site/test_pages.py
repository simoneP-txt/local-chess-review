"""The two pages of the website as they are written: sizes, files, colours, languages, and without scripts."""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import pytest

from tests.site.conftest import FOLDER, SITE
from tests.ui.conftest import ANDROID, UI, WINDOWS
from tests.ui.layout import check

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

PAGES = {"": "index.html", "en/": "en/index.html"}
DOWNLOAD = "https://github.com/simoneP-txt/local-chess-review/releases/latest/download/"
# phones, foldables, tablets, both ways round, windows of a PC at half and at full screen
SIZES = [(280, 560), (320, 480), (344, 810), (360, 640), (375, 667), (393, 780), (480, 980), (500, 900), (673, 780), (720, 860),
         (768, 1024), (820, 1180), (844, 360), (960, 1000), (1024, 768), (1100, 700), (1280, 520), (1280, 752), (1366, 650),
         (1440, 900), (1920, 960), (2560, 1300)]

both_pages = pytest.mark.parametrize("path", PAGES, ids=["it", "en"])


@both_pages
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("engine", ["chromium", "firefox", "webkit"])
def test_the_page_fits_every_window(visit, engine, theme, path):
    # the three layouts of the download, one in each browser; WebKit here says it is a Mac
    agent = {"chromium": {"user_agent": ANDROID}, "firefox": {"user_agent": WINDOWS}, "webkit": {}}[engine]
    page = visit(path, engine, color_scheme=theme, reduced_motion="reduce", **agent)
    problems = []
    for width, height in SIZES:
        page.set_viewport_size({"width": width, "height": height})
        problems += [f"{width}x{height}: {problem}" for problem in check(page, scrolls=True, touch=44)]
        button = page.locator("#get > a:visible").first.bounding_box()
        if button["y"] + button["height"] > height:
            problems.append(f"{width}x{height}: the button is under the first screen")
    assert not problems, "\n".join(problems)


@both_pages
def test_the_page_is_whole_without_scripts(visit, path):
    page = visit(path, java_script_enabled=False)
    for system, name in (("windows", "chess-review-windows.exe"), ("android", "chess-review-android.apk")):
        expect(page.locator(f"#get a.{system}")).to_be_visible()
        expect(page.locator(f"#get a.{system}")).to_have_attribute("href", DOWNLOAD + name)
        expect(page.locator(f"#install .{system}")).to_be_visible()
    expect(page.locator("#install .other")).to_be_visible()
    for later in ("#stage button", "#theme", "#downloads", "#hashes", "#get .other"):
        assert page.locator(f"{later} >> visible=true").count() == 0, later
    for section in page.locator(".reveal:not(.pc)").all():
        expect(section).to_have_css("opacity", "1")


@both_pages
def test_the_bar_leads_to_the_code(visit, path):
    link = visit(path).get_by_role("banner").get_by_role("link", name="GitHub")
    expect(link).to_have_attribute("href", "https://github.com/simoneP-txt/local-chess-review")
    expect(link.locator("svg")).to_be_visible()


@pytest.mark.parametrize("width", [280, 320, 360, 390, 430, 460, 768])
def test_the_bar_is_one_line(visit, width):
    page = visit(size=(width, 800))
    tops = page.evaluate("""() => [...document.querySelectorAll("header .wrap > *")].map((el) => {
        const box = el.getBoundingClientRect();
        return Math.round(box.top + box.height / 2);
    })""")
    assert len(tops) == 4 and max(tops) - min(tops) <= 1, tops


@both_pages
def test_the_privacy_part_says_what_the_gdpr_asks(visit, path):
    """Art. 13: who, how to write to them, why, on what grounds, who else, for how long, the rights and the complaint."""
    privacy = visit(path).locator("#privacy")
    english = path == "en/"
    for words in ("Simone Paoletti", "GitHub", "Tally", "Microsoft", "6(1)(f)" if english else "6.1.f",
                  "within a year" if english else "entro un anno", "90"):
        expect(privacy).to_contain_text(words)
    for link in ("mailto:localchessreview@gmail.com", "https://tally.so/help/gdpr", "https://www.garanteprivacy.it/"):
        expect(privacy.locator(f'a[href="{link}"]')).to_have_count(1)


@pytest.mark.parametrize("path, name, form", [("", "Dammi un feedback", "2jLXQb"), ("en/", "Give feedback", "xV2rO9")], ids=["it", "en"])
def test_the_footer_asks_for_feedback_and_the_privacy_part_covers_it(visit, path, name, form):
    page = visit(path)
    expect(page.get_by_role("contentinfo").get_by_role("link", name=name, exact=True)).to_have_attribute("href", f"https://tally.so/r/{form}")
    [part] = [text for text in page.locator("#privacy p").all_text_contents() if name in text]
    assert ("modello del telefono" if path == "" else "model of the phone") in part  # what the app adds to the form


def test_both_languages_have_the_same_page(visit):
    outline = "[...document.body.querySelectorAll('*')].map((el) => `${el.localName}#${el.id}.${el.className}`)"
    italian, english = (visit(path, java_script_enabled=False).evaluate(outline) for path in PAGES)
    assert italian == english


def test_the_tags_are_those_of_the_app():
    colours = re.compile(r"(--(?:on-)?tag-[a-z]+): (#[0-9A-F]{6})")
    app, site = (dict(colours.findall(css.read_text(encoding="utf-8"))) for css in (UI / "css/app.css", SITE / "css/site.css"))
    assert len(app) == 12 and site == app
    symbols = dict(re.findall(r'cls: "([a-z]+)", (?:text|path): "([^"]+)"', (UI / "js/icons.js").read_text(encoding="utf-8")))
    for page in PAGES.values():
        drawn = re.findall(r'class="tag ([a-z]+)" aria-hidden="true">(?:<svg viewBox="0 0 16 16"><path d=")?([^"<]+)', (SITE / page).read_text(encoding="utf-8"))
        assert len(symbols) == 11 and dict(drawn) == symbols


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.found = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.found += [value for name, value in attrs if name in ("src", "srcset", "href")]


@both_pages
def test_every_file_of_the_page_is_there(path):
    asked = [(path, link) for link in Links((SITE / PAGES[path]).read_text(encoding="utf-8")).found]
    asked += [("css/", link) for link in re.findall(r'url\("([^"]+)"\)', (SITE / "css/site.css").read_text(encoding="utf-8"))]
    assert len(asked) > 20
    for base, link in asked:
        if link.startswith(("https:", "mailto:", "#")):
            continue
        assert not link.startswith("/"), f"{link}: the website lives in {FOLDER}"
        address = urljoin(f"/{base}", link)
        if address == "/app/":  # the web-app: scripts/web_app.py builds it when the website goes out
            continue
        file = SITE / address.lstrip("/").split("#")[0]
        assert (file / "index.html" if file.is_dir() else file).is_file(), link


@pytest.mark.parametrize("language", ["it", "en"])
def test_every_picture_of_the_screens_is_there(language):
    names = {f"{screen}-{what}" for screen in ("pc", "phone") for what in (50, 51, 52, 53, 54, "summary")} | {"phone-puzzle"}
    assert {file.name for file in (SITE / "img" / language).iterdir()} == {f"{name}{theme}.webp" for name in names for theme in ("", "-dark")}


def variables(css, selector):
    return dict(re.findall(r"(--[\w-]+):\s*(#\w+)", css.split(selector + " {", 1)[1].split("}")[0]))


def test_the_colours_are_those_of_the_app():
    app, site = ((folder / name).read_text(encoding="utf-8") for folder, name in ((UI, "css/app.css"), (SITE, "css/site.css")))
    light = variables(app, ":root, [data-theme=light]")
    themes = {":root": light, ":root:not([data-theme=light])": light | variables(app, "[data-theme=dark]")}
    for selector, colours in themes.items():
        mine = variables(site, selector)
        assert len(mine) > 10
        assert {name: value for name, value in mine.items() if name in colours and value.upper() != colours[name].upper()} == {}
    # once for the device that is dark, once for who chooses it with the moon
    assert variables(site, ":root:not([data-theme=light])") == variables(site, ":root[data-theme=dark]")
