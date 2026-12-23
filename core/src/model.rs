//! The numbers of the classification and of the accuracy: thresholds on the WP drop, the Great and
//! the Brilliant rules, the WP slope by rating, the cost of a mate that moves, the accuracy decay
//! and mean, and the performance Elo blend. The thresholds and the Brilliant WP floor and tolerance
//! default to the Phase 1 constants of scoring.rs; the rest of the Brilliant rule, the Great rule,
//! the rating curve, the mate rule, the miss rule, the accuracy numbers and the Elo blend default
//! to the Phase 3 calibration. A JSON file overrides them.
use crate::scoring::{
    BRILLIANT_TOLERANCE, BRILLIANT_WP_FLOOR, EXCELLENT_MAX, GOOD_MAX, INACCURACY_MAX, MISTAKE_MAX,
};

#[derive(Clone, Debug, PartialEq, serde::Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Model {
    pub excellent_max: f64,
    pub good_max: f64,
    pub inaccuracy_max: f64,
    pub mistake_max: f64,
    /// The 2nd-best move would drop WP by at least this: the only saving move.
    pub great_only_2nd_drop: f64,
    /// The WP of the mover after its move must reach this: finding the least bad move of a lost
    /// position is no Great.
    pub great_wp_floor: f64,
    /// The WP of the mover before its move must stay at or below this: no Great in a won position.
    pub great_wp_ceiling: f64,
    pub brilliant_wp_floor: f64,
    pub brilliant_wp_ceiling: f64,
    pub brilliant_tolerance: f64,
    pub brilliant_see_max: i32,
    pub brilliant_2nd_gap: f64,
    /// A piece other than the moved one counts as sacrificed only if this move put it en prise: a
    /// piece already hanging before the move is skipped.
    pub brilliant_skip_prior_hanging: bool,
    /// Multiplier of the WP slope (WP_K) for a rating of 1500.
    pub k_mult_at_1500: f64,
    /// Change of the multiplier per 100 rating points.
    pub k_mult_per_100: f64,
    /// Lower bound of the multiplier.
    pub k_mult_min: f64,
    /// Upper bound of the multiplier.
    pub k_mult_max: f64,
    /// Whose rating sets the slope of the classification.
    pub rating_source: RatingSource,
    /// A move that puts the mate at least this many moves off the best line costs mate_stretch_drop:
    /// the mover's own mate longer, or the one it suffers nearer.
    pub mate_stretch: i32,
    /// The WP drop of such a move: a mate saturates the WP, so the distance does not show in it.
    pub mate_stretch_drop: f64,
    /// WP drop of the opponent's previous move (not on line 1) that makes this move a miss.
    pub miss_opponent_drop: f64,
    /// The WP drop this move needs, when it is not on line 1, to be a miss.
    pub miss_min_drop: f64,
    /// Decay of the accuracy of a move: a drop of d win points leaves exp(-acc_decay * d) of the
    /// accuracy scale.
    pub acc_decay: f64,
    /// Weight of the harmonic mean in the accuracy of a colour; the volatility-weighted mean gets
    /// 1 minus this.
    pub acc_harmonic_weight: f64,
    /// Weight of the rating in the performance Elo when the rating is known; the accuracy curve
    /// gets 1 minus this.
    pub elo_rating_weight: f64,
    /// Added to the performance Elo when the rating is known, before it is clamped to [100, 3500].
    pub elo_offset: f64,
}

#[derive(Clone, Copy, Debug, PartialEq, serde::Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum RatingSource {
    Mover,
    Opponent,
    Mean,
}

impl Default for Model {
    fn default() -> Self {
        Model {
            excellent_max: EXCELLENT_MAX,
            good_max: GOOD_MAX,
            inaccuracy_max: INACCURACY_MAX,
            mistake_max: MISTAKE_MAX,
            // calibrated in Phase 3
            great_only_2nd_drop: 0.10,
            great_wp_floor: 0.40,
            great_wp_ceiling: 0.90,
            brilliant_wp_floor: BRILLIANT_WP_FLOOR,
            brilliant_wp_ceiling: 1.0,
            brilliant_tolerance: BRILLIANT_TOLERANCE,
            brilliant_see_max: -1,
            brilliant_2nd_gap: 0.03,
            brilliant_skip_prior_hanging: true,
            k_mult_at_1500: 1.0,
            k_mult_per_100: 0.06,
            k_mult_min: 0.5,
            k_mult_max: 2.5,
            rating_source: RatingSource::Mover,
            mate_stretch: 1,
            mate_stretch_drop: 0.01,
            miss_opponent_drop: 0.10,
            miss_min_drop: 0.10,
            acc_decay: 0.055,
            acc_harmonic_weight: 0.1,
            elo_rating_weight: 0.7,
            elo_offset: 150.0,
        }
    }
}

impl Model {
    /// The JSON fields of a model file: a missing field keeps its default, an unknown one is an error.
    pub fn from_json(text: &str) -> Result<Model, String> {
        serde_json::from_str(text).map_err(|e| e.to_string())
    }
}
