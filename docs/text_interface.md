# Text Interface

`start.bat` and `./start.sh` open a full-screen interface in the terminal
(since v1.3.0). It works on Windows, Linux and macOS, and over SSH. Where it
cannot run, the plain console takes over by itself.

![The empty interface with its drop field](../assets/screenshots/tui_empty.png)

## Adding Files

- **Drop** video files or folders anywhere in the window, one or many, also
  while a run is on: they are deinterlaced after the ones in the list.
- **Paste or type** a path, then press Enter.
- **Browse** with Ctrl+O, the way that needs no mouse and works over SSH.
- **Drop them onto `start.bat`**, or name them on the command line: the run
  starts at once.

The older Windows console hands over only the first of several files dropped
together. Drop their folder there, or use Windows Terminal.

![Three files waiting in the list](../assets/screenshots/tui_files.png)

![The file browser with one video marked](../assets/screenshots/tui_browse.png)

## A Run

The card shows the present activity, the file, the percentage, the time so far
and the time left. The list has each file's length and, once it is done, the
time it took.

![A run under way](../assets/screenshots/tui_running.png)

F3 or a click on the card shows the details: every step with its time or what
it still needs, the encoder this computer uses, this file's share, its speed
against playing time, and how busy the computer is. The times left are
estimates, corrected as the encode moves on.

![The card with its details](../assets/screenshots/tui_details.png)

The log has its own card. Closed, it shows the newest line; Ctrl+L or a click on
its first row opens it. In a window of the usual size the details and the log
take turns:

![The log card, open](../assets/screenshots/tui_log.png)

Stopping asks first, with the safe answer selected. The finished parts of the
file under way are kept, and starting it again goes on from there:

![The question before a stop](../assets/screenshots/tui_stop.png)

At the end each file has its result, a failed one with the reason:

![Two files deinterlaced and one failed](../assets/screenshots/tui_results.png)

The diagnostics notice is shown once, before the first run. It does not appear
when [monitoring](BETTER_STACK.md) is switched off:

![The diagnostics notice](../assets/screenshots/tui_first_run.png)

## Settings

F2 opens the settings: the encoder and the five other everyday ones, each with
what it does. Enter changes one, and it is saved at once in `config.yaml`. The
next run uses it. Settings cannot be opened during a run.

![The everyday settings](../assets/screenshots/tui_settings.png)

The search finds every setting that holds one value, by its name in
`config.yaml`, and shows the comment the file has on it. Tables, such as
`qtgmc_settings` and `manual_settings`, are changed in the file itself.

- Only the value changes. The comments and every other line stay as they are.
- A value the app would not take is refused with the reason, and nothing is
  written. FLAC sound with the ProRes encoder is one: a `.mov` file cannot hold
  it.
- Setting everything back makes it the shipped file again.

## Keys

| Key | Does |
| --- | --- |
| F5 or Ctrl+R | Starts deinterlacing |
| Ctrl+O | Browses for files |
| F2 | Settings |
| Tab, Shift+Tab | Next or previous field or button |
| Delete | Takes the selected file out of the list; during a run, only one added after it started |
| F3 | Shows or hides the details of a run |
| Ctrl+L | Opens or closes the log card |
| Ctrl+C | Asks to stop the run; pressed again, stops at once; quits when idle |
| Ctrl+Q | Quits, and asks first during a run |
| F1 | Help |

## When the Plain Console Is Used

| Case | Says why |
| --- | --- |
| `--no-tui`, `--help` or `AUTO_VHS_TUI=0` | No |
| No person at the terminal: a pipe, a script, a scheduled task | No |
| Textual is not installed | Yes |
| `TERM=dumb` | Yes |
| A Windows screen reader is running | Yes |
| The window is smaller than 60x18 | Yes |
| The interface breaks down, also in the middle of a run | Yes |

After a breakdown the plain console goes on with the files that were not
finished. `AUTO_VHS_TUI=1` opens the interface in a small window or beside a
screen reader. `auto_deinterlancer.py` is always the plain console, so scripts
that call it see no change.

The interface ends with status 0 when every file is done, 1 when one failed or
was stopped, and 2 when nothing ran.

## Colours

The interface takes the accent colour and the light or dark preference of the
system, and reads them again when the window gets the focus. The accent is
moved towards white or black only as far as 4.5:1 contrast needs.

| System | Accent from |
| --- | --- |
| Windows | Entry 3 of `AccentPalette` in `HKCU`, the one Settings shows |
| macOS | `AppleAccentColor` |
| Linux | The desktop portal, then GNOME, then KDE |
| None found | `#0078D4` |

![A run in the light colours](../assets/screenshots/tui_running_light.png)

## How It Works

`auto_deinterlancer_tui.py` starts `modules/tui/launch.py`. The interface never
deinterlaces anything itself: it starts `auto_deinterlancer.py` as a child, so
the result is the same as from the plain console, and it opens without probing
the hardware. The child writes each file's state, the percentage and the time
left to the file `AUTO_VHS_REPORT_FILE` names (`modules/runtime/run_report.py`),
and stops when the interface is gone (`AUTO_VHS_INTERFACE_PARENT`).

| Module | Holds |
| --- | --- |
| `modules/core/path_drop.py` | The paths in what a terminal types for a drop |
| `modules/core/os_accent.py` | The accent and the light or dark preference |
| `modules/core/config_edit.py`, `settings_rules.py` | One setting judged and changed in place in `config.yaml` |
| `modules/core/interface_parent.py` | The child's watch on the interface |
| `modules/runtime/run_status.py` | The steps of a run and the time left |
| `modules/tui/gate.py` | Whether the interface can run here |
| `modules/tui/shell.py`, `running.py`, `app.py` | The screen, a run, the input |
| `modules/tui/settings.py` | The settings screen |
| `modules/tui/run_card.py`, `log_card.py` | The cards of a run and its log |
| `modules/tui/runner.py` | The child process |
| `modules/tui/drop_field.py` | A drop typed as key presses |

`modules/tui` must not import `modules.core.config` or `modules.core.utils`:
loading them probes the hardware and starts a new debug log.
