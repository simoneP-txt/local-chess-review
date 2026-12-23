//! Model: the defaults are the Phase 1 constants, and a JSON file overrides them field by field.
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
