"""The text interface on Textual's test terminal: adding files every way, a run, stopping and leaving (modules/tui/app.py)."""

import asyncio
import importlib
import time

import pytest
from textual import events
from textual.widgets import Button, DataTable, OptionList

from modules.core import telemetry_notice
from modules.tui import app as tui
from modules.tui import dialogs, running, shell, theme, wording
from modules.tui.browse import DRIVES, Browser

PatientPilot = importlib.import_module("tui_pilot").PatientPilot


class FakeRun:
    """A run the test moves on by hand."""

    refuses = False

    def __init__(self, files):
        self.files, self.started, self.stop_asked = list(files), time.time(), None
        self.code, self.lines, self.said, self.closed = None, [], {}, False

    def start(self):
        """Start, as the test wants it."""
        if self.refuses:
            raise OSError("no more processes")

    def drain(self):
        """Drain, as the test wants it."""
        lines, self.lines = self.lines, []
        return lines

    def report(self):
        """Report, as the test wants it."""
        return self.said

    def exit_code(self):
        """Exit code, as the test wants it."""
        return self.code

    def stop(self):
        """Stop, as the test wants it."""
        self.stop_asked, self.code = 1.0, 1

    def close(self):
        """Close, as the test wants it."""
        self.closed = True

    def states(self, *states, **more):
        """States, as the test wants it."""
        self.said = {"files": [{"path": str(path), "state": state} for path, state in zip(self.files, states)], **more}


@pytest.fixture(name="tapes")
def _tapes(tmp_path, monkeypatch):
    monkeypatch.setattr(telemetry_notice, "due", lambda: False)
    monkeypatch.setattr(theme.os_accent, "read", lambda: ("#637593", True))
    monkeypatch.setattr(tui, "INPUT_DIR", tmp_path / "input")
    files = [tmp_path / "tape one.mp4", tmp_path / "tape two.mkv"]
    for file in files:
        file.write_bytes(b"0" * 2000)
    return files


def drive(steps, paths=(), size=(110, 34), **options):
    """Runs `steps(app, pilot)` in the interface; returns the app."""

    async def session():
        app = tui.DeinterlacerApp(paths, run_class=options.pop("run_class", FakeRun), **options)
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.2 if paths else 0)
            await steps(app, PatientPilot(app, pilot))
        return app

    return asyncio.run(session())


async def turn(app, pilot):
    """One tick of the clock."""
    app.tick()
    await pilot.pause()


def test_files_dropped_as_a_paste(tapes):
    """Files dropped as a paste."""

    async def steps(app, pilot):
        app.post_message(events.Paste(" ".join(f'"{path}"' for path in tapes)))
        await pilot.pause()
        assert list(app.queue.entries) == tapes
        assert app.said == "Added 2 files"
        assert app.query_one("#path").value == ""

    drive(steps)


def test_a_drop_typed_by_the_terminal_needs_no_enter(tapes, monkeypatch):
    """A drop typed by the terminal needs no enter."""
    monkeypatch.setattr(tui.Burst, "dropped", lambda _self: True)

    async def steps(app, pilot):
        app.query_one("#browse").focus()
        for character in f'"{tapes[0]}"':
            app.post_message(events.Key(character, character))
        await pilot.pause(tui.QUIET_S + 0.3)
        assert list(app.queue.entries) == tapes[:1]

    drive(steps)


def test_a_typed_path_waits_for_enter_and_a_wrong_one_stays_to_be_corrected(tapes, monkeypatch):
    """A typed path waits for enter and a wrong one stays to be corrected."""
    monkeypatch.setattr(tui.Burst, "dropped", lambda _self: False)

    async def steps(app, pilot):
        app.query_one("#path").value = str(tapes[0]) + "x"
        await pilot.pause(tui.QUIET_S + 0.2)
        assert len(app.queue) == 0
        await pilot.press("enter")
        assert "Not found" in app.said
        assert app.query_one("#path").value.endswith("mp4x")
        await pilot.press("backspace", "enter")
        assert list(app.queue.entries) == tapes[:1]

    drive(steps)


def test_the_input_folder(tapes):
    """The input folder."""

    async def steps(app, pilot):
        await pilot.press("enter")
        assert app.said == "No video files there"
        tui.INPUT_DIR.rmdir()
        tui.INPUT_DIR.write_bytes(b"")
        getattr(app, "_use_input_folder")()
        assert "Could not open" in app.said

    drive(steps)
    assert tapes


def test_browsing_marks_videos_and_opens_folders(tapes):
    """Browsing marks videos and opens folders."""

    async def steps(app, pilot):
        app.queue.add(tapes[:1])
        await pilot.press("ctrl+o")
        browser = app.screen
        listing = browser.query_one(OptionList)
        listing.highlighted = 2
        await pilot.press("enter", "enter", "enter")
        assert (type(browser), browser.marked) == (Browser, tapes[1:])
        await pilot.press("backspace")
        folders = [browser.folder]
        listing.highlighted = 0
        await pilot.press("enter")
        assert [*folders, browser.folder] == list(tapes[0].parents[1:3])
        browser.folder = DRIVES
        getattr(browser, "_show")()
        browser.action_whole_folder()
        await pilot.press("escape")
        await pilot.press("ctrl+o")
        app.screen.marked = tapes[1:]
        getattr(app.screen, "_show")()
        await pilot.click("#add")
        assert list(app.queue.entries) == tapes
        await pilot.press("ctrl+o", "ctrl+a")
        assert "already in the list" in app.said

    drive(steps)


def test_a_run_from_start_to_results(tapes):
    """A run from start to results."""

    async def steps(app, pilot):
        run = app.run_child
        run.states("already", "running", fraction=0.5, left_s=60.0, elapsed_s=61.0, activity="Deinterlacing")
        run.lines = ["one line", "[ERROR] Failed processing tape two.mkv: the disk is full, nothing was written"]
        await turn(app, pilot)
        assert "File 2 of 2: tape two.mkv" in getattr(app, "_now_text")("Deinterlacing")
        run.states("already", "failed", fraction=1.0)
        run.code = 1
        await turn(app, pilot)
        assert (app.phase, run.closed, "1 already deinterlaced, 1 failed" in app.said) == (shell.RESULTS, True, True)
        reason = wording.state_text(app.queue.entries[tapes[1]], app.notes[tapes[1]])
        assert (reason, app.unfinished()) == ("Failed: Failed processing tape two.mk...", tapes[1:])
        app.action_log()
        await pilot.click("#retry")
        assert app.run_child.files == tapes[1:]
        app.run_child.states("done")
        app.run_child.code = 0
        await turn(app, pilot)
        await pilot.click("#quit")

    assert drive(steps, tapes).outcome == running.EXIT_OK


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("CRITICAL ERROR: no vspipe", "no vspipe"),
        ("ERROR: Invalid encoder", "Invalid encoder"),
        ("   [SPACE] Not enough free space", "Not enough free space"),
        ("Failed to finalize segment 1", "Failed to finalize segment 1"),
        ("   [SPACE] WARNING: free space is low", None),
        ("[VSPIPE ERROR] Frame 3", None),
    ],
)
def test_the_lines_that_say_why_a_file_failed(line, reason):
    """The lines that say why a file failed."""
    found = running.ERROR_LINE.search(line.strip())
    assert (found and found["reason"]) == reason


def test_files_added_during_a_run_are_deinterlaced_after_it(tapes):
    """Files added during a run are deinterlaced after it."""

    async def steps(app, pilot):
        first = app.run_child
        app.add_paths(tapes)
        first.states("done")
        first.code = 0
        await turn(app, pilot)
        assert app.run_child is not first
        assert app.run_child.files == tapes[1:]
        app.run_child.states("done")
        app.run_child.code = 0
        await turn(app, pilot)
        app.queue.remove(tapes[1])
        app.add_paths(tapes)
        assert app.phase == shell.QUEUE

    drive(steps, tapes[:1])


def test_only_files_the_run_does_not_have_can_be_removed(tapes):
    """The child works through the files it was given, so only one added later can leave the list."""

    async def steps(app, pilot):
        app.add_paths(tapes[:1])
        await pilot.press("f5")
        await pilot.pause()
        assert not app.query_one("#remove").display
        app.add_paths(tapes[1:])
        assert app.query_one("#remove").display
        table = app.query_one(DataTable)
        table.move_cursor(row=0)
        app.action_remove()
        assert list(app.queue.entries) == tapes
        table.move_cursor(row=1)
        app.action_remove()
        assert list(app.queue.entries) == tapes[:1]
        app.action_remove()
        app.run_child.code = 0
        await turn(app, pilot)

    drive(steps)


def test_the_stop_question(tapes):
    """The stop question."""

    async def steps(app, pilot):
        await pilot.press("ctrl+c")
        assert (type(app.screen), app.focused.id) == (dialogs.Question, "no")
        await pilot.press("enter")
        assert app.run_child.stop_asked is None
        await pilot.press("ctrl+q", "escape", "ctrl+c")
        run = app.run_child
        await pilot.press("ctrl+c")
        assert run.stop_asked
        await turn(app, pilot)
        assert "Stopped: 2 stopped" in app.said
        await pilot.press("ctrl+c")

    assert drive(steps, tapes).outcome == running.EXIT_FAILED


def test_stopping_with_a_question_open_and_a_run_that_ends_under_it(tapes):
    """Stopping with a question open and a run that ends under it."""

    async def steps(app, pilot):
        app.action_help()
        await pilot.pause()
        app.action_help_quit()
        await pilot.pause()
        assert len(app.screen_stack) == 1
        await turn(app, pilot)
        getattr(app, "_retry")()
        await pilot.press("ctrl+c")
        app.run_child.states("done", "done")
        app.run_child.code = 0
        await turn(app, pilot)
        assert (len(app.screen_stack), app.phase) == (1, shell.RESULTS)

    drive(steps, tapes)


def test_quitting_during_a_run(tapes):
    """Quitting during a run."""

    async def steps(_app, pilot):
        await pilot.press("ctrl+q")
        await pilot.click("#yes")

    app = drive(steps, tapes)
    assert app.outcome == running.EXIT_FAILED
    child = app.run_child
    app.shut_down()
    assert child.closed


def test_a_run_that_breaks_off_leaves_its_reason(tapes):
    """A child that ends before it reports has said why in its log."""

    async def steps(app, pilot):
        app.run_child.lines = ["CRITICAL ERROR: vspipe is missing"]
        app.run_child.code = 1
        await turn(app, pilot)
        assert [app.notes[path] for path in tapes] == ["vspipe is missing"] * 2

    drive(steps, tapes)


def test_a_run_that_cannot_start(tapes, monkeypatch):
    """A run that cannot start."""
    monkeypatch.setattr(FakeRun, "refuses", True)

    async def steps(app, _pilot):
        assert "Could not start the run: no more processes" in app.said
        assert app.phase == shell.QUEUE

    drive(steps, tapes)


def test_the_diagnostics_notice_comes_before_the_first_run(tapes, monkeypatch):
    """The diagnostics notice comes before the first run."""
    monkeypatch.setattr(telemetry_notice, "due", lambda: True)
    monkeypatch.setattr(telemetry_notice, "marker", lambda: tapes[0].parent / "kept" / "read")

    async def steps(app, pilot):
        assert isinstance(app.screen, dialogs.Page)
        assert app.phase == shell.QUEUE
        await pilot.press("enter")
        await pilot.pause(0.5)
        assert app.phase == shell.RUN
        assert telemetry_notice.marker().exists()

    drive(steps, tapes)


def test_no_pause_leaves_by_itself(tapes):
    """No pause leaves by itself."""

    async def steps(app, pilot):
        app.run_child.states("done", "done")
        app.run_child.code = 0
        await turn(app, pilot)

    assert drive(steps, tapes, close_when_done=True).outcome == running.EXIT_OK


def test_help_removing_and_leaving_without_a_run(tapes):
    """Help removing and leaving without a run."""

    async def steps(app, pilot):
        await pilot.press("f1")
        await pilot.press("escape")
        app.action_start()
        app.add_paths(tapes)
        app.query_one(DataTable).focus()
        await pilot.press("delete")
        assert list(app.queue.entries) == tapes[1:]
        assert tapes[0].exists()
        app.on_button_pressed(Button.Pressed(Button(id="other")))
        await pilot.press("ctrl+q")

    assert drive(steps).outcome == running.EXIT_NOTHING_RAN


def test_a_narrow_window_drops_the_folder_column_and_the_accent_follows(tapes, monkeypatch):
    """A narrow window drops the folder column and the accent follows."""

    async def steps(app, pilot):
        app.add_paths(tapes)
        assert len(app.query_one(DataTable).columns) == 3
        monkeypatch.setattr(theme.os_accent, "read", lambda: ("#FF8C00", False))
        app.on_app_focus()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.theme == "system-" + theme.build("#FF8C00", False).name.split("-", 1)[1]
        assert app.current_theme.dark is False

    drive(steps, size=(70, 20))


def test_sizes_and_times_in_words():
    """Sizes and times in words."""
    assert [wording.size_text(size) for size in (12, 2048, 1536 * 1024, 5 * 1024**5)] == ["12 B", "2 KB", "1.5 MB", "5120.0 TB"]
    assert "working it out" in wording.progress_text({})
    assert "left" in wording.progress_text({"fraction": 0.5, "left_s": 60.0, "elapsed_s": 60.0})
