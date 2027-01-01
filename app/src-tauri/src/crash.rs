//! After a crash: a panic leaves a line in a file, a normal end takes it away, and the next
//! start offers to report it. Tally gets the three fields when its form opens, the developer when the
//! person sends it. The form for the feedback opens the same way.
use std::path::{Path, PathBuf};
use std::sync::{Mutex, PoisonError};
use std::{fs, panic};

use review_core::commands::AppError;
use tauri::{AppHandle, State, Url};

use crate::release::open;

/// The forms by language, with the same fields: a form in two languages needs a paid plan.
type Forms = &'static [(&'static str, &'static str)];
const CRASH: Forms = &[
    ("it", "https://tally.so/r/peVpLb"),
    ("en", "https://tally.so/r/aOGqOX"),
    ("es", "https://tally.so/r/NqLNXj"),
    ("fr", "https://tally.so/r/q5OQG9"),
    ("de", "https://tally.so/r/Qod9RG"),
];
const FEEDBACK: Forms = &[
    ("it", "https://tally.so/r/2jLXQb"),
    ("en", "https://tally.so/r/xV2rO9"),
    ("es", "https://tally.so/r/9NO0ZV"),
    ("fr", "https://tally.so/r/e5LOrk"),
    ("de", "https://tally.so/r/WJPbRv"),
];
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
    open_form(&app, CRASH, &lang, &system, &[("error", &short(&error))])
}

/// Opens the form for the feedback, that receives the version and the system.
#[tauri::command]
pub fn give_feedback(app: AppHandle, lang: String, system: String) -> Result<(), AppError> {
    open_form(&app, FEEDBACK, &lang, &system, &[])
}

fn open_form(
    app: &AppHandle,
    forms: Forms,
    lang: &str,
    system: &str,
    more: &[(&str, &str)],
) -> Result<(), AppError> {
    let version = app.package_info().version.to_string();
    open(app, &form_url(forms, lang, &version, &short(system), more))
}

/// One line without paths, which may hold the name of the person: a path may have spaces, so what follows goes too.
fn short(message: &str) -> String {
    let words = message.split_whitespace();
    let clean: Vec<&str> = words
        .take_while(|word| !word.contains(['/', '\\']))
        .collect();
    clean.join(" ").chars().take(MAX_CHARS).collect()
}

/// `lang` comes from a page: it picks a form, and never gets into the address.
fn form_url(
    forms: Forms,
    lang: &str,
    version: &str,
    system: &str,
    more: &[(&str, &str)],
) -> String {
    let of = |code: &str| forms.iter().find(|form| form.0 == code);
    let form = of(lang).or_else(|| of("en")).expect("a form in English").1;
    let fields = [("app", version), ("system", system)];
    Url::parse_with_params(form, fields.iter().chain(more)).map_or(form.to_string(), String::from)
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
        let error = [("error", "a=b & c (crash.rs:1)")];
        let url = Url::parse(&form_url(
            CRASH,
            "en",
            "2.0.0",
            "Android 16, A&B #1",
            &error,
        ))
        .unwrap();
        assert!(
            url.as_str()
                .starts_with(&format!("{}?app=2.0.0&system=", CRASH[1].1))
        );
        for (lang, form) in CRASH {
            assert!(form_url(CRASH, lang, "", "", &error).starts_with(form));
        }
        for lang in ["pt", "", "../it"] {
            assert!(form_url(CRASH, lang, "", "", &error).starts_with(CRASH[1].1));
        }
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

    #[test]
    fn test_the_feedback_form_gets_no_error() {
        let url = |lang| form_url(FEEDBACK, lang, "2.0.1", "Windows 11", &[]);
        let fields = "?app=2.0.1&system=Windows+11";
        assert_eq!(url("it"), format!("https://tally.so/r/2jLXQb{fields}"));
        assert_eq!(url("en"), format!("https://tally.so/r/xV2rO9{fields}"));
    }
}
