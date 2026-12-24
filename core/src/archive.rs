//! A month of an account (app spec 6): what to ask the site, what to keep, and when a month never
//! changes again.
use crate::dates::Month;
use crate::library::{Library, MonthState, Site, StoredGame};
use crate::sites::{Clock, Hint, MonthFetch, SiteError, Sites};

/// The sites publish games hours late: a month is final when fetched this long after its end.
const SETTLED_SECONDS: i64 = 48 * 3600;

#[derive(Debug, PartialEq)]
pub struct MonthList {
    pub month: Month,
    pub current: Month,
    pub first: Month,
    pub games: Vec<StoredGame>,
    /// Why the site did not answer, when the games are the saved ones.
    pub notice: Option<SiteError>,
}

#[derive(Debug, PartialEq)]
pub enum ArchiveError {
    Site(SiteError),
    Storage(String),
}

impl From<SiteError> for ArchiveError {
    fn from(error: SiteError) -> ArchiveError {
        ArchiveError::Site(error)
    }
}

impl From<String> for ArchiveError {
    fn from(error: String) -> ArchiveError {
        ArchiveError::Storage(error)
    }
}

/// The start of the last game the fetch at `fetched_at` can have saved. A later one came with
/// another account's fetch, and games of this account may be missing before it. None when the
/// clock that dated the fetch was ahead.
fn last_start(games: &[StoredGame], fetched_at: i64, now: i64) -> Option<i64> {
    let started = games.iter().filter_map(|g| g.game.started_ms);
    let last = started.filter(|&ms| ms <= fetched_at * 1000).max();
    last.filter(|_| fetched_at <= now)
}

/// The games of `month`, the running one for None, from the site or else from the library.
/// With `saved`, a month in the library is read from there and the site is not asked.
pub fn month_games(
    library: &mut Library,
    sites: &Sites,
    site: Site,
    account: &str,
    month: Option<Month>,
    saved: bool,
    now: i64,
) -> Result<MonthList, ArchiveError> {
    let clock = Clock::new(now);
    let account = account.trim();
    let current = Month::of(now);
    let month = month.unwrap_or(current);
    let known = library.account(site, account)?;
    let state = library.month_state(site, account, month)?;
    // coming back to a list: nothing to ask, and no visit to note down
    let back = saved && state.is_some();
    // an account without games starts this month
    let first = match known.as_ref().and_then(|a| a.first_month) {
        Some(first) => first,
        None if back => month,
        None => sites.first_month(site, account, now)?.unwrap_or(current),
    };
    let mut notice = None;
    // shortcut: a month made final by a clock that was ahead stays final if it is not opened again
    // before that wrong date passes; redo if a wrong clock turns out to be common
    if !back
        && !state
            .as_ref()
            .is_some_and(|s| s.complete && s.fetched_at <= now)
    {
        let mut hint = Hint::default();
        let mut ongoing = false;
        if let Some(state) = &state {
            hint.etag = state.etag.clone();
            ongoing = state.ongoing;
            // a past month is asked whole: a correspondence game may have ended since
            if month == current && !ongoing {
                let saved = library.month_games(site, account, month)?;
                hint.since_ms = last_start(&saved, state.fetched_at, now);
            }
        }
        match sites.month(site, account, month, &hint, clock.now()) {
            Ok(fetch) => {
                let (games, etag, ongoing) = match fetch {
                    MonthFetch::NotModified => (Vec::new(), hint.etag, ongoing),
                    MonthFetch::Games {
                        games,
                        etag,
                        ongoing,
                    } => (games, etag, ongoing),
                };
                let fetched = MonthState {
                    fetched_at: now,
                    etag,
                    ongoing,
                    complete: !ongoing && now >= month.next().start() + SETTLED_SECONDS,
                };
                // a full disk or a read-only file must not hide the games already saved
                if let Err(error) = library.save_month(site, account, month, &games, &fetched)
                    && state.is_none()
                {
                    return Err(error.into());
                }
            }
            Err(error) if state.is_some() => notice = Some(error),
            Err(error) => return Err(error.into()),
        }
    }
    let games = library.month_games(site, account, month)?;
    // the site's spelling, else the one already known
    let name = games
        .iter()
        .flat_map(|g| [&g.game.white.name, &g.game.black.name])
        .find(|name| name.eq_ignore_ascii_case(account))
        .map(String::as_str)
        .or(known.as_ref().map(|a| a.name.as_str()))
        .unwrap_or(account);
    if !back {
        // it only orders the recent accounts and keeps the first month: the list is shown anyway
        let _ = library.open_account(site, name, Some(first), now);
    }
    Ok(MonthList {
        month,
        current,
        first,
        games,
        notice,
    })
}

// here and not in tests/: `last_start` is private
#[cfg(test)]
mod tests {
    use super::*;
    use crate::library::{Side, SiteGame, Winner};

    #[test]
    fn test_last_start_ignores_games_started_after_the_fetch() {
        let game = |started_ms| {
            let side = Side {
                name: "alpha".to_string(),
                rating: None,
                ai_level: None,
            };
            StoredGame {
                id: 0,
                site: Site::Lichess,
                game: SiteGame {
                    site_id: String::new(),
                    month: Month::of(0),
                    started_ms,
                    ended_at: 0,
                    white: side.clone(),
                    black: side,
                    winner: Winner::Draw,
                    time_class: String::new(),
                    time_control: String::new(),
                    pgn: String::new(),
                },
            }
        };
        let games = [
            game(Some(5_000)),
            game(Some(2_000)),
            game(None),
            game(Some(11_000)),
        ];
        assert_eq!(last_start(&games, 10, 10), Some(5_000));
        assert_eq!(last_start(&games[2..], 10, 10), None);
        // fetched by a clock that was ahead
        assert_eq!(last_start(&games, 10, 9), None);
    }
}
