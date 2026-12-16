//! Several engines that answer the searches of one game.
use std::collections::VecDeque;
use std::panic::{self, AssertUnwindSafe};
use std::sync::mpsc;
use std::thread;

use crate::cache::{Cache, cache_key};
use crate::engine::{Engine, EngineRequest, Line};

/// One finished search: engine index, request index, the answer, the engine's infos.
type Done = (
    usize,
    usize,
    Result<Vec<Line>, String>,
    Option<Vec<serde_json::Value>>,
);

pub struct Pool {
    engines: Vec<Box<dyn Engine + Send>>,
    /// The cache and the engine id its keys carry.
    cache: Option<(Cache, String)>,
    cache_error: Option<String>,
}

/// The first cache error turns the cache off; the pool goes on with searches.
fn turn_off(cache: &mut Option<(Cache, String)>, error: &mut Option<String>, message: String) {
    *cache = None;
    error.get_or_insert(message);
}

#[allow(clippy::len_without_is_empty)] // the brief lists no is_empty
impl Pool {
    /// At least one engine.
    pub fn new(engines: Vec<Box<dyn Engine + Send>>) -> Result<Pool, String> {
        if engines.is_empty() {
            return Err("a pool needs at least one engine".to_string());
        }
        Ok(Pool {
            engines,
            cache: None,
            cache_error: None,
        })
    }

    /// With a cache, `search_all` reads it before searching and stores every new answer. A
    /// cache error removes it again; only another call here brings one back. The engine id must
    /// name everything outside the request that an answer depends on: the Stockfish version and
    /// its Hash (Threads is always 1).
    pub fn set_cache(&mut self, cache: Option<(Cache, String)>) {
        self.cache = cache;
        self.cache_error = None;
    }

    /// The cache keys of these requests; None without a cache.
    pub fn cache_keys(&self, requests: &[EngineRequest]) -> Option<Vec<String>> {
        let (_, engine_id) = self.cache.as_ref()?;
        Some(requests.iter().map(|r| cache_key(r, engine_id)).collect())
    }

    /// The error that turned the cache off, once.
    pub fn take_cache_error(&mut self) -> Option<String> {
        self.cache_error.take()
    }

    /// Records the game in the cache index; a failure turns the cache off (take_cache_error).
    pub fn record_game(&mut self, game_key: &str, variant: &str, position_keys: &[String]) {
        if let Some((cache, engine_id)) = &mut self.cache
            && let Err(message) = cache.record_game(game_key, variant, engine_id, position_keys)
        {
            turn_off(&mut self.cache, &mut self.cache_error, message);
        }
    }

    /// The engines left: an engine whose `analyse` fails is dropped.
    pub fn len(&self) -> usize {
        self.engines.len()
    }

    /// Answers in request order. Requests go to free engines in order; `on_done(i, lines, infos)`
    /// runs on the caller's thread as each answer arrives. The first error stops the handing
    /// out, waits for the searches in flight and is returned.
    // shortcut: no time limit on a search, so an engine that never answers blocks this call;
    // add a limit or a cancel when the app has one (the shell, the rest of phase 4).
    #[allow(clippy::type_complexity)] // on_done has the type the brief gives
    pub fn search_all(
        &mut self,
        requests: &[EngineRequest],
        on_done: &mut dyn FnMut(usize, &[Line], Option<&[serde_json::Value]>),
    ) -> Result<Vec<Vec<Line>>, String> {
        let mut answers: Vec<Option<Vec<Line>>> = vec![None; requests.len()];
        let keys = self.cache_keys(requests);
        if let Some(keys) = &keys {
            for (i, key) in keys.iter().enumerate() {
                let Some((cache, _)) = &mut self.cache else {
                    break;
                };
                match cache.get(key) {
                    Ok(Some((lines, infos))) => {
                        on_done(i, &lines, Some(infos.as_slice()).filter(|i| !i.is_empty()));
                        answers[i] = Some(lines);
                    }
                    Ok(None) => {}
                    Err(message) => {
                        turn_off(&mut self.cache, &mut self.cache_error, message);
                        break;
                    }
                }
            }
        }
        // The requests the cache did not answer, in game order.
        let pending: Vec<usize> = (0..requests.len())
            .filter(|&i| answers[i].is_none())
            .collect();
        // a cache that answers everything needs no engine
        if self.engines.is_empty() && !pending.is_empty() {
            return Err("no engine left in the pool".to_string());
        }
        let mut dead = vec![false; self.engines.len()];
        let mut error: Option<String> = None;
        let (done_tx, done_rx) = mpsc::channel::<Done>();

        thread::scope(|scope| {
            let mut work = Vec::new();
            for (engine_index, engine) in self.engines.iter_mut().enumerate() {
                let (work_tx, work_rx) = mpsc::channel::<usize>();
                let done_tx = done_tx.clone();
                scope.spawn(move || {
                    for request_index in work_rx {
                        let outcome = panic::catch_unwind(AssertUnwindSafe(|| {
                            let result = engine.analyse(&requests[request_index]);
                            (result, engine.last_infos())
                        }));
                        let (result, infos) =
                            outcome.unwrap_or_else(|_| (Err("engine panicked".to_string()), None));
                        let failed = result.is_err();
                        if done_tx
                            .send((engine_index, request_index, result, infos))
                            .is_err()
                            || failed
                        {
                            break;
                        }
                    }
                });
                work.push(work_tx);
            }
            drop(done_tx);

            let mut free: VecDeque<usize> = (0..work.len()).collect();
            let (mut next, mut in_flight) = (0, 0);
            loop {
                while error.is_none() && next < pending.len() {
                    let Some(engine) = free.pop_front() else {
                        break;
                    };
                    // An engine thread ends only after its own failed search, so a free one is alive.
                    work[engine]
                        .send(pending[next])
                        .expect("a free engine has its thread");
                    next += 1;
                    in_flight += 1;
                }
                if in_flight == 0 {
                    break;
                }
                // A thread holding a search sends its answer before it ends, so this does not fail.
                let (engine, request, result, infos) =
                    done_rx.recv().expect("a search in flight always answers");
                in_flight -= 1;
                match result {
                    Ok(lines) => {
                        on_done(request, &lines, infos.as_deref());
                        let stored = match (&mut self.cache, &keys) {
                            (Some((cache, _)), Some(keys)) => cache
                                .put(&keys[request], &lines, infos.as_deref().unwrap_or(&[]))
                                .err(),
                            _ => None,
                        };
                        if let Some(message) = stored {
                            turn_off(&mut self.cache, &mut self.cache_error, message);
                        }
                        answers[request] = Some(lines);
                        free.push_back(engine);
                    }
                    Err(message) => {
                        dead[engine] = true;
                        error.get_or_insert(message);
                    }
                }
            }
            // Closes the channels, so the engine threads that are still idle end.
            drop(work);
        });

        let mut index = 0;
        self.engines.retain(|_| {
            index += 1;
            !dead[index - 1]
        });
        if let Some(message) = error {
            return Err(message);
        }
        answers
            .into_iter()
            .map(|answer| answer.ok_or_else(|| "a request got no answer".to_string()))
            .collect()
    }
}
