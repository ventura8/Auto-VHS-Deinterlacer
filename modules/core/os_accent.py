"""The accent colour and the light or dark preference the user chose in the operating system.

- Windows: the fourth entry of Explorer's `AccentPalette`, which is what WinUI's SystemAccentColor shows. DWM's
  `AccentColor` is another value (2026-12-31: `#956b32` there, `#637593` in Settings and in every app).
- macOS: `AppleAccentColor` (unset is the multicolour default, blue) and `AppleInterfaceStyle`.
- Linux: the XDG settings portal (GNOME 47+, KDE Plasma 6), else GNOME's named accent, else KDE's `kdeglobals`.

Whatever cannot be read is None, and the caller keeps its own colour.
"""

import configparser
import importlib
import re
import subprocess
import sys
from pathlib import Path

TIMEOUT_S = 2.0
_PALETTE_ACCENT = 3 * 4
_MAC = {-1: "#8C8C8C", 0: "#FF5257", 1: "#F7821B", 2: "#FFC600", 3: "#62BA46", 4: "#007AFF", 5: "#A550A7", 6: "#F74F9E"}
_MAC_DEFAULT = 4
_GNOME = {
    "blue": "#3584E4",
    "teal": "#2190A4",
    "green": "#3A944A",
    "yellow": "#C88800",
    "orange": "#ED5B00",
    "red": "#E62D42",
    "pink": "#D56199",
    "purple": "#9141AC",
    "slate": "#6F8396",
}
_TRIPLE = re.compile(r"\(\s*([-0-9.eE]+)\s*,\s*([-0-9.eE]+)\s*,\s*([-0-9.eE]+)\s*\)")
_PORTAL = (
    "gdbus call --session --dest org.freedesktop.portal.Desktop --object-path /org/freedesktop/portal/desktop "
    "--method org.freedesktop.portal.Settings.ReadOne org.freedesktop.appearance"
).split()


def _output(*command):
    """The program's output, or "" when it is missing, fails or takes too long."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _hex(red, green, blue):
    return f"#{red:02X}{green:02X}{blue:02X}"


# Windows


def _registry(key, name):
    """A value under HKEY_CURRENT_USER, or None."""
    winreg = importlib.import_module("winreg")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
            return winreg.QueryValueEx(opened, name)[0]
    except OSError:
        return None


def _windows_accent():
    palette = _registry(r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent", "AccentPalette")
    if not isinstance(palette, bytes) or len(palette) < _PALETTE_ACCENT + 3:
        return None
    red, green, blue, *_rest = palette[_PALETTE_ACCENT:]
    return _hex(red, green, blue)


def _windows_dark():
    light = _registry(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme")
    return None if light is None else light == 0


# macOS


def _mac_accent():
    text = _output("defaults", "read", "-g", "AppleAccentColor")
    try:
        return _MAC.get(int(text or _MAC_DEFAULT))
    except ValueError:
        return None


def _mac_dark():
    return _output("defaults", "read", "-g", "AppleInterfaceStyle").lower() == "dark"


# Linux


def _portal_accent():
    """Red, green and blue from 0 to 1; out of range when the user chose none."""
    match = _TRIPLE.search(_output(*_PORTAL, "accent-color"))
    try:
        return _hex_in_range([round(float(value) * 255) for value in match.groups()]) if match else None
    except ValueError:
        return None


def _hex_in_range(parts):
    in_range = [part for part in parts if 0 <= part <= 255]
    return _hex(*in_range) if len(in_range) == 3 else None


def _gnome_accent():
    return _GNOME.get(_output("gsettings", "get", "org.gnome.desktop.interface", "accent-color").strip("'"))


def _kde_accent(home=None):
    """`AccentColor=97,115,145` in `kdeglobals`."""
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        parser.read(Path(home or Path.home()) / ".config" / "kdeglobals", encoding="utf-8")
        parts = [int(value) for value in parser.get("General", "AccentColor", fallback="").split(",")[:3]]
    except (OSError, ValueError, configparser.Error):
        return None
    return _hex_in_range(parts)


def _linux_accent():
    return _portal_accent() or _gnome_accent() or _kde_accent()


def _linux_dark():
    """The portal's color-scheme: 1 prefers dark, 2 light, 0 says nothing."""
    match = re.search(r"uint32 (\d)", _output(*_PORTAL, "color-scheme"))
    return {"1": True, "2": False}.get(match.group(1)) if match else None


def _readers(platform):
    if platform == "win32":
        return _windows_accent, _windows_dark
    return (_mac_accent, _mac_dark) if platform == "darwin" else (_linux_accent, _linux_dark)


def read(platform=None):
    """`(accent, dark)`: `#RRGGBB` or None, and True, False or None."""
    accent, dark = _readers(platform or sys.platform)
    return accent(), dark()
