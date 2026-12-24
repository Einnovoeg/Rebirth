"""Terminal output for Rebirth.

ASCII-only layout so Windows consoles, PowerShell, cmd and Git Bash all render the
same thing. Colour is optional and can be disabled with --no-color or NO_COLOR.
"""

from __future__ import annotations

import datetime
import os
import shutil
import sys
import textwrap
from typing import Iterable, List, Optional, Sequence


class Quit(Exception):
    """The user asked to stop."""


# --------------------------------------------------------------------------- colour

def _ansi_supported() -> bool:
    if os.environ.get("NO_COLOR") or os.environ.get("REBIRTH_NO_COLOR"):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    # pythonw.exe (the desktop app) has no stdout at all.
    if sys.stdout is None or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return False
            # ENABLE_VIRTUAL_TERMINAL_PROCESSING
            return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
        except Exception:
            return False
    return True


_COLOR = _ansi_supported()

_CODES = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "grey": "\033[90m",
}


def set_color(enabled: bool) -> None:
    global _COLOR
    _COLOR = enabled


def color_enabled() -> bool:
    return _COLOR


def paint(text: str, *styles: str) -> str:
    if not _COLOR or not styles:
        return text
    prefix = "".join(_CODES[s] for s in styles if s in _CODES)
    return "%s%s%s" % (prefix, text, _CODES["reset"])


# --------------------------------------------------------------------------- logging

_log_handle = None
_sink = None
_ask_hook = None
_confirm_hook = None


def set_output(sink=None) -> None:
    """Send every line to `sink(text)` instead of stdout. None restores stdout."""
    global _sink
    _sink = sink


def set_prompts(ask=None, confirm=None) -> None:
    """Replace the two blocking prompts. Used by the desktop app's dialogs."""
    global _ask_hook, _confirm_hook
    _ask_hook = ask
    _confirm_hook = confirm


def open_log(path: str) -> None:
    global _log_handle
    close_log()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _log_handle = open(path, "a", encoding="utf-8")
        _log_handle.write("\n=== Rebirth session %s ===\n" % datetime.datetime.now().isoformat(timespec="seconds"))
        _log_handle.flush()
    except OSError:
        _log_handle = None


def close_log() -> None:
    global _log_handle
    if _log_handle is not None:
        try:
            _log_handle.close()
        except OSError:
            pass
        _log_handle = None


def _emit(text: str = "") -> None:
    if _sink is not None:
        # The desktop app routes every line into its output pane.
        try:
            _sink(text)
        except Exception:
            pass
    elif sys.stdout is not None:
        try:
            print(text)
        except UnicodeEncodeError:
            encoding = getattr(sys.stdout, "encoding", None) or "ascii"
            print(text.encode(encoding, "replace").decode(encoding, "replace"))
    if _log_handle is not None:
        import re

        plain = re.sub(r"\033\[[0-9;]*m", "", text)
        try:
            _log_handle.write(plain + "\n")
            _log_handle.flush()
        except OSError:
            pass


# --------------------------------------------------------------------------- layout

def width() -> int:
    try:
        cols = shutil.get_terminal_size((88, 24)).columns
    except Exception:
        cols = 88
    return max(64, min(cols, 100))


def rule(char: str = "-") -> None:
    _emit(paint(char * width(), "grey"))


def blank() -> None:
    _emit("")


def title(text: str) -> None:
    blank()
    _emit(paint(text, "bold", "cyan"))


def section(text: str) -> None:
    blank()
    rule("=")
    _emit(paint(text.upper(), "bold"))
    rule("=")


def banner() -> None:
    w = width()
    inner = w - 4
    lines = [
        "",
        "  " + paint("+" + "-" * inner + "+", "cyan"),
        "  " + paint("|", "cyan") + paint(" REBIRTH ".ljust(inner), "bold", "cyan") + paint("|", "cyan"),
        "  "
        + paint("|", "cyan")
        + " Amazon device unlock toolkit".ljust(inner)
        + paint("|", "cyan"),
        "  "
        + paint("|", "cyan")
        + " Echo  |  Echo Dot  |  Echo Show  |  Kindle  |  Fire tablet  |  Fire TV".ljust(inner)
        + paint("|", "cyan"),
        "  " + paint("+" + "-" * inner + "+", "cyan"),
        "",
    ]
    for line in lines:
        _emit(line)


def para(text: str, indent: int = 2) -> None:
    pad = " " * indent
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            _emit("")
            continue
        wrapped = textwrap.wrap(
            paragraph,
            width=width() - indent,
            initial_indent=pad,
            subsequent_indent=pad,
            break_long_words=False,
            break_on_hyphens=False,
        )
        for line in wrapped:
            _emit(line)


def bullet(text: str, indent: int = 4, marker: str = "-") -> None:
    pad = " " * indent
    wrapped = textwrap.wrap(
        text,
        width=width() - indent - 2,
        initial_indent=pad + marker + " ",
        subsequent_indent=pad + "  ",
        break_long_words=False,
        break_on_hyphens=False,
    )
    for line in wrapped:
        _emit(line)


def numbered(items: Sequence[str], indent: int = 4) -> None:
    for index, item in enumerate(items, 1):
        bullet(item, indent=indent, marker="%d." % index)


def kv(label: str, value: str, indent: int = 2, label_width: int = 14) -> None:
    pad = " " * indent
    label_text = paint(label.ljust(label_width), "grey")
    wrapped = textwrap.wrap(
        value,
        width=max(20, width() - indent - label_width),
        break_long_words=False,
        break_on_hyphens=False,
    ) or [""]
    _emit(pad + label_text + wrapped[0])
    for line in wrapped[1:]:
        _emit(pad + " " * label_width + line)


def ok(text: str) -> None:
    _emit("  " + paint("[ok]  ", "green") + text)


def info(text: str) -> None:
    _emit("  " + paint("[..]  ", "blue") + text)


def warning(text: str) -> None:
    _emit("  " + paint("[!]   ", "yellow") + paint(text, "yellow"))


def echo(text: str = "") -> None:
    """Print one line from a child command, as is, with no prefix."""
    _emit(text)


def danger(text: str) -> None:
    _emit("  " + paint("[RISK]", "red", "bold") + " " + paint(text, "red"))


def step_header(index: int, total: int, name: str) -> None:
    blank()
    rule("-")
    _emit(
        " "
        + paint("STEP %d/%d" % (index, total), "bold", "cyan")
        + "  "
        + paint(name, "bold")
    )
    rule("-")


def field(name: str, text: str, tone: str = "") -> None:
    """One step field: WHAT / WHY / DO / EXPECT / RISK / SRC."""
    if not text:
        return
    pad = "  "
    label = name.upper().ljust(7)
    styles = ("grey",)
    if tone == "risk":
        styles = ("red",)
    elif tone == "expect":
        styles = ("green",)
    wrapped = textwrap.wrap(
        text,
        width=max(20, width() - 10),
        break_long_words=False,
        break_on_hyphens=False,
    ) or [""]
    _emit(pad + paint(label, *styles) + wrapped[0])
    for line in wrapped[1:]:
        _emit(pad + " " * 7 + line)


def preformatted(text: str, indent: int = 6) -> None:
    pad = " " * indent
    for line in text.split("\n"):
        _emit(pad + paint(line, "dim"))


def _cell(value: str, limit: int = 44) -> str:
    value = str(value)
    if len(value) <= limit:
        return value
    return value[: limit - 3].rstrip() + "..."


def table(headers: Sequence[str], rows: Iterable[Sequence[str]], indent: int = 2) -> None:
    rows = [[_cell(cell) for cell in row] for row in rows]
    if not rows:
        return
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    pad = " " * indent
    header = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    _emit(pad + paint(header, "bold"))
    _emit(pad + paint("  ".join("-" * w for w in widths), "grey"))
    for row in rows:
        _emit(pad + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


# --------------------------------------------------------------------------- input

def _read(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise Quit()
    except KeyboardInterrupt:
        _emit("")
        raise Quit()


def ask(prompt: str, default: Optional[str] = None) -> str:
    if _ask_hook is not None:
        return _ask_hook(prompt, default)
    suffix = " [%s]" % default if default else ""
    answer = _read("  %s%s: " % (prompt, suffix)).strip()
    if not answer and default is not None:
        return default
    return answer


def confirm(prompt: str, default: bool = False) -> bool:
    if _confirm_hook is not None:
        return bool(_confirm_hook(prompt, default))
    hint = "Y/n" if default else "y/N"
    answer = _read("  %s [%s] " % (prompt, hint)).strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def choose(items: Sequence[str], prompt: str = "Select", allow_back: bool = False) -> Optional[int]:
    """Numbered picker. Returns a zero-based index, or None for back/quit."""
    for index, item in enumerate(items, 1):
        _emit("   %s %s" % (paint("%d)" % index, "bold"), item))
    hint = "  0) back" if allow_back else ""
    if hint:
        _emit(hint)
    while True:
        answer = _read("  %s: " % prompt).strip().lower()
        if answer in ("q", "quit", "exit"):
            raise Quit()
        if answer in ("0", "b", "back") and allow_back:
            return None
        if answer.isdigit():
            number = int(answer)
            if 1 <= number <= len(items):
                return number - 1
        _emit("  " + paint("Pick 1-%d." % len(items), "yellow"))


def pause(message: str = "Press Enter to continue", allow_skip: bool = False) -> str:
    suffix = ", 's' to skip" if allow_skip else ""
    answer = _read("  " + paint("[Enter] %s%s [q to quit] " % (message, suffix), "dim")).strip().lower()
    if answer == "q":
        raise Quit()
    if answer == "s":
        return "skip"
    return "ok"


def wait_for_enter(message: str) -> None:
    answer = _read("  " + paint("[Enter] %s  (q to quit) " % message, "dim")).strip().lower()
    if answer == "q":
        raise Quit()
