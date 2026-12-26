"""
Prints version.json of the website: the latest version of the app, its two packages and how many times they were downloaded.
.github/workflows/site.yml runs it when it publishes the website; the website and the app read the file.

  python scripts/site_version.py latest.json all.json

latest.json is GitHub's answer for releases/latest, all.json the one for releases. It stops if a package is missing: the
buttons of the website lead to these two names.
"""
import json
import re
import sys
from pathlib import Path

PACKAGES = {"windows": "chess-review-windows.exe", "android": "chess-review-android.apk"}


def version_info(latest: dict, releases: list[dict]) -> dict:
    if not re.fullmatch(r"v\d+\.\d+\.\d+", latest["tag_name"]):
        raise SystemExit(f"The latest release is {latest['tag_name']}, not a version like v2.0.0")
    info = {"version": latest["tag_name"][1:], "date": latest["published_at"][:10]}
    for system, name in PACKAGES.items():
        asset = next((a for a in latest["assets"] if a["name"] == name and a["state"] == "uploaded"), None)
        digest = re.fullmatch(r"sha256:([0-9a-f]{64})", (asset or {}).get("digest") or "")
        if not digest:
            raise SystemExit(f"The release {latest['tag_name']} has no {name}, or no SHA-256 for it")
        # by type, not by name: before 2.0.0 the names had the version in them
        downloads = sum(a["download_count"] for r in releases for a in r["assets"] if a["name"].endswith(Path(name).suffix))
        info[system] = {"size": asset["size"], "sha256": digest[1], "downloads": downloads}
    return info


if __name__ == "__main__":
    print(json.dumps(version_info(*(json.loads(Path(name).read_text(encoding="utf-8")) for name in sys.argv[1:3])), indent=1))
