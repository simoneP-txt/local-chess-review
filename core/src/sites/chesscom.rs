//! Chess.com's public API: URLs and answers.
use serde::{Deserialize, Deserializer};

use super::{Clock, Hint, HttpRequest, MonthFetch, SiteError, Sites, read_json, valid};
use crate::dates::Month;
use crate::library::{Player, Side, Site, SiteGame, Winner};

fn get(name: &str, path: &str) -> HttpRequest {
    // lower case, as the API writes its own URLs
    let name = name.to_ascii_lowercase();
    HttpRequest {
        url: format!("https://api.chess.com/pub/player/{name}{path}"),
        headers: Vec::new(),
        body: None,
    }
}

#[derive(Deserialize)]
struct Archives {
    archives: Vec<String>,
}

#[derive(Deserialize)]
struct Games {
    games: Vec<Game>,
}

/// null reads as a missing field: one incomplete game must not make the month unreadable.
fn or_default<'de, D: Deserializer<'de>>(deserializer: D) -> Result<String, D::Error> {
    Ok(Option::deserialize(deserializer)?.unwrap_or_default())
}

#[derive(Deserialize)]
struct Game {
    #[serde(default, deserialize_with = "or_default")]
    url: String,
    #[serde(default, deserialize_with = "or_default")]
    pgn: String,
    end_time: Option<i64>,
    #[serde(default, deserialize_with = "or_default")]
    time_class: String,
    #[serde(default, deserialize_with = "or_default")]
    time_control: String,
    rules: Option<String>,
    white: Colour,
    black: Colour,
}

#[derive(Deserialize)]
struct Colour {
    #[serde(default, deserialize_with = "or_default")]
    username: String,
    rating: Option<i64>,
    #[serde(default, deserialize_with = "or_default")]
    result: String,
}

#[derive(Deserialize)]
struct Profile {
    /// The URL of the country, its code last.
    #[serde(default, deserialize_with = "or_default")]
    country: String,
    #[serde(default, deserialize_with = "or_default")]
    avatar: String,
}

pub(super) fn first_month(
    sites: &Sites,
    name: &str,
    clock: Clock,
) -> Result<Option<Month>, SiteError> {
    let request = get(name, "/games/archives");
    let list: Archives = sites.request(Site::ChessCom, request, clock, read_json)?;
    let month = |url: &String| {
        let mut parts = url.rsplit('/');
        let (month, year) = (parts.next()?, parts.next()?);
        format!("{year}-{month}").parse().ok()
    };
    Ok(list.archives.iter().filter_map(month).min())
}

pub(super) fn month(
    sites: &Sites,
    name: &str,
    month: Month,
    hint: &Hint,
    clock: Clock,
) -> Result<MonthFetch, SiteError> {
    let mut request = get(
        name,
        &format!("/games/{:04}/{:02}", month.year, month.month),
    );
    if let Some(etag) = &hint.etag {
        request.headers.push(("If-None-Match", etag.clone()));
    }
    sites.request(Site::ChessCom, request, clock, |response| {
        if response.status == 304 {
            // unasked for, it is no empty month
            return match hint.etag {
                Some(_) => Ok(MonthFetch::NotModified),
                None => Err(SiteError::Unreadable("304 without an ETag".to_string())),
            };
        }
        let etag = response.etag.clone();
        let list: Games = read_json(response)?;
        // shortcut: variant games are skipped, as chess_api.py does; revisit if variants are wanted
        let chess = list
            .games
            .into_iter()
            .filter(|g| g.rules.as_deref().unwrap_or("chess") == "chess");
        let mut ongoing = false;
        let mut games = Vec::new();
        for game in chess {
            let Some(ended_at) = game.end_time else {
                ongoing = true;
                continue;
            };
            if !game.pgn.is_empty() && !game.url.is_empty() {
                games.push(site_game(game, month, ended_at));
            }
        }
        Ok(MonthFetch::Games {
            games,
            etag,
            ongoing,
        })
    })
}

fn site_game(game: Game, month: Month, ended_at: i64) -> SiteGame {
    let winner = if game.white.result == "win" {
        Winner::White
    } else if game.black.result == "win" {
        Winner::Black
    } else {
        Winner::Draw
    };
    let side = |colour: Colour| Side {
        name: colour.username,
        rating: colour.rating,
        ai_level: None,
    };
    SiteGame {
        site_id: game.url,
        month,
        started_ms: None,
        ended_at,
        white: side(game.white),
        black: side(game.black),
        winner,
        time_class: game.time_class,
        time_control: game.time_control,
        pgn: game.pgn,
    }
}

pub(super) fn player(sites: &Sites, name: &str, clock: Clock) -> Result<Player, SiteError> {
    let mut player = Player {
        name: name.to_string(),
        country: String::new(),
        avatar: String::new(),
    };
    let Some(name) = valid(name) else {
        return Ok(player);
    };
    match sites.request(Site::ChessCom, get(name, ""), clock, read_json::<Profile>) {
        Ok(profile) => {
            let code = profile.country.rsplit('/').next().unwrap_or_default();
            player.country = code.to_ascii_uppercase();
            player.avatar = profile.avatar;
        }
        // 410: a profile that is gone for good
        Err(SiteError::UserNotFound | SiteError::Status(410)) => {}
        Err(error) => return Err(error),
    }
    Ok(player)
}
