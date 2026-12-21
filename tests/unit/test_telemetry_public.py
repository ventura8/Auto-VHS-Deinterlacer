"""Default-on public ingestion, opt-out and real offline process shutdown."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from modules.core import telemetry


@pytest.fixture(name="public_delivery")
def public_delivery_fixture(delivery, monkeypatch):
    """A clean installation sends both signals with the public DSN."""
    for name in ("ERRORS_ENABLED", "ANALYTICS_ENABLED", "BETTER_STACK_DSN", "BETTER_STACK_SOURCE_TOKEN", "BETTER_STACK_HOST"):
        monkeypatch.delenv(f"AUTO_VHS_{name}", raising=False)
    with telemetry.session("default-test"):
        telemetry.failure("encode", 7)
        telemetry.emit("video.finished", "success", elapsed_sec=1.5)
    return delivery


def test_defaults_send_both_signals(public_delivery):
    """Clean installations send Errors and Logs without private credentials."""
    errors, logs = public_delivery
    assert len(errors) == 1
    assert len(logs) == 4
    assert "test-token" not in json.dumps(public_delivery)


def test_public_logs_preserve_numeric_types(public_delivery):
    """Typed structured Logs retain fractional timings and integer exit codes."""
    _errors, logs = public_delivery
    assert logs[1]["attributes"]["exit_code"] == {"type": "integer", "value": 7}
    assert logs[2]["attributes"]["elapsed_sec"] == {"type": "double", "value": 1.5}


def test_public_signals_are_correlated(public_delivery):
    """Errors and Logs share one ephemeral run ID and explicit environment."""
    errors, logs = public_delivery
    assert logs[0]["attributes"]["run_id"]["value"] == errors[0]["tags"]["run_id"]
    assert logs[0]["attributes"]["environment"]["value"] == "production"


def test_global_opt_out_overrides_enabled_destinations(delivery, monkeypatch):
    """One opt-out disables both signals even with credentials and flags set."""
    monkeypatch.setenv("AUTO_VHS_TELEMETRY_ENABLED", "false")
    with telemetry.session("test"):
        telemetry.failure("encode", 7)
    assert delivery == ([], [])


@pytest.mark.parametrize("disabled", ["ERRORS", "ANALYTICS"])
def test_public_destinations_have_independent_opt_out(delivery, monkeypatch, disabled):
    """Each public-DSN signal can be disabled without affecting the other."""
    monkeypatch.delenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN")
    monkeypatch.setenv(f"AUTO_VHS_{disabled}_ENABLED", "false")
    with telemetry.session("test"):
        telemetry.failure("mux", 7)
    assert bool(delivery[0]) is (disabled != "ERRORS")
    assert bool(delivery[1]) is (disabled != "ANALYTICS")


def test_invalid_public_dsn_stays_local(delivery, monkeypatch):
    """An invalid override never silently falls back to production ingestion."""
    monkeypatch.delenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_DSN", "http://attacker.invalid")
    with telemetry.session("test"):
        telemetry.failure("mux", 7)
    assert delivery == ([], [])


@pytest.mark.usefixtures("delivery")
def test_public_offline_process_shutdown(monkeypatch):
    """The real SDK transport can fail offline without holding Python open."""
    monkeypatch.delenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN")
    script = """
import urllib3
from modules.core import telemetry

def offline(*args, **kwargs):
    print("public upload attempted", flush=True)
    raise urllib3.exceptions.HTTPError("offline test boundary")

urllib3.PoolManager.request = offline
with telemetry.session("offline-test"):
    telemetry.failure("encode", 7)
print("session closed", flush=True)
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(telemetry.__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=7,
        check=True,
    )
    assert "public upload attempted" in result.stdout
    assert "session closed" in result.stdout


def test_public_transport_close_is_idempotent(delivery, monkeypatch):
    """Python logging shutdown may flush and close an already closed handler."""
    monkeypatch.delenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN")
    telemetry.start("test")
    handler = getattr(telemetry, "_STATE")["handler"]
    telemetry.close()
    handler.flush()
    handler.close()
    assert delivery == ([], [])
