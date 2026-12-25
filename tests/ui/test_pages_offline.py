"""The pages of app/ui/ open with nothing but their own files."""
import hashlib
import re
from xml.etree import ElementTree

from tests.ui.conftest import AVATARS, HOLD, UI, PageServer

PUZZLE = {"id": "t1", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
          "moves": ["e2e4", "e7e5", "g1f3", "b8c6"], "rating": 1500, "themes": ["opening"], "elo": 1200}


def open_review(page, base_url, fake):
    """The waiting screen, its analysis never done."""
    page.add_init_script("""sessionStorage.review = '{"id": 1, "account": "alpha", "depth": 15}';""")
    fake.answers.update(game={"white": "alpha", "black": "beta", "user_color": "white", "ended_at": 0},
                        analyze=HOLD, game_details=[], puzzle=PUZZLE, settings={"explore_depth": 15})
    page.goto(f"{base_url}/review.html")


def test_pages_load_offline(page, base_url, fake):
    missing = []  # a file a page asks for and the package does not have
    page.on("response", lambda response: response.status >= 400 and missing.append(response.url))
    page.goto(f"{base_url}/index.html")
    assert page.title() == "Chess Review"
    assert page.inner_text("#bar-title") == "Chess Review"
    page.wait_for_function("() => document.fonts.check('16px Fraunces') && document.fonts.check('16px \"Instrument Sans\"')")

    open_review(page, base_url, fake)
    assert page.title() == "Chess Review"
    page.wait_for_function("() => document.querySelectorAll('#puzzle-board cg-board piece').length === 32")
    page.wait_for_load_state("networkidle")
    asked = page.evaluate("performance.getEntriesByType('resource').map((file) => file.name.split('/').pop())")
    assert {f"{color}{piece}.svg" for color in "wb" for piece in "KQRBNP"} <= set(asked)
    assert not missing


def test_broken_avatars_leave_the_initial(page, base_url, fake):
    open_review(page, base_url, fake)
    page.evaluate("""url => {
        meta = { white: "alpha", white_avatar: url };
        document.getElementById("waiting").innerHTML = playerCardHtml("white");
    }""", f"{AVATARS}a.png")
    page.wait_for_selector("#waiting span.avatar")
    assert page.locator("#waiting img.avatar").count() == 0
    assert page.inner_text("#waiting .avatar") == "A"


def test_vendor_files_match_their_hashes():
    vendor = UI / "vendor"
    listed = dict(re.findall(r"^\| `([^`]+)` .*\| `([0-9a-f]{64})` \|$",
                             (vendor / "VENDOR.md").read_text(encoding="utf-8"), re.M))
    found = {path.relative_to(vendor).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in vendor.rglob("*") if path.is_file() and path.name != "VENDOR.md"}
    assert len(found) == 8
    assert listed == found


def test_the_pieces_are_plain_drawings():
    pieces = sorted((UI / "img" / "pieces").glob("*"))
    assert [path.name for path in pieces] == sorted(f"{color}{piece}.svg" for color in "wb" for piece in "KQRBNP")
    for path in pieces:
        root = ElementTree.parse(path).getroot()
        assert root.tag == "{http://www.w3.org/2000/svg}svg" and root.get("viewBox") == "0 0 45 45", path.name
        for element in root.iter():
            assert element.tag.rsplit("}", 1)[1] != "script", path.name
            assert element.tag.rsplit("}", 1)[1] != "style" and "style" not in element.attrib, path.name
            assert not any(name.endswith("href") for name in element.attrib), path.name


def test_no_remote_url_in_the_pages():
    urls = {(path.name, url) for path in UI.rglob("*")
            if path.suffix in {".html", ".js", ".css"} and "vendor" not in path.parts
            for url in re.findall(r"""(?:https?:)?//[\w.-]+\.[a-z]{2,}[^\s"'<>)]*""", path.read_text(encoding="utf-8"))}
    assert {url for _, url in urls} <= {"http://www.w3.org/2000/svg"}, urls


def test_the_server_is_silent_about_aborted_downloads_only(base_url, capfd):
    server = PageServer(("127.0.0.1", 0), None)
    for error in (ConnectionAbortedError("left early"), ValueError("a real one")):
        try:
            raise error
        except Exception:
            server.handle_error(None, "somebody")
    server.server_close()
    printed = capfd.readouterr().err
    assert "a real one" in printed and "left early" not in printed
