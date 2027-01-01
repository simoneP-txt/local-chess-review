"""The pages of the website, one per language, as they are written: sizes, files, colours, languages, and without scripts."""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import pytest

from tests.site.conftest import FOLDER, SITE
from tests.ui.conftest import ANDROID, UI, WINDOWS
from tests.ui.layout import check
from tests.ui.test_texts import app_texts

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

LANGS = ["it", "en", "es", "fr", "de"]
PAGES = {"": "index.html"} | {f"{lang}/": f"{lang}/index.html" for lang in LANGS[1:]}
HOME = "https://simonep-txt.github.io/local-chess-review/"
CLASSES = ["brilliant", "great", "best", "excellent", "good", "book", "forced", "inaccuracy", "mistake", "miss", "blunder"]
DOWNLOAD = "https://github.com/simoneP-txt/local-chess-review/releases/latest/download/"
# phones, foldables, tablets, both ways round, windows of a PC at half and at full screen
SIZES = [(280, 560), (320, 480), (344, 810), (360, 640), (375, 667), (393, 780), (480, 980), (500, 900), (673, 780), (720, 860),
         (768, 1024), (820, 1180), (844, 360), (960, 1000), (1024, 768), (1100, 700), (1280, 520), (1280, 752), (1366, 650),
         (1440, 900), (1920, 960), (2560, 1300)]

every_page = pytest.mark.parametrize("path", PAGES, ids=LANGS)


@every_page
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


@every_page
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


@every_page
def test_the_bar_leads_to_the_code(visit, path):
    link = visit(path).get_by_role("banner").get_by_role("link", name="GitHub")
    expect(link).to_have_attribute("href", "https://github.com/simoneP-txt/local-chess-review")
    expect(link.locator("svg")).to_be_visible()


WIDTHS = [280, 320, 349, 350, 360, 390, 419, 420, 460, 599, 600, 768]
# path: what the third button says, its short code, its name
BUTTON = {"": ("Altre lingue", "", "Altre lingue"), "en/": ("Other languages", "", "Other languages"),
          "es/": ("Español", "ES", "Otros idiomas: Español"), "fr/": ("Français", "FR", "Autres langues\u00a0: Français"),
          "de/": ("Deutsch", "DE", "Weitere Sprachen: Deutsch")}


@every_page
def test_the_bar_is_one_line(visit, path):
    page = visit(path)
    text, code, name = BUTTON[path]
    button = page.locator("header summary")
    assert button.get_attribute("aria-label") == name
    assert button.get_attribute("aria-current") == ("true" if code else None)
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 800})
        tops = page.evaluate("""() => [...document.querySelectorAll("header .wrap > *")].filter((el) => el.checkVisibility()).map((el) => {
            const box = el.getBoundingClientRect();
            return Math.round(box.top + box.height / 2);
        })""")
        assert len(tops) == (3 if width < 350 else 4) and max(tops) - min(tops) <= 1, (width, tops)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        expect(page.locator(".logo span")).to_be_visible(visible=width >= 600)
        expect(button.locator(".name")).to_be_visible(visible=width >= 420)
        expect(button.locator(".code")).to_be_visible(visible=width < 420 and bool(code))
        expect(button.locator(".globe")).to_be_visible(visible=width < 420 and not code)
        assert button.inner_text().strip() == (text if width >= 420 else code), width


@every_page
@pytest.mark.parametrize("scripts", [True, False], ids=["scripts", "no scripts"])
def test_the_other_languages_open(visit, site_url, path, scripts):
    page = visit(path, java_script_enabled=scripts, size=(280, 560))
    links = page.locator("header details a")
    assert links.count() == 3 and not links.first.is_visible()
    page.click("header summary")
    assert links.all_inner_texts() == ["Español", "Français", "Deutsch"]
    for link, lang in zip(links.all(), ("es", "fr", "de")):
        assert link.evaluate("(el) => [el.href, el.lang, el.hreflang, el.getAttribute('aria-current')]") == [
            f"{site_url}{lang}/", lang, lang, "page" if path == f"{lang}/" else None]
        box = link.bounding_box()  # whole in the window, and nothing over it
        assert box["x"] >= 0 and box["x"] + box["width"] <= 280 and box["height"] >= 44, box
        assert link.evaluate("(el) => { const b = el.getBoundingClientRect(); return [b.top + 3, b.bottom - 3].every((y) => el.contains(document.elementFromPoint(b.left + 3, y))); }")


def test_escape_and_a_touch_outside_close_the_languages(visit):
    page = visit()
    details = page.locator("header details")
    page.click("header summary")
    page.keyboard.press("Tab")
    page.keyboard.press("Escape")
    expect(details).not_to_have_attribute("open", "")
    expect(page.locator("header summary")).to_be_focused()
    page.click("header summary")
    page.click("h1")
    expect(details).not_to_have_attribute("open", "")


def test_the_languages_close_when_the_keyboard_or_the_page_leaves(visit, site_url):
    page = visit()
    details = page.locator("header details")
    page.click("header summary")
    for _ in range(3):
        page.keyboard.press("Tab")
    expect(details).to_have_attribute("open", "")  # still inside
    page.keyboard.press("Tab")
    expect(details).not_to_have_attribute("open", "")
    page.click("header summary")
    page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide'))")
    expect(details).not_to_have_attribute("open", "")
    page.click("header summary")
    page.click("header details a[hreflang=fr]")
    page.wait_for_url(f"{site_url}fr/")


@every_page
def test_the_page_names_every_language(path):
    found = re.findall(r'<link rel="alternate" hreflang="([\w-]+)" href="([^"]+)">', (SITE / PAGES[path]).read_text(encoding="utf-8"))
    assert found == [(lang, HOME if lang == "it" else f"{HOME}{lang}/") for lang in LANGS] + [("x-default", f"{HOME}en/")]
    page = (SITE / PAGES[path]).read_text(encoding="utf-8")
    lang = path.strip("/") or "it"
    for words in (f'<html lang="{lang}">', f'<link rel="canonical" href="{HOME}{path}">',
                  f'<meta property="og:url" content="{HOME}{path}">', f'<meta property="og:image" content="{HOME}img/share-{lang}.jpg">'):
        assert words in page, words


@every_page
def test_the_page_names_the_buttons_of_the_app(path):
    page, texts = (SITE / PAGES[path]).read_text(encoding="utf-8"), app_texts()[path.strip("/") or "it"]
    assert [html.unescape(tag).strip() for tag in re.findall(r"</span>([^<]+)</li>", page)] == [texts[f"tag.{cls}"] for cls in CLASSES]
    privacy = html.unescape(page[page.index('id="privacy"'):].split("</details>")[0])
    assert texts["crash.report"] in privacy and texts["feedback.give"] in privacy
    assert html.unescape(page).count(f'aria-label="{texts["moves.next"]}"') == 2


def test_the_french_page_keeps_its_punctuation_with_the_word():
    class Said(HTMLParser):
        said = []

        def handle_starttag(self, tag, attrs):
            self.said += [value for name, value in attrs if name in ("alt", "aria-label", "content", "data-moves", "data-version")]

        def handle_data(self, data):
            self.said.append(data)

    page = (SITE / PAGES["fr/"]).read_text(encoding="utf-8")
    Said().feed(re.sub(r'<span class="tag [^>]*>(?:<svg.*?</svg>|[?!]+)</span>', "", page))
    loose = [said for said in Said.said if re.search(r"(?<![\u00a0\u202f/?!])[:;!?»%](?![/!?])|«(?!\u00a0)", said)]
    assert len(Said.said) > 100 and not loose


LAW = {"": ("6.1.f", "entro un anno"), "en/": ("6(1)(f)", "within a year"), "es/": ("6.1.f", "en el plazo de un año"),
       "fr/": ("art. 6, paragraphe 1, point f", "dans un délai d’un an"),
       "de/": ("Art. 6 Abs. 1 lit. f", "innerhalb eines Jahres")}


@every_page
def test_the_privacy_part_says_what_the_gdpr_asks(visit, path):
    """Art. 13: who, how to write to them, why, on what grounds, who else, for how long, the rights and the complaint."""
    privacy = visit(path).locator("#privacy")
    article, year = LAW[path]
    for words in ("Simone Paoletti", "GitHub", "Tally", "Microsoft", article, year, "90"):
        expect(privacy).to_contain_text(words)
    for link in ("mailto:localchessreview@gmail.com", "https://tally.so/help/gdpr", "https://www.garanteprivacy.it/"):
        expect(privacy.locator(f'a[href="{link}"]')).to_have_count(1)


# path: the link of the footer, what the app adds to the form.
FEEDBACK = {"": ("Dammi un feedback", "2jLXQb", "modello del telefono"), "en/": ("Give feedback", "xV2rO9", "model of the phone"),
            "es/": ("Enviar comentarios", "9NO0ZV", "modelo del teléfono"), "fr/": ("Donner mon avis", "e5LOrk", "modèle du téléphone"),
            "de/": ("Feedback geben", "WJPbRv", "Modell des Handys")}


@every_page
def test_the_footer_asks_for_feedback_and_the_privacy_part_covers_it(visit, path):
    page = visit(path)
    name, form, added = FEEDBACK[path]
    expect(page.get_by_role("contentinfo").get_by_role("link", name=name, exact=True)).to_have_attribute("href", f"https://tally.so/r/{form}")
    [part] = [text for text in page.locator("#privacy p").all_text_contents() if re.match(f"\\W*{name}", text)]
    assert added in part


def test_every_language_has_the_same_page(visit):
    outline = "[...document.body.querySelectorAll('*')].map((el) => `${el.localName}#${el.id}.${el.getAttribute('class')}`)"
    italian, *others = (visit(path, java_script_enabled=False).evaluate(outline) for path in PAGES)
    for path, other in zip(list(PAGES)[1:], others):
        assert other == italian, path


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


@every_page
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


@pytest.mark.parametrize("language", LANGS)
def test_every_picture_of_the_screens_is_there(language):
    names = {f"{screen}-{what}" for screen in ("pc", "phone") for what in (50, 51, 52, 53, 54, "summary")} | {"phone-puzzle"}
    assert {file.name for file in (SITE / "img" / language).iterdir()} == {f"{name}{theme}.webp" for name in names for theme in ("", "-dark")}
    assert (SITE / "img" / f"share-{language}.jpg").is_file()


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
