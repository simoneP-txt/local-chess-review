//! A random Lichess puzzle near an Elo, from the database of scripts/download_puzzles.py.
use std::path::Path;

use rusqlite::{Connection, MAIN_DB, OpenFlags, OptionalExtension, params};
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

    /// A puzzle rated from 200 points below the Elo to 100 above, one never seen as long as there is
    /// one. Past the ends of the database, the 100 points nearest to the Elo.
    pub fn near(&self, elo: f64, seen: &[String]) -> Result<Puzzle, String> {
        let low = (elo - 200.0).clamp(400.0, 2700.0);
        let high = (elo + 100.0).clamp(500.0, 2800.0);
        match self.pick(low, high, seen)? {
            Some(puzzle) => Ok(puzzle),
            None => self
                .pick(low, high, &[])?
                .ok_or_else(|| format!("no puzzle from {low} to {high}")),
        }
    }

    fn pick(&self, low: f64, high: f64, seen: &[String]) -> Result<Option<Puzzle>, String> {
        let words = |text: String| text.split_whitespace().map(str::to_string).collect();
        self.conn
            .query_row(
                "SELECT id, fen, moves, rating, coalesce(themes, '') FROM puzzles WHERE id = \
                 (SELECT id FROM puzzles WHERE rating BETWEEN ?1 AND ?2 \
                 AND id NOT IN (SELECT value FROM json_each(?3)) ORDER BY random() LIMIT 1)",
                params![low, high, serde_json::json!(seen).to_string()],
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
            .optional()
            .map_err(|e| e.to_string())
    }
}
