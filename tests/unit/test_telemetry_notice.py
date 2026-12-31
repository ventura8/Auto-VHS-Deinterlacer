"""The diagnostics notice is shown once, and only where something is sent (modules/core/telemetry_notice.py)."""

import pytest

from modules.core import telemetry_notice

SWITCHES = ("AUTO_VHS_TELEMETRY_ENABLED", "AUTO_VHS_ERRORS_ENABLED", "AUTO_VHS_ANALYTICS_ENABLED")


@pytest.fixture(name="home", autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setattr(telemetry_notice.Path, "home", lambda: tmp_path)
    for name in SWITCHES:
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_it_is_due_until_it_was_read():
    """It is due until it was read."""
    assert telemetry_notice.due() is True
    telemetry_notice.was_read()
    assert telemetry_notice.due() is False


@pytest.mark.parametrize("off", [SWITCHES[:1], SWITCHES[1:]])
def test_with_nothing_sent_there_is_no_notice(monkeypatch, off):
    """With nothing sent there is no notice."""
    for name in off:
        monkeypatch.setenv(name, "false")
    assert telemetry_notice.due() is False


def test_where_it_cannot_be_kept_it_comes_back(home):
    """Where it cannot be kept it comes back."""
    (home / ".auto-vhs-deinterlacer").write_bytes(b"")
    telemetry_notice.was_read()
    assert telemetry_notice.due() is True
