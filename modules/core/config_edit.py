"""Changing one setting of `config.yaml` in place: its comments, its order and every other byte stay.

A value set back leaves the shipped file again. `settings_rules` judges a new value: one the app could not run with is
never written.
"""

import contextlib
import itertools
import json
import os
import re
import tempfile
from collections import namedtuple
from pathlib import Path

import yaml

from modules.core import settings_rules

Setting = namedtuple("Setting", "key value")
_SCALARS = (bool, int, float, str)
_RULER = re.compile(r"^#\s*[-=]{5,}\s*$")
_TOPIC = re.compile(r"^#\s*'?[a-z][a-z0-9]*(?:_[a-z0-9]+)*'?\s*(?:\(.*|:.*)$")
_VALUE = r"(?P<value>\"[^\"]*\"|'[^']*'|[^\s#][^#\r\n]*?)?"


class Refused(ValueError):
    """A value the app would not take, or a file that cannot be changed; the text says which."""


def _line(key):
    """The one line that sets `key`."""
    return re.compile(rf"^(?P<name>{re.escape(key)}:[ \t]*){_VALUE}(?P<rest>[ \t]*(?:#[^\r\n]*)?\r?)$", re.MULTILINE)


def choices(key):
    """The values a setting takes when they are a fixed list, else ()."""
    return settings_rules.CHOICES.get(key, ())


def _written(value, before):
    """`value` as YAML, quoted when the text it replaces is, or when it would read as something else."""
    if isinstance(value, str) and (before.startswith(('"', "'")) or _parsed(value) != value):
        return json.dumps(value)
    return value if isinstance(value, str) else json.dumps(value)


def _parsed(text):
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return None


def typed(text):
    """What a person typed as a value: a number or yes/no where it is one, else the text."""
    value = _parsed(text.strip())
    return value if isinstance(value, (bool, int, float)) else text.strip()


class ConfigFile:
    """The configuration file the app reads."""

    def __init__(self, path):
        self.path = Path(path)
        self.reload()

    def reload(self):
        """Reads the file again; Refused when it is none the app could use."""
        try:
            self.text = self.path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise Refused(f"Could not read {self.path}: {exc}") from exc
        self.content = _parsed(self.text)
        if not isinstance(self.content, dict):
            raise Refused(f"{self.path} is not a valid settings file")
        self.settings = settings_rules.with_defaults(self.content)

    def all(self):
        """Every setting with one value, the file's own first and in its order; lists and tables are left to an editor."""
        keys = dict.fromkeys([*self.content, *self.settings])
        return [Setting(key, self.settings[key]) for key in keys if isinstance(self.settings.get(key), _SCALARS)]

    def comment(self, key):
        """What the file says about a setting: the comment above it, from the line that names it when one does."""
        at = _line(key).search(self.text)
        above = reversed(self.text[: at.start()].splitlines() if at else [])
        # Past the settings that share the comment, up to the first blank line.
        above = itertools.takewhile(str.strip, above)
        above = itertools.dropwhile(lambda line: not line.startswith("#"), above)
        block = list(itertools.takewhile(lambda line: line.startswith("#"), above))[::-1]
        return "\n".join(line.lstrip("#").removeprefix(" ").rstrip() for line in _about(key, block)).strip()

    def change(self, key, value):
        """Writes a new value; Refused when the app would not take it or the file cannot be written."""
        text = self._changed(key, value)
        content = _parsed(text)
        if content != {**self.content, key: value}:
            raise Refused(f"Could not change {key} in {self.path.name}; edit the file instead")
        settings = settings_rules.with_defaults(content)
        reason = settings_rules.problem(key, value, settings)
        if reason:
            raise Refused(reason)
        self._write(text)
        self.text, self.content, self.settings = text, content, settings

    def _changed(self, key, value):
        lines = list(_line(key).finditer(self.text))
        if not lines:
            return self._appended(key, value)
        found = lines[-1]
        name = found["name"] if found["name"] != f"{key}:" else f"{key}: "
        line = f"{name}{_written(value, found['value'] or '')}{found['rest']}"
        start, end = found.span()
        return self.text[:start] + line + self.text[end:]

    def _appended(self, key, value):
        ending = "\r\n" if "\r\n" in self.text else "\n"
        gap = "" if self.text.endswith("\n") else ending
        return f"{self.text}{gap}{key}: {_written(value, '')}{ending}"

    def _write(self, text):
        """Replaces the file in one step, so a crash leaves the old one or the new one."""
        handle, name = -1, None
        try:
            handle, name = tempfile.mkstemp(prefix=self.path.name, suffix=".tmp", dir=self.path.parent)
            with os.fdopen(handle, "wb") as target:
                target.write(text.encode("utf-8"))
            os.chmod(name, self.path.stat().st_mode)
            os.replace(name, self.path)
        except OSError as exc:
            _remove(name)
            raise Refused(f"Could not save {self.path}: {exc.strerror or exc}") from exc


def _remove(name):
    if name is not None:
        with contextlib.suppress(OSError):
            os.unlink(name)


def _split(block):
    """The block cut before every line that opens with a setting's name."""
    starts = [0, *(row for row, line in enumerate(block) if _TOPIC.match(line)), len(block)]
    return [block[start:end] for start, end in itertools.pairwise(starts)]


def _about(key, block):
    """The part of a comment block that is about `key`: from the line opening with its name to the next such line."""
    block = list(itertools.filterfalse(_RULER.match, block))
    parts = _split(block)
    named = re.compile(rf"^#\s*'?{re.escape(key)}\b")
    return next((part for part in parts if named.match("".join(part[:1]))), block)
