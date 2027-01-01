"""The page of the games at every size, in the two themes: nothing cut, covered or too small to touch."""
import json

import pytest

from tests.ui.conftest import LANGS, CoreError
from tests.ui.layout import SIZES, check
from tests.ui.test_list_page import DECEMBER_24, card, month_list, open_first_time, open_list, search

LONG = "Abcdefghij" * 3
ME = "marta_rossi"
DAY = 86400


def month_of(name=ME):
    """Seven games like those of the drawing, two of them analyzed, and what the core says of them."""
    rows = [("torre_a1", 1268, "white", "win", "600", "Italian Game: Two Knights Defense", 0),
            ("kova77", 1302, "black", "loss", "600", "Caro-Kann Defense", 0),
            ("LentoMaSicuro", 1219, "white", "win", "900+10", "Queen's Gambit Declined: Exchange Variation", 1),
            ("the_quiet_move", 1257, "black", "draw", "600", "Scandinavian Defense", 2),
            ("rapidito", 1240, "white", "loss", "300+3", "Sicilian Defense: Najdorf Variation", 2),
            ("annika_s", 1196, "black", "win", "1/259200", "London System", 4),
            ("pedone_passato", None, "white", "win", "600", None, 5)]
    games, details = [], []
    for number, (other, rating, color, result, time_control, opening, days) in enumerate(rows, 1):
        sides = {"white": name, "black": other} if color == "white" else {"white": other, "black": name}
        ratings = {"white": 1251, "black": rating} if color == "white" else {"white": rating, "black": 1243}
        games.append(card(number, **sides, user_color=color, result=result, time_control=time_control,
                          white_rating=ratings["white"], black_rating=ratings["black"], white_country="IT",
                          black_country="FR", ended_at=DECEMBER_24 - days * DAY, depths=[15] if number < 3 else []))
        details.append({"id": number, "opening": opening,
                        "accuracy": {"white": 86.3, "black": 71.8} if number < 3 else None})
    return games, details


def fill(page, fake, name=ME, last=True):
    games, details = month_of(name)
    fake.answers.update(
        games=month_list(username=name, games=games),
        recent_accounts=[{"site": "chesscom", "name": name}, {"site": "lichess", "name": name}],
        game={**games[0], "pgn": ""},
        game_details=lambda args: [details[number - 1] for number in args["ids"]])
    if last:
        stored = json.dumps(json.dumps({"id": 1, "account": name, "ply": 12}))
        page.add_init_script(f'localStorage.setItem("chessreview.last", {stored})')


@pytest.mark.parametrize("page", SIZES, indirect=True, ids=lambda size: "x".join(map(str, size)))
@pytest.mark.parametrize("theme, lang", [("light", LANGS[0]), ("dark", LANGS[-1])])
def test_the_first_time_fits(page, base_url, fake, theme, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}"); localStorage.setItem("chessreview.lang", "{lang}");')
    open_first_time(page, base_url, fake)
    assert check(page) == []


@pytest.mark.parametrize("page", SIZES, indirect=True, ids=lambda size: "x".join(map(str, size)))
@pytest.mark.parametrize("theme, lang", [("light", LANGS[0]), ("dark", LANGS[-1])])
def test_the_panel_after_a_crash_fits(page, base_url, fake, theme, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}"); localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers["last_crash"] = "moves.rs:12: no board"
    open_list(page, base_url, fake)
    page.wait_for_selector("#crash-dialog", state="visible")
    assert check(page) == []


def show_page(page, base_url, fake, state):
    if state == "empty month":
        fake.answers["games"] = month_list(username=ME, games=[])
    elif state == "error":
        def games(args):
            raise CoreError("error.offline", first_month="2026-10", current_month="2026-12")
        fake.answers["games"] = games
    else:
        fill(page, fake, LONG if state == "long names" else ME, last=state != "before")
    if state in ("before", "long names"):
        fake.answers["new_version"] = "2.10.12"
    else:  # the site tells it late, at the bottom of the window
        fake.answers["new_version"] = lambda args: "2.10.12" if args["ask"] else None
    open_list(page, base_url, fake)
    page.wait_for_selector("#news", state="visible")
    if state == "before":
        return page.wait_for_selector(".recent-chip")
    search(page, fake.answers["games"]["username"] if state != "error" else ME)
    if state in ("list", "long names"):
        page.wait_for_selector("#last-review")
        page.wait_for_selector(".precision:not(:empty) >> nth=1", state="attached")
    else:
        # the notice of the wait has the same class: the last one is the one to measure
        page.wait_for_function("""() => { const notice = document.querySelector("#status .notice");
            return notice && !notice.textContent.includes(t("games.fetching")); }""")


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("state", ["before", "list", "empty month", "error", "long names"])
def test_the_page_of_the_games_fits(page, base_url, fake, state, theme):
    page.add_init_script(f'localStorage.setItem("chessreview.theme", "{theme}")')
    show_page(page, base_url, fake, state)
    problems = {}
    for folded in (True, False) if page.is_visible("#btn-change") else (True,):
        if not folded:
            page.click("#btn-change")
        for width, height in SIZES:
            page.set_viewport_size({"width": width, "height": height})
            problems[width, height, folded] = check(page, scrolls=True)
        page.set_viewport_size({"width": 390, "height": 844})
    assert {size: found for size, found in problems.items() if found} == {}


def test_the_time_of_an_analyzed_game_is_whole_in_german(page, base_url, fake):
    """"Genauigkeit" is long: on a phone it leaves the line to the date and the time."""
    page.add_init_script('localStorage.setItem("chessreview.lang", "de")')
    games, details = month_of()
    for game in games:
        game["ended_at"] = DECEMBER_24 - 85 * DAY  # "30. Sept.", a long date
    fake.answers.update(games=month_list(username=ME, games=games),
                        game_details=lambda args: [details[number - 1] for number in args["ids"]])
    open_list(page, base_url, fake)
    search(page, ME)
    page.wait_for_selector(".precision:not(:empty) >> nth=1", state="attached")
    cut = {}
    for width in (390, 412, 430):
        page.set_viewport_size({"width": width, "height": 844})
        cut[width] = page.locator(".game.analyzed .about").evaluate_all("lines => lines.map(line => line.scrollWidth - line.clientWidth)")
    assert not any(map(any, cut.values())), cut


@pytest.mark.parametrize("lang", LANGS)
def test_the_month_is_whole_on_a_phone(page, base_url, fake, lang):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}")')
    fake.answers["games"] = lambda args: month_list(args["month"] or "2026-12", [], first_month="2026-09")
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#btn-change")
    found = {}
    for folded in (True, False):
        if not folded:
            page.click("#btn-change")
        for month in ("2026-09", "2026-11", "2026-12"):
            page.evaluate("month => { byId('month').value = month; }", month)
            for width in (320, 344, 360, 375):
                page.set_viewport_size({"width": width, "height": 800})
                found[folded, month, width] = check(page, scrolls=True)
    assert {at: problems for at, problems in found.items() if problems} == {}
