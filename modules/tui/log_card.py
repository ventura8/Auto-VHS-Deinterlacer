"""The card of the log: closed, the newest line; open, all of them."""

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import RichLog, Static

from . import wording


class LogHead(Horizontal):
    """The card's first row; a click on it opens or closes the card, one in the log below only scrolls or selects."""

    class Clicked(Message):
        """The row was clicked."""

    def compose(self) -> ComposeResult:
        yield Static(id="log-more", markup=False)
        yield Static(id="latest", markup=False)

    def on_click(self):
        """Asks the app to turn the card over: the details above may have to go."""
        self.post_message(self.Clicked())


class LogCard(Vertical):
    """The card; Ctrl+L or a click on its first row opens it."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.expanded, self.latest = False, ""

    def compose(self) -> ComposeResult:
        yield LogHead(id="log-head")
        yield RichLog(id="log", max_lines=5000, wrap=True, markup=False, highlight=False)

    def on_mount(self):
        """Closed at first."""
        self.expand(False)

    def expand(self, expanded):
        """Shows every line, or only the newest."""
        self.expanded = expanded
        self.set_class(expanded, "expanded")
        self.query_one("#log").display = expanded
        self.query_one("#log-more", Static).update("[-] Hide log (Ctrl+L)" if expanded else "[+] Show log (Ctrl+L)")
        self._show_latest()

    def note(self, line):
        """A line of the run."""
        self.query_one(RichLog).write(line)
        self.latest = line.strip() or self.latest
        self._show_latest()

    def _show_latest(self):
        self.query_one("#latest", Static).update(wording.plain("" if self.expanded else self.latest))
