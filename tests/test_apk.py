"""scripts/apk.py on small invented APKs: zips with the block of a signature between the files and the directory."""
import io
import struct
import zipfile

import pytest

from scripts import apk


def make(files, signature=None, padding=0):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name), data)
    plain = buf.getvalue()
    if signature is None:
        return plain
    end = plain.rindex(b"PK\x05\x06")
    start = struct.unpack("<I", plain[end + 16:end + 20])[0]
    size = struct.pack("<Q", len(signature) + 24)
    block = bytes(padding) + size + signature + size + b"APK Sig Block 42"
    return plain[:start] + block + plain[start:end + 16] + struct.pack("<I", start + len(block)) + plain[end + 20:]


FILES = {"classes.dex": b"code", "lib/arm64-v8a/lib.so": b"engine\0\0"}


def write(folder, **apks):
    for name, data in apks.items():
        (folder / f"{name}.apk").write_bytes(data)
    return [folder / f"{name}.apk" for name in apks]


@pytest.mark.parametrize("ours, theirs", [((None, 0), (b"one", 0)), ((b"debug key", 0), (b"a much longer signature", 3000))])
def test_only_the_signature_may_change(tmp_path, ours, theirs):
    built, published = write(tmp_path, built=make(FILES, *ours), published=make(FILES, *theirs))
    assert apk.same_but_signature(built, published)


@pytest.mark.parametrize("files", [{**FILES, "classes.dex": b"c0de"}, {**FILES, "extra": b"x"}, {"classes.dex": b"code"},
                                   dict(reversed(FILES.items()))])
def test_any_other_change_is_found(tmp_path, files):
    built, published = write(tmp_path, built=make(FILES, b"debug"), published=make(files, b"release"))
    assert not apk.same_but_signature(built, published)


def test_the_apk_of_github_may_be_in_its_zip(tmp_path):
    published, = write(tmp_path, published=make(FILES, b"release"))
    with zipfile.ZipFile(tmp_path / "github.zip", "w") as z:
        z.writestr("chess-review-android.apk", make(FILES, b"debug"))
    assert apk.same_but_signature(tmp_path / "github.zip", published)
