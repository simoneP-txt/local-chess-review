# Chess Review

Review your chess games on your own device. Type your username, pick a game, and
[Stockfish](https://stockfishchess.org/) goes through it move by move: a tag for
each move, the accuracy of both players, and the move you should have played.

The app is completely free, and reviews work offline on the games you have already
downloaded.

![The app on a PC: the board, a blunder with its tag, and an arrow to the better move](site/img/en/pc-51.webp)

*In this made-up game White moves the bishop to d4 and throws the win away. The arrow
shows the better move: the queen to e3.*

## Download

**[Download it from the website](https://simonep-txt.github.io/local-chess-review/en/)**,
for Windows and Android. The page also says what to do when Windows or Android ask for
a confirmation. An update keeps your games and reviews.

On a Mac, an iPhone or Linux there is no app to install: Chess Review works
[in the browser](https://simonep-txt.github.io/local-chess-review/app/), with Safari 17.4,
Chrome 119, Firefox 121 or later. The analysis runs on your device there too.

GitHub builds both packages from the code of this repository, and
[anyone can check it](DEVELOPMENT.md#check-a-package).

What the app needs:

| | Windows | Android |
| --- | --- | --- |
| System | 10 or 11, 64-bit | 7 or later, 64-bit: some low-cost phones have a 32-bit Android, and the app does not install there |
| Processor | any 64-bit Intel or AMD | ARM; some older ones cannot run the analysis, and the app tells you |
| Memory | 4 GB (estimate) | 4 GB (estimate) |
| Free space | 140 MB, plus your games | 140 MB, plus your games |

On a PC each engine takes about 170 MB of memory. If your device is short of it, lower
the number of engines in the **Engine** panel.

The app uses the internet to download games, player profiles and pictures, to check
for a new version, and to report a crash if you choose to. On Windows the installer
also downloads WebView2 from Microsoft, the system part that draws the pages, if your
PC does not have it.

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
- Speaks Italian, English, Spanish, French and German, in a light or a dark theme.

On the phone, the summary of the same game, one of its moves and a puzzle:

<img alt="The summary: accuracy, Elo and moves by class of both players" src="site/img/en/phone-summary.webp" width="240">
<img alt="The review: a brilliant queen move with its tag" src="site/img/en/phone-53.webp" width="240">
<img alt="A puzzle: White to move, with its difficulty and the player's Elo" src="site/img/en/phone-puzzle.webp" width="240">

## Development

[DEVELOPMENT.md](DEVELOPMENT.md) covers the setup, how the app and the analysis work,
the tests, the builds and the website.

Code, texts and drawings were made with the help of AI, directed and checked by
the developer.

## Disclaimer

This is a personal, non-commercial project. It is not affiliated with, endorsed by or
sponsored by Chess.com or Lichess: their names only say where the games come from. It
downloads games only through their public APIs, whose terms and rate limits you are
responsible for respecting. The analysis runs on your device, and no server of this
project receives your games.

## License and credits

Chess Review is free software under the [GNU GPL 3](LICENSE), or any later version.

- The engine is [Stockfish 19](https://github.com/official-stockfish/Stockfish/tree/sf_19) (GPL 3).
- The accuracy formula and some chess terms in Spanish, French and German are adapted
  from [lila](https://github.com/lichess-org/lila), the software of Lichess
  ([AGPL 3](core/LICENSE-AGPL.txt)).
- The [puzzles](https://database.lichess.org/) and the
  [openings](https://github.com/lichess-org/chess-openings) come from Lichess (CC0).
- Lichess ratings are converted with the data of
  [Théophile Wallez](https://github.com/theophile-wallez/lichess-chesscom-ratings)
  (CC BY 4.0).

The app lists the other libraries, with every license text, under **Credits and
licenses**; the same text is in [licenses.txt](app/ui/licenses.txt).
