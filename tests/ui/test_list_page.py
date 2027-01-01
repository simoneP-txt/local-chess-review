"""The list of games: account, month, players and errors, on the fake core."""
import datetime
import json

import pytest

from tests.ui.conftest import (AVATARS, DESKTOP, HOLD, PHONE, SIDEWAYS, CoreError, choose_lang, close_menu, go_to, open_engine)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

DECEMBER_24 = 1798113600  # 2026-12-24 12:00 UTC


def card(game_id=1, white="alpha", black="beta", **fields):
    return {"id": game_id, "site": "chesscom", "ended_at": DECEMBER_24, "white": white, "black": black,
            "white_ai": None, "black_ai": None, "white_rating": 1510, "black_rating": 1498,
            "white_country": "", "black_country": "", "white_avatar": "", "black_avatar": "",
            "user_color": "white", "result": "win", "time_class": "rapid", "time_control": "600",
            "depths": [], **fields}


def month_list(month="2026-12", games=None, **fields):
    return {"site": "chesscom", "username": "alpha", "month": month, "current_month": "2026-12",
            "first_month": "2026-10", "notice": None, "games": [card()] if games is None else games, **fields}


def answer_months(fake, **fields):
    """Answers `games` for the account and month asked; the id of a game is its month."""
    def games(args):
        month = args["month"] or "2026-12"
        return month_list(month, [card(int(month[-2:]))], site=args["site"], username=args["username"], **fields)
    fake.answers["games"] = games


def open_list(page, base_url, fake):
    fake.answers.setdefault("recent_accounts", [])
    page.goto(f"{base_url}/index.html")


def come_back(page):
    """The page opens on the list it had, as after a review."""
    page.evaluate("""list => sessionStorage.setItem("list", JSON.stringify(list))""",
                  {"site": "chesscom", "username": "alpha", "month": "2026-12", "first": "2026-10", "current": "2026-12"})
    page.reload()


def open_first_time(page, base_url, fake):
    """The list as it opens the first time."""
    open_list(page, base_url, fake)
    page.evaluate("sessionStorage.setItem('test.first-time', 'next')")
    page.reload()
    page.wait_for_selector("#welcome-dialog", state="visible")


def search(page, name="alpha"):
    page.fill("#username", name)
    page.click("#btn-search")


def asked(fake, command):
    return [args for name, args in fake.calls if name == command]


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_the_first_time_leads_to_the_engine_panel(page, base_url, fake):
    open_first_time(page, base_url, fake)
    dialog, button = page.locator("#welcome-dialog"), page.locator("#btn-engine")
    expect(dialog).to_contain_text("Meglio però non usarli mai tutti")
    expect(dialog.get_by_text("Puoi cambiarle dal menu, in Motore.")).to_be_visible(visible=not button.is_visible())
    if button.is_visible():  # it hangs from the button
        assert dialog.bounding_box()["y"] == pytest.approx(button.bounding_box()["y"] + button.bounding_box()["height"] + 8, abs=1)
    page.click("#welcome-dialog button:text-is('Scegli')")
    expect(dialog).to_be_hidden()
    expect(page.locator("#engine-depth")).to_be_visible()
    page.keyboard.press("Escape")
    page.reload()
    expect(page.locator("#btn-engine")).to_be_enabled()
    page.wait_for_timeout(200)
    expect(dialog).to_have_count(0)  # once


def test_the_first_time_can_keep_the_choices_of_the_app(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(1)])
    open_first_time(page, base_url, fake)
    page.click("#welcome-dialog button:text-is('Va bene così')")
    expect(page.locator("#welcome-dialog")).to_be_hidden()
    assert asked(fake, "save_settings") == []
    search(page)
    page.wait_for_selector(".game")


def test_search_shows_the_month_and_its_games(page, base_url, fake):
    fake.answers["games"] = month_list(games=[
        card(1), card(2, "gamma", "alpha", user_color="black", result="loss", time_control="180+2")])
    open_list(page, base_url, fake)
    search(page, "  Alpha ")
    page.wait_for_selector(".game >> nth=1")
    assert asked(fake, "games") == [{"site": "chesscom", "username": "Alpha", "month": None, "saved": False}]
    assert month_shown(page) == "Dicembre 2026"
    first, second = page.locator(".game").all_text_contents()
    assert "24 dic · 10 min" in first and "Vittoria" in first and "1510" in first
    assert "3 + 2" in second and "Sconfitta" in second
    assert page.text_content("#found-title") == "2 partite di alpha"
    assert page.text_content("#status") == "2 partite"  # said by the screen reader
    assert page.evaluate("JSON.parse(sessionStorage.list)") == {
        "site": "chesscom", "username": "alpha", "month": "2026-12", "first": "2026-10", "current": "2026-12",
        "filter": "all"}


def month_shown(page):
    return page.locator("#month option:checked").inner_text()


def show_games(page, base_url, fake, *cards):
    """The list with these games; the review page is a stub."""
    fake.answers["games"] = month_list(games=list(cards))
    open_list(page, base_url, fake)
    page.route(f"{base_url}/review.html", lambda route: route.fulfill(body="<title>stub</title>"))
    search(page)
    page.wait_for_selector(".game")


def opened_review(page, selector):
    """What the list hands to the review page after a click."""
    page.click(selector)
    page.wait_for_url("**/review.html")
    review = page.evaluate("JSON.parse(sessionStorage.review)")
    page.go_back()
    page.wait_for_selector(".game")
    return review


def test_a_game_opens_the_review(page, base_url, fake):
    show_games(page, base_url, fake, card(7))
    assert page.text_content(".game button").strip() == "Analizza"
    assert opened_review(page, ".game") == {"id": 7, "account": "alpha", "depth": 15}


def test_an_analyzed_game_opens_its_saved_review(page, base_url, fake):
    show_games(page, base_url, fake, card(7, depths=[12, 19]), card(8, "gamma", "alpha", user_color="black"))
    assert page.locator(".game button").all_inner_texts() == ["", ""]  # an arrow on a phone, its name for the reader
    names = [button.get_attribute("aria-label") for button in page.locator(".game button").all()]
    assert names == ["Apri contro beta", "Analizza contro gamma"]
    saved = {"id": 7, "account": "alpha"}  # no depth: the review page opens the saved one
    assert opened_review(page, "[data-id='7'] .out") == saved
    assert opened_review(page, "[data-id='7'] button") == saved


def test_a_list_back_from_the_page_cache_loads_again(page, base_url, fake):
    show_games(page, base_url, fake, card(7))
    with page.expect_navigation():  # Playwright keeps no page cache: the event the browser would send
        page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    page.wait_for_selector(".game")
    assert len(asked(fake, "cancel_analysis")) == 2


def test_analyze_asks_the_default_depth_without_the_settings(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["settings"] = fail
    show_games(page, base_url, fake, card(7))
    assert opened_review(page, ".game button") == {"id": 7, "account": "alpha", "depth": 15}


def test_analyze_uses_the_depth_of_the_panel(page, base_url, fake):
    fake.answers["save_settings"] = lambda args: {**args["settings"], "cache_used_bytes": 0}
    show_games(page, base_url, fake, card(7))
    open_engine(page)
    page.select_option("#engine-depth", "18")
    close_menu(page)
    assert opened_review(page, ".game button") == {"id": 7, "account": "alpha", "depth": 18}


def test_opening_the_list_cancels_the_analysis(page, base_url, fake):
    open_list(page, base_url, fake)
    page.wait_for_function("() => !document.querySelector('#recents').offsetParent")
    assert asked(fake, "cancel_analysis") == [{}]


def test_the_back_button_on_the_list_leaves_the_app(page, base_url, fake):
    page.add_init_script("window.android = { fontScale: () => 1, setTheme() {}, left: 0, leave() { this.left += 1; } };")
    open_list(page, base_url, fake)
    open_engine(page)
    page.evaluate("fakeBackButton()")
    page.wait_for_selector("#engine-dialog", state="hidden")
    assert page.evaluate("android.left") == 0
    page.evaluate("fakeBackButton()")
    assert page.evaluate("android.left") == 1


def test_month_arrows_stop_at_the_first_and_the_running_month(page, base_url, fake):
    page.clock.set_fixed_time(datetime.datetime(2030, 3, 1, 0, 30))  # the running month is the core's
    answer_months(fake)
    open_list(page, base_url, fake)
    assert not page.is_visible("#month-prev")
    search(page)
    page.wait_for_selector(".game")
    assert page.is_disabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='11']")
    assert month_shown(page) == "Novembre 2026"
    assert page.is_enabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='10']")
    assert page.is_disabled("#month-prev")
    page.click("#month-next")
    page.wait_for_selector(".game[data-id='11']")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-11", "2026-10", "2026-11"]
    assert not any(args["saved"] for args in asked(fake, "games"))
    assert page.get_attribute("#month-prev", "aria-label") == "Mese precedente"
    assert page.get_attribute("#month-next", "aria-label") == "Mese successivo"


def test_an_empty_month_says_so(page, base_url, fake):
    fake.answers["games"] = month_list(games=[])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#status >> text=Nessuna partita in questo mese.")
    assert page.locator(".game").count() == 0
    assert page.is_visible("#month-prev")


def test_a_recent_account_starts_the_search(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "lichess", "name": "gamma"}, {"site": "chesscom", "name": "alpha"}]
    answer_months(fake)
    open_list(page, base_url, fake)
    page.wait_for_selector("#site-lichess:checked", state="attached")
    page.click(".recent-open >> text=alpha")
    page.wait_for_selector(".game")
    assert asked(fake, "games") == [{"site": "chesscom", "username": "alpha", "month": None, "saved": False}]
    assert page.input_value("#username") == "alpha"
    assert page.is_checked("#site-chesscom")


def test_removing_a_recent_account(page, base_url, fake):
    accounts = [{"site": "chesscom", "name": name} for name in ("alpha", "gamma", "delta")]
    fake.answers["recent_accounts"] = lambda args: list(accounts)
    fake.answers["forget_account"] = lambda args: accounts.remove(args)
    open_list(page, base_url, fake)
    page.dblclick("button[aria-label='Rimuovi alpha']")  # the second click finds the next search under it
    page.wait_for_selector("#recent-list >> text=alpha", state="detached")
    assert asked(fake, "forget_account") == [{"site": "chesscom", "name": "alpha"}]
    assert page.locator(".recent-chip").count() == 2
    page.press("button[aria-label='Rimuovi gamma']", "Enter")
    page.wait_for_function("() => document.activeElement.ariaLabel === 'Rimuovi delta'")  # the keyboard goes on
    page.keyboard.press("Enter")
    page.wait_for_function("() => document.activeElement.id === 'username'")
    assert page.is_hidden("#recents")
    assert not asked(fake, "games")


def test_recents_name_the_site(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "lichess", "name": "gamma"}, {"site": "chesscom", "name": "alpha"}]
    open_list(page, base_url, fake)
    page.wait_for_selector(".recent-chip")
    assert [text.split() for text in page.locator(".recent-open").all_inner_texts()] == [
        ["gamma", "Lichess"], ["alpha", "Chess.com"]]


def test_a_saved_copy_shows_the_reason(page, base_url, fake):
    fake.answers["games"] = month_list(notice={"key": "error.site", "params": {"status": 503}})
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    assert page.inner_text("#status .notice") == \
        "Il sito ha risposto con un errore (503). Mostro le partite già salvate."


def test_errors_speak_the_chosen_language(page, base_url, fake):
    def games(args):
        raise CoreError("error.too_many_requests", seconds=42)
    fake.answers["games"] = games
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#status >> text=Troppe richieste: riprova fra 42 secondi.")
    assert not page.is_visible("#month-prev")
    choose_lang(page, "en")
    page.wait_for_selector("#status >> text=Too many requests: try again in 42 seconds.")


def hold(page, condition):
    """The answers that match `condition`, JavaScript over cmd and args, wait for release()."""
    page.add_init_script("""(() => {
        const invoke = window.__TAURI__.core.invoke;
        window.held = [];
        window.release = () => held.splice(0).forEach((done) => done());
        window.__TAURI__.core.invoke = (cmd, args) => {
            const answer = invoke(cmd, args);
            if (!(%s)) return answer;
            return new Promise((resolve) => held.push(() => resolve(answer)));
        };
    })()""" % condition)


def settle(page, milliseconds=50):
    page.wait_for_timeout(milliseconds)


def test_a_slow_answer_does_not_replace_a_newer_list(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games" && args.month === "2026-11"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game[data-id='12']")
    page.click("#month-prev")
    page.wait_for_function("() => held.length === 1")  # November is asked and does not answer
    page.click("#month-prev")
    page.evaluate("release()")  # it answers before October is even asked
    settle(page)
    assert page.locator(".game").count() == 0
    page.wait_for_selector(".game[data-id='10']")
    assert month_shown(page) == "Ottobre 2026"


def test_quick_arrow_taps_ask_only_for_the_last_month(page, base_url, fake):
    page.clock.install()
    answer_months(fake)
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 60)
    page.click("#month-prev")
    assert month_shown(page) == "Novembre 2026"  # at once, with the wait on screen
    assert page.inner_text("#status") == "Scarico le partite..."
    assert page.locator(".game").count() == 0
    page.click("#month-prev")
    page.clock.run_for(300)
    page.wait_for_selector(".game[data-id='10']")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-10"]


def test_the_month_in_flight_is_not_asked_twice(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games" && args.month === "2026-11"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    page.click("#month-prev")
    page.wait_for_function("() => held.length === 1")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='10']")
    page.click("#month-next")
    settle(page, 500)
    page.evaluate("release()")
    page.wait_for_selector(".game[data-id='11']")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-11", "2026-10"]


def test_a_search_repeated_while_in_flight_asks_once(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games"')
    open_list(page, base_url, fake)
    search(page)
    page.press("#username", "Enter")
    page.fill("#username", "ALPHA")
    page.press("#username", "Enter")
    settle(page)
    page.evaluate("release()")
    page.wait_for_selector(".game")
    assert len(asked(fake, "games")) == 1
    page.click("#btn-change")
    page.press("#username", "Enter")  # it has answered: the same search asks again
    page.wait_for_function("() => held.length === 1")
    assert len(asked(fake, "games")) == 2


def test_saved_months_stay_reachable_without_the_site(page, base_url, fake):
    def games(args):
        if args["month"] is None:
            raise CoreError("error.offline", first_month="2026-10", current_month="2026-12")
        return month_list(args["month"], [card(11)], notice={"key": "error.offline", "params": {}})
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    fake.answers["games"] = games
    open_list(page, base_url, fake)
    page.click(".recent-open")
    page.wait_for_selector("#status .notice >> text=Nessuna connessione")
    assert month_shown(page) == "Dicembre 2026"
    assert page.is_disabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='11']")
    assert asked(fake, "games")[-1] == {"site": "chesscom", "username": "alpha", "month": "2026-11", "saved": False}


def test_player_requests_stop_when_the_list_changes(page, base_url, fake):
    def games(args):
        unknown = dict(white_country=None, black_country=None) if args["month"] is None else {}
        month = args["month"] or "2026-12"
        return month_list(month, [card(int(month[-2:]), **unknown)])
    fake.answers["games"] = games
    fake.answers["players"] = lambda args: [{"name": args["names"][0], "country": "IT", "avatar": ""}]
    hold(page, 'cmd === "players"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_function("() => held.length === 1")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='11']")
    page.evaluate("release()")
    settle(page, 200)
    assert len(asked(fake, "players")) == 1


def test_correspondence_time_controls_are_translated(page, base_url, fake):
    fake.answers["games"] = month_list(games=[
        card(1, time_class="daily", time_control="1/259200"),
        card(2, time_class="correspondence", time_control="")])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game >> nth=1")
    dates = page.locator(".game .about").all_inner_texts()
    assert dates == ["24 dic · Corrispondenza 3 g", "24 dic · Corrispondenza"]
    choose_lang(page, "en")
    page.wait_for_selector(".game >> text=Daily 3d")
    assert page.locator(".game .about >> nth=1").inner_text().endswith("Daily")


def test_a_library_failure_is_said(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["recent_accounts"] = fail
    open_list(page, base_url, fake)
    page.wait_for_selector("#status .notice >> text=Errore nell'archivio dell'app: locked")
    assert page.is_hidden("#recents")
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    fake.answers["forget_account"] = fail
    page.reload()
    page.click(".recent-remove")
    page.wait_for_selector("#status .notice >> text=locked")
    assert page.locator(".recent-chip").count() == 1


def test_the_keyboard_keeps_an_arrow(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    assert page.get_attribute("[role=group]", "aria-label") == "Piattaforma"
    search(page)
    page.wait_for_selector(".game")
    page.focus("#month-prev")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.wait_for_selector(".game[data-id='10']")
    assert page.evaluate("document.activeElement.id") == "month-next"


def test_names_with_html_stay_text(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)">'
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": evil}]
    fake.answers["games"] = month_list(username=evil, games=[card(
        white=evil, black_country=None, black_avatar=None, black='"><b>beta</b>', time_control="", time_class=evil)])
    fake.answers["players"] = [{"name": '"><b>beta</b>', "country": "<b>", "avatar": "javascript:alert(1)"}]
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    assert page.locator(".game .player b").all_inner_texts() == [evil, '"><b>beta</b>']
    assert evil in page.inner_text(".game .about")
    assert evil in page.text_content("#found-title") and evil in page.inner_text("#account-name")
    assert evil in page.text_content(".recent-open")
    assert page.locator("#games img, #games b b, #games .flag").count() == 0
    assert page.get_attribute(".game button", "aria-label") == 'Analizza contro "><b>beta</b>'
    assert page.get_attribute(".recent-remove", "aria-label") == f"Rimuovi {evil}"


def test_countries_and_avatars_arrive_later(page, base_url, fake):
    unknown = dict(white_country=None, white_avatar=None, black_country=None, black_avatar=None)
    fake.answers["games"] = month_list(games=[card(1, **unknown), card(2, "gamma", "Alpha", **unknown)])
    # one name per request, as Chess.com answers
    fake.answers["players"] = lambda args: [{"name": args["names"][0], "country": "IT",
                                             "avatar": "data:image/gif;base64,R0lGODlhAQABAAAAACw="}]
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game >> nth=1")
    page.wait_for_function("() => [...document.querySelectorAll('.flag-place')]"
                           ".every((flag) => flag.textContent === '\\u{1F1EE}\\u{1F1F9}')")
    assert [args["names"] for args in asked(fake, "players")] == [["alpha", "beta", "gamma"], ["beta", "gamma"], ["gamma"]]
    assert page.locator(".player img").count() == 0  # only https avatars


def test_an_https_avatar_is_shown(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(white_country=None, white_avatar=None)])
    fake.answers["players"] = [{"name": "alpha", "country": "IT", "avatar": f"{AVATARS}a.png"}]
    page.add_init_script("""new MutationObserver(() => {
        const img = document.querySelector("img.avatar");
        if (img) window.seenAvatar = img.getAttribute("src");
    }).observe(document, { childList: true, subtree: true })""")
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_function("() => window.seenAvatar")
    assert page.evaluate("window.seenAvatar") == f"{AVATARS}a.png"


def test_player_requests_stop_at_the_first_error(page, base_url, fake):
    def players(args):
        raise CoreError("error.offline")
    fake.answers["games"] = month_list(games=[card(white_country=None, black_country=None)])
    fake.answers["players"] = players
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    page.wait_for_timeout(200)
    assert len(asked(fake, "players")) == 1
    assert page.inner_text("#found-title") == "1 partita"


def test_a_broken_avatar_leaves_the_initial(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(white_avatar=f"{AVATARS}a.png")])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game span.avatar >> nth=1")
    assert page.locator(".game img").count() == 0
    assert page.inner_text(".avatar >> nth=0").upper() == "A"


def test_coming_back_restores_account_and_month(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    answer_months(fake)
    open_list(page, base_url, fake)
    page.click("label:has(#site-lichess)")
    search(page, "gamma")
    page.wait_for_selector(".game")
    page.click("#month-prev")
    page.wait_for_selector(".game[data-id='11']")
    page.goto(f"{base_url}/index.html")
    page.wait_for_selector(".game[data-id='11']")
    assert asked(fake, "games")[-1] == {"site": "lichess", "username": "gamma", "month": "2026-11", "saved": True}
    assert page.input_value("#username") == "gamma"
    assert page.is_checked("#site-lichess")
    assert month_shown(page) == "Novembre 2026"
    page.click("#btn-change")
    page.click("#btn-search")
    page.wait_for_selector(".game[data-id='12']")
    assert asked(fake, "games")[-1] == {"site": "lichess", "username": "gamma", "month": None, "saved": False}


def test_coming_back_shows_the_card_of_the_review(page, base_url, fake):
    show_games(page, base_url, fake, *(card(n) for n in range(1, 31)))
    opened_review(page, "[data-id='20'] button")
    page.wait_for_function("""() => {
        const box = document.querySelector("[data-id='20']").getBoundingClientRect();
        return box.top >= 0 && box.bottom <= innerHeight;
    }""")
    page.reload()  # a change of language: the page starts from the top
    page.wait_for_selector(".game")
    page.wait_for_timeout(100)
    assert "opened" not in page.evaluate("sessionStorage.list")


def test_the_page_fits_a_phone(page, base_url, fake):
    long = "Abcdefghij" * 3
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": long}, {"site": "lichess", "name": "gamma"}]
    fake.answers["games"] = month_list(username=long, games=[card(white=long, black=long)])
    open_list(page, base_url, fake)
    search(page, long)
    page.wait_for_selector(".game")
    page.click("#btn-change")
    page.wait_for_selector(".recent-chip")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    targets = page.evaluate("""() => [...document.querySelectorAll(".button, #username, #bar button")]
        .filter((el) => el.offsetParent)
        .map((el) => [el.textContent.trim() || el.id, el.getBoundingClientRect()])
        .filter(([, box]) => box.width < 44 || box.height < 44)
        .map(([name]) => name)""")
    assert targets == []
    assert page.locator("#btn-search").bounding_box()["height"] <= 56  # the label stays on one line


def test_lichess_search(page, base_url, fake):
    fake.answers["games"] = month_list(site="lichess", games=[card(site="lichess")])
    open_list(page, base_url, fake)
    assert page.is_checked("#site-chesscom")
    page.click("label:has(#site-lichess)")
    search(page)
    page.wait_for_selector(".game")
    assert asked(fake, "games") == [{"site": "lichess", "username": "alpha", "month": None, "saved": False}]


def test_a_computer_opponent_has_a_translated_name(page, base_url, fake):
    fake.answers["games"] = month_list(site="lichess", games=[card(
        site="lichess", black="Stockfish livello 3", black_ai=3, black_rating=None)])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    assert page.inner_text(".game .player b >> nth=1") == "Stockfish livello 3"
    choose_lang(page, "en")
    page.wait_for_selector(".game .player b >> text=Stockfish level 3")
    assert not asked(fake, "players")


# ---------- the rows, the filters and what comes after the list ----------

wide = pytest.mark.parametrize("page", [DESKTOP], indirect=True, ids=["1440x900"])
both = pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])


def about(game_id, opening=None, white=None, black=None):
    return {"id": game_id, "opening": opening, "accuracy": None if white is None else {"white": white, "black": black}}


def test_the_letter_of_the_result_has_its_whole_name(page, base_url, fake):
    show_games(page, base_url, fake, card(1), card(2, result="loss"), card(3, result="draw"))
    assert page.locator(".out [aria-hidden]").all_inner_texts() == ["V", "S", "P"]
    assert page.locator(".out .sr-only").all_text_contents() == ["Vittoria", "Sconfitta", "Patta"]
    choose_lang(page, "en")
    assert page.locator(".out [aria-hidden]").all_inner_texts() == ["W", "L", "D"]
    assert page.locator(".out .sr-only").all_text_contents() == ["Win", "Loss", "Draw"]


@both
def test_opening_and_accuracy_come_after_the_list(page, base_url, fake):
    fake.answers["game_details"] = [about(1, "Italian Game: Two Knights Defense", 86.3, 71.0),
                                    about(2, "<b>Evil</b> Opening", 60.0, 91.25), about(3, None, 50.0, 50.0), about(4)]
    show_games(page, base_url, fake, card(1, depths=[15]), card(2, "gamma", "alpha", user_color="black", depths=[12, 15]),
               card(3), card(4, depths=[15]))  # 3: analyzed for the cache only, not for the list
    page.wait_for_selector(".precision:not(:empty) >> nth=1")
    assert asked(fake, "game_details") == [{"ids": [1, 2, 3, 4]}]
    assert [text.strip() for text in page.locator(".precision").all_text_contents()] == [
        "Precisione 86,3", "Precisione 91,3", "", ""]  # of the account searched
    assert page.locator(".opening").all_text_contents() == [" · Italian Game", " · <b>Evil</b> Opening", "", ""]
    assert page.locator(".opening").first.is_visible() == (page.viewport_size["width"] == 1440)
    assert [text.strip() for text in page.locator(".game button").all_text_contents()] == ["Apri", "Apri", "Analizza", "Apri"]
    choose_lang(page, "en")  # nothing is asked again
    assert page.text_content(".precision >> nth=0") == "Accuracy 86.3"
    assert len(asked(fake, "game_details")) == 1


def test_only_german_keeps_the_capital_of_accuracy(page, base_url, fake):
    fake.answers["game_details"] = [about(1, None, 86.3, 71.0)]
    show_games(page, base_url, fake, card(1, depths=[15]))
    page.wait_for_selector(".precision:not(:empty)")
    case = "() => getComputedStyle(document.querySelector('.precision .word')).textTransform"
    assert page.evaluate(case) == "lowercase"
    page.evaluate("document.documentElement.lang = 'de'")
    assert page.evaluate(case) == "none"
    page.evaluate("document.documentElement.lang = 'it'")
    page.set_viewport_size({"width": 1440, "height": 900})  # the pill: the word opens it
    assert page.evaluate(case) == "none"


@both
def test_no_row_moves_when_the_rest_arrives(page, base_url, fake):
    long = "Abcdefghij" * 3
    unknown = dict(white_country=None, white_avatar=None, black_country=None, black_avatar=None)
    fake.answers.update(game_details=HOLD, players=HOLD)
    show_games(page, base_url, fake, card(1, depths=[15], **unknown), card(2, black=long, depths=[15], **unknown),
               card(3, black="gamma", **unknown))
    page.evaluate("document.fonts.ready")
    places = """() => [...document.querySelectorAll(".game, .game > :not(.line), .player, .player b, .about")].map((el) => {
        const { x, y, width, height } = el.getBoundingClientRect();
        return [x, y, height, el.matches(".about") ? 0 : width].map(Math.round).join();
    })"""
    before = page.evaluate(places)
    page.wait_for_function("() => fakeHeld.game_details && fakeHeld.players")
    page.evaluate("""([details, players]) => {
        fakeHeld.game_details[0].resolve(details);
        fakeHeld.players[0].resolve(players);
    }""", [[about(n, "Queen's Gambit Declined: Exchange Variation", 100.0, 99.9) for n in (1, 2, 3)],
           [{"name": name, "country": "IT", "avatar": ""} for name in ("alpha", "beta", long, "gamma")]])
    page.wait_for_selector(".flag >> nth=5")
    page.wait_for_selector(".precision:not(:empty) >> nth=1")
    assert page.evaluate(places) == before


def test_details_are_asked_ten_at_a_time(page, base_url, fake):
    def games(args):
        return month_list(args["month"] or "2026-12", [card(n) for n in range(1, 26)] if args["month"] != "2026-11" else [card(99)])
    fake.answers.update(games=games, game_details=lambda args: [about(n, "Vienna Game") for n in args["ids"] if n != 25])
    hold(page, 'cmd === "game_details"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_function("() => held.length === 1")
    settle(page)
    assert [len(args["ids"]) for args in asked(fake, "game_details")] == [10]  # one request at a time
    page.evaluate("release()")
    page.wait_for_function("() => held.length === 1")
    page.click("#month-prev")
    page.evaluate("release()")  # an answer for a list that is gone
    page.wait_for_selector("[data-id='99']")
    page.wait_for_function("() => held.length === 1")
    assert [args["ids"] for args in asked(fake, "game_details")] == [[*range(1, 11)], [*range(11, 21)], [99]]
    assert page.text_content(".opening") == ""
    page.evaluate("release()")
    page.click("#month-next")
    page.wait_for_function("() => held.length === 1")
    assert asked(fake, "game_details")[-1] == {"ids": [*range(21, 26)]}  # only what is not known yet
    assert page.text_content("[data-id='20'] .opening") == " · Vienna Game"


def test_details_stop_at_the_first_error(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["game_details"] = fail
    show_games(page, base_url, fake, *(card(n) for n in range(1, 16)))
    settle(page, 200)
    assert len(asked(fake, "game_details")) == 1
    assert page.locator(".game").count() == 15 and page.locator("#status .notice").count() == 0


def test_the_filters_count_and_choose(page, base_url, fake):
    show_games(page, base_url, fake, card(1), card(2), card(3, depths=[15]))
    chips = page.locator("#filters button")
    assert chips.all_inner_texts() == ["Tutte · 3", "Analizzate · 1", "Da analizzare · 2"]
    chips.nth(1).click()
    assert page.locator(".game:visible").count() == 1
    chips.nth(2).press("Enter")
    assert page.locator(".game:visible").count() == 2
    assert [chip.get_attribute("aria-pressed") for chip in chips.all()] == ["false", "false", "true"]
    assert page.evaluate("document.activeElement.dataset.filter") == "missing"  # the keyboard stays
    page.reload()  # as when leaving from the menu: no game was opened
    page.wait_for_selector("[data-id='1']")
    assert page.locator(".game:visible").count() == 2
    opened_review(page, "[data-id='2'] button")
    assert page.locator(".game:visible").count() == 2
    page.locator("#btn-change").click()
    search(page, "gamma")  # another account starts from all of its games
    page.wait_for_selector("[data-id='3']")
    assert page.get_attribute("[data-filter=all]", "aria-pressed") == "true"


def test_an_empty_filter_says_so(page, base_url, fake):
    show_games(page, base_url, fake, card(1))
    page.click("[data-filter=analyzed]")
    assert page.inner_text("#filter-empty") == "Nessuna partita analizzata"
    fake.answers["games"] = month_list(games=[card(1, depths=[15])])
    page.reload()
    page.click("[data-filter=missing]")
    assert page.inner_text("#filter-empty") == "Nessuna partita da analizzare"
    choose_lang(page, "en")
    assert page.inner_text("#filter-empty") == "No games left to analyze"


# ---------- the form ----------

def test_the_month_is_chosen_from_the_menu(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    assert page.is_hidden("#month")
    search(page)
    page.wait_for_selector(".game")
    assert page.locator("#month option").all_inner_texts() == ["Dicembre 2026", "Novembre 2026", "Ottobre 2026"]
    page.select_option("#month", "2026-10")
    page.wait_for_selector("[data-id='10']")
    assert page.is_disabled("#month-prev")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-10"]


def test_on_a_phone_the_answer_folds_the_form(page, base_url, fake):
    def games(args):
        if args["username"] == "nobody":
            raise CoreError("error.user_not_found")
        return month_list(username=args["username"], site=args["site"])
    fake.answers["games"] = games
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#btn-change")
    assert page.is_hidden("#username") and page.is_hidden("#btn-search") and page.is_visible("#month")
    assert page.inner_text("#account").split() == ["alpha", "Chess.com", "Cambia"]
    page.click("#btn-change")
    assert page.evaluate("document.activeElement.id") == "username"
    search(page, "nobody")
    page.wait_for_selector("#status >> text=Utente non trovato.")
    assert page.is_visible("#username") and page.is_hidden("#month")  # an error leaves it open
    search(page, "gamma")
    page.wait_for_selector("#btn-change")
    assert page.inner_text("#account-name") == "gamma"


@wide
def test_on_a_wide_window_the_form_stays_whole(page, base_url, fake):
    show_games(page, base_url, fake, card(1))
    assert page.is_hidden("#btn-change")
    assert page.is_visible("#username") and page.is_visible("#btn-search") and page.is_visible("#month")


# ---------- the last review ----------

def remember_review(page, text):
    page.add_init_script(f"localStorage.setItem('chessreview.last', {json.dumps(text)})")


LAST = json.dumps({"id": 7, "account": "alpha", "ply": 12})


def test_the_last_review_resumes_at_its_move(page, base_url, fake):
    fake.answers.update(game=card(7, depths=[15]), game_details=[about(7, "Vienna Game", 86.3, 74.1)])
    remember_review(page, LAST)
    page.route(f"{base_url}/review.html", lambda route: route.fulfill(body="<title>stub</title>"))
    open_list(page, base_url, fake)
    page.wait_for_selector("#last-review >> text=contro beta")
    assert asked(fake, "game") == [{"id": 7, "account": "alpha"}]
    assert page.locator("#last-review dd").all_inner_texts() == ["86,3", "74,1"]
    choose_lang(page, "en")
    assert page.locator("#last-review dd").all_inner_texts() == ["86.3", "74.1"]
    page.click("#last-review button")
    page.wait_for_url("**/review.html")
    assert page.evaluate("JSON.parse(sessionStorage.review)") == {"id": 7, "account": "alpha", "ply": 12}


def lost(args):
    raise CoreError("error.game_not_found")


@pytest.mark.parametrize("last, answers", [
    (None, {}), ("{broken", {}), ("null", {}), ("[]", {}), ('{"id": "7", "account": "alpha", "ply": 1}', {}),
    ('{"id": 7, "account": "alpha"}', {}), (LAST, {"game": lost}), (LAST, {"game_details": lost}),
    (LAST, {"game_details": []}), (LAST, {"game_details": [about(7)]})],
    ids=["none", "broken", "null", "list", "text id", "no move", "no game", "no details", "unknown", "no accuracy"])
def test_without_the_last_review_there_is_no_box(page, base_url, fake, last, answers):
    fake.answers.update({"game": card(7), "game_details": [about(7, None, 86.3, 74.1)], **answers})
    if last:
        remember_review(page, last)
    show_games(page, base_url, fake, card(1))  # the page works as ever
    page.wait_for_selector("#last-review", state="hidden")


@pytest.mark.parametrize("error, kept", [("error.game_not_found", ""), ("error.storage", LAST)])
def test_a_last_review_that_is_gone_is_forgotten(page, base_url, fake, error, kept):
    def fail(args):
        raise CoreError(error)
    fake.answers["game"] = fail
    remember_review(page, LAST)
    show_games(page, base_url, fake, card(1))
    page.wait_for_selector("#last-review", state="hidden")
    assert page.evaluate("localStorage.getItem('chessreview.last')") == kept


@pytest.mark.parametrize("page, beside", [(DESKTOP, True), ((1040, 700), True), ((1039, 700), False), (PHONE, False)],
                         indirect=["page"], ids=["1440", "1040", "1039", "390"])
def test_the_last_review_is_beside_the_list_or_above_it(page, base_url, fake, beside):
    fake.answers.update(game=card(7), game_details=[about(7, None, 86.3, 74.1)])
    remember_review(page, LAST)
    show_games(page, base_url, fake, card(1))
    last, found = page.locator("#last-review").bounding_box(), page.locator("#found").bounding_box()
    if beside:
        assert last["x"] >= found["x"] + found["width"] and last["y"] == pytest.approx(found["y"], abs=1)
    else:
        assert last["y"] + last["height"] <= found["y"]


def test_the_last_review_opens_again_at_its_move(page, base_url, fake):
    from tests.ui.test_review_page import analysis, GAME  # that file imports this one
    fake.answers.update(game={**card(7, depths=[15]), "pgn": GAME}, game_details=[about(7, None, 86.3, 74.1)],
                        saved_review={"depth": 15, "analysis": analysis(GAME)})
    remember_review(page, json.dumps({"id": 7, "account": "alpha", "ply": 3}))
    open_list(page, base_url, fake)
    page.click("#last-review button")
    page.wait_for_url("**/review.html")
    page.wait_for_selector("#moves", state="visible")
    assert page.evaluate("now.ply") == 3
    page.evaluate("fakeBackButton()")
    page.wait_for_selector("#summary", state="visible")


@pytest.mark.parametrize("page", [PHONE, (800, 1230), DESKTOP], indirect=True, ids=["390", "800", "1440"])
def test_the_place_of_the_last_review_is_there_from_the_start(page, base_url, fake):
    evil = "<b>beta</b>"
    fake.answers.update(game=HOLD, game_details=HOLD)
    remember_review(page, LAST)
    show_games(page, base_url, fake, card(1))  # the list does not wait for it
    page.evaluate("document.fonts.ready")
    places = "() => ['#last-review', '#last-review button', '.game'].map((at) => JSON.stringify(document.querySelector(at).getBoundingClientRect()))"
    before = page.evaluate(places)
    page.focus("#last-review button")
    assert not page.inner_text("#last-review dl").strip()
    page.evaluate("""([game, details]) => {
        fakeHeld.game[0].resolve(game);
        for (const { resolve } of fakeHeld.game_details) resolve(details);
    }""", [card(7, black=evil), [about(7, None, 86.3, 74.1)]])
    page.wait_for_selector("#last-review dd >> text=74,1")
    assert page.inner_text("#last-title") == f"contro {evil}"
    assert page.locator("#last-review .cut").all_inner_texts() == [f"contro {evil}", "alpha", evil]
    assert page.evaluate(places) == before
    assert page.evaluate("document.activeElement.closest('#last-review') !== null")


# ---------- coming back ----------

def test_coming_back_shows_the_row_next_to_one_the_filter_hides(page, base_url, fake):
    games = [card(n) for n in range(1, 61)]
    show_games(page, base_url, fake, *games)
    page.click("[data-filter=missing]")
    page.click("[data-id='40'] button")
    page.wait_for_url("**/review.html")
    games[39] = card(40, depths=[15])  # analyzed meanwhile
    fake.answers["games"] = month_list(games=games)
    page.go_back()
    shown = """(id) => {
        const box = document.querySelector(`[data-id="${id}"]`)?.getBoundingClientRect();
        return box && box.height && box.top >= 0 && box.bottom <= innerHeight;
    }"""
    page.wait_for_function(shown, arg=41)
    page.click("[data-id='60'] button")
    page.wait_for_url("**/review.html")
    games[59] = card(60, depths=[15])  # the last one: none after it
    page.go_back()
    page.wait_for_function(shown, arg=59)


def test_the_form_comes_back_folded(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    page.click("label:has(#site-lichess)")
    search(page)
    page.wait_for_selector("#btn-change")
    page.click("#month-prev")
    page.wait_for_selector("[data-id='11']")
    fake.answers["games"] = HOLD
    page.reload()
    page.wait_for_function("() => fakeHeld.games")
    assert page.is_hidden("#username")
    assert page.inner_text("#account").split() == ["alpha", "Lichess", "Cambia"]
    assert month_shown(page) == "Novembre 2026"


def test_a_list_kept_without_its_filter_shows_every_game(page, base_url, fake):
    fake.answers["games"] = month_list()
    page.add_init_script("""sessionStorage.list = '{"site": "chesscom", "username": "alpha", "month": "2026-12"}';""")
    open_list(page, base_url, fake)
    page.wait_for_selector(".game")
    assert page.get_attribute("[data-filter=all]", "aria-pressed") == "true"


# ---------- answers and people cross ----------

@pytest.mark.parametrize("act", ["type", "focus"])
def test_an_answer_does_not_fold_the_form_in_use(page, base_url, fake, act):
    answer_months(fake)
    hold(page, 'cmd === "games" && args.month')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#btn-change")
    page.click("#month-prev")
    page.wait_for_function("() => held.length === 1")
    page.click("#btn-change")
    if act == "type":
        page.keyboard.type("gam")
    page.evaluate("release()")
    page.wait_for_selector("[data-id='11']")
    assert page.is_visible("#username")
    assert page.evaluate("document.activeElement.id") == "username"
    page.fill("#username", "gamma")
    page.keyboard.press("Enter")
    page.wait_for_selector("#btn-change")  # its own answer folds it


def test_a_name_typed_during_a_search_stays_open(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_function("() => held.length === 1")
    page.fill("#username", "gam")
    page.evaluate("release()")
    page.wait_for_selector(".game")
    assert page.is_visible("#username")


@pytest.mark.parametrize("start", ["#btn-search", ".recent-open"])
def test_the_fold_hands_the_keyboard_to_change(page, base_url, fake, start):
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    answer_months(fake)
    open_list(page, base_url, fake)
    page.fill("#username", "alpha")
    page.press(start, "Enter")
    page.wait_for_selector(".game")
    settle(page)
    assert page.evaluate("document.activeElement.id") == "btn-change"


@wide
def test_a_failed_search_opens_the_form(page, base_url, fake):
    show_games(page, base_url, fake, card(1))

    def nobody(args):
        raise CoreError("error.user_not_found")
    fake.answers["games"] = nobody
    search(page, "nobody")
    page.wait_for_selector("#status >> text=Utente non trovato.")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.is_visible("#username") and page.is_hidden("#account")


@wide
def test_the_months_wait_for_the_new_account(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games" && args.username === "gamma"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game")
    search(page, "gamma")
    assert all(page.is_disabled(control) for control in ("#month-prev", "#month", "#month-next"))
    page.wait_for_function("() => held.length === 1")
    page.evaluate("release()")
    page.wait_for_selector(".game")
    assert page.is_enabled("#month-prev") and page.is_enabled("#month")


def test_a_list_that_waits_for_the_recents_gives_way_to_a_newer_search(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    page.wait_for_function("() => shown === null")
    fake.answers["recent_accounts"] = HOLD
    search(page)
    page.wait_for_function("() => fakeHeld.recent_accounts")  # the list has answered and is not on screen yet
    fake.answers["games"] = HOLD
    search(page, "gamma")
    page.evaluate("fakeHeld.recent_accounts[0].resolve([])")
    settle(page)
    assert page.locator(".game").count() == 0
    assert page.inner_text("#status") == "Scarico le partite..."


@pytest.mark.parametrize("time_control, text", [
    ("60", "1 min"), ("90", "1,5 min"), ("90+1", "1,5 + 1"), ("180+2", "3 + 2"), ("30", "30 s"), ("15+1", "15 s + 1")])
def test_time_controls_in_words(page, base_url, fake, time_control, text):
    show_games(page, base_url, fake, card(1, time_control=time_control))
    assert page.inner_text(".about") == f"24 dic · {text}"


@pytest.mark.parametrize("page", [DESKTOP, (1920, 1080)], indirect=True, ids=["1440x900", "1920x1080"])
def test_on_windows_the_page_scrolls_under_the_bar(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(number) for number in range(1, 21)])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game >> nth=19")
    assert page.evaluate("document.scrollingElement.scrollHeight - innerHeight") == 0  # no scroll bar beside the X
    page.locator("#found-title").click()
    page.keyboard.press("PageDown")
    page.wait_for_function("() => document.querySelector('main').scrollTop > 200")
    page.keyboard.press("Home")
    page.wait_for_function("() => document.querySelector('main').scrollTop === 0")
    page.mouse.move(20, 500)  # beside the list: the whole window scrolls
    page.mouse.wheel(0, 300)
    page.wait_for_function("() => document.querySelector('main').scrollTop > 200")
    page.reload()
    page.wait_for_selector("#recents", state="attached")
    assert page.evaluate("document.activeElement.tagName") == "MAIN"  # the keys scroll it without a click


@pytest.mark.parametrize("page", [PHONE], indirect=True, ids=["390x844"])
def test_a_new_name_takes_the_place_of_the_old_one(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    search(page)
    page.click("#btn-change")
    page.keyboard.type("gamma")
    page.keyboard.press("Enter")
    page.wait_for_selector("#btn-change")
    assert [args["username"] for args in asked(fake, "games")] == ["alpha", "gamma"]


@pytest.mark.parametrize("page", [PHONE], indirect=True, ids=["390x844"])
def test_on_a_phone_the_error_comes_into_view(page, base_url, fake):
    def games(args):
        raise CoreError("error.user_not_found")
    fake.answers["games"] = games
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": f"alpha{number}"} for number in range(6)]
    open_list(page, base_url, fake)
    page.wait_for_selector(".recent-open >> nth=5")
    search(page, "nobody")
    page.wait_for_selector("#status >> text=Utente non trovato.")
    top, height = page.evaluate("(({ top, bottom }) => [top, innerHeight - bottom])(byId('status').getBoundingClientRect())")
    assert top > 0 and height > 0


@pytest.mark.parametrize("android", [True, False])
def test_on_android_nothing_covers_the_keyboard_or_the_answer(page, base_url, fake, android):
    if android:
        page.add_init_script("window.android = { fontScale: () => 1, setTheme() {} };")
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    fake.answers["games"] = HOLD
    open_list(page, base_url, fake)
    page.wait_for_selector(".recent-open")
    assert page.evaluate("byId('username').list?.options.length") == (None if android else 1)
    page.fill("#username", "gamma")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == ("" if android else "username")  # without focus the keyboard goes


def test_a_new_version_is_told_above_the_list(page, base_url, fake):
    fake.answers.update(new_version="2.1.0", open_site=None)
    open_list(page, base_url, fake)
    news = page.locator("#news")
    expect(news).to_contain_text("È uscita la versione 2.1.0.")
    news.get_by_role("button", name="Scarica").click()
    assert asked(fake, "open_site") == [{"lang": "it", "privacy": False}]
    choose_lang(page, "en")
    expect(news).to_contain_text("Version 2.1.0 is out.")
    news.get_by_role("button", name="Download").click()
    assert asked(fake, "open_site")[1:] == [{"lang": "en", "privacy": False}]

    news.get_by_role("button", name="Hide this notice").click()
    expect(news).to_be_hidden()
    expect(page.locator("#games")).to_be_focused()  # the button is gone: the keyboard goes on from the page
    page.reload()
    page.wait_for_timeout(300)
    expect(news).to_be_hidden()
    fake.answers["new_version"] = "2.2.0"  # the one after is told again
    page.reload()
    expect(news).to_contain_text("2.2.0")


@pytest.mark.parametrize("page, shown", [(PHONE, False), (SIDEWAYS, False), (DESKTOP, True)], indirect=["page"], ids=["390x844", "844x360", "1440x900"])
def test_the_list_ends_with_the_feedback_where_there_is_no_drawer(page, base_url, fake, shown):
    fake.answers["give_feedback"] = None
    answer_months(fake)
    open_list(page, base_url, fake)
    search(page)
    expect(page.locator(".game")).to_have_count(1)
    button = page.locator("#games > :last-child")
    expect(button).to_have_text("Dammi un feedback")
    assert button.is_visible() == shown
    if shown:
        assert button.bounding_box()["y"] > page.locator("#found").bounding_box()["y"]
        button.click()
        page.wait_for_timeout(200)
        assert len(asked(fake, "give_feedback")) == 1


def test_a_browser_that_does_not_open_says_the_address(page, base_url, fake):
    def open_site(args):
        raise CoreError("error.browser", url="https://example.test/")
    fake.answers.update(new_version="2.1.0", open_site=open_site)
    open_list(page, base_url, fake)
    page.click("#news button:text-is('Scarica')")
    expect(page.locator("#status")).to_contain_text("https://example.test/")


def test_no_news_when_there_are_none_or_the_library_fails(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)

    def new_version(args):
        raise CoreError("error.storage", detail="locked")
    for answer in (None, new_version):
        fake.answers["new_version"] = answer
        come_back(page)
        expect(page.locator(".game")).to_have_count(1)
        expect(page.locator("#news")).to_be_hidden()
        expect(page.locator("#status .notice")).to_have_count(0)


def told(known=None, site=None):
    """What `new_version` answers from what the app knows, and after asking the site."""
    return lambda args: site if args["ask"] else known


def places(page):
    """Where the buttons of the page are, but for those of the notice."""
    return page.locator("button:visible").evaluate_all(
        "all => all.filter((el) => !el.closest('#news')).map((el) => JSON.stringify(el.getBoundingClientRect()))")


@pytest.mark.parametrize("scrolled", [False, True], ids=["top", "scrolled"])
@pytest.mark.parametrize("page", [PHONE, SIDEWAYS, DESKTOP], indirect=True, ids=["390x844", "844x360", "1440x900"])
def test_the_site_tells_a_version_without_moving_the_page(page, base_url, fake, scrolled):
    page.add_init_script("""localStorage.setItem("chessreview.last", JSON.stringify({ id: 1, account: "alpha", ply: 12 }));
        window.announced = []; Element.prototype.ariaNotify = (text) => announced.push(text);""")
    fake.answers.update(new_version=told(site=HOLD), games=month_list(games=[card(i) for i in range(1, 21)]),
                        game={**card(), "pgn": ""},
                        game_details=lambda args: [{"id": i, "opening": None, "accuracy": {"white": 86.3, "black": 71.8}}
                                                   for i in args["ids"]])
    open_list(page, base_url, fake)
    come_back(page)
    expect(page.locator(".game")).to_have_count(20)  # the site has not answered yet
    expect(page.locator("#last-review dd").first).to_have_text("86,3")
    page.wait_for_timeout(200)
    if scrolled:
        page.locator(".game").nth(10).scroll_into_view_if_needed()
    before = places(page)
    page.evaluate("fakeHeld.new_version.at(-1).resolve('2.1.0')")
    news = page.locator("#news")
    expect(news).to_contain_text("È uscita la versione 2.1.0.")
    expect(news).to_be_in_viewport(ratio=1)
    assert places(page) == before
    assert page.evaluate("announced") == ["È uscita la versione 2.1.0."]
    news.get_by_role("button", name="Nascondi l'avviso").click()
    expect(news).to_be_hidden()
    assert places(page) == before


def test_the_site_corrects_the_version_already_told(page, base_url, fake):
    fake.answers["new_version"] = told("2.1.0", HOLD)
    open_list(page, base_url, fake)
    news = page.locator("#news")
    expect(news).to_contain_text("2.1.0")
    box = news.bounding_box()
    page.evaluate("fakeHeld.new_version[0].resolve('2.2.0')")
    expect(news).to_contain_text("2.2.0")
    assert news.bounding_box() == box


def test_a_hidden_version_is_not_told_again_by_the_site(page, base_url, fake):
    fake.answers["new_version"] = told("2.1.0", HOLD)
    open_list(page, base_url, fake)
    news = page.locator("#news")
    news.get_by_role("button", name="Nascondi l'avviso").click()
    page.evaluate("fakeHeld.new_version[0].resolve('2.1.0')")
    page.wait_for_timeout(200)
    expect(news).to_be_hidden()
    fake.answers["new_version"] = told("2.1.0", "2.1.0")
    page.reload()
    page.wait_for_timeout(300)
    expect(news).to_be_hidden()


def test_the_app_back_in_front_asks_the_site_again(page, base_url, fake):
    fake.answers["new_version"] = told()
    open_list(page, base_url, fake)
    page.wait_for_timeout(300)
    assert asked(fake, "new_version") == [{"ask": False}, {"ask": True}]
    fake.answers["new_version"] = told(site="2.1.0")
    for state, times in (("hidden", 2), ("visible", 3)):  # as when the app goes to the background, and back
        page.evaluate("""state => {
            Object.defineProperties(document, { visibilityState: { value: state, configurable: true },
                                                hidden: { value: state === "hidden", configurable: true } });
            document.dispatchEvent(new Event("visibilitychange"));
        }""", state)
        page.wait_for_timeout(200)
        assert len(asked(fake, "new_version")) == times
    expect(page.locator("#news")).to_contain_text("2.1.0")
    page.evaluate("dispatchEvent(new Event('focus'))")  # all that a window of Windows says when it is back
    page.wait_for_timeout(200)
    assert len(asked(fake, "new_version")) == 4


def test_the_news_come_before_what_is_under_them(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    fake.answers["new_version"] = HOLD
    fake.calls.clear()
    come_back(page)
    page.wait_for_function("() => fakeHeld.new_version")
    page.wait_for_timeout(200)
    assert not asked(fake, "games")
    expect(page.locator("#account-name")).to_have_text("alpha")  # the account is back at once
    expect(page.locator("#month")).to_have_value("2026-12")
    page.evaluate("fakeHeld.new_version[0].resolve('2.1.0')")
    expect(page.locator(".game")).to_have_count(1)
    expect(page.locator("#news")).to_be_visible()


ON_ANDROID = """window.android = { fontScale: () => 1, setTheme() {}, system: () => "Android 16, Google Pixel 7a", lastExit: () => %s };"""


def crash_panel(page, base_url, fake, last_exit=None):
    if last_exit:
        page.add_init_script(ON_ANDROID % last_exit)
    open_list(page, base_url, fake)
    return page.locator("#crash-dialog")


def once(value):
    """The core tells a crash to the first page that asks."""
    left = [value]
    return lambda args: left.pop() if left else None


@pytest.mark.parametrize("page", [PHONE, DESKTOP], indirect=True, ids=["390x844", "1440x900"])
def test_a_crash_can_be_reported(page, base_url, fake):
    fake.answers.update(last_crash=once("moves.rs:12: no board"), report_crash=None, open_site=None)
    panel = crash_panel(page, base_url, fake)
    expect(panel).to_contain_text("L'app si era chiusa all'improvviso")
    expect(panel).to_contain_text("Si apre un modulo di Tally, che riceve subito versione, dispositivo ed errore.")
    panel.get_by_role("button", name="Privacy").click()  # before Tally gets anything
    assert asked(fake, "open_site") == [{"lang": "it", "privacy": True}]
    expect(panel).to_be_visible()
    panel.get_by_role("button", name="Segnala").click()
    expect(panel).to_be_hidden()
    page.wait_for_timeout(200)
    [report] = asked(fake, "report_crash")
    assert report["error"] == "moves.rs:12: no board"
    assert report["system"].startswith("Windows")


@pytest.mark.parametrize("lang, button", [("it", "Segnala"), ("en", "Report")])
def test_the_form_opens_in_the_language_of_the_app(page, base_url, fake, lang, button):
    page.add_init_script(f'localStorage.setItem("chessreview.lang", "{lang}");')
    fake.answers.update(last_crash=once("moves.rs:12: no board"), report_crash=None)
    crash_panel(page, base_url, fake).get_by_role("button", name=button).click()
    page.wait_for_timeout(200)
    assert [report["lang"] for report in asked(fake, "report_crash")] == [lang]


def test_a_report_without_a_browser_says_the_address(page, base_url, fake):
    def report_crash(args):
        raise CoreError("error.browser", url="https://example.test/")
    fake.answers.update(last_crash=once("moves.rs:12: no board"), report_crash=report_crash)
    crash_panel(page, base_url, fake).get_by_role("button", name="Segnala").click()
    expect(page.locator("#status")).to_contain_text("https://example.test/")


def test_no_thanks_closes_it_for_good(page, base_url, fake):
    fake.answers["last_crash"] = once("moves.rs:12: no board")
    panel = crash_panel(page, base_url, fake)
    panel.get_by_role("button", name="No, grazie").click()
    expect(panel).to_be_hidden()
    page.reload()
    expect(page.locator("#btn-menu")).to_be_visible()
    page.wait_for_timeout(300)
    expect(panel).to_have_count(0)
    assert not asked(fake, "report_crash")


@pytest.mark.parametrize("last_exit, file, error", [
    ("''", "a.rs:1: survived", None),  # the system knows that it did not crash
    ("''", None, None),
    ("'native crash'", None, "native crash"),
    ("'native crash'", "a.rs:1: no board", "a.rs:1: no board; native crash"),
    ("null", "a.rs:1: no board", "a.rs:1: no board"),  # Android 10 does not say: the file does
    ("undefined", "a.rs:1: no board", "a.rs:1: no board"),
    ("null", None, None),
])
def test_the_system_has_the_last_word(page, base_url, fake, last_exit, file, error):
    fake.answers.update(last_crash=once(file), report_crash=None)
    panel = crash_panel(page, base_url, fake, last_exit)
    if error is None:
        page.wait_for_timeout(400)
        expect(panel).to_have_count(0)
        return
    panel.get_by_role("button", name="Segnala").click()
    page.wait_for_timeout(200)
    assert asked(fake, "report_crash") == [{"lang": "it", "system": "Android 16, Google Pixel 7a", "error": error}]


def test_the_first_time_comes_first(page, base_url, fake):
    fake.answers["last_crash"] = once("moves.rs:12: no board")
    page.add_init_script(ON_ANDROID % "(window.exits = (window.exits ?? 0) + 1, '')")
    open_first_time(page, base_url, fake)
    page.wait_for_timeout(300)
    expect(page.locator("dialog[open]")).to_have_count(1)
    expect(page.locator("#crash-dialog")).to_have_count(0)
    assert page.evaluate("window.exits") == 1  # Android starts counting from the first time


@pytest.mark.parametrize("panel", ["welcome-dialog", "crash-dialog"])
def test_a_panel_that_opens_by_itself_has_no_button_chosen(page, base_url, fake, panel):
    fake.answers["last_crash"] = "moves.rs:12: no board"
    (open_first_time if panel == "welcome-dialog" else open_list)(page, base_url, fake)
    expect(page.locator(f"#{panel}")).to_be_focused()
    expect(page.locator(f"#{panel}")).to_have_css("outline-style", "none")
    page.keyboard.press("Tab")
    expect(page.locator(f"#{panel} .sheet-close")).to_be_focused()


def test_the_news_wait_for_the_accounts_above_them(page, base_url, fake):
    fake.answers.update(new_version="2.1.0", recent_accounts=HOLD)
    open_list(page, base_url, fake)
    page.wait_for_function("() => fakeHeld.recent_accounts")
    page.wait_for_timeout(200)
    expect(page.locator("#news")).to_be_hidden()
    page.evaluate("fakeHeld.recent_accounts[0].resolve([{ site: 'lichess', name: 'beta' }])")
    expect(page.locator("#news")).to_be_visible()
    expect(page.locator("#site-lichess")).to_be_checked()


def test_a_search_made_while_the_page_opens_wins(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    fake.answers["new_version"] = HOLD
    come_back(page)
    page.wait_for_function("() => fakeHeld.new_version")
    page.click("#btn-change")
    search(page, "gamma")
    expect(page.locator("#account-name")).to_have_text("gamma")
    page.evaluate("fakeHeld.new_version[0].resolve(null)")
    page.wait_for_timeout(300)
    expect(page.locator("#account-name")).to_have_text("gamma")
    assert [args["username"] for args in asked(fake, "games")] == ["gamma"]
