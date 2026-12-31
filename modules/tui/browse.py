"""A file browser for the keyboard: the way to add files where nothing can be dropped, as over SSH."""

import os
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, OptionList, Static
from textual.widgets.option_list import Option

from .file_queue import captures_in

# The list of drives stands above every Windows drive: a folder of no path.
DRIVES = None
MARKS = {True: "[x]", False: "[ ]"}


def drives():
    """Every drive of a Windows machine; empty elsewhere."""
    lister = getattr(os, "listdrives", None)
    return [Path(drive) for drive in lister()] if lister else []


def parent_of(folder):
    """The folder above; the list of drives above a Windows drive; the top itself elsewhere."""
    if folder is DRIVES or folder.parent != folder:
        return folder if folder is DRIVES else folder.parent
    return DRIVES if drives() else folder


def contents(folder):
    """The folders and the videos in `folder`, by name; hidden ones are left out."""
    if folder is DRIVES:
        return drives(), []
    items = _visible(folder)
    folders = list(filter(_is_folder, items))
    return folders, [item for item in captures_in(items) if item not in folders]


def _visible(folder):
    try:
        return sorted((item for item in folder.iterdir() if not item.name.startswith(".")), key=lambda item: item.name.lower())
    except OSError:
        return []


def _is_folder(item):
    try:
        return item.is_dir()
    except OSError:
        return False


class Browser(ModalScreen[list]):
    """Closes with the paths to add: the marked videos, or the whole folder."""

    BINDINGS = [
        Binding("escape,ctrl+c", "cancel", "Cancel"),
        Binding("backspace,left", "up", "Folder above"),
        Binding("ctrl+a", "whole_folder", "Add whole folder"),
    ]

    def __init__(self, start):
        super().__init__()
        self.folder, self.marked, self.items, self.first_video = start, [], [], 1

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog browser"):
            yield Static("Add files", classes="dialog-title")
            yield Static(id="where", markup=False)
            yield OptionList(id="items", markup=False)
            yield Static("Enter opens a folder or marks a video. Backspace goes up.", classes="hint")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Add marked", id="add", variant="primary")
                yield Button("Add whole folder", id="whole")
                yield Button("Cancel", id="cancel")

    def on_mount(self):
        """Shows the first folder."""
        self._show()

    def _show(self, at=0):
        folders, videos = contents(self.folder)
        self.items = [parent_of(self.folder), *folders, *videos]
        self.first_video = 1 + len(folders)
        listing = self.query_one(OptionList)
        listing.clear_options()
        listing.add_options([Option(self._label(row, item, len(folders))) for row, item in enumerate(self.items)])
        listing.highlighted = at
        listing.focus()
        self.query_one("#where", Static).update("This computer" if self.folder is DRIVES else str(self.folder))
        self._show_count()

    def _label(self, row, item, folder_count):
        if row == 0:
            return "..  (folder above)"
        if row <= folder_count:
            return f"{item.name}{os.sep}" if item.name else str(item)
        return f"{MARKS[item in self.marked]} {item.name}"

    def _show_count(self):
        button = self.query_one("#add", Button)
        button.label = f"Add marked ({len(self.marked)})"
        button.disabled = not self.marked
        self.query_one("#whole", Button).disabled = self.folder is DRIVES

    def on_option_list_option_selected(self, event):
        """Opens a folder, or marks a video."""
        item = self.items[event.option_index]
        if event.option_index < self.first_video:
            self.folder = item
            self._show()
            return
        self._mark(item)
        self._show(event.option_index)

    def _mark(self, item):
        if item in self.marked:
            self.marked.remove(item)
        else:
            self.marked.append(item)

    def action_up(self):
        """The folder above."""
        self.folder = parent_of(self.folder)
        self._show()

    def action_whole_folder(self):
        """Adds every video of the folder shown."""
        if self.folder is not DRIVES:
            self.dismiss([self.folder])

    def action_cancel(self):
        """Adds nothing."""
        self.dismiss([])

    def on_button_pressed(self, event):
        """The three buttons."""
        chosen = {"add": self.marked, "whole": [self.folder]}
        self.dismiss(chosen.get(event.button.id, []))
