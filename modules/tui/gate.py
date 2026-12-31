"""Whether the text interface can run here; every no is a reason, and the plain console takes over."""

import ctypes
import importlib.util
import os
import shutil
import sys

from modules.core import console_check
from modules.core.cli_options import HELP_FLAGS, NO_TUI_FLAG

TUI_ENV = "AUTO_VHS_TUI"
MIN_COLUMNS, MIN_ROWS = 60, 18
_PLAIN_FLAGS = HELP_FLAGS | {NO_TUI_FLAG}
_OFF = ("0", "false", "no", "off")
_ON = ("1", "true", "yes", "on")
_SPI_GETSCREENREADER = 0x0046


def _setting(environ):
    return environ.get(TUI_ENV, "").strip().lower()


def screen_reader_running():
    """Whether Windows says a screen reader is on: it reads lines, not a screen that redraws itself."""
    if sys.platform != "win32":
        return False
    flag = ctypes.c_int(0)
    try:
        return bool(getattr(ctypes, "windll").user32.SystemParametersInfoW(_SPI_GETSCREENREADER, 0, ctypes.byref(flag), 0) and flag.value)
    except (AttributeError, OSError):
        return False


def _too_small():
    size = shutil.get_terminal_size((80, 24))
    if size.columns < MIN_COLUMNS or size.lines < MIN_ROWS:
        return f"the window is {size.columns}x{size.lines}; it needs {MIN_COLUMNS}x{MIN_ROWS}"
    return None


def _missing_library():
    return "Textual is not installed; run the installer again to get it" if importlib.util.find_spec("textual") is None else None


def _dumb_terminal(environ):
    return "this terminal cannot draw it (TERM=dumb)" if environ.get("TERM", "").lower() == "dumb" else None


def _screen_reader():
    return f"a screen reader is running ({TUI_ENV}=1 opens it anyway)" if screen_reader_running() else None


def silent_no(argv, environ):
    """A no nobody needs explained: asked for, a help screen, or no person at the terminal."""
    if not _PLAIN_FLAGS.isdisjoint(argv) or _setting(environ) in _OFF:
        return True
    return not console_check.person_present()


def obstacle(environ=None):
    """Why this terminal cannot show the interface, in words, or None."""
    environ = os.environ if environ is None else environ
    checks = [_missing_library(), _dumb_terminal(environ)]
    if _setting(environ) not in _ON:
        checks += [_screen_reader(), _too_small()]
    return next(filter(None, checks), None)
