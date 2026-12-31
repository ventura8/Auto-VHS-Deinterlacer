"""The command line's own switches (modules/core/cli_options.py) and what the console does with them."""

import io
from unittest.mock import patch

import pytest

from modules.core import cli_options
from modules.runtime import pipeline


def test_the_file_list_on_standard_input(monkeypatch):
    """The paths take the place of the switch, whatever the console's own encoding; without it nothing is read."""
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO("a b.mp4\r\nCrăciun\u2028\x85.mp4\n".encode()), encoding="ascii"))
    argv = ["x.mp4", "--no-pause", "--files-from-stdin", "--no-tui", "y.mp4"]
    assert cli_options.paths_only(argv) == (["x.mp4", "a b.mp4", "Crăciun\u2028\x85.mp4", "y.mp4"], True)
    monkeypatch.setattr("sys.stdin", None)
    assert cli_options.paths_only(["x.mp4"]) == (["x.mp4"], False)


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_starts_nothing(flag, capsys):
    """Help starts nothing."""
    with patch.object(pipeline.sys, "argv", ["app", flag]), patch.object(pipeline, "_main") as started:
        pipeline.main()
    assert "Usage:" in capsys.readouterr().out
    started.assert_not_called()


def test_no_pause_leaves_without_a_prompt():
    """No pause leaves without a prompt."""
    with patch.object(pipeline.sys, "argv", ["app"]), patch("builtins.input") as asked:
        getattr(pipeline, "_prompt_before_exit_if_interactive")(True)
        asked.assert_not_called()
        getattr(pipeline, "_prompt_before_exit_if_interactive")()
        asked.assert_called_once()
