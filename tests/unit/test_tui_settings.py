"""The settings screen (modules/tui/settings.py)."""

import asyncio
import importlib
from pathlib import Path

import pytest
from textual.widgets import Input, OptionList, Static

from modules.core import settings_rules
from modules.core.config_edit import ConfigFile, Setting
from modules.tui import app as tui
from modules.tui import settings, shell, theme

PatientPilot = importlib.import_module("tui_pilot").PatientPilot

SHIPPED = Path(__file__).resolve().parents[2] / "config.yaml"


@pytest.fixture(name="file")
def _file(tmp_path, monkeypatch):
    target = tmp_path / "config.yaml"
    target.write_bytes(SHIPPED.read_bytes())
    monkeypatch.setattr(tui, "CONFIG_PATH", target)
    monkeypatch.setattr(theme.os_accent, "read", lambda: (None, None))
    return target


def drive(steps):
    """Runs `steps(app, pilot)` with the settings open."""

    async def session():
        app = tui.DeinterlacerApp()
        async with app.run_test(size=(110, 34)) as pilot:
            patient = PatientPilot(app, pilot)
            await patient.press("f2")
            await steps(app, patient)

    asyncio.run(session())


def _values(file):
    return ConfigFile(file).settings


def _said(app):
    return str(app.screen.query_one("#said", Static).content)


def test_the_encoder_is_picked_and_shown_and_names_the_output(file):
    """The encoder is picked and shown and names the output."""

    async def steps(app, pilot):
        assert [setting.key for setting in app.screen.shown] == list(settings.EVERYDAY)
        await pilot.press("enter")
        await pilot.press("down", "enter")
        assert "Encoder is now av1" in _said(app)
        await pilot.press("escape")
        assert (app.encoder, str(app.query_one("#encoder", Static).content)) == ("av1", "Encoder: av1")

    drive(steps)
    assert _values(file)["encoder"] == "av1"


def test_a_switch_turns_over_and_back(file):
    """A switch turns over and back."""

    async def steps(app, pilot):
        await pilot.press("down", "down", "down", "down", "enter")
        assert _values(file)["auto_drift_correction"] is False
        assert app.screen.query_one("#settings", OptionList).highlighted == 4
        await pilot.press("enter")
        await pilot.click("#close")

    drive(steps)
    assert file.read_bytes() == SHIPPED.read_bytes()


def test_any_setting_is_found_by_name_and_a_wrong_value_is_refused(file):
    """Any setting is found by name and a wrong value is refused."""

    async def steps(app, pilot):
        app.screen.query_one("#search").focus()
        await pilot.press(*"sync offset", "enter")
        assert [setting.key for setting in app.screen.shown] == ["audio_sync_offset"]
        assert "Fixed delay" in str(app.screen.query_one("#about", Static).content)
        await pilot.press("enter")
        app.screen.query_one(Input).value = "loud"
        await pilot.press("enter")
        assert "audio_sync_offset must be a number" in _said(app)
        await pilot.press("enter")
        app.screen.query_one(Input).value = "0.5"
        await pilot.press("enter")
        await pilot.press("enter", "escape")
        app.screen.query_one("#search", Input).value = "no such thing"
        await pilot.pause()
        assert app.screen.shown == []
        await pilot.press("down")

    drive(steps)
    assert _values(file)["audio_sync_offset"] == 0.5


def test_leaving_a_pick_changes_nothing(file):
    """Leaving a pick changes nothing."""

    async def steps(_app, pilot):
        await pilot.press("enter", "escape", "escape")

    drive(steps)
    assert file.read_bytes() == SHIPPED.read_bytes()


def test_a_file_that_cannot_be_read_says_so(file):
    """A file that cannot be read says so."""
    file.write_text("- nothing\n", encoding="utf-8")

    async def steps(app, _pilot):
        assert "not a valid settings file" in app.said
        assert len(app.screen_stack) == 1
        app.phase = shell.RUN
        allowed = app.check_action("settings", ())
        app.phase = shell.QUEUE
        assert allowed is False

    drive(steps)


def test_every_value_offered_is_one_the_app_takes():
    """Every value offered is one the app takes."""
    offered = {key: set(everyday.options) for key, everyday in settings.EVERYDAY.items() if everyday.options != settings.ON_OFF}
    assert offered == {key: set(settings_rules.CHOICES[key]) for key in offered}
    assert set(settings.EVERYDAY) <= set(settings_rules.DEFAULTS)


def test_the_words_for_values():
    """The words for values."""
    assert settings.value_text(Setting("a", "")) == "(empty)"
    assert settings.options_of(Setting("deinterlace_mode", "QTGMC")) == {"QTGMC": "QTGMC"}
    assert settings.options_of(Setting("debug_logging", True)) == settings.ON_OFF
