"""One setting of config.yaml changed in place (modules/core/config_edit.py)."""

from pathlib import Path

import pytest
import yaml

from modules.core import config_edit
from modules.core.config_edit import ConfigFile, Refused, choices, typed

SHIPPED = Path(__file__).resolve().parents[2] / "config.yaml"


@pytest.fixture(name="copy")
def _copy(tmp_path):
    target = tmp_path / "config.yaml"
    target.write_bytes(SHIPPED.read_bytes())
    return ConfigFile(target)


def _changed_lines(file):
    before, after = SHIPPED.read_text(encoding="utf-8").splitlines(), file.path.read_text(encoding="utf-8").splitlines()
    assert len(before) == len(after)
    return [new for old, new in zip(before, after) if old != new]


def test_one_line_changes_and_changing_back_gives_the_shipped_file(copy):
    """One line changes and changing back gives the shipped file."""
    copy.change("encoder", "av1")
    assert _changed_lines(copy) == ['encoder: "av1"']
    copy.change("auto_drift_correction", False)
    copy.change("resume_segment_minutes", 2)
    assert _changed_lines(copy) == ['encoder: "av1"', "resume_segment_minutes: 2", "auto_drift_correction: false"]
    for key, value in (("encoder", "prores"), ("auto_drift_correction", True), ("resume_segment_minutes", 5)):
        copy.change(key, value)
    assert copy.path.read_bytes() == SHIPPED.read_bytes()


def test_every_setting_of_the_shipped_file_can_be_written(copy):
    """Each is found on its line: writing its own value keeps what the file means."""
    for setting in copy.all():
        if setting.key in copy.content:
            text = getattr(copy, "_changed")(setting.key, setting.value)
            assert yaml.safe_load(text)[setting.key] == copy.content[setting.key], setting.key


@pytest.mark.parametrize(
    ("key", "value"), [("encoder", "loud"), ("resume_segment_minutes", -1), ("audio_sync_offset", "much"), ("debug_logging", 2)]
)
def test_a_value_the_app_would_not_take_is_never_written(copy, key, value):
    """A value the app would not take is never written."""
    with pytest.raises(Refused, match=key):
        copy.change(key, value)
    assert copy.path.read_bytes() == SHIPPED.read_bytes()


def test_windows_line_ends_comments_and_a_missing_setting(tmp_path):
    """Windows line ends comments and a missing setting."""
    file = tmp_path / "c.yaml"
    file.write_bytes(b'encoder:   "prores"  # mine\r\naudio_sync_offset: 0.3')
    config = ConfigFile(file)
    config.change("encoder", "av1")
    config.change("debug_logging", False)
    assert file.read_bytes() == b'encoder:   "av1"  # mine\r\naudio_sync_offset: 0.3\r\ndebug_logging: false\r\n'


def test_text_that_yaml_would_read_as_something_else_is_quoted(tmp_path):
    """Text that yaml would read as something else is quoted."""
    file = tmp_path / "c.yaml"
    file.write_text("audio_bitrate: auto\ndebug_logging:\nmulti:\n  - 1\n", encoding="utf-8")
    config = ConfigFile(file)
    config.change("audio_bitrate", "off")
    config.change("debug_logging", False)
    assert file.read_text(encoding="utf-8") == 'audio_bitrate: "off"\ndebug_logging: false\nmulti:\n  - 1\n'
    with pytest.raises(Refused, match="edit the file"):
        config.change("multi", 2)


@pytest.mark.parametrize("content", [None, b"- a\n", b"a: [\n", b"\xff\xfe\x00"])
def test_a_file_the_app_could_not_use(tmp_path, content):
    """A file the app could not use."""
    file = tmp_path / "c.yaml"
    if content is not None:
        file.write_bytes(content)
    with pytest.raises(Refused):
        ConfigFile(file)


def test_a_file_that_cannot_be_written_keeps_its_content(copy, monkeypatch):
    """A file that cannot be written keeps its content."""
    monkeypatch.setattr(config_edit.os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError(13, "Access is denied")))
    with pytest.raises(Refused, match="Access is denied"):
        copy.change("auto_drift_correction", False)
    assert [path.name for path in copy.path.parent.iterdir()] == ["config.yaml"]
    monkeypatch.setattr(config_edit.tempfile, "mkstemp", lambda **_: (_ for _ in ()).throw(PermissionError(13, "Access is denied")))
    with pytest.raises(Refused):
        copy.change("auto_drift_correction", False)


@pytest.mark.parametrize(
    ("key", "start"),
    [("encoder", "encoder: Final"), ("audio_codec", "audio_codec:"), ("output_file", "I/O CONFIGURATION")],
)
def test_what_the_file_says_about_a_setting(copy, key, start):
    """What the file says about a setting."""
    assert copy.comment(key).startswith(start)


def test_a_comment_ends_where_the_next_setting_begins(copy):
    """A comment ends where the next setting begins."""
    assert "deinterlace_mode" not in copy.comment("encoder")
    assert copy.comment("no_such_setting") == ""


@pytest.mark.parametrize(
    ("key", "values"),
    [
        ("encoder", ("prores", "av1")),
        ("tv_standard", ("auto", "ntsc", "pal")),
        ("audio_sync_offset", ()),
    ],
)
def test_choices_come_from_the_app(key, values):
    """Choices come from the app."""
    assert choices(key) == values


@pytest.mark.parametrize(("text", "value"), [(" 3 ", 3), ("0.5", 0.5), ("no", False), ("a: b", "a: b"), ("[", "["), ("", "")])
def test_typed_values(text, value):
    """Typed values."""
    assert typed(text) == value
