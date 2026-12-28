"""
The Android package: GitHub builds it without the key of the app, and the key signs it on the PC of the developer.

  python scripts/apk.py check chess-review-android-github.zip chess-review-android.apk
  python scripts/apk.py sign chess-review-android-github.zip chess-review-android.apk

`check` says if the second package is the first one with another signature: whoever downloads the app can run it, with
Python alone. `sign` writes the second one and checks it. It needs app/src-tauri/gen/android/keystore.properties (see
"Build" in DEVELOPMENT.md), ANDROID_HOME and JAVA_HOME.
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

KEYSTORE = Path(__file__).resolve().parent.parent / "app/src-tauri/gen/android/keystore.properties"


def read_apk(path: Path) -> bytes:
    """The APK, taken out of the zip of GitHub if it is in one."""
    if path.suffix != ".zip":
        return path.read_bytes()
    with zipfile.ZipFile(path) as z:
        name, = z.namelist()
        return z.read(name)


def without_signature(apk: bytes) -> tuple[bytes, bytes]:
    """The files of an APK and their directory. The signature is a block between the two, after zeros that align it."""
    end = apk.rindex(b"PK\x05\x06")
    directory = struct.unpack("<I", apk[end + 16:end + 20])[0]
    block = directory
    if apk[directory - 16:directory] == b"APK Sig Block 42":
        block -= struct.unpack("<Q", apk[directory - 24:directory - 16])[0] + 8
    return apk[:block].rstrip(b"\0"), apk[directory:end + 16] + apk[end + 20:]


def same_but_signature(built: Path, published: Path) -> bool:
    return without_signature(read_apk(built)) == without_signature(read_apk(published))


def sign(built: Path, published: Path) -> None:
    key = dict(line.split("=", 1) for line in KEYSTORE.read_text(encoding="utf-8").splitlines() if "=" in line)
    key = {name.strip(): value.strip() for name, value in key.items()}
    tools = max((Path(os.environ["ANDROID_HOME"]) / "build-tools").glob("*/lib/apksigner.jar"),
                key=lambda jar: [int(n) for n in jar.parts[-3].split(".") if n.isdigit()])
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "built.apk"
        source.write_bytes(read_apk(built))
        # the passwords go through the environment: a command line can be seen by other programs
        subprocess.run([Path(os.environ["JAVA_HOME"]) / "bin/java", "-jar", tools, "sign", "--ks", KEYSTORE.parent / key["storeFile"],
                        "--ks-pass", "env:STORE_PASSWORD", "--ks-key-alias", key["keyAlias"], "--key-pass", "env:KEY_PASSWORD",
                        "--v1-signing-enabled", "false", "--v4-signing-enabled", "false", "--alignment-preserved", "true",
                        "--out", published, source],
                       env={**os.environ, "STORE_PASSWORD": key["storePassword"], "KEY_PASSWORD": key["keyPassword"]}, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    parser.add_argument("command", choices=["check", "sign"])
    parser.add_argument("built", type=Path, help="the package built by GitHub, or its zip")
    parser.add_argument("published", type=Path, help="the package with the signature of the app")
    args = parser.parse_args()
    if args.command == "sign":
        sign(args.built, args.published)
    if not same_but_signature(args.built, args.published):
        print("DIFFERENT: something else than the signature has changed")
        return 1
    print("Equal: only the signature changes. Whose it is, apksigner says: \"Check a package\" in DEVELOPMENT.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
