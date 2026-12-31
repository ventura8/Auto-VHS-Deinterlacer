"""The dialogs: a question with two answers, the first-run notice and the help."""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static

PAGE_FRAME = 12
HELP = """\
[b]Adding files[/b]
  Drop video files or folders anywhere in this window, one or many.
  Or paste or type a path, then press Enter.
  Or press Ctrl+O to look for them with the keyboard.
  Older Windows consoles pass on only the first of several
  files dropped together: drop their folder instead.

[b]Keys[/b]
  F5 or Ctrl+R   Start deinterlacing
  Ctrl+O         Browse for files
  Tab            Next field or button (Shift+Tab: back)
  F2             Settings, when nothing runs
  Delete         Take the selected file out of the list
  F3             Shows or hides the details of a run
  Ctrl+L         Open or close the log card
  Ctrl+C         Stop the run, or quit when nothing runs
  Ctrl+Q         Quit

[b]Where the results go[/b]
  Beside each source, with "_deinterlaced" in the name.
  The source is never changed.
  A stopped file goes on from its last finished part.
  The encoder is chosen in the settings (F2).

[b]Plain console instead[/b]
  Start with --no-tui, or set AUTO_VHS_TUI=0.
  Hold Shift while dragging to select text with the mouse.
"""


class Question(ModalScreen[bool]):
    """A question; True for `yes`. Escape is no, and no has the focus."""

    # A dialog hides the keys of the app behind it, and Ctrl+C pressed twice must always stop a run.
    BINDINGS = [
        Binding("escape", "answer(False)", "Back"),
        Binding("ctrl+c", "answer(True)", show=False),
        Binding("left,right", "app.focus_next", show=False),
    ]

    def __init__(self, title, text, yes, no):
        super().__init__()
        self.heading, self.text, self.yes, self.no = title, text, yes, no

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self.heading, classes="dialog-title", markup=False)
            yield Static(self.text, markup=False)
            with Horizontal(classes="dialog-buttons"):
                yield Button(self.no, id="no", variant="primary")
                yield Button(self.yes, id="yes")

    def on_mount(self):
        """The safe answer is the one Enter gives."""
        self.query_one("#no").focus()

    def action_answer(self, value):
        """Closes with that answer."""
        self.dismiss(value)

    def on_button_pressed(self, event):
        """A button answers."""
        self.dismiss(event.button.id == "yes")


class Page(ModalScreen[bool]):
    """A text to read and one button; True once it was read."""

    BINDINGS = [
        Binding("escape,ctrl+c", "close", "Close"),
        Binding("up", "turn(-1)", show=False),
        Binding("down", "turn(1)", show=False),
        Binding("pageup", "turn(-10)", show=False),
        Binding("pagedown", "turn(10)", show=False),
    ]

    def __init__(self, title, text, button="Close", markup=False):
        super().__init__()
        self.heading, self.text, self.button, self.markup = title, text, button, markup

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog page"):
            yield Static(self.heading, classes="dialog-title", markup=False)
            with VerticalScroll(can_focus=False):
                yield Static(self.text, markup=self.markup)
            with Horizontal(classes="dialog-buttons"):
                yield Button(self.button, id="close", variant="primary")

    def on_mount(self):
        """Enter closes it."""
        self.query_one("#close").focus()

    def on_resize(self):
        """The text takes the height the title and the button leave, and scrolls past that."""
        self.query_one(VerticalScroll).styles.max_height = max(3, self.app.size.height - PAGE_FRAME)

    def action_turn(self, lines):
        """Scrolls the text."""
        self.query_one(VerticalScroll).scroll_relative(y=lines, animate=False)

    def action_close(self):
        """Closes the page."""
        self.dismiss(True)

    def on_button_pressed(self):
        """Closes the page."""
        self.dismiss(True)


def help_page():
    """The help."""
    return Page("Help", HELP, markup=True)
