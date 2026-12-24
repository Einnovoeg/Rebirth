"""Catch TWRP and zip-updater failures that adb reports as success.

`adb shell twrp install`, `adb shell twrp backup`, `adb shell twrp restore`
and `adb sideload` often exit with code 0 even when TWRP or the zip's updater
printed an error. Rebirth used to trust only the exit code, so a failed flash
or backup was journaled as completed and skipped on the next run.

This module keeps the output patterns and the command check in one place. The
CLI runner, the desktop session engine and the restore-point code all use it,
so every TWRP step follows the same rule: a TWRP error in the output fails the
step and leaves it pending.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional, Union

# Commands whose output can contain TWRP or zip-updater error lines. The check
# is limited to these so an unrelated tool that prints the word "error" is
# never mistaken for a failed flash.
_TWRP_OPERATION = re.compile(
    r"\btwrp\s+(?:install|sideload|backup|restore|wipe|format|decrypt|fixperms|chmod|mkdir)\b"
    r"|\badb(?:\.exe)?\b[^\n]*\bsideload\b",
    re.I,
)

# Error lines from TWRP, the AOSP updater and Lineage recovery. Each pattern
# names a failure that only a broken install, backup or restore prints.
# Generic lines such as "Failed to mount '/system'" are left out because TWRP
# prints them on healthy runs too. Signature warnings are left out as well:
# the GApps sideload expects them and the user accepts the install.
_FAILURE_PATTERNS = (
    # AOSP updater and TWRP zip install
    re.compile(r"Updater process(?:es)? ended with (?:ERROR|signal)\b", re.I),
    re.compile(r"Error installing zip file\b", re.I),
    re.compile(r"E:Error executing updater binary\b", re.I),
    re.compile(r"E:Error in\b", re.I),
    re.compile(r"script aborted:", re.I),
    re.compile(r"E:Install of .* failed\b", re.I),
    re.compile(r"E:Failed to install\b", re.I),
    re.compile(r"Invalid zip file format\b", re.I),
    re.compile(r"Zip file is corrupt\b", re.I),
    re.compile(r"failed to map file\b", re.I),
    re.compile(r"Unable to locate zip file\b", re.I),
    # Lineage recovery and update_engine sideload
    re.compile(r"Error applying update\b", re.I),
    re.compile(r"Install error\b", re.I),
    # TWRP backup and restore
    re.compile(r"Backup Failed\b", re.I),
    re.compile(r"Error creating backup\b", re.I),
    re.compile(r"createTarFork\(\) process ended with ERROR\b", re.I),
    re.compile(r"extractTarFork\(\) process ended with ERROR\b", re.I),
    re.compile(r"Error during restore\b", re.I),
    re.compile(r"Unable to locate backup\b", re.I),
    re.compile(r"\brestore_error\b", re.I),
)

# Shown under a failed step. It tells the user the step was not saved, so a
# rerun will try it again instead of skipping it.
TWRP_FAILURE_HINT = (
    "adb exited 0 even though TWRP printed an error. Rebirth did not save this "
    "step as completed. Read the error line above, fix the cause, then run this "
    "step again."
)


def command_text(command) -> str:
    """Return one searchable string for a step command (str or arg list)."""
    if isinstance(command, (list, tuple)):
        return " ".join(str(part) for part in command)
    return str(command or "")


def is_twrp_command(command) -> bool:
    """True when the command runs a TWRP operation or an adb sideload."""
    return bool(_TWRP_OPERATION.search(command_text(command)))


def twrp_failure(output: Union[str, Iterable[str], None]) -> Optional[str]:
    """Return the first TWRP or updater error line in `output`, or None."""
    if output is None:
        return None
    if isinstance(output, str):
        text = output
    else:
        text = "\n".join(str(line) for line in output)
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        for pattern in _FAILURE_PATTERNS:
            if pattern.search(line):
                return line[:240]
    return None


def twrp_step_failure(command, output: Union[str, Iterable[str], None]) -> Optional[str]:
    """Message for a failed TWRP step command, or None when it looks fine.

    Only commands that drive TWRP or adb sideload are checked. A command that
    fails normally through its exit code is left to `command_failure`.
    """
    if not is_twrp_command(command):
        return None
    line = twrp_failure(output)
    if line is None:
        return None
    return "TWRP reported an error: %s" % line
