//! The website: which version is the latest, and the way there.
use std::io::Read;
use std::sync::Arc;

use review_core::commands::games::Games;
use review_core::commands::{AppError, now, open_library};
use review_core::library::Library;
use review_core::sites::online::UreqHttp;
use review_core::sites::{Http, HttpRequest, USER_AGENT};
use semver::Version;
use serde::Deserialize;
use serde_json::json;
use tauri::{AppHandle, State};
use tauri_plugin_opener::OpenerExt;

use crate::games::blocking;

pub const SITE: &str = "https://simonep-txt.github.io/local-chess-review/";
/// GitHub Pages gives the same copy of version.json for this long.
const REST_SECONDS: i64 = 600;
const MAX_BYTES: u64 = 64 * 1024;

/// What the app needs of version.json (scripts/site_version.py).
#[derive(Deserialize)]
struct Latest {
    version: Version,
}

/// `known`, if it is a version newer than the installed one.
fn newer(known: Option<String>, installed: &Version) -> Option<String> {
    known.filter(|known| {
        known
            .parse::<Version>()
            .is_ok_and(|known| known > *installed)
    })
}

/// Reads version.json, unless it did a moment ago. A failed or odd answer changes nothing, and the next call asks again.
fn refresh(library: &mut Library, http: &dyn Http, now: i64) -> Result<(), String> {
    let asked_at = library.setting("release.asked_at")?;
    if asked_at.is_some_and(|at| {
        at.parse()
            .is_ok_and(|at: i64| (0..REST_SECONDS).contains(&(now - at)))
    }) {
        return Ok(());
    }
    let response = http.send(&HttpRequest {
        url: format!("{SITE}version.json"),
        headers: vec![("User-Agent", USER_AGENT.to_string())],
        body: None,
    })?;
    if response.status != 200 {
        return Err(format!("status {}", response.status));
    }
    let latest: Latest =
        serde_json::from_reader(response.body.take(MAX_BYTES)).map_err(|e| e.to_string())?;
    library.set_setting("release.version", &latest.version.to_string())?;
    library.set_setting("release.asked_at", &now.to_string())
}

/// A version newer than this one: the one the app already knows or, with `ask`, after asking the site,
/// which on a bad network takes up to 45 seconds.
#[tauri::command]
pub async fn new_version(
    app: AppHandle,
    games: State<'_, Arc<Games>>,
    ask: bool,
) -> Result<Option<String>, AppError> {
    let path = games.library.clone();
    blocking(move || {
        let mut library = open_library(&path)?;
        if ask {
            let _ = refresh(&mut library, &UreqHttp::new(), now());
        }
        let known = library
            .setting("release.version")
            .map_err(AppError::storage)?;
        Ok(newer(known, &app.package_info().version))
    })
    .await
}

/// Opens the website in the browser, in the language of the app, on its "Privacy" part if asked.
#[tauri::command]
pub fn open_site(app: AppHandle, lang: String, privacy: bool) -> Result<(), AppError> {
    open(&app, &page(&lang, privacy))
}

/// Without "lang" the website chooses by the language of the device, so Italian asks for it.
fn page(lang: &str, privacy: bool) -> String {
    let page = match lang {
        "it" => "?lang=it",
        "es" => "es/",
        "fr" => "fr/",
        "de" => "de/",
        _ => "en/",
    };
    let part = if privacy { "#privacy" } else { "" };
    format!("{SITE}{page}{part}")
}

/// The only way to the browser: the pages cannot choose an address.
pub fn open(app: &AppHandle, url: &str) -> Result<(), AppError> {
    app.opener()
        .open_url(url, None::<&str>)
        .map_err(|_| AppError::new("error.browser", json!({ "url": url.split('?').next() })))
}

#[cfg(test)]
mod tests {
    use super::*;
    use review_core::sites::HttpResponse;
    use std::io::Cursor;
    use std::path::Path;
    use std::sync::Mutex;

    #[test]
    fn test_the_site_opens_in_the_language_of_the_app() {
        assert_eq!(page("it", false), format!("{SITE}?lang=it"));
        assert_eq!(page("it", true), format!("{SITE}?lang=it#privacy"));
        assert_eq!(page("en", false), format!("{SITE}en/"));
        assert_eq!(page("en", true), format!("{SITE}en/#privacy"));
        for lang in ["es", "fr", "de"] {
            assert_eq!(page(lang, false), format!("{SITE}{lang}/"));
            assert_eq!(page(lang, true), format!("{SITE}{lang}/#privacy"));
        }
        for lang in ["pt", "", "../it"] {
            assert_eq!(page(lang, false), format!("{SITE}en/"));
        }
    }

    const HOUR: i64 = 3600;
    const NOW: i64 = 1_798_113_600;

    /// Gives always the same answer and records what it was asked.
    struct Fake {
        answer: Result<(u16, String), String>,
        requests: Mutex<Vec<HttpRequest>>,
    }

    fn fake(status: u16, body: impl Into<String>) -> Fake {
        Fake {
            answer: Ok((status, body.into())),
            requests: Mutex::default(),
        }
    }

    impl Fake {
        fn asked(&self) -> usize {
            self.requests.lock().unwrap().len()
        }
    }

    impl Http for Fake {
        fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String> {
            self.requests.lock().unwrap().push(request.clone());
            let (status, body) = self.answer.clone()?;
            Ok(HttpResponse {
                status,
                etag: None,
                body: Box::new(Cursor::new(body.into_bytes())),
            })
        }
    }

    fn library() -> Library {
        Library::open(Path::new(":memory:")).unwrap()
    }

    #[test]
    fn test_only_a_newer_version_is_told() {
        let told = |known: &str, installed: &str| {
            newer(Some(known.to_string()), &installed.parse().unwrap()).is_some()
        };
        assert!(told("2.1.0", "2.0.0"));
        assert!(told("2.0.1", "2.0.0"));
        assert!(told("2.10.0", "2.9.0"));
        assert!(told("2.0.0", "2.0.0-alpha.5"));
        for known in ["2.0.0", "1.9.9", "abc", ""] {
            assert!(!told(known, "2.0.0"), "{known}");
        }
        assert_eq!(newer(None, &Version::new(2, 0, 0)), None);
    }

    #[test]
    fn test_the_site_is_asked_every_ten_minutes() {
        let (mut library, http) = (
            library(),
            fake(200, r#"{"version": "2.1.0", "date": "2027-01-10"}"#),
        );
        for (at, asked) in [
            (NOW, 1),
            (NOW + 599, 1),
            (NOW + 600, 2),
            (NOW - 30 * 24 * HOUR, 3), // the clock was set back
        ] {
            refresh(&mut library, &http, at).unwrap();
            assert_eq!(http.asked(), asked, "{at}");
        }
        assert_eq!(
            library.setting("release.version").unwrap().as_deref(),
            Some("2.1.0")
        );
    }

    #[test]
    fn test_an_odd_answer_changes_nothing() {
        let mut library = library();
        refresh(&mut library, &fake(200, r#"{"version": "2.1.0"}"#), NOW).unwrap();
        let offline = Fake {
            answer: Err("no route".to_string()),
            requests: Mutex::default(),
        };
        let huge = format!(r#"{{"version": "9.0.0", "x": "{}"}}"#, "0".repeat(1 << 20));
        for http in [
            offline,
            fake(404, r#"{"version": "9.0.0"}"#),
            fake(200, "<!DOCTYPE html>"),
            fake(200, r#"{"version": 3}"#),
            fake(200, r#"{"version": "nine"}"#),
            fake(200, ""),
            fake(200, huge),
        ] {
            assert!(refresh(&mut library, &http, NOW + 25 * HOUR).is_err());
            assert!(refresh(&mut library, &http, NOW + 25 * HOUR).is_err());
            assert_eq!(http.asked(), 2); // asked again at once
            assert_eq!(
                library.setting("release.version").unwrap().as_deref(),
                Some("2.1.0")
            );
        }
    }

    #[test]
    fn test_the_request_says_nothing_of_the_person() {
        let http = fake(200, r#"{"version": "2.1.0"}"#);
        refresh(&mut library(), &http, NOW).unwrap();
        let requests = http.requests.lock().unwrap();
        assert_eq!(
            requests[0].url,
            "https://simonep-txt.github.io/local-chess-review/version.json"
        );
        assert_eq!(
            requests[0].headers,
            [("User-Agent", USER_AGENT.to_string())]
        );
        assert!(requests[0].body.is_none());
    }
}
