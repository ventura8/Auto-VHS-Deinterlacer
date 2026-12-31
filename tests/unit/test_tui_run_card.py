"""The card of a run: small, expanded, and what it says (modules/tui/run_card.py)."""

import asyncio
import importlib
from unittest.mock import Mock

import pytest
from textual.widgets import Static

from modules.tui import app as tui
from modules.tui import log_card, run_card, shell, theme, wording

PatientPilot = importlib.import_module("tui_pilot").PatientPilot

STEPS = [
    {"text": "Preparing the tape", "state": "done", "took_s": 102.0, "left_s": 0.0},
    {"text": "Deinterlacing the video", "state": "running", "took_s": 60.0, "left_s": 90.0},
    {"text": "Joining and adding the sound", "state": "waiting", "took_s": 0.0, "left_s": 300.0},
]
FILE = {"length_s": 1200.0, "elapsed_s": 150.0, "left_s": 450.0, "steps": STEPS}
REPORT = {"fraction": 0.25, "elapsed_s": 150.0, "left_s": 450.0, "activity": "Deinterlacing", "file": FILE}


def _text(app, name):
    return str(app.query_one(name, Static).content)


def drive(steps, monkeypatch, size=(120, 30)):
    """Runs `steps(app, pilot, card)` on a screen that shows a run."""
    monkeypatch.setattr(theme.os_accent, "read", lambda: (None, None))

    async def session():
        app = tui.DeinterlacerApp()
        async with app.run_test(size=size) as pilot:
            app.phase = shell.RUN
            app.run_child = Mock(stop_asked=None, **{"exit_code.return_value": None, "drain.return_value": [], "report.return_value": {}})
            getattr(app, "_refresh_all")()
            card = app.query_one(run_card.RunCard)
            card.begin("av1")
            card.show(REPORT, "Deinterlacing\nFile 1 of 1: tape.mp4")
            await pilot.pause()
            await steps(app, PatientPilot(app, pilot), card)
            app.phase = shell.QUEUE

    asyncio.run(session())


def _starts(app):
    """The first step's name and every fact, as the card shows them."""
    return {_text(app, "#steps")[:22], *_text(app, "#facts").splitlines()}


def test_it_opens_small_and_expands_with_a_key_and_a_click(monkeypatch):
    """It opens small and expands with a key and a click."""

    async def steps(app, pilot, card):
        assert (app.query_one("#details").display, _text(app, "#more")) == (False, "[+] Show details (F3)")
        small = card.size.height
        await pilot.press("f3")
        await pilot.pause()
        assert card.size.height > small
        assert {"[x] Preparing the tape", "Speed        2.0 times playing speed"} <= _starts(app)
        await pilot.click("#more")
        assert not card.expanded

    drive(steps, monkeypatch)


def test_the_log_and_the_details_take_turns(monkeypatch):
    """The log and the details take turns."""

    async def steps(app, pilot, card):
        await pilot.press("f3", "ctrl+l")
        assert (card.expanded, app.query_one("#log").display) == (False, True)
        await pilot.press("f3")
        assert (card.expanded, app.query_one("#log").display) == (True, False)

    drive(steps, monkeypatch, size=(80, 24))


def test_the_log_card_shows_the_newest_line_and_opens_on_a_click(monkeypatch):
    """The log card shows the newest line and opens on a click."""

    async def steps(app, pilot, _card):
        log = app.query_one(log_card.LogCard)
        getattr(app, "_take_lines")(["one line", "the newest line", "  "])
        assert (_text(app, "#log-more"), _text(app, "#latest")) == ("[+] Show log (Ctrl+L)", "the newest line")
        await pilot.click("#log-more")
        await pilot.pause()
        assert (log.expanded, len(app.query_one("#log").lines)) == (True, 3)
        await pilot.click("#log")
        assert (log.expanded, _text(app, "#log-more"), _text(app, "#latest")) == (True, "[-] Hide log (Ctrl+L)", "")
        await pilot.press("ctrl+l")
        assert (log.expanded, _text(app, "#latest")) == (False, "the newest line")

    drive(steps, monkeypatch)


def test_before_a_run_there_is_no_log_card(monkeypatch):
    """Before a run there is no log card."""

    async def steps(app, pilot, _card):
        app.phase = shell.QUEUE
        getattr(app, "_refresh_all")()
        await pilot.pause()
        assert (app.query_one(log_card.LogCard).display, app.check_action("log", ())) == (False, False)

    drive(steps, monkeypatch)


def test_the_encoder_this_computer_uses(monkeypatch):
    """The encoder this computer uses."""

    async def steps(app, _pilot, card):
        card.note("[ENCODER] AV1 path: NVIDIA GPU enabled (av1_nvenc).")
        card.expand(True)
        assert "av1 (av1_nvenc)" in _text(app, "#facts")
        card.note("[ENCODER] AV1 path: CPU fallback enabled (libsvtav1).")
        assert card.encoder == "av1 (libsvtav1)"

    drive(steps, monkeypatch)


@pytest.mark.parametrize(("step", "ending"), [(STEPS[0], "00:01:42"), (STEPS[1], "00:01:00, 00:01:30 left"), (STEPS[2], "about 00:05:00")])
def test_a_step_says_its_time(step, ending):
    """A step says its time."""
    assert run_card.step_line(step).endswith(ending)


def test_facts_that_are_not_known_are_left_out():
    """Facts that are not known are left out."""
    unknown = run_card.file_facts({**FILE, "length_s": None, "elapsed_s": 0.0, "left_s": 0.0})
    assert run_card.facts_text(unknown).splitlines() == ["This file    0%, about 00:00:00 left"]
    assert not run_card.file_facts(None)
    assert run_card.speed_text(10.0, 0.0) == ""
    assert wording.time_text(None) == ""
