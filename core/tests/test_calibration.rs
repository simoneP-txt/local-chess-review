//! Model: its defaults (the Phase 1 thresholds and the Phase 3 calibration), the JSON file that
//! overrides them field by field, and every rule that reads them.
mod common;

use common::{ScriptedEngine, analyze, scripted, scripted_with};
use review_core::ByColor;
use review_core::accuracy::{game_accuracy, move_accuracy_lichess};
use review_core::analysis::Analysis;
use review_core::engine::{Engine, Line, Score};
use review_core::model::{Model, RatingSource};
use review_core::openings::Book;
use review_core::scoring::{
    EXCELLENT_MAX, GOOD_MAX, INACCURACY_MAX, MISTAKE_MAX, WP_K, classification_k, mate_moves_lost,
};
use review_core::see::sacrifice_balance;
use review_core::special::{is_brilliant, is_great_move};
use review_core::stats::estimate_performance_elo;
use shakmaty::fen::Fen;
use shakmaty::uci::UciMove;
use shakmaty::{CastlingMode, Chess, Color, Move};

#[test]
fn test_model_default_is_phase_1() {
    let model = Model::default();
    assert_eq!(model.excellent_max, EXCELLENT_MAX);
    assert_eq!(model.good_max, GOOD_MAX);
    assert_eq!(model.inaccuracy_max, INACCURACY_MAX);
    assert_eq!(model.mistake_max, MISTAKE_MAX);
}

#[test]
fn test_model_default_brilliant() {
    let model = Model::default();
    assert_eq!(model.brilliant_wp_floor, 0.55);
    assert_eq!(model.brilliant_wp_ceiling, 1.0);
    assert_eq!(model.brilliant_tolerance, 0.02);
    assert_eq!(model.brilliant_see_max, -1);
    assert_eq!(model.brilliant_2nd_gap, 0.03);
    assert!(model.brilliant_skip_prior_hanging);
}

/// A legal move of a FEN, with its position.
fn move_of(fen: &str, uci: &str) -> (Chess, Move) {
    let board: Chess = fen
        .parse::<Fen>()
        .unwrap()
        .into_position(CastlingMode::Standard)
        .unwrap();
    let mv = uci.parse::<UciMove>().unwrap().to_move(&board).unwrap();
    (board, mv)
}

/// Knight f4 takes the pawn on d5 (1), exd5 takes the knight (3), exd5 takes back (1): balance -1.
const ONE_POINT: (&str, &str) = ("4k3/8/4p3/3p4/4PN2/8/8/6K1 w - - 0 1", "f4d5");

#[test]
fn test_brilliant_skips_pieces_already_hanging() {
    // (move, balance without the flag, balance with it)
    let cases = [
        // a quiet knight move: the queen on d4 was already hanging to cxd4
        (("4k3/8/8/2p5/3Q4/8/8/1N2K3 w - - 0 1", "b1c3"), -9, 0),
        // the knight leaves b4 and the rook on a4 attacks the undefended queen
        (("4k3/8/8/8/rN1Q4/8/8/4K3 w - - 0 1", "b4d5"), -9, -9),
        // the same, the queen defended by Nc2: Rxd4 Nxd4 is 9 - 5
        (("4k3/8/8/8/rN1Q4/8/2N5/4K3 w - - 0 1", "b4d5"), -4, -4),
        // the rook on d4 was attacked but defended (an even trade); the defender leaves
        (("3rk3/8/8/8/3R4/8/2N5/4K3 w - - 0 1", "c2a3"), -5, -5),
        // the moved knight was already hanging and lands where it is lost
        (("4k3/8/7p/8/4p3/5N2/8/4K3 w - - 0 1", "f3g5"), -3, -3),
    ];
    for ((fen, uci), without, with) in cases {
        let (board, mv) = move_of(fen, uci);
        assert_eq!(sacrifice_balance(&board, mv, false), without, "{fen} {uci}");
        assert_eq!(sacrifice_balance(&board, mv, true), with, "{fen} {uci}");
    }
}

#[test]
fn test_brilliant_check_reply_counts_only_the_moved_piece() {
    // Ne6 blocks the rook on e8; the queen on d4 hangs to Bxd4 only after the knight leaves c5
    let (board, mv) = move_of("4r3/b7/7k/2N5/3Q4/8/8/4K3 w - - 0 1", "c5e6");
    assert_eq!(sacrifice_balance(&board, mv, true), -3); // Rxe6 takes the knight
    // Bxd4 wins the queen: the knight is pinned
    assert_eq!(sacrifice_balance(&board, mv, false), -9);
}

#[test]
fn test_brilliant_one_point_sacrifice() {
    let (board, mv) = move_of(ONE_POINT.0, ONE_POINT.1);
    assert_eq!(sacrifice_balance(&board, mv, true), -1);
    let is = |model: &Model| is_brilliant(&board, mv, 0.6, 0.6, 100, Some(0.45), true, model);
    assert!(is(&Model::default()));
    let two_points = Model {
        brilliant_see_max: -2,
        ..Model::default()
    };
    assert!(!is(&two_points));
}

#[test]
fn test_brilliant_reads_the_model() {
    // the one-point sacrifice with WP 0.60 before and after, the 2nd line at 0.45
    let (board, mv) = move_of(ONE_POINT.0, ONE_POINT.1);
    let is = |model: Model| is_brilliant(&board, mv, 0.6, 0.6, 100, Some(0.45), true, &model);
    assert!(is(Model::default()));
    // WP before 0.60 above the ceiling 0.59
    assert!(!is(Model {
        brilliant_wp_ceiling: 0.59,
        ..Model::default()
    }));
    // the best line is 0.15 above the 2nd line, the gap 0.16
    assert!(!is(Model {
        brilliant_2nd_gap: 0.16,
        ..Model::default()
    }));
    // WP after 0.60 below the floor 0.61
    assert!(!is(Model {
        brilliant_wp_floor: 0.61,
        ..Model::default()
    }));
    // a quiet move with the queen on d4 already hanging to cxd4: it counts only without the filter
    let (board, mv) = move_of("4k3/8/8/2p5/3Q4/8/8/1N2K3 w - - 0 1", "b1c3");
    let is = |model: Model| is_brilliant(&board, mv, 0.6, 0.6, 100, Some(0.45), true, &model);
    assert!(!is(Model::default()));
    assert!(is(Model {
        brilliant_skip_prior_hanging: false,
        ..Model::default()
    }));
}

#[test]
fn test_model_default_great() {
    let model = Model::default();
    assert_eq!(model.great_only_2nd_drop, 0.10);
    assert_eq!(model.great_wp_floor, 0.40);
    assert_eq!(model.great_wp_ceiling, 0.90);
}

#[test]
fn test_model_default_mate_stretch() {
    let model = Model::default();
    assert_eq!(model.mate_stretch, 1);
    assert_eq!(model.mate_stretch_drop, 0.01);
}

#[test]
fn test_model_default_rating_curve() {
    let model = Model::default();
    assert_eq!(model.k_mult_at_1500, 1.0);
    assert_eq!(model.k_mult_per_100, 0.06);
    assert_eq!(model.k_mult_min, 0.5);
    assert_eq!(model.k_mult_max, 2.5);
    assert_eq!(model.rating_source, RatingSource::Mover);
}

#[test]
fn test_model_default_performance_elo() {
    let model = Model::default();
    assert_eq!(model.elo_rating_weight, 0.7);
    assert_eq!(model.elo_offset, 150.0);
}

#[test]
fn test_performance_elo_blends_rating_and_accuracy() {
    let model = Model::default();
    // with a rating: 0.7 * rating + 0.3 * curve + 150, rounded, then kept in [100, 3500]
    let cases = [
        // 0.7 * 800 + 0.3 * 2600 + 150 = 1490 (95% is on the curve at 2600)
        (95.0, Some(800), 1490),
        // 0.7 * 2400 + 0.3 * 350 + 150 = 1935 (a strong player with a bad game)
        (50.0, Some(2400), 1935),
        // 0.7 * 2500 + 0.3 * 133 + 150 = 1939.9 (a bad game keeps the rating's share)
        (20.0, Some(2500), 1940),
        // 0.7 * 3000 + 0.3 * 2900 + 150 = 3120 (above 3000)
        (100.0, Some(3000), 3120),
        // 0.7 * 1 + 0.3 * 100 + 150 = 180.7, rounded to 181
        (0.0, Some(1), 181),
        // 0.7 * 4000 + 0.3 * 2900 + 150 = 3820, cut to the ceiling
        (100.0, Some(4000), 3500),
        // an i64::MAX rating stays a finite f64 and is cut to the ceiling too
        (50.0, Some(i64::MAX), 3500),
        // without a rating, or with rating 0: the curve alone (98% is at 2780)
        (98.0, None, 2780),
        (98.0, Some(0), 2780),
        (50.0, None, 350),
        // the curve at 0% is the floor
        (0.0, None, 100),
    ];
    for (acc, real, elo) in cases {
        assert_eq!(
            estimate_performance_elo(acc, real, &model),
            elo,
            "accuracy {acc}, real {real:?}"
        );
    }
}

#[test]
fn test_performance_elo_of_a_color_without_moves() {
    // no game to judge: the bottom of the curve, whatever the rating
    let pgn = "[WhiteElo \"1500\"]\n[BlackElo \"1500\"]\n\n1. e4 1-0\n";
    let analysis = analyze(pgn, &mut scripted());
    assert_eq!(analysis.accuracy.black, 0.0);
    assert_eq!(analysis.performance_elo.black, 100);
    assert!(analysis.performance_elo.white > 1000);
}

#[test]
fn test_performance_elo_reads_the_model() {
    // weight 0 and offset 0: the curve alone (95% is at 2600)
    let curve_only = Model {
        elo_rating_weight: 0.0,
        elo_offset: 0.0,
        ..Model::default()
    };
    assert_eq!(estimate_performance_elo(95.0, Some(800), &curve_only), 2600);
    // weight 1 and offset 0: the rating itself
    let rating_only = Model {
        elo_rating_weight: 1.0,
        elo_offset: 0.0,
        ..Model::default()
    };
    assert_eq!(estimate_performance_elo(95.0, Some(800), &rating_only), 800);
    assert_eq!(
        estimate_performance_elo(100.0, Some(3000), &rating_only),
        3000
    );
    // an exact tie goes to the even number: 1000 + 0.5 = 1000.5 -> 1000
    let tie = Model {
        elo_offset: 0.5,
        ..rating_only
    };
    assert_eq!(estimate_performance_elo(95.0, Some(1000), &tie), 1000);
    // the ceiling: 2900 + 600 = 3500 is kept, and 2900 + 601 is cut to 3500
    let on_ceiling = Model {
        elo_rating_weight: 1.0,
        elo_offset: 600.0,
        ..Model::default()
    };
    assert_eq!(
        estimate_performance_elo(50.0, Some(2900), &on_ceiling),
        3500
    );
    let above_ceiling = Model {
        elo_offset: 601.0,
        ..on_ceiling
    };
    assert_eq!(
        estimate_performance_elo(50.0, Some(2900), &above_ceiling),
        3500
    );
    // the floor: 2400 - 2300 = 100 is kept, and 2400 - 2301 is cut to 100
    let on_floor = Model {
        elo_rating_weight: 1.0,
        elo_offset: -2300.0,
        ..Model::default()
    };
    assert_eq!(estimate_performance_elo(50.0, Some(2400), &on_floor), 100);
    let below_floor = Model {
        elo_offset: -2301.0,
        ..on_floor
    };
    assert_eq!(
        estimate_performance_elo(50.0, Some(2400), &below_floor),
        100
    );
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

/// The model of the rating tests: the slope grows 0.065 per 100 points above 1500, within 0.5 and 2.5.
fn steep() -> Model {
    Model {
        k_mult_at_1500: 1.0,
        k_mult_per_100: 0.065,
        k_mult_min: 0.5,
        k_mult_max: 2.5,
        ..Model::default()
    }
}

fn analyze_rated(
    pgn: &str,
    white: Option<i64>,
    black: Option<i64>,
    engine: &mut dyn Engine,
    model: &Model,
) -> Analysis {
    review_core::analysis::analyze_pgn(pgn, white, black, engine, &Book::load(), 15, model).unwrap()
}

fn rating(white: Option<i64>, black: Option<i64>) -> ByColor<Option<i64>> {
    ByColor { white, black }
}

#[test]
fn test_classification_k_follows_rating() {
    let model = steep();
    let k = |elo| classification_k(&model, rating(Some(elo), None), Color::White);
    assert_eq!(k(1500), WP_K);
    assert!((k(2500) - WP_K * 1.65).abs() < 1e-12);
    let scaled = Model {
        k_mult_at_1500: 1.3,
        ..steep()
    };
    let k = classification_k(&scaled, rating(Some(1500), None), Color::White);
    assert!((k - WP_K * 1.3).abs() < 1e-12);
}

#[test]
fn test_classification_k_clamps() {
    let model = steep();
    let k = |elo| classification_k(&model, rating(Some(elo), None), Color::White) / WP_K;
    assert!((k(100) - 0.5).abs() < 1e-12); // 0.09 is below k_mult_min
    assert!((k(3500) - 2.3).abs() < 1e-9); // 2.3 is inside [0.5, 2.5]
    assert!((k(5000) - 2.5).abs() < 1e-12); // 3.275 is above k_mult_max
}

#[test]
fn test_classification_k_reads_the_rating_source() {
    let with_source = |rating_source| Model {
        rating_source,
        ..steep()
    };
    let both = rating(Some(1000), Some(2600));
    let k = |model: &Model, real_elo, mover| classification_k(model, real_elo, mover) / WP_K;
    // the mover's rating, the opponent's, and the mean of the two for either colour
    assert!((k(&steep(), both, Color::White) - 0.675).abs() < 1e-9);
    assert!((k(&with_source(RatingSource::Opponent), both, Color::White) - 1.715).abs() < 1e-9);
    assert!((k(&with_source(RatingSource::Mean), both, Color::White) - 1.195).abs() < 1e-9);
    assert!((k(&with_source(RatingSource::Mean), both, Color::Black) - 1.195).abs() < 1e-9);
    // a rating of 0 or less counts as missing; with one rating the mean is WP_K, and the
    // opponent is WP_K for the player facing the unrated one
    let one = rating(Some(1000), None);
    assert_eq!(
        classification_k(&with_source(RatingSource::Mean), one, Color::White),
        WP_K
    );
    assert_eq!(
        classification_k(&with_source(RatingSource::Opponent), one, Color::White),
        WP_K
    );
    assert_eq!(
        classification_k(&steep(), rating(Some(0), None), Color::White),
        WP_K
    );
    let json = Model::from_json(r#"{"rating_source": "opponent"}"#).unwrap();
    assert_eq!(json.rating_source, RatingSource::Opponent);
}

/// Out of theory: 1. h3 loses 40 cp. Line 1 is a3, so h3 is not the best move.
const SMALL_LOSS: &str =
    "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/8/8/PPPPPPPP/4K3 w - - 0 1\"]\n\n1. h3 *\n";

/// 0 cp before h3, then +40 for Black after it, each from the side to move.
fn small_loss() -> ScriptedEngine<impl FnMut(&Chess) -> i32> {
    let mut scores = [0, 40].into_iter();
    scripted_with(move |_| scores.next().unwrap())
        .with_lines(&[("4k3/8/8/8/8/8/PPPPPPPP/4K3 w - - 0 1", &["a2a3", "h2h3"])])
}

#[test]
fn test_steeper_curve_turns_a_small_loss_into_an_error() {
    let class_at = |rating| {
        let analysis = analyze_rated(SMALL_LOSS, Some(rating), None, &mut small_loss(), &steep());
        analysis.moves[0].classification
    };
    assert_eq!(class_at(1000), "good");
    assert_eq!(class_at(2600), "inaccuracy");
}

/// Each search of the game gets the next score, from the side to move.
fn in_order(scores: &[i32]) -> ScriptedEngine<impl FnMut(&Chess) -> i32> {
    let mut scores = scores.to_vec().into_iter();
    scripted_with(move |_| scores.next().unwrap())
}

#[test]
fn test_no_rating_keeps_todays_curve() {
    // 1.3 at 1500 scales every WP of the curve: a missing rating read as 1500 changes the JSON
    let at_1500 = Model {
        k_mult_at_1500: 1.3,
        ..Model::default()
    };
    let flat = Model {
        k_mult_at_1500: 1.0,
        k_mult_per_100: 0.0,
        k_mult_min: 1.0,
        k_mult_max: 1.0,
        ..Model::default()
    };
    let expected = analyze_rated(SMALL_LOSS, None, None, &mut small_loss(), &flat);
    let unrated = analyze_rated(SMALL_LOSS, None, None, &mut small_loss(), &at_1500);
    assert_eq!(
        serde_json::to_value(&expected).unwrap(),
        serde_json::to_value(&unrated).unwrap()
    );
    // a game with no header, from the start position
    let plain = "1. e4 e5 2. Nf3 *\n";
    let scores = [0, 30, -20, 60];
    let expected = analyze_rated(plain, None, None, &mut in_order(&scores), &flat);
    let unrated = analyze_rated(plain, None, None, &mut in_order(&scores), &at_1500);
    assert_eq!(
        serde_json::to_value(&expected).unwrap(),
        serde_json::to_value(&unrated).unwrap()
    );
}

#[test]
fn test_bar_and_series_ignore_rating() {
    let rated = analyze_rated(SMALL_LOSS, Some(2600), None, &mut small_loss(), &steep());
    let unrated = analyze_rated(SMALL_LOSS, None, None, &mut small_loss(), &steep());
    assert_eq!(
        rated.moves[0].wp_white_after,
        unrated.moves[0].wp_white_after
    );
    let wp_white = |analysis: &Analysis| -> Vec<f64> {
        analysis
            .wp_series
            .iter()
            .map(|point| point.wp_white)
            .collect()
    };
    assert_eq!(wp_white(&rated), wp_white(&unrated));
    // only the classes, which the curve decides, move
    assert_ne!(
        rated.moves[0].classification,
        unrated.moves[0].classification
    );
}

/// Line 1 plays `first` at +50 and line 2 `second` at -250, from the side to move.
fn two_lines(first: &str, second: &str) -> Vec<Line> {
    vec![
        Line {
            score: Score::Cp(50),
            pv: vec![first.to_string()],
        },
        Line {
            score: Score::Cp(-250),
            pv: vec![second.to_string()],
        },
    ]
}

#[test]
fn test_great_floor_and_ceiling() {
    // (is_best, WP before, WP after, 2nd line, recaptured, expected): one row per condition
    let cases = [
        (true, 0.6, 0.6, Some(0.51), false, false), // 2nd line 0.09 below
        (true, 0.6, 0.6, Some(0.49), false, true),  // 2nd line 0.11 below
        (true, 0.6, 0.39, Some(0.4), false, false), // WP after 0.39 is below the floor
        (true, 0.6, 0.40, Some(0.4), false, true),  // on the floor
        (true, 0.6, 0.41, Some(0.4), false, true),
        (true, 0.91, 0.6, Some(0.5), false, false), // already won
        (true, 0.90, 0.6, Some(0.5), false, true),  // on the ceiling
        (true, 0.89, 0.6, Some(0.5), false, true),
        (false, 0.6, 0.6, Some(0.4), false, false), // not line 1
        (true, 0.6, 0.6, None, false, false),       // no 2nd line
        (true, 0.6, 0.6, Some(0.4), true, false),   // a recapture
        (true, 0.6, 0.6, Some(0.4), false, true),
    ];
    for (is_best, before, after, second, recapture, expected) in cases {
        assert_eq!(
            is_great_move(is_best, before, after, second, recapture, &Model::default()),
            expected,
            "{is_best} {before} {after} {second:?} {recapture}"
        );
    }
}

/// 1. Kg2 Bd4 captures nothing: the bishop only arrives on d4, so 2. Rxd4 takes it there and is no
/// recapture.
const QUIET_ARRIVAL: &str =
    "[SetUp \"1\"]\n[FEN \"4k3/8/1b6/8/8/8/7p/3R3K w - - 0 1\"]\n\n1. Kg2 Bd4 2. Rxd4 *\n";

fn quiet_arrival_engine() -> ScriptedEngine<impl FnMut(&Chess) -> i32> {
    scripted_with(|_| 0).with_answer(
        "4k3/8/8/8/3b4/8/6Kp/3R4 w - - 2 2",
        two_lines("d1d4", "g2h2"),
    )
}

#[test]
fn test_great_reads_the_model() {
    // Rxd4 is Great with the defaults; each field moved past the position moves it out
    let class_with = |model: Model| {
        let analysis = analyze_rated(
            QUIET_ARRIVAL,
            None,
            None,
            &mut quiet_arrival_engine(),
            &model,
        );
        analysis.moves[2].classification
    };
    assert_eq!(class_with(Model::default()), "great");
    // the 2nd line is 0.26 below
    let gap = Model {
        great_only_2nd_drop: 0.30,
        ..Model::default()
    };
    assert_eq!(class_with(gap), "best");
    // WP after 0.50
    let floor = Model {
        great_wp_floor: 0.55,
        ..Model::default()
    };
    assert_eq!(class_with(floor), "best");
    // WP before 0.546
    let ceiling = Model {
        great_wp_ceiling: 0.50,
        ..Model::default()
    };
    assert_eq!(class_with(ceiling), "best");
}

#[test]
fn test_recapture_is_not_great() {
    // 1. Kg2 Bxd4 2. Rxd4: the rook takes back on d4, the 2nd line (Kxh2) is 0.26 below
    let recapture =
        "[SetUp \"1\"]\n[FEN \"4k3/8/1b6/8/3N4/8/7p/3R3K w - - 0 1\"]\n\n1. Kg2 Bxd4 2. Rxd4 *\n";
    let engine = |first: &str, second: &str| {
        scripted_with(|_| 0).with_answer(
            "4k3/8/8/8/3b4/8/6Kp/3R4 w - - 0 2",
            two_lines(first, second),
        )
    };
    let class_of = |pgn: &str, engine: &mut dyn Engine| {
        analyze_rated(pgn, None, None, engine, &Model::default()).moves[2].classification
    };
    assert_eq!(class_of(recapture, &mut engine("d1d4", "g2h2")), "best");
    // same position, but line 1 is a capture on another square (the king takes on h2): Great
    let other_square =
        "[SetUp \"1\"]\n[FEN \"4k3/8/1b6/8/3N4/8/7p/3R3K w - - 0 1\"]\n\n1. Kg2 Bxd4 2. Kxh2 *\n";
    assert_eq!(class_of(other_square, &mut engine("g2h2", "d1d4")), "great");
    // the opponent's move is no capture: taking the bishop on d4 is no recapture
    assert_eq!(
        class_of(QUIET_ARRIVAL, &mut quiet_arrival_engine()),
        "great"
    );
    // en passant lands on e3, and the pawn on f2 takes back there
    let en_passant =
        "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/3p4/8/4PP2/4K3 w - - 0 1\"]\n\n1. e4 dxe3 2. fxe3 *\n";
    let mut en_passant_engine = scripted_with(|_| 0).with_answer(
        "4k3/8/8/8/8/4p3/5P2/4K3 w - - 0 2",
        two_lines("f2e3", "e1e2"),
    );
    assert_eq!(class_of(en_passant, &mut en_passant_engine), "best");
}

#[test]
fn test_only_saving_move_reads_the_curve_of_the_mover() {
    // 1. c8=Q+ is best, and line 2 (c8=R) is 80 cp down: the gap is 0.073 on WP_K, below
    // great_only_2nd_drop (0.10), and 0.124 at White's 2600, above it
    let fen = "7k/2P5/8/8/8/6q1/8/7K w - - 0 1";
    let pgn = format!("[SetUp \"1\"]\n[FEN \"{fen}\"]\n\n1. c8=Q+ *\n");
    let engine = || {
        scripted_with(|_| 0).with_answer(
            fen,
            vec![
                Line {
                    score: Score::Cp(0),
                    pv: vec!["c7c8q".to_string()],
                },
                Line {
                    score: Score::Cp(-80),
                    pv: vec!["c7c8r".to_string()],
                },
            ],
        )
    };
    let class_at = |white, black| {
        let analysis = analyze_rated(&pgn, white, black, &mut engine(), &steep());
        analysis.moves[0].classification
    };
    assert_eq!(class_at(None, None), "best");
    assert_eq!(class_at(Some(2600), None), "great");
    // Black's rating does not move the curve of White's move
    assert_eq!(class_at(None, Some(2600)), "best");
}

#[test]
fn test_mate_moves_lost() {
    // (the mover's score before, the opponent's score after): mate in n, mate in m
    let lost = |before, after| mate_moves_lost(Score::Mate(before), Score::Mate(after));
    assert_eq!(lost(5, -4), Some(0));
    assert_eq!(lost(5, -5), Some(1));
    assert_eq!(lost(5, -8), Some(4));
    assert_eq!(lost(1, 0), Some(0));
    assert_eq!(lost(3, -1), Some(-1)); // a shorter mate is no loss
    assert_eq!(lost(-5, 5), Some(0));
    assert_eq!(lost(-5, 4), Some(1));
    assert_eq!(lost(-1, 1), Some(0));
    assert_eq!(lost(-3, 5), Some(-2));
    // the mate changes hands, or a centipawn score is on one side
    assert_eq!(lost(3, 2), None);
    assert_eq!(lost(-3, -2), None);
    assert_eq!(mate_moves_lost(Score::Cp(30), Score::Mate(-5)), None);
    assert_eq!(mate_moves_lost(Score::Mate(5), Score::Cp(-30)), None);
}

/// The position of the knight move: 1. c8=N, a mate in 5 for White; line 1 is c8=Q (c7c8q).
const KNIGHT_PGN: &str = "[SetUp \"1\"]\n[FEN \"7k/2P5/8/8/8/6q1/8/7K w - - 0 1\"]\n\n1. c8=N *\n";
const QUEEN_PGN: &str = "[SetUp \"1\"]\n[FEN \"7k/2P5/8/8/8/6q1/8/7K w - - 0 1\"]\n\n1. c8=Q+ *\n";

/// Scores of the searches: (FEN, the line 1 moves, score from the side to move).
fn answers(rows: &[(&str, &[&str], Score)]) -> ScriptedEngine<fn(&Chess) -> i32> {
    let no_cp: fn(&Chess) -> i32 = |_| 0;
    rows.iter()
        .fold(scripted_with(no_cp), |engine, (fen, pv, score)| {
            let pv = pv.iter().map(|m| m.to_string()).collect();
            engine.with_answer(fen, vec![Line { score: *score, pv }])
        })
}

/// Searches of the knight game: before 1. c8=N and after it.
fn knight_mate(before: Score, after: Score) -> ScriptedEngine<fn(&Chess) -> i32> {
    answers(&[
        ("7k/2P5/8/8/8/6q1/8/7K w - - 0 1", &["c7c8q"], before),
        ("2N4k/8/8/8/8/6q1/8/7K b - - 0 1", &[], after),
    ])
}

/// The class and WP drop of the first move of a game.
fn first_move(pgn: &str, engine: &mut dyn Engine, model: &Model) -> (&'static str, f64) {
    let analysis = analyze_rated(pgn, None, None, engine, model);
    (analysis.moves[0].classification, analysis.moves[0].wp_drop)
}

#[test]
fn test_longer_mate_costs_a_drop() {
    let one = Model {
        mate_stretch: 1,
        mate_stretch_drop: 0.01,
        ..Model::default()
    };
    let two = Model {
        mate_stretch: 2,
        mate_stretch_drop: 0.01,
        ..Model::default()
    };
    let heavy = Model {
        mate_stretch: 1,
        mate_stretch_drop: 0.15,
        ..Model::default()
    };
    let mate_after = |after| knight_mate(Score::Mate(5), Score::Mate(after));
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mate_after(-5), &one),
        ("excellent", 0.01)
    );
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mate_after(-4), &one),
        ("best", 0.0)
    );
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mate_after(-5), &two),
        ("best", 0.0)
    );
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mate_after(-6), &two),
        ("excellent", 0.01)
    );
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mate_after(-5), &heavy),
        ("mistake", 0.15)
    );
    // on line 1 (1. c8=Q+) the class stays best, whatever the drop
    let mut queen = answers(&[
        (
            "7k/2P5/8/8/8/6q1/8/7K w - - 0 1",
            &["c7c8q"],
            Score::Mate(5),
        ),
        ("2Q4k/8/8/8/8/6q1/8/7K b - - 0 1", &[], Score::Mate(-5)),
    ]);
    assert_eq!(first_move(QUEEN_PGN, &mut queen, &one).0, "best");
}

#[test]
fn test_nearer_mate_costs_a_drop() {
    let one = Model {
        mate_stretch: 1,
        mate_stretch_drop: 0.01,
        ..Model::default()
    };
    // the mover is mated in 5; the move that brings the mate closer costs a drop
    let mated_after = |after| knight_mate(Score::Mate(-5), Score::Mate(after));
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mated_after(5), &one),
        ("best", 0.0)
    );
    assert_eq!(
        first_move(KNIGHT_PGN, &mut mated_after(4), &one),
        ("excellent", 0.01)
    );
}

#[test]
fn test_mate_forms_stay_in_range() {
    // the rule off (the drop of a stretch is 0, as a saturated WP gives) and the calibrated model
    let without = Model {
        mate_stretch_drop: 0.0,
        ..Model::default()
    };
    let with = Model::default();
    // (before, after, class without the rule, class with it), for 1. c8=N on the knight position
    let knight: [(Score, Score, &str, &str); 7] = [
        // the mover's own mate, one move longer than on the best line
        (Score::Mate(5), Score::Mate(-5), "best", "excellent"),
        // the same, two moves longer
        (Score::Mate(5), Score::Mate(-6), "best", "excellent"),
        // a mate lost for a centipawn score
        (Score::Mate(5), Score::Cp(0), "blunder", "blunder"),
        // a mate suffered, one move nearer
        (Score::Mate(-5), Score::Mate(4), "best", "excellent"),
        // a mate suffered after a centipawn score
        (Score::Cp(0), Score::Mate(3), "blunder", "blunder"),
        // the mate changes hands, the mover now suffers it
        (Score::Mate(3), Score::Mate(2), "blunder", "blunder"),
        // the mate changes hands the other way: the mate suffered turns into one given
        (Score::Mate(-3), Score::Mate(-2), "best", "best"),
    ];
    for (before, after, without_class, with_class) in knight {
        for (model, expected) in [(&without, without_class), (&with, with_class)] {
            let (class, drop) = first_move(KNIGHT_PGN, &mut knight_mate(before, after), model);
            assert_eq!(class, expected, "{before:?} {after:?}");
            assert!(
                (0.0..=1.0).contains(&drop),
                "{before:?} {after:?}: drop {drop}"
            );
        }
    }
    // the mate given on the spot (1. Ra8#), and a mate found by a move that was 50 cp before
    const RA8_PGN: &str = "[SetUp \"1\"]\n[FEN \"7k/8/6K1/8/8/8/8/R7 w - - 0 1\"]\n\n1. Ra8# *\n";
    let ra8: [&[(&str, &[&str], Score)]; 2] = [
        &[
            ("7k/8/6K1/8/8/8/8/R7 w - - 0 1", &["a1a8"], Score::Mate(1)),
            ("R6k/8/6K1/8/8/8/8/8 b - - 1 1", &[], Score::Mate(0)),
        ],
        &[
            ("7k/8/6K1/8/8/8/8/R7 w - - 0 1", &["a1a8"], Score::Cp(50)),
            ("R6k/8/6K1/8/8/8/8/8 b - - 1 1", &[], Score::Mate(0)),
        ],
    ];
    for rows in ra8 {
        for model in [&without, &with] {
            let (class, drop) = first_move(RA8_PGN, &mut answers(rows), model);
            assert_eq!(class, "best", "{rows:?}");
            assert!((0.0..=1.0).contains(&drop), "{rows:?}: drop {drop}");
        }
    }
}

#[test]
fn test_model_default_miss() {
    let model = Model::default();
    assert_eq!(model.miss_opponent_drop, 0.10);
    assert_eq!(model.miss_min_drop, 0.10);
}

const START_P0: &str = "4k3/8/8/8/8/8/PPPPPPPP/4K3 w - - 0 1";
const AFTER_H3: &str = "4k3/8/8/8/8/7P/PPPPPPP1/4K3 b - - 0 1";
const AFTER_KE7: &str = "8/4k3/8/8/8/7P/PPPPPPP1/4K3 w - - 1 2";
const AFTER_KD1: &str = "8/4k3/8/8/8/7P/PPPPPPP1/3K4 b - - 2 2";

/// The cp of a side to move with this WP, on the mover's slope (no rating: WP_K).
fn cp_at(wp: f64) -> i32 {
    ((wp / (1.0 - wp)).ln() / WP_K).round() as i32
}

/// 1. h3 (White, the opponent) and Ke7 (Black, the mover), the drops set by the scores: the
/// opponent's WP goes from 0.5 to 0.5 - opponent_drop, the mover's from there down by mover_drop.
/// A move on line 1 is the first line of its search.
fn two_plies(
    opponent_drop: f64,
    opponent_best: bool,
    mover_drop: f64,
    mover_best: bool,
) -> ScriptedEngine<fn(&Chess) -> i32> {
    let start: &[&str] = if opponent_best { &["h2h3"] } else { &["a2a3"] };
    let after_h3: &[&str] = if mover_best { &["e8e7"] } else { &["e8d7"] };
    answers(&[
        (START_P0, start, Score::Cp(0)),
        (AFTER_H3, after_h3, Score::Cp(cp_at(0.5 + opponent_drop))),
        (
            AFTER_KE7,
            &[],
            Score::Cp(cp_at(0.5 - opponent_drop + mover_drop)),
        ),
    ])
}

const H3_PGN: &str =
    "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/8/8/PPPPPPPP/4K3 w - - 0 1\"]\n\n1. h3 Ke7 *\n";

#[test]
fn test_miss_needs_two_mistakes() {
    // (the opponent's drop, on line 1, the mover's drop, on line 1, the mover's class): a miss
    // needs both drops at 0.10 or more and neither move on line 1
    let cases = [
        (0.095, false, 0.105, false, "mistake"),
        (0.105, false, 0.095, false, "inaccuracy"),
        (0.095, false, 0.095, false, "inaccuracy"),
        (0.105, false, 0.105, false, "miss"),
        // the opponent's move is line 1: no miss, though its drop is above 0.10
        (0.105, true, 0.105, false, "mistake"),
        // the mover's move is line 1: best
        (0.105, false, 0.105, true, "best"),
    ];
    for (opponent_drop, opponent_best, mover_drop, mover_best, expected) in cases {
        let mut engine = two_plies(opponent_drop, opponent_best, mover_drop, mover_best);
        let analysis = analyze_rated(H3_PGN, None, None, &mut engine, &Model::default());
        assert_eq!(
            analysis.moves[1].classification, expected,
            "opponent {opponent_drop} best {opponent_best}, mover {mover_drop} best {mover_best}"
        );
    }
}

#[test]
fn test_miss_after_a_miss() {
    // 1. h3 Ke7 2. Kd1: each move is a blunder, dropping at least 0.20 (0.22, 0.31, 0.31), and
    // none is on line 1. The third is a miss after a miss; before the rule, only a blunder before
    // it counted, so it was a blunder
    let pgn =
        "[SetUp \"1\"]\n[FEN \"4k3/8/8/8/8/8/PPPPPPPP/4K3 w - - 0 1\"]\n\n1. h3 Ke7 2. Kd1 *\n";
    let mut engine = answers(&[
        (START_P0, &["a2a3"], Score::Cp(0)),
        (AFTER_H3, &["e8d7"], Score::Cp(260)),
        (AFTER_KE7, &["a2a3"], Score::Cp(100)),
        (AFTER_KD1, &[], Score::Cp(260)),
    ]);
    let analysis = analyze_rated(pgn, None, None, &mut engine, &Model::default());
    let classes: Vec<&str> = analysis.moves.iter().map(|m| m.classification).collect();
    assert_eq!(classes, ["blunder", "miss", "miss"]);
}

#[test]
fn test_miss_reads_the_model() {
    // the same game with the model's 0.20 after the opponent and 0.02 for the mover: a good move
    // (drop 0.035) after a blunder is a miss, and after a mistake (0.15) it stays good
    let lenient = Model {
        miss_opponent_drop: 0.20,
        miss_min_drop: 0.02,
        ..Model::default()
    };
    let class_of = |opponent_drop: f64, model: &Model| {
        let mut engine = two_plies(opponent_drop, false, 0.035, false);
        analyze_rated(H3_PGN, None, None, &mut engine, model).moves[1].classification
    };
    assert_eq!(class_of(0.25, &lenient), "miss");
    assert_eq!(class_of(0.15, &lenient), "good");
    // the default model needs 0.10 from the mover too
    assert_eq!(class_of(0.25, &Model::default()), "good");
}

/// The decay of lila's accuracy formula; the default model uses a calibrated decay instead.
const LILA_DECAY: f64 = 0.04354415386753951;

/// The model with lila's accuracy numbers: its decay, and an even mean of the two means.
fn lila_accuracy() -> Model {
    Model {
        acc_decay: LILA_DECAY,
        acc_harmonic_weight: 0.5,
        ..Model::default()
    }
}

/// Equal to the expected value within 1e-9.
fn assert_close(actual: f64, expected: f64, case: &str) {
    assert!(
        (actual - expected).abs() < 1e-9,
        "{case}: {actual} != {expected}"
    );
}

#[test]
fn test_model_default_accuracy() {
    let model = Model::default();
    assert_eq!(model.acc_decay, 0.055);
    assert_eq!(model.acc_harmonic_weight, 0.1);
}

#[test]
fn test_accuracy_weight_moves_the_mean() {
    // White's accuracy on the 5-position series of test_accuracy (cp 0, 0, 200, 100, 10000) at the
    // default decay: 76.8533299664 from the harmonic mean alone, 66.3572991734 from the
    // volatility-weighted mean alone, their half and half 71.6053145699 (computed with Python)
    let cps = [0, 0, 200, 100, 10000];
    let white = |weight: f64| {
        let model = Model {
            acc_harmonic_weight: weight,
            ..Model::default()
        };
        game_accuracy(true, &cps, &model).white
    };
    assert_close(white(1.0), 76.85332996643365, "harmonic only");
    assert_close(white(0.0), 66.35729917337201, "weighted only");
    assert_close(white(0.5), 71.60531456990283, "half and half");
    // a colour without moves stays at 0.0 at either end of the weight
    for weight in [0.0, 1.0] {
        let model = Model {
            acc_harmonic_weight: weight,
            ..Model::default()
        };
        let acc = game_accuracy(true, &[15], &model);
        assert_eq!((acc.white, acc.black), (0.0, 0.0), "weight {weight}");
    }
}

#[test]
fn test_accuracy_decay_makes_a_drop_cheaper_or_dearer() {
    // a drop of 20 win points: 41.0168187414 with lila's decay, 32.1743231299 with 0.055 (Python)
    let drop = |decay: f64| {
        let model = Model {
            acc_decay: decay,
            ..Model::default()
        };
        move_accuracy_lichess(60.0, 40.0, &model)
    };
    assert_close(drop(LILA_DECAY), 41.016818741417126, "lila");
    assert_close(drop(0.055), 32.1743231298712, "0.055");
    assert!(drop(0.055) < drop(LILA_DECAY));
    // no drop is 100 with any decay
    for decay in [LILA_DECAY, 0.055] {
        let model = Model {
            acc_decay: decay,
            ..Model::default()
        };
        assert_eq!(move_accuracy_lichess(60.0, 60.0, &model), 100.0);
    }
}

#[test]
fn test_analysis_accuracy_reads_the_model() {
    // the same game under lila's numbers and under the defaults: the accuracies differ, the
    // classes do not
    let analyze_with = |model: &Model| {
        let mut engine = two_plies(0.15, false, 0.035, false);
        analyze_rated(H3_PGN, None, None, &mut engine, model)
    };
    let lila = analyze_with(&lila_accuracy());
    let default = analyze_with(&Model::default());
    assert_ne!(lila.accuracy, default.accuracy);
    // the whole game is one phase: it has the accuracy of the game
    let phase = default.phases.endgame;
    assert_eq!(phase.white.accuracy, Some(default.accuracy.white));
    assert_eq!(phase.black.accuracy, Some(default.accuracy.black));
    let classes = |analysis: &Analysis| {
        analysis
            .moves
            .iter()
            .map(|m| m.classification)
            .collect::<Vec<_>>()
    };
    assert_eq!(classes(&lila), classes(&default));
}
