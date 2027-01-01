"""scripts/web_app.py and web/ without a build: the files of the puzzles, and the values written in two places."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts import web_app

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def rows(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT * FROM puzzles").fetchall()


def test_the_puzzles_are_all_in_small_files(tmp_path):
    web_app.puzzles(tmp_path / "puzzles")
    files = sorted((tmp_path / "puzzles").iterdir(), key=lambda path: int(path.stem))
    assert [path.name for path in files] == [f"{band}.db" for band in range(400, 2800, 100)]
    found = []
    for path in files:
        assert path.stat().st_size < 1_000_000, path.name
        part = rows(path)
        last = 2800 if path.stem == "2700" else int(path.stem) + 99
        assert part and all(int(path.stem) <= row[3] <= last for row in part), path.name
        found += part
    assert sorted(found) == sorted(rows(ROOT / "engine/puzzles.db"))


def test_the_values_written_in_two_places_are_the_same():
    engines, uci = read("web/js/engines.js"), read("core/src/uci.rs")
    hash_mb = re.search(r"HASH_MB = (\d+);", engines)[1]
    assert f'"Stockfish 19 Lite hash {hash_mb}"' in uci and re.search(rf'cfg!\(target_arch = "wasm32"\) {{\s+{hash_mb}\s', uci)
    # the forms for the feedback
    forms = re.search(r"const FEEDBACK: Forms = &\[(.+?)\];", read("app/src-tauri/src/crash.rs"), re.S)[1]
    rust = dict(re.findall(r'\(\s*"(\w+)",\s*"(.+?)",?\s*\)', forms))
    js = dict(re.findall(r'(\w+): "(.+?)"', re.search(r"const FORMS = \{(.+?)\};", read("web/js/web.js"), re.S)[1]))
    assert rust == js and "en" in rust
    # the program of wasm-bindgen reads only what its own version of the library wrote
    assert f'name = "wasm-bindgen"\nversion = "{web_app.BINDGEN}"' in read("web/Cargo.lock").replace("\r\n", "\n")
