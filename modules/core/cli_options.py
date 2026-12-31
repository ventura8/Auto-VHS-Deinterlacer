"""The command line's own switches, taken out before what is left is read as files and folders."""

import sys

NO_PAUSE_FLAG = "--no-pause"
# The launcher's switch (auto_deinterlancer_tui.py), accepted here too: auto_deinterlancer.py is always the plain console.
NO_TUI_FLAG = "--no-tui"
FILES_FROM_FLAG = "--files-from-stdin"
HELP_FLAGS = frozenset(("-h", "--help"))
HELP = """\
Auto-VHS-Deinterlacer

Usage:
  start.sh | start.bat [options] [file or folder ...]

Options:
  -h, --help   Show this help message and exit.
  --no-pause   Exit without waiting for Enter; the text interface closes when
               its run is done.
  --no-tui     Plain console instead of the full-screen interface that start.sh
               and start.bat open (also AUTO_VHS_TUI=0).
  --files-from-stdin
               Read more paths from standard input, one a line.

With no arguments the full-screen interface opens. The plain console asks for a
file instead; Enter there scans the 'input' folder. Each result is written
beside its source. Settings are in config.yaml."""


def wants_help(argv):
    """Whether the arguments ask for the help screen."""
    return not HELP_FLAGS.isdisjoint(argv)


def strip_flag(argv):
    """``argv`` without ``--no-pause``, and whether it was there."""
    kept = [arg for arg in argv if arg != NO_PAUSE_FLAG]
    return kept, len(kept) != len(argv)


def expand_file_list(argv):
    """``argv`` with the switch replaced by the paths on standard input: a long queue does not fit a Windows command line."""
    if FILES_FROM_FLAG not in argv:
        return argv
    at = argv.index(FILES_FROM_FLAG)
    _flag, *after = argv[at:]
    # Not splitlines(): a file name may hold other line separators, such as U+2028.
    lines = [line.removesuffix("\r") for line in sys.stdin.buffer.read().decode("utf-8").split("\n")]
    return [*argv[:at], *filter(None, lines), *after]


def paths_only(argv):
    """``argv`` as files and folders only, and whether the closing pause was turned off."""
    kept, no_pause = strip_flag(argv)
    return expand_file_list([arg for arg in kept if arg != NO_TUI_FLAG]), no_pause
