//! Model: the defaults are the Phase 1 constants, and a JSON file overrides them field by field.
mod common;

use common::{analyze, scripted, scripted_with};
use review_core::model::Model;
use review_core::scoring::{
    BRILLIANT_2ND_GAP, BRILLIANT_SEE_MAX, BRILLIANT_TOLERANCE, BRILLIANT_WP_CEILING,
    BRILLIANT_WP_FLOOR, EXCELLENT_MAX, GOOD_MAX, GREAT_ONLY_2ND_DROP, GREAT_TURNAROUND_FROM,
    GREAT_TURNAROUND_TO, INACCURACY_MAX, MISTAKE_MAX,
};

#[test]
fn test_model_default_is_phase_1() {
    let model = Model::default();
    assert_eq!(model.excellent_max, EXCELLENT_MAX);
    assert_eq!(model.good_max, GOOD_MAX);
    assert_eq!(model.inaccuracy_max, INACCURACY_MAX);
    assert_eq!(model.mistake_max, MISTAKE_MAX);
    assert_eq!(model.great_turnaround_from, GREAT_TURNAROUND_FROM);
    assert_eq!(model.great_turnaround_to, GREAT_TURNAROUND_TO);
    assert_eq!(model.great_only_2nd_drop, GREAT_ONLY_2ND_DROP);
    assert_eq!(model.brilliant_wp_floor, BRILLIANT_WP_FLOOR);
    assert_eq!(model.brilliant_wp_ceiling, BRILLIANT_WP_CEILING);
    assert_eq!(model.brilliant_tolerance, BRILLIANT_TOLERANCE);
    assert_eq!(model.brilliant_see_max, BRILLIANT_SEE_MAX);
    assert_eq!(model.brilliant_2nd_gap, BRILLIANT_2ND_GAP);
}

#[test]
fn test_model_partial_json_keeps_defaults() {
    let model = Model::from_json(r#"{"good_max": 0.06}"#).unwrap();
    assert_eq!(model.good_max, 0.06);
    assert_eq!(
        model,
        Model {
            good_max: 0.06,
            ..Model::default()
        }
    );
}

#[test]
fn test_model_unknown_field_is_an_error() {
    let error = Model::from_json(r#"{"goodmax": 0.06}"#).unwrap_err();
    assert!(error.contains("unknown field"), "{error}");
}

#[test]
fn test_only_legal_move_is_forced() {
    // the king is in check from a1: 1. Kg2 is the only legal move; Kd7 is legal but not line 1
    let game = "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/8/8/7P/r6K w - - 0 1\"]\n\n1. Kg2 Kd7 *\n";
    let lines: &[(&str, &[&str])] = &[("4k3/8/8/8/8/8/6KP/r7 b - - 1 1", &["a1a2", "a1a3"])];
    // Black keeps its advantage, so Kd7 is best; or throws it away, so Kd7 is a blunder
    for (last_score, expected) in [(-300, "best"), (0, "blunder")] {
        let mut scores = [300, 300, last_score].into_iter();
        let mut engine = scripted_with(|_| scores.next().unwrap()).with_lines(lines);
        let moves = analyze(game, &mut engine).moves;
        let first = &moves[0];
        assert_eq!(first.classification, "forced");
        assert!(first.comment.is_none());
        assert!(first.is_best);
        assert!(first.wp_drop > 0.20, "{}", first.wp_drop); // a blunder-sized drop stays forced
        assert_eq!(moves[1].classification, expected);
    }
}

#[test]
fn test_forced_first_and_last_ply() {
    // (game, the index of its forced ply): the first ply, the last one (a stalemate), the only ply (a mate)
    let cases = [
        (
            "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/8/8/7P/r6K w - - 0 1\"]\n\n1. Kg2 Kd7 *\n",
            0,
        ),
        (
            "[SetUp \"1\"]\n[FEN \"k7/7R/7q/4B3/8/8/8/3K4 b - - 0 1\"]\n\n1... Qd2+ 2. Kxd2 *\n",
            1,
        ),
        (
            "[SetUp \"1\"]\n[FEN \"8/8/8/8/8/8/6RR/5krK w - - 0 1\"]\n\n1. Rxg1# *\n",
            0,
        ),
    ];
    for (game, forced_index) in cases {
        let moves = analyze(game, &mut scripted()).moves;
        for (i, m) in moves.iter().enumerate() {
            assert_eq!(
                m.classification == "forced",
                i == forced_index,
                "{game}: ply {i} is {}",
                m.classification
            );
        }
    }
}
