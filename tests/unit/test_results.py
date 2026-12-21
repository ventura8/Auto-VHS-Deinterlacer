"""Result summaries shared by local reporting and processing analytics."""

from pathlib import Path

import pytest

from modules.runtime import results


@pytest.mark.parametrize("seconds,expected", [(-2, "00:00:00"), (0, "00:00:00"), (3661.9, "01:01:01")])
def test_elapsed(seconds, expected):
    """Elapsed formatting truncates fractions and clamps negative wall-clock drift."""
    assert results.format_elapsed(seconds) == expected


@pytest.mark.parametrize("speed,expected", [(None, "N/A"), (0, "N/A"), (-1, "N/A"), (2.345, "2.35x")])
def test_speed(speed, expected):
    """Individual and aggregate speeds share the same visible representation."""
    assert results.format_speed(speed) == expected
    assert results.format_batch_speed(speed) == expected


def test_counts():
    """Unknown outcomes are excluded; missing inputs count as failures."""
    rows = [{"status": status} for status in ("success", "skipped", "failed", "not_found", "unknown")]
    assert results.get_batch_counts(rows) == (1, 1, 2)
    assert results.get_batch_counts([]) == (0, 0, 0)


@pytest.mark.parametrize("status,duration,elapsed", [("failed", 10, 2), ("success", None, 2), ("success", 10, 0)])
def test_unusable_speeds(status, duration, elapsed):
    """Only successful, measured work contributes to effective throughput."""
    assert not results.get_speed_rows([{"status": status, "duration_sec": duration, "elapsed_sec": elapsed}])


def test_weighted_speed():
    """Batch speed divides summed duration by summed elapsed, not mean ratios."""
    rows = [{"status": "success", "duration_sec": 10, "elapsed_sec": 2}, {"status": "success", "duration_sec": 10, "elapsed_sec": 8}]
    assert results.get_speed_rows(rows) == rows
    assert results.calculate_batch_speed(rows) == 2
    assert results.calculate_batch_speed([]) is None
    assert results.calculate_batch_speed([{}]) is None


def test_display_rows():
    """Only local display formatting includes media basenames."""
    row = {"input": Path("private/input.mp4"), "output": Path("private/output.mov"), "status": "success", "speed_x": 2}
    assert results.format_batch_result_row(row) == "     - input.mp4 -> SUCCESS (speed: 2.00x, output: output.mov)"
    assert results.format_batch_result_row({}) == "     - unknown -> UNKNOWN (speed: N/A, output: -)"
