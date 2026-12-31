"""A run seen from the interface: starting it, following it, stopping it, and leaving with its result."""

import re
from pathlib import Path

from modules.core import outputs, settings_rules, telemetry_notice

from . import dialogs, wording
from .file_queue import FAILED, FINISHED, RUNNING, STOPPED, WAITING
from .log_card import LogCard
from .run_card import RunCard
from .runner import Run
from .shell import RESULTS, RUN, Shell

ENDS_WHEN_STOPPED = {WAITING: STOPPED, RUNNING: STOPPED}
ENDS_WHEN_LOST = {WAITING: FAILED, RUNNING: FAILED}
EXIT_OK, EXIT_FAILED, EXIT_NOTHING_RAN = 0, 1, 2
# The ways the app words an error that ends a file; its warnings and FFmpeg's own log lines are none.
ERROR_LINE = re.compile(
    r"(?:\[ERROR\]|CRITICAL ERROR:|^ERROR:?|\[SPACE\](?= Not enough)|^(?=Failed to |Unexpected error|Input not found))\s*(?P<reason>.+)"
)


class RunningShell(Shell):
    """The screen with a run behind it."""

    def __init__(self, close_when_done=False, run_class=Run):
        super().__init__()
        self.close_when_done, self.run_class = close_when_done, run_class
        self.run_child, self.last_report = None, {}
        self.last_error, self.outcome = "", None

    def _retry(self):
        self.queue.move((FAILED, STOPPED), WAITING)
        self.action_start()

    def action_start(self):
        """Deinterlaces the waiting files; the first time, after the diagnostics notice."""
        if self.phase == RUN or not self.queue.having(WAITING):
            return
        if telemetry_notice.due():
            page = dialogs.Page("Before the first run", telemetry_notice.NOTICE, "Continue")
            self.push_screen(page, lambda _read: self._start_after_notice())
            return
        self._start()

    def _start_after_notice(self):
        telemetry_notice.was_read()
        self._start()

    def _files_to_run(self):
        waiting = self.queue.having(WAITING)
        settings = settings_rules.current()
        for entry in waiting:
            entry.output = outputs.output_path(entry.path, self.encoder, settings)
        return [entry.path for entry in waiting]

    def _start(self):
        files = self._files_to_run()
        self.run_child, self.last_report, self.last_error = self.run_class(files), {}, ""
        for path in files:
            self.notes.pop(path, None)
        try:
            self.run_child.start()
        except OSError as exc:
            self._finish_run()
            self.say(f"Could not start the run: {exc}", warn=True)
            return
        self.phase = RUN
        self.query_one(RunCard).begin(self.encoder)
        self.say("")
        self._refresh_all()
        self._show_progress()

    def tick(self):
        """Four times a second: the child's lines, its report, and whether it has ended."""
        if self.phase != RUN:
            return
        code = self.run_child.exit_code()
        self._take_lines(self.run_child.drain())
        self._take_report(self.run_child.report())
        if code is not None:
            self._run_ended(code)

    def _take_lines(self, lines):
        for line in lines:
            self.query_one(LogCard).note(line)
            self.query_one(RunCard).note(line)
            error = ERROR_LINE.search(line.strip())
            if error:
                self.last_error = error["reason"]

    def _note_failures(self):
        """A file that has just failed takes the last error as its reason: the child prints it before it reports."""
        failed = [entry.path for entry in self.queue.having(FAILED) if entry.path not in self.notes]
        for path in failed:
            self.notes[path] = self.last_error

    def _take_report(self, report):
        if not report or report == self.last_report:
            return
        changed = report.get("files") != self.last_report.get("files")
        self.last_report = report
        if changed:
            self.queue.apply(report)
            self._note_failures()
            self._refresh_table()
        self._show_progress()

    def _show_progress(self):
        report = self.last_report
        stopping = self.run_child is not None and self.run_child.stop_asked
        doing = "Stopping..." if stopping else report.get("activity") or "Starting..."
        self.query_one(RunCard).show(report, self._now_text(doing))

    def _now_text(self, doing):
        files = self.last_report.get("files", ())
        running = [Path(item["path"]).name for item in files if item["state"] == RUNNING]
        if not running:
            return doing
        ended = sum(item["state"] in (*FINISHED, FAILED) for item in files)
        return f"{doing}\nFile {min(len(files), ended + 1)} of {len(files)}: {', '.join(running)}"

    def _run_ended(self, code):
        stopped = self.run_child.stop_asked
        self._drop_question()
        self._settle(self.run_child, stopped)
        self._finish_run()
        if self.queue.having(WAITING) and not stopped:
            self._start()
            return
        self.phase = RESULTS
        self.bell()
        self._refresh_all()
        self.say(self.summary(), warn=code != 0 or bool(self.queue.having(FAILED)))
        self._focus_results()
        if self.close_when_done:
            self.exit_with_result()

    def _drop_question(self):
        """Nothing is left to stop: the question still on screen goes unanswered."""
        if isinstance(self.screen, dialogs.Question):
            self.pop_screen()

    def _settle(self, run, stopped):
        """Every file of the run gets its last state: one the child never finished was stopped, or lost with it."""
        ends = ENDS_WHEN_STOPPED if stopped else ENDS_WHEN_LOST
        for entry in filter(None, map(self.queue.entries.get, run.files)):
            entry.state = ends.get(entry.state, entry.state)
        self._note_failures()

    def _finish_run(self):
        if self.run_child is not None:
            self.run_child.close()
            self.run_child = None

    def _focus_results(self):
        self.query_one("#retry" if self.queue.having(FAILED, STOPPED) else "#quit").focus()

    def summary(self):
        """How many files ended how."""
        return wording.summary(self.queue)

    # Leaving

    def action_help_quit(self):
        """Ctrl+C of the base class."""
        self.action_interrupt()

    def action_interrupt(self):
        """Ctrl+C: asks before it stops a run, and stops at once when pressed again; without a run it quits."""
        if self.phase != RUN:
            self.exit_with_result()
        elif len(self.screen_stack) > 1 or self.run_child.stop_asked:
            self._stop_run()
        else:
            self._ask_to_stop(lambda yes: self._stop_run() if yes else None)

    def _ask_to_stop(self, answered):
        text = "The finished files stay. The one in progress goes on from its last finished part when you start it again."
        self.push_screen(dialogs.Question("Stop deinterlacing?", text, "Stop", "Keep going"), answered)

    def _stop_run(self):
        while len(self.screen_stack) > 1:
            self.pop_screen()
        if self.phase == RUN:
            self.run_child.stop()
            self._show_progress()

    async def action_quit(self):
        """Ctrl+Q: asks first while a run is on."""
        if self.phase != RUN:
            self.exit_with_result()
        elif len(self.screen_stack) == 1:
            self._ask_to_stop(lambda yes: self.exit_with_result() if yes else None)

    def exit_with_result(self):
        """Leaves with an exit status that says whether every file is done."""
        if self.phase == RUN:
            self._settle(self.run_child, True)
        self.outcome = self._status()
        self.exit(self.outcome)

    def _status(self):
        if self.queue.having(FAILED, STOPPED):
            return EXIT_FAILED
        return EXIT_OK if self.queue.having(*FINISHED) else EXIT_NOTHING_RAN

    def unfinished(self):
        """The files the plain console has to take over when this interface breaks down."""
        return [entry.path for entry in self.queue.entries.values() if entry.state not in FINISHED]

    def shut_down(self):
        """Leaves no child behind, however the interface ended."""
        self._finish_run()
