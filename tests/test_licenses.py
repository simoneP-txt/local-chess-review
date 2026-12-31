"""app/ui/licenses.txt, the text behind "Credits and licenses", is up to date (scripts/licenses.py writes it)."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOWN = (ROOT / "app/ui/licenses.txt").read_text(encoding="utf-8")


def test_the_credits_and_the_two_gnu_licenses_are_whole():
    for name in ("app/notices.txt", "LICENSE", "core/LICENSE-AGPL.txt"):
        assert (ROOT / name).read_text(encoding="utf-8").strip() in SHOWN, name


def test_the_rust_crates_have_the_versions_of_the_lock_files():
    # a crate added since then goes unseen: only scripts/licenses.py asks Cargo what the app contains
    locks = [tomllib.loads((ROOT / folder / "Cargo.lock").read_text(encoding="utf-8")) for folder in ("app/src-tauri", "web")]
    locked = {(package["name"], package["version"]) for lock in locks for package in lock["package"]}
    crates = SHOWN.partition("https://crates.io/crates/<name>/<version>")[2].partition("---")[0]
    shown = set(re.findall(r"^  (\S+) (\S+), ", crates, re.M))
    assert len(shown) > 200
    assert shown <= locked, "run scripts/licenses.py"
