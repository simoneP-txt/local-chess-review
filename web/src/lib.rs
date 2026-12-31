//! The core in a browser. It lives in a worker (web/js/core.js), with its two databases in the private storage of the
//! site, and answers the commands of the pages by name, as the app does.
mod http;

use std::path::PathBuf;

use review_core::ByColor;
use review_core::commands::AppError;
use review_core::commands::games::Games;
use review_core::commands::reviews::{Reviews, Settings};
use review_core::commands::search::Search;
use review_core::library::Site;
use review_core::puzzle_elo::PuzzleResult;
use review_core::puzzles::Puzzles;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlite_wasm_rs::WasmOsCallback;
use sqlite_wasm_vfs::sahpool::{OpfsSAHPoolCfgBuilder, install};
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = console)]
    fn error(text: &str);
}

/// The databases go to the private storage of the site. One worker at a time can have them.
#[wasm_bindgen]
pub async fn open_storage() -> Result<(), String> {
    std::panic::set_hook(Box::new(|info| error(&info.to_string())));
    // the storage is of the whole address, other sites of the same user included
    let folder = OpfsSAHPoolCfgBuilder::new()
        .directory("chess-review")
        .build();
    install::<WasmOsCallback>(&folder, true)
        .await
        .map(drop)
        .map_err(|e| e.to_string())
}

/// The commands of `app/src-tauri/src/lib.rs` that a browser has, with the arguments the pages send, and the
/// searches: `*_begin`, an `answer` for each position, `*_end`.
#[derive(Deserialize)]
#[serde(
    tag = "command",
    content = "args",
    rename_all = "snake_case",
    rename_all_fields = "camelCase"
)]
enum Command {
    RecentAccounts {},
    ForgetAccount {
        site: Site,
        name: String,
    },
    Games {
        site: Site,
        username: String,
        month: Option<String>,
        saved: bool,
    },
    Players {
        site: Site,
        names: Vec<String>,
    },
    Game {
        id: i64,
        account: String,
    },
    Positions {},
    SavePosition {
        name: String,
        fen: String,
        black_view: bool,
    },
    DeletePosition {
        id: i64,
    },
    EngineLimits {},
    Settings {},
    SaveSettings {
        settings: Settings,
    },
    SavedReview {
        id: i64,
    },
    GameDetails {
        ids: Vec<i64>,
    },
    PuzzleBand {
        random: f64,
    },
    StartPuzzles {
        elo: i64,
    },
    SavePuzzle {
        id: String,
        result: PuzzleResult,
    },
    AnalyzeBegin {
        id: i64,
        depth: u32,
    },
    ExploreBegin {
        start_fen: String,
        moves: Vec<String>,
        ratings: ByColor<Option<i64>>,
        depth: u32,
    },
    Answer {
        index: usize,
        text: String,
    },
    AnalyzeEnd {},
    ExploreEnd {},
}

#[wasm_bindgen]
pub struct Core {
    games: Games,
    reviews: Reviews,
    /// The one search there is; a new one takes its place.
    search: Option<Search>,
}

#[wasm_bindgen]
impl Core {
    #[wasm_bindgen(constructor)]
    pub fn new(cores: u32, phone: bool) -> Core {
        let (library, cache) = (PathBuf::from("library.db"), PathBuf::from("cache.db"));
        Core {
            games: Games::new(library.clone(), cache.clone(), Box::new(http::Browser)),
            reviews: Reviews {
                library,
                cache,
                cores,
                phone,
            },
            search: None,
        }
    }

    /// `{command, args}` in, the answer or an `AppError` out, all in JSON.
    pub fn call(&mut self, request: &str) -> Result<String, String> {
        let command = serde_json::from_str(request).map_err(AppError::storage);
        written(command.and_then(|command| self.run(command)))
    }

    /// The next puzzle, from the file of the band that `puzzle_band` gave.
    pub fn puzzle(&self, file: &[u8]) -> Result<String, String> {
        written(value(self.reviews.puzzle(|| Puzzles::copied(file))))
    }
}

fn written(answer: Result<Value, AppError>) -> Result<String, String> {
    answer
        .map(|answer| answer.to_string())
        .map_err(|error| json!(error).to_string())
}

fn value<T: Serialize>(answer: Result<T, AppError>) -> Result<Value, AppError> {
    serde_json::to_value(answer?).map_err(AppError::storage)
}

impl Core {
    fn searching(&mut self) -> Result<Search, AppError> {
        let none = || AppError::storage("no search under way");
        self.search.take().ok_or_else(none)
    }

    fn run(&mut self, command: Command) -> Result<Value, AppError> {
        let (games, reviews) = (&self.games, &self.reviews);
        match command {
            Command::RecentAccounts {} => value(games.recent_accounts()),
            Command::ForgetAccount { site, name } => value(games.forget_account(site, &name)),
            Command::Games {
                site,
                username,
                month,
                saved,
            } => value(games.games(site, username, month, saved)),
            Command::Players { site, names } => value(games.players(site, &names)),
            Command::Game { id, account } => value(games.game(id, &account)),
            Command::Positions {} => value(games.positions()),
            Command::SavePosition {
                name,
                fen,
                black_view,
            } => value(games.save_position(&name, &fen, black_view)),
            Command::DeletePosition { id } => value(games.delete_position(id)),
            Command::EngineLimits {} => Ok(reviews.limits(None)),
            Command::Settings {} => value(reviews.settings()),
            Command::SaveSettings { settings } => value(reviews.save_settings(settings)),
            Command::SavedReview { id } => value(reviews.saved_review(id)),
            Command::GameDetails { ids } => value(reviews.game_details(&ids)),
            Command::PuzzleBand { random } => value(reviews.puzzle_band(random)),
            Command::StartPuzzles { elo } => value(reviews.start_puzzles(elo)),
            Command::SavePuzzle { id, result } => value(reviews.save_puzzle(&id, &result)),
            Command::AnalyzeBegin { id, depth } => {
                let (search, steps) = reviews.begin_analysis(id, depth)?;
                let answer = json!({ "steps": steps, "todo": search.todo() });
                self.search = Some(search);
                Ok(answer)
            }
            Command::ExploreBegin {
                start_fen,
                moves,
                ratings,
                depth,
            } => {
                let search = reviews.begin_explore(&start_fen, &moves, ratings, depth)?;
                let answer = json!({ "todo": search.todo() });
                self.search = Some(search);
                Ok(answer)
            }
            Command::Answer { index, text } => {
                let mut search = self.searching()?;
                let steps = search.answer(index, &text);
                self.search = Some(search);
                value(steps)
            }
            Command::AnalyzeEnd {} => {
                let (analysis, steps) = self.searching()?.analysis()?;
                Ok(json!({ "analysis": analysis, "steps": steps }))
            }
            Command::ExploreEnd {} => value(self.searching()?.explored()),
        }
    }
}
