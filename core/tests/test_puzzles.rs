//! puzzles: the rating bands and the files it refuses, on a temporary database.
use std::path::PathBuf;

use review_core::puzzles::{Puzzles, band};
use rusqlite::Connection;

fn temp(name: &str) -> PathBuf {
    let path = std::env::temp_dir().join(format!("puzzles-{}-{name}.db", std::process::id()));
    let _ = std::fs::remove_file(&path);
    path
}

/// A database of `scripts/download_puzzles.py` with one puzzle for each rating.
fn with_ratings(name: &str, ratings: &[i64]) -> PathBuf {
    let path = temp(name);
    let conn = Connection::open(&path).unwrap();
    conn.execute_batch(
        "CREATE TABLE puzzles (id TEXT PRIMARY KEY, fen TEXT NOT NULL, moves TEXT NOT NULL, \
         rating INTEGER NOT NULL, themes TEXT)",
    )
    .unwrap();
    for rating in ratings {
        conn.execute(
            "INSERT INTO puzzles VALUES (?1, 'fen', 'e2e4 e7e5', ?2, 'short mate')",
            (format!("p{rating}"), rating),
        )
        .unwrap();
    }
    path
}

#[test]
fn test_puzzle_bands() {
    let bands = [
        ("beginner", 400, 799),
        ("easy", 800, 1199),
        ("intermediate", 1200, 1599),
        ("advanced", 1600, 1999),
        ("expert", 2000, 2399),
        ("master", 2400, 2800),
    ];
    for (difficulty, low, high) in bands {
        assert_eq!(band(difficulty), (low, high), "{difficulty}");
    }
    assert_eq!(band("no such band"), band("easy"));

    let edges: Vec<i64> = bands.iter().flat_map(|b| [b.1, b.2]).collect();
    let path = with_ratings("bands", &edges);
    let puzzles = Puzzles::open(&path).unwrap();
    for (difficulty, low, high) in bands {
        let mut seen: Vec<i64> = (0..64)
            .map(|_| puzzles.random(difficulty).unwrap().rating)
            .collect();
        seen.sort_unstable();
        seen.dedup();
        assert_eq!(seen, [low, high], "{difficulty}");
    }
    let puzzle = puzzles.random("master").unwrap();
    assert_eq!(puzzle.moves, ["e2e4", "e7e5"]);
    assert_eq!(puzzle.themes, ["short", "mate"]);
}

#[test]
fn test_an_empty_band_is_an_error() {
    let puzzles = Puzzles::open(&with_ratings("empty", &[900])).unwrap();
    assert!(puzzles.random("master").is_err());
}

#[test]
fn test_a_missing_file_is_an_error_and_is_not_created() {
    let path = temp("missing");
    assert!(Puzzles::open(&path).is_err());
    assert!(!path.exists());
}

#[test]
fn test_a_database_in_memory() {
    let path = with_ratings("memory", &[900]);
    let bytes: &'static [u8] = std::fs::read(path).unwrap().leak();
    let puzzles = Puzzles::from_bytes(bytes).unwrap();
    assert_eq!(puzzles.random("easy").unwrap().id, "p900");
}
