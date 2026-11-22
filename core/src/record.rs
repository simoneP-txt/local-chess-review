//! The engine answers of a game, written as the `<id>.engine.json` of scripts/baseline.py.
use serde_json::{Value, json};

use crate::engine::EngineRequest;

/// The calls, each with the number of moves played before its position.
#[derive(Default)]
pub struct Recorder {
    calls: Vec<(usize, Value)>,
}

impl Recorder {
    pub fn new() -> Recorder {
        Recorder::default()
    }

    pub fn push(&mut self, request: &EngineRequest, infos: &[Value]) {
        let call = json!({
            "fen": request.fen,
            "multipv": request.multipv,
            "depth": request.depth,
            "infos": infos,
        });
        self.calls.push((request.moves.len(), call));
    }

    /// `{"meta": meta, "calls": [...]}`, one call per line, as `write_engine_json`. Answers
    /// arrive in any order, so the calls are sorted by their place in the game (stable).
    pub fn to_json(&self, meta: &Value) -> String {
        let mut calls: Vec<&(usize, Value)> = self.calls.iter().collect();
        calls.sort_by_key(|(place, _)| *place);
        let rows: Vec<String> = calls.iter().map(|(_, call)| call.to_string()).collect();
        let rows = if rows.is_empty() {
            String::new()
        } else {
            format!("{}\n", rows.join(",\n"))
        };
        format!("{{\"meta\": {meta},\n\"calls\": [\n{rows}]}}\n")
    }
}
