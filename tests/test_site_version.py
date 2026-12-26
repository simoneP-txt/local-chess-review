"""version.json of the website, from what GitHub says of the releases."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/site_version.py"


def asset(name, downloads=0, size=88132096, digest="sha256:" + "a1" * 32, state="uploaded"):
    return {"name": name, "download_count": downloads, "size": size, "digest": digest, "state": state}


def latest():
    return {"tag_name": "v2.1.0", "published_at": "2027-01-10T23:30:00Z", "assets": [
        asset("chess-review-windows.exe", 30), asset("chess-review-android.apk", 5, 145752064, "sha256:" + "b2" * 32)]}


def version_json(tmp_path, release, older=()):
    (tmp_path / "latest.json").write_text(json.dumps(release), encoding="utf-8")
    (tmp_path / "all.json").write_text(json.dumps([release, *older]), encoding="utf-8")
    return subprocess.run([sys.executable, SCRIPT, "latest.json", "all.json"], cwd=tmp_path, capture_output=True, text=True)


def test_the_packages_of_the_latest_release_and_the_downloads_of_all(tmp_path):
    older = [{"assets": [asset("chess-review-windows.exe", 7), asset("chess-review-android.apk", 9)]},
             {"assets": [asset("Chess.Review_2.0.0-alpha.5_x64-setup.exe", 3), asset("chess-review-2.0.0-alpha.5.apk", 3), asset("notes.txt", 99)]},
             {"assets": []}]
    run = version_json(tmp_path, latest(), older)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {
        "version": "2.1.0", "date": "2027-01-10",
        "windows": {"size": 88132096, "sha256": "a1" * 32, "downloads": 40},
        "android": {"size": 145752064, "sha256": "b2" * 32, "downloads": 17}}


@pytest.mark.parametrize("package", [0, 1], ids=["windows", "android"])
@pytest.mark.parametrize("broken", [{"name": "chess-review-2.1.0.exe"}, {"digest": None}, {"digest": "md5:12"}, {"state": "starter"}],
                         ids=["another name", "no digest", "odd digest", "still uploading"])
def test_a_release_without_its_packages_is_not_published(tmp_path, package, broken):
    release = latest()
    name = release["assets"][package]["name"]
    release["assets"][package] |= broken
    run = version_json(tmp_path, release)
    assert run.returncode == 1 and not run.stdout
    assert name in run.stderr


@pytest.mark.parametrize("tag", ["2.1", "latest", "v2.1.0-alpha.1"])
def test_a_tag_that_is_not_a_version_is_not_published(tmp_path, tag):  # the app and the website would not understand it
    run = version_json(tmp_path, latest() | {"tag_name": tag})
    assert run.returncode == 1 and tag in run.stderr
