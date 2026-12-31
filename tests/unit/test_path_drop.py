"""What terminals type for dropped files (modules/core/path_drop.py)."""

import re

import pytest

from modules.core import path_drop
from modules.core.path_drop import paths_in


@pytest.fixture(name="tapes")
def _tapes(tmp_path):
    folder = tmp_path / "my tapes"
    folder.mkdir()
    files = [folder / "tape one.mp4", folder / "it's two.mkv", folder / "100% & more #3.avi"]
    for file in files:
        file.write_bytes(b"0")
    return files


def test_windows_terminal_quotes_several_paths(tapes):
    """Windows terminal quotes several paths."""
    assert paths_in(" ".join(f'"{path}"' for path in tapes), windows=True) == tapes
    assert paths_in("".join(f'"{path}"' for path in tapes), windows=True) == tapes


def test_an_unquoted_path_with_spaces_is_one_path(tapes):
    """An unquoted path with spaces is one path."""
    assert paths_in(str(tapes[0]), windows=True) == [tapes[0]]
    assert paths_in(str(tapes[1]), windows=False) == [tapes[1]]


def test_powershell_form(tapes):
    """Powershell form."""
    assert paths_in(f"& '{tapes[0]}'", windows=True) == [tapes[0]]
    doubled = str(tapes[1]).replace("'", "''")
    assert paths_in(f"& '{doubled}'", windows=True) == [tapes[1]]


def test_shell_escaped_and_single_quoted_paths(tapes):
    """Shell escaped and single quoted paths."""
    escaped = " ".join(re.sub(r"([ '&#%\\])", r"\\\1", str(path)) for path in tapes)
    assert paths_in(escaped + " ", windows=False) == tapes
    assert paths_in(f"'{tapes[0]}' '{tapes[2]}'", windows=False) == [tapes[0], tapes[2]]


def test_file_addresses_one_a_line(tapes):
    """File addresses one a line."""
    assert paths_in("\r\n".join(path.as_uri() for path in tapes)) == tapes


@pytest.mark.parametrize(
    ("address", "path"),
    [
        ("file://C:/a%20b.mp4", "C:/a b.mp4"),
        ("file:///C:/a.mp4", "C:/a.mp4"),
        ("file://localhost/t/a.mp4", "/t/a.mp4"),
        ("file://nas/t/a.mp4", "//nas/t/a.mp4"),
        ("plain", "plain"),
    ],
)
def test_addresses_become_paths(address, path):
    """Addresses become paths."""
    assert getattr(path_drop, "_from_uri")(address) == path


def test_a_missing_path_is_reported_whole():
    """A missing path is reported whole."""
    assert [str(path) for path in paths_in("no such tape.mp4", windows=True)] == ["no such tape.mp4"]
    assert [str(path) for path in paths_in("it's missing", windows=False)] == ["it's missing"]


def test_nothing_and_repeats(tapes):
    """Nothing and repeats."""
    assert paths_in("  \n ") == []
    assert paths_in(f"{tapes[0]}\n{tapes[0]}") == [tapes[0]]


def test_an_unknown_system_is_asked_and_quotes_that_do_not_close_are_text(tapes, monkeypatch):
    """An unknown system is asked and quotes that do not close are text."""
    monkeypatch.setattr(path_drop.sys, "platform", "linux")
    assert paths_in(f"{tapes[0]}") == tapes[:1]


def test_text_no_path_can_hold_does_not_exist():
    """Text no path can hold does not exist."""
    assert getattr(path_drop, "_exists")("a\0b") is False
