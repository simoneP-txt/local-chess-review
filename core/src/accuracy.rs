//! Accuracy: lila's AccuracyPercent, with the move decay and the weight of the two means taken
//! from the Model (calibrated in Phase 3).
//!
//! Adapted from lila, modules/analyse AccuracyPercent.scala (<https://github.com/lichess-org/lila>),
//! copyright (c) 2012-2026 the lila authors; rewritten in Rust and changed in 2026.
//! SPDX-License-Identifier: AGPL-3.0-or-later (core/LICENSE-AGPL.txt)
use crate::ByColor;
use crate::model::Model;
use crate::py::py_round;
use crate::scoring::WP_K;

/// lila's WinPercent 0-100: the Lichess sigmoid on cp capped at ±1000, so a mate counts 97.54%.
pub fn lichess_win_pct(cp: i32) -> f64 {
    let cp = cp.clamp(-1000, 1000);
    50.0 + 50.0 * (2.0 / (1.0 + (-WP_K * cp as f64).exp()) - 1.0)
}

/// Accuracy 0-100 of a move from the mover's win% before and after it: lila's formula with the
/// decay of the model (calibrated in Phase 3, see Model::acc_decay).
pub fn move_accuracy_lichess(before_pct: f64, after_pct: f64, model: &Model) -> f64 {
    if after_pct >= before_pct {
        return 100.0;
    }
    let raw =
        103.1668100711649 * (-model.acc_decay * (before_pct - after_pct)).exp() - 3.166924740191411;
    // lila's +1 "uncertainty bonus" for the imperfect analysis
    (raw + 1.0).clamp(0.0, 100.0)
}

/// Robust harmonic mean: protects against division by zero (1.0 floor for safety).
pub fn harmonic_mean(values: &[f64]) -> f64 {
    if values.is_empty() {
        return 0.0;
    }
    values.len() as f64 / values.iter().map(|v| 1.0 / v.max(1.0)).sum::<f64>()
}

// shortcut: plain f64, while Python 3.11 statistics.pstdev is exact and rounds once; on the 46
// fixtures (2026-11-20) it moves the last bits of some window weights and no rounded accuracy;
// port _ss and _float_sqrt_of_frac if a rounded accuracy ever differs from Python's.
pub fn pstdev(values: &[f64]) -> f64 {
    let n = values.len() as f64;
    let mean = values.iter().sum::<f64>() / n;
    (values.iter().map(|x| (x - mean) * (x - mean)).sum::<f64>() / n).sqrt()
}

/// Accuracy of each move and its weight, the volatility around it, in game order: lila's, with the
/// decay of the model. cps_white holds P0 ... Pn from White's side.
pub fn weighted_moves(white_starts: bool, cps_white: &[i32], model: &Model) -> Vec<(f64, f64)> {
    let pcts: Vec<f64> = cps_white.iter().map(|&cp| lichess_win_pct(cp)).collect();
    // saturating_sub: Python's (0 - 1) // 10 is -1, and max(2, ...) gives 2 all the same
    let window = (pcts.len().saturating_sub(1) / 10).clamp(2, 8);
    // Move i weighs by the window that ends on P(i+1); the first moves reuse the first window.
    // lila's guards for a series shorter than the window are left out: such a series has no moves.
    let first = &pcts[..window.min(pcts.len())];
    let windows = std::iter::repeat_n(first, window - 2).chain(pcts.windows(window));
    pcts.windows(2)
        .zip(windows)
        .enumerate()
        .map(|(i, (pair, win))| {
            // lila swaps the pair for Black: the same drop as Black's own 100 - pct
            let acc = if (i % 2 == 0) == white_starts {
                move_accuracy_lichess(pair[0], pair[1], model)
            } else {
                move_accuracy_lichess(pair[1], pair[0], model)
            };
            (acc, pstdev(win).clamp(0.5, 12.0))
        })
        .collect()
}

/// The accuracy over some moves of one player: their volatility-weighted mean and their harmonic
/// mean, mixed by model.acc_harmonic_weight; 0.0 without moves.
pub fn mean_accuracy(moves: &[(f64, f64)], model: &Model) -> f64 {
    if moves.is_empty() {
        return 0.0;
    }
    let weighted =
        moves.iter().map(|(a, w)| a * w).sum::<f64>() / moves.iter().map(|(_, w)| w).sum::<f64>();
    let accs: Vec<f64> = moves.iter().map(|&(a, _)| a).collect();
    let harmonic_weight = model.acc_harmonic_weight;
    (1.0 - harmonic_weight) * weighted + harmonic_weight * harmonic_mean(&accs)
}

/// lila's gameAccuracy, unrounded, with the calibrated numbers of the model: mean_accuracy over
/// all the moves of each colour.
pub fn game_accuracy(white_starts: bool, cps_white: &[i32], model: &Model) -> ByColor<f64> {
    let moves = weighted_moves(white_starts, cps_white, model);
    let every_other = |skip: bool| -> Vec<(f64, f64)> {
        moves
            .iter()
            .skip(skip as usize)
            .step_by(2)
            .copied()
            .collect()
    };
    ByColor {
        white: mean_accuracy(&every_other(!white_starts), model),
        black: mean_accuracy(&every_other(white_starts), model),
    }
}

/// Game accuracy per colour, one decimal (see game_accuracy).
pub fn game_accuracy_lichess(white_starts: bool, cps_white: &[i32], model: &Model) -> ByColor<f64> {
    let acc = game_accuracy(white_starts, cps_white, model);
    ByColor {
        white: py_round(acc.white, 1),
        black: py_round(acc.black, 1),
    }
}
