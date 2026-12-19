"""Keep the PC awake while a console or flash step is running.

On Windows, ``SetThreadExecutionState`` is thread-affine: it has to be called
on the thread that runs the child and stays alive for the whole command. That
is why both command paths own one of these guards rather than a background
daemon. On macOS, ``caffeinate`` runs for the same lifetime.

The request is released in ``finally``, including on errors and Ctrl-C, and
Windows drops it automatically if the process exits. It does not stop the
critical-battery hibernate, so a laptop on battery gets a warning before the
command starts.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable, Optional

IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

KEEP_AWAKE_FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
RELEASE_FLAGS = ES_CONTINUOUS

AC_OFFLINE = 0
AC_ONLINE = 1
AC_UNKNOWN = 255
BATTERY_FLAG_LOW = 0x02
BATTERY_FLAG_CRITICAL = 0x04
BATTERY_FLAG_NO_BATTERY = 0x80
BATTERY_PERCENT_UNKNOWN = 255


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


@dataclass(frozen=True)
class PowerStatus:
    ac_online: Optional[bool]
    battery_flag: int = 0
    percent: Optional[int] = None


def battery_warning(status: Optional[PowerStatus]) -> Optional[str]:
    """A warning to show before a flash, or None when the PC is on AC."""
    if status is None or status.battery_flag == BATTERY_FLAG_NO_BATTERY:
        return None
    percent = "" if status.percent is None else " (%d%%)" % status.percent
    if status.battery_flag & BATTERY_FLAG_CRITICAL:
        return (
            "This PC's battery is critical%s. Plug in the power adapter before "
            "flashing: Windows hibernates at critical battery even while Rebirth "
            "is keeping it awake." % percent
        )
    if status.battery_flag & BATTERY_FLAG_LOW:
        return (
            "This PC's battery is low%s. Plug in the power adapter before "
            "flashing: the keep-awake guard cannot stop a flat battery from "
            "cutting power." % percent
        )
    if status.ac_online is False:
        return (
            "This PC is running on battery%s. Plug in the power adapter before "
            "flashing: the keep-awake guard cannot stop a flat battery from "
            "cutting power." % percent
        )
    return None


def _read_power_status() -> Optional[PowerStatus]:
    if not IS_WINDOWS:
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        status = _SystemPowerStatus()
        get_status = kernel32.GetSystemPowerStatus
        get_status.argtypes = [ctypes.POINTER(_SystemPowerStatus)]
        get_status.restype = ctypes.c_bool
        if not get_status(ctypes.byref(status)):
            return None
    except Exception:  # noqa: BLE001 - a status probe must never stop a flash
        return None

    ac_online = None if status.ACLineStatus == AC_UNKNOWN else status.ACLineStatus == AC_ONLINE
    percent = None if status.BatteryLifePercent == BATTERY_PERCENT_UNKNOWN else int(status.BatteryLifePercent)
    return PowerStatus(
        ac_online=ac_online,
        battery_flag=int(status.BatteryFlag),
        percent=percent,
    )


def _set_execution_state(flags: int) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        set_state = ctypes.windll.kernel32.SetThreadExecutionState
        set_state.argtypes = [ctypes.c_uint]
        set_state.restype = ctypes.c_uint
        return bool(set_state(flags))
    except Exception:  # noqa: BLE001 - a missing API must not stop a flash
        return False


class KeepAwake:
    """A context manager that holds and always releases Windows' sleep block."""

    def __init__(
        self,
        active: bool = False,
        warn: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.active = active
        self.warn = warn
        self.acquired = False
        self._proc = None

    def _say(self, message: str) -> None:
        if self.warn is None:
            return
        try:
            self.warn(message)
        except Exception:  # noqa: BLE001 - a log sink must never stop a flash
            pass

    def __enter__(self):
        if not self.active:
            return self
        if IS_WINDOWS:
            warning = battery_warning(_read_power_status())
            if warning:
                self._say(warning)
            self.acquired = _set_execution_state(KEEP_AWAKE_FLAGS)
            if not self.acquired:
                self._say(
                    "Could not ask Windows to stay awake. Set sleep to Never for "
                    "this run; the flash may be interrupted if the PC sleeps."
                )
            return self
        if IS_MACOS:
            # caffeinate with -d display, -i idle, -m disk, -s system and -u
            # user-active stays alive until this process terminates it.
            try:
                self._proc = subprocess.Popen(
                    ["caffeinate", "-dimsu"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self.acquired = True
            except OSError:
                self._say(
                    "Could not start caffeinate. Set sleep to Never in System "
                    "Settings for this run; a sleep can interrupt the flash."
                )
            return self
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.release()
        return False

    def release(self) -> None:
        if self._proc is not None:
            proc = self._proc
            self._proc = None
            self.acquired = False
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            return
        if not self.acquired:
            return
        self.acquired = False
        _set_execution_state(RELEASE_FLAGS)


def keep_awake(
    active: bool = False,
    warn: Optional[Callable[[str], None]] = None,
) -> KeepAwake:
    """A real sleep block on Windows and macOS; a no-op on other hosts."""
    return KeepAwake(active=active, warn=warn)
