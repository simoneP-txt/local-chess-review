//! Pool and live::analyze_game on fake engines that answer after a different delay per position.
mod common;

use review_core::model::Model;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Mutex, mpsc};
use std::thread;
use std::time::Duration;

use common::{Lagged, analyze, remove_db, scripted_with, temp_db};
use review_core::ByColor;
use review_core::analysis::{
    Analysis, Carry, MoveAnalysis, analyze_pgn, classify, classify_ply, game_ucis, requests,
};
use review_core::cache::Cache;
use review_core::engine::{Engine, EngineRequest, Line, Score};
use review_core::game::{Game, read_game};
use review_core::live::{Event, Explored, Variant, analyze_game, explore, in_doubt};
use review_core::openings::Book;
use review_core::pool::{CANCELLED, Pool};
use review_core::replay::ReplayEngine;
use review_core::scoring::{WP_K, classification_k, cp_to_wp};
use serde_json::Value;
use shakmaty::{Chess, Color, Position};

/// The Opera Game (Morphy, Paris 1858), public domain: 33 plies, ending in mate.
const OPERA: &str = "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 \
7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 \
14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0\n";

/// The scholar's mate: another game, 7 plies.
const SCHOLAR: &str = "1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0\n";

/// A hung pool must fail a test, not stall it. It is a hang detector, not a speed bound: the
/// tests of this binary run in parallel on few cores.
const LIMIT: Duration = Duration::from_secs(30);

/// The same answer from every engine for a position, so the engine count cannot matter. The first
/// three plies are quiet: their drops are 0.150, 0.075 and 0.150, none near a threshold, and no
/// Miss, since each two neighbouring drops include one under 0.10. One value cannot do it: White's
/// WP slope is 0.82 times Black's at the test ratings, so with 41 cp everywhere White's drop is
/// 0.062, near 0.05. The other positions of moves 1 to 4 are at 41 cp; from move 5 the
/// scores swing.
fn cp(board: &Chess) -> i32 {
    if board.fullmoves().get() < QUIET_MOVES {
        let high = matches!(
            (board.fullmoves().get(), board.turn()),
            (1, Color::White) | (2, Color::Black)
        );
        return if high { 161 } else { 41 };
    }
    (board.fullmoves().get() as i32 * 53 + board.legal_moves().len() as i32 * 29) % 500 - 250
}

const QUIET_MOVES: u32 = 5;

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
        .expect("the work panicked or took longer than LIMIT")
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
            &Model::default(),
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
                &Model::default(),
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
            &Model::default(),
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
    assert_eq!(Variant::default_for_app().label(), "d15");
    for depth in [10, 15, 22] {
        let variant = Variant::one_pass(depth);
        assert_eq!(Variant::parse(&variant.label()), Ok(variant));
    }
    for label in ["x", "d", ""] {
        assert!(Variant::parse(label).is_err(), "{label:?}");
    }
}

#[test]
fn test_two_pass_variant_label_round_trip() {
    let variant = Variant::two_pass(12, 15, 0.02);
    assert_eq!(variant.label(), "d12-15-m0.02");
    assert_eq!(Variant::parse("d12-15-m0.02"), Ok(variant));
    for (first, second, margin) in [(1, 2, 0.0), (10, 22, 0.5), (12, 15, 1.0), (8, 9, 0.125)] {
        let variant = Variant::two_pass(first, second, margin);
        assert_eq!(Variant::parse(&variant.label()), Ok(variant), "{margin}");
    }
    assert_eq!(Variant::two_pass(12, 15, 1.0).label(), "d12-15-m1");
    // only a label that `label` gives back is read
    for label in [
        "d0",
        "d015",
        "d+15",
        "d12-15",
        "d15-12-m0.02",
        "d12-12-m0.02",
        "d12-15-m0.020",
        "d12-15-mNaN",
        "d12-15-minf",
        "d12-15-m-0.01",
        "d12-15-m+0.02",
        "d12-15-m",
        "d0-15-m0.02",
        "d12-15-m0.02-1",
        "x",
        "",
    ] {
        let error = Variant::parse(label).unwrap_err();
        assert!(error.contains(&format!("{label:?}")), "{label:?}: {error}");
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

/// An engine that counts its searches.
struct Counting<E: Engine>(E, Arc<AtomicUsize>);

impl<E: Engine> Engine for Counting<E> {
    fn analyse(&mut self, request: &EngineRequest) -> Result<Vec<Line>, String> {
        self.1.fetch_add(1, Ordering::SeqCst);
        self.0.analyse(request)
    }
}

/// OPERA on a pool of one counting engine, with the cache at `path` if given; gives the analysis
/// as JSON, the number of Answer events and of CacheOff events.
fn opera_cached(
    path: Option<&std::path::Path>,
    searches: &Arc<AtomicUsize>,
) -> (Value, usize, usize) {
    let book = Book::load();
    let engine = Counting(scripted_with(cp), Arc::clone(searches));
    let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
    if let Some(path) = path {
        let cache = Cache::open(path, None).unwrap();
        pool.set_cache(Some((cache, "fake".to_string())));
    }
    let (mut answers, mut off) = (0, 0);
    let analysis = analyze_game(
        OPERA,
        None,
        None,
        &book,
        &mut pool,
        &Variant::one_pass(15),
        &Model::default(),
        Some("game-1"),
        &mut |event| match event {
            Event::Answer { .. } => answers += 1,
            Event::CacheOff(_) => off += 1,
            Event::Ply(_) => {}
        },
    )
    .unwrap();
    (serde_json::to_value(&analysis).unwrap(), answers, off)
}

#[test]
fn test_full_cache_gives_the_same_analysis_without_searches() {
    let path = temp_db("full-cache");
    let searches = Arc::new(AtomicUsize::new(0));
    let plain = serde_json::to_value(analyze(OPERA, &mut scripted_with(cp))).unwrap();

    let (first, answers, _) = opera_cached(Some(&path), &searches);
    assert_eq!(searches.load(Ordering::SeqCst), 34);
    assert_eq!(answers, 34);
    assert_eq!(first, plain);

    // the same game on a full cache: every answer comes from it, no engine is asked
    let (second, answers, off) = opera_cached(Some(&path), &searches);
    assert_eq!(
        searches.load(Ordering::SeqCst),
        34,
        "the engine was asked again"
    );
    assert_eq!((answers, off), (34, 0));
    assert_eq!(second, plain);

    let mut cache = Cache::open(&path, None).unwrap();
    let keys = cache.game_positions("game-1", "d15").unwrap().unwrap();
    assert_eq!(keys.len(), 34);
    assert!(keys.iter().all(|k| cache.get(k).unwrap().is_some()));
    drop(cache);
    remove_db(&path);
}

#[test]
fn test_broken_cache_falls_back_to_searches() {
    let searches = Arc::new(AtomicUsize::new(0));
    let (plain, _, _) = opera_cached(None, &searches);

    // not a database: open fails, the file stays as it is, the analysis runs without a cache
    let path = temp_db("broken-file");
    let garbage: Vec<u8> = (0..3000u32).map(|i| (i * 31 + 7) as u8).collect();
    std::fs::write(&path, &garbage).unwrap();
    assert!(Cache::open(&path, None).is_err());
    assert_eq!(std::fs::read(&path).unwrap(), garbage);
    remove_db(&path);

    // a cache that fails while the game runs: another connection holds the write lock, so the
    // first put fails (after the 5 s busy timeout) and the cache goes off, once
    let path = temp_db("locked");
    let cache = Cache::open(&path, None).unwrap();
    let other = rusqlite::Connection::open(&path).unwrap();
    other.execute_batch("BEGIN IMMEDIATE").unwrap();
    let book = Book::load();
    let mut pool = lagged_pool(2);
    pool.set_cache(Some((cache, "fake".to_string())));
    let mut off = Vec::new();
    let analysis = analyze_game(
        OPERA,
        None,
        None,
        &book,
        &mut pool,
        &Variant::one_pass(15),
        &Model::default(),
        Some("game-1"),
        &mut |event| {
            if let Event::CacheOff(message) = event {
                off.push(message);
            }
        },
    )
    .unwrap();
    assert_eq!(off.len(), 1, "{off:?}");
    assert_eq!(serde_json::to_value(&analysis).unwrap(), plain);
    assert_eq!(pool.cache_keys(&[]), None);
    assert_eq!(pool.take_cache_error(), None);
    drop(other);
    drop(pool);
    remove_db(&path);
}

const FIRST: u32 = 12;
const SECOND: u32 = 15;
const MARGIN: f64 = 0.02;

fn two_pass() -> Variant {
    Variant::two_pass(FIRST, SECOND, MARGIN)
}

/// A different answer at the second depth: the same position, a few cp apart.
fn cp_deep(board: &Chess) -> i32 {
    if board.fullmoves().get() < QUIET_MOVES {
        return cp(board);
    }
    cp(board) + (board.fullmoves().get() as i32 * 17 + board.legal_moves().len() as i32 * 13) % 41
        - 20
}

/// Answers like `shallow` at the first depth and like `deep` at the second, and logs every
/// request as (moves played, depth).
struct ByDepth {
    shallow: Box<dyn Engine + Send>,
    deep: Box<dyn Engine + Send>,
    asked: Arc<Mutex<Vec<(usize, u32)>>>,
}

impl Engine for ByDepth {
    fn analyse(&mut self, request: &EngineRequest) -> Result<Vec<Line>, String> {
        self.asked
            .lock()
            .unwrap()
            .push((request.moves.len(), request.depth));
        if request.depth == SECOND {
            self.deep.analyse(request)
        } else {
            self.shallow.analyse(request)
        }
    }
}

fn by_depth_with(
    shallow: Box<dyn Engine + Send>,
    deep: Box<dyn Engine + Send>,
    asked: &Arc<Mutex<Vec<(usize, u32)>>>,
) -> ByDepth {
    ByDepth {
        shallow,
        deep,
        asked: Arc::clone(asked),
    }
}

fn by_depth(asked: &Arc<Mutex<Vec<(usize, u32)>>>) -> ByDepth {
    by_depth_with(
        Box::new(scripted_with(cp)),
        Box::new(scripted_with(cp_deep)),
        asked,
    )
}

/// What OPERA gives at each pass, worked out from the public pieces.
struct Passes {
    game: Game,
    shallow: Vec<Vec<Line>>,
    deep: Vec<Vec<Line>>,
    /// Per ply: in doubt after the first pass.
    doubt: Vec<bool>,
    /// The positions the second pass searches: i and i + 1 of every ply i in doubt.
    wanted: Vec<usize>,
}

fn passes(margin: f64) -> Passes {
    let game = read_game(OPERA, &Book::load()).unwrap();
    let ucis = game_ucis(&game);
    let answers = |depth, cp_for: fn(&Chess) -> i32| -> Vec<Vec<Line>> {
        let mut engine = scripted_with(cp_for);
        let all = requests(&game, &ucis, depth);
        all.iter().map(|r| engine.analyse(r).unwrap()).collect()
    };
    let (shallow, deep) = (answers(FIRST, cp), answers(SECOND, cp_deep));
    let mut carry = Carry::default();
    let mut doubt = Vec::new();
    for i in 0..game.plies.len() {
        let (analysis, next) = classify_ply(
            &game,
            i,
            &shallow[i],
            &shallow[i + 1],
            carry,
            real_elo(),
            &Model::default(),
        )
        .unwrap();
        carry = next;
        let mover = game.plies[i].before.turn();
        let k = classification_k(&Model::default(), real_elo(), mover);
        doubt.push(in_doubt(
            &shallow[i],
            &analysis,
            margin,
            k,
            &Model::default(),
        ));
    }
    let n = doubt.len();
    let wanted = (0..=n)
        .filter(|&p| (p > 0 && doubt[p - 1]) || (p < n && doubt[p]))
        .collect();
    Passes {
        game,
        shallow,
        deep,
        doubt,
        wanted,
    }
}

impl Passes {
    /// The deepest answer of every position.
    fn mixed(&self) -> Vec<Vec<Line>> {
        (0..self.shallow.len())
            .map(|p| match self.wanted.contains(&p) {
                true => self.deep[p].clone(),
                false => self.shallow[p].clone(),
            })
            .collect()
    }

    fn analysis(&self, evals: &[Vec<Line>]) -> Analysis {
        classify(&self.game, evals, real_elo(), &Model::default()).unwrap()
    }
}

fn real_elo() -> ByColor<Option<i64>> {
    ByColor {
        white: Some(1200),
        black: Some(1500),
    }
}

fn json(analysis: &Analysis) -> Value {
    serde_json::to_value(analysis).unwrap()
}

/// OPERA, two passes, on `pool`.
fn opera_two_pass(
    pool: &mut Pool,
    variant: &Variant,
    on_event: &mut dyn FnMut(Event),
) -> Result<Analysis, String> {
    analyze_game(
        OPERA,
        Some(1200),
        Some(1500),
        &Book::load(),
        pool,
        variant,
        &Model::default(),
        None,
        on_event,
    )
}

/// A MoveAnalysis of the scholar's mate, with the three values the rule reads.
fn ply_with(wp_drop: f64, classification: &'static str, is_best: bool) -> MoveAnalysis {
    let mut ply = analyze(SCHOLAR, &mut scripted_with(cp)).moves.remove(0);
    (ply.wp_drop, ply.classification, ply.is_best) = (wp_drop, classification, is_best);
    ply
}

fn lines(cps: &[i32]) -> Vec<Line> {
    cps.iter()
        .map(|&cp| Line {
            score: Score::Cp(cp),
            pv: vec!["e2e4".to_string()],
        })
        .collect()
}

#[test]
fn test_plies_in_doubt() {
    // a WP of about 0.80 and 0.69, and 0.80 and 0.79, for the side to move
    let (wp80, wp69, wp79) = (377, 217, 360);
    assert!(
        (cp_to_wp(wp80, WP_K) - 0.80).abs() < 0.001 && (cp_to_wp(wp69, WP_K) - 0.69).abs() < 0.001
    );
    assert!((cp_to_wp(wp79, WP_K) - 0.79).abs() < 0.001);
    let one = lines(&[wp80]);
    let two = lines(&[wp80, wp69]);
    // 0.01 apart: under brilliant_2nd_gap (0.03) minus the margin (0.01)
    let narrow = lines(&[wp80, wp79]);
    let cases = [
        // near a threshold, whatever the class
        (0.01, 0.049, "inaccuracy", false, &one, true),
        (0.01, 0.031, "good", false, &one, false),
        (0.02, 0.031, "good", false, &one, true),
        (0.02, 0.075, "inaccuracy", false, &one, false),
        // the borders of the rule: |drop - t| <= margin
        (0.01, 0.06, "inaccuracy", false, &one, true),
        (0.01, 0.0, "best", true, &one, false),
        (0.01, 0.21, "blunder", false, &one, true),
        (0.01, 0.9, "blunder", false, &one, false),
        // the best move with a second line at least brilliant_2nd_gap - margin below it
        (0.01, 0.0, "best", true, &two, true),
        (0.01, 0.0, "best", true, &narrow, false),
        (0.01, 0.0, "best", false, &two, false),
        // the special classes
        (0.01, 0.0, "great", false, &one, true),
        (0.01, 0.0, "brilliant", true, &one, true),
        (0.01, 0.0, "miss", false, &one, true),
    ];
    for (margin, wp_drop, class, is_best, before, want) in cases {
        let ply = ply_with(wp_drop, class, is_best);
        assert_eq!(
            in_doubt(before, &ply, margin, WP_K, &Model::default()),
            want,
            "margin {margin}, drop {wp_drop}, {class}, best {is_best}, {} lines",
            before.len()
        );
    }
    // the best move 0.011 ahead of line 2 with WP_K, 0.022 with a slope twice as steep: only the
    // steeper curve puts it in doubt (threshold 0.03 - 0.01)
    let gap = lines(&[0, -12]);
    let best = ply_with(0.0, "best", true);
    assert!(!in_doubt(&gap, &best, 0.01, WP_K, &Model::default()));
    assert!(in_doubt(&gap, &best, 0.01, 2.0 * WP_K, &Model::default()));
}

#[test]
fn test_two_pass_is_the_same_with_one_and_four_engines() {
    let (one, four, mixed) = within(|| {
        let run = |n: usize| {
            let asked = Arc::new(Mutex::new(Vec::new()));
            let engines = (0..n)
                .map(|_| Box::new(Lagged::new(by_depth(&asked))) as Box<dyn Engine + Send>)
                .collect();
            let mut pool = Pool::new(engines).unwrap();
            json(&opera_two_pass(&mut pool, &two_pass(), &mut |_| {}).unwrap())
        };
        let passes = passes(MARGIN);
        (run(1), run(4), json(&passes.analysis(&passes.mixed())))
    });
    assert_eq!(one, mixed);
    assert_eq!(four, mixed);
}

#[test]
fn test_two_pass_uses_the_deepest_answer() {
    let passes = passes(MARGIN);
    let n = passes.doubt.len();
    let expected = passes.analysis(&passes.mixed());
    let shallow_only = passes.analysis(&passes.shallow);
    // a game that tests something: plies in doubt and not, and a class the second pass changes
    assert!(passes.doubt.iter().any(|&d| d) && passes.doubt.iter().any(|&d| !d));
    let changed = |a: &Analysis, b: &Analysis| {
        a.moves
            .iter()
            .zip(&b.moves)
            .any(|(x, y)| x.classification != y.classification)
    };
    assert!(changed(&expected, &shallow_only), "no class changes");

    let asked = Arc::new(Mutex::new(Vec::new()));
    let mut pool = Pool::new(vec![Box::new(by_depth(&asked))]).unwrap();
    let analysis = opera_two_pass(&mut pool, &two_pass(), &mut |_| {}).unwrap();
    assert_eq!(json(&analysis), json(&expected));

    let asked = asked.lock().unwrap();
    let at = |depth| -> Vec<usize> {
        asked
            .iter()
            .filter(|(_, d)| *d == depth)
            .map(|(p, _)| *p)
            .collect()
    };
    assert_eq!(at(FIRST), (0..=n).collect::<Vec<_>>());
    assert_eq!(at(SECOND), passes.wanted, "the second pass asks for these");
    assert_eq!(asked.len(), n + 1 + passes.wanted.len());
}

#[test]
fn test_two_pass_plies_come_out_final() {
    let passes = passes(MARGIN);
    let first_doubt = passes.doubt.iter().position(|&d| d).unwrap();
    assert!(
        first_doubt >= 3,
        "too early to tell the order {:?}",
        passes.doubt
    );
    let expected = json(&passes.analysis(&passes.mixed()));

    let asked = Arc::new(Mutex::new(Vec::new()));
    let mut pool = Pool::new(vec![Box::new(by_depth(&asked))]).unwrap();
    // an Answer is Err((depth, done, total)), a Ply is Ok(its JSON)
    let mut events: Vec<Result<Value, (u32, usize, usize)>> = Vec::new();
    let analysis = opera_two_pass(&mut pool, &two_pass(), &mut |event| match event {
        Event::Answer {
            request,
            done,
            total,
            ..
        } => events.push(Err((request.depth, done, total))),
        Event::Ply(ply) => events.push(Ok(serde_json::to_value(ply).unwrap())),
        Event::CacheOff(message) => panic!("the cache is off: {message}"),
    })
    .unwrap();
    assert_eq!(json(&analysis), expected);

    // every ply once, in game order, as the final analysis has it
    let plies: Vec<&Value> = events.iter().filter_map(|e| e.as_ref().ok()).collect();
    assert_eq!(plies.len(), analysis.moves.len());
    for (ply, last) in plies.iter().zip(expected["moves"].as_array().unwrap()) {
        assert_eq!(*ply, last);
    }

    // done and total: n + 1 through the first pass, then total grows by the second pass's searches
    let n = passes.doubt.len();
    let answers: Vec<(u32, usize, usize)> = events
        .iter()
        .filter_map(|e| e.as_ref().err().copied())
        .collect();
    let all = n + 1 + passes.wanted.len();
    let expected_counts: Vec<(u32, usize, usize)> = (0..all)
        .map(|k| match k <= n {
            true => (FIRST, k + 1, n + 1),
            false => (SECOND, k + 1, all),
        })
        .collect();
    assert_eq!(answers, expected_counts);

    // The plies out when each answer's turn is over: those before the next Answer, or the end.
    let mut out_after = Vec::new();
    for event in &events {
        match event {
            Err(_) => out_after.push(0),
            Ok(_) => *out_after.last_mut().unwrap() += 1,
        }
    }
    let mut out = 0;
    out_after.iter_mut().for_each(|c| {
        out += *c;
        *c = out;
    });
    // First pass: a ply goes out once the plies before and after it are known not to be in doubt,
    // so those before the one that comes before the first in doubt are out before the second pass.
    assert_eq!(out_after[n], first_doubt - 1);
    // and during it: after its k-th answer, ply i is classified once answers 0..=i+1 are in, and
    // position p is final once its answer is in and the doubt of the plies around it is known
    let doubt = &passes.doubt;
    let final_at = |p: usize, k: usize| {
        p <= k && (p == 0 || (p - 1 < k && !doubt[p - 1])) && (p == n || (p < k && !doubt[p]))
    };
    for k in 0..=n {
        let ready = (0..n)
            .take_while(|&i| final_at(i, k) && final_at(i + 1, k))
            .count();
        assert_eq!(out_after[k], ready, "after first pass answer {k}");
    }
    // Second pass: after the j-th answer, every ply whose two positions are final is out, and
    // no other: they do not all wait for the end.
    let wanted = &passes.wanted;
    for j in 0..wanted.len() {
        let settled = |p: usize| !wanted.contains(&p) || wanted[..=j].contains(&p);
        let ready = (0..n).take_while(|&k| settled(k) && settled(k + 1)).count();
        assert_eq!(out_after[n + 1 + j], ready, "after second pass answer {j}");
    }
}

#[test]
fn test_two_pass_with_no_ply_in_doubt_never_starts_the_second() {
    // 10 cp everywhere: every drop is 0, far from a threshold, and no ply is special
    let asked = Arc::new(Mutex::new(Vec::new()));
    let engine = by_depth_with(
        Box::new(scripted_with(|_| 10)),
        Box::new(scripted_with(|_| 10)),
        &asked,
    );
    let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
    let analysis = opera_two_pass(
        &mut pool,
        &Variant::two_pass(FIRST, SECOND, 0.0),
        &mut |_| {},
    )
    .unwrap();
    assert!(asked.lock().unwrap().iter().all(|(_, d)| *d == FIRST));
    let plain = analyze_pgn(
        OPERA,
        Some(1200),
        Some(1500),
        &mut scripted_with(|_| 10),
        &Book::load(),
        FIRST,
        &Model::default(),
    )
    .unwrap();
    assert_eq!(json(&analysis), json(&plain));
}

#[test]
fn test_two_pass_on_a_game_without_plies_searches_the_start_once() {
    let asked = Arc::new(Mutex::new(Vec::new()));
    let mut pool = Pool::new(vec![Box::new(by_depth(&asked))]).unwrap();
    let analysis = analyze_game(
        "*\n",
        None,
        None,
        &Book::load(),
        &mut pool,
        &two_pass(),
        &Model::default(),
        None,
        &mut |_| {},
    )
    .unwrap();
    assert!(analysis.moves.is_empty());
    assert_eq!(*asked.lock().unwrap(), vec![(0, FIRST)]);
}

#[test]
fn test_two_pass_with_every_ply_in_doubt_is_the_second_depth_alone() {
    // a margin of 1 reaches every threshold from every drop: all positions go to the second pass,
    // the first and the last ply included
    let passes = passes(1.0);
    assert!(passes.doubt.iter().all(|&d| d));
    let asked = Arc::new(Mutex::new(Vec::new()));
    let mut pool = Pool::new(vec![Box::new(by_depth(&asked))]).unwrap();
    let mut plies = 0;
    let analysis = opera_two_pass(
        &mut pool,
        &Variant::two_pass(FIRST, SECOND, 1.0),
        &mut |e| plies += usize::from(matches!(e, Event::Ply(_))),
    )
    .unwrap();
    let n = analysis.moves.len();
    assert_eq!(plies, n);
    assert_eq!(json(&analysis), json(&passes.analysis(&passes.deep)));
    let second: Vec<usize> = asked
        .lock()
        .unwrap()
        .iter()
        .filter(|(_, d)| *d == SECOND)
        .map(|(p, _)| *p)
        .collect();
    assert_eq!(second, (0..=n).collect::<Vec<_>>());
}

#[test]
fn test_two_pass_errors_stop_before_the_next_pass() {
    // an engine that dies in the first pass: no second pass
    let (asked, death) = (
        Arc::new(Mutex::new(Vec::new())),
        Arc::new(AtomicBool::new(false)),
    );
    let dying = Lagged::new(scripted_with(cp)).dying_at(4, &death);
    let mut pool = Pool::new(vec![Box::new(by_depth_with(
        Box::new(dying),
        Box::new(scripted_with(cp_deep)),
        &asked,
    ))])
    .unwrap();
    let result = opera_two_pass(&mut pool, &two_pass(), &mut |_| {});
    assert_eq!(result.err(), Some("engine died at search 4".to_string()));
    assert!(asked.lock().unwrap().iter().all(|(_, d)| *d == FIRST));

    // an engine that dies in the second pass: an error, and no ply that the second pass settles
    let (asked, death) = (
        Arc::new(Mutex::new(Vec::new())),
        Arc::new(AtomicBool::new(false)),
    );
    let dying = Lagged::new(scripted_with(cp_deep)).dying_at(1, &death);
    let mut pool = Pool::new(vec![Box::new(by_depth_with(
        Box::new(scripted_with(cp)),
        Box::new(dying),
        &asked,
    ))])
    .unwrap();
    let passes = passes(MARGIN);
    let mut plies = 0;
    let result = opera_two_pass(&mut pool, &two_pass(), &mut |e| {
        plies += usize::from(matches!(e, Event::Ply(_)))
    });
    assert_eq!(result.err(), Some("engine died at search 1".to_string()));
    let first_doubt = passes.doubt.iter().position(|&d| d).unwrap();
    assert_eq!(plies, first_doubt.saturating_sub(1));

    // a first pass the classification cannot read: an error, no second pass
    let asked = Arc::new(Mutex::new(Vec::new()));
    let fen = passes.game.plies[5].fen_after.clone();
    let hole = scripted_with(cp).with_answer(&fen, vec![]);
    let mut pool = Pool::new(vec![Box::new(by_depth_with(
        Box::new(hole),
        Box::new(scripted_with(cp_deep)),
        &asked,
    ))])
    .unwrap();
    let result = opera_two_pass(&mut pool, &two_pass(), &mut |_| {});
    assert!(
        result
            .unwrap_err()
            .starts_with("no lines in the engine answer")
    );
    assert!(asked.lock().unwrap().iter().all(|(_, d)| *d == FIRST));
}

#[test]
fn test_two_pass_cache_keeps_both_passes() {
    let path = temp_db("two-pass-cache");
    let passes = passes(MARGIN);
    let expected = json(&passes.analysis(&passes.mixed()));
    let total = passes.shallow.len() + passes.wanted.len();
    let run = |searches: &Arc<AtomicUsize>| {
        let engine = Counting(
            ByDepth {
                shallow: Box::new(scripted_with(cp)),
                deep: Box::new(scripted_with(cp_deep)),
                asked: Arc::default(),
            },
            Arc::clone(searches),
        );
        let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
        pool.set_cache(Some((
            Cache::open(&path, None).unwrap(),
            "fake".to_string(),
        )));
        let analysis = analyze_game(
            OPERA,
            Some(1200),
            Some(1500),
            &Book::load(),
            &mut pool,
            &two_pass(),
            &Model::default(),
            Some("game-2"),
            &mut |_| {},
        )
        .unwrap();
        json(&analysis)
    };
    let searches = Arc::new(AtomicUsize::new(0));
    assert_eq!(run(&searches), expected);
    assert_eq!(searches.load(Ordering::SeqCst), total);
    // the same game again: both passes come from the cache
    assert_eq!(run(&searches), expected);
    assert_eq!(
        searches.load(Ordering::SeqCst),
        total,
        "the engine was asked again"
    );

    let mut cache = Cache::open(&path, None).unwrap();
    let keys = cache
        .game_positions("game-2", "d12-15-m0.02")
        .unwrap()
        .unwrap();
    assert_eq!(keys.len(), total);
    assert!(keys.iter().all(|k| cache.get(k).unwrap().is_some()));
    drop(cache);
    remove_db(&path);
}

#[test]
fn test_pool_without_engines_answers_from_a_full_cache() {
    let path = temp_db("no-engine-full-cache");
    let (first, len, cached, uncached) = within({
        let path = path.clone();
        move || {
            let book = Book::load();
            let game = read_game(OPERA, &book).unwrap();
            let ucis = game_ucis(&game);
            let (deep, other) = (requests(&game, &ucis, 15), requests(&game, &ucis, 16));
            let mut filler = Pool::new(vec![Box::new(scripted_with(cp))]).unwrap();
            filler.set_cache(Some((
                Cache::open(&path, None).unwrap(),
                "fake".to_string(),
            )));
            let expected = filler.search_all(&deep, &mut |_, _, _| {}).unwrap();
            drop(filler);

            // an engine that dies on its first search leaves the pool empty, the cache stays
            let death = Arc::new(AtomicBool::new(false));
            let dying = Lagged::new(scripted_with(cp)).dying_at(1, &death);
            let mut pool = Pool::new(vec![Box::new(dying)]).unwrap();
            pool.set_cache(Some((
                Cache::open(&path, None).unwrap(),
                "fake".to_string(),
            )));
            let first = pool.search_all(&other, &mut |_, _, _| {});
            let len = pool.len();
            let mut answered = 0;
            let cached = pool.search_all(&deep, &mut |_, _, _| answered += 1);
            let uncached = pool.search_all(&other, &mut |_, _, _| {});
            (first, len, (cached == Ok(expected), answered), uncached)
        }
    });
    assert_eq!(first, Err("engine died at search 1".to_string()));
    assert_eq!(len, 0);
    assert_eq!(cached, (true, 34));
    assert_eq!(uncached, Err("no engine left in the pool".to_string()));
    remove_db(&path);
}

/// Says yes from the n-th search on: the pool asks once before it hands out each one.
fn cancel_after(n: usize) -> Option<Box<dyn Fn() -> bool + Send>> {
    let asked = AtomicUsize::new(0);
    Some(Box::new(move || asked.fetch_add(1, Ordering::SeqCst) >= n))
}

/// Four counting engines with the cache at `path`.
fn cached_pool(path: &std::path::Path, searches: &Arc<AtomicUsize>) -> Pool {
    let engines = (0..4)
        .map(|_| {
            let engine = Lagged::new(scripted_with(cp));
            Box::new(Counting(engine, Arc::clone(searches))) as Box<dyn Engine + Send>
        })
        .collect();
    let mut pool = Pool::new(engines).unwrap();
    pool.set_cache(Some((Cache::open(path, None).unwrap(), "fake".to_string())));
    pool
}

/// OPERA at `depth` on `pool`, recorded as "game-1"; `answered` gets the position of each answer.
fn opera_recorded(
    pool: &mut Pool,
    depth: u32,
    answered: &mut Vec<usize>,
) -> Result<Analysis, String> {
    analyze_game(
        OPERA,
        None,
        None,
        &Book::load(),
        pool,
        &Variant::one_pass(depth),
        &Model::default(),
        Some("game-1"),
        &mut |event| {
            if let Event::Answer { request, .. } = event {
                answered.push(request.moves.len());
            }
        },
    )
}

#[test]
fn test_cancel_hands_out_nothing_more() {
    let path = temp_db("cancel");
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = cached_pool(&path, &searches);
    let game = read_game(OPERA, &Book::load()).unwrap();
    let ucis = game_ucis(&game);
    let requests = requests(&game, &ucis, 15);
    let keys = pool.cache_keys(&requests).unwrap();

    pool.set_cancel(cancel_after(6));
    let mut done = 0;
    let result = pool.search_all(&requests, &mut |_, _, _| done += 1);
    assert_eq!(result, Err(CANCELLED.to_string()));
    // the searches in flight end, are reported and are in the cache; no other one starts
    assert_eq!((searches.load(Ordering::SeqCst), done), (6, 6));
    assert_eq!(pool.len(), 4);
    let mut cache = Cache::open(&path, None).unwrap();
    for (i, key) in keys.iter().enumerate() {
        assert_eq!(cache.get(key).unwrap().is_some(), i < 6, "position {i}");
    }
    drop(cache);

    // the pool is usable right away
    pool.set_cancel(None);
    let answers = pool.search_all(&requests, &mut |_, _, _| {}).unwrap();
    assert_eq!(answers.len(), 34);
    assert_eq!(searches.load(Ordering::SeqCst), 34);
    drop(pool);
    remove_db(&path);
}

#[test]
fn test_a_cancelled_game_resumes_from_the_cache() {
    let path = temp_db("resume");
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = cached_pool(&path, &searches);
    pool.set_cancel(cancel_after(10));
    let result = opera_recorded(&mut pool, 15, &mut Vec::new());
    assert_eq!(result.err(), Some(CANCELLED.to_string()));

    pool.set_cancel(None);
    let mut answered = Vec::new();
    let analysis = opera_recorded(&mut pool, 15, &mut answered).unwrap();
    assert_eq!(answered.len(), 34);
    assert_eq!(answered[..10], (0..10).collect::<Vec<_>>());
    assert_eq!(searches.load(Ordering::SeqCst), 34);
    assert_eq!(
        json(&analysis),
        json(&analyze(OPERA, &mut scripted_with(cp)))
    );
    drop(pool);
    remove_db(&path);
}

#[test]
fn test_a_cancelled_deeper_analysis_keeps_the_old_one() {
    let path = temp_db("cancel-deeper");
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = cached_pool(&path, &searches);
    let first = opera_recorded(&mut pool, 15, &mut Vec::new()).unwrap();
    pool.set_cancel(cancel_after(3));
    let result = opera_recorded(&mut pool, 18, &mut Vec::new());
    assert_eq!(result.err(), Some(CANCELLED.to_string()));
    drop(pool);

    let cache = Cache::open(&path, None).unwrap();
    let analyzed = cache.analyzed("fake", &["game-1".to_string()]).unwrap();
    assert_eq!(analyzed["game-1"], [15]);
    let mut pool = Pool::cache_only(cache, "fake".to_string());
    let reopened = opera_recorded(&mut pool, 15, &mut Vec::new()).unwrap();
    assert_eq!(json(&reopened), json(&first));
    drop(pool);
    remove_db(&path);
}

#[test]
fn test_cache_only_pool() {
    let path = temp_db("cache-only");
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = cached_pool(&path, &searches);
    let first = opera_recorded(&mut pool, 15, &mut Vec::new()).unwrap();
    let game = read_game(OPERA, &Book::load()).unwrap();
    let ucis = game_ucis(&game);
    let keys = pool.cache_keys(&requests(&game, &ucis, 15)).unwrap();
    drop(pool);

    let open = || Pool::cache_only(Cache::open(&path, None).unwrap(), "fake".to_string());
    let mut pool = open();
    assert_eq!(pool.len(), 0);
    let reopened = opera_recorded(&mut pool, 15, &mut Vec::new()).unwrap();
    assert_eq!(json(&reopened), json(&first));
    drop(pool);

    // one position missing: an error, not a search and not a partial review
    let conn = rusqlite::Connection::open(&path).unwrap();
    let gone = conn
        .execute("DELETE FROM positions WHERE key = ?1", [&keys[5]])
        .unwrap();
    assert_eq!(gone, 1);
    drop(conn);
    let mut pool = open();
    assert!(opera_recorded(&mut pool, 15, &mut Vec::new()).is_err());
    drop(pool);
    remove_db(&path);
}

#[test]
fn test_a_read_for_the_list_does_not_count_as_a_use() {
    const QUEEN: &str = "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 *";
    // how the first game is read, and the game still whole once the limit has dropped a position
    for (listing, whole) in [(true, "queen"), (false, "scholar")] {
        let path = temp_db(&format!("listing-{listing}"));
        let game = |mut pool: Pool, pgn: &str, name: Option<&str>| {
            analyze_game(
                pgn,
                None,
                None,
                &Book::load(),
                &mut pool,
                &Variant::one_pass(15),
                &Model::default(),
                name,
                &mut |_| {},
            )
            .unwrap();
            assert_eq!(pool.take_cache_error(), None);
        };
        let open = || Cache::open(&path, None).unwrap();
        for (pgn, name) in [(SCHOLAR, "scholar"), (QUEEN, "queen")] {
            let mut pool = Pool::new(vec![Box::new(scripted_with(cp))]).unwrap();
            pool.set_cache(Some((open(), "fake".to_string())));
            game(pool, pgn, Some(name));
        }
        let pool = Pool::cache_only(open(), "fake".to_string());
        let pool = if listing { pool.keep_order() } else { pool };
        game(pool, SCHOLAR, None);

        // a page per position, so that one more over the limit drops only the oldest ones
        let big = format!("[\"{}\"]", "x".repeat(3000));
        let conn = rusqlite::Connection::open(&path).unwrap();
        conn.execute("UPDATE positions SET infos = ?1", [&big])
            .unwrap();
        drop(conn);
        let limit = open().used_bytes().unwrap();
        let mut cache = Cache::open(&path, Some(limit)).unwrap();
        let info = serde_json::from_str::<Vec<Value>>(&big).unwrap();
        cache.put("one more", &[], &info).unwrap();

        let games = ["scholar".to_string(), "queen".to_string()];
        let analyzed = cache.analyzed("fake", &games).unwrap();
        assert_eq!(analyzed.keys().collect::<Vec<_>>(), [whole], "{listing}");
        drop(cache);
        remove_db(&path);
    }
}

fn moves(text: &str) -> Vec<String> {
    text.split_whitespace().map(String::from).collect()
}

fn explored(
    pool: &mut Pool,
    start_fen: &str,
    played: &[String],
    elo: ByColor<Option<i64>>,
) -> Result<Explored, String> {
    let book = Book::load();
    explore(start_fen, played, elo, &book, pool, 15, &Model::default())
}

/// The review of `pgn` on `engine()`, then each prefix of its moves explored: the move must come
/// out as in the review, apart from the clock. Gives the classes seen.
fn compare_with_review(pgn: &str, engine: &dyn Fn() -> Box<dyn Engine + Send>) -> Vec<String> {
    let book = Book::load();
    let mut pool = Pool::new(vec![engine()]).unwrap();
    let review = analyze_game(
        pgn,
        None,
        None,
        &book,
        &mut pool,
        &Variant::one_pass(15),
        &Model::default(),
        None,
        &mut |_| {},
    )
    .unwrap();
    let ucis = game_ucis(&read_game(pgn, &book).unwrap());
    let mut pool = Pool::new(vec![engine()]).unwrap();
    let mut classes = Vec::new();
    for (i, expected) in review.moves.iter().enumerate() {
        let found = explore(
            &review.start_fen,
            &ucis[..=i],
            review.real_elo,
            &book,
            &mut pool,
            15,
            &Model::default(),
        )
        .unwrap();
        assert_eq!(found.eval_white_cp, expected.eval_white_cp, "ply {}", i + 1);
        let mut expected = serde_json::to_value(expected).unwrap();
        expected["clock_after"] = Value::Null;
        let played = found.played.unwrap();
        assert_eq!(
            serde_json::to_value(&played).unwrap(),
            expected,
            "ply {}",
            i + 1
        );
        classes.push(played.classification.to_string());
    }
    classes
}

#[test]
fn test_explored_moves_have_the_classes_of_the_review() {
    let recorded = || -> Box<dyn Engine + Send> {
        let (engine, depth) =
            ReplayEngine::from_json(include_str!("data/mini.engine.json")).unwrap();
        assert_eq!(depth, 15);
        Box::new(engine)
    };
    let mini = compare_with_review(include_str!("data/mini.pgn"), &recorded);
    assert_eq!(mini.len(), 23);
    // the swinging scores reach the classes that read the move before: Miss above all
    let opera = compare_with_review(OPERA, &|| Box::new(scripted_with(cp)));
    for class in ["miss", "book"] {
        assert!(
            mini.iter().chain(&opera).any(|c| c == class),
            "no {class}: {mini:?} {opera:?}"
        );
    }
}

#[test]
fn test_an_explored_move_costs_one_search() {
    let path = temp_db("explore");
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = cached_pool(&path, &searches);
    opera_recorded(&mut pool, 15, &mut Vec::new()).unwrap();
    let ucis = game_ucis(&read_game(OPERA, &Book::load()).unwrap());
    let start = Chess::default();
    let start = review_core::game::fen(&start);
    let asked = |searches: &Arc<AtomicUsize>| searches.swap(0, Ordering::SeqCst);
    assert_eq!(asked(&searches), 34);

    // a move of the game: nothing to search
    let mut line = ucis[..10].to_vec();
    explored(&mut pool, &start, &line, real_elo()).unwrap();
    assert_eq!(asked(&searches), 0);
    // a move tried from there, and one more on the variation
    line.push("a2a3".to_string());
    explored(&mut pool, &start, &line, real_elo()).unwrap();
    assert_eq!(asked(&searches), 1);
    line.push("a7a6".to_string());
    explored(&mut pool, &start, &line, real_elo()).unwrap();
    assert_eq!(asked(&searches), 1);
    drop(pool);
    remove_db(&path);
}

#[test]
fn test_explore_without_moves() {
    // the en passant square has no capture, so the engine must get the FEN without it
    const AFTER_E4: &str = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1";
    const CANONICAL: &str = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
    let answer = vec![Line {
        score: Score::Cp(35),
        pv: moves("g8f6 e4e5"),
    }];
    let engine = scripted_with(cp).with_answer(CANONICAL, answer);
    let searches = Arc::new(AtomicUsize::new(0));
    let mut pool = Pool::new(vec![Box::new(Counting(engine, Arc::clone(&searches)))]).unwrap();
    let found = explored(&mut pool, AFTER_E4, &[], real_elo()).unwrap();
    assert!(found.played.is_none());
    assert_eq!(found.eval_white_cp, -35);
    assert_eq!(found.wp_white, (cp_to_wp(-35, WP_K) * 1e4).round() / 1e4);
    assert_eq!(
        (&*found.best_move_uci, &*found.best_move_san),
        ("g8f6", "Nf6")
    );
    assert_eq!(found.depth, 15);
    assert_eq!(searches.load(Ordering::SeqCst), 1);
}

#[test]
fn test_explore_the_end_of_a_game() {
    let start = review_core::game::fen(&Chess::default());
    let mut pool = Pool::new(vec![Box::new(scripted_with(cp))]).unwrap();
    let mut end = |start_fen: &str, played: &str| {
        let found = explored(&mut pool, start_fen, &moves(played), real_elo()).unwrap();
        let ply = found.played.unwrap();
        assert_eq!(
            (&*found.best_move_uci, &*found.best_move_san),
            ("", ""),
            "{played}"
        );
        (found.eval_white_cp, found.wp_white, ply.san, ply.color)
    };
    // White mated, Black mated, and a stalemate that Black is to move in
    assert_eq!(
        end(&start, "f2f3 e7e5 g2g4 d8h4"),
        (-10000, 0.0, "Qh4#".to_string(), "black")
    );
    assert_eq!(
        end(&start, "e2e4 e7e5 f1c4 b8c6 d1h5 g8f6 h5f7"),
        (10000, 1.0, "Qxf7#".to_string(), "white")
    );
    assert_eq!(
        end("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "f1f7"),
        (0, 0.5, "Qf7".to_string(), "white")
    );
}

#[test]
fn test_explore_refuses_a_bad_position_or_move() {
    let searches = Arc::new(AtomicUsize::new(0));
    let engine = Counting(scripted_with(cp), Arc::clone(&searches));
    let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
    let start = review_core::game::fen(&Chess::default());
    for fen in [
        "",
        "not a fen",
        "8/8/8/8/8/8/8/4K3 w - - 0 1",
        "4k3/8/8/8/8/8/8/1R2K2R w KQ - 0 1",
        "4k3/8/8/8/8/8/8/4K3 w - - 0 1000000",
    ] {
        assert!(explored(&mut pool, fen, &[], real_elo()).is_err(), "{fen}");
    }
    for played in ["e2e5", "xyz", "0000", "e2e4 e2e4"] {
        let error = explored(&mut pool, &start, &moves(played), real_elo())
            .err()
            .unwrap();
        assert!(error.starts_with("illegal move "), "{played}: {error}");
    }
    assert_eq!(searches.load(Ordering::SeqCst), 0);
}

#[test]
fn test_an_unreadable_game_leaves_the_pool_usable() {
    let book = Arc::new(Book::load());
    let bad = "[FEN \"8/8/8/8/8/8/8/4K3 w - - 0 1\"]\n\n*\n";
    let (result, pool) = game_on(bad, &book, lagged_pool(2), |_| {});
    let error = result.err().unwrap();
    assert!(error.starts_with("invalid FEN"), "{error}");
    let (result, pool) = game_on(SCHOLAR, &book, pool, |_| {});
    assert_eq!(pool.len(), 2);
    assert_eq!(
        json(&result.unwrap()),
        json(&analyze(SCHOLAR, &mut scripted_with(cp)))
    );
}
