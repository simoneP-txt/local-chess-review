//! puzzles: which puzzle comes next and the files it refuses, on a temporary database.
mod common;

use std::path::PathBuf;

use common::temp_db;
use review_core::puzzles::{Puzzles, band};
use rusqlite::Connection;

/// A database of `scripts/download_puzzles.py` with one puzzle for each rating.
fn with_ratings(name: &str, ratings: &[i64]) -> PathBuf {
    let path = temp_db(name);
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

/// The ratings that come up for this Elo.
fn ratings(puzzles: &Puzzles, elo: f64, seen: &[String]) -> Vec<i64> {
    let mut found: Vec<i64> = (0..100)
        .map(|_| puzzles.near(elo, seen).unwrap().rating)
        .collect();
    found.sort_unstable();
    found.dedup();
    found
}

#[test]
fn test_puzzles_are_near_the_elo() {
    let path = with_ratings(
        "near",
        &[400, 500, 501, 999, 1000, 1200, 1300, 1301, 2699, 2700, 2800],
    );
    let puzzles = Puzzles::open(&path).unwrap();
    assert_eq!(ratings(&puzzles, 1200.0, &[]), [1000, 1200, 1300]);
    // past the ends of the database
    assert_eq!(ratings(&puzzles, 100.0, &[]), [400, 500]);
    assert_eq!(ratings(&puzzles, 400.0, &[]), [400, 500]);
    assert_eq!(ratings(&puzzles, 3500.0, &[]), [2700, 2800]);

    let puzzle = puzzles.near(3500.0, &["p2700".to_string()]).unwrap();
    assert_eq!(puzzle.id, "p2800");
    assert_eq!(puzzle.moves, ["e2e4", "e7e5"]);
    assert_eq!(puzzle.themes, ["short", "mate"]);
}

#[test]
fn test_a_seen_puzzle_comes_back_only_when_there_is_no_other() {
    let puzzles = Puzzles::open(&with_ratings("seen", &[1100, 1150, 1200])).unwrap();
    let seen = |ids: &[&str]| ids.iter().map(|id| id.to_string()).collect::<Vec<_>>();
    assert_eq!(
        ratings(&puzzles, 1200.0, &seen(&["p1100", "p1200"])),
        [1150]
    );
    let all = seen(&["p1100", "p1150", "p1200"]);
    assert_eq!(ratings(&puzzles, 1200.0, &all), [1100, 1150, 1200]);
}

#[test]
fn test_no_puzzle_near_the_elo_is_an_error() {
    let puzzles = Puzzles::open(&with_ratings("empty", &[900])).unwrap();
    assert!(puzzles.near(2400.0, &[]).is_err());
}

#[test]
fn test_a_missing_file_is_an_error_and_is_not_created() {
    let path = temp_db("missing");
    assert!(Puzzles::open(&path).is_err());
    assert!(!path.exists());
}

#[test]
fn test_a_database_in_memory() {
    let path = with_ratings("memory", &[900]);
    let bytes: &'static [u8] = std::fs::read(path).unwrap().leak();
    let puzzles = Puzzles::from_bytes(bytes).unwrap();
    assert_eq!(puzzles.near(900.0, &[]).unwrap().id, "p900");
    let puzzles = Puzzles::copied(bytes).unwrap();
    assert_eq!(puzzles.near(900.0, &[]).unwrap().id, "p900");
    assert!(Puzzles::copied(b"<html>").is_ok_and(|p| p.near(900.0, &[]).is_err()));
}

#[test]
fn test_the_bands_are_those_near_the_elo() {
    let shares = |elo: f64| {
        let mut found: Vec<(i64, usize)> = Vec::new();
        for i in 0..300 {
            let band = band(elo, i as f64 / 300.0);
            match found.last_mut() {
                Some((last, times)) if *last == band => *times += 1,
                _ => found.push((band, 1)),
            }
        }
        found
    };
    // from 200 points below to 100 above, each band as much as it is covered
    assert_eq!(shares(1200.0), [(1000, 100), (1100, 100), (1200, 100)]);
    assert_eq!(
        shares(1234.0),
        [(1000, 66), (1100, 100), (1200, 100), (1300, 34)]
    );
    // the ends of the database
    assert_eq!(shares(100.0), [(400, 300)]);
    assert_eq!(shares(400.0), [(400, 300)]);
    assert_eq!(shares(3500.0), [(2700, 300)]);
}
