"""The paths in what a terminal types when files are dropped on it (or a path is pasted), for the prompt and the TUI.

Terminals agree on nothing here:

- Windows Terminal and conhost quote a path with double quotes (conhost only one that holds a space), several paths with
  spaces between or nothing at all; PowerShell's own habit is `& 'C:\\a tape.mp4'`, a quote in it doubled;
- macOS Terminal, iTerm2 and most Linux terminals escape it for the shell (`/tapes/a\\ tape.mp4`) or single-quote it;
- some file managers hand over `file://` addresses, percent-encoded, one a line.

A line that is an existing path as it stands is that path, whatever characters it holds.
"""

import re
import shlex
import sys
from itertools import chain
from pathlib import Path
from urllib.parse import unquote, urlsplit

_WINDOWS_TOKEN = re.compile(r"\"([^\"]+)\"|'((?:[^']|'')+)'|(\S+)")
_DRIVE = re.compile(r"^/?([A-Za-z]:[\\/].*)$", re.DOTALL)


def _from_uri(text):
    """The path a `file://` address names; any other text as it is."""
    scheme, mark, rest = text.partition("://")
    if not mark or scheme.lower() != "file":
        return text
    drive = _DRIVE.match(rest)
    if drive:
        return unquote(drive.group(1))
    parts = urlsplit(text.replace("#", "%23").replace("?", "%3F"))
    host = "" if parts.netloc.lower() in ("", "localhost") else f"//{parts.netloc}"
    return host + unquote(parts.path)


def _unquoted(text):
    """`text` without the quotes around it, when it is one quoted path."""
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'" and text[0] not in text[1:-1]:
        return text[1:-1]
    return text


def _exists(text):
    try:
        return bool(text) and Path(text).exists()
    except (OSError, ValueError):
        return False


def _windows_tokens(line):
    return [double or single.replace("''", "'") or bare for double, single, bare in _WINDOWS_TOKEN.findall(line)]


def _posix_tokens(line):
    try:
        return shlex.split(line)
    except ValueError:
        return [line]


def _line_paths(line, windows):
    """One line's paths: the line itself when it exists, else its quoted or escaped parts."""
    line = line.strip().removeprefix("& ").strip()
    whole = _from_uri(_unquoted(line))
    if _exists(whole):
        return [whole]
    tokens = _windows_tokens(line) if windows else _posix_tokens(line)
    parts = list(map(_from_uri, tokens))
    # An unquoted name with a space in it that does not exist is reported whole, not as its pieces.
    return parts if any(map(_exists, parts)) else [whole]


def paths_in(text, windows=None):
    """The paths in dropped, pasted or typed `text`, in order, each once. They may not exist: the caller says so."""
    if windows is None:
        windows = sys.platform == "win32"
    found = chain.from_iterable(_line_paths(line, windows) for line in text.splitlines())
    return [Path(path) for path in dict.fromkeys(found) if path]
