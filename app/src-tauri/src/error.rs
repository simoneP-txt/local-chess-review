//! What a command rejects with: a key of `i18n.js` and its parameters.
use review_core::archive::ArchiveError;
use review_core::sites::SiteError;
use serde::Serialize;
use serde_json::{Value, json};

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
