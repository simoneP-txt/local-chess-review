//! UciEngine over ProcessIo with the real Stockfish; the tests that run it skip without
//! engine/stockfish.exe.
#![cfg(not(any(target_os = "android", target_os = "ios")))]

use review_core::model::Model;
use std::path::{Path, PathBuf};
use std::sync::{Arc, mpsc};
use std::thread;
use std::time::Duration;

use review_core::analysis::{game_ucis, requests};
use review_core::cache::Cache;
use review_core::engine::{Engine, EngineRequest};
use review_core::game::read_game;
use review_core::live::{Event, Variant, analyze_game, explore};
use review_core::openings::Book;
use review_core::pool::{Pool, start_pool};
use review_core::process::ProcessIo;
use review_core::uci::{BUNDLED_ENGINE_ID, EngineIo, HASH_MB, UciEngine};
use serde_json::Value;

/// The first 12 plies of the Opera Game (Morphy, Paris 1858), public domain.
const OPERA: &str = "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 *\n";

fn engine_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("engine")
}

/// Stockfish with Hash 128, or None (and a message) without the exe.
fn stockfish() -> Option<UciEngine<ProcessIo>> {
    let exe = engine_dir().join(format!("stockfish{}", std::env::consts::EXE_SUFFIX));
    if !exe.exists() {
        eprintln!("skipped: {} is missing", exe.display());
        return None;
    }
    Some(UciEngine::start(ProcessIo::spawn(&exe).unwrap(), 128).unwrap())
}

/// time and nps are measured, so they change from run to run.
fn without_times(mut infos: Vec<Value>) -> Vec<Value> {
    for info in &mut infos {
        let info = info.as_object_mut().unwrap();
        info.remove("time");
        info.remove("nps");
    }
    infos
}

#[test]
fn test_missing_exe_is_an_error() {
    let exe = engine_dir().join("no-such-engine.exe");
    let err = ProcessIo::spawn(&exe).err().unwrap();
    assert!(err.contains(&exe.display().to_string()), "{err}");
}

#[test]
fn test_order_does_not_change_answers() {
    let Some(mut engine) = stockfish() else {
        return;
    };
    assert!(
        engine.id_name().starts_with("Stockfish"),
        "{}",
        engine.id_name()
    );
    let game = read_game(OPERA, &Book::load()).unwrap();
    let ucis = game_ucis(&game);
    let requests = requests(&game, &ucis, 10);
    assert_eq!(requests.len(), 13);
    let mut answer = |request: &EngineRequest| {
        engine.analyse(request).unwrap();
        without_times(engine.last_infos().unwrap())
    };
    let forward: Vec<_> = requests.iter().map(&mut answer).collect();
    let mut backward: Vec<_> = requests.iter().rev().map(&mut answer).collect();
    backward.reverse();
    for infos in &forward {
        assert_eq!(infos.len(), 2, "{infos:?}");
        assert!(infos.iter().all(|info| info["nodes"].is_u64()), "{infos:?}");
    }
    assert_eq!(forward, backward);
}

#[test]
fn test_close_ends_the_process() {
    let Some(mut engine) = stockfish() else {
        return;
    };
    let (sender, receiver) = mpsc::channel();
    thread::spawn(move || {
        let closed = engine.io_mut().close();
        sender.send((closed, engine.io_mut().read_line())).unwrap();
    });
    let (closed, read) = receiver
        .recv_timeout(Duration::from_secs(3))
        .expect("close and read_line took more than 3 s");
    assert_eq!(closed, Ok(()));
    assert!(read.is_err(), "{read:?}");
}

/// The `infos` of every Answer event of OPERA at depth 10 on a pool of `n` Stockfish engines,
/// by position (the request's number of moves), without the times.
fn pool_infos(n: usize) -> Option<Vec<Vec<Value>>> {
    let engines: Option<Vec<Box<dyn Engine + Send>>> = (0..n)
        .map(|_| stockfish().map(|e| Box::new(e) as Box<dyn Engine + Send>))
        .collect();
    let infos = pool_infos_on(Pool::new(engines?).unwrap());
    Some(infos.into_iter().map(without_times).collect())
}

/// The `infos` of every Answer event of OPERA at depth 10 on `pool`, by position, times included.
fn pool_infos_on(mut pool: Pool) -> Vec<Vec<Value>> {
    let book = Arc::new(Book::load());
    let (sender, receiver) = mpsc::channel();
    let worker = thread::spawn(move || {
        let mut infos: Vec<Option<Vec<Value>>> = vec![None; 13];
        let result = analyze_game(
            OPERA,
            None,
            None,
            &book,
            &mut pool,
            &Variant::one_pass(10),
            &Model::default(),
            None,
            &mut |event| {
                if let Event::Answer {
                    request,
                    infos: answer,
                    ..
                } = event
                {
                    let slot = &mut infos[request.moves.len()];
                    assert!(
                        slot.is_none(),
                        "position {} answered twice",
                        request.moves.len()
                    );
                    *slot = Some(answer.expect("a live engine fills infos").to_vec());
                }
            },
        );
        let _ = sender.send(result.map(|_| infos));
    });
    let infos = receiver
        .recv_timeout(Duration::from_secs(120))
        .expect("analyze_game panicked or took more than 120 s")
        .unwrap();
    // the pool, and a cache file with it, is gone only when the thread is
    worker.join().unwrap();
    infos
        .into_iter()
        .map(|i| i.expect("a position without an answer"))
        .collect()
}

#[test]
fn test_four_engines_match_one() {
    let (Some(one), Some(four)) = (pool_infos(1), pool_infos(4)) else {
        return;
    };
    for infos in &one {
        assert_eq!(infos.len(), 2, "{infos:?}");
        assert!(infos.iter().all(|info| info["nodes"].is_u64()), "{infos:?}");
    }
    assert_eq!(one, four);
}

#[test]
fn test_cached_answers_equal_fresh_searches() {
    let Some(engine) = stockfish() else {
        return;
    };
    let name = engine.id_name().to_string();
    let path =
        std::env::temp_dir().join(format!("review-core-stockfish-{}.db", std::process::id()));
    let remove = || {
        let _ = std::fs::remove_file(&path);
        let _ = std::fs::remove_file(format!("{}-journal", path.display()));
    };
    remove();
    // a pool of one engine, with the cache at `path` or without
    let run = |cached: bool| {
        let mut pool = Pool::new(vec![Box::new(stockfish().unwrap())]).unwrap();
        if cached {
            let cache = Cache::open(&path, None).unwrap();
            pool.set_cache(Some((cache, name.clone())));
        }
        pool_infos_on(pool)
    };
    let (fresh, filled, from_cache) = (run(false), run(true), run(true));
    // C comes out of the cache whole, times included; A is a new search and its times differ
    assert_eq!(from_cache, filled);
    let strip =
        |all: Vec<Vec<Value>>| -> Vec<Vec<Value>> { all.into_iter().map(without_times).collect() };
    assert_eq!(strip(from_cache), strip(fresh));
    remove();
}

#[test]
fn test_the_bundled_engine_id_is_the_real_one() {
    if stockfish().is_none() {
        return;
    }
    let exe = engine_dir().join(format!("stockfish{}", std::env::consts::EXE_SUFFIX));
    let (mut pool, name) = start_pool(1, HASH_MB, || ProcessIo::spawn(&exe)).unwrap();
    assert_eq!(format!("{name} hash {HASH_MB}"), BUNDLED_ENGINE_ID);
    // and what explore reads from the real engine: a mate on the board and a stalemate
    let book = Book::load();
    let mut eval = |fen: &str| {
        let elo = review_core::ByColor {
            white: None,
            black: None,
        };
        explore(fen, &[], elo, &book, &mut pool, 12, &Model::default()).unwrap()
    };
    let mated = eval("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3");
    assert_eq!((mated.eval_white_cp, mated.wp_white), (-10000, 0.0));
    assert_eq!(mated.best_move_uci, "");
    let stale = eval("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1");
    assert_eq!((stale.eval_white_cp, stale.wp_white), (0, 0.5));
    // the highest clocks the core lets through do not end the engine (backlog B7)
    assert_ne!(
        eval("4k3/8/8/8/8/8/4P3/4K3 w - - 32767 100000").best_move_uci,
        ""
    );
    assert_eq!(pool.len(), 1);
}
