"""The list of games: account, month, players and errors, on the fake core."""
import datetime

from tests.ui.conftest import AVATARS, CoreError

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


def search(page, name="alpha"):
    page.fill("#username", name)
    page.click("#btn-search")


def asked(fake, command):
    return [args for name, args in fake.calls if name == command]


def test_search_shows_the_month_and_its_games(page, base_url, fake):
    fake.answers["games"] = month_list(games=[
        card(1), card(2, "gamma", "alpha", user_color="black", result="loss", time_control="180+2")])
    open_list(page, base_url, fake)
    search(page, "  Alpha ")
    page.wait_for_selector(".game-card >> nth=1")
    assert asked(fake, "games") == [{"site": "chesscom", "username": "Alpha", "month": None}]
    assert page.inner_text("#month-label") == "dicembre 2026"
    first, second = page.locator(".game-card").all_inner_texts()
    assert "24 dic · 10+0" in first and "Vittoria" in first and "(1510)" in first
    assert "3+2" in second and "Sconfitta" in second
    assert "2 partite per alpha" in page.inner_text("#status")
    assert page.locator("#period-notice").count() == 0
    assert page.evaluate("JSON.parse(sessionStorage.list)") == {
        "site": "chesscom", "username": "alpha", "month": "2026-12"}


def test_a_game_opens_the_review(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(7)])
    open_list(page, base_url, fake)
    page.route(f"{base_url}/review.html", lambda route: route.fulfill(body="<title>stub</title>"))
    search(page)
    page.click(".game-card")
    page.wait_for_url("**/review.html")
    assert page.evaluate("JSON.parse(sessionStorage.review)") == {"id": 7, "account": "alpha", "depth": 15}


def test_month_arrows_stop_at_the_first_and_the_running_month(page, base_url, fake):
    page.clock.set_fixed_time(datetime.datetime(2030, 3, 1, 0, 30))  # the running month is the core's
    answer_months(fake)
    open_list(page, base_url, fake)
    assert not page.is_visible("#month-prev")
    search(page)
    page.wait_for_selector(".game-card")
    assert page.is_disabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='11']")
    assert page.inner_text("#month-label") == "novembre 2026"
    assert page.is_enabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='10']")
    assert page.is_disabled("#month-prev")
    page.click("#month-next")
    page.wait_for_selector(".game-card[data-id='11']")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-11", "2026-10", "2026-11"]
    assert page.get_attribute("#month-prev", "aria-label") == "Mese precedente"
    assert page.get_attribute("#month-next", "aria-label") == "Mese successivo"


def test_an_empty_month_says_so(page, base_url, fake):
    fake.answers["games"] = month_list(games=[])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#status >> text=Nessuna partita in questo mese.")
    assert page.locator(".game-card").count() == 0
    assert page.is_visible("#month-prev")


def test_a_recent_account_starts_the_search(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "lichess", "name": "gamma"}, {"site": "chesscom", "name": "alpha"}]
    answer_months(fake)
    open_list(page, base_url, fake)
    page.wait_for_selector("#site-lichess:checked", state="attached")
    page.click(".recent-open >> text=alpha")
    page.wait_for_selector(".game-card")
    assert asked(fake, "games") == [{"site": "chesscom", "username": "alpha", "month": None}]
    assert page.input_value("#username") == "alpha"
    assert page.is_checked("#site-chesscom")


def test_removing_a_recent_account(page, base_url, fake):
    accounts = [{"site": "chesscom", "name": "alpha"}, {"site": "lichess", "name": "gamma"}]
    fake.answers["recent_accounts"] = lambda args: list(accounts)
    fake.answers["forget_account"] = lambda args: accounts.remove(args)
    open_list(page, base_url, fake)
    page.click("button[aria-label='Rimuovi alpha']")
    page.wait_for_selector("#recent-list >> text=alpha", state="detached")
    assert asked(fake, "forget_account") == [{"site": "chesscom", "name": "alpha"}]
    assert page.locator(".recent-chip").count() == 1
    assert not asked(fake, "games")


def test_recents_name_the_site(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "lichess", "name": "gamma"}, {"site": "chesscom", "name": "alpha"}]
    open_list(page, base_url, fake)
    page.wait_for_selector(".recent-chip")
    assert page.locator(".recent-open").all_inner_texts() == ["gamma · Lichess", "alpha · Chess.com"]


def test_a_saved_copy_shows_the_reason(page, base_url, fake):
    fake.answers["games"] = month_list(notice={"key": "error.site", "params": {"status": 503}})
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card")
    assert page.inner_text("#status .alert-warning") == \
        "Il sito ha risposto con un errore (503). Mostro le partite già salvate."


def test_errors_speak_the_chosen_language(page, base_url, fake):
    def games(args):
        raise CoreError("error.too_many_requests", seconds=42)
    fake.answers["games"] = games
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector("#status >> text=Troppe richieste: riprova fra 42 secondi.")
    assert not page.is_visible("#month-prev")
    with page.expect_navigation():  # the page reloads to translate itself
        page.select_option("#lang-select", "en")
    search(page)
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
    page.wait_for_selector(".game-card[data-id='12']")
    page.click("#month-prev")
    page.wait_for_function("() => held.length === 1")  # November is asked and does not answer
    page.click("#month-prev")
    page.evaluate("release()")  # it answers before October is even asked
    settle(page)
    assert page.locator(".game-card").count() == 0
    page.wait_for_selector(".game-card[data-id='10']")
    assert page.inner_text("#month-label") == "ottobre 2026"


def test_quick_arrow_taps_ask_only_for_the_last_month(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card")
    page.click("#month-prev")
    assert page.inner_text("#month-label") == "novembre 2026"  # at once, with the wait on screen
    assert page.inner_text("#status") == "Scarico le partite..."
    assert page.locator(".game-card").count() == 0
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='10']")
    assert [args["month"] for args in asked(fake, "games")] == [None, "2026-10"]


def test_the_month_in_flight_is_not_asked_twice(page, base_url, fake):
    answer_months(fake)
    hold(page, 'cmd === "games" && args.month === "2026-11"')
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card")
    page.click("#month-prev")
    page.wait_for_function("() => held.length === 1")
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='10']")
    page.click("#month-next")
    settle(page, 500)
    page.evaluate("release()")
    page.wait_for_selector(".game-card[data-id='11']")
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
    page.wait_for_selector(".game-card")
    assert len(asked(fake, "games")) == 1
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
    page.wait_for_selector("#status .alert-danger >> text=Nessuna connessione")
    assert page.inner_text("#month-label") == "dicembre 2026"
    assert page.is_disabled("#month-next") and page.is_enabled("#month-prev")
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='11']")
    assert asked(fake, "games")[-1] == {"site": "chesscom", "username": "alpha", "month": "2026-11"}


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
    page.wait_for_selector(".game-card[data-id='11']")
    page.evaluate("release()")
    settle(page, 200)
    assert len(asked(fake, "players")) == 1


def test_correspondence_time_controls_are_translated(page, base_url, fake):
    fake.answers["games"] = month_list(games=[
        card(1, time_class="daily", time_control="1/259200"),
        card(2, time_class="correspondence", time_control="")])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card >> nth=1")
    dates = page.locator(".game-card p >> text=24 dic").all_inner_texts()
    assert dates == ["24 dic · Corrispondenza 3 g", "24 dic · Corrispondenza"]
    page.select_option("#lang-select", "en")
    page.wait_for_selector(".game-card >> text=Daily 3d")
    assert "Daily\n" in page.inner_text(".game-card >> nth=1")


def test_a_library_failure_is_said(page, base_url, fake):
    def fail(args):
        raise CoreError("error.storage", detail="locked")
    fake.answers["recent_accounts"] = fail
    open_list(page, base_url, fake)
    page.wait_for_selector("#status .alert-danger >> text=Errore nell'archivio dell'app: locked")
    assert "Nessuna ricerca recente" not in page.inner_text("#recent-list")
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    fake.answers["forget_account"] = fail
    page.reload()
    page.click(".recent-remove")
    page.wait_for_selector("#status .alert-danger >> text=locked")
    assert page.locator(".recent-chip").count() == 1


def test_the_keyboard_keeps_an_arrow(page, base_url, fake):
    answer_months(fake)
    open_list(page, base_url, fake)
    assert page.get_attribute("[role=group]", "aria-label") == "Sito"
    search(page)
    page.wait_for_selector(".game-card")
    page.focus("#month-prev")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.wait_for_selector(".game-card[data-id='10']")
    assert page.evaluate("document.activeElement.id") == "month-next"


def test_names_with_html_stay_text(page, base_url, fake):
    evil = '<img src=x onerror="alert(1)">'
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": evil}]
    fake.answers["games"] = month_list(username=evil, games=[card(
        white=evil, black_country=None, black_avatar=None, black='"><b>beta</b>', time_control="", time_class=evil)])
    fake.answers["players"] = [{"name": '"><b>beta</b>', "country": "<b>", "avatar": "javascript:alert(1)"}]
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card")
    assert page.locator(".game-card .name").all_inner_texts() == [evil, '"><b>beta</b>']
    assert evil in page.inner_text(".game-card .card-text >> nth=0")
    assert evil in page.inner_text("#status") and evil in page.inner_text(".recent-open")
    assert page.locator("#games-wrapper img, #status img, #recent-list img, #games-wrapper b").count() == 0


def test_countries_and_avatars_arrive_later(page, base_url, fake):
    unknown = dict(white_country=None, white_avatar=None, black_country=None, black_avatar=None)
    fake.answers["games"] = month_list(games=[card(1, **unknown), card(2, "gamma", "Alpha", **unknown)])
    # one name per request, as Chess.com answers
    fake.answers["players"] = lambda args: [{"name": args["names"][0], "country": "IT",
                                             "avatar": "data:image/gif;base64,R0lGODlhAQABAAAAACw="}]
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card >> nth=1")
    page.wait_for_function("() => [...document.querySelectorAll('.player-line .flag')]"
                           ".every((flag) => flag.textContent === '\\u{1F1EE}\\u{1F1F9}')")
    assert [args["names"] for args in asked(fake, "players")] == [["alpha", "beta", "gamma"], ["beta", "gamma"], ["gamma"]]
    assert page.locator(".player-line img").count() == 0  # only https avatars


def test_an_https_avatar_is_shown(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(white_country=None, white_avatar=None)])
    fake.answers["players"] = [{"name": "alpha", "country": "IT", "avatar": f"{AVATARS}a.png"}]
    page.add_init_script("""new MutationObserver(() => {
        const img = document.querySelector("img.card-avatar");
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
    page.wait_for_selector(".game-card")
    page.wait_for_timeout(200)
    assert len(asked(fake, "players")) == 1
    assert "1 partite" in page.inner_text("#status")


def test_a_broken_avatar_leaves_the_initial(page, base_url, fake):
    fake.answers["games"] = month_list(games=[card(white_avatar=f"{AVATARS}a.png")])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card span.card-avatar-fallback >> nth=1")
    assert page.locator(".game-card img").count() == 0
    assert page.inner_text(".card-avatar >> nth=0").upper() == "A"


def test_coming_back_restores_account_and_month(page, base_url, fake):
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": "alpha"}]
    answer_months(fake)
    open_list(page, base_url, fake)
    page.click("label[for=site-lichess]")
    search(page, "gamma")
    page.wait_for_selector(".game-card")
    page.click("#month-prev")
    page.wait_for_selector(".game-card[data-id='11']")
    page.goto(f"{base_url}/index.html")
    page.wait_for_selector(".game-card[data-id='11']")
    assert asked(fake, "games")[-1] == {"site": "lichess", "username": "gamma", "month": "2026-11"}
    assert page.input_value("#username") == "gamma"
    assert page.is_checked("#site-lichess")
    assert page.inner_text("#month-label") == "novembre 2026"


def test_the_page_fits_a_phone(page, base_url, fake):
    long = "Abcdefghij" * 3
    fake.answers["recent_accounts"] = [{"site": "chesscom", "name": long}, {"site": "lichess", "name": "gamma"}]
    fake.answers["games"] = month_list(username=long, games=[card(white=long, black=long)])
    open_list(page, base_url, fake)
    search(page, long)
    page.wait_for_selector(".game-card")
    page.wait_for_selector(".recent-chip")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    targets = page.evaluate("""() => [...document.querySelectorAll(".btn, #username, #lang-select")]
        .filter((el) => el.offsetParent)
        .map((el) => [el.textContent.trim() || el.id, el.getBoundingClientRect()])
        .filter(([, box]) => box.width < 44 || box.height < 44)
        .map(([name]) => name)""")
    assert targets == []
    assert page.locator("#btn-search").bounding_box()["height"] <= 48  # the label stays on one line


def test_lichess_search(page, base_url, fake):
    fake.answers["games"] = month_list(site="lichess", games=[card(site="lichess")])
    open_list(page, base_url, fake)
    assert page.is_checked("#site-chesscom")
    page.click("label[for=site-lichess]")
    search(page)
    page.wait_for_selector(".game-card")
    assert asked(fake, "games") == [{"site": "lichess", "username": "alpha", "month": None}]


def test_a_computer_opponent_has_a_translated_name(page, base_url, fake):
    fake.answers["games"] = month_list(site="lichess", games=[card(
        site="lichess", black="Stockfish livello 3", black_ai=3, black_rating=None)])
    open_list(page, base_url, fake)
    search(page)
    page.wait_for_selector(".game-card")
    assert page.inner_text(".game-card .name >> nth=1") == "Stockfish livello 3"
    page.select_option("#lang-select", "en")
    page.wait_for_selector(".game-card .name >> text=Stockfish level 3")
    assert not asked(fake, "players")
