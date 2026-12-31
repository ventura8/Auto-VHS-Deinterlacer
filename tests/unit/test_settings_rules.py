"""The settings read without starting the app (modules/core/settings_rules.py) and the names of files (outputs.py)."""

from pathlib import Path

import pytest

from modules.core import config, outputs, settings_rules


def test_what_the_shipped_file_says_is_no_problem():
    """What the shipped file says is no problem."""
    settings = settings_rules.current()
    assert not [key for key in settings if settings_rules.problem(key, settings[key], settings)]


@pytest.mark.parametrize(
    ("key", "value", "words"),
    [
        ("encoder", "h264", "one of prores, av1"),
        ("debug_logging", "yes", "on or off"),
        ("audio_sync_offset", True, "must be a number"),
        ("audio_sync_offset", float("nan"), "must be a number"),
        ("resume_segment_minutes", -1, "0 or more"),
        ("audio_bitrate", " ", "cannot be"),
        ("output_suffix", "a/b", "cannot hold a folder"),
    ],
)
def test_a_value_the_app_could_not_run_with(key, value, words):
    """A value the app could not run with."""
    assert words in settings_rules.problem(key, value, {key: value})


@pytest.mark.parametrize(("key", "value"), [("audio_sync_offset", -0.2), ("output_suffix", "_done"), ("qtgmc_settings", {}), ("mine", 3)])
def test_a_value_it_can_run_with(key, value):
    """A value it can run with."""
    assert settings_rules.problem(key, value, {key: value}) is None


def test_flac_does_not_fit_a_prores_file():
    """Flac does not fit a prores file."""
    both = {"encoder": "prores", "audio_codec": "flac"}
    assert "FLAC" in settings_rules.problem("encoder", "prores", both)
    assert settings_rules.problem("audio_codec", "flac", {**both, "encoder": "av1"}) is None


@pytest.mark.parametrize("content", [None, "- a\n", "a: ["])
def test_a_file_that_cannot_be_used_leaves_the_defaults(tmp_path, content):
    """A file that cannot be used leaves the defaults."""
    file = tmp_path / "config.yaml"
    if content:
        file.write_text(content, encoding="utf-8")
    assert settings_rules.current(file) == settings_rules.DEFAULTS


def test_the_version(monkeypatch, tmp_path):
    """The version."""
    assert settings_rules.app_version().count(".") == 2
    monkeypatch.setattr(settings_rules, "APP_DIR", tmp_path)
    assert settings_rules.app_version() == ""


def test_the_console_takes_the_encoders_offered():
    """The console takes the encoders offered."""
    assert set(config.VALID_ENCODERS) == set(settings_rules.CHOICES["encoder"])


@pytest.mark.parametrize(("encoder", "name"), [("prores", "a_deinterlaced_prores.mov"), ("av1", "a_deinterlaced_av1.mkv")])
def test_where_the_result_goes(encoder, name):
    """Where the result goes."""
    assert outputs.output_path(Path("tapes/a.avi"), encoder, {}) == Path("tapes") / name


def test_the_names_of_captures():
    """The names of captures."""
    settings = {"output_suffix": "_done", "output_suffix_av1": None}
    names = ("a.MP4", "a.txt", "a_done.mov", "a_deinterlaced_av1.mkv", "a_intermediate.mov")
    assert [outputs.is_capture_name(Path(name), settings) for name in names] == [True, False, False, False, False]
