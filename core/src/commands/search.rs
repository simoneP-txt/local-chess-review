//! A search of the web-app: the page runs the engines and brings their answers here, one at a time and in any
//! order. The app has `Pool`, whose threads a browser does not have.
use std::path::Path;

use serde::Serialize;
use serde_json::json;

use super::reviews::{
    DEPTH_MAX, DEPTH_MIN, Progress, Reviews, check_position, engine_error, game_key,
};
use super::{AppError, BOOK, open_library, stored_game};
use crate::ByColor;
use crate::analysis::{
    Analysis, Carry, MoveAnalysis, classify_ply, game_ucis, requests, summarize,
};
use crate::cache::{Cache, cache_key};
use crate::engine::{EngineRequest, Line};
use crate::game::{Game, game_from_moves, read_game};
use crate::live::{self, Explored, Variant};
use crate::model::Model;
use crate::pool::Pool;
use crate::uci::{BUNDLED_ENGINE_ID, position_command, read_answer};

/// A position to search with two lines, after a `ucinewgame`.
#[derive(Debug, Serialize)]
pub struct Todo {
    /// Its place in the game: 0 is the first position.
    pub index: usize,
    /// The UCI command.
    pub position: String,
    pub depth: u32,
}

pub struct Search {
    game: Game,
    ucis: Vec<String>,
    ratings: ByColor<Option<i64>>,
    depth: u32,
    model: Model,
    /// The answers by position; the ones before `first` are not needed.
    answers: Vec<Option<Vec<Line>>>,
    first: usize,
    /// Where the answers are kept; in memory once the file fails.
    cache: Cache,
    /// The name of the game in the index of the cache; None for an explored line.
    key: Option<String>,
    moves: Vec<MoveAnalysis>,
    carry: Carry,
}

impl Reviews {
    /// The analysis of a game, and the steps that the answers already in the cache make.
    pub fn begin_analysis(&self, id: i64, depth: u32) -> Result<(Search, Vec<Progress>), AppError> {
        let stored = stored_game(&open_library(&self.library)?, id)?;
        let game = read_game(&stored.game.pgn, &BOOK)
            .map_err(|e| AppError::new("error.unreadable_game", json!({ "detail": e })))?;
        let ratings = stored.analysis_ratings();
        let ratings = ByColor {
            white: ratings.white.or(game.white_elo),
            black: ratings.black.or(game.black_elo),
        };
        self.begin(game, ratings, depth, 0, Some(game_key(&stored)))
    }

    /// The class of the last move tried from a position: `live::explore` reads the last three positions.
    pub fn begin_explore(
        &self,
        start_fen: &str,
        moves: &[String],
        ratings: ByColor<Option<i64>>,
        depth: u32,
    ) -> Result<Search, AppError> {
        check_position(start_fen, moves)?;
        let game = game_from_moves(start_fen, moves, &BOOK).map_err(engine_error)?;
        let first = game.plies.len().saturating_sub(2);
        self.begin(game, ratings, depth, first, None)
            .map(|(search, _)| search)
    }

    fn begin(
        &self,
        game: Game,
        ratings: ByColor<Option<i64>>,
        depth: u32,
        first: usize,
        key: Option<String>,
    ) -> Result<(Search, Vec<Progress>), AppError> {
        let settings = self.settings_of(&open_library(&self.library)?)?;
        let mut steps = Vec::new();
        // a cache that does not open costs the saved review, not the analysis
        let cache = Cache::open(&self.cache, settings.limit_bytes()).or_else(|_| {
            steps.push(Progress::Unsaved);
            in_memory()
        })?;
        let mut search = Search {
            ucis: game_ucis(&game),
            answers: vec![None; game.plies.len() + 1],
            game,
            ratings,
            depth: depth.clamp(DEPTH_MIN, DEPTH_MAX),
            model: Model::default(),
            first,
            cache,
            key,
            moves: Vec::new(),
            carry: Carry::default(),
        };
        let mut found = Vec::new();
        for (index, key) in search.cache_keys().into_iter().enumerate().skip(first) {
            match search.cache.get(&key) {
                Ok(Some((lines, _))) => {
                    found.push(key);
                    steps.extend(search.take(index, lines)?);
                }
                Ok(None) => {}
                Err(_) => {
                    steps.push(search.leave_file()?);
                    break;
                }
            }
        }
        // before any new answer pushes old positions out: those of this game go last
        if search.cache.touch(&found).is_err() {
            steps.push(search.leave_file()?);
        }
        Ok((search, steps))
    }
}

fn in_memory() -> Result<Cache, AppError> {
    Cache::open(Path::new(":memory:"), None).map_err(AppError::storage)
}

impl Search {
    fn requests(&self) -> Vec<EngineRequest<'_>> {
        requests(&self.game, &self.ucis, self.depth)
    }

    fn cache_keys(&self) -> Vec<String> {
        let requests = self.requests();
        requests
            .iter()
            .map(|r| cache_key(r, BUNDLED_ENGINE_ID))
            .collect()
    }

    /// The positions without an answer, in game order.
    pub fn todo(&self) -> Vec<Todo> {
        self.requests()
            .iter()
            .enumerate()
            .skip(self.first)
            .filter(|(index, _)| self.answers[*index].is_none())
            .map(|(index, request)| Todo {
                index,
                position: position_command(request),
                depth: self.depth,
            })
            .collect()
    }

    /// `text` is what the engine wrote, up to "bestmove". An answer that does not read is not kept.
    pub fn answer(&mut self, index: usize, text: &str) -> Result<Vec<Progress>, AppError> {
        let requests = self.requests();
        let request = requests
            .get(index)
            .ok_or_else(|| engine_error(format!("no position {index}")))?;
        let mut lines = text.lines();
        let mut next = || {
            let line = lines.next().ok_or("the answer has no end")?;
            Ok(line.to_string())
        };
        let (lines, infos) = read_answer(&mut next, request.fen).map_err(engine_error)?;
        let key = cache_key(request, BUNDLED_ENGINE_ID);
        let kept = self.cache.put(&key, &lines, &infos);
        let mut steps = self.take(index, lines)?;
        if kept.is_err() {
            steps.push(self.leave_file()?);
        }
        Ok(steps)
    }

    /// The cache failed: from now on the answers, also those that came before, are only in memory.
    fn leave_file(&mut self) -> Result<Progress, AppError> {
        self.cache = in_memory()?;
        for (key, lines) in self.cache_keys().iter().zip(&self.answers) {
            if let Some(lines) = lines {
                self.cache.put(key, lines, &[]).map_err(AppError::storage)?;
            }
        }
        Ok(Progress::Unsaved)
    }

    /// Stores an answer and classifies the moves it completes, in game order.
    fn take(&mut self, index: usize, lines: Vec<Line>) -> Result<Vec<Progress>, AppError> {
        self.answers[index] = Some(lines);
        if self.key.is_none() {
            return Ok(Vec::new());
        }
        let total = self.answers.len();
        let done = self.answers.iter().flatten().count();
        let mut steps = vec![Progress::Searching { done, total }];
        if done == total {
            steps.push(Progress::Classifying);
        }
        while let [Some(before), Some(after), ..] = &self.answers[self.moves.len()..] {
            let (analysis, carry) = classify_ply(
                &self.game,
                self.moves.len(),
                before,
                after,
                self.carry,
                self.ratings,
                &self.model,
            )
            .map_err(engine_error)?;
            steps.push((&analysis).into());
            self.moves.push(analysis);
            self.carry = carry;
        }
        Ok(steps)
    }

    fn all_answered(&self) -> Result<(), AppError> {
        match self.answers[self.first..].iter().all(Option::is_some) {
            true => Ok(()),
            false => Err(engine_error("a position has no answer".to_string())),
        }
    }

    /// The review, once every position has its answer, and a last step if it cannot be saved.
    pub fn analysis(mut self) -> Result<(Analysis, Vec<Progress>), AppError> {
        self.all_answered()?;
        let mut steps = Vec::new();
        if let Some(key) = &self.key {
            let variant = Variant::one_pass(self.depth).label();
            let keys = self.cache_keys();
            let listed = self
                .cache
                .record_game(key, &variant, BUNDLED_ENGINE_ID, &keys);
            if listed.is_err() {
                steps.push(Progress::Unsaved);
            }
        }
        let analysis = summarize(&self.game, self.moves, self.ratings, &self.model);
        Ok((analysis, steps))
    }

    pub fn explored(self) -> Result<Explored, AppError> {
        self.all_answered()?;
        live::explore(
            &self.game.start_fen,
            &self.ucis,
            self.ratings,
            &BOOK,
            &mut Pool::cache_only(self.cache, BUNDLED_ENGINE_ID.to_string()),
            self.depth,
            &self.model,
        )
        .map_err(engine_error)
    }
}
