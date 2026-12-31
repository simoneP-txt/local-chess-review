"""
Writes app/ui/licenses.txt, the text behind "Credits and licenses" in the app: app/notices.txt, the
two GNU licenses and the licenses of the Rust crates in the Windows and Android packages and in the web-app.

  python scripts/licenses.py

Run it after a change to app/notices.txt or to the Cargo.lock of app/src-tauri/ or web/. It needs Cargo.
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {"app/src-tauri": ("x86_64-pc-windows-msvc", "aarch64-linux-android"), "web": ("wasm32-unknown-unknown",)}
OURS = {"chess-review", "review-core", "review-web"}
LICENSE_FILE = re.compile(r"(licen[cs]e|copying|copyright|notice|unlicen[cs]e)", re.I)


def cargo(folder: str, *args: str) -> str:
    manifest = ["--manifest-path", str(ROOT / folder / "Cargo.toml"), "--locked"]
    return subprocess.run(["cargo", *args, *manifest], check=True, capture_output=True, encoding="utf-8").stdout


def crates() -> list[dict]:
    """The packages that end up in the app, on any system."""
    packages, used = {}, set()
    for folder, targets in TARGETS.items():
        packages |= {(p["name"], p["version"]): p for p in json.loads(cargo(folder, "metadata", "--format-version", "1"))["packages"]}
        for target in targets:
            tree = cargo(folder, "tree", "--target", target, "-e", "normal", "--prefix", "none", "-f", "{p}")
            used |= {(name, version[1:]) for name, version in (line.split()[:2] for line in tree.splitlines() if line)}
    return [packages[key] for key in sorted(used) if key[0] not in OURS]


def main() -> None:
    found = crates()
    texts: dict[str, tuple[str, list[str]]] = {}  # the same words count as one text
    for crate in found:
        folder = Path(crate["manifest_path"]).parent
        for path in sorted(p for p in folder.iterdir() if p.is_file() and LICENSE_FILE.match(p.name)):
            text = path.read_text(encoding="utf-8", errors="replace").strip()
            names = texts.setdefault(" ".join(text.split()), (text, []))[1]
            if crate["name"] not in names:
                names.append(crate["name"])
    listed = "\n".join(f"  {c['name']} {c['version']}, {c['license']}" for c in found)
    (ROOT / "app/ui/licenses.txt").write_text("\n\n\n".join([
        (ROOT / "app/notices.txt").read_text(encoding="utf-8").strip(),
        "===== PART 2: GNU GENERAL PUBLIC LICENSE =====",
        (ROOT / "LICENSE").read_text(encoding="utf-8").strip(),
        "===== PART 3: GNU AFFERO GENERAL PUBLIC LICENSE =====",
        (ROOT / "core/LICENSE-AGPL.txt").read_text(encoding="utf-8").strip(),
        "===== PART 4: RUST LIBRARIES =====",
        f"The source of each one is at https://crates.io/crates/<name>/<version>\n\n{listed}",
        *(f"--- {', '.join(names)} ---\n\n{text}" for text, names in texts.values()),
    ]) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(found)} crates, {len(texts)} texts")


if __name__ == "__main__":
    main()
