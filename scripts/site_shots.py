"""
Takes the pictures of the website from the pages of the app, into site/img/.

  python scripts/site_shots.py

The game is invented (scripts/site_game.pgn) and Stockfish analyzes it here: it needs engine/stockfish.exe and Cargo.
Run it again when the look of the app changes, then compare the two positions it prints with --back and --next of
site/css/site.css: they are the buttons of the app that the website makes work.
"""
import base64
import json
import subprocess
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path

from playwright.sync_api import Browser, Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests.ui import conftest as app  # noqa: E402
from tests.ui.test_moves import start_review  # noqa: E402
from tests.ui.test_review_page import open_review  # noqa: E402

GAME = ROOT / "scripts/site_game.pgn"
IMG = ROOT / "site/img"
CLASSES = {50: "best", 51: "blunder", 52: "miss", 53: "brilliant", 54: "best"}  # the plies of the website
SCREENS = {"pc": (1440, 900, 2, app.WINDOWS, 0.8), "phone": (390, 844, 3, app.ANDROID, 0.75)}
CARD = {"white": "marta_rossi", "black": "rapidito", "white_rating": 1251, "black_rating": 1240, "white_country": "IT",
        "black_country": "AR", "time_class": "blitz", "time_control": "300+3", "ended_at": 1797452100}
PUZZLE = {"id": "site", "fen": "r4r1k/6pp/7N/3Q4/8/8/6PP/6K1 b - - 0 1", "moves": ["a8b8", "d5g8", "f8g8", "h6f7"],
          "rating": 1105, "themes": ["smotheredMate"], "elo": 1240}
LANGS = ("it", "en", "es", "fr", "de")


def analysis() -> dict:
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(["cargo", "run", "--release", "--manifest-path", str(ROOT / "core/Cargo.toml"), "--bin", "analyze",
                        "--", "--pgn-dir", str(GAME.parent), "--out", out, "--engines", "4", GAME.stem], check=True)
        result = json.loads((Path(out) / f"{GAME.stem}.analysis.json").read_text(encoding="utf-8"))
    found = {ply: result["moves"][ply - 1]["classification"] for ply in CLASSES}
    if found != CLASSES:
        raise SystemExit(f"The texts of the website describe {CLASSES}, the analysis gives {found}")
    return result


def encode(page: Page, png: bytes, kind: str, quality: float = 1, width: int = 0) -> bytes:
    """The picture as another type: Chromium writes WebP, Playwright does not."""
    return base64.b64decode(page.evaluate("""async ([png, kind, quality, width]) => {
        const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
        const canvas = document.createElement("canvas");
        canvas.width = width || image.width;
        canvas.height = canvas.width * image.height / image.width;
        const pen = canvas.getContext("2d");
        pen.imageSmoothingQuality = "high";
        pen.drawImage(image, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL(kind, quality).split(",")[1];
    }""", [base64.b64encode(png).decode(), kind, quality, width]))


def shoot(browser: Browser, base_url: str, result: dict, lang: str, theme: str) -> tuple[dict[str, bytes], dict[str, list]]:
    """The pictures of one language and theme, and where the two buttons are in each one of a move, in % of the picture."""
    pictures, buttons = {}, {}
    for screen, (width, height, scale, agent, _) in SCREENS.items():
        for name in [*CLASSES, "summary", *(["puzzle"] if screen == "phone" else [])]:
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                          user_agent=agent, reduced_motion="reduce")
            page = context.new_page()
            fake = app.FakeCore()
            pgn = GAME.read_text(encoding="utf-8")
            page.expose_binding("fakeInvoke", fake.invoke)
            page.add_init_script(path=ROOT / "tests/ui/fake_core.js")
            page.add_init_script(f"localStorage.setItem('chessreview.theme', '{theme}'); localStorage.setItem('chessreview.lang', '{lang}');")
            if name == "puzzle":
                fake.answers["puzzle"] = PUZZLE
                page.add_init_script("sessionStorage.review = '{\"puzzles\": true}';")
                page.goto(f"{base_url}/review.html")
                page.wait_for_function("() => puzzleStep === 1")
            elif name == "summary":
                fake.answers["saved_review"] = {"depth": 15, "analysis": result}
                open_review(page, base_url, fake, pgn, depth=None, **CARD)
                page.wait_for_selector("#summary-screen")
            else:
                start_review(page, base_url, fake, pgn, name, result, **CARD)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            pictures[f"{screen}-{name}"] = page.screenshot()
            if name in CLASSES:
                boxes = [page.locator(f"#btn-{side}").bounding_box() for side in ("prev", "next")]
                buttons[f"{screen}-{name}"] = [[round(100 * box[key] / size, 1) for key, size in
                                                (("x", width), ("y", height), ("width", width), ("height", height))] for box in boxes]
            context.close()
    return pictures, buttons


def share(browser: Browser, base_url: str, lang: str, phone: bytes) -> bytes:
    """What a chat shows for a link to the website. WhatsApp may cut it to its middle square: the phone is there, whole."""
    icon = base64.b64encode((ROOT / "app/src-tauri/icons/icon.png").read_bytes()).decode()
    page = browser.new_page(viewport={"width": 1200, "height": 630})
    page.goto(f"{base_url}/licenses.txt")  # the origin of the fonts and of the scripts
    page.evaluate("(lang) => localStorage.setItem('chessreview.lang', lang)", lang)
    texts = "".join(f'<script src="js/lang/{code}.js"></script>' for code in LANGS)
    page.set_content(f"""<link rel="stylesheet" href="css/app.css"><script src="js/theme.js"></script><script src="js/i18n.js"></script>{texts}<script src="js/icons.js"></script><style>
        body {{ display: grid; grid-template-columns: 1fr 385px 1fr; align-items: center; height: 630px; overflow: hidden; }}
        #name {{ padding-left: 36px; }} h1 {{ margin-top: 16px; font: 500 74px/1 Fraunces; letter-spacing: -.02em; color: var(--title); }}
        #phone {{ align-self: start; height: 630px; margin-top: 11px; overflow: hidden; border: 11px solid var(--line); border-radius: 45px 45px 0 0; }}
        #phone img {{ width: 100%; margin-top: -52px; }}  /* without the bar of the app */
        #tags {{ display: grid; gap: 32px; padding-left: 143px; }} #tags p {{ display: flex; align-items: center; gap: 16px; font-size: 30px; font-weight: 600; }}
        </style><div id="name"><img width="96" src="data:image/png;base64,{icon}"><h1>Chess<br>Review</h1></div>
        <div id="phone"><img src="data:image/png;base64,{base64.b64encode(phone).decode()}"></div><div id="tags"></div>""")
    page.evaluate("""() => { document.getElementById("tags").innerHTML = ["brilliant", "best", "blunder"]
        .map((cls) => `<p>${tagHtml(cls, 58)}${tagLabel(cls)}</p>`).join(""); }""")
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")
    shot = page.screenshot(type="jpeg", quality=85)
    page.close()
    return shot


def main() -> None:
    result = analysis()
    server = app.PageServer(("127.0.0.1", 0), partial(app.PageHandler, directory=app.UI))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        converter = browser.new_page()
        seen: dict[str, list] = {}
        for lang in LANGS:
            (IMG / lang).mkdir(parents=True, exist_ok=True)
            for theme, ending in (("light", ""), ("dark", "-dark")):
                pictures, buttons = shoot(browser, base_url, result, lang, theme)
                for name, png in pictures.items():
                    quality = SCREENS[name.split("-")[0]][-1]
                    (IMG / lang / f"{name}{ending}.webp").write_bytes(encode(converter, png, "image/webp", quality))
                for name, boxes in buttons.items():
                    first = seen.setdefault(name.split("-")[0], boxes)
                    if any(abs(a - b) > 1 for x, y in zip(first, boxes) for a, b in zip(x, y)):
                        raise SystemExit(f"{lang} {name}{ending}: the buttons are at {boxes}, elsewhere at {first}")
                if theme == "light":
                    (IMG / f"share-{lang}.jpg").write_bytes(share(browser, base_url, lang, pictures["phone-51"]))
        icon = (ROOT / "app/src-tauri/icons/icon.png").read_bytes()
        (IMG / "icon.png").write_bytes(encode(converter, icon, "image/png", width=192))
        browser.close()
    server.shutdown()
    for screen, boxes in seen.items():
        print(screen, "back and next, in % (left top width height):", *boxes)


if __name__ == "__main__":
    main()
