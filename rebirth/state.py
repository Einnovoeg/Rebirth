"""Resume journal keyed to one physical device.

Completed steps are stored under the device's codename and USB serial. Two
identical Echoes therefore have separate journals even though they expose the same
product name. If no trustworthy serial is available, the run gets an in-memory
journal only: it can advance through this session, but nothing is written that a
second device could inherit.

The journal is kept in two copies with a generation number. Each save writes the
new copy, flushes it, then atomically replaces the old one. `state.json.bak` is
written before the main file, so a crash or a damaged file can be recovered from
the newest readable copy. A corrupt or unsupported file is moved aside, never
silently overwritten. Old codename-only journals are preserved under "legacy" and
are never used to skip a step.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import tempfile
import time
from typing import Dict, List, Optional, Set

SCHEMA = 2

# Device serials are short ASCII tokens. A colon means adb-over-network, not a
# physical USB device. Literal placeholders some bootloaders use are rejected so
# two unidentifiable devices cannot share one key.
_SERIAL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,79}$")
# Command targets may also be an adb-over-network endpoint such as
# 192.168.1.20:5555. Keep the same safe characters plus the colon; the value
# must still start with a letter or digit so it cannot be read as an option.
_SERIAL_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,127}$")
_SERIAL_PLACEHOLDERS = {
    "0123456789ABCDEF",
    "1234567890",
    "0000000000",
    "00000000",
    "UNKNOWN",
    "NONE",
    "NA",
    "N/A",
    "DEFAULT",
    "POSTMARKETOS",
}


def data_dir() -> str:
    override = os.environ.get("REBIRTH_HOME")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Rebirth")
    if sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
        return os.path.join(base, "Rebirth")
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "rebirth")


def clean_serial(value: Optional[str]) -> str:
    """Return a canonical physical serial, or "" when the value is not usable."""
    if not value:
        return ""
    text = str(value).strip()
    if ":" in text:
        return ""
    if not _SERIAL_RE.match(text):
        return ""
    text = text.upper()
    if text in _SERIAL_PLACEHOLDERS or set(text) == {"0"}:
        return ""
    return text


def serial_token(value: Optional[str]) -> str:
    """Return a serial only when it is safe to paste into a command string.

    ``clean_serial`` also rejects placeholder values used for identity and
    network addresses. A command needs the exact token the tool reported, so
    placeholders and adb-over-network tokens stay allowed here while shell
    metacharacters do not.
    """
    if not value:
        return ""
    text = str(value).strip()
    if not _SERIAL_TOKEN_RE.match(text):
        return ""
    return text


def serials_match(left: Optional[str], right: Optional[str]) -> bool:
    """True when two serial reports name the same device, ignoring case."""
    first = serial_token(left)
    second = serial_token(right)
    if not first or not second:
        return False
    return first.lower() == second.lower()


def device_key(codename: str, serial: str) -> str:
    return "%s@%s" % (codename, clean_serial(serial))


class JournalError(Exception):
    """The journal could not be saved; progress would otherwise be lost."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint


class State:
    def __init__(self, path: Optional[str] = None):
        self.path = os.path.abspath(path or os.path.join(data_dir(), "state.json"))
        self.data: Dict = self._empty()
        self.notes: List[str] = []
        self.save_warning: Optional[str] = None
        self._load()

    @staticmethod
    def _empty() -> Dict:
        return {
            "version": SCHEMA,
            "generation": 0,
            "saved_at": "",
            "devices": {},
            "legacy": {},
        }

    # ------------------------------------------------------------------ storage
    def _load(self) -> None:
        candidates = []
        for path, is_main in ((self.path, True), (self.path + ".bak", False)):
            if not os.path.isfile(path):
                continue
            loaded, problem = self._read(path)
            if loaded is None:
                moved = self._quarantine(path, "corrupt")
                where = " (kept as %s)" % moved if moved else ""
                self.notes.append(
                    "The resume journal at %s was unreadable: %s%s. No saved "
                    "progress from that file was used." % (path, problem, where)
                )
                continue
            version = loaded.get("version", 1)
            if version not in (1, SCHEMA):
                moved = self._quarantine(path, "unsupported")
                where = " (kept as %s)" % moved if moved else ""
                self.notes.append(
                    "The resume journal at %s was written by a different Rebirth "
                    "version (schema %s)%s. Rebirth did not read it."
                    % (path, version, where)
                )
                continue
            generation = loaded.get("generation", 0)
            if not isinstance(generation, int) or generation < 0:
                generation = 0
            candidates.append((version, generation, is_main, path, loaded))

        if not candidates:
            return

        # A newer backup means the process stopped between writing the backup and
        # replacing the main file. Either copy is fine; choose the newest.
        version, generation, is_main, path, loaded = max(
            candidates, key=lambda item: (item[0], item[1], item[2])
        )
        if not is_main:
            self.notes.append(
                "Rebirth recovered the resume journal from its backup copy at "
                "%s because it was newer or the main file was unreadable. Check "
                "the step list before continuing." % path
            )
        self._adopt(loaded, version, generation)

    def _read(self, path: str):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError) as error:
            return None, str(error)
        if not isinstance(loaded, dict):
            return None, "the top level is not a JSON object"
        return loaded, ""

    def _quarantine(self, path: str, label: str) -> str:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = "%s.%s-%s" % (path, label, stamp)
        counter = 1
        while os.path.exists(target):
            target = "%s.%s-%s-%d" % (path, label, stamp, counter)
            counter += 1
        try:
            os.replace(path, target)
            return target
        except OSError:
            try:
                shutil.copy2(path, target)
            except OSError:
                return ""
            try:
                os.remove(path)
            except OSError:
                pass
            return target

    def _adopt(self, loaded: Dict, version: int, generation: int) -> None:
        raw_devices = loaded.get("devices")
        if not isinstance(raw_devices, dict):
            if raw_devices is not None:
                self.notes.append(
                    "The saved device list was not readable and was ignored. "
                    "No steps were marked complete from it."
                )
            raw_devices = {}
        raw_legacy = loaded.get("legacy")
        legacy: Dict = dict(raw_legacy) if isinstance(raw_legacy, dict) else {}

        if version == 1:
            # The old journal keyed progress by codename alone. That cannot say
            # which device completed a step, so it is evidence for a human, never
            # active resume state.
            for key, record in raw_devices.items():
                legacy.setdefault(key, record)
            raw_devices = {}
            self.notes.append(
                "Progress from an older Rebirth version was not tied to a device "
                "serial. It was set aside under \"legacy\" and is not used to skip "
                "any step; run the plan again for this device."
            )

        devices: Dict[str, Dict] = {}
        rejected = 0
        malformed = 0
        for key, record in raw_devices.items():
            if not isinstance(key, str) or key.count("@") != 1:
                legacy.setdefault(str(key), record)
                rejected += 1
                continue
            codename, raw_serial = key.split("@", 1)
            serial = clean_serial(raw_serial)
            if not codename or not serial or key != device_key(codename, serial):
                legacy.setdefault(key, record)
                rejected += 1
                continue
            if not isinstance(record, dict):
                legacy.setdefault(key, record)
                rejected += 1
                continue
            if (
                record.get("codename") != codename
                or clean_serial(record.get("serial")) != serial
            ):
                legacy.setdefault(key, record)
                rejected += 1
                continue
            clean, problems = self._clean_record(record)
            clean["codename"] = codename
            clean["serial"] = serial
            clean["identified"] = True
            devices[key] = clean
            malformed += problems

        if rejected:
            self.notes.append(
                "%d saved journal entr%s did not match its device serial and was "
                "set aside. Those steps will run again."
                % (rejected, "y" if rejected == 1 else "ies")
            )
        if malformed:
            self.notes.append(
                "Some saved step data was malformed and was ignored. Affected "
                "steps will run again instead of being treated as complete."
            )

        saved_at = loaded.get("saved_at")
        self.data = {
            "version": SCHEMA,
            "generation": generation,
            "saved_at": saved_at if isinstance(saved_at, str) else "",
            "devices": devices,
            "legacy": legacy,
        }

    @staticmethod
    def _clean_record(record: Dict):
        problems = 0
        done_raw = record.get("done", {})
        done: Dict[str, List[str]] = {}
        if isinstance(done_raw, dict):
            for option, steps in done_raw.items():
                if not isinstance(option, str) or not isinstance(steps, list):
                    problems += 1
                    continue
                clean_steps: List[str] = []
                for step in steps:
                    if isinstance(step, str):
                        if step not in clean_steps:
                            clean_steps.append(step)
                    else:
                        problems += 1
                done[option] = clean_steps
        elif done_raw is not None:
            problems += 1

        runs_raw = record.get("runs", [])
        runs: List[Dict] = []
        if isinstance(runs_raw, list):
            for run in runs_raw:
                if not isinstance(run, dict):
                    problems += 1
                    continue
                clean_run = {
                    key: value
                    for key, value in run.items()
                    if key in ("option", "outcome", "at") and isinstance(value, str)
                }
                if clean_run:
                    runs.append(clean_run)
                else:
                    problems += 1
        elif runs_raw is not None:
            problems += 1

        clean: Dict = {"done": done, "runs": runs}
        last = record.get("last_option")
        if isinstance(last, str):
            clean["last_option"] = last
        return clean, problems

    def save(self) -> None:
        """Persist the journal atomically, or raise JournalError.

        The backup is written first. If the main replace then fails, the backup
        still holds the new generation. A missing backup is not fatal, but the
        caller is told about it.
        """
        directory = os.path.dirname(self.path) or "."
        payload = copy.deepcopy(self.data)
        payload["version"] = SCHEMA
        payload["generation"] = int(self.data.get("generation") or 0) + 1
        payload["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        warning = None
        try:
            os.makedirs(directory, exist_ok=True)
            text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
            try:
                self._write_atomic(self.path + ".bak", text)
            except OSError as error:
                warning = "Could not refresh the journal backup at %s: %s" % (
                    self.path + ".bak",
                    error,
                )
            self._write_atomic(self.path, text)
        except (OSError, TypeError, ValueError) as error:
            raise JournalError(
                "Could not save the resume journal at %s: %s" % (self.path, error),
                "The step may have finished, but Rebirth cannot remember it. "
                "Free disk space or fix permissions, then run this step again. "
                "Do not unplug the device while it is writing.",
            )
        try:
            self._fsync_directory(directory)
        except OSError as error:
            warning = warning or (
                "The journal was written, but its folder could not be flushed: %s"
                % error
            )
        self.data = payload
        self.save_warning = warning

    def _write_atomic(self, path: str, text: str) -> None:
        directory = os.path.dirname(path) or "."
        os.makedirs(directory, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            temporary = ""
        finally:
            if temporary:
                try:
                    os.remove(temporary)
                except OSError:
                    pass

    @staticmethod
    def _fsync_directory(directory: str) -> None:
        if os.name == "nt":
            return
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def take_warning(self) -> Optional[str]:
        warning = self.save_warning
        self.save_warning = None
        return warning

    # ------------------------------------------------------------------ journals
    def journal(self, codename: str, serial: Optional[str] = None) -> "DeviceJournal":
        return DeviceJournal(self, codename, clean_serial(serial))


class DeviceJournal:
    """One device's completed steps. Unidentified journals are memory-only."""

    def __init__(self, state: State, codename: str, serial: str):
        self._state = state
        self.codename = codename
        self.serial = serial
        self.identified = bool(serial)
        self.key = device_key(codename, serial) if serial else ""
        self._own = (
            None
            if self.identified
            else {
                "codename": codename,
                "serial": "",
                "identified": False,
                "done": {},
                "runs": [],
            }
        )

    def _record(self) -> Dict:
        if not self.identified:
            return self._own
        devices = self._state.data.get("devices")
        if not isinstance(devices, dict):
            devices = {}
            self._state.data["devices"] = devices
        record = devices.get(self.key)
        if not isinstance(record, dict):
            record = {
                "codename": self.codename,
                "serial": self.serial,
                "identified": True,
                "done": {},
                "runs": [],
            }
            devices[self.key] = record
        return record

    @staticmethod
    def _steps(record: Dict, option: str) -> List[str]:
        done = record.get("done")
        if not isinstance(done, dict):
            done = {}
            record["done"] = done
        steps = done.get(option)
        if not isinstance(steps, list):
            steps = []
            done[option] = steps
        return steps

    def done(self, option: str) -> Set[str]:
        record = self._record()
        done = record.get("done")
        if not isinstance(done, dict):
            return set()
        steps = done.get(option, [])
        if not isinstance(steps, list):
            return set()
        return {step for step in steps if isinstance(step, str)}

    def mark(self, option: str, step_id: str) -> None:
        record = self._record()
        steps = self._steps(record, option)
        if step_id in steps:
            return
        steps.append(step_id)
        if not self.identified:
            return
        try:
            self._state.save()
        except JournalError:
            steps.remove(step_id)
            raise

    def unmark(self, option: str, step_id: str) -> None:
        record = self._record()
        steps = self._steps(record, option)
        if step_id not in steps:
            return
        index = steps.index(step_id)
        steps.pop(index)
        if not self.identified:
            return
        try:
            self._state.save()
        except JournalError:
            steps.insert(index, step_id)
            raise

    def clear(self, option: Optional[str] = None) -> None:
        record = self._record()
        done = record.get("done")
        previous = copy.deepcopy(done) if isinstance(done, dict) else {}
        if not isinstance(done, dict):
            done = {}
        if option is None:
            record["done"] = {}
        else:
            done.pop(option, None)
            record["done"] = done
        if not self.identified:
            return
        try:
            self._state.save()
        except JournalError:
            record["done"] = previous
            raise

    def record_run(self, option: str, outcome: str) -> None:
        record = self._record()
        runs = record.get("runs")
        if not isinstance(runs, list):
            runs = []
            record["runs"] = runs
        previous_last = record.get("last_option")
        runs.append(
            {
                "option": option,
                "outcome": outcome,
                "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
        )
        record["last_option"] = option
        if not self.identified:
            return
        try:
            self._state.save()
        except JournalError:
            runs.pop()
            if previous_last is None:
                record.pop("last_option", None)
            else:
                record["last_option"] = previous_last
            raise

    def last_option(self) -> Optional[str]:
        value = self._record().get("last_option")
        return value if isinstance(value, str) else None

    def history(self) -> List[Dict]:
        runs = self._record().get("runs")
        if not isinstance(runs, list):
            return []
        return [dict(run) for run in runs if isinstance(run, dict)]
