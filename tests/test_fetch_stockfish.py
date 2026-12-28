import hashlib
import io
import tarfile
import zipfile

import pytest

from scripts import fetch_stockfish as fs

SHM = "#include <memory>\nnamespace x {\n#else\n\n// dummy\n#endif\n}\n"
NET = b"net bytes"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_tar(shm=SHM, extra=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in [("Stockfish-sf_19/src/shm.h", shm.encode()),
                           ("Stockfish-sf_19/src/main.cpp", b"int main(){}"), *extra]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture
def fake(monkeypatch):
    """Constants that match a tiny archive and net, and a download that serves them."""
    archive = make_tar()
    monkeypatch.setattr(fs, "ARCHIVE_SHA256", sha(archive))
    monkeypatch.setattr(fs, "NET_SHA256", sha(NET))
    monkeypatch.setattr(fs, "NET_NAME", "net.nnue")
    patched = SHM.replace("#else\n", "#elif defined(SF_SHARED_NETWORK)\nPATCH\n#else\n")
    monkeypatch.setattr(fs, "SHM_EDITS", [("#else\n", "#elif defined(SF_SHARED_NETWORK)\nPATCH\n#else\n")])
    monkeypatch.setattr(fs, "SHM_SHA256_BEFORE", sha(SHM.encode()))
    monkeypatch.setattr(fs, "SHM_SHA256_AFTER", sha(patched.encode()))
    calls = []

    def download(url, dest):
        calls.append(url)
        dest.write_bytes(archive if url == fs.ARCHIVE_URL else NET)

    return calls, download, patched


def test_fetch_builds_the_tree(tmp_path, fake):
    calls, download, patched = fake
    tree = fs.fetch(tmp_path, download)
    assert tree == tmp_path / "Stockfish"
    assert (tree / "src" / "main.cpp").read_bytes() == b"int main(){}"
    assert (tree / "src" / "net.nnue").read_bytes() == NET
    assert (tree / "src" / "shm.h").read_text() == patched
    assert len(calls) == 2
    assert not list(tmp_path.glob("*.part")) and not (tmp_path / "Stockfish.tmp").exists()


def test_fetch_reuses_downloaded_files(tmp_path, fake):
    calls, download, _ = fake
    fs.fetch(tmp_path, download)
    fs.fetch(tmp_path, download)  # rebuilds the tree from the files it already holds
    assert len(calls) == 2


def test_wrong_hash_is_refused_and_leaves_nothing(tmp_path, fake):
    _, _, _ = fake

    def bad(url, dest):
        dest.write_bytes(b"something else")

    with pytest.raises(ValueError, match="SHA-256"):
        fs.fetch(tmp_path, bad)
    assert list(tmp_path.iterdir()) == []


def test_cached_file_with_wrong_hash_is_downloaded_again(tmp_path, fake):
    calls, download, _ = fake
    (tmp_path / fs.ARCHIVE_FILE).write_bytes(b"truncated")
    fs.fetch(tmp_path, download)
    assert fs.ARCHIVE_URL in calls


def test_patch_anchor_must_match_once(tmp_path, fake, monkeypatch):
    _, download, _ = fake
    monkeypatch.setattr(fs, "SHM_EDITS", [("#nothing\n", "x")])
    with pytest.raises(ValueError, match="exactly once"):
        fs.fetch(tmp_path, download)
    assert not (tmp_path / "Stockfish").exists()


def test_patch_checks_the_file_before_and_after(tmp_path, fake, monkeypatch):
    _, download, _ = fake
    monkeypatch.setattr(fs, "SHM_SHA256_AFTER", "0" * 64)
    with pytest.raises(ValueError, match="after the patch"):
        fs.fetch(tmp_path, download)
    assert not (tmp_path / "Stockfish").exists()


def test_failed_run_keeps_the_old_tree(tmp_path, fake, monkeypatch):
    _, download, _ = fake
    fs.fetch(tmp_path, download)
    marker = tmp_path / "Stockfish" / "marker"
    marker.write_text("old")
    monkeypatch.setattr(fs, "SHM_EDITS", [("#nothing\n", "x")])
    with pytest.raises(ValueError):
        fs.fetch(tmp_path, download)
    assert marker.read_text() == "old"


def test_archive_member_outside_the_tree_is_refused(tmp_path, fake, monkeypatch):
    _, download, _ = fake
    evil = make_tar(extra=[("Stockfish-sf_19/../../evil", b"x")])
    monkeypatch.setattr(fs, "ARCHIVE_SHA256", sha(evil))
    with pytest.raises(Exception):
        fs.fetch(tmp_path, lambda url, dest: dest.write_bytes(evil if url == fs.ARCHIVE_URL else NET))
    assert not (tmp_path.parent / "evil").exists()


def test_fetch_exe_takes_the_program_out_of_the_official_zip(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("stockfish/README.md", "readme")
        z.writestr(fs.EXE_MEMBER, b"program")
    monkeypatch.setattr(fs, "EXE_ZIP_SHA256", sha(buf.getvalue()))
    vendor, engine = tmp_path / "vendor", tmp_path / "engine"
    assert fs.fetch_exe(vendor, engine, lambda url, dest: dest.write_bytes(buf.getvalue())) == engine / "stockfish.exe"
    assert (engine / "stockfish.exe").read_bytes() == b"program"
    monkeypatch.setattr(fs, "EXE_ZIP_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="SHA-256"):
        fs.fetch_exe(vendor, engine, lambda url, dest: dest.write_bytes(b"something else"))
    assert (engine / "stockfish.exe").read_bytes() == b"program"
