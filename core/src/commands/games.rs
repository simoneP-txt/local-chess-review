//! The commands of the list: accounts, a month, its players, one game and the saved positions.
use std::collections::HashMap;
use std::path::PathBuf;

use serde::Serialize;

use super::reviews::{analyzed_depths, check_position};
use super::{AppError, now, open_library, stored_game};
use crate::archive;
use crate::dates::Month;
use crate::library::{Account, Library, Player, SavedPosition, Side, Site, StoredGame, Winner};
use crate::sites::{Http, Sites};

/// Each command opens its own connection to the library; the sites are one, so that requests stay
/// one at a time.
pub struct Games {
    pub library: PathBuf,
    cache: PathBuf,
    sites: Sites,
}

/// A game as the list shows it, seen by one account.
#[derive(Serialize)]
pub struct Card {
    id: i64,
    site: Site,
    ended_at: i64,
    white: String,
    black: String,
    white_ai: Option<i64>,
    black_ai: Option<i64>,
    white_rating: Option<i64>,
    black_rating: Option<i64>,
    /// None: not asked yet. Empty: the site has none. The same for the avatars.
    white_country: Option<String>,
    black_country: Option<String>,
    white_avatar: Option<String>,
    black_avatar: Option<String>,
    user_color: &'static str,
    result: &'static str,
    time_class: String,
    time_control: String,
    depths: Vec<u32>,
}

#[derive(Serialize)]
pub struct Game {
    #[serde(flatten)]
    card: Card,
    pgn: String,
}

#[derive(Serialize)]
pub struct GameList {
    site: Site,
    username: String,
    month: String,
    current_month: String,
    first_month: String,
    notice: Option<AppError>,
    games: Vec<Card>,
}

/// Country and avatar of one side.
fn profile(site: Site, side: &Side, players: &[Player]) -> (Option<String>, Option<String>) {
    // the computer and Lichess's anonymous players have no profile to ask for
    if side.ai_level.is_some() || (site == Site::Lichess && side.name == "Anonymous") {
        return (Some(String::new()), Some(String::new()));
    }
    let found = players
        .iter()
        .find(|p| p.name.eq_ignore_ascii_case(&side.name));
    (
        found.map(|p| p.country.clone()),
        found.map(|p| p.avatar.clone()),
    )
}

/// `depths` is left empty: they come from the cache.
fn card(stored: StoredGame, account: &str, players: &[Player]) -> Card {
    let (site, game) = (stored.site, stored.game);
    let (white_country, white_avatar) = profile(site, &game.white, players);
    let (black_country, black_avatar) = profile(site, &game.black, players);
    let (user_color, user_wins) = match game.black.name.eq_ignore_ascii_case(account) {
        true => ("black", Winner::Black),
        false => ("white", Winner::White),
    };
    let result = match game.winner {
        Winner::Draw => "draw",
        winner if winner == user_wins => "win",
        _ => "loss",
    };
    Card {
        id: stored.id,
        site,
        ended_at: game.ended_at,
        white: game.white.name,
        black: game.black.name,
        white_ai: game.white.ai_level,
        black_ai: game.black.ai_level,
        white_rating: game.white.rating,
        black_rating: game.black.rating,
        white_country,
        black_country,
        white_avatar,
        black_avatar,
        user_color,
        result,
        time_class: game.time_class,
        time_control: game.time_control,
        depths: Vec::new(),
    }
}

/// The saved players of these games, each asked once.
fn saved_players(
    library: &Library,
    site: Site,
    games: &[StoredGame],
) -> Result<Vec<Player>, AppError> {
    let names: HashMap<String, &String> = games
        .iter()
        .flat_map(|g| [&g.game.white.name, &g.game.black.name])
        .map(|name| (name.to_ascii_lowercase(), name))
        .collect();
    let names: Vec<String> = names.into_values().cloned().collect();
    library.players(site, &names).map_err(AppError::storage)
}

/// A failed month of a known account says which months there are: the saved ones stay reachable.
fn with_months(mut error: AppError, account: Option<Account>, current: Month) -> AppError {
    if let Some(first) = account.and_then(|a| a.first_month) {
        error.params["first_month"] = first.to_string().into();
        error.params["current_month"] = current.to_string().into();
    }
    error
}

impl Games {
    pub fn new(library: PathBuf, cache: PathBuf, http: Box<dyn Http>) -> Games {
        Games {
            library,
            cache,
            sites: Sites::new(http),
        }
    }

    pub fn recent_accounts(&self) -> Result<Vec<Account>, AppError> {
        open_library(&self.library)?
            .recent_accounts()
            .map_err(AppError::storage)
    }

    pub fn forget_account(&self, site: Site, name: &str) -> Result<(), AppError> {
        open_library(&self.library)?
            .forget_account(site, name)
            .map_err(AppError::storage)
    }

    pub fn games(
        &self,
        site: Site,
        username: String,
        month: Option<String>,
        saved: bool,
    ) -> Result<GameList, AppError> {
        let month: Option<Month> = month
            .map(|m| m.parse())
            .transpose()
            .map_err(AppError::storage)?;
        let mut library = open_library(&self.library)?;
        let now = now();
        let list = match archive::month_games(
            &mut library,
            &self.sites,
            site,
            &username,
            month,
            saved,
            now,
        ) {
            Ok(list) => list,
            Err(error) => {
                let account = library.account(site, username.trim()).ok().flatten();
                return Err(with_months(error.into(), account, Month::of(now)));
            }
        };
        // the name as the site writes it
        let account = library.account(site, username.trim());
        let username = account
            .map_err(AppError::storage)?
            .map_or(username, |a| a.name);
        let players = saved_players(&library, site, &list.games)?;
        let mut depths = analyzed_depths(&self.cache, &list.games);
        Ok(GameList {
            site,
            month: list.month.to_string(),
            current_month: list.current.to_string(),
            first_month: list.first.to_string(),
            notice: list.notice.map(AppError::from),
            games: list
                .games
                .into_iter()
                .map(|game| Card {
                    depths: depths.remove(&game.id).unwrap_or_default(),
                    ..card(game, &username, &players)
                })
                .collect(),
            username,
        })
    }

    /// Countries and avatars of the first of `names` that fit in one request, saved for next time.
    pub fn players(&self, site: Site, names: &[String]) -> Result<Vec<Player>, AppError> {
        let players = self.sites.players(site, names, now())?;
        open_library(&self.library)?
            .save_players(site, &players)
            .map_err(AppError::storage)?;
        Ok(players)
    }

    pub fn game(&self, id: i64, account: &str) -> Result<Game, AppError> {
        let library = open_library(&self.library)?;
        let stored = stored_game(&library, id)?;
        let games = std::slice::from_ref(&stored);
        let players = saved_players(&library, stored.site, games)?;
        let mut depths = analyzed_depths(&self.cache, games);
        Ok(Game {
            pgn: stored.game.pgn.clone(),
            card: Card {
                depths: depths.remove(&id).unwrap_or_default(),
                ..card(stored, account, &players)
            },
        })
    }

    pub fn positions(&self) -> Result<Vec<SavedPosition>, AppError> {
        open_library(&self.library)?
            .positions()
            .map_err(AppError::storage)
    }

    pub fn save_position(
        &self,
        name: &str,
        fen: &str,
        black_view: bool,
    ) -> Result<Vec<SavedPosition>, AppError> {
        check_position(fen, &[])?;
        let mut library = open_library(&self.library)?;
        library
            .save_position(name, fen, black_view, now())
            .map_err(AppError::storage)?;
        library.positions().map_err(AppError::storage)
    }

    pub fn delete_position(&self, id: i64) -> Result<Vec<SavedPosition>, AppError> {
        let mut library = open_library(&self.library)?;
        library.delete_position(id).map_err(AppError::storage)?;
        library.positions().map_err(AppError::storage)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    use crate::library::{Side, SiteGame, Winner};
    use crate::sites::online::UreqHttp;

    fn game(site: Site, white: &str, black: &str, winner: Winner) -> StoredGame {
        let side = |name: &str| Side {
            name: name.to_string(),
            rating: Some(1500),
            ai_level: None,
        };
        StoredGame {
            id: 1,
            site,
            game: SiteGame {
                site_id: "g1".to_string(),
                month: "2026-12".parse().unwrap(),
                started_ms: None,
                ended_at: 1,
                white: side(white),
                black: side(black),
                winner,
                time_class: "blitz".to_string(),
                time_control: "180".to_string(),
                pgn: "1. e4".to_string(),
            },
        }
    }

    #[test]
    fn test_a_known_account_keeps_its_months_when_one_fails() {
        let account = |first_month: Option<&str>| Account {
            site: Site::ChessCom,
            name: "alpha".to_string(),
            first_month: first_month.map(|m| m.parse().unwrap()),
        };
        let params = |account| {
            let error = AppError::new("error.offline", json!({}));
            with_months(error, account, "2026-12".parse().unwrap()).params
        };
        assert_eq!(
            params(Some(account(Some("2026-10")))),
            json!({ "first_month": "2026-10", "current_month": "2026-12" })
        );
        assert_eq!(params(Some(account(None))), json!({}));
        assert_eq!(params(None), json!({}));
    }

    #[test]
    fn test_only_a_position_the_explorer_takes_is_saved() {
        let dir = std::env::temp_dir().join(format!("positions-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let games = Games::new(
            dir.join("library.db"),
            dir.join("cache.db"),
            Box::new(UreqHttp::new()),
        );
        // no black king
        let refused = games.save_position("bad", "8/8/8/8/8/8/8/4K3 w - - 0 1", false);
        let error = serde_json::to_value(refused.unwrap_err()).unwrap();
        assert_eq!(error["key"], "error.invalid_position");
        assert!(
            open_library(&games.library)
                .unwrap()
                .positions()
                .unwrap()
                .is_empty()
        );
        let saved = games
            .save_position("kings", "4k3/8/8/8/8/8/8/4K3 w - - 0 1", true)
            .unwrap();
        assert_eq!((saved.len(), saved[0].black_view), (1, true));
    }

    #[test]
    fn test_card_is_seen_by_the_account() {
        let stored = game(Site::ChessCom, "Alpha", "beta", Winner::White);
        let seen = |account: &str| {
            let card = card(stored.clone(), account, &[]);
            (card.user_color, card.result)
        };
        assert_eq!(seen("alpha"), ("white", "win"));
        assert_eq!(seen("Beta"), ("black", "loss"));
        let drawn = game(Site::ChessCom, "alpha", "beta", Winner::Draw);
        assert_eq!(card(drawn, "beta", &[]).result, "draw");
    }

    #[test]
    fn test_card_knows_only_the_saved_players() {
        let players = [Player {
            name: "BETA".to_string(),
            country: "IT".to_string(),
            avatar: String::new(),
        }];
        let stored = game(Site::ChessCom, "alpha", "beta", Winner::Black);
        let card = card(stored, "alpha", &players);
        assert_eq!((card.white_country, card.white_avatar), (None, None));
        assert_eq!(card.black_country.as_deref(), Some("IT"));
        assert_eq!(card.black_avatar.as_deref(), Some(""));
    }

    #[test]
    fn test_a_side_without_a_profile_is_not_asked_for() {
        let mut stored = game(
            Site::Lichess,
            "Stockfish livello 3",
            "Anonymous",
            Winner::Draw,
        );
        stored.game.white.ai_level = Some(3);
        let card = card(stored, "alpha", &[]);
        assert_eq!(card.white_ai, Some(3));
        assert_eq!(card.white_country.as_deref(), Some(""));
        assert_eq!(card.black_country.as_deref(), Some(""));
    }
}
