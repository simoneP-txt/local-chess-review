//! A game analysed on a pool of engines, its plies handed out one at a time.
use shakmaty::san::SanPlus;
use shakmaty::uci::UciMove;
use shakmaty::{CastlingMode, Color, Position};

use crate::ByColor;
use crate::analysis::{
    Analysis, Carry, MoveAnalysis, classify_ply, game_ucis, requests, summarize,
};
use crate::engine::{EngineRequest, Line};
use crate::game::{Game, fen as fen_of, game_from_moves, read_game};
use crate::model::Model;
use crate::openings::Book;
use crate::pool::Pool;
use crate::py::py_round;
use crate::scoring::{WP_K, classification_k, score_to_cp, score_to_wp};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Variant {
    depth: u32,
    /// The second pass: its depth and the margin that puts a ply in doubt.
    second: Option<(u32, f64)>,
}

impl Variant {
    pub fn one_pass(depth: u32) -> Variant {
        Variant {
            depth,
            second: None,
        }
    }

    /// A first pass at `first` on every position, then `second` on the positions of the plies in
    /// doubt (`in_doubt`); each position uses its deepest answer.
    pub fn two_pass(first: u32, second: u32, margin: f64) -> Variant {
        Variant {
            depth: first,
            second: Some((second, margin)),
        }
    }

    /// `one_pass(15)`, the variant of the fixtures.
    pub fn reference() -> Variant {
        Variant::one_pass(15)
    }

    /// `one_pass(15)`, the same on every device so that a game has one review: the most accurate
    /// depth that stays under 10 s a game on the PC. Apart from `reference`, which the fixtures fix.
    pub fn default_for_app() -> Variant {
        Variant::one_pass(15)
    }

    /// The depth of the first (or only) pass.
    pub fn depth(&self) -> u32 {
        self.depth
    }

    pub fn is_two_pass(&self) -> bool {
        self.second.is_some()
    }

    /// "d15", or "d12-15-m0.02" for two passes.
    pub fn label(&self) -> String {
        match self.second {
            None => format!("d{}", self.depth),
            Some((second, margin)) => format!("d{}-{second}-m{margin}", self.depth),
        }
    }

    /// The inverse of `label`: only a label that `label` gives back, with a depth of at least 1,
    /// a second depth above the first and a margin that is finite and at least 0.
    pub fn parse(label: &str) -> Result<Variant, String> {
        let bad = || format!("bad variant label: {label:?}");
        let parts: Vec<&str> = label
            .strip_prefix('d')
            .ok_or_else(bad)?
            .split('-')
            .collect();
        let number = |text: &str| text.parse::<u32>().map_err(|_| bad());
        let variant = match parts[..] {
            [first] => Variant::one_pass(number(first)?),
            [first, second, margin] => {
                let margin = margin.strip_prefix('m').and_then(|m| m.parse().ok());
                Variant::two_pass(number(first)?, number(second)?, margin.ok_or_else(bad)?)
            }
            _ => return Err(bad()),
        };
        let sane = variant.depth >= 1
            && variant.second.is_none_or(|(second, margin)| {
                second > variant.depth && margin.is_finite() && margin >= 0.0
            });
        // "d015", "d+15" and "m0.020" read, but are not what `label` writes
        if sane && variant.label() == label {
            Ok(variant)
        } else {
            Err(bad())
        }
    }
}

/// Ply i of the first pass asks for a deeper search of positions i and i + 1: its drop is within
/// `margin` of a class threshold, or it is Brilliant, Great or Miss, or it is the best move and
/// line 2 is at least brilliant_2nd_gap - `margin` of WP below line 1. `before` are the lines of
/// position i, `k` the WP slope of its mover (`classification_k`).
pub fn in_doubt(
    before: &[Line],
    analysis: &MoveAnalysis,
    margin: f64,
    k: f64,
    model: &Model,
) -> bool {
    let near = [
        model.excellent_max,
        model.good_max,
        model.inaccuracy_max,
        model.mistake_max,
    ]
    .iter()
    .any(|threshold| (analysis.wp_drop - threshold).abs() <= margin);
    let special = matches!(analysis.classification, "brilliant" | "great" | "miss");
    // both lines are from the side to move, so the colour only has to be the same twice
    let wp = |line: &Line| score_to_wp(line.score, Color::White, Color::White, k);
    let clear_best = analysis.is_best
        && before
            .get(1)
            .is_some_and(|second| wp(&before[0]) - wp(second) >= model.brilliant_2nd_gap - margin);
    near || special || clear_best
}

pub enum Event<'a> {
    /// One engine answer, from an engine or from the cache. done and total count the
    /// searches of the game (backlog B3); with two passes total grows when the second starts.
    Answer {
        request: &'a EngineRequest<'a>,
        lines: &'a [Line],
        infos: Option<&'a [serde_json::Value]>,
        done: usize,
        total: usize,
    },
    /// A final ply, in game order.
    Ply(&'a MoveAnalysis),
    /// The cache failed and stays off, for the next games too, until `Pool::set_cache`.
    CacheOff(String),
}

/// The answers of a game and the plies that are out. A ply goes out once the answers it reads are
/// final: with two passes that means its positions are known not to be searched again, or are
/// searched. `first` and `second` hold the answers of each pass by position.
struct Stream<'a> {
    game: &'a Game,
    real_elo: ByColor<Option<i64>>,
    model: &'a Model,
    margin: Option<f64>,
    first: Vec<Option<Vec<Line>>>,
    second: Vec<Option<Vec<Line>>>,
    /// Per ply that the first pass has classified: in doubt (with two passes only).
    doubt: Vec<bool>,
    /// The first pass's own classification, which only decides what is in doubt.
    trial: Carry,
    moves: Vec<MoveAnalysis>,
    carry: Carry,
    error: Option<String>,
    /// The searches answered so far and the ones the game has so far (Event::Answer).
    done: usize,
    total: usize,
}

impl Stream<'_> {
    /// Whether ply `i` is in doubt, once known; one pass has none.
    fn doubt_of(&self, i: usize) -> Option<bool> {
        match self.margin {
            None => Some(false),
            Some(_) => self.doubt.get(i).copied(),
        }
    }

    /// The final answer of position `p` (ply p - 1 and ply p ask for its second search), if it is in.
    fn settled(&self, p: usize) -> Option<&[Line]> {
        let first = self.first[p].as_deref()?;
        // position p is the AFTER of ply p - 1 and the BEFORE of ply p
        let as_after = match p.checked_sub(1) {
            Some(i) => self.doubt_of(i)?,
            None => false,
        };
        let as_before = if p < self.game.plies.len() {
            self.doubt_of(p)?
        } else {
            false
        };
        if as_after || as_before {
            self.second[p].as_deref()
        } else {
            Some(first)
        }
    }

    /// The positions the second pass searches; every ply is classified once the first pass ends.
    fn wanted(&self) -> Vec<usize> {
        let doubt = |i: usize| self.doubt.get(i).copied().unwrap_or(false);
        (0..self.first.len())
            .filter(|&p| doubt(p) || p.checked_sub(1).is_some_and(doubt))
            .collect()
    }

    /// One pass: each answer is stored at its position (`request.moves.len()`), reported, and
    /// lets out the plies it completes. A search error stops the pass; a classification error stops
    /// the plies and is returned at its end.
    fn run_pass(
        &mut self,
        pool: &mut Pool,
        requests: &[EngineRequest],
        second: bool,
        on_event: &mut dyn FnMut(Event),
    ) -> Result<(), String> {
        let searched = pool.search_all(requests, &mut |index, lines, infos| {
            self.done += 1;
            let request = &requests[index];
            let answers = if second {
                &mut self.second
            } else {
                &mut self.first
            };
            answers[request.moves.len()] = Some(lines.to_vec());
            on_event(Event::Answer {
                request,
                lines,
                infos,
                done: self.done,
                total: self.total,
            });
            self.advance(on_event);
        });
        if let Some(message) = pool.take_cache_error() {
            on_event(Event::CacheOff(message));
        }
        searched?;
        self.error.take().map_or(Ok(()), Err)
    }

    /// Classifies what the answers allow, and hands out the plies that are final.
    fn advance(&mut self, on_event: &mut dyn FnMut(Event)) {
        let n = self.game.plies.len();
        if let Some(margin) = self.margin {
            while self.error.is_none() && self.doubt.len() < n {
                let i = self.doubt.len();
                let (Some(before), Some(after)) = (&self.first[i], &self.first[i + 1]) else {
                    break;
                };
                let mover = self.game.plies[i].before.turn();
                let k = classification_k(self.model, self.real_elo, mover);
                match classify_ply(
                    self.game,
                    i,
                    before,
                    after,
                    self.trial,
                    self.real_elo,
                    self.model,
                ) {
                    Ok((analysis, next)) => {
                        self.trial = next;
                        self.doubt
                            .push(in_doubt(before, &analysis, margin, k, self.model));
                    }
                    Err(message) => self.error = Some(message),
                }
            }
        }
        while self.error.is_none() && self.moves.len() < n {
            let i = self.moves.len();
            let (Some(before), Some(after)) = (self.settled(i), self.settled(i + 1)) else {
                break;
            };
            match classify_ply(
                self.game,
                i,
                before,
                after,
                self.carry,
                self.real_elo,
                self.model,
            ) {
                Ok((analysis, next)) => {
                    self.carry = next;
                    self.moves.push(analysis);
                    on_event(Event::Ply(self.moves.last().unwrap()));
                }
                Err(message) => self.error = Some(message),
            }
        }
    }
}

/// game_key names the game in the cache index; None: not recorded.
#[allow(clippy::too_many_arguments)] // the signature of the brief
pub fn analyze_game(
    pgn: &str,
    white_elo: Option<i64>,
    black_elo: Option<i64>,
    book: &Book,
    pool: &mut Pool,
    variant: &Variant,
    model: &Model,
    game_key: Option<&str>,
    on_event: &mut dyn FnMut(Event),
) -> Result<Analysis, String> {
    let game = read_game(pgn, book)?;
    let real_elo = ByColor {
        white: white_elo.or(game.white_elo),
        black: black_elo.or(game.black_elo),
    };
    let ucis = game_ucis(&game);
    let first = requests(&game, &ucis, variant.depth);
    let mut stream = Stream {
        game: &game,
        real_elo,
        model,
        margin: variant.second.map(|(_, margin)| margin),
        first: vec![None; first.len()],
        second: vec![None; first.len()],
        doubt: Vec::new(),
        trial: Carry::default(),
        moves: Vec::new(),
        carry: Carry::default(),
        error: None,
        done: 0,
        total: first.len(),
    };

    stream.run_pass(pool, &first, false, on_event)?;

    // The second pass: only the positions of the plies in doubt, in game order, and not at all
    // when there are none.
    let mut keys = pool.cache_keys(&first);
    let positions = stream.wanted();
    if let Some((depth, _)) = variant.second
        && !positions.is_empty()
    {
        let all = requests(&game, &ucis, depth);
        let second: Vec<EngineRequest> = all
            .into_iter()
            .enumerate()
            .filter_map(|(p, request)| positions.contains(&p).then_some(request))
            .collect();
        stream.total += second.len();
        stream.run_pass(pool, &second, true, on_event)?;
        keys = keys.zip(pool.cache_keys(&second)).map(|(mut all, more)| {
            all.extend(more);
            all
        });
    }
    if let Some(game_key) = game_key
        && let Some(keys) = keys
    {
        pool.record_game(game_key, &variant.label(), &keys);
        if let Some(message) = pool.take_cache_error() {
            on_event(Event::CacheOff(message));
        }
    }
    Ok(summarize(&game, stream.moves, real_elo, model))
}

/// A position of the variation explorer, and the move that led to it.
#[derive(Debug, serde::Serialize)]
pub struct Explored {
    /// From White; a mate is near 10000 either way.
    pub eval_white_cp: i32,
    /// White's, on the curve of the evaluation bar.
    pub wp_white: f64,
    /// Empty on a mate or a stalemate.
    pub best_move_uci: String,
    pub best_move_san: String,
    pub depth: u32,
    /// The last move, classed as a review would class it; None without moves.
    pub played: Option<MoveAnalysis>,
}

/// The position after `moves` (UCI) from `start_fen`. Only the last three positions are searched:
/// the last move reads the two around it, and Miss the move before. The requests are those of a
/// game analysis, so the positions of a reviewed game come from the cache.
pub fn explore(
    start_fen: &str,
    moves: &[String],
    real_elo: ByColor<Option<i64>>,
    book: &Book,
    pool: &mut Pool,
    depth: u32,
    model: &Model,
) -> Result<Explored, String> {
    let game = game_from_moves(start_fen, moves, book)?;
    let ucis = game_ucis(&game);
    let first = game.plies.len().saturating_sub(2);
    let evals = pool.search_all(&requests(&game, &ucis, depth)[first..], &mut |_, _, _| {})?;
    let (mut played, mut carry) = (None, Carry::default());
    for (i, pair) in (first..).zip(evals.windows(2)) {
        let (analysis, next) = classify_ply(&game, i, &pair[0], &pair[1], carry, real_elo, model)?;
        (played, carry) = (Some(analysis), next);
    }
    let mut position = game.start.clone();
    if let Some(ply) = game.plies.last() {
        position = ply.before.clone();
        position.play_unchecked(ply.played);
    }
    let Some(line) = evals.last().and_then(|lines| lines.first()) else {
        return Err(format!(
            "no lines in the engine answer: {}",
            fen_of(&position)
        ));
    };
    let turn = position.turn();
    let best = line
        .pv
        .first()
        .and_then(|uci| uci.parse::<UciMove>().ok())
        .and_then(|uci| uci.to_move(&position).ok());
    Ok(Explored {
        eval_white_cp: score_to_cp(line.score, turn, Color::White),
        wp_white: py_round(score_to_wp(line.score, turn, Color::White, WP_K), 4),
        best_move_uci: best.map_or_else(String::new, |m| {
            m.to_uci(CastlingMode::Standard).to_string()
        }),
        best_move_san: best.map_or_else(String::new, |m| {
            SanPlus::from_move(position.clone(), m).to_string()
        }),
        depth,
        played,
    })
}
