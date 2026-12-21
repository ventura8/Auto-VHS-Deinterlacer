"""Unit-test isolation: never let a test write into the repository root."""

import msgpack
import pytest
import requests
from sentry_sdk.transport import HttpTransport

from modules.core import telemetry


@pytest.fixture(autouse=True)
def _isolate_working_directory(monkeypatch, tmp_path):
    """Run every test from a throwaway folder so relative paths cannot leak files."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture(name="delivery")
def delivery_fixture(monkeypatch, _disable_telemetry):
    """Collect actual SDK envelopes and actual Logtail HTTP bodies offline."""
    telemetry.close()
    monkeypatch.delenv("AUTO_VHS_TELEMETRY_ENABLED")
    for name in ("AUTO_VHS_ERRORS_ENABLED", "AUTO_VHS_ANALYTICS_ENABLED"):
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_DSN", "https://test@s123.eu-central-1a.betterstackdata.com/123")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN", "test-token")
    monkeypatch.setenv("AUTO_VHS_BETTER_STACK_HOST", "https://s123.eu-central-1a.betterstackdata.com")
    errors, logs = [], []

    def envelope(_transport, payload):
        errors.extend(item.payload.json for item in payload.items if item.type == "event")
        for item in payload.items:
            if item.type == "log":
                logs.extend(item.payload.json["items"])

    def post(_session, _url, **kwargs):
        logs.extend(msgpack.unpackb(kwargs["data"], raw=False))
        response = requests.Response()
        response.status_code = 202
        return response

    monkeypatch.setattr(HttpTransport, "capture_envelope", envelope)
    monkeypatch.setattr(requests.Session, "post", post)
    yield errors, logs
    telemetry.close()
