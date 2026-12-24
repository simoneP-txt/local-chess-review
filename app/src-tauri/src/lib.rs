mod probe;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![probe::probe])
        .run(tauri::generate_context!())
        .expect("error while running the app");
}
