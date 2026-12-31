"""How far a run is, for the program that started it (`run_report.py`): each file's steps, the percentage, the time left.

Nothing happens here in a plain console run: every call returns at once unless the text interface asked for a report.

The time left comes from the encode's own percentage once it moved long enough to say something. Before that, and for
the files after this one, it is an expected cost in seconds per second of tape, corrected by what the last encode took.
"""

import threading
import time
from contextlib import contextmanager

from modules.runtime import run_report

PREPARE, ENCODE, FINISH = "prepare", "encode", "finish"
WAITING, RUNNING, DONE = "waiting", "running", "done"
STEPS = {
    PREPARE: "Preparing the tape",
    ENCODE: "Deinterlacing the video",
    FINISH: "Joining and adding the sound",
}
# Seconds per second of tape; only a starting point, each encode corrects the middle one.
COSTS = {PREPARE: 0.02, ENCODE: 0.5, FINISH: 0.02}
# An encode says how long it needs once it ran this long and moved this many percent.
MEASURED_AFTER_S, MEASURED_AFTER_PERCENT = 10.0, 0.5
# A step past its expected time is taken to need this share of the time it already took.
OVERRUN_SHARE = 0.25
# A run still going never shows more than this.
MAX_RUNNING = 0.99
HEARTBEAT_S = 1.0


class FileProgress:
    """One file: what each name took, which one runs, and what the encode's percentage says."""

    def __init__(self, media_s, encode_cost=COSTS[ENCODE], clock=time.monotonic):
        self.media_s, self.encode_cost, self.clock = media_s, encode_cost, clock
        self.began, self.took = {PREPARE: clock()}, {}
        self.marks = []
        self.activity = STEPS[PREPARE]

    def begin(self, name):
        """step `name` starts, and the one before it ends."""
        for running in [begun for begun in self.began if begun not in self.took]:
            self.took[running] = self.clock() - self.began[running]
        self.began[name] = self.clock()
        self.activity = STEPS[name]

    def percent(self, value):
        """The encode of the whole file stands at `value` percent; a resumed one does not start at 0."""
        self.marks = [*self.marks[:1], (self.clock(), value)]

    def _measured(self):
        """`(seconds, percent)` the encode moved, or None while that says nothing yet."""
        if not self.marks:
            return None
        first, latest = self.marks[0], self.marks[-1]
        ran, moved = latest[0] - first[0], latest[1] - first[1]
        return (ran, moved) if ran >= MEASURED_AFTER_S and moved >= MEASURED_AFTER_PERCENT else None

    def pace(self):
        """The encode's cost in seconds per second of tape, measured where it can be."""
        measured = self._measured()
        return measured[0] * 100.0 / (measured[1] * self.media_s) if measured else self.encode_cost

    def _state(self, name):
        if name in self.took:
            return DONE
        return RUNNING if name in self.began else WAITING

    def _spent(self, name):
        return self.took.get(name, self.clock() - self.began[name]) if name in self.began else 0.0

    def _left(self, name):
        state = self._state(name)
        if state == DONE:
            return 0.0
        if name == ENCODE and self._measured():
            return self._encode_left()
        due = (self.encode_cost if name == ENCODE else COSTS[name]) * self.media_s
        return max(due - self._spent(name), OVERRUN_SHARE * self._spent(name))

    def _encode_left(self):
        ran, moved = self._measured()
        since = self.clock() - self.marks[-1][0]
        return max(0.0, ran * (100.0 - self.marks[-1][1]) / moved - since)

    def left(self):
        """The seconds this file still needs."""
        return sum(map(self._left, STEPS))

    def view(self):
        """The file as the report shows it."""
        steps = [
            {"text": text, "state": self._state(name), "took_s": self._spent(name), "left_s": self._left(name)}
            for name, text in STEPS.items()
        ]
        known = self.media_s if self.media_s > run_report.UNKNOWN_S else None
        return {"length_s": known, "elapsed_s": self.clock() - self.began[PREPARE], "left_s": self.left(), "steps": steps}


class Progress:
    """The whole run: the length of every file, and the one under way."""

    def __init__(self, lengths, clock=time.monotonic):
        self.waiting, self.clock = {path: max(run_report.UNKNOWN_S, float(length or 0)) for path, length in lengths.items()}, clock
        self.started, self.shown = clock(), 0.0
        self.encode_cost, self.file = COSTS[ENCODE], None
        # The heartbeat reads the run while its files change.
        self.lock = threading.RLock()

    def begin_file(self, path):
        """`path` starts."""
        with self.lock:
            self.file = FileProgress(self.waiting.pop(path, run_report.UNKNOWN_S), self.encode_cost, self.clock)

    def end_file(self):
        """The file under way is finished; its pace counts for the next ones."""
        with self.lock:
            if self.file is not None:
                self.encode_cost = self.file.pace()
            self.file = None

    def left(self):
        """The seconds the run still needs."""
        cost = self.file.pace() if self.file else self.encode_cost
        later = sum(self.waiting.values()) * (cost + COSTS[PREPARE] + COSTS[FINISH])
        return later + (self.file.left() if self.file else 0.0)

    def _fraction(self, elapsed, left):
        """How far the run is, by time; it never goes back."""
        if self.file is None and not self.waiting:
            return 1.0
        self.shown = max(self.shown, min(MAX_RUNNING, elapsed / max(elapsed + left, 0.001)))
        return self.shown

    def publish(self):
        """Writes it to the report."""
        with self.lock:
            elapsed, left = self.clock() - self.started, self.left()
            activity, view = (self.file.activity, self.file.view()) if self.file else ("", None)
            run_report.progress(self._fraction(elapsed, left), elapsed, left, activity, view)


_ACTIVE = {}


def _beat(progress, stopped):
    while not stopped.wait(HEARTBEAT_S):
        progress.publish()


@contextmanager
def tracking(paths, length_of):
    """Reports on a run of `paths` while the block runs; `length_of` is only asked when a report is wanted."""
    run_report.begin(paths)
    if not run_report.reporting():
        yield
        return
    lengths = {str(path): length_of(str(path)) for path in paths}
    run_report.lengths(lengths)
    progress, stopped = Progress(lengths), threading.Event()
    _ACTIVE["run"] = progress
    beat = threading.Thread(target=_beat, args=(progress, stopped), name="run-report", daemon=True)
    beat.start()
    try:
        yield
    finally:
        stopped.set()
        beat.join()
        _ACTIVE.clear()


def begin_file(path):
    """`path` starts."""
    run = _ACTIVE.get("run")
    if run is not None:
        run.begin_file(str(path))
        run_report.file_state(path, run_report.RUNNING)


def end_file(path, status):
    """`path` ended with the pipeline's own `status`."""
    run = _ACTIVE.get("run")
    if run is not None:
        run.end_file()
        run.publish()
        run_report.file_state(path, {"success": run_report.DONE, "skipped": run_report.ALREADY}.get(status, run_report.FAILED))


def _file():
    run = _ACTIVE.get("run")
    return run.file if run is not None else None


def step(name):
    """The file under way enters the step `name`."""
    file = _file()
    if file is not None:
        file.begin(name)


def part(number, total):
    """The encode is at its part `number` of `total`."""
    file = _file()
    if file is not None and total > 1:
        file.activity = f"{STEPS[ENCODE]}, part {number} of {total}"


def percent(value):
    """The encode of the whole file stands at `value` percent."""
    file = _file()
    if file is not None:
        file.percent(value)
