//! The numbers of the classification: thresholds on the WP drop, the Great and the Brilliant
//! rules. The defaults are the Phase 1 constants of scoring.rs; a JSON file overrides them.
use crate::scoring::{
    BRILLIANT_2ND_GAP, BRILLIANT_SEE_MAX, BRILLIANT_TOLERANCE, BRILLIANT_WP_CEILING,
    BRILLIANT_WP_FLOOR, EXCELLENT_MAX, GOOD_MAX, GREAT_ONLY_2ND_DROP, GREAT_TURNAROUND_FROM,
    GREAT_TURNAROUND_TO, INACCURACY_MAX, MISTAKE_MAX,
};

#[derive(Clone, Debug, PartialEq, serde::Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Model {
    pub excellent_max: f64,
    pub good_max: f64,
    pub inaccuracy_max: f64,
    pub mistake_max: f64,
    pub great_turnaround_from: f64,
    pub great_turnaround_to: f64,
    pub great_only_2nd_drop: f64,
    pub brilliant_wp_floor: f64,
    pub brilliant_wp_ceiling: f64,
    pub brilliant_tolerance: f64,
    pub brilliant_see_max: i32,
    pub brilliant_2nd_gap: f64,
}

impl Default for Model {
    fn default() -> Self {
        Model {
            excellent_max: EXCELLENT_MAX,
            good_max: GOOD_MAX,
            inaccuracy_max: INACCURACY_MAX,
            mistake_max: MISTAKE_MAX,
            great_turnaround_from: GREAT_TURNAROUND_FROM,
            great_turnaround_to: GREAT_TURNAROUND_TO,
            great_only_2nd_drop: GREAT_ONLY_2ND_DROP,
            brilliant_wp_floor: BRILLIANT_WP_FLOOR,
            brilliant_wp_ceiling: BRILLIANT_WP_CEILING,
            brilliant_tolerance: BRILLIANT_TOLERANCE,
            brilliant_see_max: BRILLIANT_SEE_MAX,
            brilliant_2nd_gap: BRILLIANT_2ND_GAP,
        }
    }
}

impl Model {
    /// The JSON fields of a model file: a missing field keeps its default, an unknown one is an error.
    pub fn from_json(text: &str) -> Result<Model, String> {
        serde_json::from_str(text).map_err(|e| e.to_string())
    }
}
