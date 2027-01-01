"""The texts of js/lang/ and of the web-app: the same ones in every language, and none that nobody shows. No browser needed."""
import json
import re

import pytest

from tests.ui.conftest import ROOT, UI

I18N = (UI / "js" / "i18n.js").read_text(encoding="utf-8")
LANGS = re.findall(r'(\w+): "', re.search(r"const LANGS = \{(.+?)\};", I18N)[1])


def pairs(block):
    found = re.findall(r'^\s*"([\w.]+)":\s+(".*"),$', block, re.M)
    assert len(found) == len(re.findall(r'^\s*"', block, re.M))  # no line skipped
    texts = {key: json.loads(text) for key, text in found}
    assert len(texts) == len(found)  # no key twice
    return texts


def app_texts():
    return {path.stem: pairs(path.read_text(encoding="utf-8")) for path in
            sorted((UI / "js" / "lang").glob("*.js"), key=lambda path: LANGS.index(path.stem))}


def panel_texts():
    panels = (ROOT / "web/js/panels.js").read_text(encoding="utf-8")
    texts = panels[:panels.index("\n};")]
    return {lang: pairs(block) for lang, block in re.findall(r"^  (\w+): \{(.*?)^  \},$", texts, re.M | re.S)}


def shape(text):
    return sorted(re.findall(r"\{\w+\}", text)), re.findall(r"<[^>]+>", text)


@pytest.mark.parametrize("read", [app_texts, panel_texts])  # lang -> {key: text}, in the order of the file
def test_every_language_has_the_same_texts(read):
    texts = read()
    assert list(texts) == LANGS  # those of i18n.js
    for lang in LANGS:
        assert list(texts[lang]) == list(texts["it"]), lang
        for key, text in texts[lang].items():
            assert text.strip() and shape(text) == shape(texts["it"][key]), (lang, key)
            assert '"' not in re.sub(r"<[^>]+>", "", text), (lang, key)  # it would end an aria-label


def test_french_has_its_hard_spaces():
    for key, text in [*app_texts()["fr"].items(), *panel_texts()["fr"].items()]:
        assert not re.search("(?<!\u00a0)[:;!?%»]|«(?!\u00a0)", re.sub(r"<[^>]+>", "", text)), key


def test_both_pages_load_every_language():
    for page in ("index.html", "review.html"):
        assert re.findall(r'src="js/lang/(\w+)\.js"', (UI / page).read_text(encoding="utf-8")) == LANGS


def read(*paths):
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def test_every_text_is_used():
    it = list(app_texts()["it"])
    assert len(it) > 200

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
