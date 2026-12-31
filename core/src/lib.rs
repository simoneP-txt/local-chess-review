pub mod accuracy;
pub mod analysis;
pub mod archive;
pub mod cache;
pub mod commands;
pub mod compare;
pub mod dates;
pub mod engine;
pub mod game;
pub mod library;
#[cfg(target_os = "android")]
pub mod linked;
pub mod live;
pub mod model;
pub mod openings;
pub mod pool;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub mod process;
pub mod puzzle_elo;
pub mod puzzles;
pub mod py;
pub mod record;
pub mod replay;
pub mod scoring;
pub mod see;
pub mod sites;
pub mod special;
pub mod stats;
pub mod uci;

pub use analysis::analyze_pgn;

#[derive(Clone, Copy, Debug, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct ByColor<T> {
    pub white: T,
    pub black: T,
}
