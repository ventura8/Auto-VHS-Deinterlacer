"""The one screen: the drop field, the list of files, the progress, the log and the buttons, and what each shows when."""

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Static

from modules.core import settings_rules

from . import theme, wording
from .drop_field import PathInput
from .file_queue import FAILED, RUNNING, STOPPED, WAITING, Queue
from .log_card import LogCard
from .run_card import RunCard

QUEUE, RUN, RESULTS = "queue", "run", "results"
PLACEHOLDER = "or paste a path here and press Enter"
PLACEHOLDER_SHORT = "Drop files here, or paste a path and press Enter"
PLACEHOLDER_RUNNING = "Drop more files here: they come after these"
NARROW, SHORT = 90, 28

TIMES = {
    "Length": lambda _path, entry: wording.time_text(entry.length_s),
    "Took": lambda _path, entry: wording.time_text(entry.took_s),
}
FOLDER = {"Folder": lambda path, _entry: str(path.parent)}


class Shell(App):
    """What is on the screen."""

    run_child = None

    CSS_PATH = "app.tcss"
    TITLE = "Auto-VHS-Deinterlacer"
    ENABLE_COMMAND_PALETTE = False
    # Textual puts the class on every screen, the dialogs too.
    VERTICAL_BREAKPOINTS = [(0, "short"), (SHORT, "tall")]
    BINDINGS = [
        Binding("f5,ctrl+r", "start", "Start", key_display="F5"),
        Binding("ctrl+o", "browse", "Browse"),
        Binding("delete", "remove", "Remove"),
        Binding("f2", "settings", "Settings"),
        Binding("f3", "details", "Details"),
        Binding("ctrl+l", "log", "Log"),
        Binding("f1", "help", "Help"),
        Binding("ctrl+c", "interrupt", "Stop", priority=False),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self):
        super().__init__()
        self.queue, self.phase = Queue(), QUEUE
        self.said, self.notes = "", {}
        self.encoder = str(settings_rules.current()["encoder"])

    # Layout

    def compose(self) -> ComposeResult:
        with Horizontal(id="top"):
            yield Static(f"{self.TITLE}  {settings_rules.app_version()}", id="title", markup=False)
            yield Static(f"Encoder: {self.encoder}", id="encoder", markup=False)
        with Vertical(id="drop"):
            yield Static("Drop video files or folders anywhere in this window", id="drop-title")
            yield PathInput(placeholder=self._placeholder(), id="path")
        yield RunCard(id="progress")
        yield Static(id="message", markup=False)
        yield DataTable(id="files", cursor_type="row", zebra_stripes=True)
        yield LogCard(id="log-card")
        with Horizontal(id="buttons"):
            yield Button("Start deinterlacing", id="start", variant="primary")
            yield Button("Browse", id="browse")
            yield Button("Input folder", id="input-folder")
            yield Button("Remove", id="remove")
            yield Button("Settings", id="settings-button")
            yield Button("Retry failed", id="retry")
            yield Button("Stop (Ctrl+C)", id="stop", variant="error")
            yield Button("Quit", id="quit")
        yield Footer()

    def on_mount(self):
        """The system's colours and an empty list."""
        self._follow_system()
        self.query_one("#path").focus()
        self._refresh_all()

    def _follow_system(self):
        self._take_theme(theme.from_system())

    def on_app_focus(self):
        """Back in this window: the accent may have changed meanwhile."""
        self.run_worker(self._follow_later, thread=True, exclusive=True, group="theme")

    def _follow_later(self):
        chosen = theme.from_system()
        self.call_from_thread(self._take_theme, chosen)

    def _take_theme(self, chosen):
        if self.theme != chosen.name:
            self.register_theme(chosen)
            self.theme = chosen.name

    def on_resize(self):
        """In a narrow window the folder column goes, in a low one the frame around the path field."""
        self._refresh_all()

    # What is shown

    def say(self, text, warn=False):
        """The one line that answers the last action."""
        self.said = text
        message = self.query_one("#message", Static)
        message.update(text)
        message.set_class(warn, "warn")

    def _placeholder(self):
        if self.phase == RUN:
            return PLACEHOLDER_RUNNING
        return PLACEHOLDER_SHORT if self.size.height < SHORT else PLACEHOLDER

    def _refresh_all(self):
        for phase in (QUEUE, RUN, RESULTS):
            self.screen_stack[0].set_class(phase == self.phase, f"phase-{phase}")
        self.screen_stack[0].set_class(self.size.width < NARROW, "narrow")
        self.query_one(PathInput).placeholder = self._placeholder()
        self._refresh_table()
        self._refresh_buttons()
        self.refresh_bindings()

    def _refresh_table(self):
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear(columns=True)
        columns = self._columns()
        table.add_columns(*columns)
        for path, entry in self.queue.entries.items():
            table.add_row(*(wording.plain(cell(path, entry)) for cell in columns.values()), key=str(path))
        table.move_cursor(row=min(row, max(0, len(self.queue) - 1)))
        table.set_class(len(self.queue) == 0, "empty")

    def _columns(self):
        """The list's columns and what each says of a file: the times once a run knows them, both only in a wide window."""
        wide = self.size.width >= NARROW
        return {
            "Status": lambda path, entry: wording.state_text(entry, self.notes.get(path, "")),
            "File": lambda path, _entry: path.name,
            **(TIMES if wide and self.queue.timed() else {}),
            "Size": lambda _path, entry: wording.size_text(entry.size),
            **(FOLDER if wide else {}),
        }

    def in_this_run(self, path):
        """Whether the child still has to finish `path`: it got its files at the start and works through all of them."""
        held = self.run_child.files if self.run_child is not None else ()
        return path in held and self.queue.entries[path].state in (WAITING, RUNNING)

    def _can_remove(self):
        return any(not self.in_this_run(entry.path) for entry in self.queue.having(WAITING))

    def _refresh_buttons(self):
        waiting = len(self.queue.having(WAITING))
        running = self.phase == RUN
        start = self.query_one("#start", Button)
        start.label = f"Start deinterlacing ({waiting})" if waiting else "Start deinterlacing"
        start.disabled = not waiting
        shown = {
            "start": self.phase == QUEUE,
            "input-folder": self.phase == QUEUE and len(self.queue) == 0,
            "remove": self._can_remove(),
            "settings-button": not running,
            "retry": self.phase == RESULTS and bool(self.queue.having(FAILED, STOPPED)),
            "stop": running,
            "quit": not running,
        }
        for name, visible in shown.items():
            self.query_one(f"#{name}").display = visible

    def check_action(self, action, parameters):
        """The footer shows only the keys that do something now."""
        del parameters
        allowed = {
            "start": self.phase != RUN and bool(self.queue.having(WAITING)),
            "remove": self._can_remove(),
            "settings": self.phase != RUN,
            "details": self.phase == RUN,
            "log": self.phase != QUEUE,
        }
        return allowed.get(action, True)
