//! analyze: analyzes the games of a folder on a pool of Stockfish engines (or on recorded answers),
//! writes <out>/<id>.analysis.json and, with --record, <out>/<id>.engine.json.
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::str::FromStr;
use std::time::{Instant, SystemTime, UNIX_EPOCH};
use std::{env, fs};

use review_core::cache::Cache;
use review_core::engine::Engine;
use review_core::live::{Event, Variant, analyze_game};
use review_core::openings::Book;
use review_core::pool::Pool;
use review_core::process::ProcessIo;
use review_core::record::Recorder;
use review_core::replay::ReplayEngine;
use review_core::uci::UciEngine;
use serde_json::json;

const USAGE: &str = "usage: analyze --pgn-dir <dir> --out <dir> [--engine <exe> | --replay <dir>] \
                     [--engines N] [--depth 15] [--record] \
                     [--cache <file> [--cache-limit-mb <n>]] [id ...]";
const HASH_MB: u32 = 128;
const DEFAULT_DEPTH: u32 = 15;

struct Args {
    pgn_dir: PathBuf,
    out: PathBuf,
    engine: Option<PathBuf>,
    replay: Option<PathBuf>,
    engines: usize,
    depth: Option<u32>,
    record: bool,
    cache: Option<PathBuf>,
    cache_limit_mb: Option<u64>,
    ids: Vec<String>,
}

fn number<T: FromStr>(option: &str, text: &str) -> Result<T, String> {
    text.parse()
        .map_err(|_| format!("{option} needs a number, not {text:?}"))
}

fn parse_args(args: &[String]) -> Result<Args, String> {
    let (mut pgn_dir, mut out, mut engine, mut replay) = (None, None, None, None);
    let (mut engines, mut depth, mut record, mut ids) = (1, None, false, Vec::new());
    let (mut cache, mut cache_limit_mb) = (None, None);
    let mut rest = args.iter();
    while let Some(arg) = rest.next() {
        let mut value = || rest.next().ok_or_else(|| format!("{arg} needs a value"));
        match arg.as_str() {
            "--pgn-dir" => pgn_dir = Some(PathBuf::from(value()?)),
            "--out" => out = Some(PathBuf::from(value()?)),
            "--engine" => engine = Some(PathBuf::from(value()?)),
            "--replay" => replay = Some(PathBuf::from(value()?)),
            "--engines" => engines = number(arg, value()?)?,
            "--depth" => depth = Some(number(arg, value()?)?),
            "--record" => record = true,
            "--cache" => cache = Some(PathBuf::from(value()?)),
            "--cache-limit-mb" => cache_limit_mb = Some(number(arg, value()?)?),
            option if option.starts_with("--") => return Err(format!("unknown option {option}")),
            id => ids.push(id.to_string()),
        }
    }
    if engines == 0 || depth == Some(0) {
        return Err("--engines and --depth need a value of at least 1".to_string());
    }
    if replay.is_some() && (engine.is_some() || record || depth.is_some()) {
        // the recorded answers exist at the depth of their meta and carry no infos
        return Err("--replay excludes --engine, --depth and --record".to_string());
    }
    if cache_limit_mb.is_some() && cache.is_none() {
        return Err("--cache-limit-mb needs --cache".to_string());
    }
    if cache_limit_mb == Some(0) {
        return Err("--cache-limit-mb needs a value of at least 1".to_string());
    }
    if replay.is_some() && cache.is_some() {
        // recorded answers are test data, not engine answers to keep
        return Err("--replay excludes --cache".to_string());
    }
    Ok(Args {
        pgn_dir: pgn_dir.ok_or("--pgn-dir is required")?,
        out: out.ok_or("--out is required")?,
        engine,
        replay,
        engines,
        depth,
        record,
        cache,
        cache_limit_mb,
        ids,
    })
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    let args = match parse_args(&args) {
        Ok(args) => args,
        Err(e) => {
            eprintln!("error: {e}\n{USAGE}");
            return ExitCode::from(2);
        }
    };
    let ids = match game_ids(&args) {
        Ok(ids) => ids,
        Err(e) => {
            eprintln!("error: {e}");
            return ExitCode::FAILURE;
        }
    };
    // a recording cannot be redone the same (the engine is not deterministic): never replace one
    if args.record
        && let Some(path) = ids
            .iter()
            .map(|id| args.out.join(format!("{id}.engine.json")))
            .find(|path| path.exists())
    {
        eprintln!("error: {} exists, not overwriting it", path.display());
        return ExitCode::from(2);
    }
    let book = Book::load();
    let mut live = None;
    if args.replay.is_none() {
        let default = format!("engine/stockfish{}", env::consts::EXE_SUFFIX);
        let exe = args.engine.as_deref().unwrap_or(Path::new(&default));
        match start_pool(exe, args.engines) {
            Ok((mut pool, name)) => {
                if let Some(path) = &args.cache {
                    let limit = args.cache_limit_mb.map(|mb| mb.saturating_mul(1024 * 1024));
                    // the cache is optional: a file that does not open costs the reuse, not the run
                    match Cache::open(path, limit) {
                        Ok(cache) => {
                            // Hash changes what a search finds, so it is part of the id
                            pool.set_cache(Some((cache, format!("{name} hash {HASH_MB}"))))
                        }
                        Err(e) => eprintln!("cache off: {e}"),
                    }
                }
                live = Some((pool, name));
            }
            Err(e) => {
                eprintln!("error: {e}");
                return ExitCode::FAILURE;
            }
        }
    }
    // total sums the seconds of the games that succeeded; starting the engines and the book are out
    let (mut failed, mut total) = (false, 0.0);
    for id in &ids {
        match run_game(&args, id, &book, &mut live) {
            Ok((plies, seconds, engine_seconds)) => {
                total += seconds;
                println!("{id} {plies} ply {seconds:.1} s engine {engine_seconds:.1} s");
            }
            Err(e) => {
                failed = true;
                println!("error {id}: {e}");
            }
        }
    }
    println!("total {total:.1} s");
    if failed {
        ExitCode::FAILURE
    } else {
        ExitCode::SUCCESS
    }
}

/// The ids given, else the stem of every `*.pgn` in the PGN folder, sorted; none is an error.
fn game_ids(args: &Args) -> Result<Vec<String>, String> {
    if !args.ids.is_empty() {
        let mut ids = args.ids.clone();
        ids.sort(); // the order of the folder listing below
        return Ok(ids);
    }
    let dir = &args.pgn_dir;
    let entries = fs::read_dir(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let mut ids = Vec::new();
    for entry in entries {
        let name = entry.map_err(|e| e.to_string())?.file_name();
        // shortcut: a file name that is not UTF-8 is skipped, read it as OsStr if an id ever needs it
        if let Some(id) = name.to_str().and_then(|n| n.strip_suffix(".pgn")) {
            ids.push(id.to_string());
        }
    }
    if ids.is_empty() {
        return Err(format!("no *.pgn in {}", dir.display()));
    }
    ids.sort();
    Ok(ids)
}

/// `n` Stockfish processes in a pool, and the name the first one gives itself.
fn start_pool(exe: &Path, n: usize) -> Result<(Pool, String), String> {
    let mut engines: Vec<Box<dyn Engine + Send>> = Vec::new();
    let mut name = String::new();
    for _ in 0..n {
        let engine = UciEngine::start(ProcessIo::spawn(exe)?, HASH_MB)?;
        if name.is_empty() {
            name = engine.id_name().to_string();
        }
        engines.push(Box::new(engine));
    }
    Ok((Pool::new(engines)?, name))
}

/// A pool of `n` replays of `<id>.engine.json`, and the depth of its meta.
fn replay_pool(dir: &Path, id: &str, n: usize) -> Result<(Pool, u32), String> {
    let name = format!("{id}.engine.json");
    let text = fs::read_to_string(dir.join(&name)).map_err(|e| format!("{name}: {e}"))?;
    let mut engines: Vec<Box<dyn Engine + Send>> = Vec::new();
    let mut depth = 0;
    for _ in 0..n {
        let (engine, d) = ReplayEngine::from_json(&text).map_err(|e| format!("{name}: {e}"))?;
        depth = d;
        engines.push(Box::new(engine));
    }
    Ok((Pool::new(engines)?, depth))
}

fn write(path: &Path, text: String) -> Result<(), String> {
    fs::write(path, text).map_err(|e| format!("{}: {e}", path.display()))
}

/// Analyzes game `id` and writes its files; gives the plies, the seconds and the seconds in the
/// engines (the highest `time` of each answer, summed).
fn run_game(
    args: &Args,
    id: &str,
    book: &Book,
    live: &mut Option<(Pool, String)>,
) -> Result<(usize, f64, f64), String> {
    let name = format!("{id}.pgn");
    let pgn = fs::read_to_string(args.pgn_dir.join(&name)).map_err(|e| format!("{name}: {e}"))?;
    let engine_name = live.as_ref().map(|(_, n)| n.clone()).unwrap_or_default();
    let mut replayed = None;
    let (pool, depth) = match (live.as_mut(), &args.replay) {
        (Some((pool, _)), _) => (pool, args.depth.unwrap_or(DEFAULT_DEPTH)),
        (None, Some(dir)) => {
            let (pool, depth) = replay_pool(dir, id, args.engines)?;
            (replayed.insert(pool), depth)
        }
        (None, None) => return Err("no engine".to_string()),
    };

    let mut recorder = args.record.then(Recorder::new);
    let mut engine_seconds = 0.0;
    let mut missing_infos = false;
    let start = Instant::now();
    let analysis = analyze_game(
        &pgn,
        None,
        None,
        book,
        pool,
        &Variant::one_pass(depth),
        Some(id),
        &mut |event| match event {
            Event::Answer { request, infos, .. } => {
                let infos = infos.unwrap_or(&[]);
                missing_infos |= recorder.is_some() && infos.is_empty();
                // an answer from the cache counts the time it took when it was searched, so a
                // reopened game shows the engine seconds it saved
                engine_seconds += infos
                    .iter()
                    .filter_map(|info| info["time"].as_f64())
                    .fold(0.0, f64::max);
                if let Some(recorder) = &mut recorder {
                    recorder.push(request, infos);
                }
            }
            Event::CacheOff(message) => eprintln!("cache off: {message}"),
            Event::Ply(_) => {}
        },
    )?;
    let elapsed = start.elapsed().as_secs_f64();
    if missing_infos {
        return Err("an engine answer has no infos to record".to_string());
    }

    fs::create_dir_all(&args.out).map_err(|e| format!("{}: {e}", args.out.display()))?;
    let text = serde_json::to_string_pretty(&analysis).map_err(|e| e.to_string())?;
    write(&args.out.join(format!("{id}.analysis.json")), text)?;
    if let Some(recorder) = recorder {
        let meta = json!({
            "date": utc_date(SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs())),
            "engine": engine_name,
            "threads": 1,
            "hash_mb": HASH_MB,
            "depth": depth,
            "core": concat!("review-core ", env!("CARGO_PKG_VERSION")),
            "elapsed_s": (elapsed * 10.0).round() / 10.0,
        });
        write(
            &args.out.join(format!("{id}.engine.json")),
            recorder.to_json(&meta),
        )?;
    }
    Ok((analysis.moves.len(), elapsed, engine_seconds))
}

/// `YYYY-MM-DDTHH:MM:SSZ` of a Unix time, in UTC (days to date as Howard Hinnant's civil_from_days).
fn utc_date(secs: u64) -> String {
    let (days, rest) = ((secs / 86_400) as i64, secs % 86_400);
    let z = days + 719_468;
    let era = z / 146_097;
    let day_of_era = z - era * 146_097;
    let year_of_era =
        (day_of_era - day_of_era / 1460 + day_of_era / 36_524 - day_of_era / 146_096) / 365;
    let day_of_year = day_of_era - (365 * year_of_era + year_of_era / 4 - year_of_era / 100);
    let month_from_march = (5 * day_of_year + 2) / 153;
    let day = day_of_year - (153 * month_from_march + 2) / 5 + 1;
    let month = if month_from_march < 10 {
        month_from_march + 3
    } else {
        month_from_march - 9
    };
    let year = year_of_era + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rest / 3600,
        rest % 3600 / 60,
        rest % 60
    )
}

#[cfg(test)]
mod tests {
    use super::utc_date;

    #[test]
    fn test_utc_date() {
        assert_eq!(utc_date(0), "1970-01-01T00:00:00Z");
        assert_eq!(utc_date(951_782_400), "2000-02-29T00:00:00Z"); // a leap day
        assert_eq!(utc_date(1_000_000_000), "2001-09-09T01:46:40Z");
        assert_eq!(utc_date(1_798_761_599), "2026-12-31T23:59:59Z"); // the end of a year
        assert_eq!(utc_date(4_107_542_400), "2100-03-01T00:00:00Z"); // 2100 is no leap year
    }
}
