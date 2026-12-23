# local-chess-review

A **local** web app for chess game review: it downloads your games via the
public API of the chess platform you play on, analyzes them locally with
[Stockfish](https://stockfishchess.org/), and shows an interactive board with
per-move tags (Best, Inaccuracy, Mistake, Blunder, Brilliant, …) and an eval
bar.

Designed to run on your PC.

Bilingual UI (Italian default, English optional), selectable from the
dashboard.

> [!IMPORTANT]
> ## Disclaimer
>
> - This is a **personal, non-commercial project for educational / study
>   purposes**.
> - It is **not** affiliated with, sponsored by, or endorsed by any chess
>   service provider.
> - Game data is fetched **only through the documented public HTTP API** of
>   the chosen chess platform. No scraping, no credentials, no private
>   sessions, no undocumented APIs.
> - **All analysis runs locally** on the user's machine: there is no own
>   server that receives, stores, or redistributes any game.
> - The visual style is generic (Bootstrap 5 + chessboard.js) and does not
>   reproduce trademarks, logos, or assets of any third party provider.
> - The user is responsible for complying with the Terms of Service of the
>   platform they download their games from, in particular the rate limits
>   of the public API.
> - **Stockfish** is a free open-source chess engine distributed under the
>   GPLv3 license: it is free to download and use, but the executable is
>   **not included** in this repository (see *Setup*).
> - The puzzles (optional, shown during loading) come from the
>   [Lichess Puzzle Database](https://database.lichess.org/), released
>   under the CC0 license.
> - The opening data in `data/chess-openings/` (Book moves and opening
>   names) comes from
>   [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings),
>   released under CC0 1.0.

---

## Main features

- 📥 Download of the **current month's games** for the specified user.
- 🐟 Analysis with **local Stockfish**. You pick the depth and the Threads
  from the dashboard (default: depth 15, 1 Thread).
- 🏷️ Per-move tags: *Brilliant, Great move, Best, Excellent, Good, Book,
  Inaccuracy, Mistake, Missed opportunity, Blunder* (Win-Probability based
  *Expected Points* model).
- 📊 **Summary screen**: accuracy %, *Performance Elo* per player, WP
  chart, game phases (Opening / Middlegame / Endgame).
- ▶️ **Interactive review** move by move with tactical commentary, arrow
  pointing at the best move, and *variation explorer*.
- 🧩 **Mini Lichess puzzle** while you wait for the analysis.
- 🌍 Bilingual UI **IT / EN**.
- 📱 Reachable from your phone on the same Wi-Fi network.

---

## Preview

**Dashboard** — search a username, see the current month's games with
country flag, post-game Elo and cadence:

![Dashboard](docs/media/dashboard.png)

**Mini-puzzle during analysis loading** — a Lichess puzzle keeps you busy
while Stockfish chews through the game:

![Mini-puzzle](docs/media/puzzle.gif)

**Summary screen** — accuracy %, Performance Elo, Win-Probability chart
and game phases:

![Game summary](docs/media/summary.png)

**Interactive review** — move tags, eval bar, best-move arrow,
variation explorer (drag *or* click-to-move):

![Interactive review](docs/media/review.gif)

---

## Quick start (Windows) — no install required

1. Go to the **[Releases](../../releases)** page of this repository.
2. Download the latest `ChessReview-windows.zip` (~100 MB).
3. Extract the zip anywhere on your PC.
4. Double-click **`ChessReview.exe`**.

That's it. A small console window opens with the server logs, and after
~1 second your default browser opens automatically on
<http://127.0.0.1:5000>. Everything is bundled — Stockfish and the Lichess
puzzle DB included. No Python install, no `pip`, no command line.

To close the app, simply close the console window.

> [!NOTE]
> The first time you run it, Windows SmartScreen may show
> *"Windows protected your PC"* because the `.exe` is not code-signed.
> Click **More info → Run anyway**. The app is open-source and runs entirely
> on your machine — no data leaves your PC. (A signing certificate is paid;
> without one this warning is unavoidable.)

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

### Want more puzzles?

The zip ships with a curated subset (~18 MiB, ~120k puzzles across all
difficulty bands) — more than enough to never see a repeat during normal
use. If you want to refresh or replace this DB, drop your own
`puzzles.db` into the `engine\` folder next to `ChessReview.exe`: it
takes precedence over the bundled one.

---

## How to use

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

---

## How the analysis works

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

## Development setup

This section is **only** for hacking on the code. End users should follow
the *Quick start* above.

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
- `test_fetch_stockfish.py`, `test_online_eval.py` — the two scripts on fake downloads and fake
  answers, with no network request. Always run.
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
# 4. rewrite the Python analyses, then run the parity gate below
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

## Rust analysis core

`core/` holds `review-core`, a Rust library (`review_core`) that ports
`analyzer.py` and `openings.py`. Fed the recorded Stockfish answers of a
fixture game, it returns the same analysis as `analyzer.py`, field by
field. The app does not use it yet: it still runs on the Python analyzer. The
core's `analyze` command runs Stockfish on PGN files and records the fixtures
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
`shakmaty`, `pgn-reader`, `serde`, `serde_json` and `rusqlite` (`bundled`), plus
`cc` to build Stockfish for Android, with their versions in `core/Cargo.toml`.

### Engines, pool and cache

- `uci.rs`: `UciEngine` speaks UCI over a line pipe (`EngineIo`) and reads the answers as
  python-chess does. One Thread, `Hash` 128 MB, and `ucinewgame` before every search, so an answer
  does not depend on the searches before it. The pipe is `ProcessIo` (`process.rs`) on the desktop,
  which runs the Stockfish exe, and `LinkedIo` (`linked.rs`) on Android, where Stockfish is in the
  binary.
- `pool.rs`: `Pool` hands the positions of a game to N engines, in game order, each to the first
  free one. The review does not depend on N. The engines stay on from one game to the next; one
  whose search fails leaves the pool.
- `cache.rs`: `Cache` keeps every answer in a SQLite file, with an index of the analyzed games. The
  key is what the answer depends on: the position, the moves since the last capture or pawn move,
  depth, number of lines, Stockfish version and `Hash`. With a size limit the oldest positions go
  first. A cache that fails turns itself off and the analysis goes on.
- `live.rs`: `analyze_game` analyzes a game on a pool and reports each ply as soon as it is final,
  with a count of the searches done. A `Variant` says how deep to search: `d15` is one pass at
  depth 15, `d12-15-m0.02` searches everything at 12 and then, at 15, the positions of the plies
  whose drop is within 0.02 of a class threshold, or that are special or clearly best.

### Analyze command

```powershell
cargo run --release --manifest-path core/Cargo.toml --bin analyze -- --pgn-dir <dir> --out <dir> [options] [id ...]
```

It analyzes `<dir>/<id>.pgn` (without ids, every PGN of the folder) and writes
`<out>/<id>.analysis.json`, replacing the one that is there. Never use `tests/fixtures` as `--out`: its
analyses come from Python, and the parity gate would then compare Rust with Rust (`baseline.py replay`
writes them again). Options:

- `--engine <exe>` (default `engine/stockfish.exe`) and `--engines N` (default 1). On Android
  `--linked N` takes the place of both.
- `--variant <label>`: default `d15`, the variant of the fixtures. The app will use `d15` too
  (`Variant::default_for_app`).
- `--hash <MB>`: default 128. Another value can change the answers.
- `--record`: also writes `<out>/<id>.engine.json`. It stops with code 2 if one of those files
  exists, and needs a one pass variant.
- `--cache <file>` and `--cache-limit-mb <n>`: the SQLite cache; without the second, no limit.
- `--replay <dir>`: reads the recorded answers of `<dir>` and starts no engine.
- `--model <file>`: a JSON file of the classification numbers (the fields of `Model` in `model.rs`);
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

### Parity gate

```powershell
cargo run --release --manifest-path core/Cargo.toml --bin replay -- tests/fixtures tests/fixtures-rust
.\.venv\Scripts\python.exe scripts\baseline.py diff tests\fixtures-rust
```

The replay must exit with code 0 and end with `<n>/<n> equal`: `46/46 equal`
on the current 46 fixture games. The diff must end with
`total: 0 class changes in 0 games, 0 accuracy changes`.

The gate compares the Rust output with the stored Python analyses in
`tests/fixtures/`. After a change to `core/` alone, run the gate directly.
After a change to `analyzer.py`, `openings.py` or the TSVs, first run
`.\.venv\Scripts\python.exe scripts\baseline.py replay`: it rewrites the
Python `analysis.json` files from the recorded engine answers. Then run the
gate.

Every `tests/fixtures-*/` folder and `core/target/` are git-ignored.
`tests/fixtures-rust/` holds local per-game output, like `tests/fixtures/`.
A fresh clone has neither of the two fixture folders: build the fixtures
first with `fetch` and `fixtures --clear` (see
[Tests and baseline](#tests-and-baseline)).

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
├── core/                   # Rust port of analyzer.py and openings.py (package review-core)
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
│   │   ├── model.rs        # Model: the classification numbers, defaults are the Phase 1 constants
│   │   ├── record.rs       # Recorder: writes <id>.engine.json
│   │   ├── bin/analyze.rs  # the analyze command
│   │   └── bin/replay.rs   # the replay command (parity gate)
│   └── tests/
│       ├── common/mod.rs   # ScriptedEngine, analyze
│       ├── test_analyzer.rs # port of tests/test_analyzer.py
│       ├── test_accuracy.rs # port of tests/test_accuracy.py
│       ├── test_openings.rs # port of tests/test_openings.py
│       ├── test_parity.rs  # Rust/Python divergence points without a Python test
│       ├── test_replay.rs  # ReplayEngine, first_difference, the replay command
│       ├── test_uci.rs     # UciEngine on a scripted pipe
│       ├── test_calibration.rs # Model: the defaults, a JSON file overrides them
│       ├── test_pool.rs    # Pool, variants, the plies and their order
│       ├── test_cache.rs   # Cache: keys, limit, files it refuses
│       ├── test_stockfish.rs # the real engine; skipped without engine/stockfish.exe
│       └── data/           # mini.pgn + its engine answers and analysis: an invented game
├── scripts/
│   ├── fetch_stockfish.py  # downloads sf_19 and its net into core/vendor/, checks the hashes
│   ├── online_eval.py      # answers of Lichess cloud-eval and chess-api.com for the fixtures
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
│   ├── test_online_eval.py # online_eval.py on fake answers
│   ├── test_fixtures.py    # skipped without fixtures/
│   ├── test_dashboard_page.py # browser test of the engine panel; skipped without Playwright
│   ├── test_review_page.py # browser test of the review page; skipped without Playwright
│   ├── test_puzzle_page.py # browser test of the mini-puzzle rules; skipped without Playwright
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
