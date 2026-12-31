//! The commands of the review: analysis, saved reviews, explorer, settings and puzzles.
use std::ops::Deref;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, LazyLock, Mutex, MutexGuard, PoisonError, TryLockError};

use review_core::ByColor;
use review_core::analysis::Analysis;
use review_core::cache::Cache;
use review_core::commands::reviews::{
    self, DEPTH_MAX, DEPTH_MIN, GameDetails, NextPuzzle, Progress, PuzzlePoints, SavedReview,
    Settings, SettingsAndSpace, check_position, engine_error, game_key,
};
use review_core::commands::{AppError, BOOK, open_library, stored_game};
use review_core::game::read_game;
#[cfg(target_os = "android")]
use review_core::linked::LinkedIo;
use review_core::live::{self, Event, Explored, Variant, analyze_game};
use review_core::model::Model;
use review_core::pool::{CANCELLED, Pool, start_pool};
#[cfg(not(target_os = "android"))]
use review_core::process::ProcessIo;
use review_core::puzzle_elo::PuzzleResult;
use review_core::puzzles::Puzzles;
use review_core::uci::{BUNDLED_ENGINE_ID, HASH_MB};
use serde_json::{Value, json};
use tauri::State;
use tauri::ipc::Channel;

use crate::games::blocking;

#[cfg(target_os = "android")]
static PUZZLES: &[u8] = include_bytes!("../../../engine/puzzles.db");

fn cores() -> u32 {
    // the kernel's list, such as "0-7": Android may give the app fewer cores for a while
    #[cfg(target_os = "android")]
    if let Some(last) = std::fs::read_to_string("/sys/devices/system/cpu/possible")
        .ok()
        .and_then(|list| list.trim().rsplit(['-', ',']).next()?.parse::<u32>().ok())
    {
        return last + 1;
    }
    std::thread::available_parallelism().map_or(1, |n| n.get() as u32)
}

/// The commands of the core, and the engines of this device.
pub struct Reviews {
    saved: reviews::Reviews,
    /// The folder that holds engine/stockfish.exe and engine/puzzles.db.
    #[cfg_attr(target_os = "android", allow(dead_code))]
    resources: PathBuf,
    /// The engines, on from the first search; whoever searches holds the lock.
    pool: Mutex<Option<Pool>>,
    /// Why the last start of the engines failed; None once one works.
    start_error: Mutex<Option<String>>,
    /// The number of the last analysis, and of the last explore: an older one is cancelled.
    analysis: Arc<AtomicU64>,
    explore: Arc<AtomicU64>,
}

impl Deref for Reviews {
    type Target = reviews::Reviews;

    fn deref(&self) -> &reviews::Reviews {
        &self.saved
    }
}

impl Reviews {
    pub fn new(library: PathBuf, cache: PathBuf, resources: PathBuf) -> Reviews {
        Reviews {
            saved: reviews::Reviews {
                library,
                cache,
                cores: cores(),
                phone: cfg!(target_os = "android"),
            },
            resources,
            pool: Mutex::new(None),
            start_error: Mutex::new(None),
            analysis: Arc::default(),
            explore: Arc::default(),
        }
    }

    /// Stops the analysis and the explores that are running or waiting. Gives the number of the
    /// next analysis.
    fn stop(&self) -> u64 {
        self.explore.fetch_add(1, Ordering::SeqCst);
        self.analysis.fetch_add(1, Ordering::SeqCst) + 1
    }

    /// Replaces the explore before this one, never an analysis.
    fn next_explore(&self) -> u64 {
        self.explore.fetch_add(1, Ordering::SeqCst) + 1
    }

    /// The engines, once nobody else is searching; `waiting` runs if somebody is.
    fn engines(&self, waiting: impl FnOnce()) -> MutexGuard<'_, Option<Pool>> {
        match self.pool.try_lock() {
            Ok(pool) => return pool,
            Err(TryLockError::Poisoned(e)) => return e.into_inner(),
            Err(TryLockError::WouldBlock) => {}
        }
        waiting();
        self.pool.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// `n` new engines in the place of the ones there.
    fn start(&self, pool: &mut Option<Pool>, n: u32) -> Result<(), AppError> {
        // the old ones end first, so that their memory is free
        *pool = None;
        #[cfg(target_os = "android")]
        let started = start_pool(n as usize, HASH_MB, LinkedIo::new);
        #[cfg(not(target_os = "android"))]
        let started = {
            let exe = self.resources.join("engine").join("stockfish.exe");
            start_pool(n as usize, HASH_MB, || ProcessIo::spawn(&exe))
        };
        let started = started.and_then(|(new, name)| {
            let id = format!("{name} hash {HASH_MB}");
            // saved reviews are read under BUNDLED_ENGINE_ID
            match id == BUNDLED_ENGINE_ID {
                true => Ok(new),
                false => Err(format!("{id} is not {BUNDLED_ENGINE_ID}")),
            }
        });
        *pool = Some(self.keep(started)?);
        Ok(())
    }

    fn start_error(&self) -> MutexGuard<'_, Option<String>> {
        self.start_error
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
    }

    /// Keeps why a start failed, for `limits`.
    fn keep(&self, started: Result<Pool, String>) -> Result<Pool, AppError> {
        *self.start_error() = started.as_ref().err().cloned();
        started.map_err(engine_error)
    }

    /// What the engine panel offers and says. No lock on the engines.
    fn limits(&self) -> Value {
        self.saved
            .limits(self.start_error().clone().map(engine_error))
    }

    /// Gives the engines the cache and what cancels search `number` of `last`. False: no cache.
    fn prepare(
        &self,
        pool: &mut Pool,
        settings: &Settings,
        last: &Arc<AtomicU64>,
        number: u64,
    ) -> bool {
        // a cache that does not open costs the saved review, not the analysis
        let cache = Cache::open(&self.cache, settings.limit_bytes()).ok();
        let cached = cache.is_some();
        pool.set_cache(cache.map(|cache| (cache, BUNDLED_ENGINE_ID.to_string())));
        let last = last.clone();
        pool.set_cancel(Some(Box::new(move || {
            last.load(Ordering::SeqCst) != number
        })));
        cached
    }

    /// `number` comes from `stop`.
    fn analyze(
        &self,
        number: u64,
        id: i64,
        depth: u32,
        progress: &dyn Fn(Progress),
    ) -> Result<Analysis, AppError> {
        let library = open_library(&self.library)?;
        let stored = stored_game(&library, id)?;
        let pgn = &stored.game.pgn;
        // here and not from the analysis, whose errors are all the engine's then
        read_game(pgn, &BOOK)
            .map_err(|e| AppError::new("error.unreadable_game", json!({ "detail": e })))?;
        let mut guard = self.engines(|| progress(Progress::Waiting));
        if self.analysis.load(Ordering::SeqCst) != number {
            return Err(engine_error(CANCELLED.to_string()));
        }
        let settings = self.settings_of(&library)?;
        // an engine that failed has left the pool
        if guard.as_ref().map(Pool::len) != Some(settings.engines as usize) {
            progress(Progress::Starting);
            self.start(&mut guard, settings.engines)?;
        }
        let pool = guard.as_mut().expect("the engines are on");
        if !self.prepare(pool, &settings, &self.analysis, number) {
            progress(Progress::Unsaved);
        }
        let ratings = stored.analysis_ratings();
        analyze_game(
            pgn,
            ratings.white,
            ratings.black,
            &BOOK,
            pool,
            &Variant::one_pass(depth.clamp(DEPTH_MIN, DEPTH_MAX)),
            &Model::default(),
            Some(&game_key(&stored)),
            &mut |event| match event {
                Event::Answer { done, total, .. } => {
                    progress(Progress::Searching { done, total });
                    if done == total {
                        progress(Progress::Classifying);
                    }
                }
                Event::Ply(m) => progress(m.into()),
                Event::CacheOff(_) => progress(Progress::Unsaved),
            },
        )
        .map_err(engine_error)
    }

    /// `number` comes from `next_explore`.
    fn explore(
        &self,
        number: u64,
        start_fen: &str,
        moves: &[String],
        ratings: ByColor<Option<i64>>,
        depth: u32,
    ) -> Result<Explored, AppError> {
        // here and not from the search, whose errors are all the engine's then
        check_position(start_fen, moves)?;
        let mut guard = self.engines(|| {});
        if self.explore.load(Ordering::SeqCst) != number {
            return Err(engine_error(CANCELLED.to_string()));
        }
        let settings = self.settings_of(&open_library(&self.library)?)?;
        // one position after the other: more engines wait for the next analysis
        if guard.as_ref().is_none_or(|pool| pool.len() == 0) {
            self.start(&mut guard, 1)?;
        }
        let pool = guard.as_mut().expect("the engines are on");
        self.prepare(pool, &settings, &self.explore, number);
        let depth = depth.clamp(DEPTH_MIN, DEPTH_MAX);
        live::explore(
            start_fen,
            moves,
            ratings,
            &BOOK,
            pool,
            depth,
            &Model::default(),
        )
        .map_err(engine_error)
    }

    fn puzzle(&self) -> Result<Option<NextPuzzle>, AppError> {
        #[cfg(target_os = "android")]
        let open = || Puzzles::from_bytes(PUZZLES);
        #[cfg(not(target_os = "android"))]
        let open = || Puzzles::open(&self.resources.join("engine").join("puzzles.db"));
        self.saved.puzzle(open)
    }
}

/// Reads the openings before the first review needs them.
pub fn load_openings() {
    std::thread::spawn(|| LazyLock::force(&BOOK));
}

#[tauri::command]
pub fn engine_limits(reviews: State<'_, Arc<Reviews>>) -> Value {
    reviews.limits()
}

#[tauri::command]
pub async fn settings(reviews: State<'_, Arc<Reviews>>) -> Result<SettingsAndSpace, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.settings()).await
}

#[tauri::command]
pub async fn save_settings(
    reviews: State<'_, Arc<Reviews>>,
    settings: Settings,
) -> Result<SettingsAndSpace, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.save_settings(settings)).await
}

#[tauri::command]
pub async fn saved_review(
    reviews: State<'_, Arc<Reviews>>,
    id: i64,
) -> Result<SavedReview, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.saved_review(id)).await
}

#[tauri::command]
pub async fn game_details(
    reviews: State<'_, Arc<Reviews>>,
    ids: Vec<i64>,
) -> Result<Vec<GameDetails>, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.game_details(&ids)).await
}

#[tauri::command]
pub async fn analyze(
    reviews: State<'_, Arc<Reviews>>,
    id: i64,
    depth: u32,
    on_progress: Channel<Progress>,
) -> Result<Analysis, AppError> {
    let reviews = reviews.inner().clone();
    let number = reviews.stop();
    blocking(move || {
        // a page that has gone away does not listen
        reviews.analyze(number, id, depth, &|step| drop(on_progress.send(step)))
    })
    .await
}

#[tauri::command]
pub fn cancel_analysis(reviews: State<'_, Arc<Reviews>>) {
    reviews.stop();
}

#[tauri::command]
pub async fn explore(
    reviews: State<'_, Arc<Reviews>>,
    start_fen: String,
    moves: Vec<String>,
    ratings: ByColor<Option<i64>>,
    depth: u32,
) -> Result<Explored, AppError> {
    let reviews = reviews.inner().clone();
    let number = reviews.next_explore();
    blocking(move || reviews.explore(number, &start_fen, &moves, ratings, depth)).await
}

#[tauri::command]
pub async fn puzzle(reviews: State<'_, Arc<Reviews>>) -> Result<Option<NextPuzzle>, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.puzzle()).await
}

#[tauri::command]
pub async fn start_puzzles(reviews: State<'_, Arc<Reviews>>, elo: i64) -> Result<(), AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.start_puzzles(elo)).await
}

#[tauri::command]
pub async fn save_puzzle(
    reviews: State<'_, Arc<Reviews>>,
    id: String,
    result: PuzzleResult,
) -> Result<PuzzlePoints, AppError> {
    let reviews = reviews.inner().clone();
    blocking(move || reviews.save_puzzle(&id, &result)).await
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use std::path::Path;
    use std::process::Command;
    use std::sync::mpsc::{Receiver, Sender, channel};
    use std::thread;
    use std::time::Duration;

    use review_core::commands::reviews::{analyzed_depths, default_engines};
    use review_core::engine::{Engine, EngineRequest, Line};
    use review_core::library::{MonthState, Side, Site, SiteGame, StoredGame, Winner};
    use review_core::pool::OLD_CPU;
    use review_core::puzzles::Puzzle;
    use review_core::replay::ReplayEngine;

    const PGN: &str = include_str!("../../../core/tests/data/mini.pgn");
    const ANSWERS: &str = include_str!("../../../core/tests/data/mini.engine.json");
    const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    const NO_RATINGS: ByColor<Option<i64>> = ByColor {
        white: None,
        black: None,
    };

    /// Reviews in an empty folder, with these PGNs as games 1, 2, ...; one engine.
    fn reviews(name: &str, resources: &Path, pgns: &[&str]) -> Reviews {
        let dir = std::env::temp_dir().join(format!("reviews-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let reviews = Reviews::new(
            dir.join("library.db"),
            dir.join("cache.db"),
            resources.to_path_buf(),
        );
        let side = |name: &str| Side {
            name: name.to_string(),
            rating: None,
            ai_level: None,
        };
        let month = "2026-12".parse().unwrap();
        let games: Vec<SiteGame> = (1..)
            .zip(pgns)
            .map(|(i, pgn)| SiteGame {
                site_id: format!("g{i}"),
                month,
                started_ms: None,
                ended_at: i,
                white: side("alpha"),
                black: side("beta"),
                winner: Winner::Draw,
                time_class: "blitz".to_string(),
                time_control: "180".to_string(),
                pgn: pgn.to_string(),
            })
            .collect();
        let state = MonthState {
            fetched_at: 0,
            etag: None,
            ongoing: false,
            complete: true,
        };
        let mut library = open_library(&reviews.library).unwrap();
        library
            .save_month(Site::ChessCom, "alpha", month, &games, &state)
            .unwrap();
        library.set_setting("engines", "1").unwrap();
        reviews
    }

    /// The project folder, which has engine/ as the installed app does; None without the exe.
    fn project() -> Option<PathBuf> {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        if !root.join("engine/stockfish.exe").exists() {
            eprintln!("skipped: engine/stockfish.exe is missing");
            return None;
        }
        Some(root)
    }

    /// The recorded engine; each search is announced, then waits until `gate` closes.
    struct GatedEngine {
        engine: ReplayEngine,
        started: Sender<()>,
        gate: Receiver<()>,
    }

    impl Engine for GatedEngine {
        fn analyse(&mut self, request: &EngineRequest) -> Result<Vec<Line>, String> {
            let _ = self.started.send(());
            let _ = self.gate.recv();
            self.engine.analyse(request)
        }
    }

    /// Puts a gated engine in the place of Stockfish; gives its searches and the gate.
    fn gated(reviews: &Reviews) -> (Receiver<()>, Sender<()>) {
        let (engine, _) = ReplayEngine::from_json(ANSWERS).unwrap();
        let ((started, searches), (gate, closed)) = (channel(), channel());
        let engine = GatedEngine {
            engine,
            started,
            gate: closed,
        };
        *reviews.pool.lock().unwrap() = Some(Pool::new(vec![Box::new(engine)]).unwrap());
        (searches, gate)
    }

    /// The searches of the 24 positions of `PGN` on one engine, each followed by the move it
    /// completes; the last search says `Classifying` before its move.
    fn steps_of(analysis: &Analysis) -> Vec<Progress> {
        let mut steps = Vec::new();
        for done in 1..=24 {
            steps.push(Progress::Searching { done, total: 24 });
            if done == 24 {
                steps.push(Progress::Classifying);
            }
            if done > 1 {
                let m = &analysis.moves[done - 2];
                steps.push(Progress::Ply {
                    move_number: m.move_number,
                    color: m.color,
                    san: m.san.clone(),
                    classification: m.classification,
                    eval_white_cp: m.eval_white_cp,
                });
            }
        }
        steps
    }

    fn details(reviews: &Reviews, ids: &[i64]) -> Value {
        serde_json::to_value(reviews.game_details(ids).unwrap()).unwrap()
    }

    fn key<T>(result: Result<T, AppError>) -> String {
        let error = result.err().expect("an error");
        serde_json::to_value(error).unwrap()["key"]
            .as_str()
            .unwrap()
            .to_string()
    }

    #[test]
    fn test_defaults() {
        for (cores, pc, phone) in [(1, 1, 1), (2, 1, 1), (4, 3, 2), (8, 6, 4), (16, 12, 8)] {
            assert_eq!(default_engines(cores, false), pc, "{cores} cores");
            assert_eq!(default_engines(cores, true), phone, "{cores} cores");
        }
        let default = Settings::default_for(8, false);
        assert_eq!((default.depth, default.explore_depth), (15, 15));
        assert_eq!(default.cache_limit_mb, None);
    }

    #[test]
    fn test_settings_stay_inside_the_range() {
        let reviews = reviews("settings", Path::new("nowhere"), &[]);
        let settings = |depth, explore_depth, engines, cache_limit_mb| Settings {
            depth,
            explore_depth,
            engines,
            cache_limit_mb,
        };
        let read = || reviews.settings().unwrap().settings;
        for (sent, saved) in [
            (settings(9, 23, 0, Some(700)), settings(10, 22, 1, None)),
            (
                settings(23, 9, 9999, Some(500)),
                settings(22, 10, cores(), Some(500)),
            ),
            (settings(12, 18, 1, None), settings(12, 18, 1, None)),
        ] {
            let answer = reviews.save_settings(sent).unwrap();
            assert_eq!(answer.settings, saved);
            assert!(answer.cache_used_bytes > 0);
            assert_eq!(read(), saved);
        }
        let mut library = open_library(&reviews.library).unwrap();
        for name in ["depth", "explore_depth", "engines", "cache_limit_mb"] {
            library.set_setting(name, "many").unwrap();
        }
        assert_eq!(read(), Settings::default_for(cores(), false));
    }

    #[test]
    fn test_the_app_analysis_is_the_one_of_analyze() {
        let Some(root) = project() else { return };
        let reviews = reviews("same", &root, &[PGN]);
        let steps = Mutex::new(Vec::new());
        let ours = reviews.analyze(reviews.stop(), 1, 10, &|step| {
            steps.lock().unwrap().push(step)
        });
        let ours = ours.unwrap();
        let mut expected = vec![Progress::Starting];
        expected.extend(steps_of(&ours));
        let ours = serde_json::to_value(ours).unwrap();

        let out = reviews.library.with_file_name("out");
        let status = Command::new(env!("CARGO"))
            .args([
                "run",
                "--release",
                "--bin",
                "analyze",
                "--manifest-path",
                "core/Cargo.toml",
            ])
            .args([
                "--",
                "--variant",
                "d10",
                "--pgn-dir",
                "core/tests/data",
                "--out",
            ])
            .arg(&out)
            .arg("mini")
            .current_dir(&root)
            .status();
        assert!(status.unwrap().success());
        let theirs = std::fs::read_to_string(out.join("mini.analysis.json")).unwrap();
        assert_eq!(ours, serde_json::from_str::<Value>(&theirs).unwrap());

        assert_eq!(steps.into_inner().unwrap(), expected);
    }

    #[test]
    fn test_each_move_is_reported_once_in_game_order() {
        let reviews = reviews("plies", Path::new("nowhere"), &[PGN]);
        drop(gated(&reviews));
        let steps = Mutex::new(Vec::new());
        let analysis = reviews.analyze(reviews.stop(), 1, 15, &|step| {
            steps.lock().unwrap().push(step)
        });
        let analysis = analysis.unwrap();
        let steps = steps.into_inner().unwrap();
        assert_eq!(steps, steps_of(&analysis));

        let first = &analysis.moves[0];
        assert_eq!(
            serde_json::to_value(&steps[2]).unwrap(),
            json!({
                "step": "ply",
                "move_number": 1,
                "color": "white",
                "san": first.san,
                "classification": first.classification,
                "eval_white_cp": first.eval_white_cp,
            })
        );
    }

    #[test]
    fn test_game_details_reads_opening_and_accuracy() {
        let reviews = reviews("details", Path::new("nowhere"), &[PGN, PGN]);
        drop(gated(&reviews));
        reviews.analyze(reviews.stop(), 1, 15, &|_| {}).unwrap();
        let cached = || std::fs::read(&reviews.cache).unwrap();
        let before = cached();
        let found = details(&reviews, &[2, 1]);
        // reading for the list leaves the cache as it was, so it does not count as a use
        assert_eq!(cached(), before);
        let saved = reviews.saved_review(1).unwrap().analysis;
        assert_ne!(cached(), before, "opening a review counts as a use");
        let opening = saved.opening.unwrap().name;
        let accuracy = serde_json::to_value(saved.accuracy).unwrap();
        assert_eq!(
            found,
            json!([
                // the same moves, so game 2 is in the cache but was never analyzed
                { "id": 2, "opening": opening, "accuracy": null },
                { "id": 1, "opening": opening, "accuracy": accuracy },
            ])
        );
    }

    #[test]
    fn test_game_details_without_an_analysis() {
        let bad = "[SetUp \"1\"]\n[FEN \"8/8/8/8/8/8/8/8 w - - 0 1\"]\n\n1. e4 *\n";
        let reviews = reviews("undetailed", Path::new("nowhere"), &[PGN, bad]);
        let opening = read_game(PGN, &BOOK).unwrap().opening.unwrap().1;
        let expected = json!([
            { "id": 1, "opening": opening, "accuracy": null },
            { "id": 2, "opening": null, "accuracy": null },
        ]);
        assert_eq!(details(&reviews, &[1, 2]), expected);
        std::fs::write(&reviews.cache, [b'x'; 8192]).unwrap();
        assert_eq!(details(&reviews, &[1, 2]), expected);
    }

    #[test]
    fn test_game_details_skips_an_unknown_id() {
        let reviews = reviews("unknown", Path::new("nowhere"), &[PGN]);
        let found = details(&reviews, &[7, 1, 8]);
        assert_eq!(found.as_array().unwrap().len(), 1);
        assert_eq!(found[0]["id"], 1);
    }

    #[test]
    fn test_game_details_works_while_the_engines_search() {
        let reviews = reviews("searching", Path::new("nowhere"), &[PGN, PGN]);
        drop(gated(&reviews));
        reviews.analyze(reviews.stop(), 1, 15, &|_| {}).unwrap();
        let idle = details(&reviews, &[1, 2]);
        let (searches, gate) = gated(&reviews);
        thread::scope(|scope| {
            // another depth is not in the cache, so this search holds the engines
            let running = scope.spawn(|| reviews.analyze(reviews.stop(), 2, 16, &|_| {}));
            searches.recv().unwrap();
            assert_eq!(details(&reviews, &[1, 2]), idle);
            drop(gate);
            // the recorded answers are all at depth 15
            assert!(running.join().unwrap().is_err());
        });
    }

    struct DeadEngine;

    impl Engine for DeadEngine {
        fn analyse(&mut self, _: &EngineRequest) -> Result<Vec<Line>, String> {
            Err("gone".to_string())
        }
    }

    #[test]
    fn test_engine_limits_say_why_the_engines_did_not_start() {
        let mut reviews = reviews("limits", Path::new("nowhere"), &[PGN]);
        assert_eq!(reviews.limits()["version"], "Stockfish 19");
        assert_eq!(reviews.limits()["error"], Value::Null);
        assert!(reviews.analyze(reviews.stop(), 1, 15, &|_| {}).is_err());
        assert_eq!(reviews.limits()["error"]["key"], "error.engine");
        // a phone's processor, which no PC can stand in for
        assert!(reviews.keep(Err(OLD_CPU.to_string())).is_err());
        assert_eq!(reviews.limits()["error"]["key"], "error.old_cpu");

        let Some(root) = project() else { return };
        reviews.resources = root;
        let number = reviews.next_explore();
        reviews.explore(number, START, &[], NO_RATINGS, 10).unwrap();
        assert_eq!(reviews.limits()["error"], Value::Null);
        // an engine that dies while it searches is not a start that failed
        *reviews.pool.lock().unwrap() = Some(Pool::new(vec![Box::new(DeadEngine)]).unwrap());
        assert!(reviews.analyze(reviews.stop(), 1, 15, &|_| {}).is_err());
        assert_eq!(reviews.limits()["error"], Value::Null);
    }

    #[test]
    fn test_an_unreadable_game_does_not_break_the_next() {
        let bad = "[SetUp \"1\"]\n[FEN \"8/8/8/8/8/8/8/8 w - - 0 1\"]\n\n1. e4 *\n";
        let reviews = reviews("unreadable", Path::new("nowhere"), &[bad, PGN]);
        drop(gated(&reviews));
        let analyze = |id| reviews.analyze(reviews.stop(), id, 15, &|_| {});
        assert_eq!(key(analyze(1)), "error.unreadable_game");
        assert_eq!(key(analyze(3)), "error.game_not_found");
        assert_eq!(analyze(2).unwrap().moves.len(), 23);
        let number = reviews.next_explore();
        let explored = reviews.explore(number, "8/8/8/8/8/8/8/8 w - - 0 1", &[], NO_RATINGS, 15);
        assert_eq!(key(explored), "error.invalid_position");
    }

    #[test]
    fn test_a_missing_engine_is_an_error() {
        let reviews = reviews("engineless", Path::new("nowhere"), &[PGN]);
        let result = reviews.analyze(reviews.stop(), 1, 15, &|_| {});
        assert_eq!(key(result), "error.engine");
    }

    #[test]
    fn test_a_puzzle_moves_the_elo() {
        let nowhere = reviews("no puzzles", Path::new("nowhere"), &[]);
        assert!(nowhere.puzzle().unwrap().is_none());
        nowhere.start_puzzles(1200).unwrap();
        assert_eq!(key(nowhere.puzzle()), "error.puzzle_db");

        let Some(root) = project() else { return };
        let reviews = reviews("puzzles", &root, &[]);
        let result = |puzzle: &Puzzle, moves_right| PuzzleResult {
            rating: puzzle.rating,
            moves: 1,
            moves_right,
            seconds: 0.0,
        };
        reviews.start_puzzles(1200).unwrap();
        let first = reviews.puzzle().unwrap().unwrap();
        assert_eq!(first.elo, 1200);
        assert!((1000..=1300).contains(&first.puzzle.rating));
        let won = reviews
            .save_puzzle(&first.puzzle.id, &result(&first.puzzle, 1))
            .unwrap();
        assert!((1..=40).contains(&won.change));
        assert_eq!(won.elo, 1200 + won.change);
        assert!(0 < won.speed && won.speed < won.change); // at once: the whole bonus
        let second = reviews.puzzle().unwrap().unwrap();
        assert_eq!(second.elo, won.elo);
        let lost = reviews
            .save_puzzle(&second.puzzle.id, &result(&second.puzzle, 0))
            .unwrap();
        assert!(lost.change < 0);
        assert_eq!(lost.elo, won.elo + lost.change);
        assert_eq!(lost.speed, 0);
    }

    #[test]
    fn test_a_phone_too_old_for_stockfish_has_its_own_error() {
        let error: Result<(), AppError> = Err(engine_error(OLD_CPU.to_string()));
        assert_eq!(key(error), "error.old_cpu");
    }

    #[test]
    fn test_a_review_that_cannot_be_saved_is_said() {
        let reviews = reviews("unsaved", Path::new("nowhere"), &[PGN]);
        let garbage = || std::fs::write(&reviews.cache, [b'x'; 8192]).unwrap();
        // a file that is no database from the start, then one that stops being one halfway
        for broken_from_the_start in [true, false] {
            let _ = std::fs::remove_file(&reviews.cache);
            if broken_from_the_start {
                garbage();
            }
            let (searches, gate) = gated(&reviews);
            let (steps, seen) = channel();
            thread::scope(|scope| {
                let reviews = &reviews;
                let analysis = scope.spawn(move || {
                    reviews.analyze(reviews.stop(), 1, 15, &|step| steps.send(step).unwrap())
                });
                searches.recv().unwrap();
                if !broken_from_the_start {
                    garbage();
                }
                drop(gate);
                assert_eq!(analysis.join().unwrap().unwrap().moves.len(), 23);
            });
            let said = seen.try_iter().filter(|s| *s == Progress::Unsaved).count();
            assert_eq!(said, 1, "broken from the start: {broken_from_the_start}");
        }
    }

    #[test]
    fn test_another_number_of_engines_starts_them_again() {
        if cores() < 2 {
            return;
        }
        let reviews = reviews("restarted", Path::new("nowhere"), &[PGN]);
        drop(gated(&reviews));
        let mut library = open_library(&reviews.library).unwrap();
        library.set_setting("engines", "2").unwrap();
        let (steps, seen) = channel();
        let result = reviews.analyze(reviews.stop(), 1, 15, &|step| steps.send(step).unwrap());
        // one engine is on, and there is no exe for the two asked for
        assert_eq!(key(result), "error.engine");
        assert_eq!(seen.try_iter().collect::<Vec<_>>(), [Progress::Starting]);
    }

    #[test]
    fn test_a_new_analysis_cancels_the_running_one() {
        let reviews = reviews("replaced", Path::new("nowhere"), &[PGN, PGN]);
        let (searches, gate) = gated(&reviews);
        let first = reviews.stop();
        thread::scope(|scope| {
            let old = scope.spawn(|| reviews.analyze(first, 1, 15, &|_| {}));
            searches.recv().unwrap();
            let (steps, seen) = channel();
            let second = reviews.stop();
            let reviews = &reviews;
            let new = scope
                .spawn(move || reviews.analyze(second, 2, 15, &|step| steps.send(step).unwrap()));
            assert_eq!(seen.recv().unwrap(), Progress::Waiting);
            drop(gate);
            assert_eq!(key(old.join().unwrap()), "error.cancelled");
            assert_eq!(new.join().unwrap().unwrap().moves.len(), 23);
            // the search that was running is kept: the new analysis does not start from zero
            assert_eq!(searches.try_iter().count(), 23);
            assert_eq!(
                seen.recv().unwrap(),
                Progress::Searching { done: 1, total: 24 }
            );
        });
    }

    #[test]
    fn test_reopening_starts_no_engine() {
        let reviews = reviews("reopened", Path::new("nowhere"), &[PGN, PGN]);
        assert_eq!(key(reviews.saved_review(1)), "error.no_review");
        drop(gated(&reviews));
        let fresh = reviews.analyze(reviews.stop(), 1, 15, &|_| {}).unwrap();
        // as while an analysis runs: somebody else has the engines
        let mut pool = reviews.pool.lock().unwrap();
        *pool = None;
        let saved = reviews.saved_review(1).unwrap();
        assert_eq!(saved.depth, 15);
        assert_eq!(
            serde_json::to_value(saved.analysis).unwrap(),
            serde_json::to_value(fresh).unwrap()
        );
        assert_eq!(key(reviews.saved_review(2)), "error.no_review");
        assert!(pool.is_none());

        let library = open_library(&reviews.library).unwrap();
        let games: Vec<StoredGame> = [1, 2].map(|id| library.game(id).unwrap().unwrap()).to_vec();
        let depths = analyzed_depths(&reviews.cache, &games);
        assert_eq!(depths, HashMap::from([(1, vec![15])]));
    }

    #[test]
    fn test_a_new_explore_replaces_the_waiting_one() {
        let reviews = reviews("explored", Path::new("nowhere"), &[PGN]);
        let (searches, gate) = gated(&reviews);
        let explore = |number, moves: &[&str]| {
            let moves: Vec<String> = moves.iter().map(|m| m.to_string()).collect();
            reviews.explore(number, START, &moves, NO_RATINGS, 15)
        };
        let explore = &explore;
        let analysis = reviews.stop();
        thread::scope(|scope| {
            let analyzed = scope.spawn(|| reviews.analyze(analysis, 1, 15, &|_| {}));
            searches.recv().unwrap();
            let (first, second) = (reviews.next_explore(), reviews.next_explore());
            let old = scope.spawn(move || explore(first, &["e2e4"]));
            let new = scope.spawn(move || explore(second, &["e2e4", "e7e5"]));
            // time for both to wait for the engines; the results do not depend on it
            thread::sleep(Duration::from_millis(50));
            drop(gate);
            assert!(analyzed.join().unwrap().is_ok(), "an explore stopped it");
            assert_eq!(key(old.join().unwrap()), "error.cancelled");
            let explored = new.join().unwrap().unwrap();
            assert_eq!(explored.played.unwrap().uci, "e7e5");
        });
        let number = reviews.next_explore();
        reviews.stop();
        assert_eq!(key(explore(number, &[])), "error.cancelled");
    }
}
