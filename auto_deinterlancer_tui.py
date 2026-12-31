#!/usr/bin/env python3
"""What start.bat and start.sh open: the full-screen interface, or the plain console where it cannot run.

`auto_deinterlancer.py` is the plain console and does every deinterlacing, the interface's too (as a child). It is run
from here only when the interface is not: loading it probes the hardware and starts a new debug log.
"""

import runpy
import sys
from pathlib import Path

from modules.core import cli_options
from modules.tui import launch

CONSOLE = Path(__file__).resolve().with_name("auto_deinterlancer.py")


def main():
    """Runs the app; returns the process exit status."""
    if cli_options.wants_help(sys.argv[1:]):
        print(cli_options.HELP)
        return 0
    outcome = launch.run(sys.argv[1:])
    if not isinstance(outcome, launch.PlainConsole):
        return outcome
    sys.argv[1:] = outcome.argv
    runpy.run_path(str(CONSOLE), run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
