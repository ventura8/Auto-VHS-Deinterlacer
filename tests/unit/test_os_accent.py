"""The accent colour of Windows, macOS and the Linux desktops (modules/core/os_accent.py)."""

import subprocess
from types import SimpleNamespace

import pytest

from modules.core import os_accent


def _outputs(monkeypatch, answers):
    """`_output` answers by the last word of the command."""
    monkeypatch.setattr(os_accent, "_output", lambda *command: answers.get(command[-1], ""))


def _registry(monkeypatch, values):
    class Key:
        """Key."""

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    def query(_key, name):
        if name not in values:
            raise FileNotFoundError(name)
        return values[name], 3

    fake = SimpleNamespace(HKEY_CURRENT_USER=0, OpenKey=lambda *_: Key(), QueryValueEx=query)
    monkeypatch.setattr(os_accent.importlib, "import_module", lambda _name: fake)


def test_windows_reads_the_palette_entry_settings_shows(monkeypatch):
    """Windows reads the palette entry settings shows."""
    palette = bytes.fromhex("D5E6EC00B4C5D200798BA400637593004D5B7A00323B5A001216350088179800")
    _registry(monkeypatch, {"AccentPalette": palette, "AppsUseLightTheme": 0})
    assert os_accent.read("win32") == ("#637593", True)


@pytest.mark.parametrize("values", [{}, {"AccentPalette": b"short"}])
def test_windows_without_a_palette(monkeypatch, values):
    """Windows without a palette."""
    _registry(monkeypatch, values)
    assert os_accent.read("win32") == (None, None)


@pytest.mark.parametrize(("answer", "accent"), [("", "#007AFF"), ("5", "#A550A7"), ("-1", "#8C8C8C"), ("99", None), ("what", None)])
def test_macos_accents(monkeypatch, answer, accent):
    """Macos accents."""
    _outputs(monkeypatch, {"AppleAccentColor": answer, "AppleInterfaceStyle": "Dark"})
    assert os_accent.read("darwin") == (accent, True)


def test_linux_portal(monkeypatch):
    """Linux portal."""
    _outputs(monkeypatch, {"accent-color": "(<(0.2, 0.4, 1.0)>,)", "color-scheme": "(<uint32 2>,)"})
    assert os_accent.read("linux") == ("#3366FF", False)


@pytest.mark.parametrize("answer", ["(<(-1.0, -1.0, -1.0)>,)", "(<(e, e, e)>,)", ""])
def test_linux_portal_without_an_accent(monkeypatch, answer):
    """Linux portal without an accent."""
    _outputs(monkeypatch, {"accent-color": answer})
    assert getattr(os_accent, "_portal_accent")() is None
    assert getattr(os_accent, "_linux_dark")() is None


def test_gnome_named_accent(monkeypatch):
    """Gnome named accent."""
    _outputs(monkeypatch, {"accent-color": "'purple'"})
    assert getattr(os_accent, "_linux_accent")() == "#9141AC"


@pytest.mark.parametrize(
    ("text", "accent"),
    [
        ("[General]\nAccentColor=97,115,145\n", "#617391"),
        ("[General]\n", None),
        ("AccentColor=1\n", None),
        ("[General]\nAccentColor=a,b,c\n", None),
    ],
)
def test_kde_accent(tmp_path, text, accent):
    """Kde accent."""
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config" / "kdeglobals").write_text(text, encoding="utf-8")
    assert getattr(os_accent, "_kde_accent")(tmp_path) == accent


def test_a_program_that_is_missing_fails_or_hangs_says_nothing(monkeypatch):
    """A program that is missing fails or hangs says nothing."""

    def answer(result):
        def run(*_args, **_kwargs):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(os_accent.subprocess, "run", run)
        return getattr(os_accent, "_output")("x")

    assert answer(FileNotFoundError()) == ""
    assert answer(subprocess.TimeoutExpired("x", 2)) == ""
    assert answer(SimpleNamespace(returncode=1, stdout="no")) == ""
    assert answer(SimpleNamespace(returncode=0, stdout=" yes\n")) == "yes"
