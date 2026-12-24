//! Step 1 of the analysis: read the PGN as python-chess 1.11.2 reads it and prepare every ply.
use std::mem;
use std::ops::ControlFlow;

use pgn_reader::{RawComment, RawTag, Reader, SanPlus, Visitor};
use serde_json::{Map, Value};
use shakmaty::fen::Fen;
use shakmaty::uci::UciMove;
use shakmaty::{CastlingMode, Chess, EnPassantMode, Move, Position, PositionError};

use crate::openings::{Book, epd};
use crate::scoring::{OPENING_MAX_PLY, detect_phase};

pub struct Ply {
    pub before: Chess,
    pub played: Move,
    pub san: String,
    pub uci: String,
    pub fen_before: String,
    pub fen_after: String,
    pub move_number: u32,
    pub color: &'static str,
    pub phase: &'static str,
    /// Seconds left after the move, unrounded, as python-chess node.clock().
    pub clock: Option<f64>,
    /// Every position up to this move is in the book.
    pub in_book: bool,
}

pub struct Game {
    /// python-chess dict(game.headers): the seven roster tags first, then the others in file order.
    pub headers: Map<String, Value>,
    pub white_elo: Option<i64>,
    pub black_elo: Option<i64>,
    pub start: Chess,
    pub start_fen: String,
    pub plies: Vec<Ply>,
    /// (eco, name) of the last named position reached while every position is in the book.
    pub opening: Option<(String, String)>,
}

/// The first game of the PGN and its main line, as python-chess read_game and game.mainline().
pub fn read_game(pgn: &str, book: &Book) -> Result<Game, String> {
    Reader::new(pgn.as_bytes())
        .read_game(&mut GameReader { book })
        // shortcut: an unterminated tag or comment is an error, while python-chess reads on to the
        // end of the PGN; upgrade if a source writes such PGNs.
        .map_err(|e| e.to_string())?
        .unwrap_or_else(|| Err("invalid or empty PGN".to_string()))
}

/// python-chess board.fen(): the en passant square only when a capture there is legal.
pub fn fen(pos: &Chess) -> String {
    Fen::from_position(pos, EnPassantMode::Legal).to_string()
}

/// python-chess 1.11.2 node.clock(): the first `[%clk h:m:s]` its CLOCK_REGEX matches,
/// `\[%clk\s(\d+):(\d+):(\d+(?:\.\d*)?)\]`; a malformed one lets the search go on.
pub fn parse_clock(comment: &str) -> Option<f64> {
    comment
        .match_indices("[%clk")
        .find_map(|(i, tag)| clock_at(&comment[i + tag.len()..]))
}

// shortcut: ASCII digits and u64 arithmetic, while Python's \d also takes other Unicode digits, its
// \s some other separators, and its ints never overflow; upgrade if a source writes non-ASCII clocks.
fn clock_at(rest: &str) -> Option<f64> {
    let digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    let (h, rest) = rest.strip_prefix(char::is_whitespace)?.split_once(':')?;
    let (m, rest) = rest.split_once(':')?;
    // the seconds hold only digits and a dot, so they end at the first ]
    let (s, _) = rest.split_once(']')?;
    let (whole, fraction) = s.split_once('.').unwrap_or((s, ""));
    if !(digits(h) && digits(m) && digits(whole) && fraction.bytes().all(|b| b.is_ascii_digit())) {
        return None;
    }
    let h_m = h
        .parse::<u64>()
        .ok()?
        .checked_mul(3600)?
        .checked_add(m.parse::<u64>().ok()?.checked_mul(60)?)?;
    Some(h_m as f64 + s.parse::<f64>().ok()?)
}

/// python-chess `int(headers.get(tag, 0)) or None`: spaces around and a sign are fine, 0 or no
/// number gives None.
pub fn parse_elo(value: Option<&str>) -> Option<i64> {
    // shortcut: Python int() also reads an underscore between digits (15_00 is 1500), other
    // Unicode digits and values beyond i64; upgrade if a source writes one of them.
    value?.trim().parse::<i64>().ok().filter(|&elo| elo != 0)
}

// Stockfish's own limits (position.cpp): past either of them it exits.
const MAX_MOVE_NUMBER: u32 = 100_000;
const MAX_HALFMOVE_CLOCK: u32 = 32_767;

fn chess960() -> Result<Chess, String> {
    Err("Chess960 is not supported".to_string())
}

/// The position of a FEN, from a PGN tag or from the app.
pub fn read_position(fen: &str) -> Result<Chess, String> {
    let invalid = || format!("invalid FEN: {fen}");
    let setup: Fen = fen.parse().map_err(|_| invalid())?;
    let clocks = setup.as_setup();
    if clocks.fullmoves.get() > MAX_MOVE_NUMBER || clocks.halfmoves > MAX_HALFMOVE_CLOCK {
        return Err(invalid());
    }
    if CastlingMode::detect(setup.as_setup()) == CastlingMode::Chess960 {
        return chess960();
    }
    // Like python-chess, castling rights without their rook drop; the parser makes move 0 move 1.
    // shortcut: other positions shakmaty rejects and python-chess accepts are errors: no king, pawns
    // on the back rank, the side not to move in check, an inconsistent en passant square
    // (4k3/8/8/8/8/8/8/4K3 w - e3 0 1, whose square python-chess drops); upgrade if a game source
    // sends set-up positions that fail here.
    setup
        .into_position(CastlingMode::Standard)
        .or_else(PositionError::ignore_invalid_castling_rights)
        .map_err(|_| invalid())
}

/// python-chess Headers.board(): the FEN tag, with or without SetUp, else the starting position.
fn start_position(headers: &Map<String, Value>) -> Result<Chess, String> {
    let tag = |name: &str| headers.get(name).and_then(Value::as_str);
    // shortcut: Chess960, named by Variant or by a castling rook off the corner, is an error while
    // python-chess plays it, and any other Variant reads as standard chess; upgrade if a game source
    // sends Chess960 or other variant games (chess_api.py drops them today).
    let variant = tag("Variant").unwrap_or("").to_lowercase();
    if [
        "chess960",
        "chess 960",
        "fischerandom",
        "fischerrandom",
        "fischer random",
    ]
    .contains(&variant.as_str())
    {
        return chess960();
    }
    tag("FEN").map_or_else(|| Ok(Chess::default()), read_position)
}

/// The ply number of the first move, which the phases count from: 1, or the move number of a FEN.
/// A position set up by hand often says move 1 whatever it holds: unless it is theory, or the
/// starting array with pieces left out (a game at odds), it counts as past the opening.
// shortcut: a middlegame set up by hand that says move 3 stays an opening for 16 plies, and an
// opening out of theory that says move 1 counts as a middlegame; tell them apart by the pieces if
// people review many such games.
fn first_ply(start: &Chess, in_book: bool) -> u32 {
    let moves = start.fullmoves().get() - 1;
    let array = Chess::default();
    let at_odds = || {
        let mut pieces = start.board().iter();
        pieces.all(|(square, piece)| array.board().piece_at(square) == Some(piece))
    };
    if moves == 0 && !in_book && !at_odds() {
        return OPENING_MAX_PLY + 1;
    }
    moves
        .saturating_mul(2)
        .saturating_add(start.turn().fold_wb(1, 2))
}

struct GameReader<'a> {
    book: &'a Book,
}

struct Movetext {
    game: Game,
    pos: Chess,
    in_book: bool,
    first_ply: u32,
    /// An illegal move ended the main line.
    ended: bool,
    /// The comments after the last move, joined as python-chess joins them.
    comment: String,
    /// The chunks of a comment that crosses a refill of pgn-reader's buffer (in a PGN over 16 KB).
    partial: Vec<u8>,
}

impl Movetext {
    /// Before the first move, at `start`.
    fn new(headers: Map<String, Value>, start: Chess, book: &Book) -> Movetext {
        let elo = |tag| parse_elo(headers.get(tag).and_then(Value::as_str));
        let (white_elo, black_elo) = (elo("WhiteElo"), elo("BlackElo"));
        let in_book = book.positions.contains(&epd(&start));
        Movetext {
            in_book,
            first_ply: first_ply(&start, in_book),
            pos: start.clone(),
            game: Game {
                headers,
                white_elo,
                black_elo,
                start_fen: fen(&start),
                start,
                plies: Vec::new(),
                opening: None,
            },
            ended: false,
            comment: String::new(),
            partial: Vec::new(),
        }
    }

    /// Adds a legal move to the main line.
    fn play(&mut self, played: Move, book: &Book) {
        let before = self.pos.clone();
        self.pos.play_unchecked(played);
        let after = epd(&self.pos);
        // Once out of theory, stays out: a transposition back is no Book (analyzer.py:700).
        self.in_book = self.in_book && book.positions.contains(&after);
        if self.in_book
            && let Some(named) = book.named.get(&after)
        {
            self.game.opening = Some(named.clone());
        }
        self.game.plies.push(Ply {
            san: SanPlus::from_move(before.clone(), played).to_string(),
            uci: played.to_uci(CastlingMode::Standard).to_string(),
            fen_before: fen(&before),
            fen_after: fen(&self.pos),
            move_number: before.fullmoves().get(),
            color: before.turn().fold_wb("white", "black"),
            phase: detect_phase(
                &before,
                self.first_ply.saturating_add(self.game.plies.len() as u32),
            ),
            clock: None,
            in_book: self.in_book,
            before,
            played,
        });
    }
}

/// A game of UCI moves from a position, its plies prepared as `read_game` prepares them: the
/// variation explorer. No headers.
pub fn game_from_moves(start_fen: &str, moves: &[String], book: &Book) -> Result<Game, String> {
    // one prefix for every refusal, so the app tells it from an engine error
    let start = read_position(start_fen)
        .map_err(|e| format!("invalid FEN: {}", e.trim_start_matches("invalid FEN: ")))?;
    let mut line = Movetext::new(Map::new(), start, book);
    for uci in moves {
        let played = uci
            .parse::<UciMove>()
            .ok()
            .and_then(|m| m.to_move(&line.pos).ok())
            .ok_or_else(|| format!("illegal move {uci} in {}", fen(&line.pos)))?;
        line.play(played, book);
    }
    Ok(line.game)
}

impl Visitor for GameReader<'_> {
    type Tags = Map<String, Value>;
    type Movetext = Movetext;
    type Output = Result<Game, String>;

    fn begin_tags(&mut self) -> ControlFlow<Self::Output, Self::Tags> {
        let roster = [
            ("Event", "?"),
            ("Site", "?"),
            ("Date", "????.??.??"),
            ("Round", "?"),
            ("White", "?"),
            ("Black", "?"),
            ("Result", "*"),
        ];
        let tags = roster.into_iter().map(|(k, v)| (k.into(), v.into()));
        ControlFlow::Continue(tags.collect())
    }

    fn tag(
        &mut self,
        tags: &mut Self::Tags,
        name: &[u8],
        value: RawTag<'_>,
    ) -> ControlFlow<Self::Output> {
        // the raw value, escapes kept, as python-chess; a repeated tag keeps its place
        tags.insert(
            String::from_utf8_lossy(name).into(),
            String::from_utf8_lossy(value.as_bytes()).into(),
        );
        ControlFlow::Continue(())
    }

    fn begin_movetext(&mut self, headers: Self::Tags) -> ControlFlow<Self::Output, Self::Movetext> {
        let start = match start_position(&headers) {
            Ok(start) => start,
            Err(e) => return ControlFlow::Break(Err(e)),
        };
        ControlFlow::Continue(Movetext::new(headers, start, self.book))
    }

    fn san(&mut self, m: &mut Self::Movetext, san_plus: SanPlus) -> ControlFlow<Self::Output> {
        if m.ended {
            return ControlFlow::Continue(());
        }
        // Like python-chess 1.11.2, the first illegal move ends the main line before itself.
        // shortcut: pgn-reader reads the movetext, not python-chess. -- and Z0 end the main line
        // here, while 0000 and @@@@ are dropped and the next move is read for the wrong side, so a
        // different game is analysed without error. Long notation (e2e4, e7-e5, Ng1f3) may read
        // differently. A line of spaces between moves ends a python-chess game and not this one,
        // and after two or more blank lines below the tags python-chess reads no moves. The result
        // after the moves does not replace a Result tag of *, and malformed tag lines read another
        // way. shakmaty's San::to_move wants the capture x to match the move and python-chess
        // ignores it, so 2. ed5 (a capture without x) or Nxf3 onto an empty square ends the main
        // line here while python-chess plays on. pgn-reader drops a SAN with junk glued on
        // (exd6e.p.) and reads the next move for the wrong side, where python-chess keeps exd6.
        // Upgrade if a game source writes null moves, long notation, such layouts, or SAN with a
        // wrong x or junk glued on.
        let Ok(played) = san_plus.san.to_move(&m.pos) else {
            m.ended = true;
            return ControlFlow::Continue(());
        };
        m.play(played, self.book);
        m.comment.clear();
        ControlFlow::Continue(())
    }

    fn partial_comment(
        &mut self,
        m: &mut Self::Movetext,
        comment: RawComment<'_>,
    ) -> ControlFlow<Self::Output> {
        m.partial.extend_from_slice(comment.as_bytes());
        ControlFlow::Continue(())
    }

    fn comment(
        &mut self,
        m: &mut Self::Movetext,
        comment: RawComment<'_>,
    ) -> ControlFlow<Self::Output> {
        m.partial.extend_from_slice(comment.as_bytes());
        let raw = mem::take(&mut m.partial);
        // a comment before the first move belongs to the game; after an illegal move, to nothing
        if m.ended {
            return ControlFlow::Continue(());
        }
        // shortcut: after a variation that plays no move, or whose first move is illegal, the
        // comment goes to the last main-line ply and the game goes on; python-chess makes it the
        // next move's starting comment, and after an illegal first move in a variation it ends
        // the main line. Upgrade if a game source writes variations.
        let Some(ply) = m.game.plies.last_mut() else {
            return ControlFlow::Continue(());
        };
        // python-chess drops one space after { and one before }, then joins a move's comments
        // with a space, skipping the empty ones
        let text = String::from_utf8_lossy(&raw);
        let text = text.strip_prefix(' ').unwrap_or(&text);
        let text = text.strip_suffix(' ').unwrap_or(text);
        if !text.is_empty() {
            if !m.comment.is_empty() {
                m.comment.push(' ');
            }
            m.comment.push_str(text);
        }
        ply.clock = parse_clock(&m.comment);
        ControlFlow::Continue(())
    }

    fn end_game(&mut self, m: Self::Movetext) -> Self::Output {
        Ok(m.game)
    }
}
