//! A cache of engine answers per position, in SQLite.
use std::collections::HashMap;
use std::path::Path;

use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use shakmaty::fen::Fen;
use shakmaty::uci::UciMove;
use shakmaty::{CastlingMode, Chess, Position};

use crate::engine::{EngineRequest, Line, Score};
use crate::game::fen;
use crate::live::Variant;

const SCHEMA_VERSION: &str = "1";

/// The positions one transaction drops when a file is over a lowered limit.
const TRIM_BATCH: usize = 1000;

const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- id grows with every insert, so the smallest id is the oldest position (first in, first out)
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    lines TEXT NOT NULL,
    infos TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game_key TEXT NOT NULL,
    variant TEXT NOT NULL,
    engine_id TEXT NOT NULL,
    positions TEXT NOT NULL,
    PRIMARY KEY (game_key, variant)
);
";

/// `fen` played through `moves` (UCI), as python-chess board.fen(); None if either does not read.
fn play(fen_text: &str, moves: &[String]) -> Option<String> {
    let mut pos: Chess = fen_text
        .parse::<Fen>()
        .ok()?
        .into_position(CastlingMode::Standard)
        .ok()?;
    for uci in moves {
        let mv = uci.parse::<UciMove>().ok()?.to_move(&pos).ok()?;
        pos.play_unchecked(mv);
    }
    Some(fen(&pos))
}

/// Everything an answer depends on.
///
/// Stockfish looks for repetitions in the last `h` positions (h = the halfmove clock), and the
/// hash keys of those positions hold the castling rights and the en passant square. So the key
/// is the FEN where that window starts, without the move number, plus the window's moves: the
/// final FEN follows from them, and two histories that differ only in a right lost earlier do
/// not share an answer.
pub fn cache_key(request: &EngineRequest, engine_id: &str) -> String {
    let n = request.moves.len();
    let k = request
        .fen
        .rsplit(' ')
        .nth(1)
        .and_then(|h| h.parse::<usize>().ok())
        .map_or(n, |h| h.min(n));
    let (head, tail) = request.moves.split_at(n - k);
    // A start FEN or a move that does not read (requests() never gives one) keeps every move in the
    // key: no wrong answer, only no reuse.
    let (window, tail) = match play(request.start_fen, head) {
        Some(window) => (window, tail),
        None => (request.start_fen.to_string(), request.moves),
    };
    let window = window
        .rsplit_once(' ')
        .map_or(window.as_str(), |(rest, _)| rest);
    format!(
        "{window}|{}|{}|{}|{engine_id}",
        tail.join(" "),
        request.depth,
        request.multipv
    )
}

fn db(e: rusqlite::Error) -> String {
    e.to_string()
}

fn lines_to_text(lines: &[Line]) -> Result<String, String> {
    let rows: Vec<_> = lines
        .iter()
        .map(|line| match line.score {
            Score::Cp(n) => ("cp", n, &line.pv),
            Score::Mate(n) => ("mate", n, &line.pv),
        })
        .collect();
    serde_json::to_string(&rows).map_err(|e| e.to_string())
}

fn lines_from_text(text: &str) -> Result<Vec<Line>, String> {
    let rows: Vec<(String, i32, Vec<String>)> =
        serde_json::from_str(text).map_err(|e| format!("bad cached lines: {e}"))?;
    rows.into_iter()
        .map(|(kind, n, pv)| match kind.as_str() {
            "cp" => Ok(Line {
                score: Score::Cp(n),
                pv,
            }),
            "mate" => Ok(Line {
                score: Score::Mate(n),
                pv,
            }),
            other => Err(format!("bad cached score kind: {other}")),
        })
        .collect()
}

pub struct Cache {
    conn: Connection,
    limit: Option<u64>,
}

impl Cache {
    /// Creates the schema if missing. limit_bytes None: no limit. A file that is no database, or
    /// has another schema version, is an error and stays untouched.
    pub fn open(path: &Path, limit_bytes: Option<u64>) -> Result<Cache, String> {
        let fail = |e: String| format!("{}: {e}", path.display());
        let mut conn = Connection::open(path).map_err(|e| fail(db(e)))?;
        let (tables, metas): (i64, Option<i64>) = conn
            .query_row(
                "SELECT count(*), sum(name = 'meta') FROM sqlite_master WHERE type = 'table'",
                [],
                |row| Ok((row.get(0)?, row.get(1)?)),
            )
            .map_err(|e| fail(db(e)))?;
        if metas.unwrap_or(0) > 0 {
            let found: Option<String> = conn
                .query_row(
                    "SELECT value FROM meta WHERE key = 'schema_version'",
                    [],
                    |row| row.get(0),
                )
                .optional()
                .map_err(|e| fail(db(e)))?;
            // the schema is created with its version in one transaction, so a meta table
            // without one is somebody else's
            let Some(found) = found else {
                return Err(fail("a database that is not a review cache".to_string()));
            };
            if found != SCHEMA_VERSION {
                return Err(fail(format!(
                    "cache schema version {found}, this code uses {SCHEMA_VERSION}"
                )));
            }
        } else if tables > 0 {
            return Err(fail("a database that is not a review cache".to_string()));
        }
        if tables == 0 {
            // only on a new file, after the checks, and before the first table exists
            conn.execute_batch("PRAGMA auto_vacuum = INCREMENTAL")
                .map_err(|e| fail(db(e)))?;
        }
        // immediate: a deferred transaction that reads and then writes gets no busy wait
        conn.execute_batch(&format!(
            "BEGIN IMMEDIATE; {SCHEMA} INSERT OR IGNORE INTO meta (key, value) \
             VALUES ('schema_version', '{SCHEMA_VERSION}'); COMMIT;"
        ))
        .map_err(|e| fail(db(e)))?;
        if let Some(limit) = limit_bytes.filter(|&l| used(&conn).is_ok_and(|u| u > l)) {
            // In batches, so that the journal stays small and an interrupted trim keeps its work.
            loop {
                // immediate: trim reads before it writes, and waits for another writer only so
                let tx = conn
                    .transaction_with_behavior(TransactionBehavior::Immediate)
                    .map_err(|e| fail(db(e)))?;
                let dropped = trim(&tx, limit, TRIM_BATCH).map_err(&fail)?;
                tx.commit().map_err(|e| fail(db(e)))?;
                // step the pragma to its end: it frees a page per step, so give the pages back to the disk
                let mut vacuum = conn
                    .prepare("PRAGMA incremental_vacuum")
                    .map_err(|e| fail(db(e)))?;
                let mut rows = vacuum.query([]).map_err(|e| fail(db(e)))?;
                while rows.next().map_err(|e| fail(db(e)))?.is_some() {}
                if dropped < TRIM_BATCH {
                    break;
                }
                // a waiting connection sleeps up to 100 ms between two tries: leave it a turn
                #[cfg(not(target_arch = "wasm32"))]
                // in a browser there is no other connection, and no sleep
                std::thread::sleep(std::time::Duration::from_millis(150));
            }
        }
        Ok(Cache {
            conn,
            limit: limit_bytes,
        })
    }

    #[allow(clippy::type_complexity)] // the signature of the brief
    pub fn get(
        &mut self,
        key: &str,
    ) -> Result<Option<(Vec<Line>, Vec<serde_json::Value>)>, String> {
        let row: Option<(String, String)> = self
            .conn
            .query_row(
                "SELECT lines, infos FROM positions WHERE key = ?1",
                [key],
                |row| Ok((row.get(0)?, row.get(1)?)),
            )
            .optional()
            .map_err(db)?;
        row.map(|(lines, infos)| {
            let infos =
                serde_json::from_str(&infos).map_err(|e| format!("bad cached infos: {e}"))?;
            Ok((lines_from_text(&lines)?, infos))
        })
        .transpose()
    }

    /// Then drops the oldest positions, first in first out, while the used size is over the limit.
    pub fn put(
        &mut self,
        key: &str,
        lines: &[Line],
        infos: &[serde_json::Value],
    ) -> Result<(), String> {
        let infos = serde_json::to_string(infos).map_err(|e| e.to_string())?;
        let lines = lines_to_text(lines)?;
        let limit = self.limit;
        // one transaction: an error rolls the insert back when `tx` drops
        let tx = self.conn.transaction().map_err(db)?;
        // REPLACE deletes the old row and inserts a new id: a repeated key becomes the newest
        tx.execute(
            "INSERT OR REPLACE INTO positions (key, lines, infos) VALUES (?1, ?2, ?3)",
            params![key, lines, infos],
        )
        .map_err(db)?;
        if let Some(limit) = limit {
            trim(&tx, limit, usize::MAX)?;
        }
        tx.commit().map_err(db)
    }

    /// Moves these positions to the end of the queue the size limit drops from, as if just
    /// written; a key that is not there is skipped.
    pub fn touch(&mut self, keys: &[String]) -> Result<(), String> {
        let tx = self.conn.transaction().map_err(db)?;
        {
            let mut again = tx
                .prepare(
                    "INSERT OR REPLACE INTO positions (key, lines, infos) \
                     SELECT key, lines, infos FROM positions WHERE key = ?1",
                )
                .map_err(db)?;
            for key in keys {
                again.execute([key]).map_err(db)?;
            }
        }
        tx.commit().map_err(db)
    }

    /// For each of these games, the depths (ascending) of the one pass analyses whose positions
    /// are all still here; a game without one is not in the map.
    pub fn analyzed(
        &self,
        engine_id: &str,
        game_keys: &[String],
    ) -> Result<HashMap<String, Vec<u32>>, String> {
        let games = serde_json::to_string(game_keys).map_err(|e| e.to_string())?;
        let mut query = self
            .conn
            .prepare(
                "SELECT game_key, variant FROM games \
                 WHERE engine_id = ?1 AND game_key IN (SELECT value FROM json_each(?2)) \
                 AND NOT EXISTS (SELECT 1 FROM json_each(games.positions) AS wanted \
                     WHERE NOT EXISTS (SELECT 1 FROM positions WHERE key = wanted.value))",
            )
            .map_err(db)?;
        let rows = query
            .query_map([engine_id, &games], |row| {
                Ok((row.get::<_, String>(0)?, row.get::<_, String>(1)?))
            })
            .map_err(db)?;
        let mut found: HashMap<String, Vec<u32>> = HashMap::new();
        for row in rows {
            let (game, label) = row.map_err(db)?;
            if let Ok(variant) = Variant::parse(&label)
                && !variant.is_two_pass()
            {
                found.entry(game).or_default().push(variant.depth());
            }
        }
        found.values_mut().for_each(|depths| depths.sort_unstable());
        Ok(found)
    }

    /// Replaces the entry of (game_key, variant).
    // shortcut: the game index is never trimmed, so an entry can name positions already dropped
    // (game_positions then finds them missing); trim it with the positions if the index grows.
    pub fn record_game(
        &mut self,
        game_key: &str,
        variant: &str,
        engine_id: &str,
        position_keys: &[String],
    ) -> Result<(), String> {
        let keys = serde_json::to_string(position_keys).map_err(|e| e.to_string())?;
        self.conn
            .execute(
                "INSERT OR REPLACE INTO games (game_key, variant, engine_id, positions) \
                 VALUES (?1, ?2, ?3, ?4)",
                params![game_key, variant, engine_id, keys],
            )
            .map_err(db)?;
        Ok(())
    }

    pub fn game_positions(
        &mut self,
        game_key: &str,
        variant: &str,
    ) -> Result<Option<Vec<String>>, String> {
        let text: Option<String> = self
            .conn
            .query_row(
                "SELECT positions FROM games WHERE game_key = ?1 AND variant = ?2",
                [game_key, variant],
                |row| row.get(0),
            )
            .optional()
            .map_err(db)?;
        text.map(|t| serde_json::from_str(&t).map_err(|e| format!("bad cached game index: {e}")))
            .transpose()
    }

    /// page_count minus freelist_count, times page_size.
    pub fn used_bytes(&mut self) -> Result<u64, String> {
        used(&self.conn)
    }
}

fn used(conn: &Connection) -> Result<u64, String> {
    let pragma = |name: &str| -> Result<u64, String> {
        conn.query_row(&format!("PRAGMA {name}"), [], |row| row.get::<_, i64>(0))
            .map(|n| n as u64)
            .map_err(db)
    };
    Ok((pragma("page_count")? - pragma("freelist_count")?) * pragma("page_size")?)
}

/// Drops the oldest positions, first in first out, while the used size is over the limit, `max`
/// of them at most; gives how many.
fn trim(conn: &Connection, limit: u64, max: usize) -> Result<usize, String> {
    let mut count = 0;
    // Stops when no position is left, even over the limit: the schema takes pages too.
    while count < max && used(conn)? > limit {
        let dropped = conn
            .execute(
                "DELETE FROM positions WHERE id = (SELECT MIN(id) FROM positions)",
                [],
            )
            .map_err(db)?;
        if dropped == 0 {
            break;
        }
        count += 1;
    }
    Ok(count)
}
