//! Pool and live::analyze_game on fake engines that answer after a different delay per position.
mod common;

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

use common::{Lagged, analyze, scripted_with};
use review_core::analysis::{analyze_pgn, game_ucis, requests};
use review_core::engine::{Engine, Line};
use review_core::game::read_game;
use review_core::live::{Event, Variant, analyze_game};
use review_core::openings::Book;
use review_core::pool::Pool;
use serde_json::Value;
use shakmaty::{Chess, Position};

/// The Opera Game (Morphy, Paris 1858), public domain: 33 plies, ending in mate.
const OPERA: &str = "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 \
7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 \
14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0\n";

/// The scholar's mate: another game, 7 plies.
const SCHOLAR: &str = "1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0\n";

/// A hung pool must fail a test, not stall it.
const LIMIT: Duration = Duration::from_secs(5);

/// The same answer from every engine for a position, so the engine count cannot matter.
fn cp(board: &Chess) -> i32 {
    (board.fullmoves().get() as i32 * 53 + board.legal_moves().len() as i32 * 29) % 500 - 250
}

fn lagged() -> Box<dyn Engine + Send> {
    Box::new(Lagged::new(scripted_with(cp)))
}

fn lagged_pool(n: usize) -> Pool {
    Pool::new((0..n).map(|_| lagged()).collect()).unwrap()
}

/// Runs `work` on its own thread and waits at most LIMIT for it.
fn within<T: Send + 'static>(work: impl FnOnce() -> T + Send + 'static) -> T {
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let _ = sender.send(work());
    });
    receiver
        .recv_timeout(LIMIT)
        .expect("the work panicked or took longer than 5 s")
}

/// analyze_game on a pool, handing the pool back; the events go to `on_event`.
fn game_on(
    pgn: &'static str,
    book: &Arc<Book>,
    mut pool: Pool,
    mut on_event: impl FnMut(Event) + Send + 'static,
) -> (Result<review_core::analysis::Analysis, String>, Pool) {
    let book = Arc::clone(book);
    within(move || {
        let result = analyze_game(
            pgn,
            None,
            None,
            &book,
            &mut pool,
            &Variant::one_pass(15),
            None,
            &mut on_event,
        );
        (result, pool)
    })
}

#[test]
fn test_pool_answers_in_request_order() {
    assert!(Pool::new(vec![]).is_err());
    for n in [1, 2, 4] {
        let (answers, done, expected) = within(move || {
            let book = Book::load();
            let game = read_game(OPERA, &book).unwrap();
            let ucis = game_ucis(&game);
            let requests = requests(&game, &ucis, 15);
            let expected: Vec<Vec<Line>> = requests
                .iter()
                .map(|r| scripted_with(cp).analyse(r).unwrap())
                .collect();
            let mut pool = lagged_pool(n);
            assert_eq!(pool.len(), n);
            let mut done = Vec::new();
            let answers = pool
                .search_all(&requests, &mut |i, lines, _infos| {
                    done.push((i, lines.to_vec()))
                })
                .unwrap();
            (answers, done, expected)
        });
        assert_eq!(answers.len(), 34, "{n} engines");
        assert_eq!(answers, expected, "{n} engines");
        // on_done sees every index exactly once, with the answer of that request
        let mut seen: Vec<usize> = done.iter().map(|(i, _)| *i).collect();
        seen.sort_unstable();
        assert_eq!(seen, (0..34).collect::<Vec<_>>(), "{n} engines");
        for (i, lines) in &done {
            assert_eq!(lines, &expected[*i], "{n} engines, request {i}");
        }
    }
}

#[test]
fn test_analyze_game_does_not_depend_on_engine_count() {
    let (one, four, plain) = within(|| {
        let book = Book::load();
        let run = |n: usize| {
            let mut pool = lagged_pool(n);
            let analysis = analyze_game(
                OPERA,
                Some(1200),
                Some(1500),
                &book,
                &mut pool,
                &Variant::one_pass(15),
                None,
                &mut |_| {},
            )
            .unwrap();
            serde_json::to_value(&analysis).unwrap()
        };
        let plain = analyze_pgn(
            OPERA,
            Some(1200),
            Some(1500),
            &mut scripted_with(cp),
            &book,
            15,
        )
        .unwrap();
        (run(1), run(4), serde_json::to_value(&plain).unwrap())
    });
    assert_eq!(one, plain);
    assert_eq!(four, plain);
}

#[test]
fn test_plies_come_out_in_order_and_once() {
    let book = Arc::new(Book::load());
    let (sender, receiver) = mpsc::channel();
    let on_event = move |event: Event| {
        let message = match event {
            Event::Ply(m) => Ok(serde_json::to_value(m).unwrap()),
            Event::Answer {
                request,
                done,
                total,
                ..
            } => Err((request.moves.len(), done, total)),
            Event::CacheOff(message) => panic!("the cache is off: {message}"),
        };
        sender.send(message).unwrap();
    };
    let (result, _pool) = game_on(OPERA, &book, lagged_pool(4), on_event);
    let analysis = result.unwrap();
    let n = analysis.moves.len();
    assert_eq!(n, 33);

    // Replay the events in order: at each Answer, the plies out so far are exactly the ones the
    // earlier answers completed (ply k needs answers 0..=k), so each Ply comes out right after
    // the Answer that completes it and not at the end.
    let (mut plies, mut last_answer) = (Vec::<Value>::new(), None);
    let mut answered = vec![false; n + 1];
    for message in receiver.try_iter() {
        match message {
            Ok(ply) => plies.push(ply),
            Err((index, done, total)) => {
                let prefix = answered.iter().take_while(|&&a| a).count();
                assert_eq!(
                    plies.len(),
                    prefix.saturating_sub(1),
                    "plies out before the answer of position {index}"
                );
                assert!(!answered[index], "position {index} answered twice");
                answered[index] = true;
                last_answer = Some((done, total));
            }
        }
    }
    let numbers: Vec<u64> = plies.iter().map(|p| p["ply"].as_u64().unwrap()).collect();
    assert_eq!(numbers, (1..=n as u64).collect::<Vec<_>>());
    assert_eq!(
        Value::Array(plies),
        serde_json::to_value(&analysis.moves).unwrap()
    );
    assert_eq!(last_answer, Some((n + 1, n + 1)));
}

#[test]
fn test_engines_search_at_the_same_time() {
    let (answers, expected, met) = within(|| {
        let book = Book::load();
        let game = read_game(OPERA, &book).unwrap();
        let ucis = game_ucis(&game);
        let requests = requests(&game, &ucis, 15);
        let expected: Vec<Vec<Line>> = requests
            .iter()
            .map(|r| scripted_with(cp).analyse(r).unwrap())
            .collect();
        // Each engine holds its first search until all 4 have one, so only a pool that hands a
        // request to every free engine at once lets them meet; 34 requests are more than 4.
        let announced = Arc::new(AtomicUsize::new(0));
        let met = Arc::new(AtomicUsize::new(0));
        let engines: Vec<Box<dyn Engine + Send>> = (0..4)
            .map(|_| {
                Box::new(Lagged::new(scripted_with(cp)).meeting(4, &announced, &met))
                    as Box<dyn Engine + Send>
            })
            .collect();
        let mut pool = Pool::new(engines).unwrap();
        let answers = pool.search_all(&requests, &mut |_, _, _| {}).unwrap();
        (answers, expected, met.load(Ordering::SeqCst))
    });
    assert_eq!(met, 4, "the engines did not search at the same time");
    assert_eq!(answers, expected);
}

#[test]
fn test_failing_engine_stops_without_hanging() {
    let book = Arc::new(Book::load());
    // The dying engine is never short of searches: the two healthy ones wait, from their second
    // search on, until it has died, so 34 positions leave it more than the 3 it needs.
    let death = Arc::new(AtomicBool::new(false));
    let engines: Vec<Box<dyn Engine + Send>> = vec![
        Box::new(Lagged::new(scripted_with(cp)).dying_at(3, &death)),
        Box::new(Lagged::new(scripted_with(cp)).waiting_for(&death)),
        Box::new(Lagged::new(scripted_with(cp)).waiting_for(&death)),
    ];
    let pool = Pool::new(engines).unwrap();

    let (result, pool) = game_on(OPERA, &book, pool, |_| {});
    assert_eq!(result.err(), Some("engine died at search 3".to_string()));
    assert_eq!(pool.len(), 2);

    // the two healthy engines analyse another game, as a pool that never failed
    let (result, pool) = game_on(SCHOLAR, &book, pool, |_| {});
    assert_eq!(pool.len(), 2);
    let expected = analyze(SCHOLAR, &mut scripted_with(cp));
    assert_eq!(
        serde_json::to_value(result.unwrap()).unwrap(),
        serde_json::to_value(&expected).unwrap()
    );
}

#[test]
fn test_variant_label_round_trip() {
    assert_eq!(Variant::parse("d12"), Ok(Variant::one_pass(12)));
    assert_eq!(Variant::reference(), Variant::one_pass(15));
    assert_eq!(Variant::reference().label(), "d15");
    for depth in [10, 15, 22] {
        let variant = Variant::one_pass(depth);
        assert_eq!(Variant::parse(&variant.label()), Ok(variant));
    }
    for label in ["x", "d", ""] {
        assert!(Variant::parse(label).is_err(), "{label:?}");
    }
}

#[test]
fn test_panicking_engine_is_an_error() {
    let book = Arc::new(Book::load());
    // As test_failing_engine_stops_without_hanging, but the first engine panics in its second
    // search: the pool must drop it and return an error, not hang.
    let death = Arc::new(AtomicBool::new(false));
    let engines: Vec<Box<dyn Engine + Send>> = vec![
        Box::new(Lagged::new(scripted_with(cp)).panicking_at(2, &death)),
        Box::new(Lagged::new(scripted_with(cp)).waiting_for(&death)),
        Box::new(Lagged::new(scripted_with(cp)).waiting_for(&death)),
    ];
    let pool = Pool::new(engines).unwrap();

    let (result, pool) = game_on(OPERA, &book, pool, |_| {});
    assert!(result.is_err());
    assert_eq!(pool.len(), 2);

    // the two healthy engines analyse another game, as a pool that never failed
    let (result, pool) = game_on(SCHOLAR, &book, pool, |_| {});
    assert_eq!(pool.len(), 2);
    let expected = analyze(SCHOLAR, &mut scripted_with(cp));
    assert_eq!(
        serde_json::to_value(result.unwrap()).unwrap(),
        serde_json::to_value(&expected).unwrap()
    );
}

#[test]
fn test_pool_without_engines_is_an_error() {
    let (first, len, second) = within(|| {
        let book = Book::load();
        let game = read_game(OPERA, &book).unwrap();
        let ucis = game_ucis(&game);
        let requests = requests(&game, &ucis, 15);
        let death = Arc::new(AtomicBool::new(false));
        let engine = Lagged::new(scripted_with(cp)).dying_at(1, &death);
        let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
        let first = pool.search_all(&requests, &mut |_, _, _| {});
        let len = pool.len();
        let second = pool.search_all(&requests, &mut |_, _, _| {});
        (first, len, second)
    });
    assert_eq!(first, Err("engine died at search 1".to_string()));
    assert_eq!(len, 0);
    assert!(second.is_err());
}
