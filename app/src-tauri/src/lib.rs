mod error;
mod games;
mod review;

use std::sync::Arc;

use tauri::{Manager, WebviewWindowBuilder};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let dir = app.path().app_local_data_dir()?;
            std::fs::create_dir_all(&dir)?;
            let (library, cache) = (dir.join("library.db"), dir.join("cache.db"));
            app.manage(games::Data::new(library.clone(), cache.clone()));
            let resources = app.path().resource_dir()?;
            app.manage(Arc::new(review::Reviews::new(library, cache, resources)));
            review::load_openings();
            // here and not from the configuration: a page must not call before the state is there
            let window = &app.config().app.windows[0];
            WebviewWindowBuilder::from_config(app.handle(), window)?.build()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            games::recent_accounts,
            games::forget_account,
            games::games,
            games::players,
            games::game,
            games::positions,
            games::save_position,
            games::delete_position,
            review::engine_limits,
            review::settings,
            review::save_settings,
            review::saved_review,
            review::game_details,
            review::analyze,
            review::cancel_analysis,
            review::explore,
            review::puzzle,
            review::start_puzzles,
            review::save_puzzle,
            quit,
        ])
        .run(tauri::generate_context!())
        .expect("error while running the app");
}

/// The Android back button on the list.
#[tauri::command]
fn quit(app: tauri::AppHandle) {
    app.exit(0);
}
