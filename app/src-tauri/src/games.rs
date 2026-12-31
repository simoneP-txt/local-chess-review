//! The commands of the list: accounts, a month, its players, one game and the saved positions.
use std::sync::Arc;

use review_core::commands::AppError;
use review_core::commands::games::{Game, GameList, Games};
use review_core::library::{Account, Player, SavedPosition, Site};
use tauri::State;

/// Disk and network work, off the window's thread.
pub async fn blocking<T: Send + 'static>(
    run: impl FnOnce() -> Result<T, AppError> + Send + 'static,
) -> Result<T, AppError> {
    tauri::async_runtime::spawn_blocking(run)
        .await
        .map_err(AppError::storage)?
}

#[tauri::command]
pub async fn recent_accounts(games: State<'_, Arc<Games>>) -> Result<Vec<Account>, AppError> {
    let games = games.inner().clone();
    blocking(move || games.recent_accounts()).await
}

#[tauri::command]
pub async fn forget_account(
    games: State<'_, Arc<Games>>,
    site: Site,
    name: String,
) -> Result<(), AppError> {
    let games = games.inner().clone();
    blocking(move || games.forget_account(site, &name)).await
}

#[tauri::command]
pub async fn games(
    games: State<'_, Arc<Games>>,
    site: Site,
    username: String,
    month: Option<String>,
    saved: bool,
) -> Result<GameList, AppError> {
    let games = games.inner().clone();
    blocking(move || games.games(site, username, month, saved)).await
}

#[tauri::command]
pub async fn players(
    games: State<'_, Arc<Games>>,
    site: Site,
    names: Vec<String>,
) -> Result<Vec<Player>, AppError> {
    let games = games.inner().clone();
    blocking(move || games.players(site, &names)).await
}

#[tauri::command]
pub async fn game(
    games: State<'_, Arc<Games>>,
    id: i64,
    account: String,
) -> Result<Game, AppError> {
    let games = games.inner().clone();
    blocking(move || games.game(id, &account)).await
}

#[tauri::command]
pub async fn positions(games: State<'_, Arc<Games>>) -> Result<Vec<SavedPosition>, AppError> {
    let games = games.inner().clone();
    blocking(move || games.positions()).await
}

#[tauri::command]
pub async fn save_position(
    games: State<'_, Arc<Games>>,
    name: String,
    fen: String,
    black_view: bool,
) -> Result<Vec<SavedPosition>, AppError> {
    let games = games.inner().clone();
    blocking(move || games.save_position(&name, &fen, black_view)).await
}

#[tauri::command]
pub async fn delete_position(
    games: State<'_, Arc<Games>>,
    id: i64,
) -> Result<Vec<SavedPosition>, AppError> {
    let games = games.inner().clone();
    blocking(move || games.delete_position(id)).await
}
