"""How far a run is, and the time left (modules/runtime/run_status.py)."""

import pytest

from modules.runtime import run_report, run_status
from modules.runtime.run_status import ENCODE, FINISH, PREPARE, FileProgress, Progress


class Clock:
    """A clock the test moves on."""

    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture(name="clock")
def _clock():
    return Clock()


def _steps(file):
    return {step["text"]: step for step in file.view()["steps"]}


def test_a_file_goes_through_its_steps(clock):
    """A file goes through its steps."""
    file = FileProgress(100.0, clock=clock)
    clock.now = 4.0
    file.begin(ENCODE)
    clock.now = 10.0
    states = [step["state"] for step in file.view()["steps"]]
    assert states == ["done", "running", "waiting"]
    assert _steps(file)[run_status.STEPS[PREPARE]]["took_s"] == 4.0
    file.begin(FINISH)
    assert _steps(file)[run_status.STEPS[ENCODE]]["took_s"] == 6.0


def test_the_encode_says_how_long_it_needs(clock):
    """The encode says how long it needs."""
    file = FileProgress(100.0, clock=clock)
    file.begin(ENCODE)
    assert getattr(file, "_left")(ENCODE) == 50.0
    file.percent(40.0)
    clock.now = 20.0
    file.percent(50.0)
    assert getattr(file, "_left")(ENCODE) == 100.0
    assert file.pace() == 2.0
    clock.now = 30.0
    assert getattr(file, "_left")(ENCODE) == 90.0


def test_a_step_past_its_time_still_needs_some(clock):
    """A step past its time still needs some."""
    file = FileProgress(100.0, clock=clock)
    clock.now = 40.0
    assert getattr(file, "_left")(PREPARE) == 10.0


def test_a_run_learns_from_the_file_before(clock):
    """A run learns from the file before."""
    run = Progress({"a": 100.0, "b": 100.0}, clock=clock)
    before = run.left()
    run.begin_file("a")
    run.file.begin(ENCODE)
    run.file.percent(0.0)
    clock.now = 100.0
    run.file.percent(50.0)
    run.end_file()
    assert run.encode_cost == 2.0
    assert run.left() > before
    run.end_file()


def test_the_share_never_goes_back_and_ends_at_one(clock):
    """The share never goes back and ends at one."""
    run = Progress({"a": 100.0}, clock=clock)
    clock.now = 10.0
    assert getattr(run, "_fraction")(10.0, 10.0) == 0.5
    assert getattr(run, "_fraction")(10.0, 90.0) == 0.5
    run.begin_file("a")
    run.end_file()
    assert getattr(run, "_fraction")(10.0, 0.0) == 1.0


def test_a_plain_run_reports_nothing(monkeypatch):
    """A plain run reports nothing."""
    monkeypatch.delenv(run_report.REPORT_ENV, raising=False)
    asked = []
    with run_status.tracking(["a.mp4"], asked.append):
        run_status.begin_file("a.mp4")
        run_status.step(ENCODE)
        run_status.part(1, 2)
        run_status.percent(5.0)
        run_status.end_file("a.mp4", "success")
    assert not asked


@pytest.fixture(name="report")
def _report(tmp_path, monkeypatch):
    target = tmp_path / "report.json"
    monkeypatch.setenv(run_report.REPORT_ENV, str(target))
    monkeypatch.setattr(run_report, "WRITE_EVERY_S", 0.0)
    monkeypatch.setattr(run_status, "HEARTBEAT_S", 0.01)
    yield lambda: run_report.read(target)
    run_report.begin([], {})


def test_the_report_follows_the_file_under_way(report):
    """The report follows the file under way."""
    with run_status.tracking(["a.mp4"], lambda _path: 120.0):
        run_status.begin_file("a.mp4")
        run_status.step(ENCODE)
        run_status.part(1, 1)
        run_status.part(2, 4)
        run_status.percent(30.0)
        getattr(run_status, "_ACTIVE")["run"].publish()
        seen = report()
    assert seen["activity"] == "Deinterlacing the video, part 2 of 4"
    assert seen["file"]["length_s"] == 120.0
    assert 0.0 <= seen["fraction"] < 1.0


@pytest.mark.parametrize(("status", "state"), [("success", "done"), ("skipped", "already"), ("failed", "failed"), (None, "failed")])
def test_how_a_file_ended(report, status, state):
    """How a file ended."""
    with run_status.tracking(["a.mp4"], lambda _path: None):
        run_status.begin_file("a.mp4")
        run_status.end_file("a.mp4", status)
    assert report()["files"][0]["state"] == state
    assert report()["fraction"] == 1.0
