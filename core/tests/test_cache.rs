//! The SQLite cache of engine answers: keys, storage, the size limit and the game index.
mod common;

use std::sync::Barrier;
use std::thread;
use std::time::Duration;

use common::{scripted, temp_db};
use review_core::cache::{Cache, cache_key};
use review_core::engine::{EngineRequest, Line, Score};
use review_core::live::{Variant, analyze_game};
use review_core::model::Model;
use review_core::openings::Book;
use review_core::pool::Pool;
use serde_json::json;

const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

fn moves(text: &str) -> Vec<String> {
    text.split_whitespace().map(String::from).collect()
}

/// The key of the position after `played` from `start_fen`; `fen` is the position's own FEN.
fn key(start_fen: &str, played: &str, fen: &str, depth: u32) -> String {
    let played = moves(played);
    let request = EngineRequest {
        fen,
        start_fen,
        moves: &played,
        depth,
        multipv: 2,
    };
    cache_key(&request, "Stockfish test")
}

fn lines(cp: i32) -> Vec<Line> {
    vec![
        Line {
            score: Score::Cp(cp),
            pv: moves("e2e4 e7e5"),
        },
        Line {
            score: Score::Mate(-3),
            pv: vec![],
        },
    ]
}

#[test]
fn test_key_drops_the_move_number_and_keeps_reversible_moves() {
    // the same position after a pawn move, reached at move 1 and at move 12
    let after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0";
    let late = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 12";
    assert_eq!(
        key(START, "e2e4", &format!("{after_e4} 1"), 15),
        key(late, "e2e4", &format!("{after_e4} 12"), 15)
    );

    // the same position after two different reversible pairs: another history, another key
    let home = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 4 3";
    assert_ne!(
        key(START, "g1f3 g8f6 f3g1 f6g8", home, 15),
        key(START, "b1c3 b8c6 c3b1 c6b8", home, 15)
    );

    // two histories that converge after a pawn move: the pawn move ends the repetition window
    assert_eq!(
        key(
            START,
            "g1f3 g8f6 f3g1 f6g8 e2e4",
            &format!("{after_e4} 3"),
            15
        ),
        key(START, "e2e4", &format!("{after_e4} 1"), 15)
    );

    // the depth is part of the key, and so is the engine
    assert_ne!(
        key(START, "e2e4", &format!("{after_e4} 1"), 15),
        key(START, "e2e4", &format!("{after_e4} 1"), 12)
    );
    let played = moves("e2e4");
    let request = EngineRequest {
        fen: "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        start_fen: START,
        moves: &played,
        depth: 15,
        multipv: 2,
    };
    assert_ne!(cache_key(&request, "a"), cache_key(&request, "b"));

    // the rook goes and comes back: with or without the right to castle before, the final FEN
    // is the same and Stockfish's repetition keys are not
    let rights = key(
        "4k3/8/8/8/8/8/8/4K2R w K - 0 1",
        "h1g1 e8d8 g1h1 d8e8",
        "4k3/8/8/8/8/8/8/4K2R w - - 4 3",
        15,
    );
    let none = key(
        "4k3/8/8/8/8/8/8/4K2R w - - 0 1",
        "h1g1 e8d8 g1h1 d8e8",
        "4k3/8/8/8/8/8/8/4K2R w - - 4 3",
        15,
    );
    assert_ne!(rights, none);
}

#[test]
fn test_put_then_get_returns_the_same_lines_and_infos() {
    let path = temp_db("put-get");
    let mut cache = Cache::open(&path, None).unwrap();
    assert_eq!(cache.get("k").unwrap(), None);
    let infos = vec![
        json!({"depth": 15, "multipv": 1, "score": {"cp": 31}, "time": 0.123456789, "pv": ["e2e4"]}),
        json!({"depth": 15, "multipv": 2, "score": {"mate": -3}, "nodes": 12345678901u64}),
    ];
    cache.put("k", &lines(31), &infos).unwrap();
    cache.put("empty", &lines(-5), &[]).unwrap();
    // reopened: the file keeps them
    drop(cache);
    let mut cache = Cache::open(&path, None).unwrap();
    assert_eq!(cache.get("k").unwrap(), Some((lines(31), infos)));
    assert_eq!(cache.get("empty").unwrap(), Some((lines(-5), vec![])));
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_oldest_positions_go_first_over_the_limit() {
    let path = temp_db("fifo");
    let limit = 128 * 1024;
    let mut cache = Cache::open(&path, Some(limit)).unwrap();
    let infos = vec![json!({"pv": "x".repeat(1500)})];
    for i in 0..300 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    assert!(cache.used_bytes().unwrap() <= limit);
    assert_eq!(cache.get("key0").unwrap(), None);
    assert_eq!(cache.get("key100").unwrap(), None);
    assert!(cache.get("key299").unwrap().is_some());
    // a key put again is the newest: the oldest one left, put again, outlives the next ones
    let oldest = (0..300)
        .find(|i| cache.get(&format!("key{i}")).unwrap().is_some())
        .unwrap();
    cache
        .put(&format!("key{oldest}"), &lines(1), &infos)
        .unwrap();
    for i in 300..320 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    assert!(cache.get(&format!("key{oldest}")).unwrap().is_some());
    assert_eq!(cache.get(&format!("key{}", oldest + 1)).unwrap(), None);
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_reopening_with_a_lower_limit_trims_and_shrinks_the_file() {
    let path = temp_db("shrink");
    let mut cache = Cache::open(&path, None).unwrap();
    let infos = vec![json!({"pv": "x".repeat(1500)})];
    for i in 0..1500 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    drop(cache);
    let before = std::fs::metadata(&path).unwrap().len();
    let limit = before / 2;
    let mut cache = Cache::open(&path, Some(limit)).unwrap();
    assert!(cache.used_bytes().unwrap() <= limit);
    let after = std::fs::metadata(&path).unwrap().len();
    assert!(after <= limit + 64 * 1024, "file {after}, limit {limit}");
    assert!(after < before * 6 / 10, "file {after}, before {before}");
    assert_eq!(cache.get("key0").unwrap(), None);
    assert!(cache.get("key1499").unwrap().is_some());
    // a put after that keeps the size within the limit
    cache.put("more", &lines(1), &infos).unwrap();
    assert!(cache.used_bytes().unwrap() <= limit);
    assert!(cache.get("more").unwrap().is_some());
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_game_index_returns_its_positions() {
    let path = temp_db("games");
    let mut cache = Cache::open(&path, None).unwrap();
    assert_eq!(cache.game_positions("g1", "d15").unwrap(), None);
    let keys = vec!["a".to_string(), "b|c".to_string()];
    cache.record_game("g1", "d15", "Stockfish", &keys).unwrap();
    assert_eq!(cache.game_positions("g1", "d15").unwrap(), Some(keys));
    assert_eq!(cache.game_positions("g1", "d12").unwrap(), None);
    assert_eq!(cache.game_positions("g2", "d15").unwrap(), None);
    // a new record replaces the entry
    let newer = vec!["z".to_string()];
    cache.record_game("g1", "d15", "Stockfish", &newer).unwrap();
    assert_eq!(cache.game_positions("g1", "d15").unwrap(), Some(newer));
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_foreign_files_are_errors_and_stay_untouched() {
    let path = temp_db("foreign");
    let garbage: Vec<u8> = (0..5000u32).map(|i| (i * 7 + 13) as u8).collect();
    std::fs::write(&path, &garbage).unwrap();
    let err = Cache::open(&path, None).err().unwrap();
    assert!(err.contains(&path.display().to_string()), "{err}");
    assert_eq!(std::fs::read(&path).unwrap(), garbage);
    common::remove_db(&path);

    // another schema version
    let conn = rusqlite::Connection::open(&path).unwrap();
    conn.execute_batch(
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
         INSERT INTO meta VALUES ('schema_version', '999');",
    )
    .unwrap();
    drop(conn);
    let before = std::fs::read(&path).unwrap();
    let err = Cache::open(&path, None).err().unwrap();
    assert!(err.contains("999") && err.contains('1'), "{err}");
    assert_eq!(std::fs::read(&path).unwrap(), before);
    common::remove_db(&path);

    // a meta table with no schema_version row: somebody else's database
    let conn = rusqlite::Connection::open(&path).unwrap();
    conn.execute_batch(
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
         INSERT INTO meta VALUES ('owner', 'someone else');",
    )
    .unwrap();
    drop(conn);
    let before = std::fs::read(&path).unwrap();
    let err = Cache::open(&path, None).err().unwrap();
    assert!(err.contains(&path.display().to_string()), "{err}");
    assert_eq!(std::fs::read(&path).unwrap(), before);
    common::remove_db(&path);
}

fn names(all: &[&str]) -> Vec<String> {
    all.iter().map(|n| n.to_string()).collect()
}

#[test]
fn test_analyzed_depths() {
    let path = temp_db("analyzed");
    let mut cache = Cache::open(&path, None).unwrap();
    for key in ["a", "b", "c"] {
        cache.put(key, &lines(1), &[]).unwrap();
    }
    let mut record = |game: &str, variant: &str, engine: &str, keys: &[&str]| {
        cache
            .record_game(game, variant, engine, &names(keys))
            .unwrap();
    };
    record("g1", "d18", "engine", &["a", "c"]);
    record("g1", "d15", "engine", &["a", "b"]);
    record("g1", "d9", "engine", &["a"]);
    record("g2", "d15", "engine", &["a", "missing"]);
    // a two pass variant is not a depth the app offers
    record("g3", "d12-15-m0.02", "engine", &["a"]);
    record("g4", "d15", "other", &["a"]);
    // not asked for
    record("g5", "d15", "engine", &["a"]);
    let games = names(&["g1", "g2", "g3", "g4", "unknown"]);
    let analyzed = |cache: &Cache, engine: &str| {
        let mut found: Vec<_> = cache
            .analyzed(engine, &games)
            .unwrap()
            .into_iter()
            .collect();
        found.sort();
        found
    };
    let g = |name: &str, depths: &[u32]| (name.to_string(), depths.to_vec());
    assert_eq!(analyzed(&cache, "engine"), [g("g1", &[9, 15, 18])]);
    assert_eq!(analyzed(&cache, "other"), [g("g4", &[15])]);
    assert_eq!(analyzed(&cache, "none"), []);
    assert!(cache.analyzed("engine", &[]).unwrap().is_empty());

    // one position removed: the depth that needs it is gone
    let conn = rusqlite::Connection::open(&path).unwrap();
    conn.execute("DELETE FROM positions WHERE key = 'b'", [])
        .unwrap();
    drop(conn);
    assert_eq!(analyzed(&cache, "engine"), [g("g1", &[9, 18])]);
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_a_used_position_leaves_last() {
    let path = temp_db("touch");
    let limit = 128 * 1024;
    let mut cache = Cache::open(&path, Some(limit)).unwrap();
    let infos = vec![json!({"pv": "x".repeat(1500)})];
    for i in 0..300 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    let oldest = (0..300)
        .find(|i| cache.get(&format!("key{i}")).unwrap().is_some())
        .unwrap();
    let key = format!("key{oldest}");
    // a key that is not there does nothing
    cache.touch(&names(&[&key, "missing"])).unwrap();
    assert_eq!(
        cache.get(&key).unwrap(),
        Some((lines(oldest), infos.clone()))
    );
    assert_eq!(cache.get("missing").unwrap(), None);
    for i in 300..320 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    assert!(cache.get(&key).unwrap().is_some());
    assert_eq!(cache.get(&format!("key{}", oldest + 1)).unwrap(), None);
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_the_last_used_game_stays_whole_at_the_limit() {
    const PREFIX: &str = "1. e4 e5 2. Nf3 d6 3. d4 Bg4 *";
    const LONGER: &str = "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 \
7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 *";
    let path = temp_db("whole");
    let analyze = |cache: Cache, pgn: &str, name: &str| {
        let mut pool = Pool::new(vec![Box::new(scripted())]).unwrap();
        pool.set_cache(Some((cache, "fake".to_string())));
        analyze_game(
            pgn,
            None,
            None,
            &Book::load(),
            &mut pool,
            &Variant::one_pass(15),
            &Model::default(),
            Some(name),
            &mut |_| {},
        )
        .unwrap();
        assert_eq!(pool.take_cache_error(), None);
    };
    // the first 7 positions are the oldest of the file, then other positions
    analyze(Cache::open(&path, None).unwrap(), PREFIX, "prefix");
    let mut cache = Cache::open(&path, None).unwrap();
    let infos = vec![json!({"pv": "x".repeat(1500)})];
    for i in 0..40 {
        cache.put(&format!("key{i}"), &lines(i), &infos).unwrap();
    }
    let limit = cache.used_bytes().unwrap();
    drop(cache);

    // the file is full: the new positions of the longer game push the oldest ones out
    analyze(Cache::open(&path, Some(limit)).unwrap(), LONGER, "longer");
    let mut cache = Cache::open(&path, None).unwrap();
    assert_eq!(cache.get("key0").unwrap(), None, "nothing was dropped");
    let games = names(&["longer", "prefix"]);
    let analyzed = cache.analyzed("fake", &games).unwrap();
    assert_eq!(analyzed.get("longer"), Some(&vec![15]));
    assert_eq!(analyzed.get("prefix"), Some(&vec![15]));
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_lowering_the_limit_in_steps() {
    let path = temp_db("steps");
    drop(Cache::open(&path, None).unwrap());
    let mut conn = rusqlite::Connection::open(&path).unwrap();
    let tx = conn.transaction().unwrap();
    for i in 0..3000 {
        tx.execute(
            "INSERT INTO positions (key, lines, infos) VALUES (?1, '[]', ?2)",
            [format!("key{i}"), format!("[\"{}\"]", "x".repeat(200))],
        )
        .unwrap();
    }
    tx.commit().unwrap();
    // stops the trim part way: what was dropped before must stay dropped
    conn.execute_batch(
        "CREATE TRIGGER stop AFTER DELETE ON positions
         WHEN (SELECT count(*) FROM positions) < 500
         BEGIN SELECT RAISE(ABORT, 'stopped'); END",
    )
    .unwrap();
    let count = |conn: &rusqlite::Connection| -> i64 {
        conn.query_row("SELECT count(*) FROM positions", [], |row| row.get(0))
            .unwrap()
    };
    let limit = 64 * 1024;
    assert!(Cache::open(&path, Some(limit)).is_err());
    let left = count(&conn);
    assert!((500..3000).contains(&left), "{left}");

    conn.execute_batch("DROP TRIGGER stop").unwrap();
    drop(conn);
    let before = std::fs::metadata(&path).unwrap().len();
    let mut cache = Cache::open(&path, Some(limit)).unwrap();
    assert!(cache.used_bytes().unwrap() <= limit);
    let after = std::fs::metadata(&path).unwrap().len();
    assert!(
        after < before && after <= limit + 16 * 1024,
        "{before} {after}"
    );
    assert_eq!(cache.get("key0").unwrap(), None);
    assert!(cache.get("key2999").unwrap().is_some());
    drop(cache);
    common::remove_db(&path);
}

#[test]
fn test_lowering_the_limit_leaves_other_writers_a_turn() {
    let path = temp_db("turns");
    drop(Cache::open(&path, None).unwrap());
    let other = rusqlite::Connection::open(&path).unwrap();
    other
        .execute_batch(
            "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 20000)
             INSERT INTO positions (key, lines, infos)
             SELECT 'key' || i, '[]', printf('%.*c', 1500, 'x') FROM n",
        )
        .unwrap();
    // as put and open wait for the lock, but 1 s and not 5: a shorter trim shows the same
    other.busy_timeout(Duration::from_secs(1)).unwrap();
    let mut turns = 0;
    thread::scope(|scope| {
        let trim = scope.spawn(|| Cache::open(&path, Some(1024 * 1024)).map(drop));
        while !trim.is_finished() {
            if let Err(e) = other.execute_batch("BEGIN IMMEDIATE; COMMIT") {
                panic!("after {turns} turns: {e}");
            }
            turns += 1;
            thread::sleep(Duration::from_millis(20));
        }
        trim.join().unwrap().unwrap();
    });
    assert!(turns > 10, "{turns}");
    drop(other);
    common::remove_db(&path);
}

#[test]
fn test_open_waits_for_a_writer() {
    // a saved review is opened while a cancelled analysis still stores its answers
    let existing = temp_db("busy");
    drop(Cache::open(&existing, None).unwrap());
    let new = temp_db("busy-new");
    for path in [&existing, &new] {
        let writer = rusqlite::Connection::open(path).unwrap();
        writer.execute_batch("BEGIN IMMEDIATE").unwrap();
        let writer = thread::spawn(move || {
            thread::sleep(Duration::from_secs(1));
            writer.execute_batch("COMMIT").unwrap();
        });
        Cache::open(path, None).unwrap();
        writer.join().unwrap();
        common::remove_db(path);
    }
}

#[test]
fn test_a_new_file_opened_twice_at_once() {
    for i in 0..30 {
        let path = temp_db(&format!("together-{i}"));
        let start = Barrier::new(2);
        let open = || {
            start.wait();
            Cache::open(&path, None).map(drop)
        };
        let (one, other) = thread::scope(|scope| {
            let other = scope.spawn(open);
            (open(), other.join().unwrap())
        });
        assert_eq!((one, other), (Ok(()), Ok(())), "round {i}");
        common::remove_db(&path);
    }
}
