"""The text interface without a screen: its list, colours, drop detection and the run's child process (modules/tui)."""

import subprocess
import sys
import time
from pathlib import Path

import pytest
from textual.color import Color

from modules.tui import browse, file_queue, runner, theme
from modules.tui.drop_field import Burst


@pytest.fixture(name="folder")
def _folder(tmp_path):
    for name in ("b.mp4", "a.mkv", "notes.txt", "a_deinterlaced_av1.mkv", ".hidden.mp4"):
        (tmp_path / name).write_bytes(b"0" * 10)
    (tmp_path / "sub").mkdir()
    return tmp_path


def test_a_folder_gives_its_videos_without_the_finished_copies(folder):
    """A folder gives its videos without the finished copies."""
    queue = file_queue.Queue()
    assert queue.add([folder]).new == 3
    assert folder / "a_deinterlaced_av1.mkv" not in queue.entries
    assert queue.entries[folder / "b.mp4"].size == 10


def test_what_came_of_adding(folder):
    """What came of adding."""
    queue = file_queue.Queue()
    text = queue.add([folder / "b.mp4", folder / "b.mp4", folder / "notes.txt", folder / "gone.mp4"]).text()
    assert text.startswith("Added 1 file. 1 file already in the list. 1 file left out")
    assert "gone.mp4" in text
    assert queue.add([folder / "sub"]).text() == "No video files there"


def test_a_failed_file_can_be_added_again_and_a_running_one_not_removed(folder):
    """A failed file can be added again and a running one not removed."""
    queue, tape = file_queue.Queue(), folder / "b.mp4"
    queue.add([tape])
    queue.apply({"files": [{"path": str(tape), "state": "running"}, {"path": "unknown", "state": "done"}]})
    assert queue.remove(tape) is False
    queue.apply({"files": [{"path": str(tape), "state": "failed"}]})
    assert queue.add([tape]).new == 1
    assert queue.remove(tape) is True
    assert queue.remove(tape) is False


def test_unreadable_places_are_empty(tmp_path):
    """Unreadable places are empty."""
    gone = tmp_path / "gone"
    assert getattr(file_queue, "_folder_videos")(gone) == []
    assert getattr(file_queue, "_size")(gone) == 0
    assert browse.contents(gone) == ([], [])


def test_the_browser_lists_folders_then_videos(folder):
    """The browser lists folders then videos."""
    assert browse.contents(folder) == ([folder / "sub"], [folder / "a.mkv", folder / "b.mp4"])


def test_above_a_drive_is_the_list_of_drives(monkeypatch):
    """Above a drive is the list of drives."""
    top = Path(Path.cwd().anchor)
    monkeypatch.setattr(browse.os, "listdrives", lambda: ["C:\\"], raising=False)
    assert browse.parent_of(top) is browse.DRIVES
    assert browse.parent_of(browse.DRIVES) is browse.DRIVES
    assert browse.contents(browse.DRIVES) == ([Path("C:\\")], [])
    monkeypatch.delattr(browse.os, "listdrives")
    assert browse.parent_of(top) == top


def test_an_item_that_cannot_be_read_is_no_folder():
    """An item that cannot be read is no folder."""

    class Broken:
        """Broken."""

        def is_dir(self):
            """Is dir, as the test wants it."""
            raise PermissionError

    assert getattr(browse, "_is_folder")(Broken()) is False


@pytest.mark.parametrize("accent", ["#637593", "#FFFF00", "#000080", "#FFFFFF", "#000000", None])
@pytest.mark.parametrize("dark", [True, False, None])
def test_every_accent_reads_on_its_background(accent, dark):
    """Every accent reads on its background."""
    built = theme.build(accent, dark)
    assert theme.contrast(Color.parse(built.primary), Color.parse(built.background)) >= theme.MIN_CONTRAST
    assert theme.contrast(Color.parse(theme.text_on(Color.parse(built.primary))), Color.parse(built.primary)) >= theme.MIN_CONTRAST


def test_a_readable_accent_is_kept_as_it_is(monkeypatch):
    """A readable accent is kept as it is."""
    monkeypatch.setattr(theme.os_accent, "read", lambda: ("#60CDFF", True))
    assert theme.from_system().primary == "#60CDFF"


def _typed(gaps):
    burst, now = Burst(), 100.0
    for gap in gaps:
        now += gap
        burst.key(now)
    return burst


def test_a_drop_typed_by_the_terminal_is_told_from_a_person():
    """A drop typed by the terminal is told from a person."""
    assert _typed([1.0] + [0.001] * 20).dropped() is True
    assert _typed([0.12] * 20).dropped() is False
    assert _typed([1.0, 0.001]).dropped() is False
    burst = _typed([0.001] * 9)
    burst.clear()
    assert burst.dropped() is False


@pytest.mark.parametrize(
    ("raw", "line"),
    [
        (b"\x1b[32mgreen\x1b[0m \r", "green"),
        (b"10%\r20%\r30%\r", "30%"),
        (b"\x1b]0;title\x07tab\there\x08", "tab\there"),
        (b"\xff", "\ufffd"),
    ],
)
def test_output_lines_become_text(raw, line):
    """Output lines become text."""
    assert runner.clean_line(raw) == line


def test_an_unfinished_line_keeps_only_the_last_bar_state():
    """An unfinished line keeps only the last bar state."""
    assert getattr(runner, "_unfinished")(b"10%\r20%\r") == b"20%\r"
    assert getattr(runner, "_unfinished")(b"plain") == b"plain"


CHILD = """
import os, sys, time
assert "--files-from-stdin" in sys.argv
listed = sys.stdin.buffer.read().decode("utf-8").split()
print("files", len(listed), bool(os.environ["AUTO_VHS_INTERFACE_PARENT"]), flush=True)
if "wait" in listed[0]:
    time.sleep(60)
sys.exit(3)
"""


@pytest.fixture(name="child")
def _child(tmp_path, monkeypatch):
    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    monkeypatch.setattr(runner, "APP", script)
    runs = []

    def start(*files):
        runs.append(runner.Run(files))
        runs[-1].start()
        return runs[-1]

    yield start
    for run in runs:
        run.kill()
        run.close()


def _until(answer, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = answer()
        if value not in (None, []):
            return value
        time.sleep(0.02)
    raise AssertionError("nothing came")


def test_a_run_gives_its_lines_and_exit_status_and_cleans_up(child):
    """A run gives its lines and exit status and cleans up."""
    run = child("a.mp4", "b.mp4")
    assert _until(run.exit_code) == 3
    assert run.drain() == ["files 2 True"]
    run.close()
    assert not run.folder.exists()


def test_a_run_passes_on_its_report(child):
    """A run passes on its report."""
    run = child("a.mp4")
    assert run.report() == {}
    run.report_file.write_text('{"fraction": 1}', encoding="utf-8")
    assert run.report() == {"fraction": 1}


def test_a_run_stops_when_asked(child):
    """A run stops when asked."""
    run = child("wait")
    _until(run.drain)
    run.stop()
    assert _until(run.exit_code) != 0


def test_asked_twice_or_too_long_ago_it_is_ended_by_force(child, monkeypatch):
    """Asked twice or too long ago it is ended by force."""
    run = child("wait")
    killed = []
    monkeypatch.setattr(run, "kill", lambda: killed.append(1))
    run.stop_asked = time.monotonic() - 2 * runner.STOP_GRACE_S
    run.exit_code()
    run.stop()
    assert killed == [1, 1]
    monkeypatch.setattr(run.process, "send_signal", lambda _signal: (_ for _ in ()).throw(OSError()))
    run.stop_asked = None
    run.stop()
    assert killed == [1, 1, 1]
    monkeypatch.undo()


def test_closing_ends_a_child_that_will_not_stop(child, monkeypatch):
    """Closing ends a child that will not stop."""
    run = child("wait")
    monkeypatch.setattr(run, "stop", lambda: None)
    monkeypatch.setattr(runner, "STOP_GRACE_S", 0.01)
    run.close()
    assert run.process.poll() is not None
    assert not run.folder.exists()


@pytest.mark.parametrize(("platform", "option"), [("win32", "creationflags"), ("linux", "start_new_session")])
def test_the_child_has_a_group_of_its_own(monkeypatch, platform, option):
    """The child has a group of its own."""
    monkeypatch.setattr(runner.sys, "platform", platform)
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    assert list(getattr(runner, "_group_options")()) == [option]


def test_the_interface_probes_no_hardware():
    """It opens at once: only the run itself probes the hardware and starts a debug log."""
    code = "import sys, auto_deinterlancer_tui; from modules.tui import app\n"
    code += "print({'modules.core.config', 'modules.core.utils'} & set(sys.modules))"
    root = Path(__file__).resolve().parents[2]
    answer = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60, check=True)
    assert answer.stdout.strip() == "set()"
