//! A random Lichess puzzle of a rating band, from the database of scripts/download_puzzles.py.
use std::path::Path;

use rusqlite::{Connection, MAIN_DB, OpenFlags, params};
use serde::Serialize;

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Puzzle {
    pub id: String,
    pub fen: String,
    /// UCI; the first one is the opponent's.
    pub moves: Vec<String>,
    pub rating: i64,
    pub themes: Vec<String>,
}

/// The lowest and the highest rating of a difficulty; an unknown one is "easy".
pub fn band(difficulty: &str) -> (i64, i64) {
    match difficulty {
        "beginner" => (400, 799),
        "intermediate" => (1200, 1599),
        "advanced" => (1600, 1999),
        "expert" => (2000, 2399),
        "master" => (2400, 2800),
        _ => (800, 1199),
    }
}

pub struct Puzzles {
    conn: Connection,
}

impl Puzzles {
    /// Read only: a missing file is an error and is not created.
    pub fn open(path: &Path) -> Result<Puzzles, String> {
        Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)
            .map(|conn| Puzzles { conn })
            .map_err(|e| format!("{}: {e}", path.display()))
    }

    /// A database file that is part of the program.
    pub fn from_bytes(bytes: &'static [u8]) -> Result<Puzzles, String> {
        let mut conn = Connection::open_in_memory().map_err(|e| e.to_string())?;
        conn.deserialize_bytes(MAIN_DB, bytes)
            .map_err(|e| e.to_string())?;
        Ok(Puzzles { conn })
    }

    pub fn random(&self, difficulty: &str) -> Result<Puzzle, String> {
        let (low, high) = band(difficulty);
        let words = |text: String| text.split_whitespace().map(str::to_string).collect();
        self.conn
            .query_row(
                "SELECT id, fen, moves, rating, coalesce(themes, '') FROM puzzles \
                 WHERE rating BETWEEN ?1 AND ?2 LIMIT 1 OFFSET (SELECT \
                 abs(random() % max(count(*), 1)) FROM puzzles WHERE rating BETWEEN ?1 AND ?2)",
                params![low, high],
                |row| {
                    Ok(Puzzle {
                        id: row.get(0)?,
                        fen: row.get(1)?,
                        moves: words(row.get(2)?),
                        rating: row.get(3)?,
                        themes: words(row.get(4)?),
                    })
                },
            )
            .map_err(|e| e.to_string())
    }
}
