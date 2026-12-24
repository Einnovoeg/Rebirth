"""The step engine.

A method is a list of Steps. Each step is printed in full - what it does, why it
exists, what to do with your hands, the command, what success looks like, and the
risk - and then either executed or held until you press Enter.

Design rules:
  * Nothing is silent. Every write is announced before it happens.
  * Interactive children (fastbrick.bat) inherit the terminal, so they can ask
    their own questions.
  * A step that already completed can be skipped on a rerun; --restart clears it.
  * --dry-run prints the whole plan and touches nothing.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from . import twrp, ui
from .catalog import Device, FirmwareOption
from .keepawake import keep_awake as keep_awake_guard
from .state import DeviceJournal, JournalError, State


class Stop(Exception):
    def __init__(self, message: str, hint: str = "", offer: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint
        # Optional firmware option id the person can switch to from this
        # failure. The CLI asks before switching and the desktop app adds a
        # button for it. Empty means no offer.
        self.offer = offer


@dataclass
class Context:
    device: Device
    option: FirmwareOption
    state: State
    assets: str
    serial: str = ""
    dry_run: bool = False
    assume_yes: bool = False
    # Answer Step.confirm for the person without a dialog. The desktop app's
    # automatic mode sets this. Unlike assume_yes, it does not skip gates,
    # driver installs, firmware prompts or admin questions.
    confirm_steps: bool = False
    restart: bool = False
    extra: Dict[str, str] = field(default_factory=dict)
    cancel: Optional[Callable[[], bool]] = None
    # Where a long prepare step reports progress. The desktop app replaces this
    # with its log queue for the duration of a step; the terminal uses ui.info.
    emit: Callable[[str], None] = ui.info
    journal: DeviceJournal = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.journal = self.state.journal(self.device.codename, self.serial)

    @property
    def workdir(self) -> str:
        path = os.path.join(self.assets, self.device.codename)
        os.makedirs(path, exist_ok=True)
        return path

    def path(self, *parts: str) -> str:
        return os.path.join(self.workdir, *parts)

    def confirm(self, message: str, default: bool = False) -> bool:
        if self.assume_yes or self.confirm_steps:
            return True
        if self.dry_run:
            return True
        return ui.confirm(message, default)

    def hold(self, message: str = "Press Enter to continue") -> None:
        if self.assume_yes or self.dry_run:
            return
        ui.pause(message)


@dataclass
class Step:
    id: str
    title: str
    what: str
    why: str = ""
    do: str = ""
    command: object = None          # str | list | callable(ctx) -> str | list | None
    expect: str = ""
    risk: str = ""
    source: str = ""
    diagram: str = ""
    optional: bool = False
    allow_fail: bool = False
    # The step asks for something done on the device itself (a button held, a
    # cable moved, a menu read). Unattended mode stops here instead of skipping
    # past an action nobody performed.
    manual: bool = False
    console: bool = False          # needs a real console window (interactive child)
    # Console step whose script ends in an interactive shell and waits there
    # (GhostLock's root.bat stops at `trona:/ #` and then at `pause`). The
    # window opens and stays open for the person; the app returns at once
    # instead of waiting for the window to close. The step after it checks the
    # result over adb.
    detached: bool = False
    # IDs of detached launcher steps this check step proves complete. A
    # detached step only opens a console; it is not done until this gate passes.
    confirms: Tuple[str, ...] = ()
    destructive: bool = False      # writes flash/partitions; keep the PC awake
    gate: Optional[Callable[[Context], Optional[str]]] = None
    prepare: Optional[Callable[[Context], None]] = None
    already: Optional[Callable[[Context], Optional[str]]] = None  # outcome on the device -> note
    # Called when the command exits nonzero, with the captured output. Return a
    # Stop with a specific explanation (and an optional target offer), or None
    # for the generic error. A diagnosis must be read-only.
    diagnose: Optional[Callable[[Context, List[str]], Optional[Stop]]] = None
    confirm: str = ""
    note: str = ""

    def render_command(self, ctx: Context):
        command = self.command
        if callable(command):
            command = command(ctx)
        return command

    @property
    def needs_keep_awake(self) -> bool:
        """Console steps can wait on a human; flash steps must not be cut off."""
        return self.console or self.destructive


def pretty_command(command) -> str:
    """One canonical rendering for both the terminal and the desktop log."""
    if isinstance(command, str):
        return command
    return subprocess.list2cmdline([str(part) for part in command])


def console_command_line(command):
    """Build the arguments for a console child that must stay visible.

    On Windows, ``Popen(shell=True)`` sets STARTF_USESHOWWINDOW and SW_HIDE in
    STARTUPINFO. Together with CREATE_NEW_CONSOLE that creates the new console
    window hidden: the step looks like it never opened, while the script waits
    at a prompt nobody can see (unlock.bat on trona did exactly that). Running
    cmd.exe directly without shell=True avoids the SW_HIDE flag. The command
    line stays a string so list2cmdline does not escape the quotes cmd.exe
    needs for paths.
    """
    if os.name != "nt" or not isinstance(command, str):
        return command
    comspec = os.environ.get("COMSPEC") or "cmd.exe"
    return '"%s" /d /s /c "%s"' % (comspec, command)


def _spawn_detached(command, cwd: Optional[str] = None) -> int:
    """Start a console child in its own window and return without waiting.

    A detached step (GhostLock on trona) opens a console the person works in:
    its script drops into an interactive root shell and ends with `pause`.
    Waiting for that window would freeze the app until the shell is left and a
    key is pressed, so the window runs on its own and the next step checks the
    result over adb.
    """
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    try:
        if os.name == "nt":
            subprocess.Popen(
                console_command_line(command), cwd=cwd, creationflags=flags
            )
        elif sys.platform == "darwin":
            from . import macterminal

            macterminal.open_terminal(command, cwd=cwd, wait=False)
        elif isinstance(command, str):
            subprocess.Popen(
                command, cwd=cwd, shell=True, start_new_session=True
            )
        else:
            subprocess.Popen(command, cwd=cwd, start_new_session=True)
    except OSError as error:
        raise Stop(
            "Could not start the step: %s" % error,
            "Install the tool it needs, then try this step again.",
        )
    ui.ok(
        "A console window opened for this step and keeps running on its own. "
        "Follow it there; the app does not wait for it to close."
    )
    return 0


def _execute(
    command,
    cwd: Optional[str] = None,
    keep_awake: bool = False,
    detached: bool = False,
    capture: bool = False,
    output: Optional[List[str]] = None,
) -> int:
    """Run one command and return its exit code.

    Console steps keep this terminal so a person can type into them. Other
    steps are captured and echoed line by line, which lets the caller check
    TWRP output for an updater error even when adb exits 0. When `output` is
    given, every captured line is also appended to it.
    """
    ui.info("$ " + pretty_command(command))
    if detached:
        return _spawn_detached(command, cwd)
    with keep_awake_guard(keep_awake, ui.warning):
        child = None
        try:
            if not capture:
                if isinstance(command, str):
                    completed = subprocess.run(command, cwd=cwd, shell=True)
                else:
                    completed = subprocess.run(command, cwd=cwd)
                return completed.returncode
            child = subprocess.Popen(
                command,
                cwd=cwd,
                shell=isinstance(command, str),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            if child.stdout is not None:
                for raw in child.stdout:
                    line = raw.rstrip("\r\n")
                    if not line:
                        continue
                    ui.echo(line)
                    if output is not None:
                        output.append(line)
            return child.wait()
        except FileNotFoundError:
            raise Stop(
                "Command not found: %s" % pretty_command(command),
                "Install it and run again, or use `rebirth doctor` to see what is missing.",
            )
        except KeyboardInterrupt:
            if child is not None:
                try:
                    child.kill()
                except OSError:
                    pass
            raise Stop(
                "Stopped by you.",
                "Nothing after this point ran. Re-run to resume; if the device was "
                "mid-write, reconnect it and run again.",
            )


def already_done(ctx: Context, step: Step) -> Optional[str]:
    """A note when the device already shows this step's outcome, or None.

    Probes are read-only. An unknown answer is a 'no', so the step runs normally
    and reports whatever is really wrong instead of being skipped on a guess.
    """
    if ctx.dry_run or step.already is None:
        return None
    try:
        return step.already(ctx)
    except Exception:  # noqa: BLE001 - a probe must never break the plan
        return None


GATE_HINT = "Fix that, then try this step again."
COMMAND_HINT = (
    "Read the last lines of the output. Nothing later in the plan ran. "
    "Fix the cause and try again: completed steps stay completed."
)


def prepare_step(ctx: Context, step: Step):
    """Gate, prepare and confirm a step, then return its command (or None)."""
    if step.gate is not None:
        problem = step.gate(ctx)
        if problem:
            raise Stop(problem, GATE_HINT)
    if step.prepare is not None:
        step.prepare(ctx)
    if step.confirm and not ctx.confirm(step.confirm):
        raise Stop(
            "You chose not to continue.",
            "Nothing was written. Try the step again when you are ready.",
        )
    if step.command is None:
        return None
    return step.render_command(ctx)


def command_failure(step: Step, code: int) -> Optional[str]:
    """Raise for a failed command, or return the tolerated-failure message."""
    if code == 0:
        return None
    message = "Command exited with code %d." % code
    if step.allow_fail:
        return message + " Continuing; the next step checks the result."
    raise Stop(message, COMMAND_HINT)


class Runner:
    def __init__(self, ctx: Context, steps: List[Step]):
        self.ctx = ctx
        self.steps = steps

    # ------------------------------------------------------------------ helpers
    def _done(self, step: Step) -> bool:
        if self.ctx.dry_run or self.ctx.restart:
            return False
        return step.id in self.ctx.journal.done(self.ctx.option.id)

    def _mark(self, step: Step) -> None:
        """Journal one completed step and any detached steps it confirms."""
        if self.ctx.dry_run:
            return
        try:
            for step_id in (step.id,) + step.confirms:
                self.ctx.journal.mark(self.ctx.option.id, step_id)
        except JournalError as error:
            raise Stop(error.message, error.hint)
        warning = self.ctx.state.take_warning()
        if warning:
            ui.warning(warning)

    # ------------------------------------------------------------------ run
    def run(self) -> None:
        ctx = self.ctx
        ui.section("%s  -  %s" % (ctx.device.name, ctx.option.name))
        ui.kv("Device", "%s  (%s)" % (ctx.device.name, ctx.device.codename))
        if ctx.journal.identified:
            ui.kv("Journal", "serial %s (this device only)" % ctx.journal.serial)
        elif not ctx.dry_run:
            ui.warning(
                "No device serial is readable, so progress is kept for this run "
                "only. Another identical device cannot inherit it; reconnect this "
                "one and the steps will be confirmed again."
            )
        ui.kv("Target", ctx.option.name)
        ui.kv("Way in", ctx.device.transport)
        ui.kv("Unlock", ctx.device.unlock)
        if ctx.option.risk:
            ui.blank()
            ui.warning(ctx.option.risk)
        if ctx.dry_run:
            ui.blank()
            ui.warning("DRY RUN - commands are printed, nothing is executed.")

        pending = [step for step in self.steps if not (step.optional and self._done(step))]
        total = len(pending)
        index = 0

        for step in self.steps:
            if step.optional and self._done(step):
                continue
            index += 1
            if self._done(step):
                ui.blank()
                ui.info("Skipping step %d: %s (already completed; --restart to redo)" % (index, step.title))
                continue
            self._run_step(step, index, total)

        ui.blank()
        ui.rule("=")
        if ctx.dry_run:
            ui.title("Dry run complete - %d steps shown, nothing was changed." % total)
        else:
            ui.ok("Target reached: %s" % ctx.option.name)
            ui.para("Log: %s" % os.path.join(ctx.assets, "logs", ctx.device.codename + ".log"))
        ui.rule("=")

    def _run_step(self, step: Step, index: int, total: int) -> None:
        ctx = self.ctx
        note = already_done(ctx, step)
        if note:
            ui.blank()
            ui.ok("Skipping step %d: %s (already done: %s)" % (index, step.title, note))
            self._mark(step)
            return
        ui.step_header(index, total, step.title)
        ui.field("What", step.what)
        ui.field("Why", step.why)
        ui.field("Do", step.do)
        if step.diagram:
            ui.blank()
            ui.preformatted(step.diagram, indent=4)
        ui.field("Expect", step.expect, tone="expect")
        ui.field("Risk", step.risk, tone="risk")
        if step.note:
            ui.field("Note", step.note)
        ui.field("Src", step.source)

        if ctx.dry_run:
            try:
                command = step.render_command(ctx) if step.command else None
            except Stop as error:
                ui.blank()
                ui.info("(command is resolved at run time: %s)" % error.message)
                return
            if command:
                ui.blank()
                ui.info("$ " + pretty_command(command))
            return

        command = prepare_step(ctx, step)
        if command is None:
            ctx.hold("when this is done" if step.do else "when you have read this")
            self._mark(step)
            return

        ui.blank()
        if ctx.assume_yes:
            ui.info("Running unattended: " + pretty_command(command))
        captured: List[str] = []
        code = _execute(
            command,
            cwd=ctx.workdir,
            keep_awake=step.needs_keep_awake,
            detached=step.detached,
            capture=not step.console,
            output=captured,
        )
        if code != 0 and step.diagnose is not None:
            # A known failure gets its own explanation before the generic
            # "command exited" error. A broken diagnosis must never hide the
            # real failure, so any error here falls back to the generic path.
            try:
                known = step.diagnose(ctx, captured)
            except Exception:  # noqa: BLE001 - keep the real failure visible
                known = None
            if known is not None:
                raise known
        warning = command_failure(step, code)
        if warning:
            ui.warning(warning)
        if not step.detached:
            # TWRP and adb sideload often exit 0 after printing an updater
            # error. Fail here so the step is never journaled as completed.
            problem = twrp.twrp_step_failure(command, captured)
            if problem:
                raise Stop(problem, twrp.TWRP_FAILURE_HINT)
        if step.detached:
            # The console keeps running on its own. Do not journal this step as
            # done here: the next step's gate proves whether it worked. That
            # keeps a failed exploit retryable on the next run instead of
            # silently skipping the step forever.
            ui.info(
                "Console opened. Finish the exploit there; this step stays open "
                "until the next step confirms it."
            )
            if not ctx.assume_yes:
                ui.blank()
                ui.pause("when the console shows the expected prompt")
            return
        self._mark(step)
        if not ctx.assume_yes:
            ui.blank()
            ui.pause("Press Enter when you have read the result")


def run_steps(ctx: Context, steps: List[Step]) -> None:
    Runner(ctx, steps).run()
