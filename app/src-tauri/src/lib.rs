mod crash;
mod games;
mod release;
mod review;

use std::sync::Arc;
use std::time::Duration;

use review_core::commands::games::Games;
use review_core::sites::online::UreqHttp;
use tauri::webview::PageLoadEvent;
use tauri::{Manager, RunEvent, WebviewWindowBuilder};

const CRASH_FILE: &str = "crash.txt";
const SHOW_WHEN_DRAWN: &str = "requestAnimationFrame(() => requestAnimationFrame(() => window.__TAURI__.window.getCurrentWindow().show()))";

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default().plugin(
        tauri_plugin_opener::Builder::new()
            .open_js_links_on_click(false)
            .build(),
    );
    // the page draws the window buttons: Windows shows its snap layouts over this one
    #[cfg(windows)]
    let builder = builder.plugin(
        tauri_plugin_snap_layout::init()
            .button_id("window-max")
            .build(),
    );
    builder
        .setup(|app| {
            let dir = app.path().app_local_data_dir()?;
            std::fs::create_dir_all(&dir)?;
            app.manage(crash::watch(dir.join(CRASH_FILE)));
            let (library, cache) = (dir.join("library.db"), dir.join("cache.db"));
            let http = Box::new(UreqHttp::new());
            app.manage(Arc::new(Games::new(library.clone(), cache.clone(), http)));
            let resources = app.path().resource_dir()?;
            app.manage(Arc::new(review::Reviews::new(library, cache, resources)));
            review::load_openings();
            // here and not from the configuration: a page must not call before the state is there
            let config = &app.config().app.windows[0];
            // Hidden until the first page is drawn: before, the window is white in the dark theme too.
            // The page asks to be shown, two frames after loading: "loaded" can come before "drawn".
            let window = WebviewWindowBuilder::from_config(app.handle(), config)?
                .on_page_load(|window, page| {
                    if cfg!(windows) && page.event() == PageLoadEvent::Finished {
                        let _ = window.eval(SHOW_WHEN_DRAWN);
                    }
                })
                .build()?;
            // a page that never loads must not leave an app nobody can see
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(3));
                let _ = window.show();
            });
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
            release::new_version,
            release::open_site,
            crash::last_crash,
            crash::report_crash,
            crash::give_feedback,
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
        ])
        .build(tauri::generate_context!())
        .expect("error while running the app")
        .run(|app, event| {
            if let (RunEvent::Exit, Ok(dir)) = (event, app.path().app_local_data_dir()) {
                crash::forget(&dir.join(CRASH_FILE));
            }
        });
}
