//! After a crash (spec 7): a panic leaves a line in a file, a normal end takes it away, and the next
//! start offers to report it. Tally gets the three fields when its form opens, the developer when the
//! person sends it.
use std::path::{Path, PathBuf};
use std::sync::{Mutex, PoisonError};
use std::{fs, panic};

use tauri::{AppHandle, State, Url};

use crate::error::AppError;
use crate::release::open;

// Two forms with the same fields: a form in two languages needs a paid plan.
const FORM_IT: &str = "https://tally.so/r/peVpLb";
const FORM_EN: &str = "https://tally.so/r/aOGqOX";
const MAX_CHARS: usize = 200;

/// What the last run left, until a page asks for it.
pub struct LastCrash(Mutex<Option<String>>);

/// Takes what the last run left in `file` and writes there the panics of this one. Read once, at the
/// start: a panic that the app survives must not look like a crash when the page opens again.
// shortcut: a panic survived and then no normal end (Task Manager, a second copy of the app open, Android
// before 11) still looks like a crash, and a second copy that ends well hides the crash of the first; a file
// per process if it happens
pub fn watch(file: PathBuf) -> LastCrash {
    let left = fs::read_to_string(&file).ok();
    let _ = fs::remove_file(&file);
    let before = panic::take_hook();
    panic::set_hook(Box::new(move |info| {
        before(info);
        let message = info.payload_as_str().unwrap_or("panic");
        // the second call for one panic, when it reaches Windows or Android: the first said why
        if message.starts_with("panic in a ") && file.exists() {
            return;
        }
        // the place first: what is too long loses its end
        let place = info.location().map_or(String::new(), |at| {
            let name = at.file().rsplit(['/', '\\']).next().unwrap_or_default();
            format!("{name}:{}: ", at.line())
        });
        let _ = fs::write(&file, format!("{place}{}", short(message)));
    }));
    LastCrash(Mutex::new(left))
}

/// The app ends as it should: what it survived is not a crash.
pub fn forget(file: &Path) {
    let _ = fs::remove_file(file);
}

/// Told once: the next page that asks gets nothing.
#[tauri::command]
pub fn last_crash(last: State<'_, LastCrash>) -> Option<String> {
    last.0.lock().unwrap_or_else(PoisonError::into_inner).take()
}

/// Opens the form in the browser, in the language of the app and already filled in.
#[tauri::command]
pub fn report_crash(
    app: AppHandle,
    lang: String,
    system: String,
    error: String,
) -> Result<(), AppError> {
    let version = app.package_info().version.to_string();
    open(
        &app,
        &form_url(&lang, &version, &short(&system), &short(&error)),
    )
}

/// One line without paths, which may hold the name of the person: a path may have spaces, so what follows goes too.
fn short(message: &str) -> String {
    let words = message.split_whitespace();
    let clean: Vec<&str> = words
        .take_while(|word| !word.contains(['/', '\\']))
        .collect();
    clean.join(" ").chars().take(MAX_CHARS).collect()
}

fn form_url(lang: &str, version: &str, system: &str, error: &str) -> String {
    let form = if lang == "en" { FORM_EN } else { FORM_IT };
    let fields = [("app", version), ("system", system), ("error", error)];
    Url::parse_with_params(form, fields).map_or(form.to_string(), String::from)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_no_path_gets_into_a_report() {
        assert_eq!(
            short("unable to open C:\\Users\\Marta Rossi\\library.db: denied"),
            "unable to open"
        );
        assert_eq!(
            short("no such file /data/user/0/org.x/files/cache.db"),
            "no such file"
        );
        assert_eq!(short("error at \"C:/Users/Marta Rossi/x\" now"), "error at");
        assert_eq!(short("a\nb"), "a b");
        assert_eq!(short(&"é".repeat(500)).chars().count(), 200);
    }

    #[test]
    fn test_a_panic_leaves_one_report() {
        let file =
            std::env::temp_dir().join(format!("chess-review-crash-{}.txt", std::process::id()));
        let left = |last: LastCrash| last.0.into_inner().unwrap();
        assert_eq!(left(watch(file.clone())), None);
        let _ = panic::catch_unwind(|| panic!("no board in /home/marta/x"));
        let line = line!() - 1;
        assert_eq!(
            left(watch(file.clone())),
            Some(format!("crash.rs:{line}: no board in"))
        );
        assert_eq!(left(watch(file.clone())), None); // told once

        let _ = panic::catch_unwind(|| panic!("survived"));
        assert!(file.exists());
        // a panic that reaches Windows or Android calls the hook again, with a text that says nothing
        let _ = panic::catch_unwind(|| panic!("panic in a function that cannot unwind"));
        assert!(fs::read_to_string(&file).unwrap().ends_with("survived"));
        forget(&file);
        forget(&file); // and nothing to take away is fine
        assert_eq!(left(watch(file)), None);
        let _ = panic::take_hook();
    }

    #[test]
    fn test_the_form_gets_only_three_fields() {
        let url = Url::parse(&form_url(
            "en",
            "2.0.0",
            "Android 16, A&B #1",
            "a=b & c (crash.rs:1)",
        ))
        .unwrap();
        assert!(
            url.as_str()
                .starts_with(&format!("{FORM_EN}?app=2.0.0&system="))
        );
        assert!(form_url("it", "", "", "").starts_with(FORM_IT));
        assert_eq!(url.fragment(), None);
        let fields: Vec<_> = url.query_pairs().into_owned().collect();
        let field = |name: &str, value: &str| (name.to_string(), value.to_string());
        assert_eq!(
            fields,
            [
                field("app", "2.0.0"),
                field("system", "Android 16, A&B #1"),
                field("error", "a=b & c (crash.rs:1)")
            ]
        );
    }
}
