//! The game library, in SQLite (app spec 5): games, downloaded months, players, accounts,
//! settings and saved positions. Names compare ignoring case (the sites' names are ASCII) and keep the site's writing.
use std::path::Path;
use std::str::FromStr;

use rusqlite::{Connection, OptionalExtension, Row, TransactionBehavior, params};
use serde::{Deserialize, Serialize};

use crate::ByColor;
use crate::dates::Month;
use crate::puzzle_elo::{PuzzleElo, PuzzleResult};
use crate::sites::lichess::chesscom_rating;

/// Step i brings the schema from version i to i + 1. Add steps, never edit one that shipped.
const MIGRATIONS: &[&str] = &[
    "
CREATE TABLE games (
    id INTEGER PRIMARY KEY,
    site TEXT NOT NULL,
    site_id TEXT NOT NULL,
    month TEXT NOT NULL,
    started_ms INTEGER,
    ended_at INTEGER NOT NULL,
    white_name TEXT NOT NULL COLLATE NOCASE,
    white_rating INTEGER,
    white_ai INTEGER,
    black_name TEXT NOT NULL COLLATE NOCASE,
    black_rating INTEGER,
    black_ai INTEGER,
    winner TEXT NOT NULL,
    time_class TEXT NOT NULL,
    time_control TEXT NOT NULL,
    pgn TEXT NOT NULL,
    UNIQUE (site, site_id)
);
CREATE INDEX games_month ON games (site, month);
CREATE TABLE months (
    site TEXT NOT NULL,
    account TEXT NOT NULL COLLATE NOCASE,
    month TEXT NOT NULL,
    fetched_at INTEGER NOT NULL,
    etag TEXT,
    ongoing INTEGER NOT NULL,
    complete INTEGER NOT NULL,
    PRIMARY KEY (site, account, month)
);
CREATE TABLE players (
    site TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE,
    country TEXT NOT NULL,
    avatar TEXT NOT NULL,
    PRIMARY KEY (site, name)
);
-- opened_at NULL: forgotten, out of the recent list
CREATE TABLE accounts (
    site TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE,
    first_month TEXT,
    opened_at INTEGER,
    PRIMARY KEY (site, name)
);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
",
    "
CREATE TABLE positions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    fen TEXT NOT NULL,
    black_view INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
",
    "
-- a row for each puzzle, with the Elo after it; no puzzle: the player chose the Elo to start from
CREATE TABLE puzzle_history (
    id INTEGER PRIMARY KEY,
    at INTEGER NOT NULL,
    elo REAL NOT NULL,
    doubt REAL NOT NULL,
    puzzle TEXT,
    rating INTEGER,
    moves INTEGER,
    moves_right INTEGER,
    seconds REAL
);
",
];

const GAME_COLUMNS: &str = "id, site, site_id, month, started_ms, ended_at, white_name, \
    white_rating, white_ai, black_name, black_rating, black_ai, winner, time_class, \
    time_control, pgn";

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Site {
    ChessCom,
    Lichess,
}

impl Site {
    pub fn as_str(self) -> &'static str {
        match self {
            Site::ChessCom => "chesscom",
            Site::Lichess => "lichess",
        }
    }
}

impl FromStr for Site {
    type Err = String;

    fn from_str(text: &str) -> Result<Site, String> {
        match text {
            "chesscom" => Ok(Site::ChessCom),
            "lichess" => Ok(Site::Lichess),
            other => Err(format!("unknown site: {other:?}")),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Side {
    pub name: String,
    pub rating: Option<i64>,
    pub ai_level: Option<i64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Winner {
    White,
    Black,
    Draw,
}

#[derive(Clone, Debug, PartialEq)]
pub struct SiteGame {
    pub site_id: String,
    pub month: Month,
    pub started_ms: Option<i64>,
    pub ended_at: i64,
    pub white: Side,
    pub black: Side,
    pub winner: Winner,
    pub time_class: String,
    pub time_control: String,
    pub pgn: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct StoredGame {
    pub id: i64,
    pub site: Site,
    pub game: SiteGame,
}

impl StoredGame {
    /// The ratings the analysis takes: a Lichess one on Chess.com's scale (app spec 6).
    pub fn analysis_ratings(&self) -> ByColor<Option<i64>> {
        let of = |rating: Option<i64>| match self.site {
            Site::ChessCom => rating,
            Site::Lichess => rating.map(|r| chesscom_rating(&self.game.time_class, r)),
        };
        ByColor {
            white: of(self.game.white.rating),
            black: of(self.game.black.rating),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct MonthState {
    pub fetched_at: i64,
    pub etag: Option<String>,
    pub ongoing: bool,
    pub complete: bool,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Player {
    pub name: String,
    pub country: String,
    pub avatar: String,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Account {
    pub site: Site,
    pub name: String,
    #[serde(skip)]
    pub first_month: Option<Month>,
}

/// A position composed on the free board. An empty `name` shows as the date.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct SavedPosition {
    pub id: i64,
    pub name: String,
    pub fen: String,
    pub black_view: bool,
    pub created_at: i64,
}

fn db(e: rusqlite::Error) -> String {
    e.to_string()
}

/// A stored text that must read back as `T`.
fn parsed<T: FromStr<Err = String>>(row: &Row, column: usize) -> rusqlite::Result<T> {
    row.get::<_, String>(column)?.parse().map_err(|e: String| {
        rusqlite::Error::FromSqlConversionFailure(column, rusqlite::types::Type::Text, e.into())
    })
}

fn stored_game(row: &Row) -> rusqlite::Result<StoredGame> {
    let side = |first: usize| -> rusqlite::Result<Side> {
        Ok(Side {
            name: row.get(first)?,
            rating: row.get(first + 1)?,
            ai_level: row.get(first + 2)?,
        })
    };
    Ok(StoredGame {
        id: row.get(0)?,
        site: parsed(row, 1)?,
        game: SiteGame {
            site_id: row.get(2)?,
            month: parsed(row, 3)?,
            started_ms: row.get(4)?,
            ended_at: row.get(5)?,
            white: side(6)?,
            black: side(9)?,
            winner: match row.get::<_, String>(12)?.as_str() {
                "white" => Winner::White,
                "black" => Winner::Black,
                "draw" => Winner::Draw,
                other => {
                    return Err(rusqlite::Error::FromSqlConversionFailure(
                        12,
                        rusqlite::types::Type::Text,
                        format!("unknown winner: {other:?}").into(),
                    ));
                }
            },
            time_class: row.get(13)?,
            time_control: row.get(14)?,
            pgn: row.get(15)?,
        },
    })
}

/// The player's Elo on the puzzles and when it was written: the last row.
fn last_elo(conn: &Connection) -> Result<Option<(PuzzleElo, i64)>, String> {
    conn.query_row(
        "SELECT elo, doubt, at FROM puzzle_history ORDER BY id DESC LIMIT 1",
        [],
        |row| {
            let (elo, doubt) = (row.get(0)?, row.get(1)?);
            Ok((PuzzleElo { elo, doubt }, row.get(2)?))
        },
    )
    .optional()
    .map_err(db)
}

fn account_row(row: &Row) -> rusqlite::Result<Account> {
    // unreadable reads as unknown, to be asked again: one bad row must not break the recent list
    let first_month = row
        .get::<_, Option<String>>(2)?
        .and_then(|text| text.parse().ok());
    Ok(Account {
        site: parsed(row, 0)?,
        name: row.get(1)?,
        first_month,
    })
}

pub struct Library {
    conn: Connection,
}

impl Library {
    /// Creates the file or brings its schema up to date. A file of a newer version is an error
    /// and stays untouched.
    pub fn open(path: &Path) -> Result<Library, String> {
        Library::open_with(path, MIGRATIONS)
    }

    fn open_with(path: &Path, migrations: &[&str]) -> Result<Library, String> {
        let fail = |e: String| format!("{}: {e}", path.display());
        let mut conn = Connection::open(path).map_err(|e| fail(db(e)))?;
        let version = |conn: &Connection| -> Result<usize, String> {
            let found: i64 = conn
                .query_row("PRAGMA user_version", [], |row| row.get(0))
                .map_err(|e| fail(db(e)))?;
            usize::try_from(found)
                .ok()
                .filter(|&v| v <= migrations.len())
                .ok_or_else(|| {
                    fail(format!(
                        "library version {found}, this app reads up to {}",
                        migrations.len()
                    ))
                })
        };
        // read first without a write lock: every command opens its own connection
        if version(&conn)? < migrations.len() {
            let tx = conn
                .transaction_with_behavior(TransactionBehavior::Immediate)
                .map_err(|e| fail(db(e)))?;
            // again under the lock: another connection may have upgraded meanwhile
            for step in &migrations[version(&tx)?..] {
                tx.execute_batch(step).map_err(|e| fail(db(e)))?;
            }
            tx.execute_batch(&format!("PRAGMA user_version = {}", migrations.len()))
                .map_err(|e| fail(db(e)))?;
            tx.commit().map_err(|e| fail(db(e)))?;
        }
        Ok(Library { conn })
    }

    /// Writes the games and the state of the month together. A game already there is updated
    /// and keeps its id.
    pub fn save_month(
        &mut self,
        site: Site,
        account: &str,
        month: Month,
        games: &[SiteGame],
        state: &MonthState,
    ) -> Result<(), String> {
        let tx = self.conn.transaction().map_err(db)?;
        for game in games {
            let winner = match game.winner {
                Winner::White => "white",
                Winner::Black => "black",
                Winner::Draw => "draw",
            };
            tx.execute(
                "INSERT INTO games (site, site_id, month, started_ms, ended_at, white_name, \
                 white_rating, white_ai, black_name, black_rating, black_ai, winner, \
                 time_class, time_control, pgn) \
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15) \
                 ON CONFLICT (site, site_id) DO UPDATE SET month = excluded.month, \
                 started_ms = excluded.started_ms, ended_at = excluded.ended_at, \
                 white_name = excluded.white_name, white_rating = excluded.white_rating, \
                 white_ai = excluded.white_ai, black_name = excluded.black_name, \
                 black_rating = excluded.black_rating, black_ai = excluded.black_ai, \
                 winner = excluded.winner, time_class = excluded.time_class, \
                 time_control = excluded.time_control, pgn = excluded.pgn",
                params![
                    site.as_str(),
                    game.site_id,
                    game.month.to_string(),
                    game.started_ms,
                    game.ended_at,
                    game.white.name,
                    game.white.rating,
                    game.white.ai_level,
                    game.black.name,
                    game.black.rating,
                    game.black.ai_level,
                    winner,
                    game.time_class,
                    game.time_control,
                    game.pgn,
                ],
            )
            .map_err(db)?;
        }
        tx.execute(
            "INSERT OR REPLACE INTO months \
             (site, account, month, fetched_at, etag, ongoing, complete) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
            params![
                site.as_str(),
                account,
                month.to_string(),
                state.fetched_at,
                state.etag,
                state.ongoing,
                state.complete,
            ],
        )
        .map_err(db)?;
        tx.commit().map_err(db)
    }

    pub fn month_state(
        &self,
        site: Site,
        account: &str,
        month: Month,
    ) -> Result<Option<MonthState>, String> {
        self.conn
            .query_row(
                "SELECT fetched_at, etag, ongoing, complete FROM months \
                 WHERE site = ?1 AND account = ?2 AND month = ?3",
                params![site.as_str(), account, month.to_string()],
                |row| {
                    Ok(MonthState {
                        fetched_at: row.get(0)?,
                        etag: row.get(1)?,
                        ongoing: row.get(2)?,
                        complete: row.get(3)?,
                    })
                },
            )
            .optional()
            .map_err(db)
    }

    /// The games of the account in that month, the last one to end first.
    pub fn month_games(
        &self,
        site: Site,
        account: &str,
        month: Month,
    ) -> Result<Vec<StoredGame>, String> {
        let mut query = self
            .conn
            .prepare(&format!(
                "SELECT {GAME_COLUMNS} FROM games \
                 WHERE site = ?1 AND month = ?2 AND (white_name = ?3 OR black_name = ?3) \
                 ORDER BY ended_at DESC, id DESC"
            ))
            .map_err(db)?;
        query
            .query_map(
                params![site.as_str(), month.to_string(), account],
                stored_game,
            )
            .and_then(Iterator::collect)
            .map_err(db)
    }

    pub fn game(&self, id: i64) -> Result<Option<StoredGame>, String> {
        self.conn
            .query_row(
                &format!("SELECT {GAME_COLUMNS} FROM games WHERE id = ?1"),
                [id],
                stored_game,
            )
            .optional()
            .map_err(db)
    }

    /// Those of `names` already known, in that order.
    pub fn players(&self, site: Site, names: &[String]) -> Result<Vec<Player>, String> {
        let mut query = self
            .conn
            .prepare("SELECT name, country, avatar FROM players WHERE site = ?1 AND name = ?2")
            .map_err(db)?;
        let mut players = Vec::new();
        for name in names {
            let found = query
                .query_row([site.as_str(), name], |row| {
                    Ok(Player {
                        name: row.get(0)?,
                        country: row.get(1)?,
                        avatar: row.get(2)?,
                    })
                })
                .optional()
                .map_err(db)?;
            players.extend(found);
        }
        Ok(players)
    }

    pub fn save_players(&mut self, site: Site, players: &[Player]) -> Result<(), String> {
        let tx = self.conn.transaction().map_err(db)?;
        for player in players {
            tx.execute(
                "INSERT OR REPLACE INTO players (site, name, country, avatar) \
                 VALUES (?1, ?2, ?3, ?4)",
                params![site.as_str(), player.name, player.country, player.avatar],
            )
            .map_err(db)?;
        }
        tx.commit().map_err(db)
    }

    /// Puts the account at the top of the recent ones. `first_month` None keeps the known one.
    pub fn open_account(
        &mut self,
        site: Site,
        name: &str,
        first_month: Option<Month>,
        now: i64,
    ) -> Result<(), String> {
        self.conn
            .execute(
                "INSERT INTO accounts (site, name, first_month, opened_at) \
                 VALUES (?1, ?2, ?3, ?4) \
                 ON CONFLICT (site, name) DO UPDATE SET name = excluded.name, \
                 first_month = coalesce(excluded.first_month, first_month), \
                 opened_at = excluded.opened_at",
                params![site.as_str(), name, first_month.map(|m| m.to_string()), now],
            )
            .map_err(db)?;
        Ok(())
    }

    /// Forgotten accounts too: their first month is still good.
    pub fn account(&self, site: Site, name: &str) -> Result<Option<Account>, String> {
        self.conn
            .query_row(
                "SELECT site, name, first_month FROM accounts WHERE site = ?1 AND name = ?2",
                [site.as_str(), name],
                account_row,
            )
            .optional()
            .map_err(db)
    }

    pub fn recent_accounts(&self) -> Result<Vec<Account>, String> {
        let mut query = self
            .conn
            .prepare(
                "SELECT site, name, first_month FROM accounts WHERE opened_at IS NOT NULL \
                 ORDER BY opened_at DESC, rowid DESC LIMIT 6",
            )
            .map_err(db)?;
        query
            .query_map([], account_row)
            .and_then(Iterator::collect)
            .map_err(db)
    }

    /// Out of the recent list; its games and first month stay.
    pub fn forget_account(&mut self, site: Site, name: &str) -> Result<(), String> {
        self.conn
            .execute(
                "UPDATE accounts SET opened_at = NULL WHERE site = ?1 AND name = ?2",
                [site.as_str(), name],
            )
            .map_err(db)?;
        Ok(())
    }

    pub fn setting(&self, key: &str) -> Result<Option<String>, String> {
        self.conn
            .query_row("SELECT value FROM settings WHERE key = ?1", [key], |row| {
                row.get(0)
            })
            .optional()
            .map_err(db)
    }

    pub fn set_setting(&mut self, key: &str, value: &str) -> Result<(), String> {
        self.conn
            .execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?1, ?2)",
                [key, value],
            )
            .map_err(db)?;
        Ok(())
    }

    /// The last one saved first.
    pub fn positions(&self) -> Result<Vec<SavedPosition>, String> {
        let mut query = self
            .conn
            .prepare(
                "SELECT id, name, fen, black_view, created_at FROM positions \
                 ORDER BY created_at DESC, id DESC",
            )
            .map_err(db)?;
        query
            .query_map([], |row| {
                Ok(SavedPosition {
                    id: row.get(0)?,
                    name: row.get(1)?,
                    fen: row.get(2)?,
                    black_view: row.get(3)?,
                    created_at: row.get(4)?,
                })
            })
            .and_then(Iterator::collect)
            .map_err(db)
    }

    pub fn save_position(
        &mut self,
        name: &str,
        fen: &str,
        black_view: bool,
        now: i64,
    ) -> Result<(), String> {
        self.conn
            .execute(
                "INSERT INTO positions (name, fen, black_view, created_at) \
                 VALUES (?1, ?2, ?3, ?4)",
                params![name, fen, black_view, now],
            )
            .map_err(db)?;
        Ok(())
    }

    pub fn delete_position(&mut self, id: i64) -> Result<(), String> {
        self.conn
            .execute("DELETE FROM positions WHERE id = ?1", [id])
            .map_err(db)?;
        Ok(())
    }

    /// None until the player chooses where to start.
    pub fn puzzle_elo(&self) -> Result<Option<PuzzleElo>, String> {
        Ok(last_elo(&self.conn)?.map(|(elo, _)| elo))
    }

    /// The ids of the puzzles already played.
    pub fn seen_puzzles(&self) -> Result<Vec<String>, String> {
        let mut query = self
            .conn
            .prepare("SELECT puzzle FROM puzzle_history WHERE puzzle IS NOT NULL ORDER BY id")
            .map_err(db)?;
        query
            .query_map([], |row| row.get(0))
            .and_then(Iterator::collect)
            .map_err(db)
    }

    pub fn start_puzzles(&mut self, elo: f64, now: i64) -> Result<(), String> {
        let start = PuzzleElo::start(elo);
        self.conn
            .execute(
                "INSERT INTO puzzle_history (at, elo, doubt) VALUES (?1, ?2, ?3)",
                params![now, start.elo, start.doubt],
            )
            .map_err(db)?;
        Ok(())
    }

    /// Writes how a puzzle went. Gives the Elo before it, the one after it, and what the one after
    /// would be without the bonus for speed.
    pub fn save_puzzle(
        &mut self,
        id: &str,
        result: &PuzzleResult,
        now: i64,
    ) -> Result<(PuzzleElo, PuzzleElo, PuzzleElo), String> {
        let tx = self
            .conn
            .transaction_with_behavior(TransactionBehavior::Immediate)
            .map_err(db)?;
        let (before, at) = last_elo(&tx)?.ok_or("no Elo to start from")?;
        let days = (now - at) as f64 / 86_400.0;
        let after = before.after(result, days);
        let slowest = PuzzleResult {
            seconds: f64::INFINITY,
            ..result.clone()
        };
        tx.execute(
            "INSERT INTO puzzle_history \
             (at, elo, doubt, puzzle, rating, moves, moves_right, seconds) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![
                now,
                after.elo,
                after.doubt,
                id,
                result.rating,
                result.moves,
                result.moves_right,
                result.seconds,
            ],
        )
        .map_err(db)?;
        tx.commit().map_err(db)?;
        Ok((before, after, before.after(&slowest, days)))
    }
}

// here and not in tests/: they need a list of steps other than MIGRATIONS
#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> std::path::PathBuf {
        let path = std::env::temp_dir().join(format!("library-{}-{name}.db", std::process::id()));
        let _ = std::fs::remove_file(&path);
        path
    }

    #[test]
    fn test_older_library_is_upgraded_in_place() {
        let path = temp("older");
        let mut old = Library::open(&path).unwrap();
        old.set_setting("depth", "12").unwrap();
        drop(old);
        let steps = [MIGRATIONS, &["ALTER TABLE settings ADD COLUMN extra TEXT"]].concat();
        let new = Library::open_with(&path, &steps).unwrap();
        assert_eq!(new.setting("depth").unwrap(), Some("12".to_string()));
        new.conn.prepare("SELECT extra FROM settings").unwrap();
        drop(new);
        // the upgraded file is now too new for the app's own list
        assert!(Library::open(&path).is_err());
    }

    #[test]
    fn test_a_library_of_alpha_5_keeps_everything() {
        let path = temp("alpha5");
        let mut old = Library::open_with(&path, &MIGRATIONS[..2]).unwrap();
        old.set_setting("depth", "12").unwrap();
        old.save_position("mine", "fen", true, 5).unwrap();
        old.open_account(Site::Lichess, "alpha", None, 7).unwrap();
        let positions = old.positions().unwrap();
        drop(old);
        let mut new = Library::open(&path).unwrap();
        assert_eq!(new.setting("depth").unwrap(), Some("12".to_string()));
        assert_eq!(new.positions().unwrap(), positions);
        assert_eq!(new.recent_accounts().unwrap()[0].name, "alpha");
        assert_eq!(new.puzzle_elo().unwrap(), None);
        new.start_puzzles(800.0, 10).unwrap();
        assert_eq!(new.puzzle_elo().unwrap().unwrap().elo, 800.0);
    }

    #[test]
    fn test_a_failed_step_leaves_the_file_as_it_was() {
        let path = temp("failed");
        Library::open(&path).unwrap();
        let before = std::fs::read(&path).unwrap();
        let bad = ["CREATE TABLE extra (x)", "not sql"];
        let steps = [MIGRATIONS, &bad].concat();
        assert!(Library::open_with(&path, &steps).is_err());
        assert_eq!(std::fs::read(&path).unwrap(), before);
    }
}
