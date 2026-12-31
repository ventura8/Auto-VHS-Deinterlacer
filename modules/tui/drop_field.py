"""The path field, and how a dropped file is told from typing.

A terminal hands a dropped file over as a paste, in one event. Some do not (VS Code's terminal, older consoles): the path
arrives as key presses, faster than a person types. `Burst` recognises that, so a drop is added without pressing Enter
everywhere, while a path typed by hand waits for it.
"""

import time

from textual.widgets import Input

FAST_GAP_S = 0.025
FAST_SHARE = 0.8
MIN_KEYS = 4
QUIET_S = 0.3


class Burst:
    """The gaps between the keys typed since the field was last empty."""

    def __init__(self):
        self.last, self.gaps = 0.0, []

    def key(self, now=None):
        """A character came."""
        now = time.monotonic() if now is None else now
        self.gaps.append(now - self.last)
        self.last = now

    def clear(self):
        """The field is empty again."""
        self.gaps = []

    def dropped(self):
        """Whether these keys came from a terminal and not from a person."""
        later = self.gaps[1:]
        return len(self.gaps) >= MIN_KEYS and sum(gap <= FAST_GAP_S for gap in later) >= FAST_SHARE * len(later)


class PathInput(Input):
    """The path field. Its app reads every paste whole; the base class keeps the first line and drops the rest."""

    def _on_paste(self, event):
        event.prevent_default()
