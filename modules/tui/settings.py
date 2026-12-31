"""The settings: the everyday ones in plain words, every other one by searching for its name."""

from collections import namedtuple

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option

from modules.core.config_edit import Refused, choices, typed

Everyday = namedtuple("Everyday", "label about options")
CLOSE_KEYS, SETTINGS_LIST = "escape,ctrl+c", "#settings"
ON_OFF = {True: "On", False: "Off"}
EVERYDAY = {
    "encoder": Everyday(
        "Encoder",
        "The format of the finished video.",
        {"prores": "ProRes 422 HQ, for archives and editing. Large files", "av1": "AV1, small files. Uses an NVIDIA card that can"},
    ),
    "tv_standard": Everyday(
        "TV standard",
        "The frame rate of the tape.",
        {"auto": "Read from each tape (recommended)", "ntsc": "29.97 frames, USA and Japan", "pal": "25 frames, Europe and Australia"},
    ),
    "field_order": Everyday(
        "Field order",
        "Which half of each picture comes first. Movement that jumps back and forth means the other one is right.",
        {"tff": "Top field first, nearly every VHS capture", "bff": "Bottom field first, as in DV"},
    ),
    "audio_codec": Everyday(
        "Sound format",
        "FLAC needs the av1 encoder: a ProRes file cannot hold it.",
        {"aac": "Plays everywhere", "flac": "Lossless, smaller than PCM", "pcm_s24le": "Lossless, for every editor"},
    ),
    "auto_drift_correction": Everyday(
        "Correct sound drift", "For sound that slowly runs away from the picture. It is stretched to the video's length.", ON_OFF
    ),
    "performance_profile": Everyday(
        "Use of the computer",
        "The values of manual are under manual_settings in the file.",
        {"auto": "Everything this computer has (recommended)", "manual": "What config.yaml says"},
    ),
}


def options_of(setting):
    """The values to pick from, each with its words; empty when the value is typed."""
    if setting.key in EVERYDAY:
        return EVERYDAY[setting.key].options
    if isinstance(setting.value, bool):
        return ON_OFF
    return {value: value for value in choices(setting.key)}


def label_of(setting):
    """The setting's name for people, or its key."""
    return EVERYDAY[setting.key].label if setting.key in EVERYDAY else setting.key


def value_text(setting):
    """The value in a word or two."""
    if isinstance(setting.value, bool):
        return ON_OFF[setting.value]
    return "(empty)" if setting.value == "" else str(setting.value)


def matching(settings, text):
    """The everyday settings, or with a search every setting whose name or label holds each word."""
    words = text.lower().replace("_", " ").split()
    return [setting for setting in settings if _holds(setting, words)] if words else _everyday(settings)


def _everyday(settings):
    known = {setting.key: setting for setting in settings}
    return [known[key] for key in EVERYDAY if key in known]


def _holds(setting, words):
    name = f"{setting.key.replace('_', ' ')} {label_of(setting)}".lower()
    return all(word in name for word in words)


class Settings(ModalScreen[bool]):
    """The list of settings; each change is saved at once. Closes with whether anything changed."""

    BINDINGS = [Binding(CLOSE_KEYS, "close", "Close"), Binding("down", "to_list", show=False)]

    def __init__(self, file):
        super().__init__()
        self.file, self.shown, self.changed = file, [], False

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog settings"):
            yield Static("Settings", classes="dialog-title")
            yield Input(placeholder=f"Search all {len(self.file.all())} settings by name", id="search")
            yield OptionList(id="settings", markup=False)
            with VerticalScroll(id="about-box", can_focus=False):
                yield Static(id="about", markup=False)
            yield Static("Enter changes a setting and saves it at once.", id="said", classes="hint", markup=False)
            with Horizontal(classes="dialog-buttons"):
                yield Button("Close", id="close", variant="primary")

    def on_mount(self):
        """The everyday settings, the first one selected."""
        self._show()
        self.query_one(SETTINGS_LIST).focus()

    def _show(self, at=0):
        self.shown = matching(self.file.all(), self.query_one("#search", Input).value)
        width = max((len(label_of(setting)) for setting in self.shown), default=0)
        listing = self.query_one(SETTINGS_LIST, OptionList)
        listing.clear_options()
        listing.add_options([Option(f"{label_of(setting):<{width}}   {value_text(setting)}") for setting in self.shown])
        listing.highlighted = at if self.shown else None
        if not self.shown:
            self.query_one("#about", Static).update("No setting has that name.")

    def on_input_changed(self):
        """Searches while typing."""
        self._show()

    def on_input_submitted(self):
        """Enter in the search goes to what it found."""
        self.action_to_list()

    def action_to_list(self):
        """Into the list."""
        self.query_one(SETTINGS_LIST).focus()

    def on_option_list_option_highlighted(self, event):
        """What the selected setting is about."""
        setting = self.shown[event.option_index]
        about = EVERYDAY[setting.key].about if setting.key in EVERYDAY else self.file.comment(setting.key)
        name = f"{setting.key} in {self.file.path.name}"
        self.query_one("#about", Static).update(f"{about}\n{name}" if setting.key in EVERYDAY else about or name)
        self.query_one("#about-box").scroll_home(animate=False)

    def on_option_list_option_selected(self, event):
        """Turns a switch over, or asks for the new value."""
        setting, row = self.shown[event.option_index], event.option_index
        if isinstance(setting.value, bool):
            self._save(setting, row, not setting.value)
            return
        options = options_of(setting)
        dialog = Pick(label_of(setting), options, setting.value) if options else Type(label_of(setting), setting.value)
        self.app.push_screen(dialog, lambda value: None if value is None else self._save(setting, row, value))

    def _save(self, setting, row, value):
        try:
            self.file.change(setting.key, value)
        except Refused as exc:
            self._say(str(exc), warn=True)
            return
        self.changed = True
        self._show(row)
        self._say(f"Saved: {label_of(setting)} is now {value_text(setting._replace(value=value))}. Used from the next run.")

    def _say(self, text, warn=False):
        said = self.query_one("#said", Static)
        said.update(text)
        said.set_class(warn, "warn")

    def action_close(self):
        """Back to the files."""
        self.dismiss(self.changed)

    def on_button_pressed(self):
        """Back to the files."""
        self.dismiss(self.changed)


class Pick(ModalScreen):
    """One of a few values; None when left."""

    BINDINGS = [Binding(CLOSE_KEYS, "leave", "Back")]

    def __init__(self, title, options, value):
        super().__init__()
        self.heading, self.options, self.value = title, options, value

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self.heading, classes="dialog-title", markup=False)
            yield OptionList(*(Option(self._row(value, words)) for value, words in self.options.items()), id="values", markup=False)
            yield Static("Enter takes the selected one. Escape leaves it as it is.", classes="hint")

    def _row(self, value, words):
        mark = "(o)" if value == self.value else "( )"
        plain = isinstance(value, bool) or words == str(value)
        return f"{mark} {words}" if plain else f"{mark} {value}: {words}"

    def on_mount(self):
        """The present value is selected."""
        values = list(self.options)
        listing = self.query_one("#values", OptionList)
        listing.highlighted = values.index(self.value) if self.value in values else 0
        listing.focus()

    def on_option_list_option_selected(self, event):
        """Takes it."""
        self.dismiss(list(self.options)[event.option_index])

    def action_leave(self):
        """Changes nothing."""
        self.dismiss(None)


class Type(ModalScreen):
    """A number or a text; None when left."""

    BINDINGS = [Binding(CLOSE_KEYS, "leave", "Back")]

    def __init__(self, title, value):
        super().__init__()
        self.heading, self.value = title, value

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self.heading, classes="dialog-title", markup=False)
            yield Input(str(self.value), id="value")
            yield Static("Enter saves it. Escape leaves it as it is.", classes="hint")

    def on_input_submitted(self, event):
        """Takes it."""
        self.dismiss(typed(event.value))

    def action_leave(self):
        """Changes nothing."""
        self.dismiss(None)
