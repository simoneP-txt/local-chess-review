//! The commands of the review that need no engine: settings, saved reviews, details and puzzles.
use std::collections::HashMap;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use super::{AppError, BOOK, now, open_library, stored_game};
use crate::ByColor;
use crate::analysis::{Analysis, MoveAnalysis};
use crate::cache::Cache;
use crate::game::{game_from_moves, read_game};
use crate::library::{Library, StoredGame};
use crate::live::{Variant, analyze_game};
use crate::model::Model;
use crate::pool::{CANCELLED, OLD_CPU, Pool};
use crate::puzzle_elo::PuzzleResult;
use crate::puzzles::{Puzzle, Puzzles, band};
use crate::uci::BUNDLED_ENGINE_ID;

pub const DEPTH_MIN: u32 = 10;
pub const DEPTH_MAX: u32 = 22;
const MIB: u64 = 1024 * 1024;

/// 80% of the cores on a PC, half on a phone: the fastest counts measured.
pub fn default_engines(cores: u32, phone: bool) -> u32 {
    let share = if phone { cores / 2 } else { cores * 8 / 10 };
    share.max(1)
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Settings {
    pub depth: u32,
    pub explore_depth: u32,
    pub engines: u32,
    pub cache_limit_mb: Option<u64>,
}

impl Settings {
    pub fn default_for(cores: u32, phone: bool) -> Settings {
        let depth = Variant::default_for_app().depth();
        Settings {
            depth,
            explore_depth: depth,
            engines: default_engines(cores, phone),
            cache_limit_mb: None,
        }
    }

    /// The nearest settings the app offers.
    fn inside(self, cores: u32) -> Settings {
        Settings {
            depth: self.depth.clamp(DEPTH_MIN, DEPTH_MAX),
            explore_depth: self.explore_depth.clamp(DEPTH_MIN, DEPTH_MAX),
            engines: self.engines.clamp(1, cores),
            cache_limit_mb: self.cache_limit_mb.filter(|mb| [500, 1024].contains(mb)),
        }
    }

    fn read(library: &Library, cores: u32, phone: bool) -> Result<Settings, String> {
        let number = |key: &str| -> Result<Option<u32>, String> {
            Ok(library.setting(key)?.and_then(|text| text.parse().ok()))
        };
        let default = Settings::default_for(cores, phone);
        Ok(Settings {
            depth: number("depth")?.unwrap_or(default.depth),
            explore_depth: number("explore_depth")?.unwrap_or(default.explore_depth),
            engines: number("engines")?.unwrap_or(default.engines),
            cache_limit_mb: number("cache_limit_mb")?.map(u64::from),
        }
        .inside(cores))
    }

    fn write(&self, library: &mut Library) -> Result<(), String> {
        library.set_setting("depth", &self.depth.to_string())?;
        library.set_setting("explore_depth", &self.explore_depth.to_string())?;
        library.set_setting("engines", &self.engines.to_string())?;
        let limit = self
            .cache_limit_mb
            .map_or("none".into(), |mb| mb.to_string());
        library.set_setting("cache_limit_mb", &limit)
    }

    pub fn limit_bytes(&self) -> Option<u64> {
        self.cache_limit_mb.map(|mb| mb * MIB)
    }
}

#[derive(Serialize)]
pub struct SettingsAndSpace {
    #[serde(flatten)]
    pub settings: Settings,
    pub cache_used_bytes: u64,
}

/// What `analyze` tells the page while it runs.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "step", rename_all = "lowercase")]
pub enum Progress {
    /// An earlier search has to end first.
    Waiting,
    /// The engines start.
    Starting,
    Searching {
        done: usize,
        total: usize,
    },
    Classifying,
    /// A move is classified for good; they come in game order.
    Ply {
        move_number: u32,
        color: &'static str,
        san: String,
        classification: &'static str,
        eval_white_cp: i32,
    },
    /// The answers cannot be kept: the review will be lost once the page leaves it.
    Unsaved,
}

impl From<&MoveAnalysis> for Progress {
    fn from(m: &MoveAnalysis) -> Progress {
        Progress::Ply {
            move_number: m.move_number,
            color: m.color,
            san: m.san.clone(),
            classification: m.classification,
            eval_white_cp: m.eval_white_cp,
        }
    }
}

#[derive(Serialize)]
pub struct SavedReview {
    pub depth: u32,
    pub analysis: Analysis,
}

/// What the list adds to a game once it is shown.
#[derive(Serialize)]
pub struct GameDetails {
    id: i64,
    /// The full name.
    opening: Option<String>,
    accuracy: Option<ByColor<f64>>,
}

/// The name of a game in the index of the cache.
pub fn game_key(stored: &StoredGame) -> String {
    format!("{}:{}", stored.site.as_str(), stored.game.site_id)
}

/// Refuses what the explorer cannot play; the free board saves only what passes.
pub fn check_position(start_fen: &str, moves: &[String]) -> Result<(), AppError> {
    game_from_moves(start_fen, moves, &BOOK)
        .map(drop)
        .map_err(|_| AppError::new("error.invalid_position", json!({})))
}

/// The depths each of these games is analyzed at, by game id. A cache that does not open has none:
/// the list works without.
pub fn analyzed_depths(cache: &Path, games: &[StoredGame]) -> HashMap<i64, Vec<u32>> {
    let keys: Vec<String> = games.iter().map(game_key).collect();
    let mut found = Cache::open(cache, None)
        .and_then(|cache| cache.analyzed(BUNDLED_ENGINE_ID, &keys))
        .unwrap_or_default();
    games
        .iter()
        .zip(&keys)
        .filter_map(|(game, key)| Some((game.id, found.remove(key)?)))
        .collect()
}

pub fn engine_error(detail: String) -> AppError {
    match detail.as_str() {
        CANCELLED => AppError::new("error.cancelled", json!({})),
        OLD_CPU => AppError::new("error.old_cpu", json!({})),
        _ => AppError::new("error.engine", json!({ "detail": detail })),
    }
}

/// A puzzle to play and the player's Elo before it.
#[derive(Serialize)]
pub struct NextPuzzle {
    #[serde(flatten)]
    pub puzzle: Puzzle,
    pub elo: i64,
}

/// The Elo after a puzzle, as the page shows it, the difference with the one shown before, and how much of
/// that difference is the bonus for speed.
#[derive(Serialize)]
pub struct PuzzlePoints {
    pub elo: i64,
    pub change: i64,
    pub speed: i64,
}

pub struct Reviews {
    pub library: PathBuf,
    pub cache: PathBuf,
    /// The cores of the device, and whether it is a phone: they decide the number of engines.
    pub cores: u32,
    pub phone: bool,
}

impl Reviews {
    pub fn settings_of(&self, library: &Library) -> Result<Settings, AppError> {
        Settings::read(library, self.cores, self.phone).map_err(AppError::storage)
    }

    pub fn settings(&self) -> Result<SettingsAndSpace, AppError> {
        let settings = self.settings_of(&open_library(&self.library)?)?;
        // the panel opens even if the cache does not
        let used = Cache::open(&self.cache, None).and_then(|mut cache| cache.used_bytes());
        Ok(SettingsAndSpace {
            settings,
            cache_used_bytes: used.unwrap_or(0),
        })
    }

    pub fn save_settings(&self, settings: Settings) -> Result<SettingsAndSpace, AppError> {
        let settings = settings.inside(self.cores);
        settings
            .write(&mut open_library(&self.library)?)
            .map_err(AppError::storage)?;
        // opening the cache applies the limit
        let used = Cache::open(&self.cache, settings.limit_bytes())
            .and_then(|mut cache| cache.used_bytes());
        Ok(SettingsAndSpace {
            settings,
            cache_used_bytes: used.map_err(AppError::storage)?,
        })
    }

    /// What the engine panel offers and says; `error` is why the engines did not start.
    pub fn limits(&self, error: Option<AppError>) -> Value {
        let default = Settings::default_for(self.cores, self.phone);
        json!({
            "cores": self.cores,
            "engines": { "min": 1, "max": self.cores, "default": default.engines },
            "depth": { "min": DEPTH_MIN, "max": DEPTH_MAX, "default": default.depth },
            "version": BUNDLED_ENGINE_ID.split(" hash ").next(),
            "error": error,
        })
    }

    pub fn saved_review(&self, id: i64) -> Result<SavedReview, AppError> {
        let stored = stored_game(&open_library(&self.library)?, id)?;
        self.cached_review(&stored, true)
    }

    /// The games of these ids that are there, in their order. A game that does not read has no
    /// opening, one without a saved review no accuracy.
    pub fn game_details(&self, ids: &[i64]) -> Result<Vec<GameDetails>, AppError> {
        let library = open_library(&self.library)?;
        let mut games = Vec::new();
        for &id in ids {
            games.extend(library.game(id).map_err(AppError::storage)?);
        }
        drop(library);
        let details = games.iter().map(|stored| GameDetails {
            id: stored.id,
            opening: read_game(&stored.game.pgn, &BOOK)
                .ok()
                .and_then(|game| game.opening)
                .map(|(_, name)| name),
            accuracy: self
                .cached_review(stored, false)
                .ok()
                .map(|review| review.analysis.accuracy),
        });
        Ok(details.collect())
    }

    /// The deepest analysis whose positions are all in the cache. No engine, so no lock on them.
    /// `used`: what it reads counts as used, so that the size limit drops it later.
    fn cached_review(&self, stored: &StoredGame, used: bool) -> Result<SavedReview, AppError> {
        let none = || AppError::new("error.no_review", json!({}));
        let key = game_key(stored);
        let cache = Cache::open(&self.cache, None).map_err(AppError::storage)?;
        let depths = cache
            .analyzed(BUNDLED_ENGINE_ID, std::slice::from_ref(&key))
            .map_err(AppError::storage)?;
        let depth = depths.get(&key).and_then(|d| d.last().copied());
        let depth = depth.ok_or_else(none)?;
        let ratings = stored.analysis_ratings();
        let mut pool = Pool::cache_only(cache, BUNDLED_ENGINE_ID.to_string());
        if !used {
            pool = pool.keep_order();
        }
        let analysis = analyze_game(
            &stored.game.pgn,
            ratings.white,
            ratings.black,
            &BOOK,
            &mut pool,
            &Variant::one_pass(depth),
            &Model::default(),
            None,
            &mut |_| {},
        )
        // a position went away meanwhile
        .map_err(|_| none())?;
        Ok(SavedReview { depth, analysis })
    }

    /// The band of `puzzles::band` for the next puzzle; None until the player chooses the Elo to start from.
    pub fn puzzle_band(&self, random: f64) -> Result<Option<i64>, AppError> {
        let elo = open_library(&self.library)?
            .puzzle_elo()
            .map_err(AppError::storage)?;
        Ok(elo.map(|now| band(now.elo, random)))
    }

    /// None until the player chooses the Elo to start from.
    pub fn puzzle(
        &self,
        open: impl FnOnce() -> Result<Puzzles, String>,
    ) -> Result<Option<NextPuzzle>, AppError> {
        let library = open_library(&self.library)?;
        let Some(now) = library.puzzle_elo().map_err(AppError::storage)? else {
            return Ok(None);
        };
        let seen = library.seen_puzzles().map_err(AppError::storage)?;
        open()
            .and_then(|puzzles| puzzles.near(now.elo, &seen))
            .map(|puzzle| {
                let elo = now.elo.round() as i64;
                Some(NextPuzzle { puzzle, elo })
            })
            .map_err(|_| AppError::new("error.puzzle_db", json!({})))
    }

    pub fn start_puzzles(&self, elo: i64) -> Result<(), AppError> {
        open_library(&self.library)?
            .start_puzzles(elo as f64, now())
            .map_err(AppError::storage)
    }

    pub fn save_puzzle(&self, id: &str, result: &PuzzleResult) -> Result<PuzzlePoints, AppError> {
        let (before, after, slow) = open_library(&self.library)?
            .save_puzzle(id, result, now())
            .map_err(AppError::storage)?;
        let elo = after.elo.round() as i64;
        Ok(PuzzlePoints {
            elo,
            change: elo - before.elo.round() as i64,
            speed: elo - slow.elo.round() as i64,
        })
    }
}
