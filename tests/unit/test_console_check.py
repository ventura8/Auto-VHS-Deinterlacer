"""Terminal detection shared by the launcher, the prompt and the closing pause (modules/core/console_check.py)."""

import io
from unittest.mock import MagicMock, patch

import pytest

from modules.core import console_check


class _TtyStream:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        """Isatty, as the test wants it."""
        return self._tty

    def fileno(self):
        """Fileno, as the test wants it."""
        return 0


def test_a_stream_that_is_not_a_tty_is_no_terminal():
    """A stream that is not a tty is no terminal."""
    assert console_check.is_terminal(_TtyStream(False)) is False


@pytest.mark.parametrize(("platform_name", "console", "expected"), [("win32", False, False), ("win32", True, True), ("linux", False, True)])
def test_the_windows_console_is_asked_only_on_win32(platform_name, console, expected):
    """The windows console is asked only on win32."""
    with patch.object(console_check.sys, "platform", platform_name), patch.object(console_check, "windows_console", return_value=console):
        assert console_check.is_terminal(_TtyStream(True)) is expected


def test_windows_console_reads_the_console_mode_of_the_handle():
    """Windows console reads the console mode of the handle."""
    msvcrt, fake_ctypes = MagicMock(), MagicMock()
    fake_ctypes.windll.kernel32.GetConsoleMode.return_value = 1
    msvcrt.get_osfhandle.return_value = 7
    with patch.object(console_check, "ctypes", fake_ctypes), patch.object(console_check.importlib, "import_module", return_value=msvcrt):
        assert console_check.windows_console(3) is True
    msvcrt.get_osfhandle.assert_called_once_with(3)


def test_a_missing_piped_or_closed_stdin_is_no_console():
    """A missing piped or closed stdin is no console."""
    closed = io.StringIO("")
    closed.close()
    for stdin in (None, io.StringIO(""), closed):
        with patch.object(console_check.sys, "stdin", stdin):
            assert console_check.stdin_is_console() is False


def _windows(console, owner, visible):
    answers = MagicMock()
    answers.windll.kernel32.GetConsoleWindow.return_value = console
    answers.windll.user32.GetWindow.return_value = owner
    answers.windll.user32.IsWindowVisible.side_effect = lambda window: window in visible
    return patch.object(console_check, "ctypes", answers), patch.object(console_check.sys, "platform", "win32")


@pytest.mark.parametrize(
    ("console", "owner", "visible", "expected"),
    [(0, 0, (), False), (1, 0, (1,), True), (1, 0, (), False), (1, 2, (2,), True)],
)
def test_the_console_window_or_the_terminal_that_owns_it_is_seen(console, owner, visible, expected):
    """The console window or the terminal that owns it is seen."""
    windll, platform = _windows(console, owner, visible)
    with windll, platform:
        assert console_check.console_window_visible() is expected


def test_a_console_that_cannot_be_asked_is_not_seen():
    """A console that cannot be asked is not seen."""
    with patch.object(console_check.sys, "platform", "win32"), patch.object(console_check, "ctypes", object()):
        assert console_check.console_window_visible() is False


@pytest.mark.parametrize("tty", [True, False])
def test_a_person_needs_both_streams(tty):
    """A person needs both streams."""
    streams = {"stdin": _TtyStream(True), "stdout": _TtyStream(tty), "platform": "linux"}
    with patch.multiple(console_check.sys, **streams):
        assert console_check.person_present() is tty


def test_a_closed_stdout_is_no_person():
    """A closed stdout is no person."""
    closed = io.StringIO("")
    closed.close()
    with patch.multiple(console_check.sys, stdin=_TtyStream(True), stdout=closed, platform="linux"):
        assert console_check.person_present() is False
