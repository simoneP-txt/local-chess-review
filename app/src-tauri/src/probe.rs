//! Temporary checks of the points section 12 of the app spec leaves open. Task 11 removes them,
//! with `ui/js/probe.js`, `ureq` and `rustls`.
use std::sync::Arc;

use rusqlite::{Connection, MAIN_DB};
use serde_json::{Value, json};
use tauri::{AppHandle, Manager};
use ureq::tls::{RootCerts, TlsConfig};

const URL: &str = "https://api.chess.com/pub/puzzle";
const USER_AGENT: &str =
    "ChessReviewLocal/1.0 (contact: https://github.com/simoneP-txt/local-chess-review)";
static PUZZLES: &[u8] = include_bytes!("../../../engine/puzzles.db");

/// `process` lets the page tell a value of this launch from one of an earlier launch.
#[tauri::command(async)]
pub fn probe(app: AppHandle) -> Value {
    let line = |result: Result<String, String>| match result {
        Ok(text) => format!("ok: {text}"),
        Err(error) => format!("FAILED: {error}"),
    };
    json!({
        "process": std::process::id(),
        "https": line(https()),
        "file": line(data_file(&app)),
        "puzzles": line(puzzles()),
    })
}

fn https() -> Result<String, String> {
    #[allow(deprecated)] // for having no post-quantum keys
    let ring = Arc::new(rustls::crypto::ring::default_provider());
    let tls = TlsConfig::builder()
        .root_certs(RootCerts::WebPki)
        .unversioned_rustls_crypto_provider(ring)
        .build();
    let agent = ureq::Agent::config_builder()
        .tls_config(tls)
        .user_agent(USER_AGENT)
        .timeout_global(Some(std::time::Duration::from_secs(20)))
        .build()
        .new_agent();
    let mut response = agent.get(URL).call().map_err(|e| e.to_string())?;
    let body = response
        .body_mut()
        .read_to_string()
        .map_err(|e| e.to_string())?;
    Ok(format!("{}, {} bytes", response.status(), body.len()))
}

fn data_file(app: &AppHandle) -> Result<String, String> {
    let dir = app.path().app_local_data_dir().map_err(|e| e.to_string())?;
    let path = dir.join("probe.txt");
    let text = format!("written by process {}", std::process::id());
    let read_back = std::fs::create_dir_all(&dir)
        .and_then(|()| std::fs::write(&path, &text))
        .and_then(|()| std::fs::read_to_string(&path))
        .map_err(|e| format!("{}: {e}", path.display()))?;
    std::fs::remove_file(&path).map_err(|e| e.to_string())?;
    if read_back != text {
        return Err(format!("{} holds {read_back:?}", path.display()));
    }
    Ok(path.display().to_string())
}

fn puzzles() -> Result<String, String> {
    let mut db = Connection::open_in_memory().map_err(|e| e.to_string())?;
    db.deserialize_bytes(MAIN_DB, PUZZLES)
        .map_err(|e| e.to_string())?;
    db.query_row(
        "SELECT count(*), min(rating), max(rating) FROM puzzles",
        [],
        |row| {
            let (count, low, high): (i64, i64, i64) = (row.get(0)?, row.get(1)?, row.get(2)?);
            Ok(format!("{count} puzzles, ratings {low}-{high}"))
        },
    )
    .map_err(|e| e.to_string())
}
