"""Run an interactive step in Terminal.app on macOS.

Windows gives a console child its own window with CREATE_NEW_CONSOLE. On macOS
the packaged app has no terminal of its own, so a script that asks questions
(fastbrick.sh, unlock.sh and similar) would run with nowhere to type. This
module writes a temporary ``.command`` file, opens it with Terminal.app and,
when the caller waits, polls a small exit-status file that the script writes
from an EXIT trap.

The script always writes a status, including when the person closes the
Terminal window (a close sends SIGHUP, which runs the EXIT trap). A failure to
open Terminal raises OSError, which the caller turns into a readable Stop.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
import time
from typing import Callable, Optional, Sequence, Union

# A flash or restore step can take a long time, but the app must not wait
# forever if Terminal.app never runs the script or its status file is lost.
DEFAULT_WAIT_SECONDS = 2 * 60 * 60

Command = Union[str, Sequence[str]]


class TerminalWaitError(OSError):
    """Terminal.app did not run the step or did not write its exit status."""


def _shell_command(command: Command) -> str:
    if isinstance(command, str):
        return command
    return " ".join(shlex.quote(str(part)) for part in command)


def build_script(command: Command, cwd: Optional[str], status_path: str, title: str) -> str:
    """Return the shell script Terminal.app will run.

    ``status`` starts at 1 so an early failure or a closed window records a
    non-zero code. The EXIT trap writes it after the child command finishes.
    """
    name = " ".join((title or "Step").split())
    lines = [
        "#!/bin/sh",
        "status=1",
        "finish() { printf '%%s\\n' \"$status\" > %s; }" % shlex.quote(status_path),
        "trap finish EXIT",
        "printf '\\033]0;%%s\\007' %s" % shlex.quote("Rebirth - " + name),
    ]
    if cwd:
        lines.append("cd %s || exit 1" % shlex.quote(str(cwd)))
    lines.append(_shell_command(command))
    lines.append("status=$?")
    lines.append("exit \"$status\"")
    return "\n".join(lines) + "\n"


def open_terminal(
    command: Command,
    cwd: Optional[str] = None,
    wait: bool = True,
    title: str = "Step",
    poll_seconds: float = 0.15,
    timeout: Optional[float] = DEFAULT_WAIT_SECONDS,
    cancel: Optional[Callable[[], bool]] = None,
) -> int:
    """Open ``command`` in a new Terminal.app window.

    With ``wait=True``, poll until the script writes its exit status and
    return that status. With ``wait=False``, return 0 at once and leave the
    window open for the person. A waiting call raises TerminalWaitError when
    ``timeout`` seconds pass without a status, or when ``cancel()`` returns
    True, so a lost or blocked Terminal window cannot hang the app forever.
    """
    directory = tempfile.mkdtemp(prefix="rebirth-terminal-")
    status_path = os.path.join(directory, "status")
    script_path = os.path.join(directory, "step.command")
    script = build_script(command, cwd, status_path, title)
    with open(script_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script)
    os.chmod(script_path, 0o700)

    # The detached path leaves the script for Terminal.app to read after this
    # call returns. Every other path cleans up the temporary folder.
    keep_dir = False
    try:
        try:
            opened = subprocess.run(
                ["open", "-a", "Terminal", script_path],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
        except OSError as error:
            raise OSError("Could not open Terminal.app: %s" % error) from error
        if opened.returncode != 0:
            detail = (opened.stderr or "").strip() or (
                "open exited with code %d" % opened.returncode
            )
            raise OSError(detail)
        if not wait:
            keep_dir = True
            return 0

        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while not os.path.exists(status_path):
            if cancel is not None and cancel():
                raise TerminalWaitError("The Terminal step wait was cancelled.")
            if deadline is not None and time.monotonic() >= deadline:
                raise TerminalWaitError(
                    "Terminal did not write an exit status within %g seconds."
                    % timeout
                )
            time.sleep(poll_seconds)
        with open(status_path, "r", encoding="ascii", errors="replace") as handle:
            raw = handle.read().strip()
        try:
            return int(raw)
        except ValueError:
            return 1
    finally:
        if not keep_dir:
            shutil.rmtree(directory, ignore_errors=True)
