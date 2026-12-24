# Chess Review

Review your chess games on your own computer. Type your username, pick a game,
and [Stockfish](https://stockfishchess.org/) goes through it move by move: a tag
for each move, the accuracy of both players, and the move you should have played.

> [!NOTE]
> This branch holds version 1.0.0, which works today on Windows. The project is
> being rebuilt as an app for Windows and Android on the
> [`restructure`](../../tree/restructure) branch.

## Use version 1.0.0

1. Download `ChessReview-windows.zip` from [Releases](../../releases) and
   extract it.
2. Double-click `ChessReview.exe`. Your browser opens on the app.
3. Search your username and click **Analyze** on a game. It takes one to three
   minutes, with a puzzle to solve while you wait.

If Windows SmartScreen stops it, choose **More info**, then **Run anyway**: the
program is not code-signed.

![Reviewing a game in version 1.0.0](docs/media/review.gif)

The [1.0.0 guide](../../blob/v1.0.0/README.md) explains how to use it from your
phone, change the settings and fix common problems.

## What is changing on `restructure`

- **Done:** the analysis has been corrected and rewritten. It is faster, its move
  tags and accuracy have been tuned again, and a game gets the same review on the
  PC and on the phone.
- **Done:** the Windows and Android apps, with games from Lichess too.
- **Next:** a new design.
- **Later:** a website to download the app from.

There is no installer for the new version yet, but you can
[build it yourself](../../blob/restructure/DEVELOPMENT.md#build).

## A first look at the new app

You install it on the PC or on the phone, and neither needs the other or a
browser. The look is still the old one.

![The new app on a PC: a move tried on the board, with its tag](docs/media/app-pc.png)

Paul Morphy won this game at the Paris Opera in 1858. He took the pawn on b5;
here the bishop goes to e2 instead, and the app tags the move as a miss.

New since 1.0.0:

- the games of past months, and those from Lichess;
- finished reviews that open again at once;
- a free board to set up a position, explore it and save it;
- reviews without a network, for the games already downloaded.

On the phone, the summary and two of the moves:

<img alt="The new app on a phone: the summary, a mistake with its explanation and a brilliant move" src="docs/media/app-phone.png" width="720">

## The future website and app

These are mockups. The download buttons, versions and file sizes are examples,
and the design may still change. The final site will also be in English.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/site-dark.png">
  <img alt="Mockup of the website on a computer, with the review screen of the app on a desktop and on a phone" src="docs/media/site-light.png">
</picture>

On a phone:

<img alt="Mockup of the website on a phone, next to the review screen of the app" src="docs/media/site-phone.png" width="480">

## Disclaimer

This is a personal, non-commercial project, not affiliated with or endorsed by
any chess platform. It downloads games only through the platform's public API,
whose terms and rate limits you are responsible for respecting. The analysis runs
on your device, and no server of this project receives your games.

## Technical notes

- Version 1.0.0 is a Flask server with python-chess and Stockfish. To run it from
  source, see the
  [development setup](../../blob/v1.0.0/README.md#development-setup).
- The new analysis is a Rust library. It was checked field by field against the
  Python version before its rules were tuned. At depth 15 an average game takes
  about 9 seconds on a four-core laptop and about 25 on a mid-range Android phone.
- The apps on `restructure` run that library, inside [Tauri](https://tauri.app/).
- Commands, tests and the builds are in the
  [guide of `restructure`](../../blob/restructure/DEVELOPMENT.md).
- [Stockfish](https://github.com/official-stockfish/Stockfish) is GPL-3.0. It is
  in the release zip, not in this repository.
- The [puzzles](https://database.lichess.org/) and the
  [openings](https://github.com/lichess-org/chess-openings) used on
  `restructure` come from Lichess, under CC0. The chess pieces are by Colin M.L.
  Burnett (CC BY-SA 3.0).
