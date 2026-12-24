//! Lichess's public API: URLs, answers and its ratings on Chess.com's scale.
use std::io::BufRead;

use serde::Deserialize;

use super::{
    Clock, Hint, HttpRequest, HttpResponse, MonthFetch, SiteError, Sites, ok, read_json, valid,
};
use crate::dates::Month;
use crate::library::{Player, Side, Site, SiteGame, Winner};

const API: &str = "https://lichess.org/api";
const IDS_PER_REQUEST: usize = 300;

/// A Lichess rating as its equivalent on Chess.com, at least 100: a straight line per speed,
/// fitted on the table of Théophile Wallez, "What is a Lichess rating worth on Chess.com?",
/// <https://github.com/theophile-wallez/lichess-chesscom-ratings> (data CC BY 4.0, fitted 2026-10).
/// Outside the range of the table the line is an extrapolation. UltraBullet and correspondence are
/// not in it: they take the lines of bullet and of classical.
pub fn chesscom_rating(speed: &str, rating: i64) -> i64 {
    let (at_1500, slope) = match speed {
        "ultraBullet" | "bullet" => (1050.0, 1.29),
        "blitz" => (1170.0, 1.45),
        "rapid" => (1190.0, 1.33),
        // classical and correspondence, against Chess.com's rapid
        _ => (980.0, 1.88),
    };
    let chesscom: f64 = at_1500 + slope * (rating as f64 - 1500.0);
    (chesscom.round() as i64).max(100)
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct User {
    #[serde(default)]
    id: String,
    /// A closed account has none.
    created_at: Option<i64>,
    profile: Option<Profile>,
}

#[derive(Deserialize)]
struct Profile {
    flag: Option<String>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Game {
    id: String,
    variant: String,
    speed: String,
    status: String,
    created_at: i64,
    last_move_at: i64,
    players: Players,
    /// None for a draw.
    winner: Option<String>,
    #[serde(default)]
    moves: String,
    #[serde(default)]
    pgn: String,
    clock: Option<TimeControl>,
    days_per_turn: Option<i64>,
}

#[derive(Deserialize)]
struct Players {
    white: Seat,
    black: Seat,
}

/// No user and no level: an anonymous player.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Seat {
    user: Option<Name>,
    rating: Option<i64>,
    ai_level: Option<i64>,
}

#[derive(Deserialize)]
struct Name {
    name: String,
}

#[derive(Deserialize)]
struct TimeControl {
    initial: i64,
    increment: i64,
}

pub(super) fn first_month(
    sites: &Sites,
    name: &str,
    clock: Clock,
) -> Result<Option<Month>, SiteError> {
    let request = HttpRequest {
        url: format!("{API}/user/{}", name.to_ascii_lowercase()),
        headers: Vec::new(),
        body: None,
    };
    let user: User = sites.request(Site::Lichess, request, clock, read_json)?;
    Ok(user.created_at.map(|ms| Month::of(ms / 1000)))
}

/// The games started in the month, or from `since_ms` on.
pub(super) fn month(
    sites: &Sites,
    name: &str,
    month: Month,
    hint: &Hint,
    clock: Clock,
) -> Result<MonthFetch, SiteError> {
    let since = hint.since_ms.unwrap_or(month.start() * 1000);
    // the site leaves this bound out
    let until = month.next().start() * 1000;
    let request = HttpRequest {
        url: format!(
            "{API}/games/user/{}?since={since}&until={until}&pgnInJson=true&clocks=true&ongoing=true",
            name.to_ascii_lowercase()
        ),
        headers: vec![("Accept", "application/x-ndjson".to_string())],
        body: None,
    };
    sites.request(Site::Lichess, request, clock, games)
}

/// One game per line.
// shortcut: a month must arrive within the body timeout of `online.rs` (300 s), some 7,500 games at
// the 25 a second the site sends at most; ask it in parts if an account has more
fn games(response: HttpResponse) -> Result<MonthFetch, SiteError> {
    let mut games = Vec::new();
    let mut ongoing = false;
    for line in ok(response)?.body.lines() {
        let line = line.map_err(|e| SiteError::Offline(e.to_string()))?;
        if line.is_empty() {
            continue;
        }
        let game: Game =
            serde_json::from_str(&line).map_err(|e| SiteError::Unreadable(e.to_string()))?;
        if !matches!(game.variant.as_str(), "standard" | "fromPosition") {
            continue;
        }
        match game.status.as_str() {
            "created" | "started" => ongoing = true,
            "aborted" | "noStart" => {}
            _ if game.moves.is_empty() || game.pgn.is_empty() => {}
            _ => games.push(site_game(game)),
        }
    }
    Ok(MonthFetch::Games {
        games,
        etag: None,
        ongoing,
    })
}

fn site_game(game: Game) -> SiteGame {
    let side = |seat: Seat| Side {
        name: match (seat.user, seat.ai_level) {
            (Some(user), _) => user.name,
            (None, Some(level)) => format!("Stockfish livello {level}"),
            (None, None) => "Anonymous".to_string(),
        },
        rating: seat.rating,
        ai_level: seat.ai_level,
    };
    // the form Chess.com writes, which the page reads; unlimited games have neither
    let time_control = match (game.clock, game.days_per_turn) {
        (Some(clock), _) => format!("{}+{}", clock.initial, clock.increment),
        (None, Some(days)) => format!("1/{}", days * 86_400),
        (None, None) => String::new(),
    };
    SiteGame {
        site_id: game.id,
        month: Month::of(game.created_at / 1000),
        started_ms: Some(game.created_at),
        ended_at: game.last_move_at / 1000,
        white: side(game.players.white),
        black: side(game.players.black),
        winner: match game.winner.as_deref() {
            Some("white") => Winner::White,
            Some("black") => Winner::Black,
            _ => Winner::Draw,
        },
        time_class: game.speed,
        time_control,
        pgn: game.pgn,
    }
}

/// Lichess has countries and no avatars.
pub(super) fn players(
    sites: &Sites,
    names: &[String],
    clock: Clock,
) -> Result<Vec<Player>, SiteError> {
    let names = &names[..names.len().min(IDS_PER_REQUEST)];
    let ids: Vec<String> = names
        .iter()
        .filter_map(|name| valid(name))
        .map(str::to_ascii_lowercase)
        .collect();
    let mut users: Vec<User> = Vec::new();
    if !ids.is_empty() {
        let request = HttpRequest {
            url: format!("{API}/users"),
            headers: vec![("Content-Type", "text/plain".to_string())],
            body: Some(ids.join(",")),
        };
        users = sites.request(Site::Lichess, request, clock, read_json)?;
    }
    let country = |name: &str| {
        let user = users
            .iter()
            .find(|u| u.id.eq_ignore_ascii_case(name.trim()));
        let flag = user.and_then(|u| u.profile.as_ref()?.flag.as_deref());
        // "_earth", "_pirate" and the like are no country
        flag.filter(|f| !f.starts_with('_'))
            .unwrap_or_default()
            .to_string()
    };
    Ok(names
        .iter()
        .map(|name| Player {
            name: name.clone(),
            country: country(name),
            avatar: String::new(),
        })
        .collect())
}
