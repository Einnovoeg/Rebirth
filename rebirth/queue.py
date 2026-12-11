"""An ordered batch of device setup plans.

A queue is built before any device work starts. Each entry names one model and
one target; the physical device and its USB serial are assigned when that entry
reaches the cable-swap prompt. The serial is what keeps completion journals and
debloat transactions tied to one piece of hardware.

This module is UI-free so the terminal and the desktop wizard can share the same
status and summary rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .catalog import Device, FirmwareOption
from .state import clean_serial

PENDING = "pending"
RUNNING = "running"
PASSED = "passed"
FAILED = "failed"
SKIPPED = "skipped"

STATUSES = (PENDING, RUNNING, PASSED, FAILED, SKIPPED)


@dataclass
class QueueEntry:
    """One model plus target, before or after a cable swap."""

    device: Device
    option: FirmwareOption
    serial: str = ""
    status: str = PENDING
    message: str = ""

    @property
    def label(self) -> str:
        return "%s - %s" % (self.device.name, self.option.name)

    @property
    def journal_label(self) -> str:
        trusted = clean_serial(self.serial)
        if trusted:
            return "serial %s" % trusted
        if self.serial:
            return "serial %s (run only)" % self.serial
        return "this run only"


@dataclass
class DeviceQueue:
    """The plans in the order the user will be asked to connect them."""

    entries: List[QueueEntry] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.entries)

    def __bool__(self) -> bool:
        return bool(self.entries)

    def __iter__(self):
        return iter(self.entries)

    def add(self, device: Device, option: FirmwareOption) -> QueueEntry:
        entry = QueueEntry(device=device, option=option)
        self.entries.append(entry)
        return entry

    def clear(self) -> None:
        self.entries[:] = []

    def mark(
        self,
        index: int,
        status: str,
        message: str = "",
        serial: Optional[str] = None,
    ) -> QueueEntry:
        if status not in STATUSES:
            raise ValueError("unknown queue status %r" % status)
        entry = self.entries[index]
        entry.status = status
        entry.message = message
        if serial is not None:
            entry.serial = serial
        return entry

    def used_serials(self, exclude: Optional[int] = None) -> Dict[str, int]:
        """Return trusted serial -> entry index, ignoring blanks and placeholders."""
        used: Dict[str, int] = {}
        for index, entry in enumerate(self.entries):
            if index == exclude:
                continue
            serial = clean_serial(entry.serial)
            if serial:
                used.setdefault(serial, index)
        return used

    def serial_owner(self, serial: str, exclude: Optional[int] = None) -> Optional[int]:
        """Which other entry already owns this trusted serial, if any."""
        wanted = clean_serial(serial)
        if not wanted:
            return None
        return self.used_serials(exclude).get(wanted)

    def counts(self) -> Dict[str, int]:
        counts = {status: 0 for status in STATUSES}
        for entry in self.entries:
            counts[entry.status] = counts.get(entry.status, 0) + 1
        return counts

    @property
    def passed(self) -> int:
        return self.counts()[PASSED]

    @property
    def failed(self) -> int:
        return self.counts()[FAILED]

    @property
    def unfinished(self) -> int:
        return sum(1 for entry in self.entries if entry.status in (PENDING, RUNNING))

    @property
    def complete(self) -> bool:
        return all(entry.status in (PASSED, FAILED, SKIPPED) for entry in self.entries)

    def summary_rows(self) -> List[List[str]]:
        """Rows for the final PASS/FAIL table."""
        rows: List[List[str]] = []
        labels = {
            PENDING: "NOT RUN",
            RUNNING: "STOPPED",
            PASSED: "PASS",
            FAILED: "FAIL",
            SKIPPED: "SKIPPED",
        }
        for index, entry in enumerate(self.entries, 1):
            rows.append(
                [
                    str(index),
                    entry.device.name,
                    entry.option.name,
                    entry.journal_label,
                    labels.get(entry.status, entry.status.upper()),
                ]
            )
        return rows
