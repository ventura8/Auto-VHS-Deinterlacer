"""One run of the plain app as a child process: its files, its log lines, its report and how it is stopped.

The child is `auto_deinterlancer.py` as anyone would start it, so a result from here is the one the console
makes. It watches this process (`interface_parent`) and stops when it is gone, as when the window is closed.
"""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

from modules.core import interface_parent
from modules.core.cli_options import FILES_FROM_FLAG, NO_PAUSE_FLAG
from modules.core.interface_parent import kill_process_tree
from modules.runtime import run_report

APP = Path(__file__).resolve().parents[2] / "auto_deinterlancer.py"
STOP_GRACE_S = 10.0
ENDING_S = 5.0
KEPT_LINES = 5000
CHUNK = 65536
_ANSI = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_CONTROL = {code: None for code in (*range(0x20), 0x7F) if code != 0x09}


def clean_line(raw):
    """A line of the child's output as text: a progress bar redrawn with carriage returns counts once, as it ended."""
    text = raw.decode("utf-8", errors="replace").rstrip("\r").rsplit("\r", 1)[-1]
    return _ANSI.sub("", text).translate(_CONTROL).rstrip()


def _unfinished(rest):
    """The start of a line still being written, without the bar states already drawn over."""
    body = rest.rstrip(b"\r")
    return body.rsplit(b"\r", 1)[-1] + b"\r" * (len(rest) - len(body))


def _group_options():
    """The child in a group of its own, so Ctrl+C in the terminal reaches this program and not the run."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


class Run:
    """A child process deinterlacing `files`."""

    def __init__(self, files):
        self.files = list(files)
        self.folder = Path(tempfile.mkdtemp(prefix="auto-vhs-ui-"))
        self.report_file = self.folder / "report.json"
        self.lines = deque(maxlen=KEPT_LINES)
        self.stop_asked = None
        self.process = None
        self._reader = threading.Thread(target=self._read, name="tui-run-output", daemon=True)

    def start(self):
        """Starts the child; OSError when the system cannot."""
        listed = self.folder / "files.txt"
        listed.write_text("".join(f"{path}\n" for path in self.files), encoding="utf-8")
        with listed.open("rb") as paths:
            self.process = self._launch(paths)
        self._reader.start()

    def _launch(self, paths):
        return subprocess.Popen(
            [sys.executable, str(APP), NO_PAUSE_FLAG, FILES_FROM_FLAG],
            stdin=paths,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=self._environment(),
            **_group_options(),
        )

    def _environment(self):
        return {
            **os.environ,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
            interface_parent.PARENT_ENV: interface_parent.token(),
            run_report.REPORT_ENV: str(self.report_file),
        }

    def _read(self):
        rest = b""
        while chunk := self.process.stdout.read1(CHUNK):
            *lines, rest = (rest + chunk).split(b"\n")
            self._keep(lines)
            rest = _unfinished(rest)
        self._keep([rest])

    def _keep(self, raw_lines):
        self.lines.extend(line for line in map(clean_line, raw_lines) if line)

    def drain(self):
        """The log lines that came since the last call."""
        return [self.lines.popleft() for _ in range(len(self.lines))]

    def report(self):
        """What the child last reported; empty at first."""
        return run_report.read(self.report_file)

    def exit_code(self):
        """The child's exit status once it has ended, else None. A child asked to stop is ended by force after a while."""
        if self.stop_asked and time.monotonic() - self.stop_asked > STOP_GRACE_S:
            self.kill()
        code = self.process.poll()
        if code is not None:
            self._reader.join(timeout=1.0)
        return code

    def stop(self):
        """Asks the child to stop; it ends its own commands first. Asked twice, it is ended at once."""
        if self.stop_asked:
            self.kill()
            return
        self.stop_asked = time.monotonic()
        try:
            self.process.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGTERM)
        except OSError:
            self.kill()

    def kill(self):
        """Ends the child and everything it started."""
        kill_process_tree(self.process.pid)

    def _end_now(self):
        """Ends the child and waits for it: Windows keeps the files of a program that is still ending."""
        self.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.process.wait(timeout=ENDING_S)

    def close(self):
        """Makes sure the child is gone and removes the run's own folder."""
        if self.process is not None and self.process.poll() is None:
            self.stop()
            try:
                self.process.wait(timeout=STOP_GRACE_S)
            except subprocess.TimeoutExpired:
                self._end_now()
        shutil.rmtree(self.folder, ignore_errors=True)
