"""Opens the text interface where it can run, and says what the plain console has to do where it cannot."""

import contextlib
import importlib
import os
from dataclasses import dataclass
from pathlib import Path

from modules.core import cli_options

from . import gate

# start.bat keeps the window open after the app; it leaves that out when this file exists: the person closed the
# interface themselves.
CLOSED_ENV = "AUTO_VHS_CLOSED_FILE"


@dataclass
class PlainConsole:
    """The plain console takes over, with these arguments."""

    argv: list


class Contained:
    """Any error inside the block is said and goes no further: whatever breaks here, the plain console still works."""

    def __init__(self, meaning):
        self.meaning = meaning

    def __enter__(self):
        return self

    def __exit__(self, kind, error, _trace):
        if not isinstance(error, Exception):
            return False
        print(f">> {self.meaning}: {kind.__name__}: {error}")
        return True


def _without_switches(argv):
    return [arg for arg in argv if arg != gate.NO_TUI_FLAG]


def run(argv, environ=None):
    """The exit status of a run in the interface, or a `PlainConsole`."""
    environ = os.environ if environ is None else environ
    if gate.silent_no(argv, environ):
        return PlainConsole(_without_switches(argv))
    reason = gate.obstacle(environ)
    if reason:
        print(f">> Plain console: {reason}.")
        return PlainConsole(argv)
    with Contained("Plain console: the text interface could not be loaded"):
        return _show(importlib.import_module("modules.tui.app").DeinterlacerApp, argv, environ)
    return PlainConsole(argv)


def _show(app_class, argv, environ):
    paths, no_pause = cli_options.strip_flag(argv)
    launcher_waits = bool(environ.get(CLOSED_ENV))
    app = app_class([Path(path) for path in paths], close_when_done=no_pause and not launcher_waits)
    try:
        with Contained("The text interface stopped"):
            app.run()
    finally:
        app.shut_down()
    if app.outcome is None:
        return _take_over(app, paths, no_pause)
    _say_goodbye(app, environ)
    return app.outcome


def _take_over(app, paths, no_pause):
    """The interface broke down: the plain console goes on with the files that are not finished yet."""
    print(">> The text interface stopped working. Going on in the plain console (AUTO_VHS_TUI=0 always uses it).")
    left = [str(path) for path in app.unfinished()] or paths
    return PlainConsole([*left, *([cli_options.NO_PAUSE_FLAG] if no_pause else [])])


def _say_goodbye(app, environ):
    """What was done, left in the terminal after the interface is gone."""
    if len(app.queue) and app.phase != "queue":
        print(app.summary().replace(" See the log (Ctrl+L) for the reason.", " The reasons are in auto_vhs_debug.txt."))
        for entry in app.queue.having("done", "already"):
            print(f"  {entry.output}")
    marker = environ.get(CLOSED_ENV)
    if marker:
        _leave(Path(marker))


def _leave(marker):
    with contextlib.suppress(OSError):
        marker.write_text("closed\n", encoding="utf-8")
