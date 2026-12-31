//! The game sites: the only way to the network, one request at a time, and the rest
//! of a site after a 429.
pub mod chesscom;
pub mod lichess;
#[cfg(not(target_arch = "wasm32"))]
pub mod online;

use std::io::BufRead;
use std::sync::{Mutex, PoisonError};

use serde::de::DeserializeOwned;

use crate::dates::{Instant, Month};
use crate::library::{Player, Site, SiteGame};

pub const USER_AGENT: &str =
    "ChessReviewLocal/1.0 (contact: https://github.com/simoneP-txt/local-chess-review)";
const REST_SECONDS: i64 = 60;
/// The caller's `now` and up to two elapsed times lose their fraction of a second.
const CUT_SECONDS: i64 = 3;
/// A longer wait left means the clock was set back, and the site must not rest for hours.
const CLOCK_SLACK_SECONDS: i64 = 600;

/// The caller's `now`, still right after a wait for the lock or for an answer.
#[derive(Clone, Copy)]
pub(crate) struct Clock {
    now: i64,
    read_at: Instant,
}

impl Clock {
    pub(crate) fn new(now: i64) -> Clock {
        Clock {
            now,
            read_at: Instant::now(),
        }
    }

    pub(crate) fn now(self) -> i64 {
        self.now + self.read_at.elapsed().as_secs() as i64
    }
}

#[derive(Clone, Debug)]
pub struct HttpRequest {
    pub url: String,
    pub headers: Vec<(&'static str, String)>,
    /// Some makes it a POST.
    pub body: Option<String>,
}

pub struct HttpResponse {
    pub status: u16,
    pub etag: Option<String>,
    pub body: Box<dyn BufRead + Send>,
}

pub trait Http: Send + Sync {
    /// Any status is a response; Err means there was none.
    fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String>;
}

#[derive(Clone, Debug, PartialEq)]
pub enum SiteError {
    UserNotFound,
    Offline(String),
    TooManyRequests { seconds: i64 },
    Status(u16),
    Unreadable(String),
}

/// What is already saved of a month.
#[derive(Clone, Debug, Default)]
pub struct Hint {
    pub etag: Option<String>,
    /// Only the games started from then on are missing.
    pub since_ms: Option<i64>,
}

#[derive(Debug, PartialEq)]
pub enum MonthFetch {
    NotModified,
    Games {
        games: Vec<SiteGame>,
        etag: Option<String>,
        ongoing: bool,
    },
}

/// The name without the spaces around it, if a site can have it: it goes into URLs.
fn valid(name: &str) -> Option<&str> {
    let name = name.trim();
    let allowed = |b: u8| b.is_ascii_alphanumeric() || b == b'_' || b == b'-';
    ((2..=30).contains(&name.len()) && name.bytes().all(allowed)).then_some(name)
}

/// Only a 200 has what was asked.
fn ok(response: HttpResponse) -> Result<HttpResponse, SiteError> {
    match response.status {
        200 => Ok(response),
        404 => Err(SiteError::UserNotFound),
        status => Err(SiteError::Status(status)),
    }
}

/// The JSON of a 200.
fn read_json<T: DeserializeOwned>(response: HttpResponse) -> Result<T, SiteError> {
    serde_json::from_reader(ok(response)?.body).map_err(|e| match e.is_io() {
        true => SiteError::Offline(e.to_string()),
        false => SiteError::Unreadable(e.to_string()),
    })
}

pub struct Sites {
    http: Box<dyn Http>,
    /// When each site, in the order of `Site`, may be asked again. The lock is the queue.
    free_at: Mutex<[i64; 2]>,
}

impl Sites {
    pub fn new(http: Box<dyn Http>) -> Sites {
        Sites {
            http,
            free_at: Mutex::new([0; 2]),
        }
    }

    /// `read` runs under the lock, so the next request waits for the whole body.
    fn request<T>(
        &self,
        site: Site,
        mut request: HttpRequest,
        clock: Clock,
        read: impl FnOnce(HttpResponse) -> Result<T, SiteError>,
    ) -> Result<T, SiteError> {
        let mut free_at = self.free_at.lock().unwrap_or_else(PoisonError::into_inner);
        let left = free_at[site as usize] - clock.now();
        if (1..=CLOCK_SLACK_SECONDS).contains(&left) {
            let seconds = left.min(REST_SECONDS);
            return Err(SiteError::TooManyRequests { seconds });
        }
        request.headers.push(("User-Agent", USER_AGENT.to_string()));
        let response = self.http.send(&request).map_err(SiteError::Offline)?;
        if response.status == 429 {
            free_at[site as usize] = clock.now() + REST_SECONDS + CUT_SECONDS;
            return Err(SiteError::TooManyRequests {
                seconds: REST_SECONDS,
            });
        }
        read(response)
    }

    /// The first month with games, None for an account without any.
    pub fn first_month(
        &self,
        site: Site,
        account: &str,
        now: i64,
    ) -> Result<Option<Month>, SiteError> {
        let name = valid(account).ok_or(SiteError::UserNotFound)?;
        match site {
            Site::ChessCom => chesscom::first_month(self, name, Clock::new(now)),
            Site::Lichess => lichess::first_month(self, name, Clock::new(now)),
        }
    }

    pub fn month(
        &self,
        site: Site,
        account: &str,
        month: Month,
        hint: &Hint,
        now: i64,
    ) -> Result<MonthFetch, SiteError> {
        let name = valid(account).ok_or(SiteError::UserNotFound)?;
        match site {
            Site::ChessCom => chesscom::month(self, name, month, hint, Clock::new(now)),
            Site::Lichess => lichess::month(self, name, month, hint, Clock::new(now)),
        }
    }

    /// The first of `names` that fit in one request; empty fields for one the site does not know.
    pub fn players(
        &self,
        site: Site,
        names: &[String],
        now: i64,
    ) -> Result<Vec<Player>, SiteError> {
        let clock = Clock::new(now);
        match site {
            Site::ChessCom => names
                .first()
                .map(|name| chesscom::player(self, name, clock))
                .into_iter()
                .collect(),
            Site::Lichess => lichess::players(self, names, clock),
        }
    }
}
