"""What a run tells the text interface (modules/runtime/run_report.py, and where the app calls it)."""

from pathlib import Path

import pytest

from modules.runtime import run_report


@pytest.fixture(name="target")
def _target(tmp_path):
    target = tmp_path / "report.json"
    run_report.begin(["a.mp4", "b.mp4"], {run_report.REPORT_ENV: str(target)})
    yield target
    run_report.begin([], {})


def test_nothing_is_written_without_the_variable(tmp_path):
    """Nothing is written without the variable."""
    run_report.begin(["a.mp4"], {})
    run_report.file_state("a.mp4", run_report.RUNNING)
    run_report.progress(0.5, 1, 1)
    assert not list(tmp_path.iterdir())


def test_states_and_progress(target):
    """States and progress."""
    assert [item["state"] for item in run_report.read(target)["files"]] == ["queued", "queued"]
    run_report.file_state("a.mp4", run_report.RUNNING)
    run_report.file_state("a.mp4", run_report.DONE)
    run_report.file_state(Path("b.mp4"), run_report.FAILED)
    assert [item["state"] for item in run_report.read(target)["files"]] == ["done", "failed"]
    getattr(run_report, "_ACTIVE")["report"].written = float("-inf")
    run_report.progress(0.25, 10.0, 30.0, "Deinterlacing")
    run_report.progress(0.99, 11.0, 1.0, "too soon to write")
    data = run_report.read(target)
    assert (data["fraction"], data["left_s"], data["activity"]) == (0.25, 30.0, "Deinterlacing")


def test_a_report_that_cannot_be_written_is_skipped(target, monkeypatch):
    """A report that cannot be written is skipped."""
    monkeypatch.setattr(run_report.os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError()))
    monkeypatch.setattr(run_report, "RETRY_S", 0.0)
    run_report.file_state("a.mp4", run_report.DONE)
    assert run_report.read(target)["files"][0]["state"] == "queued"


def test_a_missing_or_damaged_report_reads_empty(tmp_path):
    """A missing or damaged report reads empty."""
    assert run_report.read(tmp_path / "none.json") == {}
    (tmp_path / "bad.json").write_text("[1]", encoding="utf-8")
    assert run_report.read(tmp_path / "bad.json") == {}
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert run_report.read(tmp_path / "bad.json") == {}


def test_a_reader_that_holds_the_file_for_a_moment_costs_no_state(target, monkeypatch):
    """A reader that holds the file for a moment costs no state."""
    real, held = run_report.os.replace, [PermissionError(), PermissionError()]

    def replace(*paths):
        if held:
            raise held.pop()
        real(*paths)

    monkeypatch.setattr(run_report.os, "replace", replace)
    run_report.file_state("b.mp4", run_report.ALREADY)
    assert run_report.read(target)["files"][1]["state"] == "already"


def test_a_file_has_its_length_and_the_time_it_took(target):
    """A file has its length and the time it took."""
    run_report.lengths({"a.mp4": 120.0, "b.mp4": 0.5})
    run_report.file_state("a.mp4", run_report.RUNNING)
    run_report.file_state("a.mp4", run_report.DONE)
    first, second = run_report.read(target)["files"]
    assert (first["length_s"], second["length_s"], second["took_s"]) == (120.0, None, None)
    assert first["took_s"] >= 0.0


def test_lengths_without_a_report_are_dropped():
    """Lengths without a report are dropped."""
    run_report.begin([], {})
    run_report.lengths({"a.mp4": 5.0})
    assert not run_report.reporting()
