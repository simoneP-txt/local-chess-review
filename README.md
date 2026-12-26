# Chess Review

Review your chess games on your own device. Type your username, pick a game, and
[Stockfish](https://stockfishchess.org/) goes through it move by move: a tag for
each move, the accuracy of both players, and the move you should have played.

The app is completely free, and reviews work offline on the games you have already
downloaded.

![The app on a PC: a move tried on the board, with its tag](docs/media/app-pc.png)

*In this made-up game White threw the win away with a bishop move. Here the queen
goes to e3 instead, and the app tags the move as great.*

## Download

Get 2.0.0-alpha.5 from [Releases](../../releases). It is a test version and still has
the old look; the pictures here show the next one. Updates keep your games and reviews.

- **Windows 10 or 11:** run the `.exe` file. If SmartScreen stops it, choose
  **More info**, then **Run anyway**: the program is not code-signed.
- **Android 7 or later:** open the `.apk` file on the phone, and let your browser
  install apps when Android asks.

What the app needs:

| | Windows | Android |
| --- | --- | --- |
| System | 10 or 11, 64-bit | 7 or later, 64-bit |
| Processor | any 64-bit Intel or AMD | ARM; some older ones cannot run the analysis, and the app tells you |
| Memory | 4 GB (estimate) | 4 GB (estimate) |
| Free space | 140 MB, plus your games | 140 MB, plus your games |

On a PC each engine takes about 170 MB of memory. If your device is short of it, lower
the number of engines in the **Engine** panel. The app needs the internet only to
download games and to check for a new version.

[Version 1.0.0](../../releases/tag/v1.0.0), which opens in the browser, is still
there but no longer developed.

## What it does

- Tags every move, from Brilliant to Blunder, and draws an arrow to the best one
  when you go wrong.
- Sums up the game with accuracy, an estimated Elo for each player and a chart of
  who was winning.
- Lets you try other moves on the board: each one gets its tag, as if you had
  played it.
- Gives you a free board to set up any position, explore it and save it.
- Lists the games of any month, Lichess included.
- Keeps games and reviews on the device: a finished review opens again at once.
- Gives you puzzles near your level, while the analysis runs or whenever you like,
  with an Elo that follows your results.
- Speaks Italian and English, in a light or a dark theme.

On the phone, the summary of the same game and two of its moves:

<img alt="The app on a phone: the summary, a blunder with the better move, and a brilliant move" src="docs/media/app-phone.png" width="720">

## What comes next

A website to download the app from. This is a mockup, so its buttons, versions and
file sizes are examples.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/site-dark.png">
  <img alt="Mockup of the website on a computer, with the review screen of the app on a desktop and on a phone" src="docs/media/site-light.png">
</picture>

## Development

[DEVELOPMENT.md](DEVELOPMENT.md) covers the setup, how the analysis works, the
tests and the builds.

Code, texts and drawings were made with the help of AI, directed and checked by
the developer.

## Disclaimer

This is a personal, non-commercial project, not affiliated with or endorsed by
any chess platform. It downloads games only through the platform's public API,
whose terms and rate limits you are responsible for respecting. The analysis runs
on your device, and no server of this project receives your games.

## License and credits

Chess Review is free software under the [GNU GPL 3](LICENSE), or any later version.

- The engine is [Stockfish 19](https://github.com/official-stockfish/Stockfish/tree/sf_19) (GPL 3).
- The accuracy formula is adapted from [lila](https://github.com/lichess-org/lila),
  the software of Lichess ([AGPL 3](core/LICENSE-AGPL.txt)).
- The [puzzles](https://database.lichess.org/) and the
  [openings](https://github.com/lichess-org/chess-openings) come from Lichess (CC0).
- Lichess ratings are converted with the data of
  [Théophile Wallez](https://github.com/theophile-wallez/lichess-chesscom-ratings)
  (CC BY 4.0).

The app lists the other libraries, with every license text, under **Credits and
licenses**; the same text is in [licenses.txt](app/ui/licenses.txt).
