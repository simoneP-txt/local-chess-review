# Chess Review

Review your chess games on your own device. Type your username, pick a game, and
[Stockfish](https://stockfishchess.org/) goes through it move by move: a tag for
each move, the accuracy of both players, and the move you should have played.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/site-dark.png">
  <img alt="Mockup of the website on a computer, with the review screen of the app on a desktop and on a phone" src="docs/media/site-light.png">
</picture>

*Mockup: the buttons, versions and file sizes are examples, and the design may
still change.*

## Download

The app for Windows and Android works, but there is no installer to download yet:
the new design comes first. When it is ready you will find it in
[Releases](../../releases). Until then you can
[build it yourself](DEVELOPMENT.md#build).

The old version, which runs on Windows and opens in the browser, is on the
[`main`](../../tree/main) branch.

## What it does

- Tags every move, from Brilliant to Blunder, and draws an arrow to the best one
  when you go wrong.
- Sums up the game with accuracy, an estimated Elo for each player and a chart of
  who was winning.
- Lets you try other moves on the board: each one gets its tag, as if you had
  played it.
- Gives you a free board to set up any position, explore it and save it.
- Lists the games of any month, Lichess included.
- Keeps games and reviews on the device: a finished review opens again at once, and
  you need no network for the games already downloaded.
- Gives you a puzzle to solve while the analysis runs.
- Speaks Italian and English.

## A look at the app

The look is still the one of the old version; the design in the mockup comes next.

![The app on a PC: a move tried on the board, with its tag](docs/media/app-pc.png)

Paul Morphy won this game at the Paris Opera in 1858. He took the pawn on b5;
here the bishop goes to e2 instead, and the app tags the move as a miss.

On the phone, the summary and two of the moves:

<img alt="The app on a phone: the summary, a mistake with its explanation and a brilliant move" src="docs/media/app-phone.png" width="720">

## Where it stands

- **Done:** the new analysis, faster, with its tags and accuracy tuned again, and
  the same on the PC and on the phone.
- **Done:** the Windows and Android apps, with games from Lichess too.
- **Next:** the design you see in the mockup.
- **Later:** a website to download the app from.

## Development

[DEVELOPMENT.md](DEVELOPMENT.md) covers the setup, how the analysis works, the
tests and the builds.

## Disclaimer and credits

This is a personal, non-commercial project, not affiliated with or endorsed by
any chess platform. It downloads games only through the platform's public API,
whose terms and rate limits you are responsible for respecting. The analysis runs
on your device, and no server of this project receives your games.

[Stockfish](https://github.com/official-stockfish/Stockfish) is GPL-3.0 and is not
in this repository. The [puzzles](https://database.lichess.org/) and the
[openings](https://github.com/lichess-org/chess-openings) come from Lichess, under
CC0. Lichess ratings are converted with the lines of
[lichess-chesscom-ratings](https://github.com/theophile-wallez/lichess-chesscom-ratings)
(CC BY 4.0). The chess pieces are by Colin M.L. Burnett (CC BY-SA 3.0); the other files
included in the app are listed in [VENDOR.md](app/ui/vendor/VENDOR.md).
