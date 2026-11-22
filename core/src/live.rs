//! A game analysed on a pool of engines, its plies handed out one at a time.
use crate::ByColor;
use crate::analysis::{
    Analysis, Carry, MoveAnalysis, classify_ply, game_ucis, requests, summarize,
};
use crate::engine::{EngineRequest, Line};
use crate::game::read_game;
use crate::openings::Book;
use crate::pool::Pool;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Variant {
    depth: u32,
}

impl Variant {
    pub fn one_pass(depth: u32) -> Variant {
        Variant { depth }
    }

    /// `one_pass(15)`.
    pub fn reference() -> Variant {
        Variant::one_pass(15)
    }

    /// "d15".
    pub fn label(&self) -> String {
        format!("d{}", self.depth)
    }

    /// The inverse of `label`.
    pub fn parse(label: &str) -> Result<Variant, String> {
        let digits = label
            .strip_prefix('d')
            .filter(|d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()))
            .filter(|d| d.len() == 1 || !d.starts_with('0'))
            .ok_or_else(|| format!("bad variant label: {label:?}"))?;
        let depth = digits
            .parse()
            .map_err(|_| format!("variant depth out of range: {label:?}"))?;
        Ok(Variant::one_pass(depth))
    }
}

pub enum Event<'a> {
    /// One engine answer, from an engine or (task 5) from the cache. done and total count the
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
    /// The cache failed and is off for the rest of the game (task 5).
    CacheOff(String),
}

/// game_key names the game in the cache index (task 5); None: not recorded.
#[allow(clippy::too_many_arguments)] // the signature of the brief
pub fn analyze_game(
    pgn: &str,
    white_elo: Option<i64>,
    black_elo: Option<i64>,
    book: &Book,
    pool: &mut Pool,
    variant: &Variant,
    game_key: Option<&str>,
    on_event: &mut dyn FnMut(Event),
) -> Result<Analysis, String> {
    let game = read_game(pgn, book)?;
    let real_elo = ByColor {
        white: white_elo.or(game.white_elo),
        black: black_elo.or(game.black_elo),
    };
    let ucis = game_ucis(&game);
    let requests = requests(&game, &ucis, variant.depth);
    let total = requests.len();

    let mut answers: Vec<Option<Vec<Line>>> = vec![None; total];
    let mut moves: Vec<MoveAnalysis> = Vec::new();
    let mut carry = Carry::default();
    let mut classify_error: Option<String> = None;
    let mut done = 0;
    let searched = pool.search_all(&requests, &mut |index, lines, infos| {
        done += 1;
        answers[index] = Some(lines.to_vec());
        on_event(Event::Answer {
            request: &requests[index],
            lines,
            infos,
            done,
            total,
        });
        // Ply i is ready once answers i and i + 1 are in and the plies before it are out.
        while classify_error.is_none() && moves.len() < game.plies.len() {
            let i = moves.len();
            let (Some(before), Some(after)) = (&answers[i], &answers[i + 1]) else {
                break;
            };
            match classify_ply(&game, i, before, after, carry) {
                Ok((analysis, next)) => {
                    carry = next;
                    moves.push(analysis);
                    on_event(Event::Ply(moves.last().unwrap()));
                }
                Err(message) => classify_error = Some(message),
            }
        }
    });
    if let Some(message) = pool.take_cache_error() {
        on_event(Event::CacheOff(message));
    }
    searched?;
    if let Some(message) = classify_error {
        return Err(message);
    }
    if let Some(game_key) = game_key
        && let Some(keys) = pool.cache_keys(&requests)
    {
        pool.record_game(game_key, &variant.label(), &keys);
        if let Some(message) = pool.take_cache_error() {
            on_event(Event::CacheOff(message));
        }
    }
    Ok(summarize(&game, moves, real_elo))
}
