use crate::ByColor;
use crate::accuracy::mean_accuracy;
use crate::model::Model;
use crate::py::{py_round, py_round_int};
use crate::scoring::{EXCELLENT_MAX, GOOD_MAX, INACCURACY_MAX, MISTAKE_MAX};

/// Maps accuracy -> Elo, piecewise linear. The curve is calibrated so that low accuracy means
/// a low score (50% -> 350, not 1400).
pub fn accuracy_to_elo(accuracy: f64) -> i64 {
    const POINTS: [(i64, i64); 12] = [
        (0, 100),
        (30, 150),
        (45, 250),
        (55, 450),
        (65, 800),
        (70, 1100),
        (75, 1400),
        (80, 1700),
        (85, 2000),
        (90, 2300),
        (95, 2600),
        (100, 2900),
    ];
    if accuracy <= POINTS[0].0 as f64 {
        return POINTS[0].1;
    }
    if accuracy >= POINTS[POINTS.len() - 1].0 as f64 {
        return POINTS[POINTS.len() - 1].1;
    }
    for pair in POINTS.windows(2) {
        let ((x0, y0), (x1, y1)) = (pair[0], pair[1]);
        if accuracy <= x1 as f64 {
            let t = (accuracy - x0 as f64) / (x1 - x0) as f64;
            return py_round_int(y0 as f64 + t * (y1 - y0) as f64);
        }
    }
    POINTS[POINTS.len() - 1].1
}

/// Performance Elo for the game. With a rating above 0 it blends the rating (weight
/// model.elo_rating_weight) with accuracy_to_elo(accuracy) (the rest of the weight) and adds
/// model.elo_offset; without one, it is the accuracy curve. The result is rounded and kept in
/// 100 to 3500. The arithmetic is f64, so a huge rating is cut to the ceiling and cannot overflow.
pub fn estimate_performance_elo(accuracy: f64, real_elo: Option<i64>, model: &Model) -> i64 {
    let curve = accuracy_to_elo(accuracy) as f64;
    let elo = match real_elo.filter(|&elo| elo > 0) {
        Some(real_elo) => {
            model.elo_rating_weight * real_elo as f64
                + (1.0 - model.elo_rating_weight) * curve
                + model.elo_offset
        }
        None => curve,
    };
    py_round_int(elo).clamp(100, 3500)
}

/// Map a phase's mean drop to a classification label.
fn phase_label_from_drop(mean_drop: f64) -> &'static str {
    if mean_drop < EXCELLENT_MAX {
        "excellent"
    } else if mean_drop < GOOD_MAX {
        "good"
    } else if mean_drop < INACCURACY_MAX {
        "inaccuracy"
    } else if mean_drop < MISTAKE_MAX {
        "mistake"
    } else {
        "blunder"
    }
}

#[derive(Clone, Copy, Debug, PartialEq, serde::Serialize)]
pub struct PhaseStats {
    pub label: Option<&'static str>,
    pub mean_drop: Option<f64>,
    pub accuracy: Option<f64>,
    pub moves: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, serde::Serialize)]
pub struct Phases {
    pub opening: ByColor<PhaseStats>,
    pub middlegame: ByColor<PhaseStats>,
    pub endgame: ByColor<PhaseStats>,
}

/// For each phase and each color: mean WP drop, mean classification and accuracy.
/// `moves` holds (phase, color, wp_drop already rounded, accuracy and weight) per move.
pub fn compute_phases(moves: &[(&str, &str, f64, (f64, f64))], model: &Model) -> Phases {
    let stats = |phase: &str, color: &str| {
        let (drops, weighted): (Vec<f64>, Vec<(f64, f64)>) = moves
            .iter()
            .filter(|m| m.0 == phase && m.1 == color)
            .map(|m| (m.2, m.3))
            .unzip();
        if drops.is_empty() {
            return PhaseStats {
                label: None,
                mean_drop: None,
                accuracy: None,
                moves: 0,
            };
        }
        let mean_drop = drops.iter().sum::<f64>() / drops.len() as f64;
        PhaseStats {
            label: Some(phase_label_from_drop(mean_drop)),
            mean_drop: Some(py_round(mean_drop, 4)),
            accuracy: Some(py_round(mean_accuracy(&weighted, model), 1)),
            moves: drops.len() as u32,
        }
    };
    let by_color = |phase: &str| ByColor {
        white: stats(phase, "white"),
        black: stats(phase, "black"),
    };
    Phases {
        opening: by_color("opening"),
        middlegame: by_color("middlegame"),
        endgame: by_color("endgame"),
    }
}
