"""
Builds the web-app, the app in a browser, for the website: the pages of app/ui, the core in WebAssembly (web/) and
Stockfish with its small network.

  python scripts/web_app.py [--out site/app]

It needs Cargo with the target of the browser (rustup target add wasm32-unknown-unknown) and clang: the one of the
Android NDK on Windows, where NDK_HOME says, else the one of the system. The other two tools come from the network
once, into web/vendor/, and are refused if their SHA-256 is not the one below.
"""
import argparse
import base64
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_stockfish import download_file, get_file  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "web" / "vendor"
TARGET = "wasm32-unknown-unknown"

BINDGEN = "0.2.131"  # the version of wasm-bindgen in web/Cargo.toml
BINDGEN_URL = f"https://github.com/wasm-bindgen/wasm-bindgen/releases/download/{BINDGEN}/"
BINDGEN_BUILDS = {
    "win32": (f"wasm-bindgen-{BINDGEN}-x86_64-pc-windows-msvc",
              "35616827d8492f35aaca103a83ef0fe8a8f6b09b0f3996b892a79b80e5aebae2"),
    "linux": (f"wasm-bindgen-{BINDGEN}-x86_64-unknown-linux-musl",
              "98086fb6ceb07d67906c476c7d1ea86fa1a0c6b8ccf5d1023acdaf7088fec862"),
}
ENGINE_FILE = "stockfish-19.0.2.tgz"
ENGINE_URL = f"https://registry.npmjs.org/stockfish/-/{ENGINE_FILE}"
ENGINE_SHA256 = "0b56a53aac1f99c7581b04de1b0f9a0a34de4a85193691b1dce613aa43938cbe"
ENGINE = ("stockfish-19-lite-single.js", "stockfish-19-lite-single.wasm")

# As the app's (tauri.conf.json), and the core in WebAssembly. The workers ask the game sites: a page asks nobody.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
       "connect-src 'self'; form-action 'none'; base-uri 'none'")
HEAD = f'''  <meta http-equiv="Content-Security-Policy" content="{CSP}" />
  <meta name="robots" content="noindex" />
  <meta name="theme-color" content="#0F4C57" />
  <link rel="icon" href="icons/icon-180.png" />
  <link rel="apple-touch-icon" href="icons/icon-180.png" />
  <link rel="manifest" href="manifest.webmanifest" />
  <link rel="stylesheet" href="web.css" />
  <meta name="version" content="{{version}}" />
  <script src="web/first.js"></script>
  <script type="module" src="web/web.js"></script>
'''


def bindgen(vendor: Path = VENDOR) -> Path:
    name, digest = BINDGEN_BUILDS[sys.platform]
    archive = get_file(vendor, f"{name}.tar.gz", f"{BINDGEN_URL}{name}.tar.gz", digest, download_file)
    program = f"{name}/wasm-bindgen" + (".exe" if sys.platform == "win32" else "")
    with tarfile.open(archive) as tar:
        tar.extract(program, vendor, filter="data")
    return vendor / program


def engine(out: Path, vendor: Path = VENDOR) -> None:
    archive = get_file(vendor, ENGINE_FILE, ENGINE_URL, ENGINE_SHA256, download_file)
    with tarfile.open(archive) as tar:
        for name in ENGINE:
            (out / name).write_bytes(tar.extractfile(f"package/bin/{name}").read())


def compilers() -> dict[str, str]:
    """clang and llvm-ar for the C code of SQLite, unless the environment names them already."""
    ndk = Path(os.environ.get("NDK_HOME", "")) / "toolchains/llvm/prebuilt/windows-x86_64/bin"
    if sys.platform == "win32":
        clang, ar = ndk / "clang.exe", ndk / "llvm-ar.exe"
    else:
        clang, ar = "clang", shutil.which("llvm-ar") or max(Path("/usr/bin").glob("llvm-ar-*"), default="llvm-ar")
    return {f"CC_{TARGET.replace('-', '_')}": str(clang), f"AR_{TARGET.replace('-', '_')}": str(ar), **os.environ}


def core(out: Path) -> None:
    subprocess.run(["cargo", "build", "--release", "--locked", "--target", TARGET, "--manifest-path",
                    str(ROOT / "web/Cargo.toml")], check=True, env=compilers(), cwd=ROOT)
    built = ROOT / "web/target" / TARGET / "release/review_web.wasm"
    subprocess.run([str(bindgen()), "--target", "web", "--no-typescript", "--out-dir", str(out), str(built)], check=True)


def pages(out: Path) -> None:
    shutil.copytree(ROOT / "app/ui", out)
    app = json.loads((ROOT / "app/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    head = HEAD.format(version=f"{app['version']}+web")
    for name in ("index.html", "review.html"):
        page = out / name
        text = page.read_text(encoding="utf-8")
        first = '  <script src="js/theme.js"></script>\n'
        if text.count(first) != 1:
            raise ValueError(f"{name}: no place for the scripts of the web-app")
        page.write_text(text.replace(first, head + first), encoding="utf-8", newline="\n")
    shutil.copytree(ROOT / "web/js", out / "web")
    shutil.copytree(ROOT / "web/static", out, dirs_exist_ok=True)


def puzzles(out: Path, source: Path = ROOT / "engine/puzzles.db") -> None:
    """engine/puzzles.db in files of 100 points each, that core.js takes one at a time: puzzles::band says which one."""
    out.mkdir()
    with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as whole:
        table = whole.execute("SELECT sql FROM sqlite_master WHERE name = 'puzzles'").fetchone()[0]
        for band in range(400, 2800, 100):
            last = band + 99 if band < 2700 else 2800  # the 2800s are few
            rows = whole.execute("SELECT * FROM puzzles WHERE rating BETWEEN ? AND ? ORDER BY id", (band, last))
            with closing(sqlite3.connect(out / f"{band}.db")) as part, part:
                part.execute(table)
                part.executemany("INSERT INTO puzzles VALUES (?, ?, ?, ?, ?)", rows)


def service_worker(out: Path) -> None:
    """Writes in sw.js which files to keep: all but itself and the puzzles, that come when they serve."""
    def digest(path: Path) -> str:
        return "sha256-" + base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode()

    names = sorted(path.relative_to(out).as_posix() for path in out.rglob("*") if path.is_file())
    files = json.dumps({name: digest(out / name) for name in names if name != "sw.js" and not name.startswith("puzzles/")})
    version = hashlib.sha256(files.encode()).hexdigest()[:12]
    text = (ROOT / "web/static/sw.js").read_text(encoding="utf-8")
    for old, new in (("const FILES = {};", f"const FILES = {files};"), ('const VERSION = "";', f'const VERSION = "{version}";')):
        if text.count(old) != 1:
            raise ValueError(f"sw.js: no place for {old}")
        text = text.replace(old, new)
    (out / "sw.js").write_text(text, encoding="utf-8", newline="\n")


def build(out: Path) -> None:
    """Next to `out`, then in its place: a build that fails leaves the old one."""
    VENDOR.mkdir(exist_ok=True)
    new = out.with_name(out.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    pages(new)
    core(new / "web")
    engine(new / "web")
    puzzles(new / "puzzles")
    service_worker(new)
    shutil.rmtree(out, ignore_errors=True)
    new.replace(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=ROOT / "site/app")
    out = parser.parse_args().out.resolve()
    build(out)
    files = [path for path in out.rglob("*") if path.is_file()]
    print(f"Ready: {out}, {len(files)} files, {sum(path.stat().st_size for path in files) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
