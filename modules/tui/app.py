"""The interface as a whole: the ways files get in, and what each key and button does."""

from pathlib import Path

from textual import events
from textual.widgets import DataTable, Static

from modules.core import path_drop
from modules.core.config_edit import ConfigFile, Refused
from modules.core.settings_rules import APP_DIR, CONFIG_PATH

from . import dialogs
from .browse import Browser
from .drop_field import QUIET_S, Burst, PathInput
from .file_queue import WAITING
from .log_card import LogCard
from .run_card import RunCard
from .running import RunningShell
from .settings import Settings
from .shell import QUEUE, RESULTS

TICK_S = 0.25
INPUT_DIR = APP_DIR / "input"


class DeinterlacerApp(RunningShell):
    """The queue, a run and its results."""

    def __init__(self, paths=(), **options):
        super().__init__(**options)
        self.first_paths = list(paths)
        self.burst, self.quiet_timer = Burst(), None

    def on_mount(self):
        """The clock, and the files given on the command line."""
        self.set_interval(TICK_S, self.tick)
        self.call_after_refresh(self._take_first_paths)

    def _take_first_paths(self):
        if self.first_paths:
            self.add_paths(self.first_paths)
            self.action_start()

    # Drag and drop, paste and typing

    async def on_event(self, event):
        """A character typed anywhere but in the path field goes there: some terminals type a dropped path."""
        if isinstance(event, events.Key) and event.is_printable and not event.is_forwarded:
            self._to_path_field(event)
        await super().on_event(event)

    def _to_path_field(self, event):
        if len(self.screen_stack) > 1:
            return
        field = self.query_one(PathInput)
        if self.focused is not field and event.character != " ":
            self.screen.set_focus(field)
        self.burst.key()

    def on_paste(self, event):
        """Files dropped on the window, or a path pasted."""
        event.stop()
        self._take_text(event.text)

    def on_input_changed(self, event):
        """Waits for the typing to pause, then looks whether it was a drop."""
        if self.quiet_timer is not None:
            self.quiet_timer.stop()
        if not event.value:
            self.burst.clear()
            return
        self.quiet_timer = self.set_timer(QUIET_S, self._typing_paused)

    def _typing_paused(self):
        if self.burst.dropped():
            self._take_text(self.query_one(PathInput).value)

    def on_input_submitted(self, event):
        """Enter adds the path; in an empty field it starts, or looks into the input folder like the plain console."""
        if event.value.strip():
            self._take_text(event.value)
        elif self.queue.having(WAITING):
            self.action_start()
        elif self.phase == QUEUE:
            self._use_input_folder()

    def _take_text(self, text):
        paths = path_drop.paths_in(text)
        found = any(path.exists() for path in paths)
        field = self.query_one(PathInput)
        if found:
            field.value = ""
        elif field.value != text:
            field.value = " ".join(text.split("\n")).strip()
        self.burst.clear()
        if paths:
            self.add_paths(paths)

    def add_paths(self, paths):
        """Adds files and folders and says what came of it."""
        added = self.queue.add(paths)
        self.say(added.text(), warn=not added.new)
        if self.phase == RESULTS and added.new:
            self.phase = QUEUE
        self._refresh_all()

    def _use_input_folder(self):
        try:
            INPUT_DIR.mkdir(exist_ok=True)
        except OSError:
            self.say(f"Could not open the input folder: {INPUT_DIR.absolute()}", warn=True)
            return
        self.add_paths([INPUT_DIR.absolute()])

    # Actions

    def on_button_pressed(self, event):
        """The buttons do what the keys do."""
        actions = {
            "start": self.action_start,
            "browse": self.action_browse,
            "input-folder": self._use_input_folder,
            "remove": self.action_remove,
            "settings-button": self.action_settings,
            "retry": self._retry,
            "stop": self.action_interrupt,
            "quit": self.exit_with_result,
        }
        action = actions.get(event.button.id)
        if action is not None:
            action()

    def action_browse(self):
        """The file browser, in the folder last used."""
        last = next(reversed(self.queue.entries), None)
        self.push_screen(Browser(last.parent if last else Path.home()), lambda paths: self.add_paths(paths) if paths else None)

    def action_settings(self):
        """The settings, unless a run is on: its later files would start with other ones."""
        try:
            file = ConfigFile(CONFIG_PATH)
        except Refused as exc:
            self.say(str(exc), warn=True)
            return
        self.push_screen(Settings(file), lambda _changed: self._take_encoder(file.settings["encoder"]))

    def _take_encoder(self, encoder):
        self.encoder = encoder
        self.query_one("#encoder", Static).update(f"Encoder: {encoder}")

    def action_help(self):
        """The help."""
        self.push_screen(dialogs.help_page())

    def action_log(self):
        """Shows or hides the log."""
        self._open(log=not self.query_one(LogCard).expanded)

    def action_details(self):
        """Expands the card of the run, or makes it small again."""
        self._open(details=not self.query_one(RunCard).expanded)

    def on_run_card_toggled(self):
        """A click on the card."""
        self.action_details()

    def on_log_head_clicked(self):
        """A click on the log's first row."""
        self.action_log()

    def _open(self, log=False, details=False):
        """The log or the details: a usual window has no room for both."""
        self.query_one(LogCard).expand(log)
        self.query_one(RunCard).expand(details)
        self.screen_stack[0].set_class(log, "with-log")
        self.screen_stack[0].set_class(details, "with-details")

    def action_remove(self):
        """Takes the selected file out of the list."""
        paths = list(self.queue.entries)
        row = self.query_one(DataTable).cursor_row
        if not 0 <= row < len(paths):
            return
        if self.in_this_run(paths[row]):
            self.say(f"{paths[row].name} is part of this run. Stop the run to take it out", warn=True)
            return
        self.queue.remove(paths[row])
        self.say(f"Removed {paths[row].name} from the list (the file itself stays)")
        self._refresh_all()
