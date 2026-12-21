"""Exercise real telemetry serialization with only HTTP delivery replaced."""

import json
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import msgpack
import pytest
import requests
from sentry_sdk.transport import HttpTransport

from modules.core import telemetry, utils
from modules.runtime import pipeline


@pytest.fixture(name="delivery")
def delivery_fixture(monkeypatch):
    """Collect actual SDK envelopes and actual Logtail HTTP bodies offline."""
    telemetry.close()
    for name in ("AUTO_VHS_ERRORS_ENABLED", "AUTO_VHS_ANALYTICS_ENABLED"):
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_DSN", "https://test@s123.eu-central-1a.betterstackdata.com/123")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN", "test-token")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_HOST", "https://s123.eu-central-1a.betterstackdata.com")
    errors, logs = [], []

    def envelope(_transport, payload):
        errors.extend(item.payload.json for item in payload.items if item.type == "event")

    def post(_session, _url, **kwargs):
        logs.extend(msgpack.unpackb(kwargs["data"], raw=False))
        response = requests.Response()
        response.status_code = 202
        return response

    monkeypatch.setattr(HttpTransport, "capture_envelope", envelope)
    monkeypatch.setattr(requests.Session, "post", post)
    yield errors, logs
    telemetry.close()


@pytest.fixture(name="completed_delivery")
def completed_delivery_fixture(delivery):
    """No paths, input names, tokens or exception messages reach either backend."""
    errors, logs = delivery
    with telemetry.session("1.2.0") as outcome:
        try:
            raise PermissionError(13, "secret-token", "/home/private/family.mp4")
        except PermissionError as error:
            telemetry.capture_exception(error, "encode")
            telemetry.capture_exception(error, "encode")
        telemetry.emit("video.finished", "success", elapsed_sec=2.5, duration_sec=10, speed_x=4, path="private")
        outcome.update(total=1, success=1)
    return errors, logs


def test_error_traceback_and_reason(completed_delivery):
    """Keep the original stack and safe OS reason, and suppress duplicate reports."""
    errors, _logs = completed_delivery
    assert len(errors) == 1
    assert errors[0]["tags"]["reason"] == "EACCES"
    assert errors[0]["exception"]["values"][0]["stacktrace"]["frames"]


def test_analytics_are_numeric_and_correlated(completed_delivery):
    """Durations and speed remain numbers, with the same run ID as the error."""
    errors, logs = completed_delivery
    assert len(logs) == 3
    assert logs[1]["speed_x"] == 4
    assert logs[2]["total"] == 1
    assert logs[0]["context"]["run_id"] == errors[0]["tags"]["run_id"]


@pytest.mark.parametrize("private", ["secret-token", "family.mp4", "/home/private", "test-token"])
def test_private_data_never_leaves(completed_delivery, private):
    """Inspect the serialized payloads, not just the scrubber inputs."""
    assert private not in json.dumps(completed_delivery)


@pytest.mark.parametrize("enabled", ["false", "0", "", "typo"])
def test_opt_out_is_authoritative(delivery, monkeypatch, enabled):
    """Credentials alone cannot turn telemetry on."""
    for name in ("AUTO_VHS_ERRORS_ENABLED", "AUTO_VHS_ANALYTICS_ENABLED"):
        monkeypatch.setenv(name, enabled)
    with telemetry.session("test"):
        telemetry.failure("encode", 1)
    assert delivery == ([], [])


@pytest.mark.parametrize("destination", ["DSN", "HOST"])
def test_invalid_config_disables_only_one_destination(delivery, monkeypatch, destination):
    """Reject non-TLS and arbitrary hosts before credentials can leave the process."""
    monkeypatch.setenv(f"AUTO_VHS_BETTER_STACK_{destination}", "http://attacker.invalid")
    with telemetry.session("test"):
        telemetry.failure("mux", 7)
    errors, logs = delivery
    assert bool(errors) is (destination != "DSN")
    assert bool(logs) is (destination != "HOST")


def test_unexpected_error_is_reported_and_reraised(delivery):
    """Programming failures preserve their semantics and flush before exit."""
    error = TypeError("private user input")
    with pytest.raises(TypeError) as captured:
        with telemetry.session("test"):
            raise error
    assert captured.value is error
    errors, logs = delivery
    assert errors[0]["exception"]["values"][0]["type"] == "TypeError"
    assert logs[-1]["status"] == "failed"


@pytest.mark.parametrize("error", [KeyboardInterrupt(), telemetry.CancelledExit(1)])
def test_cancellation_is_not_an_error(delivery, error):
    """User interruption is analytics only."""
    with pytest.raises(type(error)):
        with telemetry.session("test"):
            raise error
    assert not delivery[0]
    assert delivery[1][-1]["status"] == "cancelled"


def test_allowlists_and_finite_metrics(delivery):
    """Reject arbitrary text, unknown fields and invalid floating-point values."""
    with telemetry.session("test"):
        telemetry.emit("secret path")
        telemetry.emit("video.finished", "secret", speed_x=float("nan"), elapsed_sec="private", duration_sec=float("inf"))
        telemetry.capture_exception(ValueError("private"), "unknown")
        telemetry.capture_exception(KeyboardInterrupt(), "runtime")
    record = delivery[1][1]
    assert "status" not in record
    assert "speed_x" not in record
    assert "elapsed_sec" not in record
    assert not delivery[0]


def test_payload_reconstruction():
    """Even SDK-added request context and nested locals cannot bypass scrubbing."""
    event = {
        "user": {"email": "private"},
        "extra": {"secret": "private"},
        "request": {"data": "private"},
        "exception": {
            "values": [
                {
                    "type": "OSError",
                    "value": "private",
                    "stacktrace": {"frames": [{"filename": "C:\\Users\\private\\worker.py", "vars": {"token": "private"}, "lineno": 5}]},
                }
            ]
        },
    }
    result = telemetry.scrub_error(event, None)
    assert "private" not in json.dumps(result)
    assert result["exception"]["values"][0]["stacktrace"]["frames"][0]["filename"] == "worker.py"


def test_missing_input_records_outcome_without_error(delivery, tmp_path):
    """The actual batch loop reports absent input without forwarding its name."""
    with telemetry.session("test"):
        rows = getattr(pipeline, "_process_batch")([tmp_path / "private-video.mp4"])
    assert rows[0]["status"] == "not_found"
    assert not delivery[0]
    assert delivery[1][1]["status"] == "not_found"
    assert "private-video" not in json.dumps(delivery)


def test_real_process_failure_captures_exit_code(delivery):
    """An actual child exit reports its code while keeping stderr private."""
    with telemetry.session("test"):
        succeeded = getattr(pipeline, "_run_mux_command")(
            [sys.executable, "-c", "import sys; sys.stderr.write('private-media'); sys.exit(7)"]
        )
    assert succeeded is False
    assert delivery[0][0]["tags"]["stage"] == "mux"
    assert delivery[1][1]["exit_code"] == 7
    assert "private-media" not in json.dumps(delivery)


def test_missing_token(delivery, monkeypatch):
    """Missing analytics credentials leave Errors operational."""
    monkeypatch.delenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN")
    with telemetry.session("test"):
        telemetry.failure("finalize")
    assert len(delivery[0]) == 1
    assert not delivery[1]


@pytest.mark.usefixtures("delivery")
def test_network_outage_is_bounded(monkeypatch):
    """A blocked sender cannot stall the caller or grow an unbounded queue."""

    release = threading.Event()
    entered = threading.Event()

    def unavailable(_session, _url, **_kwargs):
        entered.set()
        release.wait(5)
        response = requests.Response()
        response.status_code = 400
        return response

    monkeypatch.setattr(requests.Session, "post", unavailable)
    telemetry.start("test")
    handler = getattr(telemetry, "_STATE")["handler"]
    started = time.monotonic()
    try:
        for _ in range(500):
            telemetry.emit("telemetry.smoke")
        assert entered.wait(2)
        telemetry.close()
        assert time.monotonic() - started < 5
        assert handler.dropcount > 0
    finally:
        release.set()
        handler.flush()
        handler.close()


@pytest.mark.parametrize("code,status", [(None, "success"), (0, "success"), (1, "failed"), ("failure", "failed")])
def test_system_exit_outcome(delivery, code, status):
    """Normal exits and failed preflights are not classified as cancellation."""
    error = SystemExit(code)
    with pytest.raises(SystemExit) as captured:
        with telemetry.session("test"):
            raise error
    assert captured.value is error
    assert not delivery[0]
    assert delivery[1][-1]["status"] == status


def test_preflight_failure_reports_startup(delivery, monkeypatch):
    """Missing external binaries report a failed run and a startup error."""
    monkeypatch.setattr("shutil.which", lambda _tool: None)
    with pytest.raises(SystemExit) as captured:
        with telemetry.session("test"):
            utils.check_requirements()
    assert captured.value.code == 1
    assert delivery[0][0]["tags"]["stage"] == "startup"
    assert delivery[1][-1]["status"] == "failed"


def test_signal_cleanup_is_cancellation(delivery):
    """The actual signal handler preserves exit code while marking cancellation."""
    with pytest.raises(telemetry.CancelledExit) as captured:
        with telemetry.session("test"):
            utils.cleanup_on_exit(signal.SIGTERM)
    assert captured.value.code == 1
    assert not delivery[0]
    assert delivery[1][-1]["status"] == "cancelled"


@pytest.mark.usefixtures("delivery")
def test_offline_process_exits_before_retry_schedule(monkeypatch):
    """Verify process termination, including logging shutdown and worker threads."""
    monkeypatch.setenv("AUTO_VHS_ERRORS_ENABLED", "false")
    script = """
import requests
from modules.core import telemetry

def offline(*args, **kwargs):
    print("offline upload attempted", flush=True)
    raise requests.ConnectionError("offline test boundary")

requests.Session.post = offline
with telemetry.session("offline-test"):
    telemetry.emit("telemetry.smoke")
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
    assert "offline upload attempted" in result.stdout
    assert "session closed" in result.stdout
