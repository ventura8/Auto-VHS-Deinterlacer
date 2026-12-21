"""Optional Better Stack errors and numeric analytics, with no media identifiers.

Credentials are deployment environment variables, never bundled in releases.
Only explicit events leave the process; ordinary local logs remain local.
"""

import errno
import logging
import math
import os
import platform
import re
import sys
import time
import uuid
from contextlib import contextmanager

import sentry_sdk
from logtail import LogtailHandler
from logtail.flusher import FlushWorker
from logtail.helpers import LogtailContext

_STATE = {"client": None, "handler": None, "context": {}, "reported": set()}
_EVENTS = {"run.started", "run.finished", "video.finished", "pipeline.failed", "telemetry.smoke"}
_STAGES = {"startup", "batch", "encode", "mux", "finalize", "runtime", "smoke"}
_METRICS = {"elapsed_sec", "duration_sec", "speed_x", "exit_code", "total", "success", "failed", "skipped"}
_STATUSES = {"success", "failed", "skipped", "not_found", "cancelled", "empty"}


class CancelledExit(SystemExit):
    """Signal-driven termination, distinct from a startup or runtime failure."""


class BoundedLogtailHandler(LogtailHandler):
    """Keep SDK retries from extending CLI shutdown beyond the flush deadline."""

    def ensure_flush_thread_alive(self):
        """Start the SDK worker as a daemon before it can begin retrying."""
        if self.flush_thread and self.flush_thread.is_alive():
            return
        self.flush_thread = FlushWorker(self.uploader, self.pipe, self.buffer_capacity, self.flush_interval, self.check_interval)
        self.flush_thread.daemon = True
        self.flush_thread.start()

    def close(self):
        """Stop future batches and prevent logging shutdown from flushing twice."""
        if self.flush_thread is not None:
            self.flush_thread.should_run = False
            self.flush_thread = None
        super().close()


def scrub_error(event, _hint):
    """Rebuild an error from safe fields, excluding text, paths, locals and extras."""
    safe = {key: event[key] for key in ("event_id", "timestamp", "level", "release", "environment", "platform") if key in event}
    safe["tags"] = dict(_STATE["context"])
    safe["tags"].update(_safe_tags(event.get("tags", {})))
    safe["fingerprint"] = ["{{default}}", safe["tags"].get("stage", "runtime"), safe["tags"].get("reason", "exception")]
    safe["exception"] = {
        "values": [_safe_exception(item, safe["tags"].get("stage") != "runtime") for item in event.get("exception", {}).get("values", [])]
    }
    return safe


def _safe_tags(tags):
    return {key: value for key, value in tags.items() if key in {"stage", "reason"}}


def _safe_exception(exception, handled):
    frames = []
    for frame in exception.get("stacktrace", {}).get("frames", []):
        frames.append(
            {
                "filename": re.split(r"[/\\]", frame.get("filename", ""))[-1],
                "function": frame.get("function", ""),
                "lineno": frame.get("lineno"),
                "in_app": frame.get("in_app", False),
            }
        )
    return {
        "type": exception.get("type", "Error"),
        "value": "See stage and reason tags",
        "stacktrace": {"frames": frames},
        "mechanism": {"type": "generic", "handled": handled},
    }


def _enabled(name):
    return os.environ.get(name, "false").strip().lower() in {"1", "true", "yes", "on"}


def _endpoint_valid(endpoint):
    return re.fullmatch(r"https://s\d+\.[a-z0-9-]+\.betterstackdata\.com/?", endpoint) is not None


def start(version):
    """Start independently opted-in destinations; invalid configuration stays local."""
    close()
    _STATE["context"] = {"service": "auto-vhs-deinterlacer", "release": version, "os": platform.system(), "run_id": uuid.uuid4().hex}
    _STATE["reported"].clear()
    if _enabled("AUTO_VHS_ERRORS_ENABLED"):
        dsn = os.environ.get("AUTO_VHS_BETTER_STACK_DSN", "")
        try:
            if not re.fullmatch(r"https://[a-zA-Z0-9]+@s\d+\.[a-z0-9-]+\.betterstackdata\.com/\d+", dsn):
                raise ValueError("Invalid Better Stack DSN")
            _STATE["client"] = sentry_sdk.Client(
                dsn=dsn,
                release=f"auto-vhs-deinterlacer@{version}",
                environment="production",
                server_name="auto-vhs-deinterlacer",
                default_integrations=False,
                data_collection={"user_info": False, "http_bodies": [], "stack_frame_variables": False},
                before_send=scrub_error,
                traces_sample_rate=0.0,
                transport_queue_size=100,
                shutdown_timeout=2,
            )
        except (ValueError, OSError):
            logging.getLogger("AutoVHS").warning("Better Stack Errors disabled: check telemetry configuration.")
    if _enabled("AUTO_VHS_ANALYTICS_ENABLED"):
        _start_logs()


def _start_logs():
    token = os.environ.get("AUTO_VHS_BETTER_STACK_SOURCE_TOKEN", "").strip()
    endpoint = os.environ.get("AUTO_VHS_BETTER_STACK_HOST", "")
    if not token or not _endpoint_valid(endpoint):
        logging.getLogger("AutoVHS").warning("Better Stack analytics disabled: check telemetry configuration.")
        return
    _STATE["handler"] = BoundedLogtailHandler(
        source_token=token,
        host=endpoint,
        context=LogtailContext(),
        buffer_capacity=100,
        drop_extra_events=True,
        timeout=(2, 2),
        flush_timeout=2,
    )


def emit(event, status=None, **metrics):
    """Enqueue a fixed event name and finite numeric metrics without local log text."""
    handler = _STATE["handler"]
    if handler is None or event not in _EVENTS:
        return
    record = logging.LogRecord("autovhs.analytics", logging.INFO, "", 0, event, (), None)
    record.context = dict(_STATE["context"])
    record.event = event
    if status in _STATUSES:
        record.status = status
    _add_metrics(record, metrics)
    handler.handle(record)


def _add_metrics(record, metrics):
    for key, value in metrics.items():
        if _valid_metric(key, value):
            setattr(record, key, value)


def _valid_metric(key, value):
    return key in _METRICS and isinstance(value, (int, float)) and math.isfinite(value)


def _already_reported(key):
    return key in _STATE["reported"] or len(_STATE["reported"]) >= 100


def capture_exception(error, stage):
    """Preserve a handled traceback once per stage/class per run; omit error text."""
    client = _STATE["client"]
    if client is None or stage not in _STAGES or isinstance(error, (KeyboardInterrupt, SystemExit)):
        return
    key = (stage, type(error))
    if _already_reported(key):
        return
    _STATE["reported"].add(key)
    with sentry_sdk.new_scope() as scope:
        scope.set_client(client)
        scope.set_tag("stage", stage)
        scope.set_tag("reason", errno.errorcode.get(getattr(error, "errno", None), "exception"))
        scope.capture_exception(error)


def failure(stage, exit_code=None):
    """Report external process failures without uploading commands or stderr."""
    capture_exception(RuntimeError(f"Pipeline {stage} failed"), stage)
    emit("pipeline.failed", "failed", exit_code=exit_code)


def close():
    """Bound the shutdown wait for both independent destinations."""
    client, handler = _STATE["client"], _STATE["handler"]
    _STATE["client"] = _STATE["handler"] = None
    if client is not None:
        client.close(timeout=2)
    if handler is not None:
        handler.flush()
        handler.close()


@contextmanager
def session(version):
    """Own one CLI run, including unexpected exceptions and bounded final delivery."""
    start(version)
    started = time.monotonic()
    emit("run.started")
    outcome = {"status": "success"}
    try:
        yield outcome
    finally:
        error = sys.exc_info()[1]
        if error is not None:
            capture_exception(error, "runtime")
        status = outcome.pop("status")
        status = _terminal_status(error, status)
        outcome.update(status=status, elapsed_sec=time.monotonic() - started)
        emit("run.finished", **outcome)
        close()


def _terminal_status(error, status):
    if error is None:
        return status
    if isinstance(error, (KeyboardInterrupt, CancelledExit)):
        return "cancelled"
    if isinstance(error, SystemExit) and error.code in (None, 0):
        return "success"
    return "failed"
