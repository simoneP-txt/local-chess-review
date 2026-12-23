use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use review_core::compare::first_difference;
use review_core::engine::{Engine, EngineRequest, Line, Score};
use review_core::record::Recorder;
use review_core::replay::ReplayEngine;
use serde_json::{Value, json};

const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const FOOLS_MATE: &str = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3";

fn replay(engine_json: Value) -> ReplayEngine {
    ReplayEngine::from_json(&engine_json.to_string()).unwrap().0
}

fn ask(
    engine: &mut ReplayEngine,
    fen: &str,
    multipv: u32,
    depth: u32,
) -> Result<Vec<Line>, String> {
    engine.analyse(&EngineRequest {
        fen,
        start_fen: fen,
        moves: &[],
        depth,
        multipv,
    })
}

fn line(score: Score, pv: &[&str]) -> Line {
    Line {
        score,
        pv: pv.iter().map(|m| m.to_string()).collect(),
    }
}

fn info(cp: i32, pv: &[&str]) -> Value {
    json!({"score": {"cp": cp}, "pv": pv})
}

#[test]
fn test_replay_answers_the_recorded_search() {
    let text = json!({
        "meta": {"depth": 15, "engine": "Stockfish"},
        "calls": [{"fen": START, "multipv": 2, "depth": 15, "infos": [
            {"score": {"cp": 36}, "pv": ["e2e4", "e7e5"], "depth": 15, "multipv": 1,
             "nodes": 412345, "wdl": [52, 921, 27]},
            {"score": {"cp": 20}, "pv": ["d2d4", "d7d5"], "depth": 15, "multipv": 2,
             "nodes": 412345, "wdl": [40, 930, 30]},
        ]}],
    })
    .to_string();
    let (mut engine, depth) = ReplayEngine::from_json(&text).unwrap();
    assert_eq!(depth, 15);
    assert_eq!(
        ask(&mut engine, START, 2, 15).unwrap(),
        vec![
            line(Score::Cp(36), &["e2e4", "e7e5"]),
            line(Score::Cp(20), &["d2d4", "d7d5"]),
        ]
    );
}

#[test]
fn test_replay_reads_a_mate_and_an_empty_pv() {
    let mut engine = replay(json!({
        "meta": {"depth": 15},
        "calls": [{"fen": FOOLS_MATE, "multipv": 2, "depth": 15,
                   "infos": [{"score": {"mate": 0}, "pv": []}]}],
    }));
    assert_eq!(
        ask(&mut engine, FOOLS_MATE, 2, 15).unwrap(),
        vec![line(Score::Mate(0), &[])]
    );
}

#[test]
fn test_replay_multipv_null_counts_as_one() {
    // Python's `multipv or 1`, on the recorded call and on the request
    let null = json!({"fen": START, "multipv": null, "depth": 15, "infos": [info(30, &["e2e4"])]});
    let absent = json!({"fen": START, "depth": 15, "infos": [info(30, &["e2e4"])]});
    let zero = json!({"fen": START, "multipv": 0, "depth": 15, "infos": [info(30, &["e2e4"])]});
    for call in [null, absent, zero] {
        let mut engine = replay(json!({"meta": {"depth": 15}, "calls": [call]}));
        for multipv in [1, 0] {
            assert_eq!(
                ask(&mut engine, START, multipv, 15),
                Ok(vec![line(Score::Cp(30), &["e2e4"])]),
                "{call} multipv={multipv}"
            );
        }
    }
    let mut engine = replay(json!({"meta": {"depth": 15}, "calls": []}));
    assert_eq!(
        ask(&mut engine, START, 0, 15),
        Err(format!("no recorded search: {START} multipv=1 depth=15"))
    );
}

#[test]
fn test_replay_malformed_json_is_an_error() {
    assert_eq!(
        ReplayEngine::from_json("{").err().as_deref(),
        Some("EOF while parsing an object at line 1 column 1")
    );
}

#[test]
fn test_replay_last_recorded_search_wins() {
    let mut engine = replay(json!({
        "meta": {"depth": 15},
        "calls": [
            {"fen": START, "multipv": 2, "depth": 15, "infos": [info(10, &["g1f3"])]},
            {"fen": START, "multipv": 2, "depth": 15, "infos": [info(25, &["e2e4"])]},
        ],
    }));
    assert_eq!(
        ask(&mut engine, START, 2, 15).unwrap(),
        vec![line(Score::Cp(25), &["e2e4"])]
    );
}

#[test]
fn test_replay_unknown_position_names_fen_multipv_depth() {
    // the same position with another multipv or depth is another search
    let mut engine = replay(json!({
        "meta": {"depth": 15},
        "calls": [
            {"fen": START, "multipv": 1, "depth": 15, "infos": [info(30, &["e2e4"])]},
            {"fen": START, "multipv": 2, "depth": 14, "infos": [info(30, &["e2e4"])]},
        ],
    }));
    assert_eq!(
        ask(&mut engine, START, 2, 15),
        Err(format!("no recorded search: {START} multipv=2 depth=15"))
    );
}

#[test]
fn test_first_difference() {
    let cases = [
        (
            json!({"a": 1, "b": [1, 2]}),
            json!({"b": [1, 2], "a": 1}),
            None,
        ),
        (json!({"a": 1}), json!({"a": 1.0}), Some("a: 1 != 1.0")),
        (
            json!({"moves": [{}, {"wp_drop": 0.1}]}),
            json!({"moves": [{}, {"wp_drop": 0.2}]}),
            Some("moves[1].wp_drop: 0.1 != 0.2"),
        ),
        (json!({"a": 1, "b": 2}), json!({"a": 1}), Some("b: missing")),
        (
            json!({"a": 1}),
            json!({"a": 1, "c": 3}),
            Some("c: unexpected"),
        ),
        (
            json!({"moves": [1, 2, 3]}),
            json!({"moves": [1, 2, 3, 4]}),
            Some("moves: length 3 != 4"),
        ),
        // the expected object's key order decides which difference comes first
        (
            json!({"x": 1, "y": 2}),
            json!({"y": 3, "x": 4}),
            Some("x: 1 != 4"),
        ),
    ];
    for (expected, actual, want) in cases {
        assert_eq!(
            first_difference(&expected, &actual).as_deref(),
            want,
            "{expected} vs {actual}"
        );
    }
}

/// A fresh folder in the system temp directory, named after the test and this process.
fn temp_dir(test: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("{test}-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    dir
}

/// The exit code, stdout and stderr of the replay binary.
fn run_replay(args: &[&Path]) -> (Option<i32>, String, String) {
    let output = Command::new(env!("CARGO_BIN_EXE_replay"))
        .args(args)
        .output()
        .unwrap();
    let text = |bytes| String::from_utf8(bytes).unwrap();
    (
        output.status.code(),
        text(output.stdout),
        text(output.stderr),
    )
}

/// Copies the three mini files into `dir`.
fn copy_mini(dir: &Path) {
    for name in ["mini.pgn", "mini.engine.json", "mini.analysis.json"] {
        fs::copy(data_dir().join(name), dir.join(name)).unwrap();
    }
}

fn data_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("data")
}

fn read_json(path: &Path) -> Value {
    serde_json::from_str(&fs::read_to_string(path).unwrap()).unwrap()
}

#[test]
fn test_replay_command_matches_the_stored_mini_game() {
    // the stored file differs from the Python analysis at the last move: 12. Qxf1 is an only legal move, forced since Phase 3;
    // it also follows the rating curve of Phase 3 (Black's slope, rated 1480)
    let out = temp_dir("test_replay_command_matches_the_stored_mini_game");
    let (code, stdout, _) = run_replay(&[&data_dir(), &out]);
    assert_eq!(code, Some(0), "{stdout}");
    assert_eq!(stdout, "ok mini\n1/1 equal\n");
    let written = read_json(&out.join("mini.analysis.json"));
    let stored = read_json(&data_dir().join("mini.analysis.json"));
    assert_eq!(first_difference(&stored, &written), None);
    fs::remove_dir_all(&out).unwrap();
}

#[test]
fn test_replay_command_reports_the_first_difference() {
    let dir = temp_dir("test_replay_command_reports_the_first_difference");
    copy_mini(&dir);
    let path = dir.join("mini.analysis.json");
    let mut analysis = read_json(&path);
    analysis["moves"][0]["wp_drop"] = json!(0.5);
    fs::write(&path, analysis.to_string()).unwrap();

    let (code, stdout, _) = run_replay(&[&dir, &dir.join("out")]);
    assert_eq!(code, Some(1), "{stdout}");
    let lines: Vec<&str> = stdout.lines().collect();
    assert!(
        lines[0].starts_with("diff mini moves[0].wp_drop: 0.5 != "),
        "{stdout}"
    );
    assert_eq!(lines[1..], ["0/1 equal"]);
    fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn test_replay_command_needs_two_folders() {
    let (code, stdout, stderr) = run_replay(&[&data_dir()]);
    assert_eq!(code, Some(2), "{stdout}");
    assert_eq!(stderr, "usage: replay <fixture dir> <out dir> [id ...]\n");
}

#[test]
fn test_replay_command_refuses_the_fixture_folder_as_output() {
    // writing there would replace the stored analysis, then compare it with itself
    let dir = temp_dir("test_replay_command_refuses_the_fixture_folder_as_output");
    copy_mini(&dir);
    let path = dir.join("mini.analysis.json");
    let before = fs::read(&path).unwrap();
    let (code, stdout, _) = run_replay(&[&dir, &dir]);
    assert_eq!(code, Some(2), "{stdout}");
    assert_eq!(fs::read(&path).unwrap(), before);
    fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn test_replay_command_rejects_a_folder_without_engine_files() {
    let dir = temp_dir("test_replay_command_rejects_a_folder_without_engine_files");
    let (code, stdout, stderr) = run_replay(&[&dir, &dir.join("out")]);
    assert_eq!(code, Some(1), "{stdout}");
    assert_eq!(
        stderr,
        format!("error: no *.engine.json in {}\n", dir.display())
    );
    fs::remove_dir_all(&dir).unwrap();
}

/// The exit code, stdout and stderr of the analyze binary.
fn run_analyze(args: &[&str]) -> (Option<i32>, String, String) {
    let output = Command::new(env!("CARGO_BIN_EXE_analyze"))
        .args(args)
        .output()
        .unwrap();
    let text = |bytes| String::from_utf8(bytes).unwrap();
    (
        output.status.code(),
        text(output.stdout),
        text(output.stderr),
    )
}

#[test]
fn test_analyze_replay_matches_the_replay_command() {
    let out = temp_dir("test_analyze_replay_matches_the_replay_command");
    let data = data_dir();
    let (data, out_arg) = (data.to_str().unwrap(), out.to_str().unwrap());
    let (code, stdout, stderr) =
        run_analyze(&["--pgn-dir", data, "--replay", data, "--out", out_arg]);
    assert_eq!(code, Some(0), "{stdout}{stderr}");
    let lines: Vec<&str> = stdout.lines().collect();
    assert!(
        lines[0].starts_with("mini 23 ply 24 searches ") && lines[0].ends_with(" s engine 0.0 s"),
        "{stdout}"
    );
    assert!(lines[1].starts_with("total "), "{stdout}");
    let written = read_json(&out.join("mini.analysis.json"));
    let stored = read_json(&data_dir().join("mini.analysis.json"));
    assert_eq!(first_difference(&stored, &written), None);
    fs::remove_dir_all(&out).unwrap();
}

#[test]
fn test_analyze_names_the_game_that_fails() {
    let out = temp_dir("test_analyze_names_the_game_that_fails");
    let data = data_dir();
    let (data, out_arg) = (data.to_str().unwrap(), out.to_str().unwrap());
    let args = ["--pgn-dir", data, "--replay", data, "--out", out_arg];
    let (code, stdout, _) = run_analyze(&[&args[..], &["absent", "mini"]].concat());
    assert_eq!(code, Some(1), "{stdout}");
    let lines: Vec<&str> = stdout.lines().collect();
    assert!(
        lines[0].starts_with("error absent: absent.pgn: "),
        "{stdout}"
    );
    assert!(lines[1].starts_with("mini "), "{stdout}");
    fs::remove_dir_all(&out).unwrap();
}

#[test]
fn test_analyze_model_changes_the_analysis() {
    let base = temp_dir("test_analyze_model_changes_the_analysis");
    let (plain, strict, model) = (
        base.join("plain"),
        base.join("strict"),
        base.join("model.json"),
    );
    fs::write(
        &model,
        r#"{"excellent_max": 0.0, "good_max": 0.0, "inaccuracy_max": 0.0, "mistake_max": 0.0,
            "acc_decay": 0.2}"#,
    )
    .unwrap();
    let data = data_dir();
    let data = data.to_str().unwrap();
    let (plain_arg, model_arg, strict_arg) = (
        plain.to_str().unwrap(),
        model.to_str().unwrap(),
        strict.to_str().unwrap(),
    );
    let (code, stdout, stderr) =
        run_analyze(&["--pgn-dir", data, "--replay", data, "--out", plain_arg]);
    assert_eq!(code, Some(0), "{stdout}{stderr}");
    let (code, stdout, stderr) = run_analyze(&[
        "--pgn-dir",
        data,
        "--replay",
        data,
        "--model",
        model_arg,
        "--out",
        strict_arg,
    ]);
    assert_eq!(code, Some(0), "{stdout}{stderr}");
    let before = read_json(&plain.join("mini.analysis.json"));
    let after = read_json(&strict.join("mini.analysis.json"));
    // the drops do not change, so only the steeper decay can lower the accuracy
    for color in ["white", "black"] {
        let accuracy = |analysis: &Value| analysis["accuracy"][color].as_f64().unwrap();
        assert!(accuracy(&after) < accuracy(&before), "{color}");
    }
    for played in after["moves"].as_array().unwrap() {
        if played["is_best"] == json!(false) && played["wp_drop"].as_f64().unwrap() > 0.0 {
            let class = played["classification"].as_str().unwrap();
            assert!(class == "blunder" || class == "miss", "{played}");
        }
    }
    fs::remove_dir_all(&base).unwrap();
}

#[test]
fn test_analyze_model_usage_errors() {
    let base = temp_dir("test_analyze_model_usage_errors");
    let out = base.join("out");
    let bad = base.join("bad.json");
    fs::write(&bad, r#"{"goodmax": 0.06}"#).unwrap();
    let absent = base.join("absent.json");
    let data = data_dir();
    let data = data.to_str().unwrap();
    let out_arg = out.to_str().unwrap();
    let (bad_arg, absent_arg) = (bad.to_str().unwrap(), absent.to_str().unwrap());
    let cases = [
        // --model without --replay: the engine is not started
        (
            vec!["--pgn-dir", data, "--out", out_arg, "--model", bad_arg],
            "--model needs --replay",
        ),
        (
            vec![
                "--pgn-dir",
                data,
                "--replay",
                data,
                "--out",
                out_arg,
                "--model",
                absent_arg,
            ],
            "absent.json",
        ),
        (
            vec![
                "--pgn-dir",
                data,
                "--replay",
                data,
                "--out",
                out_arg,
                "--model",
                bad_arg,
            ],
            "unknown field",
        ),
    ];
    for (args, message) in cases {
        let (code, stdout, stderr) = run_analyze(&args);
        assert_eq!(code, Some(2), "{args:?}: {stdout}{stderr}");
        assert!(stderr.contains(message), "{args:?}: {stderr}");
        assert!(!out.exists(), "{args:?} wrote to --out");
    }
    fs::remove_dir_all(&base).unwrap();
}

#[test]
fn test_recorder_writes_the_python_format() {
    let (none, one) = (vec![], vec!["e2e4".to_string()]);
    let request = |fen, moves| EngineRequest {
        fen,
        start_fen: START,
        moves,
        depth: 15,
        multipv: 2,
    };
    let mut recorder = Recorder::new();
    // answers arrive in any order; the file lists the searches in request order
    recorder.push(
        &request(FOOLS_MATE, &one),
        &[info(-10, &["g8f6"]), info(-20, &["a7a6"])],
    );
    recorder.push(
        &request(START, &none),
        &[info(30, &["e2e4"]), info(20, &["d2d4"])],
    );
    let text = recorder.to_json(&json!({"depth": 15, "engine": "Stub"}));
    assert!(text.starts_with("{\"meta\":"), "{text}");
    assert_eq!(text.lines().count(), 5, "{text}");
    assert!(text.lines().nth(2).unwrap().contains(START), "{text}");
    assert_eq!(read_json_text(&text)["meta"]["engine"], "Stub");
    let (mut engine, depth) = ReplayEngine::from_json(&text).unwrap();
    assert_eq!(depth, 15);
    assert_eq!(
        ask(&mut engine, START, 2, 15).unwrap(),
        vec![
            line(Score::Cp(30), &["e2e4"]),
            line(Score::Cp(20), &["d2d4"])
        ]
    );
    assert_eq!(
        ask(&mut engine, FOOLS_MATE, 2, 15).unwrap(),
        vec![
            line(Score::Cp(-10), &["g8f6"]),
            line(Score::Cp(-20), &["a7a6"])
        ]
    );
}

fn read_json_text(text: &str) -> Value {
    serde_json::from_str(text).unwrap()
}

#[test]
fn test_analyze_usage_errors_exit_2() {
    let data = data_dir();
    let data = data.to_str().unwrap();
    fn with_dirs<'a>(data: &'a str, extra: &[&'a str]) -> Vec<&'a str> {
        let mut args = vec!["--pgn-dir", data, "--out", data];
        args.extend_from_slice(extra);
        args
    }
    let cases = [
        vec!["--out", data],
        vec!["--pgn-dir", data],
        with_dirs(data, &["--engine", "x", "--replay", data]),
        with_dirs(data, &["--engines", "0"]),
        with_dirs(data, &["--replay", data, "--record"]),
        with_dirs(data, &["--replay", data, "--variant", "d12"]),
        with_dirs(data, &["--replay", data, "--hash", "64"]),
        with_dirs(data, &["--engines", "many"]),
        // --depth gave way to --variant
        with_dirs(data, &["--depth", "12"]),
        // a label that `Variant::label` would not write, and a second pass that is not deeper
        with_dirs(data, &["--variant", "d12-12-m0.02"]),
        with_dirs(data, &["--variant", "d12-15-m0.020"]),
        with_dirs(data, &["--variant", "x"]),
        // one recorded depth cannot describe two passes
        with_dirs(data, &["--record", "--variant", "d12-15-m0.02"]),
        with_dirs(data, &["--hash", "0"]),
        with_dirs(data, &["--hash", "big"]),
    ];
    for args in cases {
        let (code, stdout, stderr) = run_analyze(&args);
        assert_eq!(code, Some(2), "{args:?}: {stdout}{stderr}");
        assert!(stderr.contains("usage: analyze "), "{args:?}: {stderr}");
    }
}

#[test]
fn test_analyze_record_never_overwrites_a_recording() {
    let out = temp_dir("test_analyze_record_never_overwrites_a_recording");
    let existing = out.join("mini.engine.json");
    fs::write(&existing, "old").unwrap();
    let data = data_dir();
    let (data, out_arg) = (data.to_str().unwrap(), out.to_str().unwrap());
    // the engine path is bogus: the check must come before any engine starts
    let args = [
        "--pgn-dir",
        data,
        "--out",
        out_arg,
        "--record",
        "--engine",
        "no-such-engine",
    ];
    let (code, stdout, stderr) = run_analyze(&args);
    assert_eq!(code, Some(2), "{stdout}{stderr}");
    assert!(stderr.contains(&existing.display().to_string()), "{stderr}");
    assert_eq!(fs::read(&existing).unwrap(), b"old");
    assert!(!out.join("mini.analysis.json").exists());
    fs::remove_dir_all(&out).unwrap();
}
