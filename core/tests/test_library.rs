use std::path::PathBuf;

use review_core::dates::Month;
use review_core::library::{
    Library, MonthState, Player, SavedPosition, Side, Site, SiteGame, Winner,
};
use rusqlite::Connection;

fn temp(name: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!("library-{}-{name}.db", std::process::id()));
    let _ = std::fs::remove_file(&path);
    path
}

fn library(name: &str) -> Library {
    Library::open(&temp(name)).unwrap()
}

fn month(text: &str) -> Month {
    text.parse().unwrap()
}

fn side(name: &str) -> Side {
    Side {
        name: name.to_string(),
        rating: Some(1200),
        ai_level: None,
    }
}

fn game(id: &str, white: &str, black: &str, ended_at: i64) -> SiteGame {
    SiteGame {
        site_id: id.to_string(),
        month: month("2026-12"),
        started_ms: None,
        ended_at,
        white: side(white),
        black: side(black),
        winner: Winner::White,
        time_class: "blitz".to_string(),
        time_control: "180+2".to_string(),
        pgn: "1. e4 *".to_string(),
    }
}

fn state() -> MonthState {
    MonthState {
        fetched_at: 100,
        etag: None,
        ongoing: false,
        complete: false,
    }
}

fn save(lib: &mut Library, account: &str, games: &[SiteGame]) {
    lib.save_month(Site::ChessCom, account, month("2026-12"), games, &state())
        .unwrap();
}

fn ids(lib: &Library, account: &str) -> Vec<String> {
    lib.month_games(Site::ChessCom, account, month("2026-12"))
        .unwrap()
        .into_iter()
        .map(|g| g.game.site_id)
        .collect()
}

#[test]
fn test_months() {
    let new_year = 1_798_761_600; // 2027-01-01T00:00:00Z
    assert_eq!(Month::of(new_year), month("2027-01"));
    assert_eq!(Month::of(new_year - 1), month("2026-12"));
    assert_eq!(Month::of(0), month("1970-01"));
    assert_eq!(month("2027-01").start(), new_year);
    assert_eq!(month("2000-03").start(), 951_868_800);
    assert_eq!(month("2026-12").next(), month("2027-01"));
    assert_eq!(month("2026-01").next(), month("2026-02"));
    assert!(month("2026-12") < month("2027-01"));
    assert!(month("2026-02") < month("2026-11"));
    assert_eq!(month("2026-02").to_string(), "2026-02");
    for bad in [
        "2026-13", "2026-00", "2026-1", "202612", "2026-+1", "+026-01", "",
    ] {
        assert!(bad.parse::<Month>().is_err(), "{bad}");
    }
}

#[test]
fn test_new_library_has_the_schema() {
    let path = temp("new");
    Library::open(&path).unwrap();
    let conn = Connection::open(&path).unwrap();
    let version: i64 = conn
        .query_row("PRAGMA user_version", [], |r| r.get(0))
        .unwrap();
    assert_eq!(version, 2);
    for table in [
        "games",
        "months",
        "players",
        "accounts",
        "settings",
        "positions",
    ] {
        conn.prepare(&format!("SELECT * FROM {table}")).unwrap();
    }
}

#[test]
fn test_newer_library_is_an_error_and_stays_untouched() {
    let path = temp("newer");
    Connection::open(&path)
        .unwrap()
        .execute_batch("CREATE TABLE x (y); PRAGMA user_version = 99")
        .unwrap();
    let before = std::fs::read(&path).unwrap();
    assert!(Library::open(&path).is_err());
    assert_eq!(std::fs::read(&path).unwrap(), before);
}

#[test]
fn test_the_same_game_from_two_accounts_is_one_row() {
    let mut lib = library("shared");
    let g = game("g1", "alpha", "beta", 10);
    save(&mut lib, "alpha", std::slice::from_ref(&g));
    save(&mut lib, "beta", std::slice::from_ref(&g));
    let a = lib.month_games(Site::ChessCom, "alpha", g.month).unwrap();
    let b = lib.month_games(Site::ChessCom, "beta", g.month).unwrap();
    assert_eq!(a, b);
    assert_eq!(a.len(), 1);
    assert_eq!(a[0].game, g);
    assert_eq!(lib.game(a[0].id).unwrap().unwrap(), a[0]);
    assert_eq!(lib.game(a[0].id + 1).unwrap(), None);
}

#[test]
fn test_month_games_are_of_the_account_and_newest_first() {
    let mut lib = library("month");
    let mut old = game("old", "alpha", "beta", 30);
    old.month = month("2026-11");
    let mut ai = game("ai", "alpha", "Stockfish livello 3", 20);
    ai.black = Side {
        name: "Stockfish livello 3".to_string(),
        rating: None,
        ai_level: Some(3),
    };
    ai.winner = Winner::Draw;
    ai.started_ms = Some(19_000);
    save(
        &mut lib,
        "alpha",
        &[
            game("first", "alpha", "beta", 10),
            ai.clone(),
            game("last", "gamma", "alpha", 40),
            game("other", "beta", "gamma", 50),
            old,
        ],
    );
    assert_eq!(ids(&lib, "alpha"), ["last", "ai", "first"]);
    let games = lib.month_games(Site::ChessCom, "alpha", ai.month).unwrap();
    assert_eq!(games[1].game, ai);
    assert!(
        lib.month_games(Site::Lichess, "alpha", ai.month)
            .unwrap()
            .is_empty()
    );
}

#[test]
fn test_saving_a_month_again_updates_its_games() {
    let mut lib = library("again");
    save(&mut lib, "alpha", &[game("g1", "alpha", "beta", 10)]);
    let id = lib
        .month_games(Site::ChessCom, "alpha", month("2026-12"))
        .unwrap()[0]
        .id;
    let mut changed = game("g1", "alpha", "beta", 11);
    changed.winner = Winner::Black;
    let new_state = MonthState {
        fetched_at: 200,
        etag: Some("e1".to_string()),
        ongoing: true,
        complete: true,
    };
    let month = changed.month;
    assert_eq!(
        lib.month_state(Site::ChessCom, "beta", month).unwrap(),
        None
    );
    lib.save_month(
        Site::ChessCom,
        "alpha",
        month,
        std::slice::from_ref(&changed),
        &new_state,
    )
    .unwrap();
    let stored = lib.month_games(Site::ChessCom, "alpha", month).unwrap();
    assert_eq!(stored.len(), 1);
    assert_eq!((stored[0].id, &stored[0].game), (id, &changed));
    assert_eq!(
        lib.month_state(Site::ChessCom, "alpha", month).unwrap(),
        Some(new_state)
    );
}

#[test]
fn test_names_ignore_case() {
    let mut lib = library("case");
    save(&mut lib, "ALPHA", &[game("g1", "Alpha", "beta", 10)]);
    assert_eq!(ids(&lib, "alpha"), ["g1"]);
    assert_eq!(
        lib.month_state(Site::ChessCom, "alpha", month("2026-12"))
            .unwrap(),
        Some(state())
    );

    let player = |name: &str, country: &str| Player {
        name: name.to_string(),
        country: country.to_string(),
        avatar: String::new(),
    };
    lib.save_players(Site::ChessCom, &[player("beta", "")])
        .unwrap();
    lib.save_players(Site::ChessCom, &[player("Beta", "IT")])
        .unwrap();
    let names = ["BETA".to_string(), "gamma".to_string()];
    assert_eq!(
        lib.players(Site::ChessCom, &names).unwrap(),
        [player("Beta", "IT")]
    );
    assert!(lib.players(Site::Lichess, &names).unwrap().is_empty());

    lib.open_account(Site::ChessCom, "alpha", Some(month("2020-05")), 1)
        .unwrap();
    lib.open_account(Site::ChessCom, "Alpha", None, 2).unwrap();
    let recent = lib.recent_accounts().unwrap();
    assert_eq!(recent.len(), 1);
    assert_eq!(recent[0].name, "Alpha");
    assert_eq!(recent[0].first_month, Some(month("2020-05")));
    assert_eq!(
        lib.account(Site::ChessCom, "ALPHA").unwrap(),
        Some(recent[0].clone())
    );
}

#[test]
fn test_recent_accounts_keep_six_newest_first() {
    let mut lib = library("recent");
    for i in 0..8 {
        lib.open_account(Site::ChessCom, &format!("p{i}"), None, i)
            .unwrap();
    }
    lib.open_account(Site::Lichess, "p0", None, 8).unwrap();
    let recent: Vec<_> = lib
        .recent_accounts()
        .unwrap()
        .into_iter()
        .map(|a| (a.site, a.name))
        .collect();
    let chesscom = |n: &str| (Site::ChessCom, n.to_string());
    assert_eq!(
        recent,
        [
            (Site::Lichess, "p0".to_string()),
            chesscom("p7"),
            chesscom("p6"),
            chesscom("p5"),
            chesscom("p4"),
            chesscom("p3"),
        ]
    );
}

#[test]
fn test_forgetting_an_account_keeps_its_games() {
    let mut lib = library("forget");
    lib.open_account(Site::ChessCom, "alpha", Some(month("2020-05")), 1)
        .unwrap();
    save(&mut lib, "alpha", &[game("g1", "alpha", "beta", 10)]);
    lib.forget_account(Site::ChessCom, "ALPHA").unwrap();
    assert!(lib.recent_accounts().unwrap().is_empty());
    assert_eq!(ids(&lib, "alpha"), ["g1"]);
    let account = lib.account(Site::ChessCom, "alpha").unwrap().unwrap();
    assert_eq!(account.first_month, Some(month("2020-05")));
    lib.open_account(Site::ChessCom, "alpha", None, 2).unwrap();
    assert_eq!(lib.recent_accounts().unwrap().len(), 1);
    // milliseconds taken for seconds: the month is stored but does not read back
    let bad = Some(Month::of(1_700_000_000_000));
    lib.open_account(Site::ChessCom, "beta", bad, 3).unwrap();
    assert_eq!(lib.recent_accounts().unwrap()[0].first_month, None);
}

#[test]
fn test_two_connections_on_one_file() {
    let path = temp("two");
    let mut a = Library::open(&path).unwrap();
    let mut b = Library::open(&path).unwrap();
    a.set_setting("depth", "12").unwrap();
    b.set_setting("engines", "2").unwrap();
    assert_eq!(b.setting("depth").unwrap(), Some("12".to_string()));
    assert_eq!(a.setting("engines").unwrap(), Some("2".to_string()));
}

#[test]
fn test_settings_round_trip() {
    let path = temp("settings");
    let mut lib = Library::open(&path).unwrap();
    assert_eq!(lib.setting("depth").unwrap(), None);
    lib.set_setting("depth", "12").unwrap();
    lib.set_setting("depth", "15").unwrap();
    drop(lib);
    let lib = Library::open(&path).unwrap();
    assert_eq!(lib.setting("depth").unwrap(), Some("15".to_string()));
    assert_eq!(Site::Lichess.as_str(), "lichess");
    assert_eq!("chesscom".parse::<Site>(), Ok(Site::ChessCom));
    assert!("other".parse::<Site>().is_err());
    assert_eq!(
        serde_json::to_string(&Site::ChessCom).unwrap(),
        "\"chesscom\""
    );
    assert_eq!(
        serde_json::from_str::<Site>("\"lichess\"").unwrap(),
        Site::Lichess
    );
}

#[test]
fn test_saved_positions() {
    let path = temp("positions");
    let mut lib = Library::open(&path).unwrap();
    assert!(lib.positions().unwrap().is_empty());
    let first = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1";
    let second = "4k3/4p3/8/8/8/8/8/4K3 b - - 0 1";
    lib.save_position("pawn up", first, false, 10).unwrap();
    lib.save_position("", second, true, 20).unwrap();
    // the same second: the last one saved is the newest
    lib.save_position("again", first, false, 20).unwrap();
    drop(lib);
    let mut lib = Library::open(&path).unwrap();
    let saved = lib.positions().unwrap();
    let names: Vec<&str> = saved.iter().map(|p| p.name.as_str()).collect();
    assert_eq!(names, ["again", "", "pawn up"]);
    assert_eq!(
        saved[1],
        SavedPosition {
            id: saved[1].id,
            name: String::new(),
            fen: second.to_string(),
            black_view: true,
            created_at: 20,
        }
    );
    lib.delete_position(saved[1].id).unwrap();
    assert_eq!(
        lib.positions().unwrap(),
        [saved[0].clone(), saved[2].clone()]
    );
}

#[test]
fn test_an_archive_without_positions_gets_them() {
    let path = temp("without");
    let mut lib = Library::open(&path).unwrap();
    save(&mut lib, "alpha", &[game("g1", "alpha", "beta", 10)]);
    drop(lib);
    // as the version before wrote it
    Connection::open(&path)
        .unwrap()
        .execute_batch("DROP TABLE IF EXISTS positions; PRAGMA user_version = 1")
        .unwrap();
    let mut lib = Library::open(&path).unwrap();
    assert!(lib.positions().unwrap().is_empty());
    lib.save_position("", "4k3/8/8/8/8/8/8/4K3 w - - 0 1", false, 1)
        .unwrap();
    assert_eq!(lib.positions().unwrap().len(), 1);
    assert_eq!(ids(&lib, "alpha"), ["g1"]);
}
