//! A search whose answers come from outside, as in the web-app.
use std::collections::HashMap;
use std::sync::Mutex;

use review_core::ByColor;
use review_core::analysis::{Analysis, game_ucis, requests};
use review_core::commands::reviews::{Progress, Reviews};
use review_core::commands::search::Search;
use review_core::commands::{AppError, BOOK, open_library};
use review_core::game::read_game;
use review_core::library::{MonthState, Side, Site, SiteGame, Winner};
use review_core::live::{self, Event, Variant, analyze_game};
use review_core::model::Model;
use review_core::pool::Pool;
use review_core::replay::ReplayEngine;
use serde_json::{Value, json};

const PGN: &str = include_str!("data/mini.pgn");
const ANSWERS: &str = include_str!("data/mini.engine.json");
const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const NO_RATINGS: ByColor<Option<i64>> = ByColor {
    white: None,
    black: None,
};

/// An empty folder with these PGNs as games 1, 2, ...
fn reviews(name: &str, pgns: &[&str]) -> Reviews {
    let dir = std::env::temp_dir().join(format!("search-{}-{name}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    let reviews = Reviews {
        library: dir.join("library.db"),
        cache: dir.join("cache.db"),
        cores: 4,
        phone: true,
    };
    let side = |name: &str| Side {
        name: name.to_string(),
        rating: None,
        ai_level: None,
    };
    let month = "2026-12".parse().unwrap();
    let games: Vec<SiteGame> = (1..)
        .zip(pgns)
        .map(|(i, pgn)| SiteGame {
            site_id: format!("g{i}"),
            month,
            started_ms: None,
            ended_at: i,
            white: side("alpha"),
            black: side("beta"),
            winner: Winner::Draw,
            time_class: "blitz".to_string(),
            time_control: "180".to_string(),
            pgn: pgn.to_string(),
        })
        .collect();
    let state = MonthState {
        fetched_at: 0,
        etag: None,
        ongoing: false,
        complete: true,
    };
    open_library(&reviews.library)
        .unwrap()
        .save_month(Site::ChessCom, "alpha", month, &games, &state)
        .unwrap();
    reviews
}

/// What Stockfish wrote for each position of `PGN`, in game order.
fn texts() -> Vec<String> {
    let recorded: Value = serde_json::from_str(ANSWERS).unwrap();
    let by_fen: HashMap<&str, &Value> = recorded["calls"]
        .as_array()
        .unwrap()
        .iter()
        .map(|call| (call["fen"].as_str().unwrap(), &call["infos"]))
        .collect();
    let game = read_game(PGN, &BOOK).unwrap();
    let ucis = game_ucis(&game);
    let text = |infos: &Value| {
        let mut lines = vec!["info string a line without a score".to_string()];
        for (multipv, info) in (1..).zip(infos.as_array().unwrap()) {
            let (kind, n) = info["score"].as_object().unwrap().iter().next().unwrap();
            let pv: Vec<&str> = info["pv"]
                .as_array()
                .unwrap()
                .iter()
                .map(|m| m.as_str().unwrap())
                .collect();
            lines.push(format!(
                "info depth 15 multipv {multipv} score {kind} {n} pv {}",
                pv.join(" ")
            ));
        }
        let best = infos[0]["pv"][0].as_str().unwrap_or("(none)");
        lines.push(format!("bestmove {best}"));
        lines.join("\n")
    };
    requests(&game, &ucis, 15)
        .iter()
        .map(|r| text(by_fen[r.fen]))
        .collect()
}

fn json_of(analysis: Analysis) -> Value {
    serde_json::to_value(analysis).unwrap()
}

fn key<T>(result: Result<T, AppError>) -> String {
    let error = result.err().expect("an error");
    serde_json::to_value(error).unwrap()["key"]
        .as_str()
        .unwrap()
        .to_string()
}

/// The review and the steps of the app, which searches with a pool.
fn of_the_app() -> (Value, Vec<Progress>) {
    let (engine, _) = ReplayEngine::from_json(ANSWERS).unwrap();
    let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
    let steps = Mutex::new(Vec::new());
    let push = |step| steps.lock().unwrap().push(step);
    let analysis = analyze_game(
        PGN,
        None,
        None,
        &BOOK,
        &mut pool,
        &Variant::one_pass(15),
        &Model::default(),
        None,
        &mut |event| match event {
            Event::Answer { done, total, .. } => {
                push(Progress::Searching { done, total });
                if done == total {
                    push(Progress::Classifying);
                }
            }
            Event::Ply(m) => push(m.into()),
            Event::CacheOff(_) => push(Progress::Unsaved),
        },
    );
    (json_of(analysis.unwrap()), steps.into_inner().unwrap())
}

fn plies(steps: &[Progress]) -> Vec<Progress> {
    let is_ply = |step: &&Progress| matches!(step, Progress::Ply { .. });
    steps.iter().filter(is_ply).cloned().collect()
}

/// Gives the search the answers of `order`; the steps they make.
fn answer(search: &mut Search, order: &[usize]) -> Vec<Progress> {
    let texts = texts();
    let steps = order
        .iter()
        .flat_map(|&i| search.answer(i, &texts[i]).unwrap());
    steps.collect()
}

#[test]
fn test_the_review_does_not_depend_on_the_order_of_the_answers() {
    let (expected, app_steps) = of_the_app();
    let in_order: Vec<usize> = (0..24).collect();
    let backwards: Vec<usize> = (0..24).rev().collect();
    let mixed: Vec<usize> = (0..24).map(|i| i * 7 % 24).collect();
    for (name, order) in [("order", in_order), ("back", backwards), ("mixed", mixed)] {
        let reviews = reviews(name, &[PGN]);
        let (mut search, begun) = reviews.begin_analysis(1, 15).unwrap();
        assert_eq!(begun, []);
        let todo = search.todo();
        assert_eq!(todo.iter().map(|t| t.index).collect::<Vec<_>>(), {
            (0..24).collect::<Vec<_>>()
        });
        assert_eq!(
            (todo[0].position.as_str(), todo[0].depth),
            ("position startpos", 15)
        );
        assert!(todo[2].position.starts_with("position startpos moves "));
        let steps = answer(&mut search, &order);
        if name == "order" {
            assert_eq!(steps, app_steps);
        }
        assert_eq!(plies(&steps), plies(&app_steps), "{name}");
        assert!(search.todo().is_empty());
        assert_eq!(json_of(search.analysis().unwrap().0), expected, "{name}");
        // it is saved, as after an analysis of the app
        let saved = reviews.saved_review(1).unwrap();
        assert_eq!(
            (saved.depth, json_of(saved.analysis)),
            (15, expected.clone())
        );
    }
}

#[test]
fn test_a_stopped_analysis_starts_again_from_its_answers() {
    let reviews = reviews("stopped", &[PGN]);
    let (mut search, _) = reviews.begin_analysis(1, 15).unwrap();
    let before = answer(&mut search, &[0, 1, 2, 3, 9]);
    drop(search);
    assert_eq!(key(reviews.saved_review(1)), "error.no_review");

    let (mut search, begun) = reviews.begin_analysis(1, 15).unwrap();
    assert_eq!(plies(&begun), plies(&before));
    assert_eq!(
        begun
            .iter()
            .filter(|s| matches!(s, Progress::Searching { .. }))
            .count(),
        5
    );
    let left: Vec<usize> = search.todo().iter().map(|t| t.index).collect();
    assert_eq!(left, (4..24).filter(|&i| i != 9).collect::<Vec<_>>());
    answer(&mut search, &left);
    assert_eq!(json_of(search.analysis().unwrap().0), of_the_app().0);

    // everything is in the cache: nothing to search
    let (search, begun) = reviews.begin_analysis(1, 15).unwrap();
    assert!(search.todo().is_empty());
    assert_eq!(begun, of_the_app().1);
    assert_eq!(json_of(search.analysis().unwrap().0), of_the_app().0);
}

#[test]
fn test_a_review_that_cannot_be_saved_is_said_once() {
    let garbage = |reviews: &Reviews| std::fs::write(&reviews.cache, [b'x'; 8192]).unwrap();
    for broken_from_the_start in [true, false] {
        let reviews = reviews("unsaved", &[PGN]);
        if broken_from_the_start {
            garbage(&reviews);
        }
        let (mut search, mut steps) = reviews.begin_analysis(1, 15).unwrap();
        steps.extend(answer(&mut search, &[0, 1, 2]));
        if !broken_from_the_start {
            garbage(&reviews);
        }
        steps.extend(answer(&mut search, &(3..24).collect::<Vec<_>>()));
        assert_eq!(steps.iter().filter(|s| **s == Progress::Unsaved).count(), 1);
        assert_eq!(json_of(search.analysis().unwrap().0), of_the_app().0);
    }
}

/// The space ends with the last write, the one that lists the game: without it a reload finds no review.
#[test]
fn test_a_game_that_cannot_be_listed_is_said() {
    let reviews = reviews("unlisted", &[PGN]);
    let (mut search, _) = reviews.begin_analysis(1, 15).unwrap();
    let steps = answer(&mut search, &(0..24).collect::<Vec<_>>());
    assert!(!steps.contains(&Progress::Unsaved));
    let full = "CREATE TRIGGER full BEFORE INSERT ON games BEGIN SELECT RAISE(FAIL, 'full'); END";
    let file = rusqlite::Connection::open(&reviews.cache).unwrap();
    file.execute_batch(full).unwrap();
    let (analysis, steps) = search.analysis().unwrap();
    assert_eq!(steps, [Progress::Unsaved]);
    assert_eq!(json_of(analysis), of_the_app().0);
}

#[test]
fn test_an_explored_move_gets_the_class_of_the_app() {
    let reviews = reviews("explored", &[PGN]);
    let game = read_game(PGN, &BOOK).unwrap();
    let ucis = game_ucis(&game);
    let texts = texts();
    for n in [0, 1, 2, 5, 23] {
        let moves = &ucis[..n];
        let mut search = reviews.begin_explore(START, moves, NO_RATINGS, 15).unwrap();
        for todo in search.todo() {
            // positions are counted from the start of the game, and only the last three matter
            assert!(todo.index + 3 > n);
            assert_eq!(search.answer(todo.index, &texts[todo.index]).unwrap(), []);
        }
        let ours = serde_json::to_value(search.explored().unwrap()).unwrap();
        let (engine, _) = ReplayEngine::from_json(ANSWERS).unwrap();
        let mut pool = Pool::new(vec![Box::new(engine)]).unwrap();
        let model = Model::default();
        let app = live::explore(START, moves, NO_RATINGS, &BOOK, &mut pool, 15, &model);
        assert_eq!(
            ours,
            serde_json::to_value(app.unwrap()).unwrap(),
            "{n} moves"
        );
    }
    let refused = reviews.begin_explore("8/8/8/8/8/8/8/8 w - - 0 1", &[], NO_RATINGS, 15);
    assert_eq!(key(refused), "error.invalid_position");
}

#[test]
fn test_a_line_is_explored_even_if_nothing_can_be_saved() {
    let reviews = reviews("unsaved-line", &[PGN]);
    let moves = &game_ucis(&read_game(PGN, &BOOK).unwrap())[..5];
    let mut search = reviews.begin_explore(START, moves, NO_RATINGS, 15).unwrap();
    let texts = texts();
    search.answer(3, &texts[3]).unwrap();
    std::fs::write(&reviews.cache, [b'x'; 8192]).unwrap();
    for i in [4, 5] {
        search.answer(i, &texts[i]).unwrap();
    }
    assert_eq!(search.explored().unwrap().played.unwrap().uci, moves[4]);
}

#[test]
fn test_what_cannot_be_searched_is_an_error() {
    let bad = "[SetUp \"1\"]\n[FEN \"8/8/8/8/8/8/8/8 w - - 0 1\"]\n\n1. e4 *\n";
    let reviews = reviews("bad", &[PGN, bad]);
    assert_eq!(key(reviews.begin_analysis(2, 15)), "error.unreadable_game");
    assert_eq!(key(reviews.begin_analysis(3, 15)), "error.game_not_found");

    let (mut search, _) = reviews.begin_analysis(1, 15).unwrap();
    // an answer cut in the middle is no answer, and stays out of the cache
    let cut = "info depth 9 multipv 1 score cp 20 pv e2e4";
    assert_eq!(key(search.answer(0, cut)), "error.engine");
    assert_eq!(search.todo().len(), 24);
    // the end before all the answers
    assert_eq!(key(search.analysis()), "error.engine");
    let (search, _) = reviews.begin_analysis(1, 15).unwrap();
    assert_eq!(search.todo().len(), 24);
}

#[test]
fn test_the_depth_stays_in_the_range() {
    let reviews = reviews("depth", &[PGN]);
    let depth = |asked| reviews.begin_analysis(1, asked).unwrap().0.todo()[0].depth;
    assert_eq!((depth(1), depth(99)), (10, 22));
    assert_eq!(
        serde_json::to_value(&reviews.begin_analysis(1, 12).unwrap().0.todo()[1]).unwrap(),
        json!({ "index": 1, "position": "position startpos moves e2e4", "depth": 12 })
    );
}
