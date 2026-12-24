"""The pages of app/ui/ open with nothing but their own files."""
import hashlib
import re

from tests.ui.conftest import AVATARS, HOLD, UI

PUZZLE = {"id": "t1", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
          "moves": ["e2e4", "e7e5", "g1f3", "b8c6"], "rating": 1500, "themes": ["opening"]}


def open_review(page, base_url, fake):
    """The loading screen, its analysis never done."""
    page.add_init_script("""sessionStorage.review = '{"id": 1, "account": "alpha", "depth": 15}';""")
    fake.answers.update(game={"white": "alpha", "black": "beta", "user_color": "white", "ended_at": 0},
                        analyze=HOLD, puzzle=PUZZLE, settings={"explore_depth": 15})
    page.goto(f"{base_url}/review.html")


def test_pages_load_offline(page, base_url, fake):
    page.goto(f"{base_url}/index.html")
    assert page.title() == "Chess Review"
    assert page.inner_text(".navbar-brand") == "Chess Review"
    assert page.evaluate("getComputedStyle(document.querySelector('.navbar')).display") == "flex"  # Bootstrap

    open_review(page, base_url, fake)
    assert page.title() == "Chess Review"
    page.wait_for_function("""() => {
        const pieces = [...document.querySelectorAll("#puzzle-board img")];
        return pieces.length === 32 && pieces.every((img) => img.naturalWidth > 0);
    }""")
    assert page.evaluate("typeof Chart") == "function"


def test_broken_avatars_leave_the_initial(page, base_url, fake):
    page.goto(f"{base_url}/index.html")
    page.evaluate("url => { wrapper.innerHTML = playerBlock('alpha', 'IT', 1500, url); }", f"{AVATARS}a.png")
    page.wait_for_selector("#games-wrapper span.card-avatar-fallback")
    assert page.inner_text(".card-avatar").upper() == "A"
    assert page.locator("img.card-avatar").count() == 0

    open_review(page, base_url, fake)
    page.evaluate("""url => {
        meta = { white: "alpha", white_avatar: url };
        document.getElementById("loading").innerHTML = playerCardHtml("white");
    }""", f"{AVATARS}a.png")
    page.wait_for_selector(".player-avatar.no-image")
    assert page.locator(".player-avatar img").count() == 0
    assert page.inner_text(".player-avatar .fallback") == "A"


def test_vendor_files_match_their_hashes():
    vendor = UI / "vendor"
    listed = dict(re.findall(r"^\| `([^`]+)` .*\| `([0-9a-f]{64})` \|$",
                             (vendor / "VENDOR.md").read_text(encoding="utf-8"), re.M))
    found = {path.relative_to(vendor).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in vendor.rglob("*") if path.is_file() and path.name != "VENDOR.md"}
    assert len(found) == 18
    assert listed == found


def test_no_remote_url_in_the_pages():
    urls = {(path.name, url) for path in UI.rglob("*")
            if path.suffix in {".html", ".js", ".css"} and "vendor" not in path.parts
            for url in re.findall(r"""(?:https?:)?//[\w.-]+\.[a-z]{2,}[^\s"'<>)]*""", path.read_text(encoding="utf-8"))}
    assert {url for _, url in urls} <= {"http://www.w3.org/2000/svg"}, urls


def test_five_taps_on_the_brand_open_the_probe(page, base_url, fake):  # goes away with the probe, in task 11
    fake.answers["probe"] = {"process": 7, "https": "ok: 200", "file": "ok", "puzzles": "ok"}
    page.goto(f"{base_url}/index.html")
    page.click(".navbar-brand", click_count=4)
    assert page.locator("#probe").count() == 0
    page.click(".navbar-brand")
    page.wait_for_selector("#probe >> text=ok: 200")
    page.evaluate("fakeBackButton()")
    page.wait_for_selector("#probe >> text=received 1")
    page.click("#probe button")
    page.wait_for_url("**/review.html?probe")
    page.wait_for_selector("#probe >> text=kept from /index.html")
    assert "violations\nnone" in page.inner_text("#probe").replace("\t", "\n")
