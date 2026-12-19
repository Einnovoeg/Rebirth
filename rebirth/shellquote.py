"""Quoting helpers for command strings Rebirth hands to a shell.

Most plan steps run a short command string through the system shell: cmd.exe on
Windows, sh on macOS and Linux. A file path, device serial or name that came
from a device or a download must be quoted before it enters that string.
Otherwise characters such as ``&``, ``;``, ``|``, ``$``, backticks or quotes
could start a second command.

`quote` targets the PC shell. `device_name` returns a plain base name that is
safe both on the PC shell and on the device shell that ``adb shell`` reads.
"""

from __future__ import annotations

import os
import re
import shlex

_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._+(),-]")


def quote(value: object) -> str:
    """Return `value` as one shell word for the shell Rebirth runs commands in."""
    text = str(value)
    if os.name == "nt":
        if any(char in text for char in ('"', "\r", "\n", "\x00")):
            raise ValueError("unsafe character in shell argument: %r" % text)
        return '"%s"' % text
    return shlex.quote(text)


def device_name(value: object, fallback: str = "rebirth-file") -> str:
    """Return a base name that is safe in a shell and on the device.

    Normal names such as ``lineage-24.0-onyx.zip`` are unchanged. Characters
    that have meaning to cmd.exe, sh or the device shell become ``_``. The
    result has no folder part and never starts with a dash or a dot.
    """
    text = str(value).replace("\\", "/").rstrip("/")
    base = os.path.basename(text)
    cleaned = _UNSAFE_NAME.sub("_", base).lstrip("-").strip(".")
    if not cleaned:
        return fallback
    if len(cleaned) > 140:
        stem, ext = os.path.splitext(cleaned)
        cleaned = stem[: max(1, 140 - len(ext))] + ext
    return cleaned
