"""The texts of js/i18n.js: the same ones in both languages, and none that nobody shows. No browser needed."""
import re

from tests.ui.conftest import ROOT, UI

I18N = (UI / "js" / "i18n.js").read_text(encoding="utf-8")


def keys(start, end):
    return re.findall(r'^\s*"([\w.]+)":', I18N[I18N.index(start):I18N.index(end)], re.M)


def read(*paths):
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def test_every_text_is_used_and_translated():
    it, en = keys("\n  it: {", "\n  en: {"), keys("\n  en: {", "function getCurrentLang")
    assert sorted(it) == sorted(en)
    assert len(it) == len(set(it)) > 200

    pages = read(*UI.glob("*.html"), *(path for path in UI.glob("js/*.js") if path.name != "i18n.js"))
    errors = read(*(ROOT / "core/src").rglob("*.rs"), *(ROOT / "app/src-tauri/src").rglob("*.rs"))
    prefixes = set(re.findall(r"""["'`]([a-z]+\.[a-z_]*)\$\{""", pages))  # t(`tag.${...}`)

    def used(key):
        if key == "game.loss" or key.startswith("theme."):  # from the core: the result of a game, the themes of a puzzle
            return True
        code = pages + errors if key.startswith("error.") else pages
        tails = [key[len(prefix):] for prefix in prefixes if key.startswith(prefix)]
        return re.search(rf"""["'`]{re.escape(key)}["'`]""", code) or any(re.search(rf"\b{re.escape(tail)}\b", pages) for tail in tails)

    assert [key for key in it if not used(key)] == []
