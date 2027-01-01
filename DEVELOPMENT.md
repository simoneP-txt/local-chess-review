# Development

Chess Review is an app for Windows and Android: the shell and the pages are in `app/`
([The app](#the-app)), the analysis in `core/` ([Rust analysis core](#rust-analysis-core)), its website in
`site/` ([The website](#the-website)). `web/` makes the same app run in a browser ([The web-app](#the-web-app)).
The Python files are tools: they fetch Stockfish and the puzzles, and keep
[the analyzer the core started from](#the-python-analyzer) with its recorded games.

All the code of the app is here, and GitHub builds the packages from it: [Check a package](#check-a-package)
says how to make sure of it.

---

## The Python analyzer

`analyzer.py` and `openings.py` are the analysis of the first version of the project, a web
app that is now only in the `v1.0.0` tag. The core was ported from them and then calibrated:
[Calibrated rules](#calibrated-rules) lists the differences. They stay because they wrote the
analyses of the recorded [fixtures](#recording-the-fixtures).

Stockfish searches every position of the game once, at the chosen depth,
with two lines (`multipv=2`): the search of a position judges the move
that reached it and the move played from it.

- **Win Probability (WP)**: centipawns go through the Lichess sigmoid,
  `WP = 1 / (1 + exp(-0.00368208 * cp))`, from the mover's side. A mate
  counts as 1 or 0, and the side that has just given mate gets 1.
- **Base class**, from the drop between the WP of Stockfish's best line and
  the WP after the move: *Best* for Stockfish's move or no drop, then
  *Excellent* below 0.02, *Good* below 0.05, *Inaccuracy* below 0.10,
  *Mistake* below 0.20, *Blunder* from 0.20.
- **Special classes**, checked in this order:
  - *Brilliant*: Stockfish's best move gives up a piece worth at least 3
    (the moved one or another left en prise) for a net loss of 2 or more by
    static exchange evaluation; the second line is at least 0.10 worse; WP
    is at most 0.85 before, at least 0.55 after and drops 0.02 at most; no
    forced mate follows.
  - *Great*: after an opponent's mistake or blunder that was not
    Stockfish's first line, a best or excellent move, not the only legal
    one, takes the mover from under 0.40 before that error to over 0.50.
    Or: Stockfish's best move, with a second line at least 0.20 worse.
  - *Book*: every position from the start up to the move is in the Lichess
    openings database (`data/chess-openings/`). A theory move the engine
    rates a mistake or a blunder keeps that class.
  - *Miss*: after an opponent's blunder, a move that is neither best nor
    excellent.
- **Accuracy**: Lichess's game accuracy (lila's `AccuracyPercent`), ported
  one to one, on the win% of every position.
- **Performance Elo**: accuracy through a piecewise linear curve (50% gives
  350, 75% gives 1400, 100% gives 2900), capped at the player's rating plus
  1500.
- **Opening**: the analysis returns the ECO code and name of the last named
  position the game reached in theory.

---

## Setup

What the builds use. Other versions may work, but these made the packages:

| | Version | For |
| --- | --- | --- |
| Python | 3.11 or later | the scripts |
| Rust | 1.100.0 | all: `rust-toolchain.toml` makes [rustup](https://rustup.rs/) install it |
| Visual Studio Build Tools, "Desktop development with C++" | 2022 or 2026 | Windows |
| Node.js | 24.22.1 | all: the Tauri command line |
| JDK | 21 | Android |
| Android SDK | platform 37 | Android |
| Android NDK | 29.0.14206865 | Android |

On Windows the Android build also needs the Developer Mode of the system settings: Tauri makes a symbolic link.

### 1. Python and dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Stockfish

```powershell
python scripts\fetch_stockfish.py windows
```

Downloads the official program of Stockfish 19 from its release on GitHub, checks its SHA-256 and puts it in
`engine/stockfish.exe`, where the Windows build of the app, the tests and the `analyze` command look for it. It is a
universal one: it picks the best instructions for the CPU.

### 3. Lichess puzzle database

Nothing to do: `engine/puzzles.db`, the puzzles of the app, is in the repository (~19 MiB, at most 5000 puzzles per
100-point rating band). Lichess changes its database over time, so the same file could not be made again later. To make
a newer one, or to compare it with the one of Lichess:

```powershell
python scripts\download_puzzles.py
```

Downloads ~250 MB compressed from `database.lichess.org`, filters in
streaming.

To shrink an existing DB without re-downloading (`--per-band 3000` gives
~11 MiB; 5000 or more removes nothing from a downloaded DB):

```powershell
python scripts\trim_puzzles.py --per-band 3000
```

---

## Tests and baseline

Install the dev dependencies and the test browsers once, then run the tests
from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium firefox webkit
.\.venv\Scripts\python.exe -m pytest
```

The browser tests are those of the app's pages, in `tests/ui/`, of the website, in `tests/site/`, and of the web-app, in `tests/web/`; they skip
without Playwright, and the website's also skip the browsers that are not installed.

`scripts/baseline.py` measures the analyzer before any change to it. Run it
from the project root with `.\.venv\Scripts\python.exe scripts\baseline.py <command>`:

- `fetch <username> <id>...` — downloads the PGNs of the given games from the
  public API into `tests/fixtures/`. Use it to add games.
- `fixtures [--clear] [--out <dir>] [id...]` — runs Stockfish on the fixture
  games (depth 15, one thread), records every engine answer to
  `<id>.engine.json` and writes the analyzer output to `<id>.analysis.json`, in
  `tests/fixtures/` or in `<dir>`. `--clear` empties the engine memory before
  every search, as in the stored fixtures. Slow: it needs the real engine.
- `engine-diff <dir A> <dir B> [id...]` — compares the recorded answers of two
  folders (score, moves of the line, nodes), prints the first difference of each
  game and ends with `<equal>/<total> equal`. Without ids it compares only the
  games present in both folders, so check the total too. It exits with code 1
  unless every game is equal.
- `replay [id...]` — reruns the analyzer on the recorded engine answers (no
  Stockfish needed), prints every move whose class changed and every game
  whose accuracy changed, and overwrites `<id>.analysis.json`. Use it after
  editing `analyzer.py`.
- `diff <dir> [id...]` — compares each `tests/fixtures/<id>.analysis.json` with
  the file of the same name in `<dir>` (without ids, every game that has one in
  both folders): prints per game the moves whose class changed and the old and
  new accuracy, then the totals. Writes nothing. Use it to measure a change
  against an older copy of the fixtures.
- `timing --power rete|batteria --label <label> [--threads <n>]` — analyzes all
  fixtures twice with the real engine (2 threads by default) and writes seconds
  per ply, engine share and run-to-run noise to
  `docs/measurements/<date>-tempi-<label>.md`. Run it only with the PC idle and
  on AC power; it takes about an hour.

`timing` never overwrites a measurement: if the file exists it stops and asks
for another label (e.g. `fase1`). The report goes to `docs/measurements/`,
which is not tracked.

### Layout of `tests/`

- `engine_replay.py` — records Stockfish answers and replays them in place of
  the engine, so tests need no `stockfish.exe`.
- `test_analyzer.py`, `test_accuracy.py`, `test_engine_replay.py`,
  `test_baseline.py` — unit tests, always run. `test_accuracy.py` holds
  lila's own accuracy test cases and two series computed by hand.
- `test_openings.py` — `openings.book()` on the real TSVs, and the Book and
  `result["opening"]` through `analyze_pgn` with a scripted engine. Needs no
  engine; always runs.
- `test_puzzles_db.py` — `engine/puzzles.db`, opened read only: columns, at
  least one row, an even number of plies, ratings in 400-2800, legal solutions (the
  slowest test). `trim_puzzles.trim` on a
  temporary DB, and `download_puzzles.stream_csv` and `main` on a fake
  download (a failed one keeps the old DB), always run.
- `test_chess_api.py` — `get_current_month_games` on a stubbed archive, with
  no network request: it skips the variant games. Always runs.
- `test_fetch_stockfish.py` — `fetch_stockfish.py` on a fake download,
  with no network request. Always runs.
- `test_apk.py` — `apk.py` on small invented APKs. Always runs.
- `test_workflows.py` — the actions of `.github/workflows/` have a fixed version, and the packages
  the names the website leads to. Always runs.
- `test_licenses.py` — `app/ui/licenses.txt` holds the credits, the two GNU licenses and
  the crate versions of `Cargo.lock`. Always runs.
- `test_site_version.py` — `site_version.py` on invented answers of GitHub. Always runs.
- `test_web_app.py` — the files of the puzzles, and what `web/js` writes again from the Rust code. Always runs.
- `test_fixtures.py` — checks the stored fixtures; skipped when `tests/fixtures/`
  is missing.
- `fixtures/` — local only (git-ignored). Per game: `<id>.pgn` (public API),
  `<id>.engine.json` (every recorded Stockfish answer), `<id>.analysis.json`
  (analyzer output).

On a fresh clone the folder is missing, so the test above is skipped.
You can rebuild the fixtures with `fetch` and `fixtures --clear`, but they match
the stored baseline only with the `analyzer.py`, `openings.py` and TSVs
(`data/chess-openings/`) it was recorded with.

### Recording the fixtures

The Rust core records the stored engine answers with the engine memory emptied
before every search (`ucinewgame`). An answer then depends on the position, the
moves before it and the search settings, and not on the searches that came
before, so the number of engines does not change it. To record the set again:

```powershell
# 1. keep the current set (138 files for 46 games) under a <name> not used yet; tests/fixtures-*/ is git-ignored
Copy-Item tests\fixtures tests\fixtures-<name> -Recurse
# 2. record into a new folder, then take its engine answers
cargo run --release --manifest-path core/Cargo.toml --bin analyze -- --pgn-dir tests/fixtures --out tests/fixtures-live --record --engines 4
Copy-Item tests\fixtures-live\*.engine.json tests\fixtures
# 3. python-chess must get the same answers from the same engine
.\.venv\Scripts\python.exe scripts\baseline.py fixtures --clear --out tests\fixtures-pyclear
.\.venv\Scripts\python.exe scripts\baseline.py engine-diff tests\fixtures tests\fixtures-pyclear
# 4. rewrite the Python analyses
.\.venv\Scripts\python.exe scripts\baseline.py replay
```

Step 3 must end with `46/46 equal`. `analyze --record` never replaces an
`engine.json`: start from an empty output folder. `tests/fixtures-phase1/` is the
set from before this protocol, recorded with the engine memory kept from one
search to the next; `baseline.py diff tests\fixtures-phase1` shows what changed.

### `docs/measurements/`

One Markdown file per measurement, named `<date>-<topic>-<label>.md`. The
header lists the date, the hardware and the Stockfish version it was taken
with.

---

## The app

`app/` is the Windows and Android app: a [Tauri 2](https://v2.tauri.app/) shell around `core/`. The pages are
plain HTML, CSS and JavaScript with no bundler, and everything they need is in the package, so without a network
only the avatars are missing.

```text
app/
├── package.json, package-lock.json  # the Tauri command line (npm ci)
├── notices.txt             # the credits written by hand, first part of ui/licenses.txt
├── ui/                     # the pages, served as they are
│   ├── index.html          # the games: account, months, list, last review
│   ├── review.html         # waiting, puzzles, summary, move by move, free board
│   ├── licenses.txt        # written by scripts/licenses.py
│   ├── css/
│   │   ├── app.css         # colours of the two themes, type, components, bar and panels
│   │   └── ...             # one file for the games and for each part of review.html
│   ├── js/
│   │   ├── theme.js        # theme and Android's text size, before the page is drawn
│   │   ├── i18n.js         # LANGS, the language of the first time, t(), setLang()
│   │   ├── lang/           # the texts, one file for each language
│   │   ├── core.js         # invoke(), error texts, back button, names, flags, avatars
│   │   ├── icons.js        # icons and the tags of the classes
│   │   ├── shell.js        # bar, drawer, panels, engine, credits, window buttons
│   │   ├── index.js        # the games
│   │   ├── review.js       # what review.html opens, and the way from one screen to another
│   │   ├── board.js        # the board one plays on
│   │   ├── chessground.js  # makes the Chessground module a global
│   │   └── puzzle.js, waiting.js, summary.js, trend.js, moves.js, editor.js
│   ├── img/                # our own pieces and the squares of the board, in SVG
│   └── vendor/             # chess.js, Chessground, fonts, flags: VENDOR.md has source, licence, hash
└── src-tauri/
    ├── src/
    │   ├── lib.rs          # setup, list of the commands
    │   ├── games.rs        # the commands of games and saved positions: the core answers them (commands.rs)
    │   ├── review.rs       # the engines: analyze, explore, their limits; settings, saved reviews, puzzles
    │   ├── release.rs      # the latest version, and the way to the website
    │   └── crash.rs        # the report of a crash, and the feedback
    ├── tauri.conf.json     # window, Content Security Policy, version
    ├── tauri.windows.conf.json  # NSIS installer, stockfish.exe and puzzles.db next to the app
    ├── capabilities/, icons/, build.rs, stockfish-license.txt
    └── gen/android/        # Gradle project, tracked: MainActivity.kt, manifest, signing
```

### How it works

- The page calls a command with `invoke(name, args)` (`core.js`); `review.rs` and `games.rs` answer off the window's
  thread. An error is `{key, params}` and the page translates it.
- `games(site, username, month, saved)` gives one month of an account; `saved` (coming back from a review) takes a month
  already in the library without asking the site. `core/src/archive.rs` decides whether to ask the site:
  a past month that can no longer change is never asked again, the current one is downloaded again when there is a
  network. `core/src/sites/` holds one module per game site: one request at a time, a minute of rest after a 429, no
  key or login. The list shows the rating of the site; for a Lichess game the analysis converts it to the scale it was
  calibrated on (`sites/lichess.rs`).
- `game_details(ids)` gives the opening and the accuracy of games of the list, asked after it, ten at a time: the
  opening from the PGN, the accuracy from the deepest saved review, `null` without one. An unknown id is left out, and
  this reading does not count as use for the limit of the cache.
- `engine_limits()` gives what the engine panel offers: cores, range and default of the engines and of the depth, the
  Stockfish version, and the error of the last start that failed, or `null`.
- `analyze(id, depth, onProgress)` runs `live::analyze_game` on the pool of engines. The channel says the step, the
  positions done, and in a `ply` step each move as soon as its class is final, in game order: `move_number`, `color`,
  `san`, `classification`, `eval_white_cp`. Every answer goes to the cache at once, so a cancelled analysis starts
  again from there.
  `saved_review(id)` rebuilds the deepest review from the cache without an engine. A new analysis, or opening
  another screen, cancels the running one. If the cache fails the review still ends, and the page says it was not
  saved.
- `explore(startFen, moves, ratings, depth)` gives the last tried move the class it would have in the game. The
  moves tried have their own depth (`explore_depth`). Exploring the free board is the screen of the moves, with a
  composed position and no game.
- `puzzle()` gives a puzzle never seen, rated from 200 points below the player's puzzle Elo to 100 above, or nothing until
  `start_puzzles(elo)` sets the first level. `save_puzzle(id, result)` moves the Elo (`core/src/puzzle_elo.rs`): Glicko-1
  against the rating of the puzzle, with up to double the points for speed, a share of the loss given back for the moves
  that were right, and at most 40 points a puzzle. It answers the new Elo, the `change` and how much of it is the
  bonus for `speed`. The page calls it once per puzzle, at the first of: solved, a wrong move, a hint. The clock of the
  card shows the time that counts. The same card is on the waiting screen and, alone, behind "Puzzles" in the menu.
- While the engines search, nothing on the waiting screen moves but the puzzle: its board, its clock, which writes once a
  second, and the points of a solved one. On a phone the drawing takes cores from them.
- The engines start with the first search and stay on until the app closes. On Windows they are `stockfish.exe`
  processes, on Android they are linked in. By default they are 80% of the cores on a PC and half on a phone.
- `new_version(ask)` gives a version newer than this one, or `null`: the one the app already knows or, with `ask`, after
  reading `version.json` of the website, at most every ten minutes. The list asks for the first and shows a notice above
  itself. Then, without waiting, it asks for the second, and again when the app comes back to the front: a notice that
  comes late goes to the bottom of the window, so that nothing moves.
- After a crash, the next start offers to report it, once. A panic leaves a line in `crash.txt`, which a normal end takes
  away; on Android the system says why the app ended (`lastExit()`) and has the last word. `report_crash(lang, system,
  error)` opens a [Tally](https://tally.so/) form in the browser, one for each language (`CRASH` in
  `crash.rs`), with version, system and error. What follows the first path of an error is cut: it may hold a name.
  Tally gets the three values as soon as the form opens: the panel says so and links to the "Privacy" part of the
  website.
- `give_feedback(lang, system)` opens the form for the feedback (`FEEDBACK` in `crash.rs`) with version and system. Its button
  is the last of the drawer and of the settings and, where there is no drawer, of the list of games. The website leads to
  the same form without the two values.

### The pages

`index.html` is the list of games. `review.html` is everything else, one `<section class="screen">` per screen
(waiting, puzzles, summary, moves, free board), and `showScreen()` shows one. The scripts are classic `defer` scripts
that share their globals; each screen has a script of its own.

- **Board.** `createBoard()` (`board.js`) wraps [Chessground](https://github.com/lichess-org/chessground), an ES
  module, and adds the arrow, the tag of the class, the hint of a puzzle and the choice of the promotion. chess.js
  knows the rules. The free board composes through Chessground itself (`ground`) and lays a button on each square for
  the keyboard and the screen reader.
- **Animations.** A piece slides for one move, on or back; after a jump the position is there at once. `played` in
  `show()` says that the last move has just been made: the piece it took breaks, and at a mate the king falls. The king
  lies whenever a mate is on the board. `mark()` takes the `effect` of a great or brilliant move: a ring if it took a
  piece, else a jump with sparks. A tried move gets its effect together with its class. The next position ends them
  all, and with the system's reduced motion nothing moves. The points won with a puzzle fly to the Elo and join it, first
  those of the solution and then the bonus (`joinPoints()` in `puzzle.js`), unless the next puzzle ends the flight.
- **Moves that play.** The play button of the review goes on by itself, a move a second (`goToPly(ply, true)`), and stops at
  the classes of `STOPS`: from inaccuracy down and from great up, of both players. Whatever else one presses is a pause.
- **Themes.** The colours are variables of `app.css`, a set for light and one for dark; the board and the classes are
  the same in both. `theme.js` writes `data-theme` on `<html>` before the first paint; the choice is Light, the
  default, Dark or System.
- **Sizes.** The window decides the layout, on any device. Lengths are in `rem`, and above 1900 px of width the text
  grows. The CSS files share these media queries:

  | Window | Query | Board screens |
  | --- | --- | --- |
  | A | `(max-aspect-ratio: 1/1)` | one column |
  | B | `(aspect-ratio > 1)` | board at the left |
  | C | B, at least 700 × 520 | also the evaluation bar, the players and the list of moves |
  | D | B, at least 940 × 660 | also the whole bar and the commands in the comment |
  | E | B, at least 1400 × 820 | three columns |

  The list and the summary scroll down, and put their parts side by side from 1040 px of width. The waiting screen,
  the moves and the free board do not scroll.
- **Bar.** `shell.js` builds it on both pages. It is whole in D and E; elsewhere it has ☰, which opens a drawer, or
  in a game the back arrow, and the summary and the moves add ⋯.
- **Windows.** The window has no frame: the page draws minimize, maximize and close,
  `tauri-plugin-snap-layout` gives the maximize button the snap layouts of Windows 11, and the empty parts of the bar
  move the window. It starts at 1440 × 900, or as large as the screen allows, shrinks to 320 × 400 and stays hidden
  until the first page is drawn.
- **Android.** `MainActivity.kt` gives the pages `window.android`: `setTheme()` paints the system bars and keeps the
  choice for the next start, `fontScale()` is the system's text size, by which `theme.js` enlarges the whole page,
  down to 320 points of width, `system()` and `lastExit()` are for the report of a crash, and `leave()` sends the app to
  the background when one goes back from the list. A phone stays upright; 600 dp or more on the short side turns, also
  when a foldable opens. The WebView sends no usage data to Google (`MetricsOptOut` in the manifest).
- **Language.** Italian, English, Spanish, French and German (`LANGS` in `i18n.js`). The first time the app takes the first
  language of the device that it has, else English. Italian and English have a button each; the third one opens the list of
  the others (`#lang-dialog`). `setLang()` translates the page where it is and sends `langchange`, so the move, the tried
  moves, the puzzle and the analysis stay. Moves are written with figurines, and the screen reader gets the name of the piece.
- **Memory.** `localStorage` keeps language, theme, the best arrow on or off, the last review and that the panel of the
  first time (`welcome()` in `index.js`, about depth and engines) was seen; `sessionStorage` what `review.html` opens
  (game, puzzles or free board), the list to come back to and the position of the free board.

### Where the data is

| | Windows | Android |
| --- | --- | --- |
| Folder | `%LOCALAPPDATA%\org.localchessreview.chessreview` | the private folder of the app, left out of the system backup |
| `library.db` | games, months, players, accounts, settings, saved positions, puzzle history | same |
| `cache.db` | engine answers and the list of analyzed games | same |
| Stockfish, puzzles | files next to the app | inside the APK |

`library.db` has numbered steps (`MIGRATIONS` in `core/src/library.rs`): add a step, never change one that shipped. A
file from a newer version of the app is refused. Installing a new version over the old one keeps the data;
uninstalling on Windows keeps it unless you tick the box.

### Build

For both: the tools of "Setup", and `npm ci` in `app/`.

Windows, with `engine\stockfish.exe` in place:

```powershell
cd app
npx tauri build                # installer in src-tauri\target\release\bundle\nsis\
npx tauri build --no-bundle    # only src-tauri\target\release\chess-review.exe
```

Android, only `arm64-v8a`: the Stockfish sources and the four compiler variables of "Android build" below, plus
`ANDROID_HOME`, `NDK_HOME` and `JAVA_HOME`. The first build downloads Gradle.

```powershell
cd app
npx tauri android build --apk --target aarch64
# src-tauri\gen\android\app\build\outputs\apk\universal\release\app-universal-release.apk
```

The release APK is signed with the key named in `app/src-tauri/gen/android/keystore.properties` (`storeFile`,
`storePassword`, `keyAlias`, `keyPassword`), which is git-ignored; without that file the debug key signs. Android
updates an app only if the key is the same: without the key, a new version means uninstalling the old one and losing
its data.

Rust writes the paths of the sources in the program, and with them the Windows user name of who builds it: do not give
others a package of your PC. Those to publish are built by GitHub.

### Release

1. Write the new version in `app/src-tauri/tauri.conf.json`, `Cargo.toml` and `Cargo.lock`, and raise
   `bundle.android.versionCode` in `tauri.conf.json` by one: Android refuses a lower number than the one installed.
2. If `Cargo.lock` changed, run `python scripts\licenses.py`: it writes `app/ui/licenses.txt`, the text behind "Credits
   and licenses" in the app. The part written by hand is `app/notices.txt`.
3. Run the tests and bring the code into `main`.
4. Push a tag like `v2.0.0`: the "Packages" action (`.github/workflows/packages.yml`) builds both packages from it and
   attests them. A tag like `v2.0.0-beta.1` gives a version to try, with that number.
5. Take the two files from the page of the run and sign the Android one with the key of the app, which never leaves the
   PC of the developer:

   ```powershell
   python scripts\apk.py sign chess-review-android-github.zip chess-review-android.apk
   ```

6. Try both packages.
7. Draft a GitHub release on that tag, as the latest one and not as a pre-release, with three files:
   `chess-review-windows.exe`, `chess-review-android.apk` and `chess-review-android-github.zip`. The buttons of the
   website lead to the first two names. Then publish it: from that moment nobody can change the files or the tag
   (immutable releases, in the settings of the repository).
8. Run the "Site" action **at once** (see "The website"). Until it ends the buttons already give the new files, but the
   page shows the old version and fingerprints, and the app does not know that there is a new version.

### Check a package

GitHub builds the packages on its own machines, from the code of the tag, and signs a statement that ties each file to
the commit and to the steps that made it. With the [GitHub command line](https://cli.github.com/) and Python:

```powershell
gh attestation verify chess-review-windows.exe --repo simoneP-txt/local-chess-review --source-ref refs/tags/v2.0.0
gh attestation verify chess-review-android-github.zip --repo simoneP-txt/local-chess-review --source-ref refs/tags/v2.0.0
python scripts\apk.py check chess-review-android-github.zip chess-review-android.apk
```

`v2.0.0` is the tag of the release you took them from. The third line is for the Android app. The zip holds the package as GitHub built it, and the one to install is the same
with the signature of the app, added on the developer's PC because Android asks for the same key at every update. The
command says if anything else has changed, not whose the signature is: `apksigner verify --print-certs` shows the
certificate of the key, which must have this SHA-256: `016ba435da1d94cfde79cb258df18993bf1b80acb483a5e2346207899d6e1d1a`.

This proves where a file comes from, not that the code is harmless: for that there is the code. The places to start
from:

- **Network:** `core/src/sites/online.rs` is the only code that makes requests, for the games (`sites.rs`) and for the
  latest version (`release.rs`). The pages can only load pictures of the players (`csp` in `tauri.conf.json`).
- **Third parties:** `app/ui/vendor/VENDOR.md` and `scripts/fetch_stockfish.py` have the source and the SHA-256 of each
  file, `Cargo.lock` and `package-lock.json` those of the libraries. The Android libraries that Gradle takes and the
  Python packages of the scripts have a fixed version, but no hash.
- **Your own build** gives the same files as the package, but for the program itself (`chess-review.exe` in the
  installer, `libchess_review_lib.so` in the APK), where the folder of the build leaves small differences.

Three things are not in the repository: the key that signs the Android app, the working notes, and the games of real
people used for the tests, with the reference reviews behind the [calibrated rules](#calibrated-rules).

### License

The project is under the GPL 3 or later (`LICENSE`), as Stockfish and `shakmaty` ask. The accuracy comes from lila and
is under the AGPL 3 or later (`core/LICENSE-AGPL.txt`): `core/src/accuracy.rs`, the same functions of `analyzer.py`, and
their tests with lila's cases. So do the names of the puzzle themes and the basic chess words in `es.js`, `fr.js` and `de.js`
of `app/ui/js/lang/`. The GPL allows the two in one program. A new dependency needs a license that the GPL 3
accepts.

### Tests

```powershell
cargo test --manifest-path app/src-tauri/Cargo.toml          # the commands; one test needs engine\stockfish.exe
.\.venv\Scripts\python.exe -m pytest tests/ui -q             # the pages in Chromium, on a fake core
```

With `UI_BROWSER` set to `webkit` the pages open in the engine of Safari, for the web-app; the tests that need the
developer tools of Chromium skip. With `UI_LANG` set to `es`, `fr` or `de` the tests that measure the layout take that
language instead of Italian and English.

`tests/ui/` serves `app/ui/` with Playwright and puts `fake_core.js` in the place of `window.__TAURI__`. A test sets
the answers in `fake.answers[command]`: a value, a function of the arguments that returns one or raises `CoreError`,
or `HOLD` for an answer the test gives later.

- `layout.py`: `check(page)` lists what is broken at the present size: something cut, covered or out of the window,
  text under 14 px (12 for coordinates), a target under 48 px (36 in the low and narrow windows). `SIZES` has fifteen
  windows from 320 × 402 to 1440 × 900, and `test_sizes_*.py` check the screens at them.
- `test_contrast.py`: the colours of both themes, 4.5:1 for text and 3:1 for the other elements, with the accepted
  exceptions listed.
- `test_texts.py`: the languages have the same keys, and each one is used. It needs no browser.
- `test_commands.py`: every command the pages call is in the list of `lib.rs`. It needs no browser.
- `test_pages_offline.py`: a page that asks for something outside the package, avatars excepted, fails, and so does a
  change to a file of `vendor/`.

---

## The website

`site/` is the website, <https://simonep-txt.github.io/local-chess-review/>: five static pages, one for each
language, with no framework and no build. GitHub Pages serves it for free.

```text
site/
├── index.html          # the page in Italian
├── en/, es/, fr/, de/  # the same page in the other languages: a test compares their structure
├── css/site.css
├── js/start.js         # before the page is drawn: theme, device, language
├── js/site.js          # the rest: theme button, the screens to try, version.json
├── fonts/              # the fonts of the app
└── img/                # icon, pictures of the app (one folder for each language) and for shared links
```

- **Publishing.** `.github/workflows/site.yml` runs by hand (GitHub, Actions, "Site", "Run workflow", from `main`) and once a day by
  itself, so what is in `main` is online within a day, web-app included: a step added to `MIGRATIONS` counts as shipped from
  then on. The action builds the web-app and tries it in Chromium, both only when its files have changed, and then publishes; if
  something fails, what is online stays.
  GitHub stops the daily run after 60 days without commits.
  The first time it needs Pages on: Settings, Pages, Source "GitHub Actions". It asks GitHub for the releases, and `scripts/site_version.py` writes `version.json` from them: version, date and, for
  each package, size, SHA-256 and downloads. It stops if the latest release lacks one of the two packages. The file is
  not in the repository.
- **Download.** The buttons lead to `releases/latest/download/<name>`, so they work without scripts too. The page puts
  first the one for the device it is on. Without `version.json` only sizes, version and fingerprints are missing.
  Any device that is not recognized as Windows or Android (`data-device="other"`: iPhone, iPad, Mac, Linux) reads that there is no app for
  it and gets a button to the web-app.
  On Android the page asks for the file from a hidden frame, or the GitHub app would open the link in a window of the
  browser, where Brave does not finish downloads.
- **Counter.** The line with the downloads (`#downloads`) shows the sum of all the versions, as of the last run of the
  action. Without `version.json` it stays hidden.
- **Pictures.** `python scripts\site_shots.py` takes them again from the pages of the app, with an invented game
  (`scripts/site_game.pgn`). It needs `engine\stockfish.exe` and Cargo.
- **Feedback.** The link at the bottom of the pages opens the form of the app, one for each language (`FEEDBACK` in `crash.rs`).
- **Privacy.** The "Privacy" part says which data go where. Keep it true: it changes with whatever the app or the form of
  the crash reports sends.

`tests/site/` opens the pages in Chromium, Firefox and WebKit: sizes from 280 × 560 to 2560 × 1300, both themes, every
language, no scripts, no `version.json`. A page that asks another address fails its test. With the address of the
website in `SITE_URL` they open the published pages.

---

## The web-app

The same app in a browser, for Macs and iPhones: <https://simonep-txt.github.io/local-chess-review/app/>. It has the pages of
`app/ui`, the core in WebAssembly and Stockfish with its small network. There is no server: the browser downloads the games
and analyzes them.

```text
web/
├── Cargo.toml, Cargo.lock
├── src/lib.rs          # the commands of the core for its worker, the databases in the storage of the site
├── src/http.rs         # the requests to the game sites
├── js/
│   ├── first.js        # before the page: the browsers too old, language and theme
│   ├── web.js          # window.__TAURI__ without Tauri: invoke(), the order of the searches, the feedback
│   ├── core.js         # the worker of the core
│   ├── engines.js      # Stockfish, one worker for each engine
│   └── panels.js       # the two panels the app does not have, with their texts
├── static/             # sw.js, the manifest, icons, old.html, web.css
└── vendor/             # git-ignored: wasm-bindgen and stockfish.js, downloaded and checked
```

- **Pages.** `scripts/web_app.py` copies `app/ui` and adds a few lines to the head of each page: the Content Security Policy,
  the manifest and the scripts of `web/js`. `web.js` answers `invoke()` in the place of Tauri, so a page does not know where it is.
- **Core.** The commands that need no engine are in `core/src/commands.rs` and its folder, and the app calls the same ones. The
  requests are synchronous, which a worker allows. The browser sends its own `User-Agent`.
- **Analysis.** `commands/search.rs` says which positions the cache lacks, `web.js` hands them out to the engines in game order,
  and each answer goes back to the core, which keeps it and tells the moves that are final.
- **Engine.** `stockfish-19-lite-single` of [Stockfish.js](https://github.com/nmrugg/stockfish.js), one thread each, `Hash` 16 MB. GitHub Pages does not send the headers that threads
  need. Its answers have a name of their own in the cache (`BUNDLED_ENGINE_ID` in `core/src/uci.rs`). It starts with 2 engines
  on a phone and 3 on a Mac.
- **Data.** `library.db` and `cache.db` with the same migrations, in the private storage of the site (OPFS). One tab at a time
  can have them: `web.js` holds a lock and frees it when the page goes away. Safari deletes the data of a site after 7 days of use without
  a visit, unless it is an icon on the Home Screen or in the Dock, which has its own data: hence the panel at the first opening.
- **Puzzles.** `engine/puzzles.db` in 24 files of 100 points each; the core picks a file near the Elo, and it stays on the
  device.
- **Without a network.** `sw.js` keeps all the files of one version, each checked by its hash. A new version waits, and takes
  over when the list of games opens, never during a review.
- **Browsers.** Safari 17.4, Chrome 119, Firefox 121 or later. An older one gets `old.html`.

To build it into `site/app/`, which is git-ignored, and to try it:

```powershell
rustup target add wasm32-unknown-unknown   # once
.\.venv\Scripts\python.exe scripts\web_app.py
.\.venv\Scripts\python.exe -m http.server 8000 --bind 127.0.0.1 --directory site   # http://127.0.0.1:8000/app/
```

SQLite needs clang: on Windows the script takes the one of the Android NDK (`NDK_HOME`), elsewhere the one of the system.

`tests/web/` builds it and opens it in Chromium and Firefox with the real core and engine, and with a server that plays
Chess.com and Lichess. The tests skip without the tools of the build. `tests/web/safari.py` is one tour from the first
opening to a new version: the "Safari" action (`.github/workflows/safari.yml`) runs it in Safari on a Mac and in the simulator of
the iPhone, by hand or at a push on the branch `web-app`, and keeps the pictures. On a PC the same steps run in Chromium or Firefox:

```powershell
.\.venv\Scripts\python.exe -m tests.web.safari chromium site\app pictures
```

---

## Rust analysis core

`core/` holds `review-core`, a Rust library (`review_core`) that started as a
port of `analyzer.py` and `openings.py` and now has its own, calibrated
[rules](#calibrated-rules). The app runs on it. The core's `analyze` command runs Stockfish on PGN files and records the fixtures
(see [Recording the fixtures](#recording-the-fixtures)).

An analysis takes three steps:

1. `game::read_game` reads the PGN: headers, start position, and for each
   ply everything that does not depend on the engine.
2. `analysis::evaluate` asks the engine for the n + 1 positions (the first,
   then one after each ply), with multipv 2.
3. `analysis::classify`, a pure function, runs the loop of `analyze_pgn`.

The engine sits behind the `Engine` trait: `UciEngine` drives Stockfish,
`ReplayEngine` answers from a recorded `<id>.engine.json`. The core
keeps no global state: the caller builds the opening book once with
`Book::load()`, from the TSVs of `data/chess-openings/` that the compiler
embeds in the library.

Toolchain: Rust 1.100 (stable, MSVC), edition 2024. Dependencies:
`shakmaty`, `pgn-reader`, `serde`, `serde_json`, `rusqlite` (`bundled`), `ureq` and `rustls` (with `ring`), plus
`cc` to build Stockfish for Android, with their versions in `core/Cargo.toml`.

### Calibrated rules

The core gave the same analysis as `analyzer.py`, field by field, up to commit `291d828`. Its rules were then
calibrated on a private set of reference reviews, which is not published, so its classes, accuracy and performance Elo
differ from those of `analyzer.py` on purpose.
The numbers are the fields of `Model` (`model.rs`), and the calibrated values are its defaults:

| Rule | What it does | Fields and defaults |
| --- | --- | --- |
| WP curve | The slope that decides the classes is `WP_K` times `1.0 + 0.06 * (rating - 1500) / 100`, kept within 0.5 and 2.5, with the rating of the player who moves; `WP_K` without a rating. The evaluation bar and the chart always use `WP_K` | `k_mult_at_1500` 1.0, `k_mult_per_100` 0.06, `k_mult_min` 0.5, `k_mult_max` 2.5, `rating_source` `mover` |
| Forced | The only legal move is `forced`, before any other class | none |
| Mate | A move that leaves the mate at least one move further than the best line (or, for the side being mated, one move nearer) loses 0.01 of WP | `mate_stretch` 1, `mate_stretch_drop` 0.01 |
| Great | Line 1, at least 0.10 better than line 2, with a WP of at most 0.90 before and at least 0.40 after. A recapture is never Great | `great_only_2nd_drop` 0.10, `great_wp_ceiling` 0.90, `great_wp_floor` 0.40 |
| Brilliant | Line 1, at least 0.03 better than line 2, that keeps the WP, leaves at least 0.55 with no forced mate, and gives up at least a point of material. A piece that was already hanging does not count; in check only the moved piece does | `brilliant_see_max` -1, `brilliant_2nd_gap` 0.03, `brilliant_wp_floor` 0.55, `brilliant_wp_ceiling` 1.0, `brilliant_tolerance` 0.02, `brilliant_skip_prior_hanging` `true` |
| Miss | A move off line 1 that loses at least 0.10, right after an opponent's move that was off line 1 too and lost at least 0.10 | `miss_opponent_drop` 0.10, `miss_min_drop` 0.10 |
| Accuracy | lila's formula with a steeper exponential and less weight on the harmonic mean | `acc_decay` 0.055, `acc_harmonic_weight` 0.1 |
| Performance Elo | `0.7 * rating + 0.3 * curve(accuracy) + 150`, kept within 100 and 3500; the curve alone without a rating, or for a colour that never moved | `elo_rating_weight` 0.7, `elo_offset` 150 |
| Phases | As in `analyzer.py`, but the 20 plies of the opening count from the move number of the FEN. A FEN that says move 1 is past the opening, unless its position is in the openings database or is the starting array, whole or with pieces missing. Each phase of a player also has an accuracy, the one the summary shows: the formula of the game on the moves of the phase | none |

The four WP thresholds of the other classes are still those of `analyzer.py`. The order is forced, Brilliant, Great,
Book, Miss, then the class of the WP drop. `analyze --replay <dir> --model <file>` tries other values on recorded
answers, with no engine and no build; a value is good when it holds from depth 12 to 18, not at 15 alone.

### Engines, pool and cache

- `uci.rs`: `UciEngine` speaks UCI over a line pipe (`EngineIo`) and reads the answers as
  python-chess does. One Thread, `Hash` 128 MB, and `ucinewgame` before every search, so an answer
  does not depend on the searches before it. The pipe is `ProcessIo` (`process.rs`) on the desktop,
  which runs the Stockfish exe, and `LinkedIo` (`linked.rs`) on Android, where Stockfish is in the
  binary.
- `pool.rs`: `Pool` hands the positions of a game to N engines, in game order, each to the first
  free one. The review does not depend on N. The engines stay on from one game to the next; one
  whose search fails leaves the pool. `set_cancel` stops a game between two searches: the answers already in stay in the cache.
- `cache.rs`: `Cache` keeps every answer in a SQLite file, with an index of the analyzed games. The
  key is what the answer depends on: the position, the moves since the last capture or pawn move,
  depth, number of lines, Stockfish version and `Hash`. With a size limit the positions
  used longest ago go first. `Pool::cache_only` rebuilds a review from it with no engine. A cache that fails turns itself off and the analysis goes on.
- `live.rs`: `analyze_game` analyzes a game on a pool and reports each ply as soon as it is final,
  with a count of the searches done. A `Variant` says how deep to search: `d15` is one pass at
  depth 15, `d12-15-m0.02` searches everything at 12 and then, at 15, the positions of the plies
  whose drop is within 0.02 of a class threshold, or that are special or clearly best.
  `explore` gives the last move tried from a position the class it would have in the game.

### Analyze command

```powershell
cargo run --release --manifest-path core/Cargo.toml --bin analyze -- --pgn-dir <dir> --out <dir> [options] [id ...]
```

It analyzes `<dir>/<id>.pgn` (without ids, every PGN of the folder) and writes
`<out>/<id>.analysis.json`, replacing the one that is there. Never use `tests/fixtures` as `--out`: its
analyses come from Python and `tests/test_fixtures.py` checks them (`baseline.py replay` writes them
again). Options:

- `--engine <exe>` (default `engine/stockfish.exe`) and `--engines N` (default 1). On Android
  `--linked N` takes the place of both.
- `--variant <label>`: default `d15`, the variant of the fixtures. The app starts from `d15` too
  (`Variant::default_for_app`).
- `--hash <MB>`: default 128. Another value can change the answers.
- `--record`: also writes `<out>/<id>.engine.json`. It stops with code 2 if one of those files
  exists, and needs a one pass variant.
- `--cache <file>` and `--cache-limit-mb <n>`: the SQLite cache; without the second, no limit.
- `--replay <dir>`: reads the recorded answers of `<dir>` and starts no engine.
- `--model <file>`: a JSON file of the numbers of `Model` (`model.rs`);
  a missing field keeps its default, an unknown field stops with code 2. Only with `--replay`.

It prints `<id> <plies> ply <searches> searches <seconds> s engine <seconds> s` for each game, then
`total <seconds> s`. Exit codes: 0, 1 if a game failed, 2 for wrong usage.

### Android build

On Android the engines are Stockfish 19 linked into the binary (`LinkedIo`, `analyze --linked N`),
not exe processes. Only `aarch64-linux-android` is built, with NDK r29 (`%NDK_HOME%`), API level 24.
From PowerShell, in the project root:

```powershell
.\.venv\Scripts\python.exe scripts\fetch_stockfish.py android   # once: sources and net into core\vendor\
$bin = "$env:NDK_HOME\toolchains\llvm\prebuilt\windows-x86_64\bin"
$env:CC_aarch64_linux_android = "$bin\aarch64-linux-android24-clang.cmd"
$env:CXX_aarch64_linux_android = "$bin\aarch64-linux-android24-clang++.cmd"
$env:AR_aarch64_linux_android = "$bin\llvm-ar.exe"
$env:CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER = "$bin\aarch64-linux-android24-clang.cmd"
cargo build --release --manifest-path core/Cargo.toml --target aarch64-linux-android --features shared-network --bin analyze
```

The binary is `core\target\aarch64-linux-android\release\analyze` (about 100 MB: the net is in
it); `llvm-readelf -lW` should show `0x4000` for the `LOAD` alignment (16 KB pages). The variables
live in the session only. Build flags are those of `ARCH=armv8-dotprod` in the Stockfish Makefile
plus `-DNO_TABLEBASES`: `ucinewgame` runs `Tablebases::init`, process state that two engines must
not rewrite while searching. `--features shared-network` also defines `SF_SHARED_NETWORK`, which
turns on a patch of `src/shm.h` (written in `fetch_stockfish.py`, with its SHA-256) that makes the
engines of the process share one copy of the network: on the test phone 4 engines go 1.26 times
faster, in 846 MiB against 1176. Without the feature the compiled code is that of sf_19. The test
phone uses 4 engines. A phone without the dotprod instructions can open the app but not analyze:
`LinkedIo::new` refuses it and the page says why. `analyze --linked N` takes the place of `--engine` and `--engines`, and prints
`peak memory <MiB> MiB` (`VmHWM`) before the `total` line. `cc` is a plain build dependency: Cargo
reads `cfg(target_os)` of a build dependency from the target, so a Windows build would compile
`build.rs` without it.

### Tests

From the project root:

```powershell
cargo test --manifest-path core/Cargo.toml
```

The tests need no fixtures. `test_stockfish.rs` runs `engine/stockfish.exe` and skips
without it; add `--no-fail-fast`, or cargo stops at the first test file that fails.

### Replay command

```powershell
cargo run --release --manifest-path core/Cargo.toml --bin replay -- <fixture dir> <output dir> [id ...]
```

Without ids it takes every `<id>.engine.json` in the fixture folder. For
each game it reads `<id>.pgn` and `<id>.engine.json`, analyzes at the
recorded depth, writes `<output dir>/<id>.analysis.json` and compares it
with `<fixture dir>/<id>.analysis.json`. Key order does not count, JSON
types do (`1` differs from `1.0`). It prints one line per game, then the
total:

- `ok <id>`: the two files are equal.
- `diff <id> <first difference>`: the path of the first field that differs
  and the two values, e.g. `moves[12].wp_drop: <python> != <rust>`; or the
  path followed by `missing`, `unexpected` or `length <python> != <rust>`.
- `error <id>: <message>`: the command could not read, analyze or write
  the game.
- `<equal>/<total> equal`: the last line.

Exit codes:

- `0`: every game is equal.
- `1`: a game differs or fails, or, without ids, the fixture folder cannot
  be read or holds no `*.engine.json`.
- `2`: wrong usage, or the output folder is the fixture folder. In that
  case the command stops before writing anything, so it never overwrites
  the Python `analysis.json` files.

### Core and Python analyses

The core matched the Python analyses of the 46 fixture games for the last time at `291d828` (`46/46 equal`). Since
the calibration the two differ on purpose, so the replay is no longer a check to run before a commit: the tests
of `core/tests/` hold the behaviour of the core. The command is still there to compare two versions of the core:
copy the games, their engine answers and the analyses of one version into a folder outside `tests/fixtures/`,
then replay that folder with the other version. `tests/fixtures/` keeps the Python analyses, which
`tests/test_fixtures.py` checks; `baseline.py replay` rewrites them after a change to `analyzer.py`,
`openings.py` or the TSVs.

Every `tests/fixtures-*/` folder and `core/target/` are git-ignored.

### Known limits

The core copies python-chess where the fixture games, the ported tests and
the points where Rust and Python could differ need it. Elsewhere it takes
shortcuts: Chess960 and set-up positions that `shakmaty` rejects (no king,
for example) give an error, PGN that python-chess reads another way (null
moves, long notation, variations) follows `pgn-reader`, and where
python-chess plays a SAN with a missing or extra `x` (`ed5`) or with junk
glued on (`exd6e.p.`), the core ends the main line or reads the next move
for the wrong side. Each shortcut has a `shortcut:` comment in the code
that says what it leaves out and when to redo it:
`git grep -n "shortcut:" -- core` lists them.

---

## Tech stack

- **Shell**: [Tauri 2](https://v2.tauri.app/), Rust, SQLite.
- **Engine**: [Stockfish](https://stockfishchess.org/) 19.
- **Pages**: HTML, CSS and JavaScript, [Chessground](https://github.com/lichess-org/chessground) and
  [chess.js](https://github.com/jhlywa/chess.js), included in `app/ui/vendor/` with the fonts and the flags.
- **Tools and tests**: Python 3.11 or later, [python-chess](https://python-chess.readthedocs.io/),
  pytest, Playwright.

---

## Project structure

```text
local-chess-review/
├── chess_api.py            # public API wrapper (game download)
├── analyzer.py             # the Python analyzer the core started from
├── openings.py             # Book: the Lichess openings database, loaded on first use
├── requirements.txt        # dependencies of the Python tools
├── requirements-dev.txt    # extra deps: pytest, playwright
├── DEVELOPMENT.md          # this file
├── LICENSE                 # GPL 3; core/LICENSE-AGPL.txt is for what comes from lila (see "License")
├── .github/workflows/      # packages.yml builds the packages of a tag, site.yml publishes website and web-app, safari.yml tries it
├── rust-toolchain.toml     # the version of Rust
├── app/                    # the Windows and Android app: Tauri shell and pages (see "The app")
├── site/                   # the website (see "The website")
├── web/                    # the web-app, the app in a browser (see "The web-app")
├── core/                   # Rust core: analysis, engines, cache, game sites, library (package review-core)
│   ├── Cargo.toml          # package review-core, library review_core, dependencies
│   ├── Cargo.lock
│   ├── build.rs            # Android only: compiles vendor/Stockfish and cpp/sfshim.cpp
│   ├── cpp/sfshim.cpp      # Stockfish's Engine class behind a C line API (Android)
│   ├── vendor/             # git-ignored: sf_19 sources and net, from scripts/fetch_stockfish.py android
│   ├── src/
│   │   ├── lib.rs          # modules, ByColor<T>, pub use of analyze_pgn
│   │   ├── engine.rs       # Score, Line, EngineRequest, trait Engine
│   │   ├── py.rs           # py_round, py_round_int: Python's round()
│   │   ├── scoring.rs      # constants, cp and WP, material, phase, base class
│   │   ├── see.rs          # material_taken, SEE, sacrifice_balance
│   │   ├── special.rs      # make_comment, is_brilliant, is_great_move
│   │   ├── accuracy.rs     # win%, move and game accuracy, pstdev
│   │   ├── stats.rs        # performance Elo, phases
│   │   ├── openings.rs     # Book from the TSVs embedded at compile time, epd
│   │   ├── game.rs         # step 1: PGN, headers, start position, plies, clocks
│   │   ├── analysis.rs     # steps 2 and 3, output structs, analyze_pgn
│   │   ├── replay.rs       # ReplayEngine: recorded Stockfish answers
│   │   ├── compare.rs      # first_difference between two analyses
│   │   ├── uci.rs          # UciEngine over a line pipe, trait EngineIo
│   │   ├── process.rs      # ProcessIo: the Stockfish exe (desktop)
│   │   ├── linked.rs       # LinkedIo: the linked Stockfish as an EngineIo (Android only)
│   │   ├── pool.rs         # Pool: N engines on the positions of a game
│   │   ├── cache.rs        # Cache: engine answers per position, in SQLite
│   │   ├── live.rs         # Variant, analyze_game: plies as soon as they are final
│   │   ├── model.rs        # Model: the numbers of classes, accuracy and Elo, calibrated
│   │   ├── record.rs       # Recorder: writes <id>.engine.json
│   │   ├── dates.rs        # Month, UTC dates
│   │   ├── sites.rs        # the way to the game sites: one request at a time, rest after a 429
│   │   ├── sites/          # chesscom.rs, lichess.rs (rating conversion included), online.rs (HTTP)
│   │   ├── library.rs      # Library: games, months, players, settings, saved positions, puzzle history, in SQLite
│   │   ├── archive.rs      # a month of an account: what to ask the site, what to keep
│   │   ├── puzzle_elo.rs   # the player's Elo on the puzzles: the points of each one
│   │   ├── puzzles.rs      # a random puzzle near an Elo
│   │   ├── commands.rs     # what the app and the web-app answer to the pages, AppError {key, params}
│   │   ├── commands/       # games.rs, reviews.rs, search.rs (the searches a web-app hands out)
│   │   ├── bin/analyze.rs  # the analyze command
│   │   └── bin/replay.rs   # the replay command (compares two sets of analyses)
│   └── tests/
│       ├── common/mod.rs   # ScriptedEngine, analyze
│       ├── test_analyzer.rs # from tests/test_analyzer.py, with the calibrated rules
│       ├── test_accuracy.rs # from tests/test_accuracy.py: lila's numbers, passed in
│       ├── test_openings.rs # port of tests/test_openings.py
│       ├── test_parity.rs  # Rust/Python divergence points without a Python test
│       ├── test_replay.rs  # ReplayEngine, first_difference, the replay command
│       ├── test_uci.rs     # UciEngine on a scripted pipe
│       ├── test_calibration.rs # Model: the defaults, the JSON file, every calibrated rule
│       ├── test_pool.rs    # Pool, variants, the plies and their order
│       ├── test_cache.rs   # Cache: keys, limit, files it refuses
│       ├── test_sites.rs   # both sites on invented answers, the months, the library behind them
│       ├── test_library.rs # Library: migrations, games, settings, saved positions, puzzle history
│       ├── test_puzzle_elo.rs # the points: difficulty, speed, right moves, limits
│       ├── test_puzzles.rs # Puzzles on a small database, the bands of the web-app
│       ├── test_search.rs  # the searches of the web-app: what to ask, answers in any order
│       ├── test_stockfish.rs # the real engine; skipped without engine/stockfish.exe
│       └── data/           # mini.pgn + its engine answers and analysis: an invented game
├── scripts/
│   ├── web_app.py          # builds the web-app in site/app/
│   ├── licenses.py         # writes app/ui/licenses.txt, the credits shown in the app
│   ├── site_version.py     # writes version.json of the website from the GitHub releases
│   ├── site_shots.py       # takes the pictures of the website, with the game of site_game.pgn
│   ├── fetch_stockfish.py  # downloads Stockfish 19, for Windows or for Android, and checks the hashes
│   ├── apk.py              # signs the APK built by GitHub, checks that only the signature changes
│   ├── download_puzzles.py # one-shot: downloads + filters Lichess puzzles
│   ├── trim_puzzles.py     # one-shot: trims an existing puzzles.db
│   └── baseline.py         # baseline: fetch, fixtures, engine-diff, replay, diff, timing
├── tests/
│   ├── engine_replay.py    # record/replay layer for Stockfish answers
│   ├── test_analyzer.py
│   ├── test_accuracy.py    # game accuracy: lila's test cases, series computed by hand
│   ├── test_openings.py    # Book and result["opening"]: the real TSVs, a scripted engine
│   ├── test_puzzles_db.py  # engine/puzzles.db, trim, download
│   ├── test_chess_api.py   # get_current_month_games on a stubbed archive: the variant filter
│   ├── test_engine_replay.py
│   ├── test_baseline.py
│   ├── test_fetch_stockfish.py # fetch_stockfish.py on a fake download
│   ├── test_apk.py         # apk.py on small invented APKs
│   ├── test_workflows.py   # the actions have a fixed version, the packages have their names
│   ├── test_licenses.py    # app/ui/licenses.txt is up to date
│   ├── test_site_version.py # site_version.py on invented answers
│   ├── test_web_app.py     # the parts of web_app.py, without a build
│   ├── test_fixtures.py    # skipped without fixtures/
│   ├── ui/                 # browser tests of the app's pages, on a fake core
│   ├── site/               # browser tests of the website
│   ├── web/                # browser tests of the web-app, and its tour in Safari
│   ├── fixtures/           # LOCAL ONLY: PGNs, recorded engine answers, analyses
│   ├── fixtures-phase1/    # LOCAL ONLY: the fixtures before the fresh engine memory
│   └── fixtures-rust/      # LOCAL ONLY: analyses written by the Rust replay command
├── data/
│   └── chess-openings/     # a.tsv ... e.tsv (lichess-org/chess-openings, CC0) + README.md
└── engine/
    ├── README.txt          # where the two files come from
    ├── stockfish.exe       # git-ignored: scripts\fetch_stockfish.py windows
    └── puzzles.db          # the puzzles, made by scripts\download_puzzles.py
```

---

## Quick customizations

- **Classes, accuracy and Elo**: the numbers of `Model` in `core/src/model.rs`; try
  others with `analyze --replay <dir> --model <file>`.
- **Starting depth**: `Variant::default_for_app` in `core/src/live.rs`; each user can
  change it in the **Engine** panel.
- **Newer opening data**: download `a.tsv` ... `e.tsv` from a later commit
  of `lichess-org/chess-openings` into `data/chess-openings/` and write that
  commit in the folder's `README.md`.
- **Another language**:
  - App: its texts in `app/ui/js/lang/<code>.js`, its name in `LANGS` of `app/ui/js/i18n.js`, its `<script>` in `index.html`
    and `review.html`. Another alphabet also needs its fonts, and a language with more than two plural forms needs them in
    the code. Some rules are for one language: `:lang(de)` in `games.css`, the space before the colon in `shell.js`. Terms
    taken from others go in `app/notices.txt`, then `python scripts\licenses.py`.
  - Web-app: `TEXTS` in `web/js/panels.js` and a `<section>` in `web/static/old.html`.
  - Website: `site/<code>/index.html`, its links in the other pages (`hreflang` and the list in the bar), `LANGS` in
    `site/js/start.js` and in `scripts/site_shots.py` (it takes the pictures), and `page()` in `app/src-tauri/src/release.rs`.
  - Forms: two on Tally, with their addresses in `app/src-tauri/src/crash.rs`, in `web/js/web.js` and at the bottom of the page.
  - Installer: `languages` in `app/src-tauri/tauri.windows.conf.json`.
  - Guides: the line of the languages in `README.md`, and the "Language" part of this one.
  - Tests: `test_texts.py` and `test_web_app.py` say which texts, pages and forms are missing; `LANGS` and the tables of `tests/site/`
    take the new page; `UI_LANG=<code>` measures the screens.

---

## Troubleshooting

- **`cargo test` or the Windows build does not find Stockfish** → run
  `python scripts\fetch_stockfish.py windows`.
- **429 from a game site** → the app waits a minute before it asks again.
- **Analysis too slow** → lower the depth in the **Engine** panel.
