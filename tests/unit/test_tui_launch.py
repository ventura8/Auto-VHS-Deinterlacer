"""When the text interface opens, and how the plain console takes over (modules/tui/gate.py, launch.py)."""

import ctypes
import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import auto_deinterlancer_tui
from modules.tui import app as tui_app
from modules.tui import gate, launch


@pytest.fixture(name="person", autouse=True)
def _person(monkeypatch):
    """A person at a terminal of a usual size, no screen reader."""
    monkeypatch.setattr(gate.console_check, "person_present", lambda: True)
    monkeypatch.setattr(gate, "screen_reader_running", lambda: False)
    monkeypatch.setattr(gate.shutil, "get_terminal_size", lambda *_args, **_options: os.terminal_size((110, 34)))


@pytest.mark.parametrize(("argv", "environ"), [(["--no-tui"], {}), (["-h"], {}), ([], {"AUTO_VHS_TUI": "0"})])
def test_it_stays_shut_without_a_word(argv, environ, capsys):
    """It stays shut without a word."""
    outcome = launch.run([*argv, "a.mp4"], environ)
    assert "a.mp4" in outcome.argv
    assert "--no-tui" not in outcome.argv
    assert capsys.readouterr().out == ""


def test_nobody_at_the_terminal_gets_the_plain_console(monkeypatch):
    """Nobody at the terminal gets the plain console."""
    monkeypatch.setattr(gate.console_check, "person_present", lambda: False)
    assert launch.run(["a.mp4"], {}) == launch.PlainConsole(["a.mp4"])


def test_a_dumb_or_small_terminal(monkeypatch):
    """A dumb or small terminal."""
    assert gate.obstacle({}) is None
    assert "TERM=dumb" in gate.obstacle({"TERM": "dumb"})
    monkeypatch.setattr(gate.shutil, "get_terminal_size", lambda *_args, **_options: os.terminal_size((40, 10)))
    assert "40x10" in gate.obstacle({})
    assert gate.obstacle({"AUTO_VHS_TUI": "1"}) is None


def test_a_screen_reader(monkeypatch):
    """A screen reader."""
    monkeypatch.setattr(gate, "screen_reader_running", lambda: True)
    assert "screen reader" in gate.obstacle({})


def test_without_textual_the_reason_is_printed(monkeypatch, capsys):
    """Without textual the reason is printed."""
    monkeypatch.setattr(gate.importlib.util, "find_spec", lambda _name: None)
    assert launch.run(["a.mp4"], {}) == launch.PlainConsole(["a.mp4"])
    assert "Textual is not installed" in capsys.readouterr().out


def _screen_reader_answer(monkeypatch, windll):
    monkeypatch.undo()
    monkeypatch.setattr(gate.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)
    return gate.screen_reader_running()


def test_the_screen_reader_question(monkeypatch):
    """The screen reader question."""

    def says_yes(_what, _size, flag, _update):
        getattr(flag, "_obj").value = 1
        return 1

    assert _screen_reader_answer(monkeypatch, SimpleNamespace(user32=SimpleNamespace(SystemParametersInfoW=says_yes))) is True
    assert _screen_reader_answer(monkeypatch, SimpleNamespace()) is False
    monkeypatch.setattr(gate.sys, "platform", "linux")
    assert gate.screen_reader_running() is False


class _App:
    """Stands in for the interface: ends as `ending` says."""

    ending = 0

    def __init__(self, paths, close_when_done):
        self.paths, self.close_when_done, self.closed = paths, close_when_done, False
        self.outcome, self.phase, self.queue = None, "results", self
        type(self).last = self

    def __len__(self):
        return 1

    def run(self):
        """Run, as the test wants it."""
        if isinstance(self.ending, Exception):
            raise self.ending
        self.outcome = self.ending

    def shut_down(self):
        """Shut down, as the test wants it."""
        self.closed = True

    def unfinished(self):
        """Unfinished, as the test wants it."""
        return self.paths

    def summary(self):
        """Summary, as the test wants it."""
        return "Finished: 1 deinterlaced."

    def having(self, *_states):
        """Having, as the test wants it."""
        return [SimpleNamespace(output="a_deinterlaced_prores.mov")]


@pytest.fixture(name="fake")
def _fake(monkeypatch):
    monkeypatch.setattr(tui_app, "DeinterlacerApp", _App)
    monkeypatch.setattr(_App, "ending", 0)
    return _App


def test_a_finished_run_leaves_its_summary_and_the_mark_for_start_bat(fake, tmp_path, capsys):
    """A finished run leaves its summary and the mark for start bat."""
    marker = tmp_path / "closed.txt"
    assert launch.run(["--no-pause", "a.mp4"], {launch.CLOSED_ENV: str(marker)}) == 0
    assert (marker.exists(), fake.last.closed, fake.last.close_when_done) == (True, True, False)
    assert "a_deinterlaced_prores.mov" in capsys.readouterr().out


def test_no_pause_closes_it_when_done_and_a_mark_that_cannot_be_left_is_no_error(fake, tmp_path):
    """No pause closes it when done and a mark that cannot be left is no error."""
    assert launch.run(["--no-pause", "a.mp4"], {}) == 0
    assert fake.last.close_when_done is True
    assert launch.run([], {launch.CLOSED_ENV: str(tmp_path / "no" / "folder")}) == 0


@pytest.mark.parametrize("ending", [None, RuntimeError("broken")])
def test_a_breakdown_hands_the_files_to_the_plain_console(fake, monkeypatch, ending, capsys):
    """A breakdown hands the files to the plain console."""
    monkeypatch.setattr(fake, "ending", ending)
    assert launch.run(["--no-pause", "a.mp4"], {}) == launch.PlainConsole(["a.mp4", "--no-pause"])
    assert fake.last.closed
    assert "Going on in the plain console" in capsys.readouterr().out


def test_an_interface_that_does_not_load(monkeypatch, capsys):
    """An interface that does not load."""
    monkeypatch.setitem(sys.modules, "modules.tui.app", None)
    assert launch.run(["a.mp4"], {}) == launch.PlainConsole(["a.mp4"])
    assert "could not be loaded" in capsys.readouterr().out


def _entry(monkeypatch, outcome, *argv):
    monkeypatch.setattr(launch, "run", lambda _argv: outcome)
    monkeypatch.setattr(auto_deinterlancer_tui.sys, "argv", ["auto_deinterlancer_tui.py", *argv])
    return auto_deinterlancer_tui.main()


def test_the_entry_point_passes_on_the_exit_status(monkeypatch):
    """The entry point passes on the exit status."""
    assert _entry(monkeypatch, 1, "a.mp4") == 1


def test_the_entry_point_runs_the_plain_console(monkeypatch, tmp_path, capsys):
    """The entry point runs the plain console."""
    console = tmp_path / "console.py"
    console.write_text("import sys\nprint(__name__, sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.setattr(auto_deinterlancer_tui, "CONSOLE", console)
    assert _entry(monkeypatch, launch.PlainConsole(["a.mp4"]), "--no-tui", "a.mp4") == 0
    assert capsys.readouterr().out == "__main__ ['a.mp4']\n"


def test_the_entry_point_prints_the_help(monkeypatch, capsys):
    """The entry point prints the help."""
    assert _entry(monkeypatch, 5, "--help") == 0
    assert "--no-tui" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["start.sh", "start.bat", "install.ps1"])
def test_every_launcher_opens_it(name):
    """The installer writes start.bat anew, so it holds the same lines."""
    text = (Path(__file__).resolve().parents[2] / name).read_text(encoding="utf-8")
    assert "auto_deinterlancer_tui.py" in text
    assert name == "start.sh" or launch.CLOSED_ENV in text


def test_the_file_run_as_a_program_exits_with_the_status(monkeypatch):
    """The file run as a program exits with the status."""
    monkeypatch.setattr(launch, "run", lambda _argv: 3)
    monkeypatch.setattr(sys, "argv", ["auto_deinterlancer_tui.py"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(auto_deinterlancer_tui.__file__, run_name="__main__")
    assert stop.value.code == 3
