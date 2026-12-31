"""A run stops when the interface that started it is gone (modules/core/interface_parent.py)."""

import os
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import patch

import psutil
import pytest

from modules.core import interface_parent


@pytest.fixture(name="sleeper")
def _sleeper():
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]) as process:
        yield process
        process.kill()


def test_this_process_is_alive_and_another_with_its_id_is_not():
    """This process is alive and another with its id is not."""
    me = interface_parent.token()
    assert interface_parent.alive(me) is True
    assert interface_parent.alive(f"{os.getpid()}:another start") is False


def test_a_process_that_ended_is_not_alive(sleeper):
    """A process that ended is not alive."""
    identity = getattr(interface_parent, "_start_identity")(psutil.Process(sleeper.pid))
    assert interface_parent.alive(f"{sleeper.pid}:{identity}") is True
    sleeper.kill()
    sleeper.wait()
    assert interface_parent.alive(f"{sleeper.pid}:{identity}") is False


def test_a_token_that_cannot_be_read_stops_nothing():
    """A token that cannot be read stops nothing."""
    assert interface_parent.alive("nonsense") is True


def test_the_start_off_linux():
    """The start off linux."""
    process = SimpleNamespace(create_time=lambda: 12.5)
    with patch.object(interface_parent.sys, "platform", "win32"):
        assert getattr(interface_parent, "_start_identity")(process) == "12.5"


def test_everything_the_run_started_is_ended(sleeper):
    """Everything the run started is ended."""
    interface_parent.kill_process_tree(os.getpid(), with_root=False)
    assert sleeper.wait(timeout=20) != 0
    interface_parent.kill_process_tree(sleeper.pid)


def test_a_stopped_run_ends_with_its_own_status():
    """A stopped run ends with its own status."""
    with patch.object(interface_parent, "kill_process_tree") as killed, patch.object(interface_parent.os, "_exit") as left:
        interface_parent.stop_this_run()
    killed.assert_called_once_with(os.getpid(), with_root=False)
    left.assert_called_once_with(interface_parent.EXIT_PARENT_GONE)


def test_the_watchdog_acts_once_the_parent_is_gone():
    """The watchdog acts once the parent is gone."""
    gone = threading.Event()
    interface_parent.start_watchdog(gone.set, {interface_parent.PARENT_ENV: f"{os.getpid()}:another start"}, 0.01)
    assert gone.wait(20)


def test_the_watchdog_leaves_a_run_with_its_parent_alone():
    """The watchdog leaves a run with its parent alone."""
    stopped = interface_parent.start_watchdog(None, {interface_parent.PARENT_ENV: interface_parent.token()}, 0.01)
    assert not stopped.wait(0.1)
    stopped.set()
    assert interface_parent.start_watchdog(environ={}) is None
