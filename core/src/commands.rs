//! The commands of the pages that need no engine: the app and the web-app answer with the same code.
pub mod games;
pub mod reviews;
pub mod search;

use std::path::Path;
use std::sync::LazyLock;

use serde::Serialize;
use serde_json::{Value, json};

use crate::archive::ArchiveError;
pub use crate::dates::now;
use crate::library::{Library, StoredGame};
use crate::openings::Book;
use crate::sites::SiteError;

pub static BOOK: LazyLock<Book> = LazyLock::new(Book::load);

/// What a command rejects with: a key of the texts in `js/lang/` and its parameters.
#[derive(Debug, Serialize)]
pub struct AppError {
    key: &'static str,
    pub params: Value,
}

impl AppError {
    pub fn new(key: &'static str, params: Value) -> AppError {
        AppError { key, params }
    }

    pub fn storage(detail: impl ToString) -> AppError {
        AppError::new("error.storage", json!({ "detail": detail.to_string() }))
    }
}

impl From<SiteError> for AppError {
    fn from(error: SiteError) -> AppError {
        match error {
            SiteError::UserNotFound => AppError::new("error.user_not_found", json!({})),
            SiteError::Offline(_) => AppError::new("error.offline", json!({})),
            SiteError::TooManyRequests { seconds } => {
                AppError::new("error.too_many_requests", json!({ "seconds": seconds }))
            }
            SiteError::Status(status) => AppError::new("error.site", json!({ "status": status })),
            SiteError::Unreadable(_) => AppError::new("error.site_answer", json!({})),
        }
    }
}

impl From<ArchiveError> for AppError {
    fn from(error: ArchiveError) -> AppError {
        match error {
            ArchiveError::Site(error) => error.into(),
            ArchiveError::Storage(detail) => AppError::storage(detail),
        }
    }
}

pub fn open_library(path: &Path) -> Result<Library, AppError> {
    Library::open(path).map_err(AppError::storage)
}

pub fn stored_game(library: &Library, id: i64) -> Result<StoredGame, AppError> {
    library
        .game(id)
        .map_err(AppError::storage)?
        .ok_or_else(|| AppError::new("error.game_not_found", json!({})))
}
