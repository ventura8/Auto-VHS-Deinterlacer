"""What the interface says in words: sizes, times, states and how a run ended."""

from rich.text import Text

from modules.runtime.results import format_elapsed as format_duration

from .file_queue import ALREADY, DONE, FAILED, FINISHED, LABELS, STOPPED, WAITING

NOTE_LENGTH = 32
UNITS = ("B", "KB", "MB", "GB", "TB")


def size_text(size):
    """`1.4 GB`."""
    unit = 0
    while size >= 1024 and unit < len(UNITS) - 1:
        size, unit = size / 1024, unit + 1
    return f"{size:.1f} {UNITS[unit]}" if unit > 1 else f"{size:.0f} {UNITS[unit]}"


def time_text(seconds):
    """`00:42:10`, or nothing where it is not known."""
    return format_duration(seconds) if seconds else ""


def progress_text(report):
    """Percentage, time gone and time left, in words."""
    left = report.get("left_s")
    known = left is not None and report.get("fraction", 0.0) >= 0.01
    ending = f"about {format_duration(left)} left" if known else "time left: working it out"
    return f"{report.get('fraction', 0.0):.0%} done   {format_duration(report.get('elapsed_s', 0.0))} so far   {ending}"


def state_text(entry, note):
    """A file's state; a failed one with its reason."""
    if not note or entry.state != FAILED:
        return LABELS[entry.state]
    return f"{LABELS[FAILED]}: {note if len(note) <= NOTE_LENGTH else note[: NOTE_LENGTH - 3] + '...'}"


def _counts(queue):
    counts = [(len(queue.having(state)), LABELS[state].lower()) for state in (DONE, ALREADY, FAILED, STOPPED, WAITING)]
    return ", ".join(f"{count} {label}" for count, label in counts if count)


def summary(queue):
    """How many files ended how."""
    failed = " See the log (Ctrl+L) for the reason." if queue.having(FAILED) else ""
    kept = " The finished files are beside their sources." if queue.having(*FINISHED) else ""
    heading = "Stopped" if queue.having(STOPPED) else "Finished"
    return f"{heading}: {_counts(queue)}.{kept}{failed}"


def plain(text):
    """A table cell taken literally, cut at its column."""
    return Text(text, no_wrap=True, overflow="ellipsis")
