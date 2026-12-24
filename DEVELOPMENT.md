# Development

This branch holds two programs. The new one is the app for Windows and Android: the
shell and the pages are in `app/` ([The app](#the-app)), the analysis in `core/`
([Rust analysis core](#rust-analysis-core)). The older one is a web app, a Flask server
with the Python analysis (`analyzer.py`), and it goes away once the app has replaced it.

## Using the web app

1. **Dashboard** (`/`): pick the language, type a username from your
   chess platform (the app uses its public read-only games API), press
   *Search*. Games for the current month appear sorted from most recent
   first. Variant games (Chess960, Crazyhouse and the others) stay out of
   the list: the review handles standard chess only.
2. Optional: press **Engine** in the top bar to choose the review depth
   (10 to 22) and how many Threads Stockfish may use. Threads go from 1 up
   to the logical cores of the PC that runs the server, even when you open
   the page on a phone. The defaults are depth 15 (12 on a PC with 2 cores
   or fewer) and 1 Thread. A change saves at once and the browser keeps it.
3. Click **Analyze**: Stockfish analysis starts (1–3 minutes at depth 15).
   While you wait, a mini-puzzle and a progress bar are shown.
4. When the analysis ends, a **Review ready** notice appears above the
   puzzle. The page does not switch screens on its own, so a puzzle in
   progress stays put. Press **Open review** to see the **Summary screen**:
   accuracy %, Performance Elo, Win-Probability chart, game phases. If you
   dismiss the notice, a compact **Open review** button stays in its place.
5. Press **▶ Start review** to enter move-by-move mode:
   - centered board, oriented from the searched player's POV;
   - eval bar on the left;
   - per-move tag overlay on the destination square + arrow on the best
     move when you make a mistake;
   - moves list on the right;
   - **variation explorer**: drag a piece to play an alternative move —
     eval bar and best-move arrow update live.

### Use from your phone (same Wi-Fi)

The app also listens on your LAN, so you can review games from your phone
while the PC does the analysis:

1. On the PC, open PowerShell and run `ipconfig`. Look for "IPv4 Address"
   of the Wi-Fi adapter (e.g. `192.168.1.42`).
2. On the phone, open the browser and go to `http://192.168.1.42:5000`.
3. **Firewall**: the first time, Windows asks whether to allow incoming
   connections → choose "Private networks". If the app does not respond,
   create an inbound rule in Windows Defender Firewall that opens TCP
   port 5000.

---

## How the web app analyzes a game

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
  position the game reached in theory; the page does not show them yet.

The loading-screen puzzles come in six 400-point bands from 400 to 2800.
In the variation explorer the page sends each position you reach off the
game to `/api/eval` for its evaluation and best move (depth 12 by default).

---

## Setup

### 1. Python and dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Stockfish

1. Download the latest build from
   <https://stockfishchess.org/download/> (Windows: *Download (x86-64)*,
   a universal binary that picks the best instructions for your CPU).
2. Extract the zip.
3. Copy the executable into `engine/`, renaming it to **`stockfish.exe`**:

   ```text
   engine/stockfish.exe
   ```

The app looks for the executable at `engine/stockfish.exe` (Windows) or
`engine/stockfish` (Linux / macOS).

### 3. (Optional) Lichess puzzle database

Generates `engine/puzzles.db` (~18 MiB, at most 5000 puzzles per 100-point
rating band), used by the mini-puzzles in the loading screen:

```powershell
python scripts\download_puzzles.py
```

Downloads ~250 MB compressed from `database.lichess.org`, filters in
streaming. Without the DB the rest of the app still works.

To shrink an existing DB without re-downloading (`--per-band 3000` gives
~11 MiB; 5000 or more removes nothing from a downloaded DB):

```powershell
python scripts\trim_puzzles.py --per-band 3000
```

### 4. Run the dev server

```powershell
.\.venv\Scripts\Activate.ps1
python app.py
```

The console prints the URLs the app is reachable on. Open
<http://127.0.0.1:5000>.

`REVIEW_DEPTH` sets the default depth of the **Engine** panel, clamped to
10–22. Without it the default is 15, or 12 on a PC with 2 cores or fewer.
To start from depth 18 (more precise, slower):

```powershell
$env:REVIEW_DEPTH = "18"
python app.py
```

### 5. Build the standalone `.exe`

To produce the `ChessReview.exe` distributed via Releases:

```powershell
pip install -r requirements-dev.txt   # one-time: adds pyinstaller, pytest and playwright
.\build.ps1 -Clean -Zip
```

Output:

- `dist\ChessReview\` — the runnable folder (`ChessReview.exe` + bundled
  `_internal\`)
- `dist\ChessReview-windows.zip` — the archive to attach to a
  **GitHub Release** (~100 MB; GitHub Releases allow up to 2 GB per file)

Build inputs picked up automatically:

- `engine\stockfish.exe` — bundled if present. Remove it to ship a
  "bring-your-own-engine" zip.
- `engine\puzzles.db` — if present, `build.ps1` makes a trimmed copy in
  `build-staging\puzzles.db` (`--per-band 10000`: ~18 MiB from a downloaded
  DB, ~36 MiB from a bigger one) and bundles that. Your working
  copy of `engine\puzzles.db` is never modified.

---

## Tests and baseline

Install the dev dependencies and the test browser once, then run the tests
from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest
```

The browser tests skip without Playwright and need internet for the CDN
scripts and the piece images.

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
  least one row, 2 or 4 plies, ratings in 400-2800, legal solutions (the
  slowest test; skipped without the file). `trim_puzzles.trim` on a
  temporary DB, and `download_puzzles.stream_csv` and `main` on a fake
  download (a failed one keeps the old DB), always run.
- `test_app.py` — Flask test client: engine limits and `REVIEW_DEPTH`,
  `/api/engine`, the `/api/analyze` checks, the `/api/eval` checks and
  engine recovery with fake engines, and the `/api/puzzle` bands on a
  temporary DB. Needs no engine; always runs.
- `test_chess_api.py` — `get_current_month_games` on a stubbed archive, with
  no network request: it skips the variant games. Always runs.
- `test_fetch_stockfish.py` — `fetch_stockfish.py` on a fake download,
  with no network request. Always runs.
- `test_fixtures.py` — checks the stored fixtures; skipped when `tests/fixtures/`
  is missing.
- `conftest.py`, `test_review_page.py`, `test_puzzle_page.py`,
  `test_dashboard_page.py` (Playwright): open the review page and the
  dashboard in Chromium against a live server and a fake engine;
  `test_puzzle_page.py` plays the mini-puzzle by click and by drag. Skipped
  without Playwright.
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
├── ui/                     # the pages, served as they are
│   ├── index.html          # list: account, months, games, engine panel, free board button
│   ├── review.html         # loading, summary, move by move, explorer, free board
│   ├── css/style.css
│   ├── js/
│   │   ├── core.js         # invoke(), error texts, back button, names and flags
│   │   ├── i18n.js         # IT/EN dictionaries + t() helper
│   │   ├── index.js
│   │   └── review.js
│   └── vendor/             # Bootstrap, jQuery, chess.js, chessboard.js, Chart.js, pieces: VENDOR.md has source, licence, hash
└── src-tauri/
    ├── src/
    │   ├── lib.rs          # setup, list of the commands, quit
    │   ├── games.rs        # accounts, months, players, one game, saved positions
    │   ├── review.rs       # settings, analyze, saved reviews, explore, puzzles
    │   └── error.rs        # AppError: {key, params}, translated by the page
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
- `analyze(id, depth, onProgress)` runs `live::analyze_game` on the pool of engines and reports the positions done on
  a channel. Every answer goes to the cache at once, so a cancelled analysis starts again from there.
  `saved_review(id)` rebuilds the deepest review from the cache without an engine. A new analysis, or opening the
  list, cancels the running one. If the cache fails the review still ends, and the page says it was not saved.
- `explore(startFen, moves, ratings, depth)` gives the last tried move the class it would have in the game. The
  explorer has its own depth (`explore_depth`). The free board is the same page with a composed position and no game.
- Windows never shows the phone layout (`minWidth` in `tauri.conf.json`); a phone stays upright, a tablet can turn
  (`MainActivity.kt`). While the engines search, the loading screen must not animate: on a phone the drawing takes
  cores from them.
- The engines start with the first search and stay on until the app closes. On Windows they are `stockfish.exe`
  processes, on Android they are linked in. By default they are 80% of the cores on a PC and half on a phone.

### Where the data is

| | Windows | Android |
| --- | --- | --- |
| Folder | `%LOCALAPPDATA%\org.localchessreview.chessreview` | the private folder of the app, left out of the system backup |
| `library.db` | games, months, players, accounts, settings, saved positions | same |
| `cache.db` | engine answers and the list of analyzed games | same |
| Stockfish, puzzles | files next to the app | inside the APK |

`library.db` has numbered steps (`MIGRATIONS` in `core/src/library.rs`): add a step, never change one that shipped. A
file from a newer version of the app is refused. Installing a new version over the old one keeps the data;
uninstalling on Windows keeps it unless you tick the box.

### Build

For both: `npm ci` in `app/`, and `engine/puzzles.db` (see "Setup").

Windows, with `engine\stockfish.exe` in place:

```powershell
cd app
npx tauri build                # installer in src-tauri\target\release\bundle\nsis\
npx tauri build --no-bundle    # only src-tauri\target\release\chess-review.exe
```

Android, only `arm64-v8a`: SDK platform 37, NDK r29, a JDK, the Rust target, the Stockfish sources and the four
compiler variables of "Android build" below, plus `ANDROID_HOME`, `NDK_HOME` and `JAVA_HOME`. The first build downloads
Gradle.

```powershell
cd app
npx tauri android build --apk --target aarch64
# src-tauri\gen\android\app\build\outputs\apk\universal\release\app-universal-release.apk
```

The release APK is signed with the key named in `app/src-tauri/gen/android/keystore.properties` (`storeFile`,
`storePassword`, `keyAlias`, `keyPassword`), which is git-ignored; without that file the debug key signs. Android
updates an app only if the key is the same: without the key, a new version means uninstalling the old one and losing
its data.

The version is in `app/src-tauri/tauri.conf.json` and `Cargo.toml`. Android gets a `versionCode` from the first three
numbers, so two alphas of the same version have the same one; it installs one over the other all the same.

### Tests

```powershell
cargo test --manifest-path app/src-tauri/Cargo.toml          # the commands; one test needs engine\stockfish.exe
.\.venv\Scripts\python.exe -m pytest tests/ui -q             # the pages in Chromium, on a fake core
```

`tests/ui/` serves `app/ui/` with Playwright and puts `fake_core.js` in the place of `window.__TAURI__`. A test sets
the answers in `fake.answers[command]`: a value, a function of the arguments that returns one or raises `CoreError`,
or `HOLD` for an answer the test gives later. `test_pages_offline.py` fails if a page asks for something outside the
package, avatars excepted, or if a file of `vendor/` changes.

---

## Rust analysis core

`core/` holds `review-core`, a Rust library (`review_core`) that started as a
port of `analyzer.py` and `openings.py` and now has its own, calibrated
[rules](#calibrated-rules). The app in `app/` runs on it; the older web app still runs on the Python analyzer. The core's `analyze` command runs Stockfish on PGN files and records the fixtures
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

The core gave the same analysis as `analyzer.py`, field by field, up to commit `965844d`. Its rules were then
calibrated (Phase 3), so its classes, accuracy and performance Elo differ from those of the app on purpose.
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
| Phases | As in `analyzer.py`, but the 20 plies of the opening count from the move number of the FEN. A FEN that says move 1 is past the opening, unless its position is in the openings database or is the starting array, whole or with pieces missing | none |

The four WP thresholds of the other classes are still those of Phase 1. The order is forced, Brilliant, Great,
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
rustup target add aarch64-linux-android                 # once
.\.venv\Scripts\python.exe scripts\fetch_stockfish.py   # once: sources and net into core\vendor\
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
phone uses 4 engines. `analyze --linked N` takes the place of `--engine` and `--engines`, and prints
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

The core matched the Python analyses of the 46 fixture games for the last time at `965844d` (`46/46 equal`). Since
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

The app: [Tauri 2](https://v2.tauri.app/), Rust, SQLite, and the same page libraries as the web app,
included in `app/ui/vendor/`. The web app:

- **Backend**: Python 3, [Flask](https://flask.palletsprojects.com/),
  [python-chess](https://python-chess.readthedocs.io/),
  [Stockfish](https://stockfishchess.org/) (external engine).
- **Frontend**: Bootstrap 5, jQuery,
  [chessboard.js](https://chessboardjs.com/),
  [chess.js](https://github.com/jhlywa/chess.js),
  [Chart.js](https://www.chartjs.org/) — all loaded from CDN.
- **Local DB (optional)**: SQLite + Lichess puzzle dataset.

---

## Project structure

```text
local-chess-review/
├── app.py                  # Flask server + API endpoints
├── chess_api.py            # public API wrapper (game download)
├── analyzer.py             # engine + move classification algorithm
├── openings.py             # Book: the Lichess openings database, loaded on first use
├── requirements.txt        # runtime dependencies
├── requirements-dev.txt    # extra deps: pyinstaller (build the .exe), pytest, playwright
├── chessreview.spec        # PyInstaller build config
├── build.ps1               # builds dist\ChessReview\ChessReview.exe
├── start.ps1               # quick launcher for dev mode
├── DEVELOPMENT.md          # this file
├── app/                    # the Windows and Android app: Tauri shell and pages (see "The app")
├── core/                   # Rust core: analysis, engines, cache, game sites, library (package review-core)
│   ├── Cargo.toml          # package review-core, library review_core, dependencies
│   ├── Cargo.lock
│   ├── build.rs            # Android only: compiles vendor/Stockfish and cpp/sfshim.cpp
│   ├── cpp/sfshim.cpp      # Stockfish's Engine class behind a C line API (Android)
│   ├── vendor/             # git-ignored: sf_19 sources and net, from scripts/fetch_stockfish.py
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
│   │   ├── model.rs        # Model: the numbers of classes, accuracy and Elo, calibrated in Phase 3
│   │   ├── record.rs       # Recorder: writes <id>.engine.json
│   │   ├── dates.rs        # Month, UTC dates
│   │   ├── sites.rs        # the way to the game sites: one request at a time, rest after a 429
│   │   ├── sites/          # chesscom.rs, lichess.rs (rating conversion included), online.rs (HTTP)
│   │   ├── library.rs      # Library: games, months, players, settings, saved positions, in SQLite
│   │   ├── archive.rs      # a month of an account: what to ask the site, what to keep
│   │   ├── puzzles.rs      # a random puzzle of a rating band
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
│       ├── test_library.rs # Library: migrations, games, settings, saved positions
│       ├── test_puzzles.rs # Puzzles on a small database
│       ├── test_stockfish.rs # the real engine; skipped without engine/stockfish.exe
│       └── data/           # mini.pgn + its engine answers and analysis: an invented game
├── scripts/
│   ├── fetch_stockfish.py  # downloads sf_19 and its net into core/vendor/, checks the hashes
│   ├── download_puzzles.py # one-shot: downloads + filters Lichess puzzles
│   ├── trim_puzzles.py     # one-shot: trims an existing puzzles.db
│   └── baseline.py         # baseline: fetch, fixtures, engine-diff, replay, diff, timing
├── tests/
│   ├── engine_replay.py    # record/replay layer for Stockfish answers
│   ├── conftest.py         # browser tests: live server, fake engine, Chromium
│   ├── test_analyzer.py
│   ├── test_accuracy.py    # game accuracy: lila's test cases, series computed by hand
│   ├── test_openings.py    # Book and result["opening"]: the real TSVs, a scripted engine
│   ├── test_puzzles_db.py  # engine/puzzles.db (that check skipped without it), trim, download
│   ├── test_app.py         # Flask API tests: engine limits, /api/analyze and /api/eval checks, /api/puzzle bands
│   ├── test_chess_api.py   # get_current_month_games on a stubbed archive: the variant filter
│   ├── test_engine_replay.py
│   ├── test_baseline.py
│   ├── test_fetch_stockfish.py # fetch_stockfish.py on a fake download
│   ├── test_fixtures.py    # skipped without fixtures/
│   ├── test_dashboard_page.py # browser test of the engine panel; skipped without Playwright
│   ├── test_review_page.py # browser test of the review page; skipped without Playwright
│   ├── test_puzzle_page.py # browser test of the mini-puzzle rules; skipped without Playwright
│   ├── ui/                 # browser tests of the app's pages, on a fake core
│   ├── fixtures/           # LOCAL ONLY: PGNs, recorded engine answers, analyses
│   ├── fixtures-phase1/    # LOCAL ONLY: the fixtures before the fresh engine memory
│   └── fixtures-rust/      # LOCAL ONLY: analyses written by the Rust replay command
├── data/
│   └── chess-openings/     # a.tsv ... e.tsv (lichess-org/chess-openings, CC0) + README.md
├── engine/
│   ├── README.txt          # how to download Stockfish
│   ├── stockfish.exe       # (DOWNLOAD MANUALLY)
│   └── puzzles.db          # (CREATED BY scripts\download_puzzles.py)
├── templates/
│   ├── index.html          # dashboard: search + games list
│   └── review.html         # interactive review page
└── static/
    ├── css/style.css
    └── js/
        ├── i18n.js         # IT/EN dictionaries + t() helper
        ├── engine_settings.js # depth/Threads choice kept in localStorage
        ├── index.js
        └── review.js
```

---

## Quick customizations

- **More precision → slower**: pick a higher depth in the **Engine** panel,
  raise the default with `REVIEW_DEPTH` (env), or change `depth=` in
  `GameAnalyzer`.
- **Classification thresholds**: `WP_THRESHOLDS` in `analyzer.py` (in WP).
- **Brilliant more / less restrictive**: `BRILLIANT_SEE_MAX`,
  `BRILLIANT_WP_FLOOR`, `BRILLIANT_WP_CEILING`, `BRILLIANT_2ND_GAP`.
- **Newer opening data**: download `a.tsv` ... `e.tsv` from a later commit
  of `lichess-org/chess-openings` into `data/chess-openings/` and write that
  commit in the folder's `README.md`.
- **Add a third UI language**: add another sub-dictionary in
  `static/js/i18n.js` and a matching `<option>` in the language selector
  in `templates/index.html`.

---

## Troubleshooting

- **`Stockfish not found`** → check that `engine/stockfish.exe` exists.
- **403 / rate limit from the API** → User-Agent too generic or too many
  requests. Wait before the next search, or customize the `User-Agent` in
  `HEADERS` (`chess_api.py`).
- **Phone can't see the PC** → Windows firewall: allow inbound TCP port
  5000 for private networks; PC and phone must be on the same Wi-Fi.
- **Analysis too slow** → lower the depth in the **Engine** panel (e.g.
  12) or pick a shorter game.
- **"Puzzle DB not installed"** → run `python scripts\download_puzzles.py` once.
