"""Bounded SDK transports for public-DSN Logs and optional private HTTP Logs."""

import logging
import re
import time

import sentry_sdk
from logtail import LogtailHandler
from logtail.flusher import FlushWorker
from sentry_sdk.envelope import Envelope, Item, PayloadRef

_FIELDS = ("event", "status", "elapsed_sec", "duration_sec", "speed_x", "exit_code", "total", "success", "failed", "skipped")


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


class PublicLogHandler(logging.Handler):
    """Send only synthetic allowlisted records through the public ingestion DSN."""

    def __init__(self, dsn):
        if not re.fullmatch(r"https://[a-zA-Z0-9]+@s\d+\.[a-z0-9-]+\.betterstackdata\.com/\d+", dsn):
            raise ValueError("Invalid Better Stack DSN")
        self.client = None
        super().__init__()
        self.client = sentry_sdk.Client(
            dsn=dsn,
            default_integrations=False,
            transport_queue_size=100,
            shutdown_timeout=2,
            send_client_reports=False,
        )

    def emit(self, record):
        """Encode Logs as log items, never as error issues or SDK-enriched text."""
        fields = dict(record.context)
        fields.update({key: getattr(record, key) for key in _FIELDS if hasattr(record, key)})
        fields["environment"] = "production"
        payload = {
            "items": [
                {
                    "timestamp": time.time(),
                    "trace_id": record.context["run_id"],
                    "level": "info",
                    "body": record.event,
                    "attributes": {key: _attribute(value) for key, value in fields.items()},
                }
            ]
        }
        item = Item(PayloadRef(json=payload), type="log", headers={"item_count": 1}, content_type="application/vnd.sentry.items.log+json")
        self.client.transport.capture_envelope(Envelope(items=[item]))

    def flush(self):
        """Bound delivery before releasing the daemon transport worker."""
        if self.client is not None:
            self.client.flush(timeout=2)

    def close(self):
        """Discard pending work without a second shutdown wait."""
        if self.client is not None:
            self.client.close(timeout=0)
            self.client = None
        super().close()


def _attribute(value):
    if isinstance(value, int):
        kind = "integer"
    elif isinstance(value, float):
        kind = "double"
    else:
        kind = "string"
    return {"type": kind, "value": value}
