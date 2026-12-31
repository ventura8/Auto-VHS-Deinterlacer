"""The diagnostics notice the text interface shows once, before its first run.

Kept apart from ``modules.core.telemetry`` so the interface can ask whether it is due without loading the SDKs.
"""

import contextlib
import os
from pathlib import Path

NOTICE = """\
This app reports errors and usage counts to its developer (Better Stack, EU).

Sent: app version, operating system, counts, timings, the stage and type of
an error with the app's own function names, and a random id made for each run.
The service sees your IP address, as any web server does.

Never sent: video, audio, file names, folders, error messages, command lines.

To turn it off, set AUTO_VHS_TELEMETRY_ENABLED=false before you start the app.
Details: docs/BETTER_STACK.md"""


def switched_on(name):
    """Whether a telemetry switch is on: it is unless the environment turns it off."""
    return os.environ.get(name, "true").strip().lower() in {"1", "true", "yes", "on"}


def _anything_sent():
    channels = ("AUTO_VHS_ERRORS_ENABLED", "AUTO_VHS_ANALYTICS_ENABLED")
    return switched_on("AUTO_VHS_TELEMETRY_ENABLED") and any(map(switched_on, channels))


def marker():
    """The file that says the notice was read; the app's own folder may not be writable."""
    return Path.home() / ".auto-vhs-deinterlacer" / "diagnostics-notice-read"


def due():
    """Whether a run would send something and nobody has read the notice yet."""
    return _anything_sent() and not marker().exists()


def was_read():
    """Never shows it again; where that cannot be kept it comes back next time."""
    with contextlib.suppress(OSError):
        marker().parent.mkdir(parents=True, exist_ok=True)
        marker().write_text("read\n", encoding="utf-8")
