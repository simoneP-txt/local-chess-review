"""The workflows of GitHub, read as text."""
import re

from scripts.site_version import PACKAGES
from tests.ui.conftest import ROOT

WORKFLOWS = ROOT / ".github/workflows"


def test_every_action_has_a_fixed_version():
    for path in WORKFLOWS.iterdir():
        used = re.findall(r"uses: (\S+)", path.read_text(encoding="utf-8"))
        assert used and all(re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", action) for action in used), path.name


def test_the_packages_have_the_names_of_the_website():
    text = (WORKFLOWS / "packages.yml").read_text(encoding="utf-8")
    assert all(name in text for name in PACKAGES.values())


def test_the_site_goes_out_only_after_the_web_app_was_tried():
    text = (WORKFLOWS / "site.yml").read_text(encoding="utf-8")
    jobs = {name: body for name, body in re.findall(r"^  ([a-z-]+):\n((?:    .*\n|\n)+)", text.partition("\njobs:\n")[2], re.M)}
    assert list(jobs) == ["web-app", "try", "publish"]
    assert "needs: web-app" in jobs["try"] and "needs: try" in jobs["publish"]
    assert [name for name, body in jobs.items() if "pages: write" in body] == ["publish"]
