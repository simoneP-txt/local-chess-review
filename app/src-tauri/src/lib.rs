mod error;
mod games;
mod probe;

use tauri::Manager;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let dir = app.path().app_local_data_dir()?;
            std::fs::create_dir_all(&dir)?;
            app.manage(games::Data::new(dir.join("library.db")));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            probe::probe,
            games::recent_accounts,
            games::forget_account,
            games::games,
            games::players,
            games::game,
        ])
        .run(tauri::generate_context!())
        .expect("error while running the app");
}
