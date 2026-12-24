mod common;

use std::collections::VecDeque;
use std::io::{self, BufRead, BufReader, Cursor, Read, Write};
use std::net::TcpListener;
use std::sync::{Arc, Mutex, mpsc};
use std::thread;
use std::time::Duration;

use review_core::ByColor;
use review_core::archive::{ArchiveError, MonthList, month_games};
use review_core::dates::Month;
use review_core::library::{Library, Player, Side, Site, SiteGame, StoredGame, Winner};
use review_core::sites::lichess::chesscom_rating;
use review_core::sites::online::UreqHttp;
use review_core::sites::{Hint, Http, HttpRequest, HttpResponse, MonthFetch, SiteError, Sites};
use serde_json::{Value, json};

const HOUR: i64 = 3600;
const API: &str = "https://api.chess.com/pub/player";

/// Status, ETag and body, or no answer at all.
type Answer = Result<(u16, Option<&'static str>, String), String>;

/// Answers from a list and records what it was asked.
#[derive(Clone, Default)]
struct Fake {
    answers: Arc<Mutex<VecDeque<Answer>>>,
    requests: Arc<Mutex<Vec<HttpRequest>>>,
}

impl Fake {
    fn push(&self, answer: Answer) {
        self.answers.lock().unwrap().push_back(answer);
    }

    fn ok(&self, body: &str) {
        self.push(Ok((200, None, body.to_string())));
    }

    fn status(&self, status: u16) {
        self.push(Ok((status, None, String::new())));
    }

    fn offline(&self) {
        self.push(Err("no route".to_string()));
    }

    /// The URLs asked since the last call.
    fn urls(&self) -> Vec<String> {
        let mut requests = self.requests.lock().unwrap();
        requests.drain(..).map(|r| r.url).collect()
    }
}

impl Http for Fake {
    fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String> {
        self.requests.lock().unwrap().push(request.clone());
        let answer = self.answers.lock().unwrap().pop_front();
        let (status, etag, body) =
            answer.unwrap_or_else(|| panic!("unexpected request: {}", request.url))?;
        Ok(HttpResponse {
            status,
            etag: etag.map(str::to_string),
            body: Box::new(Cursor::new(body.into_bytes())),
        })
    }
}

fn setup() -> (Fake, Sites) {
    let fake = Fake::default();
    (fake.clone(), Sites::new(Box::new(fake)))
}

fn library(name: &str) -> Library {
    Library::open(&common::temp_db(name)).unwrap()
}

fn month(text: &str) -> Month {
    text.parse().unwrap()
}

fn game(id: &str, white: &str, black: &str, white_result: &str, black_result: &str) -> String {
    format!(
        r#"{{"url":"https://example.org/game/{id}","pgn":"1. e4 *","end_time":1000,
        "time_class":"blitz","time_control":"180+2","rules":"chess",
        "white":{{"username":"{white}","rating":1200,"result":"{white_result}"}},
        "black":{{"username":"{black}","rating":1300,"result":"{black_result}"}}}}"#
    )
}

fn games(list: &[String]) -> String {
    format!(r#"{{"games":[{}]}}"#, list.join(","))
}

fn archives(months: &[&str]) -> String {
    let urls: Vec<String> = months
        .iter()
        .map(|m| format!(r#""{API}/alpha/games/{}""#, m.replace('-', "/")))
        .collect();
    format!(r#"{{"archives":[{}]}}"#, urls.join(","))
}

fn ids(list: &MonthList) -> Vec<&str> {
    list.games
        .iter()
        .map(|g| g.game.site_id.rsplit('/').next().unwrap())
        .collect()
}

fn recents(library: &Library) -> Vec<String> {
    let accounts = library.recent_accounts().unwrap();
    accounts.into_iter().map(|a| a.name).collect()
}

fn ask(
    library: &mut Library,
    sites: &Sites,
    name: &str,
    of: Option<&str>,
    now: i64,
) -> Result<MonthList, ArchiveError> {
    month_games(
        library,
        sites,
        Site::ChessCom,
        name,
        of.map(month),
        false,
        now,
    )
}

#[test]
fn test_chesscom_month() {
    let (fake, sites) = setup();
    let variant = game("v", "alpha", "beta", "win", "resigned")
        .replace(r#""rules":"chess""#, r#""rules":"chess960""#);
    let unfinished =
        game("n", "alpha", "beta", "win", "resigned").replace(r#""pgn":"1. e4 *","#, "");
    let no_rules = game("b", "beta", "alpha", "resigned", "win").replace(r#""rules":"chess","#, "");
    let body = games(&[
        game("w", "alpha", "beta", "win", "resigned"),
        variant,
        unfinished,
        no_rules,
        game("d", "alpha", "gamma", "agreed", "agreed"),
    ]);
    fake.push(Ok((200, Some("W/\"1\""), body)));

    let fetch = sites
        .month(
            Site::ChessCom,
            " Alpha ",
            month("2026-03"),
            &Hint::default(),
            0,
        )
        .unwrap();
    let MonthFetch::Games {
        games,
        etag,
        ongoing,
    } = fetch
    else {
        panic!("{fetch:?}");
    };
    assert_eq!(fake.urls(), [format!("{API}/alpha/games/2026/03")]);
    assert_eq!(etag.as_deref(), Some("W/\"1\""));
    assert!(!ongoing);
    let winners: Vec<Winner> = games.iter().map(|g| g.winner).collect();
    assert_eq!(winners, [Winner::White, Winner::Black, Winner::Draw]);
    let first = &games[0];
    assert_eq!(first.site_id, "https://example.org/game/w");
    assert_eq!(first.month, month("2026-03"));
    assert_eq!((first.started_ms, first.ended_at), (None, 1000));
    assert_eq!(
        (first.white.name.as_str(), first.white.rating),
        ("alpha", Some(1200))
    );
    assert_eq!(
        (first.black.name.as_str(), first.black.rating),
        ("beta", Some(1300))
    );
    assert_eq!(first.white.ai_level, None);
    assert_eq!(
        (first.time_class.as_str(), first.time_control.as_str()),
        ("blitz", "180+2")
    );
    assert_eq!(first.pgn, "1. e4 *");
}

#[test]
fn test_chesscom_players() {
    let (fake, sites) = setup();
    let player = |name: &str, country: &str, avatar: &str| Player {
        name: name.to_string(),
        country: country.to_string(),
        avatar: avatar.to_string(),
    };
    let ask = |names: &[&str]| {
        let names: Vec<String> = names.iter().map(|n| n.to_string()).collect();
        sites.players(Site::ChessCom, &names, 0).unwrap()
    };

    fake.ok(
        r#"{"country":"https://api.chess.com/pub/country/IT","avatar":"https://example.org/a.png"}"#,
    );
    // one name per request
    assert_eq!(
        ask(&["Alpha", "beta"]),
        [player("Alpha", "IT", "https://example.org/a.png")]
    );
    assert_eq!(fake.urls(), [format!("{API}/alpha")]);

    fake.ok(r#"{"country":"https://api.chess.com/pub/country/us"}"#);
    assert_eq!(ask(&["beta"]), [player("beta", "US", "")]);

    fake.status(404);
    assert_eq!(ask(&["gamma"]), [player("gamma", "", "")]);

    // a closed account, and a profile with nothing in it: the names after them are still asked
    fake.status(410);
    assert_eq!(ask(&["gamma"]), [player("gamma", "", "")]);
    fake.ok(r#"{"country":null,"avatar":null}"#);
    assert_eq!(ask(&["beta"]), [player("beta", "", "")]);
    fake.urls();

    assert_eq!(ask(&["a/b"]), [player("a/b", "", "")]);
    assert_eq!(ask(&[]), []);
    assert!(fake.urls().is_empty());
}

#[test]
fn test_requests_name_the_app_and_no_email() {
    let (fake, sites) = setup();
    fake.ok(&archives(&["2026-12"]));
    fake.ok(&games(&[]));
    fake.ok("{}");
    sites.first_month(Site::ChessCom, "alpha", 0).unwrap();
    sites
        .month(
            Site::ChessCom,
            "alpha",
            month("2026-12"),
            &Hint::default(),
            0,
        )
        .unwrap();
    sites
        .players(Site::ChessCom, &["alpha".to_string()], 0)
        .unwrap();
    let requests = fake.requests.lock().unwrap();
    assert_eq!(requests.len(), 3);
    for request in requests.iter() {
        let agent = (
            "User-Agent",
            "ChessReviewLocal/1.0 (contact: https://github.com/simoneP-txt/local-chess-review)"
                .to_string(),
        );
        assert_eq!(request.headers, [agent]);
        assert_eq!(request.body, None);
    }
}

#[test]
fn test_unknown_user() {
    let (fake, sites) = setup();
    fake.status(404);
    assert_eq!(
        sites.first_month(Site::ChessCom, "alpha", 0),
        Err(SiteError::UserNotFound)
    );
    fake.status(404);
    assert_eq!(
        sites.month(
            Site::ChessCom,
            "alpha",
            month("2026-12"),
            &Hint::default(),
            0
        ),
        Err(SiteError::UserNotFound)
    );
    fake.status(500);
    assert_eq!(
        sites.first_month(Site::ChessCom, "alpha", 0),
        Err(SiteError::Status(500))
    );
    fake.status(404);
    assert_eq!(
        sites.first_month(Site::Lichess, "alpha", 0),
        Err(SiteError::UserNotFound)
    );
    fake.status(404);
    let hint = Hint::default();
    assert_eq!(
        sites.month(Site::Lichess, "alpha", month("2026-12"), &hint, 0),
        Err(SiteError::UserNotFound)
    );
}

#[test]
fn test_names_that_no_site_has_make_no_request() {
    let (fake, sites) = setup();
    let mut library = library("names");
    let long = "a".repeat(31);
    for name in ["a/b", "ù", "a", "  ", "al pha", "alpha?x=1", "..", &long] {
        assert_eq!(
            sites.first_month(Site::ChessCom, name, 0),
            Err(SiteError::UserNotFound),
            "{name:?}"
        );
        assert_eq!(
            ask(&mut library, &sites, name, None, 0),
            Err(ArchiveError::Site(SiteError::UserNotFound)),
            "{name:?}"
        );
    }
    assert!(fake.urls().is_empty());
    assert!(recents(&library).is_empty());
}

#[test]
fn test_after_429_the_site_rests_60_seconds() {
    let (fake, sites) = setup();
    let first = |site, now| sites.first_month(site, "alpha", now);
    fake.status(429);
    assert_eq!(
        first(Site::ChessCom, 1000),
        Err(SiteError::TooManyRequests { seconds: 60 })
    );
    fake.urls();
    // 3 s more than 60: the whole seconds cut off the clock never shorten the rest
    assert_eq!(
        first(Site::ChessCom, 1062),
        Err(SiteError::TooManyRequests { seconds: 1 })
    );
    // a caller that read the clock before the request that got the 429
    assert_eq!(
        first(Site::ChessCom, 999),
        Err(SiteError::TooManyRequests { seconds: 60 })
    );
    assert!(fake.urls().is_empty());
    // the other site has its own rest
    fake.ok(&user(month("2026-11")));
    assert_eq!(first(Site::Lichess, 1001), Ok(Some(month("2026-11"))));
    assert_eq!(fake.urls(), [format!("{LICHESS}/user/alpha")]);
    fake.ok(&archives(&["2026-12"]));
    assert_eq!(first(Site::ChessCom, 1063), Ok(Some(month("2026-12"))));
    assert_eq!(fake.urls().len(), 1);
}

#[test]
fn test_a_clock_set_back_does_not_keep_the_site_resting() {
    let (fake, sites) = setup();
    fake.status(429);
    let _ = sites.first_month(Site::ChessCom, "alpha", 10 * HOUR);
    fake.ok(&archives(&[]));
    assert_eq!(
        sites.first_month(Site::ChessCom, "alpha", 9 * HOUR),
        Ok(None)
    );
}

/// Slow to list alpha's months, saying so first, and slow to turn gamma away; 429 otherwise.
struct Slow(mpsc::Sender<()>);

impl Http for Slow {
    fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String> {
        let slow_list = request.url.ends_with("alpha/games/archives");
        if slow_list {
            self.0.send(()).unwrap();
        }
        if slow_list || request.url.contains("gamma") {
            thread::sleep(Duration::from_millis(1500));
        }
        Ok(HttpResponse {
            status: if slow_list { 200 } else { 429 },
            etag: None,
            body: Box::new(Cursor::new(archives(&["2026-12"]).into_bytes())),
        })
    }
}

#[test]
fn test_the_rest_counts_from_the_moment_the_429_arrives() {
    let (sent, in_flight) = mpsc::channel();
    let sites = Sites::new(Box::new(Slow(sent)));
    let first = |name, now| sites.first_month(Site::ChessCom, name, now);
    let resting = |seconds| Err(SiteError::TooManyRequests { seconds });

    // queued behind a slow answer, with a `now` read before the wait
    thread::scope(|scope| {
        scope.spawn(|| first("alpha", 1000));
        in_flight.recv().unwrap();
        assert_eq!(first("beta", 1000), resting(60));
    });
    assert_eq!(first("beta", 1063), resting(1));

    // a 429 that is slow to come
    assert_eq!(first("gamma", 2000), resting(60));
    assert_eq!(first("beta", 2063), resting(1));

    // the second request of a month list
    let mut library = library("late");
    let now = month("2026-12").start();
    assert_eq!(
        ask(&mut library, &sites, "alpha", None, now),
        Err(ArchiveError::Site(SiteError::TooManyRequests {
            seconds: 60
        }))
    );
    assert_eq!(first("beta", now + 63), resting(1));
}

#[test]
fn test_an_incomplete_game_does_not_spoil_the_month() {
    let (fake, sites) = setup();
    let whole = game("a", "alpha", "beta", "win", "resigned");
    let no_pgn = game("b", "alpha", "beta", "win", "resigned")
        .replace(r#""pgn":"1. e4 *""#, r#""pgn":null"#)
        .replace(r#""time_class":"blitz""#, r#""time_class":null"#);
    let no_end = game("c", "alpha", "beta", "win", "resigned").replace(r#""end_time":1000,"#, "");
    let fetch = |list: &[String]| {
        fake.ok(&games(list));
        let hint = Hint::default();
        match sites.month(Site::ChessCom, "alpha", month("2026-12"), &hint, 0) {
            Ok(MonthFetch::Games { games, ongoing, .. }) => (games.len(), ongoing),
            other => panic!("{other:?}"),
        }
    };
    assert_eq!(fetch(&[whole.clone(), no_pgn]), (1, false));
    // a game not ended yet: the month is not over
    assert_eq!(fetch(&[whole, no_end]), (1, true));
}

#[test]
fn test_a_clock_that_was_ahead_does_not_freeze_a_month() {
    let (fake, sites) = setup();
    let mut library = library("ahead");
    let end = month("2027-01").start();
    fake.ok(&archives(&["2026-12"]));
    fake.ok(&games(&[]));
    ask(
        &mut library,
        &sites,
        "alpha",
        Some("2026-12"),
        end + 49 * HOUR,
    )
    .unwrap();
    fake.urls();
    // the clock put right: December is the running month again
    fake.ok(&games(&[game("a", "alpha", "beta", "win", "resigned")]));
    let list = ask(&mut library, &sites, "alpha", None, end - 100 * HOUR).unwrap();
    assert_eq!(ids(&list), ["a"]);
    let state = library.month_state(Site::ChessCom, "alpha", month("2026-12"));
    assert!(!state.unwrap().unwrap().complete);
}

#[test]
fn test_a_304_to_a_request_without_an_etag_saves_nothing() {
    let (fake, sites) = setup();
    let mut library = library("bare304");
    fake.ok(&archives(&["2026-11"]));
    fake.status(304);
    let now = month("2026-12").start() + 100 * HOUR;
    assert!(matches!(
        ask(&mut library, &sites, "alpha", Some("2026-11"), now),
        Err(ArchiveError::Site(SiteError::Unreadable(_)))
    ));
    let state = library.month_state(Site::ChessCom, "alpha", month("2026-11"));
    assert_eq!(state.unwrap(), None);
}

#[test]
fn test_the_running_month_is_asked_every_time_with_its_etag() {
    let (fake, sites) = setup();
    let mut library = library("etag");
    let now = month("2026-12").start() + 100 * HOUR;
    fake.ok(&archives(&["2026-11", "2026-12"]));
    fake.push(Ok((
        200,
        Some("W/\"1\""),
        games(&[game("a", "alpha", "beta", "win", "resigned")]),
    )));
    let list = ask(&mut library, &sites, "alpha", None, now).unwrap();
    assert_eq!(ids(&list), ["a"]);
    assert_eq!(
        (list.month, list.current),
        (month("2026-12"), month("2026-12"))
    );
    assert_eq!((list.first, list.notice), (month("2026-11"), None));
    let asked = |fake: &Fake| {
        let requests = fake.requests.lock().unwrap();
        let headers = &requests.last().unwrap().headers;
        headers
            .iter()
            .find(|h| h.0 == "If-None-Match")
            .map(|h| h.1.clone())
    };
    assert_eq!(asked(&fake), None);

    fake.push(Ok((
        200,
        Some("W/\"2\""),
        games(&[game("b", "alpha", "beta", "win", "resigned")]),
    )));
    let list = ask(&mut library, &sites, "alpha", Some("2026-12"), now).unwrap();
    assert_eq!(asked(&fake).as_deref(), Some("W/\"1\""));
    assert_eq!(ids(&list), ["b", "a"]);

    fake.status(304);
    let list = ask(&mut library, &sites, "alpha", None, now + HOUR).unwrap();
    assert_eq!(asked(&fake).as_deref(), Some("W/\"2\""));
    assert_eq!((ids(&list), list.notice.as_ref()), (vec!["b", "a"], None));
    let state = library
        .month_state(Site::ChessCom, "alpha", month("2026-12"))
        .unwrap()
        .unwrap();
    assert_eq!(state.fetched_at, now + HOUR);
    assert_eq!(state.etag.as_deref(), Some("W/\"2\""));
}

#[test]
fn test_a_past_month_is_final_48_hours_after_its_end() {
    let (fake, sites) = setup();
    let mut library = library("final");
    let end = month("2026-12").start();
    fake.ok(&archives(&["2026-11"]));
    fake.push(Ok((
        200,
        Some("W/\"1\""),
        games(&[game("a", "alpha", "beta", "win", "resigned")]),
    )));
    let mut november = |now| ask(&mut library, &sites, "alpha", Some("2026-11"), now).unwrap();
    november(end + 48 * HOUR - 60);
    fake.urls();
    // not final: asked again, and a 304 at 48 h says the saved games are all of them
    fake.status(304);
    november(end + 48 * HOUR);
    assert_eq!(fake.urls().len(), 1);
    let list = november(end + 500 * HOUR);
    assert!(fake.urls().is_empty());
    assert_eq!((ids(&list), list.notice.as_ref()), (vec!["a"], None));
}

#[test]
fn test_offline_shows_the_saved_month_with_a_notice() {
    let (fake, sites) = setup();
    let mut library = library("offline");
    let now = month("2026-12").start() + HOUR;
    fake.ok(&archives(&["2026-12"]));
    fake.ok(&games(&[game("a", "alpha", "beta", "win", "resigned")]));
    ask(&mut library, &sites, "alpha", None, now).unwrap();
    fake.offline();
    let list = ask(&mut library, &sites, "alpha", None, now).unwrap();
    assert_eq!(ids(&list), ["a"]);
    assert_eq!(
        list.notice,
        Some(SiteError::Offline("no route".to_string()))
    );
    fake.status(503);
    let list = ask(&mut library, &sites, "alpha", None, now).unwrap();
    assert_eq!(list.notice, Some(SiteError::Status(503)));
    assert_eq!(ids(&list), ["a"]);
}

#[test]
fn test_offline_without_the_month_is_an_error() {
    let (fake, sites) = setup();
    let mut library = library("nothing");
    let now = month("2026-12").start() + HOUR;
    let offline = Err(ArchiveError::Site(SiteError::Offline(
        "no route".to_string(),
    )));
    fake.offline();
    assert_eq!(ask(&mut library, &sites, "alpha", None, now), offline);
    assert!(recents(&library).is_empty());

    fake.ok(&archives(&["2026-11"]));
    fake.ok(&games(&[]));
    ask(&mut library, &sites, "alpha", None, now).unwrap();
    fake.offline();
    assert_eq!(
        ask(&mut library, &sites, "alpha", Some("2026-11"), now),
        offline
    );
}

#[test]
fn test_coming_back_to_a_saved_month_asks_the_site_nothing() {
    let (fake, sites) = setup();
    let mut library = library("back");
    let now = month("2026-12").start() + HOUR;
    let back = |library: &mut Library, of: Option<&str>, now| {
        let of = of.map(month);
        month_games(library, &sites, Site::ChessCom, "alpha", of, true, now).unwrap()
    };
    // not in the library yet: asked as a search is
    fake.ok(&archives(&["2026-11", "2026-12"]));
    fake.ok(&games(&[game("a", "alpha", "beta", "win", "resigned")]));
    back(&mut library, None, now);
    assert_eq!(fake.urls().len(), 2);
    assert_eq!(recents(&library), ["alpha"]);

    // the running month, never final, and an account taken out of the recents stays out
    library.forget_account(Site::ChessCom, "alpha").unwrap();
    let list = back(&mut library, Some("2026-12"), now + HOUR);
    assert!(fake.urls().is_empty());
    assert_eq!((ids(&list), list.notice.as_ref()), (vec!["a"], None));
    assert_eq!(list.first, month("2026-11"));
    assert!(recents(&library).is_empty());
}

#[test]
fn test_a_library_that_cannot_be_written_still_shows_the_saved_months() {
    let (fake, sites) = setup();
    let path = common::temp_db("readonly");
    let mut library = Library::open(&path).unwrap();
    let now = month("2026-12").start() + HOUR;
    fake.ok(&archives(&["2026-10", "2026-12"]));
    fake.ok(&games(&[game("a", "alpha", "beta", "win", "resigned")]));
    ask(&mut library, &sites, "alpha", Some("2026-10"), now).unwrap();
    fake.ok(&games(&[game("b", "alpha", "beta", "win", "resigned")]));
    ask(&mut library, &sites, "alpha", None, now).unwrap();
    drop(library);
    let read_only = |yes| {
        let mut permissions = std::fs::metadata(&path).unwrap().permissions();
        permissions.set_readonly(yes);
        std::fs::set_permissions(&path, permissions).unwrap();
    };
    read_only(true);
    let mut library = Library::open(&path).unwrap();
    // a final month writes only the visit; the running one also what the site answers
    let old = ask(&mut library, &sites, "alpha", Some("2026-10"), now);
    fake.ok(&games(&[game("c", "alpha", "beta", "win", "resigned")]));
    let running = ask(&mut library, &sites, "alpha", None, now);
    // a month never saved has nothing to fall back to
    fake.ok(&games(&[]));
    let unsaved = ask(&mut library, &sites, "alpha", Some("2026-11"), now);
    drop(library);
    // before any assert: the file must stay removable
    read_only(false);
    assert_eq!(ids(&old.unwrap()), ["a"]);
    assert_eq!(ids(&running.unwrap()), ["b"]);
    assert!(
        matches!(unsaved, Err(ArchiveError::Storage(_))),
        "{unsaved:?}"
    );
    common::remove_db(&path);
}

#[test]
fn test_an_unknown_user_does_not_enter_the_recents() {
    let (fake, sites) = setup();
    let mut library = library("unknown");
    fake.status(404);
    assert_eq!(
        ask(&mut library, &sites, "gamma", None, 0),
        Err(ArchiveError::Site(SiteError::UserNotFound))
    );
    assert!(recents(&library).is_empty());
    assert_eq!(library.account(Site::ChessCom, "gamma").unwrap(), None);
}

#[test]
fn test_the_first_month_is_asked_once() {
    let (fake, sites) = setup();
    let mut library = library("first");
    let now = month("2026-12").start() + HOUR;
    fake.ok(&archives(&["2025-07", "2024-02", "2026-12"]));
    fake.ok(&games(&[game("a", "beta", "Alpha", "win", "resigned")]));
    let list = ask(&mut library, &sites, "  ALPHA ", None, now).unwrap();
    assert_eq!(list.first, month("2024-02"));
    assert_eq!(fake.urls()[0], format!("{API}/alpha/games/archives"));
    // the site's spelling, from the games
    assert_eq!(recents(&library), ["Alpha"]);

    fake.ok(&games(&[]));
    let list = ask(&mut library, &sites, "alpha", None, now).unwrap();
    assert_eq!(list.first, month("2024-02"));
    assert_eq!(fake.urls(), [format!("{API}/alpha/games/2026/12")]);
    assert_eq!(recents(&library), ["Alpha"]);

    // a month without games keeps the spelling, and an account without any starts this month
    fake.ok(&games(&[]));
    ask(&mut library, &sites, "alpha", Some("2026-11"), now).unwrap();
    assert_eq!(recents(&library), ["Alpha"]);
    fake.ok(&archives(&[]));
    fake.ok(&games(&[]));
    let list = ask(&mut library, &sites, "beta", Some("2026-11"), now).unwrap();
    assert_eq!(list.first, month("2026-12"));
}

#[test]
fn test_january_and_december() {
    let (fake, sites) = setup();
    let mut library = library("year");
    let new_year = month("2027-01").start();
    assert_eq!(month("2026-12").next(), month("2027-01"));

    fake.ok(&archives(&["2026-12"]));
    fake.ok(&games(&[]));
    let list = ask(&mut library, &sites, "alpha", None, new_year - 60).unwrap();
    assert_eq!(list.current, month("2026-12"));
    assert_eq!(fake.urls()[1], format!("{API}/alpha/games/2026/12"));

    fake.ok(&games(&[]));
    let list = ask(&mut library, &sites, "alpha", None, new_year + 1800).unwrap();
    assert_eq!(
        (list.current, list.first),
        (month("2027-01"), month("2026-12"))
    );
    assert_eq!(fake.urls(), [format!("{API}/alpha/games/2027/01")]);

    // December, final from 3 January
    for now in [new_year + 47 * HOUR, new_year + 48 * HOUR] {
        fake.ok(&games(&[]));
        ask(&mut library, &sites, "alpha", Some("2026-12"), now).unwrap();
        assert_eq!(fake.urls(), [format!("{API}/alpha/games/2026/12")]);
    }
    ask(
        &mut library,
        &sites,
        "alpha",
        Some("2026-12"),
        new_year + 49 * HOUR,
    )
    .unwrap();
    assert!(fake.urls().is_empty());
}

#[test]
fn test_a_broken_body_saves_nothing() {
    let (fake, sites) = setup();
    let mut library = library("broken");
    let now = month("2026-12").start() + HOUR;
    let whole = games(&[game("a", "alpha", "beta", "win", "resigned")]);
    fake.ok(&archives(&["2026-12"]));
    fake.ok(&whole[..whole.len() - 3]);
    assert!(matches!(
        ask(&mut library, &sites, "alpha", None, now),
        Err(ArchiveError::Site(SiteError::Unreadable(_)))
    ));
    let december = month("2026-12");
    let state = library.month_state(Site::ChessCom, "alpha", december);
    assert_eq!(state.unwrap(), None);
    let saved = library.month_games(Site::ChessCom, "alpha", december);
    assert!(saved.unwrap().is_empty());
    assert!(recents(&library).is_empty());
}

/// The real `Http` against a loopback socket: no request leaves the machine.
#[test]
fn test_ureq_hands_back_any_status() {
    let server = TcpListener::bind("127.0.0.1:0").unwrap();
    let url = format!("http://{}/x", server.local_addr().unwrap());
    let answers = thread::spawn(move || {
        ["304 Not Modified", "429 Too Many Requests"].map(|status| {
            let (mut socket, _) = server.accept().unwrap();
            let mut request = BufReader::new(socket.try_clone().unwrap());
            let mut head = String::new();
            while request.read_line(&mut head).unwrap() > 2 {}
            let answer = format!(
                "HTTP/1.1 {status}\r\nETag: W/\"1\"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
            );
            socket.write_all(answer.as_bytes()).unwrap();
            head.to_ascii_lowercase()
        })
    });
    let http = UreqHttp::new();
    let request = HttpRequest {
        url,
        headers: vec![("User-Agent", "test-agent".to_string())],
        body: None,
    };
    for status in [304, 429] {
        let response = http.send(&request).unwrap();
        assert_eq!(response.status, status);
        assert_eq!(response.etag.as_deref(), Some("W/\"1\""));
    }
    for head in answers.join().unwrap() {
        assert!(head.starts_with("get /x "), "{head}");
        assert!(head.contains("user-agent: test-agent\r\n"), "{head}");
    }
}

const LICHESS: &str = "https://lichess.org/api";

/// The profile of an account created in `month`.
fn user(month: Month) -> String {
    let created = month.start() * 1000 + 5_000;
    json!({"id": "alpha", "username": "Alpha", "createdAt": created}).to_string()
}

fn lichess_game(id: &str, created_ms: i64) -> Value {
    json!({
        "id": id, "rated": true, "variant": "standard", "speed": "blitz", "perf": "blitz",
        "createdAt": created_ms, "lastMoveAt": created_ms + 90_500, "status": "resign",
        "players": {
            "white": {"user": {"name": "Alpha", "id": "alpha"}, "rating": 1500},
            "black": {"user": {"name": "beta", "id": "beta"}, "rating": 1600},
        },
        "winner": "white", "moves": "e4 e5", "clock": {"initial": 180, "increment": 2},
        "pgn": "1. e4 e5 *",
    })
}

fn ndjson(games: &[Value]) -> String {
    games.iter().map(|g| format!("{g}\n")).collect()
}

fn lichess_url(since: i64, of: Month) -> String {
    let until = of.next().start() * 1000;
    format!(
        "{LICHESS}/games/user/alpha?since={since}&until={until}\
         &pgnInJson=true&clocks=true&ongoing=true"
    )
}

fn ask_lichess(
    library: &mut Library,
    sites: &Sites,
    of: Option<&str>,
    now: i64,
) -> Result<MonthList, ArchiveError> {
    month_games(
        library,
        sites,
        Site::Lichess,
        "alpha",
        of.map(month),
        false,
        now,
    )
}

#[test]
fn test_lichess_month() {
    let (fake, sites) = setup();
    let start = month("2026-12").start() * 1000;
    let game = |id: &str| lichess_game(id, start + 1_000);
    let with = |id: &str, field: &str, value: Value| {
        let mut game = game(id);
        game[field] = value;
        game
    };
    let mut computer = game("ai");
    computer["players"]["black"] = json!({"aiLevel": 3});
    computer["winner"] = "black".into();
    let mut anonymous = game("anon");
    anonymous["players"]["white"] = json!({});
    anonymous.as_object_mut().unwrap().remove("winner");
    anonymous["status"] = "draw".into();
    let mut daily = with("daily", "speed", "correspondence".into());
    daily.as_object_mut().unwrap().remove("clock");
    daily["daysPerTurn"] = 3.into();
    let list = [
        game("std"),
        with("pos", "variant", "fromPosition".into()),
        with("c960", "variant", "chess960".into()),
        computer,
        anonymous,
        daily,
        with("aborted", "status", "aborted".into()),
        with("nostart", "status", "noStart".into()),
        with("still", "moves", "".into()),
        with("nopgn", "pgn", "".into()),
    ];
    fake.ok(&ndjson(&list));

    let ask = || {
        let hint = Hint::default();
        match sites.month(Site::Lichess, " Alpha ", month("2026-12"), &hint, 0) {
            Ok(MonthFetch::Games {
                games,
                etag: None,
                ongoing,
            }) => (games, ongoing),
            other => panic!("{other:?}"),
        }
    };
    let (games, ongoing) = ask();
    assert!(!ongoing);
    let ids: Vec<&str> = games.iter().map(|g| g.site_id.as_str()).collect();
    assert_eq!(ids, ["std", "pos", "ai", "anon", "daily"]);
    let side = |name: &str, rating, ai_level| Side {
        name: name.to_string(),
        rating,
        ai_level,
    };
    assert_eq!(
        games[0],
        SiteGame {
            site_id: "std".to_string(),
            month: month("2026-12"),
            started_ms: Some(start + 1_000),
            ended_at: start / 1000 + 91,
            white: side("Alpha", Some(1500), None),
            black: side("beta", Some(1600), None),
            winner: Winner::White,
            time_class: "blitz".to_string(),
            time_control: "180+2".to_string(),
            pgn: "1. e4 e5 *".to_string(),
        }
    );
    assert_eq!(games[2].black, side("Stockfish livello 3", None, Some(3)));
    assert_eq!(games[2].winner, Winner::Black);
    assert_eq!(games[3].white, side("Anonymous", None, None));
    assert_eq!(games[3].winner, Winner::Draw);
    assert_eq!(
        (games[4].time_class.as_str(), games[4].time_control.as_str()),
        ("correspondence", "1/259200")
    );

    let request = fake.requests.lock().unwrap().pop().unwrap();
    assert_eq!(request.url, lichess_url(start, month("2026-12")));
    assert_eq!(request.body, None);
    assert_eq!(
        request.headers[0],
        ("Accept", "application/x-ndjson".to_string())
    );
    assert_eq!(request.headers[1].0, "User-Agent");

    // games still going on say the month is not over; one of a variant does not matter
    let mut other = with("c960", "variant", "chess960".into());
    other["status"] = "started".into();
    fake.ok(&ndjson(&[other]));
    assert_eq!(ask(), (Vec::new(), false));
    for status in ["created", "started"] {
        let mut running = with("now", "status", status.into());
        running["moves"] = "".into();
        fake.ok(&ndjson(&[running, game("std")]));
        let (games, ongoing) = ask();
        assert_eq!((games.len(), ongoing), (1, true), "{status}");
    }
}

/// Fails when read past its text, as a reader that wants the whole body does.
struct Cut(String);

struct Broken;

impl Read for Broken {
    fn read(&mut self, _: &mut [u8]) -> io::Result<usize> {
        Err(io::Error::other("cut"))
    }
}

impl Http for Cut {
    fn send(&self, _: &HttpRequest) -> Result<HttpResponse, String> {
        let body = Cursor::new(self.0.clone().into_bytes()).chain(Broken);
        Ok(HttpResponse {
            status: 200,
            etag: None,
            body: Box::new(BufReader::new(body)),
        })
    }
}

#[test]
fn test_lichess_reads_line_by_line() {
    let start = month("2026-12").start() * 1000;
    let good = ndjson(&[lichess_game("a", start)]);
    let fetch = |body: String| {
        let sites = Sites::new(Box::new(Cut(body)));
        let hint = Hint::default();
        sites.month(Site::Lichess, "alpha", month("2026-12"), &hint, 0)
    };
    // the broken line is met before the rest of the body is asked for
    let broken = fetch(format!("{good}\n{{\"id\":\n"));
    assert!(
        matches!(broken, Err(SiteError::Unreadable(_))),
        "{broken:?}"
    );
    let cut = fetch(good.clone());
    assert_eq!(cut, Err(SiteError::Offline("cut".to_string())));

    let (fake, sites) = setup();
    let mut library = library("lines");
    let now = month("2026-12").start() + HOUR;
    fake.ok(&user(month("2026-12")));
    fake.ok(&format!("{good}{{\"id\":\n"));
    assert!(matches!(
        ask_lichess(&mut library, &sites, None, now),
        Err(ArchiveError::Site(SiteError::Unreadable(_)))
    ));
    let december = month("2026-12");
    let state = library.month_state(Site::Lichess, "alpha", december);
    assert_eq!(state.unwrap(), None);
    let saved = library.month_games(Site::Lichess, "alpha", december);
    assert!(saved.unwrap().is_empty());
}

#[test]
fn test_lichess_asks_only_from_the_last_saved_game() {
    let (fake, sites) = setup();
    let mut library = library("since");
    let december = month("2026-12");
    let start = december.start() * 1000;
    let now = december.start() + 100 * HOUR;
    let game = |id: &str, hours: i64| lichess_game(id, start + hours * HOUR * 1000 + 7);

    fake.ok(&user(month("2025-03")));
    fake.ok(&ndjson(&[game("b", 20), game("a", 10)]));
    let list = ask_lichess(&mut library, &sites, None, now).unwrap();
    assert_eq!(list.first, month("2025-03"));
    assert_eq!(ids(&list), ["b", "a"]);
    assert_eq!(
        fake.urls(),
        [
            format!("{LICHESS}/user/alpha"),
            lichess_url(start, december)
        ]
    );
    // the site's spelling
    assert_eq!(recents(&library), ["Alpha"]);

    // the last one again, as `since` includes it, and a newer one
    fake.ok(&ndjson(&[game("c", 90), game("b", 20)]));
    let list = ask_lichess(&mut library, &sites, None, now + HOUR).unwrap();
    assert_eq!(ids(&list), ["c", "b", "a"]);
    let since = start + 20 * HOUR * 1000 + 7;
    assert_eq!(fake.urls(), [lichess_url(since, december)]);

    // nothing new
    fake.ok("");
    let list = ask_lichess(&mut library, &sites, None, now + 2 * HOUR).unwrap();
    assert_eq!(ids(&list), ["c", "b", "a"]);
    let since = start + 90 * HOUR * 1000 + 7;
    assert_eq!(fake.urls(), [lichess_url(since, december)]);
}

#[test]
fn test_lichess_asks_the_whole_month_after_an_ongoing_game() {
    let (fake, sites) = setup();
    let mut library = library("ongoing");
    let december = month("2026-12");
    let start = december.start() * 1000;
    let now = december.start() + 100 * HOUR;
    let done = lichess_game("b", start + 20 * HOUR * 1000);
    let mut running = lichess_game("a", start + 10 * HOUR * 1000);
    running["status"] = "started".into();

    fake.ok(&user(december));
    fake.ok(&ndjson(&[done.clone(), running]));
    let list = ask_lichess(&mut library, &sites, None, now).unwrap();
    assert_eq!(ids(&list), ["b"]);
    fake.urls();

    // it started before the last saved game, and has ended since
    let ended = lichess_game("a", start + 10 * HOUR * 1000);
    fake.ok(&ndjson(&[done, ended]));
    let list = ask_lichess(&mut library, &sites, None, now + HOUR).unwrap();
    assert_eq!(ids(&list), ["b", "a"]);
    assert_eq!(fake.urls(), [lichess_url(start, december)]);
}

#[test]
fn test_a_correspondence_game_that_ends_after_its_month_is_not_lost() {
    let (fake, sites) = setup();
    let mut library = library("daily");
    let november = month("2026-11");
    let start = november.start() * 1000;
    let end = month("2026-12").start();
    let mut game = lichess_game("d", start + 1_000);
    game["speed"] = "correspondence".into();
    let mut running = game.clone();
    running["status"] = "started".into();

    fake.ok(&user(november));
    fake.ok(&ndjson(&[running]));
    let list = ask_lichess(&mut library, &sites, Some("2026-11"), end + 500 * HOUR).unwrap();
    assert!(list.games.is_empty());
    fake.urls();

    game["lastMoveAt"] = ((end + 600 * HOUR) * 1000).into();
    fake.ok(&ndjson(&[game]));
    let list = ask_lichess(&mut library, &sites, Some("2026-11"), end + 700 * HOUR).unwrap();
    assert_eq!(ids(&list), ["d"]);
    assert_eq!(list.games[0].game.month, november);
    assert_eq!(fake.urls(), [lichess_url(start, november)]);
    // final now
    let list = ask_lichess(&mut library, &sites, Some("2026-11"), end + 800 * HOUR).unwrap();
    assert_eq!(ids(&list), ["d"]);
    assert!(fake.urls().is_empty());
}

#[test]
fn test_lichess_players_in_one_request() {
    let (fake, sites) = setup();
    let player = |name: &str, country: &str| Player {
        name: name.to_string(),
        country: country.to_string(),
        avatar: String::new(),
    };
    let ask = |names: &[String]| sites.players(Site::Lichess, names, 0).unwrap();
    let names = |list: &[&str]| -> Vec<String> { list.iter().map(|n| n.to_string()).collect() };

    fake.ok(&json!([
        {"id": "gamma", "username": "Gamma", "profile": {"flag": "_earth"}},
        {"id": "alpha", "username": "Alpha", "profile": {"flag": "IT"}},
        {"id": "delta", "username": "delta"},
    ])
    .to_string());
    let asked = ["Alpha", "beta", "Stockfish livello 3", "gamma", "delta"];
    assert_eq!(
        ask(&names(&asked)),
        [
            player("Alpha", "IT"),
            player("beta", ""),
            player("Stockfish livello 3", ""),
            player("gamma", ""),
            player("delta", ""),
        ]
    );
    let request = fake.requests.lock().unwrap().pop().unwrap();
    assert_eq!(request.url, format!("{LICHESS}/users"));
    assert_eq!(request.body.as_deref(), Some("alpha,beta,gamma,delta"));
    assert_eq!(
        request.headers[0],
        ("Content-Type", "text/plain".to_string())
    );

    // the first 300 names
    let many: Vec<String> = (0..305).map(|i| format!("p{i}")).collect();
    fake.ok("[]");
    assert_eq!(ask(&many).len(), 300);
    let request = fake.requests.lock().unwrap().pop().unwrap();
    let body = request.body.unwrap();
    assert_eq!(body.split(',').count(), 300);
    assert!(body.ends_with(",p299"));

    // no name a site can have: no request
    assert_eq!(ask(&names(&["a/b"])), [player("a/b", "")]);
    assert_eq!(ask(&[]), []);
    assert!(fake.urls().is_empty());
}

#[test]
fn test_chesscom_rating() {
    for (speed, lichess, chesscom) in [
        ("bullet", 1500, 1050),
        ("blitz", 2000, 1895),
        ("rapid", 1000, 525),
        ("classical", 2000, 1920),
        ("ultraBullet", 2000, 1695),
        ("correspondence", 2000, 1920),
        // never under 100
        ("blitz", 600, 100),
    ] {
        assert_eq!(
            chesscom_rating(speed, lichess),
            chesscom,
            "{speed} {lichess}"
        );
    }
}

#[test]
fn test_analysis_ratings() {
    let side = |rating| Side {
        name: "alpha".to_string(),
        rating,
        ai_level: None,
    };
    let stored = |site| StoredGame {
        id: 1,
        site,
        game: SiteGame {
            site_id: "a".to_string(),
            month: month("2026-12"),
            started_ms: None,
            ended_at: 0,
            white: side(Some(2000)),
            black: side(None),
            winner: Winner::Draw,
            time_class: "blitz".to_string(),
            time_control: "180+2".to_string(),
            pgn: String::new(),
        },
    };
    let ratings = |white| ByColor { white, black: None };
    assert_eq!(
        stored(Site::ChessCom).analysis_ratings(),
        ratings(Some(2000))
    );
    assert_eq!(
        stored(Site::Lichess).analysis_ratings(),
        ratings(Some(1895))
    );
}
