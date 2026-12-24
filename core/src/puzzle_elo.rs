//! The player's Elo on the puzzles: a Glicko-1 rating against the rating of the puzzle, with a share of
//! the loss given back for the right moves, a bonus for speed and a cap.
//!
//! The usual time and the shape of the bonus come from the Amsterdam Chess Test (van der Maas and
//! Wagenmakers, 2005, A psychometric analysis of chess expertise; data in the R package LNIRT): 259
//! players, 40 problems of one move.
use serde::Deserialize;

/// `doubt` is the standard deviation of the Elo: the larger it is, the more a puzzle moves the Elo.
/// At the start a puzzle moves it by about 25 points, by 10 once the doubt is at its minimum.
const DOUBT_START: f64 = 100.0;
const DOUBT_MIN: f64 = 60.0;
/// How many times faster than in Glicko-1 the doubt falls: it reaches the minimum in about ten puzzles.
const DOUBT_FALL: f64 = 2.0;
/// What a day without puzzles adds to the square of the doubt.
const DOUBT_A_DAY: f64 = 100.0;
const MAX_CHANGE: f64 = 40.0;
const ELO_MIN: f64 = 100.0;
const ELO_MAX: f64 = 3500.0;

/// Seconds a right answer usually takes when puzzle and player have the same Elo, and how many times
/// more every 400 points of difficulty.
const USUAL_SECONDS: f64 = 13.0;
const USUAL_GROWTH: f64 = 1.74;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PuzzleElo {
    pub elo: f64,
    pub doubt: f64,
}

/// How a puzzle went. It is solved when all its moves are right.
#[derive(Clone, Debug, PartialEq, Deserialize)]
pub struct PuzzleResult {
    /// The puzzle's.
    pub rating: i64,
    /// The player's moves in the solution.
    pub moves: u32,
    /// Those before the first wrong one, or before a hint.
    pub moves_right: u32,
    pub seconds: f64,
}

impl PuzzleElo {
    pub fn start(elo: f64) -> PuzzleElo {
        PuzzleElo {
            elo: elo.clamp(ELO_MIN, ELO_MAX),
            doubt: DOUBT_START,
        }
    }

    /// The Elo after a puzzle played `days` after the one before.
    pub fn after(self, result: &PuzzleResult, days: f64) -> PuzzleElo {
        let gap = (result.rating as f64 - self.elo) / 400.0;
        let chance = 1.0 / (1.0 + 10f64.powf(gap));

        let q = std::f64::consts::LN_10 / 400.0;
        let doubt = (self.doubt.powi(2) + DOUBT_A_DAY * days.max(0.0)).min(DOUBT_START.powi(2));
        let doubt = 1.0 / (1.0 / doubt + DOUBT_FALL * q * q * chance * (1.0 - chance));
        let doubt = doubt.max(DOUBT_MIN.powi(2));
        let k = q * doubt;

        let moves = f64::from(result.moves.max(1));
        let change = if result.moves_right >= result.moves {
            // shortcut: half of the first move's time for each other one is a guess; fit it on the
            // seconds of puzzle_history once there are a few hundred
            let usual = USUAL_SECONDS * USUAL_GROWTH.powf(gap) * (moves + 1.0) / 2.0;
            let speed = 4f64.powf(-result.seconds.max(0.0) / usual);
            k * (1.0 - chance) * (1.0 + speed)
        } else {
            -k * chance * (1.0 - f64::from(result.moves_right) / moves)
        };
        PuzzleElo {
            elo: (self.elo + change.clamp(-MAX_CHANGE, MAX_CHANGE)).clamp(ELO_MIN, ELO_MAX),
            doubt: doubt.sqrt(),
        }
    }
}
