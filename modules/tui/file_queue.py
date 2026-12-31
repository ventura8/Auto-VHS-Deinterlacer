"""The files to deinterlace: what was added, what each one's state is, and what was left out and why."""

from dataclasses import dataclass
from pathlib import Path

from modules.core import outputs, settings_rules
from modules.runtime import run_report

WAITING, RUNNING, DONE, FAILED = run_report.QUEUED, run_report.RUNNING, run_report.DONE, run_report.FAILED
ALREADY, STOPPED = run_report.ALREADY, "stopped"
LABELS = {
    WAITING: "Waiting",
    RUNNING: "Deinterlacing",
    DONE: "Deinterlaced",
    ALREADY: "Already deinterlaced",
    FAILED: "Failed",
    STOPPED: "Stopped",
}
FINISHED = (DONE, ALREADY)


@dataclass
class Entry:
    """One file of the queue."""

    path: Path
    size: int = 0
    state: str = WAITING
    output: Path | None = None
    length_s: float | None = None
    took_s: float | None = None


@dataclass
class Added:
    """What came of adding some paths."""

    new: int = 0
    known: int = 0
    skipped: int = 0
    missing: tuple = ()

    def text(self):
        """One sentence on it."""
        parts = {
            f"Added {_files(self.new)}": self.new,
            f"{_files(self.known)} already in the list": self.known,
            f"{_files(self.skipped)} left out (not a video, or already deinterlaced by this app)": self.skipped,
            f"Not found: {', '.join(map(str, self.missing))}": self.missing,
        }
        return ". ".join(part for part, holds in parts.items() if holds) or "No video files there"


def _files(count):
    return "1 file" if count == 1 else f"{count} files"


def captures_in(paths, settings=None):
    """The videos among `paths` this app deinterlaces, without the ones it has written."""
    settings = settings_rules.current() if settings is None else settings
    return [path for path in paths if outputs.is_capture_name(path, settings)]


def _folder_videos(folder):
    try:
        return sorted(path for path in captures_in(folder.iterdir()) if path.is_file())
    except OSError:
        return []


def _videos_at(path):
    """The videos `path` stands for, and how many files it held that are none."""
    if path.is_dir():
        return _folder_videos(path), 0
    videos = captures_in([path])
    return videos, 1 - len(videos)


def _size(path):
    try:
        return path.stat().st_size
    except OSError:
        return 0


class Queue:
    """The list, in the order the files were added."""

    def __init__(self):
        self.entries = {}

    def __len__(self):
        return len(self.entries)

    def add(self, paths):
        """Adds every video in `paths` (files or folders); returns what came of it."""
        added = Added(missing=tuple(path for path in paths if not path.exists()))
        for path in paths:
            if path.exists():
                videos, skipped = _videos_at(path.absolute())
                added.skipped += skipped
                self._add_videos(videos, added)
        return added

    def _add_videos(self, videos, added):
        for video in videos:
            if video in self.entries and self.entries[video].state not in (FAILED, STOPPED):
                added.known += 1
            else:
                self.entries[video] = Entry(video, _size(video))
                added.new += 1

    def remove(self, path):
        """Takes a file out of the list, unless it is being deinterlaced; returns whether it did."""
        entry = self.entries.get(path)
        if entry is None or entry.state == RUNNING:
            return False
        del self.entries[path]
        return True

    def having(self, *states):
        """The entries in any of these states."""
        return [entry for entry in self.entries.values() if entry.state in states]

    def move(self, before, after):
        """Every entry in one of the states `before` goes to `after`."""
        for entry in self.having(*before):
            entry.state = after

    def timed(self):
        """Whether a run has said how long a file plays or took."""
        return any(entry.length_s or entry.took_s for entry in self.entries.values())

    def apply(self, report):
        """Takes the states a running child reported."""
        for item in report.get("files", ()):
            entry = self.entries.get(Path(item["path"]))
            if entry is not None and entry.state not in FINISHED:
                entry.state, entry.length_s, entry.took_s = item["state"], item.get("length_s"), item.get("took_s")
