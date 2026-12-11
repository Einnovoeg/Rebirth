"""Name and bring forward the console a console step opens.

``CREATE_NEW_CONSOLE`` gives a GUI app's child a console, but Windows does not
activate that console: it can open behind the wizard and look like the app has
frozen. There is no supported "activate the console belonging to this child"
call, so this module briefly attaches to the child's console to get its window,
names it, and asks Windows to bring it forward.

Classic conhost returns a ``ConsoleWindowClass`` window, whose root-owner is
itself. Windows Terminal (ConPTY) returns a ``PseudoConsoleWindow`` owned by
the terminal's top-level ``CASCADIA_HOSTING_WINDOW_CLASS`` window, so
``GA_ROOTOWNER`` resolves both cases to the window the user sees.

Everything here is best-effort. A failure to name or focus must never fail the
step; the title still gives the user something specific to look for.
"""

from __future__ import annotations

import os
import time
from typing import Optional

IS_WINDOWS = os.name == "nt"
TITLE_PREFIX = "Rebirth - "
TITLE_LIMIT = 80

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32")
    _user32 = ctypes.WinDLL("user32")

    _kernel32.AttachConsole.argtypes = [wintypes.DWORD]
    _kernel32.AttachConsole.restype = wintypes.BOOL
    _kernel32.FreeConsole.argtypes = []
    _kernel32.FreeConsole.restype = wintypes.BOOL
    _kernel32.GetConsoleWindow.argtypes = []
    _kernel32.GetConsoleWindow.restype = wintypes.HWND

    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    _user32.SetWindowTextW.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL

    _SW_RESTORE = 9
    _GA_ROOTOWNER = 3


def console_title(title: str) -> str:
    """A short, one-line name for the console window."""
    clean = " ".join((title or "Step").split())
    if len(clean) > TITLE_LIMIT:
        clean = clean[: TITLE_LIMIT - 3].rstrip() + "..."
    return TITLE_PREFIX + clean


def _console_window(pid: int) -> Optional[int]:
    """The window handle of the console belonging to ``pid``, if it has one."""
    if not IS_WINDOWS or not pid:
        return None
    if not _kernel32.AttachConsole(pid):
        return None
    try:
        handle = _kernel32.GetConsoleWindow()
    finally:
        _kernel32.FreeConsole()
    return int(handle) if handle else None


def focus_console(pid: int, title: str, timeout: float = 2.0) -> bool:
    """Name the child's console and try to bring it in front of the app.

    Returns True when the visible window was named. The foreground switch is
    best-effort: Windows can refuse it, but the title still makes the window
    findable.
    """
    if not IS_WINDOWS:
        return False
    deadline = time.monotonic() + max(0.0, timeout)
    handle = _console_window(pid)
    while not handle and time.monotonic() < deadline:
        time.sleep(0.05)
        handle = _console_window(pid)
    if not handle:
        return False

    try:
        root = _user32.GetAncestor(handle, _GA_ROOTOWNER)
        target = int(root) if root else handle
        name = console_title(title)
        named = bool(_user32.SetWindowTextW(target, name))
        if target != handle:
            # conhost's handle is the visible window; Windows Terminal's handle
            # is the pseudo console, so name both the terminal and the tab.
            named = bool(_user32.SetWindowTextW(handle, name)) or named
        if _user32.IsIconic(target):
            _user32.ShowWindow(target, _SW_RESTORE)
        _user32.SetForegroundWindow(target)
    except Exception:
        # Naming/focusing is a convenience; never turn it into a failed step.
        return False
    return named
