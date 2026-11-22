//! Several engines that answer the searches of one game.
use std::collections::VecDeque;
use std::panic::{self, AssertUnwindSafe};
use std::sync::mpsc;
use std::thread;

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
}

#[allow(clippy::len_without_is_empty)] // the brief lists no is_empty
impl Pool {
    /// At least one engine.
    pub fn new(engines: Vec<Box<dyn Engine + Send>>) -> Result<Pool, String> {
        if engines.is_empty() {
            return Err("a pool needs at least one engine".to_string());
        }
        Ok(Pool { engines })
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
        if self.engines.is_empty() {
            return Err("no engine left in the pool".to_string());
        }
        let mut answers: Vec<Option<Vec<Line>>> = vec![None; requests.len()];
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
                while error.is_none() && next < requests.len() {
                    let Some(engine) = free.pop_front() else {
                        break;
                    };
                    // An engine thread ends only after its own failed search, so a free one is alive.
                    work[engine]
                        .send(next)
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
