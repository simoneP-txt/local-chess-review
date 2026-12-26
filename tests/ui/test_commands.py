"""The commands the pages call are those the app answers: the other tests of the pages have a fake core. No browser needed."""
import re

from tests.ui.conftest import ROOT, UI


def test_every_command_of_the_pages_is_in_the_app():
    pages = "\n".join(path.read_text(encoding="utf-8") for path in UI.glob("js/*.js"))
    called = set(re.findall(r"""\binvoke\(\s*["'](\w+)["']""", pages))
    app = (ROOT / "app/src-tauri/src/lib.rs").read_text(encoding="utf-8")
    answered = set(re.findall(r"\w+::(\w+),", app[app.index("generate_handler!["):app.index("])", app.index("generate_handler!["))]))
    assert len(called) > 15
    assert called - answered == set()
