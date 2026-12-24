//! puzzle_elo: the points of a puzzle. The numbers of the first test are those of the simulation the
//! formula was chosen with.
use review_core::puzzle_elo::{PuzzleElo, PuzzleResult};

/// A puzzle of 3 moves.
fn result(rating: i64, moves_right: u32, seconds: f64) -> PuzzleResult {
    PuzzleResult {
        rating,
        moves: 3,
        moves_right,
        seconds,
    }
}

fn settled(elo: f64) -> PuzzleElo {
    PuzzleElo { elo, doubt: 60.0 }
}

#[test]
fn test_points_follow_difficulty_moves_and_speed() {
    // usual: the seconds a right answer takes; then half of them, those, twice and wrong after 0, 1, 2
    for (rating, usual, points) in [
        (1000, 19.7, [7.5, 6.2, 5.3, -15.7, -10.5, -5.2]),
        (1200, 26.0, [15.5, 13.0, 11.0, -10.4, -6.9, -3.5]),
        (1500, 39.4, [26.4, 22.0, 18.7, -3.1, -2.1, -1.0]),
    ] {
        let answers = [
            result(rating, 3, usual / 2.0),
            result(rating, 3, usual),
            result(rating, 3, usual * 2.0),
            result(rating, 0, 1.0),
            result(rating, 1, 1.0),
            result(rating, 2, 1.0),
        ];
        for (answer, expected) in answers.iter().zip(points) {
            let change = settled(1200.0).after(answer, 0.0).elo - 1200.0;
            assert!(
                (change - expected).abs() < 0.06,
                "{answer:?}: {change} instead of {expected}"
            );
        }
    }
}

#[test]
fn test_the_points_vary_from_the_first_puzzle_and_settle_after_ten() {
    let start = PuzzleElo::start(1200.0);
    // solved in half the usual time, in that time, in twice that time; wrong after 0, 1, 2
    for (moves_right, seconds, points) in [
        (3, 13.0, 37.0),
        (3, 26.0, 31.0),
        (3, 52.0, 26.0),
        (0, 5.0, -25.0),
        (1, 5.0, -16.0),
        (2, 5.0, -8.0),
    ] {
        let change = start.after(&result(1200, moves_right, seconds), 0.0).elo - 1200.0;
        assert_eq!(change.round(), points, "{moves_right} {seconds}");
    }
    // the cap: much harder and at once
    assert_eq!(start.after(&result(1500, 3, 0.0), 0.0).elo, 1240.0);

    let mut now = start;
    let lost: Vec<f64> = (0..13)
        .map(|_| {
            now = PuzzleElo { elo: 1200.0, ..now }.after(&result(1200, 0, 5.0), 0.0);
            1200.0 - now.elo
        })
        .collect();
    assert!(lost.windows(2).all(|pair| pair[0] >= pair[1]), "{lost:?}");
    assert!(
        lost[2] > 18.0 && lost[9] < 13.0 && lost[12] < 10.5,
        "{lost:?}"
    );
}

#[test]
fn test_a_longer_puzzle_has_more_time() {
    let solved = |moves| PuzzleResult {
        rating: 1200,
        moves,
        moves_right: moves,
        seconds: 13.0,
    };
    let gains: Vec<f64> = [1, 2, 5]
        .map(|moves| settled(1200.0).after(&solved(moves), 0.0).elo)
        .to_vec();
    assert!(gains[0] < gains[1] && gains[1] < gains[2], "{gains:?}");
}

#[test]
fn test_solving_never_costs_and_losing_never_pays() {
    for elo in (100..=3500).step_by(100) {
        for rating in (400..=2800).step_by(100) {
            for doubt in [60.0, 200.0] {
                let before = PuzzleElo {
                    elo: f64::from(elo),
                    doubt,
                };
                for seconds in [0.0, 20.0, 1e9] {
                    let up = before.after(&result(rating, 3, seconds), 0.0).elo - before.elo;
                    assert!((0.0..=40.0).contains(&up), "{elo} {rating} {up}");
                }
                for right in 0..3 {
                    let down = before.after(&result(rating, right, 5.0), 0.0).elo - before.elo;
                    assert!((-40.0..=0.0).contains(&down), "{elo} {rating} {down}");
                }
            }
        }
    }
}

#[test]
fn test_the_elo_stays_inside_its_range() {
    assert_eq!(PuzzleElo::start(-5.0).elo, 100.0);
    assert_eq!(PuzzleElo::start(9000.0).elo, 3500.0);
    assert_eq!(settled(101.0).after(&result(400, 0, 5.0), 0.0).elo, 100.0);
}

#[test]
fn test_the_doubt_falls_puzzle_by_puzzle_and_grows_with_the_days() {
    let mut now = PuzzleElo::start(1200.0);
    assert_eq!((now.elo, now.doubt), (1200.0, 100.0));
    let puzzles = (1..100)
        .find(|n| {
            now = now.after(&result(1200, 3 * (n % 2), 60.0), 0.0);
            now.doubt == 60.0
        })
        .unwrap();
    assert!((10..=13).contains(&puzzles), "{puzzles}");

    let doubt_after = |days| settled(1200.0).after(&result(1200, 0, 5.0), days).doubt;
    assert_eq!(doubt_after(0.0), 60.0);
    assert!(doubt_after(30.0) > 70.0 && doubt_after(180.0) > 90.0);
    // no more than at the start, however long the pause
    let start = PuzzleElo::start(1200.0).after(&result(1200, 0, 5.0), 0.0);
    assert_eq!(doubt_after(1e6), start.doubt);
    // a history whose doubt started from 200, as in the first builds
    let old = PuzzleElo {
        elo: 1200.0,
        doubt: 200.0,
    };
    assert_eq!(old.after(&result(1200, 0, 5.0), 0.0), start);
    // the clock of the device went back
    assert_eq!(doubt_after(-1000.0), 60.0);
}
