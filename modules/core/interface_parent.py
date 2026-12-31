"""The run the text interface started stops when the interface is gone, as when its window is closed.

The interface hands its child its identity (``PARENT_ENV``: the process id and its start, so a reused id never passes
for it). The child watches it from a daemon thread; once it no longer exists the child ends its own FFmpeg and vspipe
and exits with ``EXIT_PARENT_GONE``, leaving its workspace for a resume, as any interrupted run does.
"""

import contextlib
import os
import sys
import threading
from pathlib import Path

import psutil

PARENT_ENV = "AUTO_VHS_INTERFACE_PARENT"
EXIT_PARENT_GONE = 3
POLL_SECONDS = 5.0
# psutil's create_time() on Linux adds the boot time, which it derives from the wall clock: a clock step moves it. The
# kernel's own count, clock ticks from boot to the start (field 22 of /proc/<pid>/stat), does not.
_STARTTIME_FIELD = 19  # field 22, counted after the ")" that closes field 2 (the command name)


def _linux_start_ticks(pid, proc=Path("/proc")):
    """The process's start in clock ticks from boot; FileNotFoundError once it is gone."""
    stat = (proc / str(pid) / "stat").read_text(encoding="ascii", errors="replace")
    return stat.rsplit(")", 1)[1].split()[_STARTTIME_FIELD]


def _start_identity(process):
    """A start identity that a clock step leaves alone, compared exactly."""
    if sys.platform.startswith("linux"):
        return f"ticks{_linux_start_ticks(process.pid)}"
    return repr(process.create_time())


def token():
    """This process as a parent: ``<pid>:<start identity>``."""
    me = psutil.Process()
    return f"{me.pid}:{_start_identity(me)}"


def alive(parent):
    """Whether the process ``parent`` (a ``token``) still runs; an unreadable token reads alive."""
    try:
        pid, started = parent.split(":", 1)
        process = psutil.Process(int(pid))
        return process.status() != psutil.STATUS_ZOMBIE and _start_identity(process) == started
    except (psutil.NoSuchProcess, FileNotFoundError):
        return False
    except (ValueError, IndexError, OSError, psutil.Error):
        return True


def kill_process_tree(pid, with_root=True):
    """Kills every descendant of ``pid``, and ``pid`` itself; a process already gone is skipped."""
    try:
        root = psutil.Process(pid)
        tree = [*root.children(recursive=True), *([root] if with_root else [])]
    except psutil.Error:
        return
    for process in tree:
        with contextlib.suppress(psutil.Error):
            process.kill()


def stop_this_run():
    """Ends this process and everything it started, from any thread."""
    kill_process_tree(os.getpid(), with_root=False)
    os._exit(EXIT_PARENT_GONE)


def _watch(parent, stop, event, interval):
    while not event.wait(interval):
        if not alive(parent):
            stop()
            return


def start_watchdog(stop=stop_this_run, environ=None, interval=POLL_SECONDS):
    """Watches the parent the environment names and calls ``stop`` once it is gone.

    Returns the thread's stop event, or None when no interface started this run.
    """
    parent = (os.environ if environ is None else environ).get(PARENT_ENV, "").strip()
    if not parent:
        return None
    event = threading.Event()
    threading.Thread(target=_watch, args=(parent, stop, event, interval), name="interface-watchdog", daemon=True).start()
    return event
