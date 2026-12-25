"""engine/puzzles.db and the scripts that build it.

Only the check of the real file needs engine/puzzles.db, and it opens the file read only.
The tests of the scripts run on a temporary DB and on a fake download.
"""
import io
import sqlite3
import sys
from contextlib import closing
from unittest.mock import MagicMock

import chess
import pytest
import requests
import zstandard

from scripts import download_puzzles, trim_puzzles

HEADER = b"PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags\n"


def fake_download(monkeypatch, content):
    """Replaces requests.get: the download gives content, compressed."""
    get = MagicMock()
    get.return_value.__enter__.return_value.raw = io.BytesIO(zstandard.compress(content))
    monkeypatch.setattr(download_puzzles.requests, "get", get)


@pytest.fixture
def puzzle_ids(monkeypatch, tmp_path):
    """Points the download at tmp_path, next to a DB with one puzzle, old. Returns a reader of the DB's ids."""
    db = tmp_path / "puzzles.db"
    # Both paths before main() runs: on the real ones it would touch engine/puzzles.db.
    monkeypatch.setattr(download_puzzles, "DB_PATH", db)
    monkeypatch.setattr(download_puzzles, "TMP_DB_PATH", tmp_path / "puzzles.tmp.db")
    monkeypatch.setattr(sys, "argv", ["download_puzzles.py"])  # else argparse reads pytest's arguments
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE puzzles (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO puzzles VALUES ('old')")
        conn.commit()

    def ids():
        with closing(sqlite3.connect(db)) as conn:
            return [row[0] for row in conn.execute("SELECT id FROM puzzles")]

    return ids


@pytest.mark.skipif(not trim_puzzles.DB_PATH.exists(), reason="engine/puzzles.db is missing")
def test_puzzles_db_has_the_columns_lengths_ratings_and_legal_solutions():
    uri = f"{trim_puzzles.DB_PATH.as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        columns = [row[1] for row in conn.execute("PRAGMA table_info(puzzles)")]
        assert columns == ["id", "fen", "moves", "rating", "themes"]
        assert conn.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0] > 0
        for puzzle_id, fen, moves, rating in conn.execute("SELECT id, fen, moves, rating FROM puzzles"):
            plies = moves.split()
            assert len(plies) >= 2 and len(plies) % 2 == 0, puzzle_id
            assert 400 <= rating <= 2800, puzzle_id
            board = chess.Board(fen)
            for uci in plies:
                move = chess.Move.from_uci(uci)
                assert board.is_legal(move), (puzzle_id, uci)
                board.push(move)


def test_trim_keeps_top_band(tmp_path):
    db = tmp_path / "puzzles.db"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE puzzles (id TEXT PRIMARY KEY, rating INTEGER)")
        conn.executemany("INSERT INTO puzzles VALUES (?, ?)", [("a", 2799), ("b", 2800)])
        conn.commit()

    trim_puzzles.trim(db, per_band=10)

    with closing(sqlite3.connect(db)) as conn:
        assert sorted(row[0] for row in conn.execute("SELECT rating FROM puzzles")) == [2799, 2800]


# é is c3 a9 in UTF-8. The text is read 8 KiB at a time: here the first piece ends between the two bytes.
@pytest.mark.parametrize("content, last", [
    (b"a" * 8191 + b"\xc3\xa9\n", "a" * 8191 + "é\n"),
    (b"a" * 8191 + b"\xc3\xa9", "a" * 8191 + "é"),
    (b"abc\xc3", "abc\ufffd"),
], ids=["split-character", "last-row-without-newline", "stream-ends-inside-the-character"])
def test_stream_csv_keeps_split_utf8(monkeypatch, content, last):
    fake_download(monkeypatch, content)
    assert list(download_puzzles.stream_csv(keep_csv=False)) == [last]


def test_keep_csv_writes_the_file_as_it_came(monkeypatch, tmp_path):
    content = HEADER + 'é,"a, b",\n'.encode()
    monkeypatch.setattr(download_puzzles, "CSV_PATH", tmp_path / "puzzles.csv")
    fake_download(monkeypatch, content)
    list(download_puzzles.stream_csv(keep_csv=True))
    assert (tmp_path / "puzzles.csv").read_bytes() == content


def test_download_error_keeps_the_old_db(monkeypatch, puzzle_ids):
    monkeypatch.setattr(download_puzzles.requests, "get", MagicMock(side_effect=requests.ConnectionError("offline")))
    with pytest.raises(requests.ConnectionError):
        download_puzzles.main()
    assert puzzle_ids() == ["old"]


def test_download_without_puzzles_keeps_the_old_db(monkeypatch, puzzle_ids):
    fake_download(monkeypatch, HEADER)
    with pytest.raises(SystemExit) as exit_info:
        download_puzzles.main()
    assert exit_info.value.code == 1
    assert puzzle_ids() == ["old"]


def test_download_keeps_every_length_that_ends_with_a_move_of_the_player(monkeypatch, puzzle_ids):
    row = "{},4k3/8/8/8/8/8/4P3/4K3 w - - 0 1,{},1500,75,95,500,mate,url,{}"
    rows = [row.format(f"p{n}", " ".join(["e2e4"] * n), chr(10)) for n in (1, 2, 3, 4, 6, 10)]
    fake_download(monkeypatch, HEADER + "".join(rows).encode())
    download_puzzles.main()
    assert set(puzzle_ids()) == {"p2", "p4", "p6", "p10"}


def test_download_replaces_the_old_db(monkeypatch, puzzle_ids):
    fake_download(monkeypatch, HEADER + b"new,4k3/8/8/8/8/8/4P3/4K3 w - - 0 1,e2e4 e8d7,1500,75,95,500,mate,url,\n")
    download_puzzles.main()
    assert puzzle_ids() == ["new"]
    assert not download_puzzles.TMP_DB_PATH.exists()
