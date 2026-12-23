#![allow(dead_code)]
//! Fake engine for the analysis tests, as tests/engine_replay.py ScriptedEngine.
use review_core::model::Model;
use std::collections::HashMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::thread;
use std::time::{Duration, Instant};

use review_core::analysis::{Analysis, analyze_pgn};
use review_core::engine::{Engine, EngineRequest, Line, Score};
use review_core::openings::Book;
use shakmaty::fen::Fen;
use shakmaty::{CastlingMode, Chess, Position};

/// Line i plays the i-th legal move of shakmaty (or of `lines`), every line scores cp_for(board).
pub struct ScriptedEngine<F: FnMut(&Chess) -> i32> {
    pub cp_for: F,
    /// FEN -> UCI moves of lines 1, 2, ... (python-chess order)
    pub lines: HashMap<String, Vec<String>>,
    /// FEN -> whole answer; cp_for is not called
    pub answers: HashMap<String, Vec<Line>>,
    /// (fen, multipv, start_fen, moves) of every request
    pub calls: Vec<(String, u32, String, Vec<String>)>,
}

/// 10 cp everywhere.
pub fn scripted() -> ScriptedEngine<impl FnMut(&Chess) -> i32> {
    scripted_with(|_| 10)
}

pub fn scripted_with<F: FnMut(&Chess) -> i32>(cp_for: F) -> ScriptedEngine<F> {
    ScriptedEngine {
        cp_for,
        lines: HashMap::new(),
        answers: HashMap::new(),
        calls: Vec::new(),
    }
}

impl<F: FnMut(&Chess) -> i32> ScriptedEngine<F> {
    pub fn with_lines(mut self, rows: &[(&str, &[&str])]) -> Self {
        for (fen, moves) in rows {
            let moves = moves.iter().map(|m| m.to_string()).collect();
            self.lines.insert(fen.to_string(), moves);
        }
        self
    }

    pub fn with_answer(mut self, fen: &str, lines: Vec<Line>) -> Self {
        self.answers.insert(fen.to_string(), lines);
        self
    }
}

impl<F: FnMut(&Chess) -> i32> Engine for ScriptedEngine<F> {
    fn analyse(&mut self, request: &EngineRequest) -> Result<Vec<Line>, String> {
        self.calls.push((
            request.fen.to_string(),
            request.multipv,
            request.start_fen.to_string(),
            request.moves.to_vec(),
        ));
        if let Some(lines) = self.answers.get(request.fen) {
            return Ok(lines.clone());
        }
        let board: Chess = request
            .fen
            .parse::<Fen>()
            .map_err(|e| e.to_string())?
            .into_position(CastlingMode::Standard)
            .map_err(|e| e.to_string())?;
        let cp = (self.cp_for)(&board);
        let ucis: Vec<String> = match self.lines.get(request.fen) {
            Some(ucis) => ucis.clone(),
            None => board
                .legal_moves()
                .iter()
                .map(|m| m.to_uci(CastlingMode::Standard).to_string())
                .collect(),
        };
        let infos: Vec<Line> = ucis
            .into_iter()
            .take(request.multipv.max(1) as usize)
            .map(|uci| Line {
                score: Score::Cp(cp),
                pv: vec![uci],
            })
            .collect();
        if infos.is_empty() {
            // Stockfish gives one line without moves: mated, or stalemate
            let score = if board.is_checkmate() {
                Score::Mate(0)
            } else {
                Score::Cp(0)
            };
            return Ok(vec![Line { score, pv: vec![] }]);
        }
        Ok(infos)
    }
}

/// Wraps an engine for the pool tests. It sleeps 1 to 8 ms, by position, so that the answers of
/// several engines come out of order. It can die: from its n-th search on, every call fails.
pub struct Lagged<E: Engine> {
    pub inner: E,
    dies_at: Option<usize>,
    panics_at: Option<usize>,
    waits_for_death: bool,
    death: Arc<AtomicBool>,
    meeting: Option<(usize, Arc<AtomicUsize>, Arc<AtomicUsize>)>,
    searches: usize,
}

impl<E: Engine> Lagged<E> {
    pub fn new(inner: E) -> Self {
        Lagged {
            inner,
            dies_at: None,
            panics_at: None,
            waits_for_death: false,
            death: Arc::new(AtomicBool::new(false)),
            meeting: None,
            searches: 0,
        }
    }

    /// From the n-th search (1-based) on, `analyse` fails with `engine died at search <k>`
    /// and sets `death` first.
    pub fn dying_at(mut self, n: usize, death: &Arc<AtomicBool>) -> Self {
        self.dies_at = Some(n);
        self.death = Arc::clone(death);
        self
    }

    /// From the n-th search (1-based) on, `analyse` sets `death` first and then panics.
    pub fn panicking_at(mut self, n: usize, death: &Arc<AtomicBool>) -> Self {
        self.panics_at = Some(n);
        self.death = Arc::clone(death);
        self
    }

    /// In its first search it adds itself to `announced`, then waits (3 s at most) until `of`
    /// engines have, and adds itself to `met` if they did.
    pub fn meeting(
        mut self,
        of: usize,
        announced: &Arc<AtomicUsize>,
        met: &Arc<AtomicUsize>,
    ) -> Self {
        self.meeting = Some((of, Arc::clone(announced), Arc::clone(met)));
        self
    }

    /// From its second search on, it waits (3 s at most) for `death`, so a dying engine gets
    /// its turns however the threads are scheduled.
    pub fn waiting_for(mut self, death: &Arc<AtomicBool>) -> Self {
        self.waits_for_death = true;
        self.death = Arc::clone(death);
        self
    }
}

impl<E: Engine> Engine for Lagged<E> {
    fn analyse(&mut self, request: &EngineRequest) -> Result<Vec<Line>, String> {
        self.searches += 1;
        if let (1, Some((of, announced, met))) = (self.searches, &self.meeting) {
            announced.fetch_add(1, Ordering::SeqCst);
            let start = Instant::now();
            while announced.load(Ordering::SeqCst) < *of && start.elapsed() < Duration::from_secs(3)
            {
                thread::sleep(Duration::from_millis(1));
            }
            if announced.load(Ordering::SeqCst) >= *of {
                met.fetch_add(1, Ordering::SeqCst);
            }
        }
        if self.waits_for_death && self.searches >= 2 {
            let start = Instant::now();
            while !self.death.load(Ordering::SeqCst) && start.elapsed() < Duration::from_secs(3) {
                thread::sleep(Duration::from_millis(1));
            }
        }
        let hash = request
            .fen
            .bytes()
            .fold(0u64, |h, b| h.wrapping_mul(31).wrapping_add(b as u64));
        thread::sleep(Duration::from_millis(1 + hash % 8));
        if self.dies_at.is_some_and(|n| self.searches >= n) {
            self.death.store(true, Ordering::SeqCst);
            return Err(format!("engine died at search {}", self.searches));
        }
        if self.panics_at.is_some_and(|n| self.searches >= n) {
            self.death.store(true, Ordering::SeqCst);
            panic!("engine panicked on purpose");
        }
        self.inner.analyse(request)
    }

    fn last_infos(&self) -> Option<Vec<serde_json::Value>> {
        self.inner.last_infos()
    }
}

/// A cache file path in the temp dir, named by the test and the process (the tests of a binary
/// run in parallel in one process), with no file left from an earlier run.
pub fn temp_db(name: &str) -> std::path::PathBuf {
    let path = std::env::temp_dir().join(format!("review-core-{name}-{}.db", std::process::id()));
    remove_db(&path);
    path
}

/// The database file and its rollback journal.
pub fn remove_db(path: &std::path::Path) {
    let _ = std::fs::remove_file(path);
    let _ = std::fs::remove_file(format!("{}-journal", path.display()));
}

/// analyze_pgn with the whole book, depth 15 and no Elo.
pub fn analyze(pgn: &str, engine: &mut dyn Engine) -> Analysis {
    analyze_pgn(
        pgn,
        None,
        None,
        engine,
        &Book::load(),
        15,
        &Model::default(),
    )
    .unwrap()
}
