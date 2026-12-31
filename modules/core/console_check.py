"""Whether a stream is a terminal a person sits at. Imports nothing of the app."""

import ctypes
import importlib
import sys

_GW_OWNER = 4


def windows_console(fd):
    """True when the Windows handle behind `fd` is a console: GetConsoleMode succeeds on nothing else.

    `msvcrt` exists on Windows only, so it is imported by name here: a static import fails the
    Linux CI's pylint (E0401) though this function only runs on win32.
    """
    msvcrt = importlib.import_module("msvcrt")
    mode = ctypes.c_uint32(0)
    return bool(getattr(ctypes, "windll").kernel32.GetConsoleMode(msvcrt.get_osfhandle(fd), ctypes.byref(mode)))


def is_terminal(stream):
    """isatty, made strict on Windows, where the NUL device a detached stdin opens also reports a tty."""
    if not stream.isatty():
        return False
    return windows_console(stream.fileno()) if sys.platform == "win32" else True


def stdin_is_console():
    """True when a person can answer a prompt: stdin is an open terminal.

    A batch launched with stdin detached (DEVNULL), piped or closed gets False, so no prompt
    waits on it; a closed stream raises ValueError on isatty and counts as no console.
    """
    try:
        return sys.stdin is not None and is_terminal(sys.stdin)
    except (AttributeError, ValueError, OSError):
        return False


def _stdout_is_terminal():
    """True when stdout is an open terminal (a file or a pipe means nobody reads it)."""
    try:
        return sys.stdout is not None and is_terminal(sys.stdout)
    except (AttributeError, ValueError, OSError):
        return False


def console_window_visible():
    """True when this process's console has a window a person can see.

    A hidden conhost (Start-Process -WindowStyle Hidden, CREATE_NO_WINDOW) reads False. Under a pseudo console
    (Windows Terminal) the console's window is a hidden stand-in owned by the terminal's window, so the owner counts.
    Off Windows a terminal on stdin and stdout is enough.
    """
    if sys.platform != "win32":
        return True
    try:
        return _win_console_visible()
    except (AttributeError, OSError):
        return False


def _win_console_visible():
    """GetConsoleWindow, then its own or its owner's visibility; HWNDs typed as pointers so none is truncated."""
    hwnd_t = ctypes.c_void_p
    windll = getattr(ctypes, "windll")
    kernel32, user32 = windll.kernel32, windll.user32
    kernel32.GetConsoleWindow.restype = hwnd_t
    user32.GetWindow.argtypes = (hwnd_t, ctypes.c_uint)
    user32.GetWindow.restype = hwnd_t
    user32.IsWindowVisible.argtypes = (hwnd_t,)
    hwnd = kernel32.GetConsoleWindow()
    if not hwnd:
        return False
    owner = user32.GetWindow(hwnd, _GW_OWNER)
    return bool(user32.IsWindowVisible(hwnd) or (owner and user32.IsWindowVisible(owner)))


def person_present():
    """True when stdin and stdout are terminals and the console's window can be seen."""
    return all(check() for check in (stdin_is_console, _stdout_is_terminal, console_window_visible))
