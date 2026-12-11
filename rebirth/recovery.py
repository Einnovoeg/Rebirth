"""Read-only recovery guide.

This module answers one question: the user's run stopped and they do not know
which mode the device is in or where the plan stopped. It reads the USB/adb/
fastboot state and the saved journal, then prints a short recovery path.

It deliberately performs no writes and no device actions: no reboot, no flash,
no package change, no download and no journal save. Even a damaged journal is
reported, not moved aside; the normal State loader owns that repair when the
user next starts a plan.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence, Tuple

from . import detect, modes
from .catalog import Device, resolve
from .methods import build_steps
from .runner import Step
from .state import clean_serial, data_dir, device_key


@dataclass(frozen=True)
class StepRef:
    id: str
    title: str
    do: str = ""
    expect: str = ""


@dataclass
class OptionProgress:
    option_id: str
    name: str
    last_completed: Optional[StepRef]
    next_step: Optional[StepRef]
    done_count: int
    total: int

    @property
    def complete(self) -> bool:
        return bool(self.total) and self.done_count >= self.total


@dataclass
class SavedDevice:
    codename: str
    serial: str
    legacy: bool = False
    options: Dict[str, OptionProgress] = field(default_factory=dict)
    last_option: Optional[str] = None
    runs: List[Dict[str, str]] = field(default_factory=list)

    @property
    def latest_at(self) -> str:
        for run in reversed(self.runs):
            at = str(run.get("at", ""))
            if at:
                return at
        return ""

    def focus(self) -> Optional[OptionProgress]:
        if self.last_option and self.last_option in self.options:
            return self.options[self.last_option]
        for run in reversed(self.runs):
            option = run.get("option", "")
            if option in self.options:
                return self.options[option]
        if self.options:
            return max(
                self.options.values(),
                key=lambda item: (item.done_count, item.option_id),
            )
        return None


@dataclass
class JournalView:
    path: str
    exists: bool = False
    version: int = 0
    note: str = ""
    records: List[SavedDevice] = field(default_factory=list)
    legacy: bool = False

    def latest(self) -> Optional[SavedDevice]:
        if not self.records:
            return None
        return max(self.records, key=lambda record: (record.latest_at, record.codename))


@dataclass
class RecoveryReport:
    text: str
    found: List[detect.Detected] = field(default_factory=list)
    journal: Optional[JournalView] = None


# Building a plan is pure: it constructs Step objects and never calls a prepare
# or command. A tiny context is enough, and keeps this module away from State.
_PLAN_CACHE: Dict[Tuple[str, str], List[Step]] = {}


def _plan(device: Device, option_id: str) -> List[Step]:
    key = (device.codename, option_id)
    if key in _PLAN_CACHE:
        return _PLAN_CACHE[key]
    option = device.option(option_id)
    if option is None:
        _PLAN_CACHE[key] = []
        return []
    ctx = SimpleNamespace(
        device=device,
        option=option,
        extra={},
        serial="",
        dry_run=True,
        assume_yes=True,
        assets="",
        workdir="",
    )
    try:
        result = build_steps(device, option, ctx)
    except Exception:
        result = []
    _PLAN_CACHE[key] = result
    return result


def _step_ref(step: Step) -> StepRef:
    return StepRef(step.id, step.title, step.do, step.expect)


def _unknown_step(step_id: str) -> StepRef:
    return StepRef(step_id, step_id)


def _progress(codename: str, option_id: str, done_ids: Sequence[str]) -> OptionProgress:
    device = resolve(codename)
    plan = _plan(device, option_id) if device is not None else []
    done = {step_id for step_id in done_ids if isinstance(step_id, str)}
    last = _unknown_step(done_ids[-1]) if done_ids else None
    if last is not None:
        last = next(
            (_step_ref(step) for step in plan if step.id == last.id),
            last,
        )
    next_step = next((_step_ref(step) for step in plan if step.id not in done), None)
    name = ""
    if device is not None:
        option = device.option(option_id)
        name = option.name if option is not None else option_id
    else:
        name = option_id
    return OptionProgress(
        option_id=option_id,
        name=name,
        last_completed=last,
        next_step=next_step,
        done_count=len([step for step in plan if step.id in done]),
        total=len(plan),
    )


def _journal_candidates(path: str) -> Tuple[List[Tuple[int, int, bool, str, Dict]], List[str]]:
    candidates: List[Tuple[int, int, bool, str, Dict]] = []
    notes: List[str] = []
    for source, is_main in ((path, True), (path + ".bak", False)):
        if not os.path.isfile(source):
            continue
        try:
            with open(source, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as error:
            notes.append("%s could not be read: %s" % (source, error))
            continue
        if not isinstance(payload, dict):
            notes.append("%s is not a JSON object." % source)
            continue
        version = payload.get("version", 1)
        if version not in (1, 2):
            notes.append(
                "%s was written by schema %s; this Rebirth does not read it."
                % (source, version)
            )
            continue
        generation = payload.get("generation", 0)
        if not isinstance(generation, int) or generation < 0:
            generation = 0
        candidates.append((version, generation, is_main, source, payload))
    return candidates, notes


def read_journal(path: Optional[str] = None) -> JournalView:
    """Read the journal without moving, repairing or saving anything."""
    journal_path = os.path.abspath(path or os.path.join(data_dir(), "state.json"))
    view = JournalView(path=journal_path)
    candidates, notes = _journal_candidates(journal_path)
    if not candidates:
        if not os.path.isfile(journal_path) and not os.path.isfile(journal_path + ".bak"):
            view.note = "No resume journal exists yet at %s." % journal_path
        else:
            view.note = " ".join(notes) or "The resume journal could not be read."
        return view

    version, _generation, is_main, source, payload = max(
        candidates, key=lambda item: (item[0], item[1], item[2])
    )
    view.exists = True
    view.version = version
    view.legacy = version == 1
    if is_main:
        # A damaged backup is not relevant when the main journal is readable.
        notes = []
    else:
        notes.append("Read the backup copy at %s because it is newer or the main file is unreadable." % source)
    if view.legacy:
        notes.append(
            "This is an old codename-only journal. Its progress is evidence for a person, "
            "but Rebirth will not skip steps from it."
        )
    view.note = " ".join(notes)

    raw_devices = payload.get("devices")
    if not isinstance(raw_devices, dict):
        view.note = " ".join(filter(None, [view.note, "The saved device list is not a JSON object."]))
        return view

    for key, raw in raw_devices.items():
        if not isinstance(raw, dict):
            continue
        key_text = str(key)
        if view.legacy:
            codename = raw.get("codename") or key_text.split("@", 1)[0]
            serial = clean_serial(raw.get("serial") or "")
        else:
            # Match State's validation: a v2 entry is keyed by codename@serial
            # and the record must agree with that key. A damaged entry is not
            # used to tell the user to resume the wrong target.
            if key_text.count("@") != 1:
                continue
            key_codename, key_serial = key_text.split("@", 1)
            key_serial = clean_serial(key_serial)
            if not key_codename or not key_serial:
                continue
            if key_text != device_key(key_codename, key_serial):
                continue
            if raw.get("codename") != key_codename:
                continue
            if clean_serial(raw.get("serial")) != key_serial:
                continue
            codename = key_codename
            serial = key_serial
        done_raw = raw.get("done")
        done: Dict[str, List[str]] = {}
        if isinstance(done_raw, dict):
            for option_id, ids in done_raw.items():
                if not isinstance(option_id, str) or not isinstance(ids, list):
                    continue
                done[option_id] = [item for item in ids if isinstance(item, str)]
        runs: List[Dict[str, str]] = []
        raw_runs = raw.get("runs")
        if isinstance(raw_runs, list):
            for run in raw_runs:
                if not isinstance(run, dict):
                    continue
                clean = {
                    key: value
                    for key, value in run.items()
                    if key in ("option", "outcome", "at") and isinstance(value, str)
                }
                if clean:
                    runs.append(clean)
        last_option = raw.get("last_option") if isinstance(raw.get("last_option"), str) else None
        if last_option is None and runs:
            last_option = runs[-1].get("option")
        if last_option is None and done:
            last_option = next(reversed(done))
        options = {
            option_id: _progress(codename, option_id, ids)
            for option_id, ids in done.items()
        }
        if last_option and last_option not in options:
            options[last_option] = _progress(codename, last_option, [])
        view.records.append(
            SavedDevice(
                codename=codename,
                serial=serial,
                legacy=view.legacy,
                options=options,
                last_option=last_option,
                runs=runs,
            )
        )
    if not view.records:
        view.note = " ".join(filter(None, [view.note, "The journal has no saved device entries."]))
    return view


def _tool_line(name: str) -> str:
    path = detect.find_tool(name)
    if not path:
        return "%s: not found on PATH" % name
    version = detect.tool_version(name)
    return "%s: %s%s" % (name, path, ("  (" + version + ")") if version else "")


def _item_line(item: detect.Detected) -> str:
    parts = ["[%s]" % item.kind.upper()]
    if item.device is not None:
        parts.append(item.device.name)
        parts.append("(%s)" % item.device.codename)
    elif item.name:
        parts.append(item.name)
    if item.vid_pid:
        parts.append(item.vid_pid)
    if item.serial:
        parts.append("serial %s" % item.serial)
    if item.state:
        parts.append("state %s" % item.state)
    if item.detail and item.detail != "OK":
        parts.append("(%s)" % item.detail)
    return "  ".join(parts)


def _journal_line(record: SavedDevice) -> List[str]:
    device = resolve(record.codename)
    name = device.name if device is not None else record.codename
    serial = record.serial or "not recorded"
    lines = ["Device: %s (%s), serial %s%s" % (name, record.codename, serial, " [legacy]" if record.legacy else "")]
    focus = record.focus()
    if focus is None:
        lines.append("  Target: %s (no step progress saved)" % (record.last_option or "none"))
    else:
        lines.append("  Target: %s (%s)" % (focus.name, focus.option_id))
        if focus.last_completed is not None:
            lines.append("  Last journal step: %s - %s" % (focus.last_completed.id, focus.last_completed.title))
        else:
            lines.append("  Last journal step: none completed.")
        if focus.complete and record.legacy:
            lines.append(
                "  Next step: the old journal says complete, but that progress is "
                "not trusted; run the target again."
            )
        elif focus.complete:
            lines.append("  Next step: none; every step Rebirth knows for this target is saved.")
        elif focus.next_step is not None:
            lines.append("  Next step: %s - %s" % (focus.next_step.id, focus.next_step.title))
            if focus.next_step.do:
                lines.append("    Do: %s" % focus.next_step.do)
            if focus.next_step.expect:
                lines.append("    Expect: %s" % focus.next_step.expect)
        else:
            lines.append("  Next step: not available; this target is not in the current catalogue.")
    if record.runs:
        run = record.runs[-1]
        lines.append(
            "  Last run: %s, outcome %s%s"
            % (run.get("option", "unknown"), run.get("outcome", "unknown"), (" at " + run["at"]) if run.get("at") else "")
        )
    return lines


def _live(item: detect.Detected) -> bool:
    """True only for a confirmed adb/fastboot answer, not a raw USB descriptor."""
    return item.kind in ("adb", "fastboot") and item.source == item.kind


def _matches(item: detect.Detected, record: SavedDevice) -> bool:
    if not _live(item):
        return False
    if item.device is None or item.device.codename != record.codename:
        return False
    if record.legacy:
        # Old journals have no serial to compare; never skip steps from them.
        return True
    item_serial = clean_serial(item.serial)
    if not item_serial or not record.serial:
        return False
    return item_serial == record.serial


def _resume_command(record: SavedDevice, option: Optional[str] = None) -> str:
    target = option or record.last_option
    if target:
        return "rebirth unlock %s --option %s" % (record.codename, target)
    return "rebirth unlock %s" % record.codename


def _resume_lines(record: SavedDevice) -> List[str]:
    focus = record.focus()
    if not record.legacy and focus is not None and focus.complete:
        return [
            "The saved target %s (%s) is complete; do not rerun it just to recover. "
            "If the device still misbehaves, use the mode steps above and run "
            "`rebirth detect` again." % (focus.name, focus.option_id)
        ]
    return ["Resume the saved target with: `%s`" % _resume_command(record)]


def _mode_advice(item: detect.Detected, match: Optional[SavedDevice]) -> List[str]:
    state = (item.state or "").lower()
    kind = item.kind
    lines: List[str] = []
    if kind in ("adb", "fastboot") and not _live(item):
        lines.append(
            "USB reports %s, but adb/fastboot did not confirm a live interface. "
            "Replug it once; if it stays this way, install or repair the Windows "
            "driver with `rebirth doctor drivers`." % kind.upper()
        )
        return lines
    if kind == "driver-error":
        lines.append(
            "Windows sees a device but cannot start it. Replug it once; if it stays "
            "in this state, run `rebirth doctor drivers` (Administrator). Do not use "
            "Device Manager to force a different driver."
        )
        return lines
    if kind == "adb" and state in ("unauthorized", "offline"):
        lines.append(
            "ADB is visible but not authorized. Unlock the device, accept the RSA "
            "prompt, then run `rebirth detect` again. If no prompt appears, replug "
            "the cable and keep the device unlocked."
        )
        return lines
    if kind == "adb" and state == "recovery":
        lines.append(
            "TWRP recovery is running and adb can see it. Keep the cable connected. "
            "Do not wipe or reboot just to make the plan continue."
        )
        if match is not None:
            lines.extend(_resume_lines(match))
        else:
            lines.append("Run `rebirth detect` to identify the device, then choose its target.")
        return lines
    if kind == "adb" and state in ("device", ""):
        lines.append("ADB is authorized and the device is booted. Leave it on this screen.")
        if match is not None:
            lines.extend(_resume_lines(match))
        else:
            lines.append("No saved progress matches this serial; `rebirth detect` shows the device and `rebirth card <codename>` lists targets.")
        return lines
    if kind == "fastboot":
        lines.append(
            "Fastboot is running. Do not flash or erase by hand; Rebirth's plan "
            "knows which writes are safe for this model."
        )
        codename = item.device.codename if item.device is not None else ""
        if match is not None and codename not in ("kindle", "firetablet", "firetv"):
            lines.extend(_resume_lines(match))
        elif match is not None:
            lines.append(
                "This model does not use fastboot for its plan. Reboot to "
                "Fire OS/Android first."
            )
            lines.extend(_resume_lines(match))
        else:
            lines.append("Run `rebirth detect` to identify it, then choose the matching target. If you did not mean to be here, unplug power and boot normally.")
        return lines
    if kind == "bootrom":
        codename = item.device.codename if item.device is not None else ""
        if codename == "checkers":
            lines.append(
                "The Show is in the MediaTek bootrom. That is the TP30 route, not "
                "the normal Rebirth unlock. Follow docs/TP30.md exactly and do not "
                "unplug during a transfer."
            )
        elif codename in ("crown", "cronos"):
            lines.append(
                "The Show is in the MediaTek bootrom, which is where amonet's "
                "bootrom stage runs. Keep the cable connected and do not unplug "
                "during a transfer."
            )
            if match is not None:
                lines.extend(_resume_lines(match))
            else:
                lines.append("Run `rebirth unlock %s` for this Show." % codename)
        elif codename in ("biscuit", "radar", "donut"):
            lines.append(
                "A MediaTek bootrom is exposed. This is where firebreak resumes; "
                "keep the cable connected and do not unplug during a transfer."
            )
            if match is not None:
                lines.extend(_resume_lines(match))
            else:
                lines.append("Run `rebirth unlock %s` for this Echo." % (codename or "<codename>"))
        else:
            lines.append(
                "A MediaTek bootrom is exposed. Wait for any transfer to finish, "
                "then unplug and boot normally. If this is an Echo Dot 2/Echo, "
                "firebreak is the only supported user; a Fire tablet/TV is not "
                "supported in this mode."
            )
        return lines
    if kind == "preloader":
        lines.append(
            "A MediaTek preloader is exposed. It is often transient: wait ten "
            "seconds, then replug the cable. If it stays, use the model's bootrom "
            "or TWRP keys; do not write partitions from here."
        )
        if item.device is not None and item.device.codename == "checkers":
            lines.append(
                "For a Show 5 this is the recovery door in docs/TP30.md. Follow "
                "that page exactly; do not write LK or the preloader."
            )
        elif item.device is not None and item.device.codename in ("crown", "cronos"):
            lines.append(
                "On this Show the preloader is part of amonet's chain. Wait for the "
                "transfer to finish; if it stays, replug the cable. Do not write "
                "partitions from here."
            )
        elif item.device is not None and item.device.codename == "trona":
            lines.append(
                "On this tablet the preloader is the unbrick door. Connect the "
                "micro-USB cable first, then the power supply, and run "
                "unbrick-step.bat from the amonet-trona folder. Do not write LK, "
                "preloader or TZ."
            )
        elif item.device is not None:
            lines.append("For this model: %s" % modes.summary(item.device))
        return lines
    if kind == "serial":
        lines.append(
            "A serial interface is visible, not ADB. Replug the device and install "
            "the Windows driver with `rebirth doctor drivers` if it stays this way."
        )
        return lines
    lines.append(
        "USB ID %s is not mapped to a supported device. If this is your device, "
        "the driver or mode is wrong; replug it and run `rebirth doctor drivers` "
        "on Windows." % (item.vid_pid or "unknown")
    )
    return lines


def _reconnect_steps(record: SavedDevice) -> List[str]:
    device = resolve(record.codename)
    lines: List[str] = []
    if device is None:
        lines.append(
            "The saved device %s is not in this Rebirth catalogue. Reconnect it, "
            "run `rebirth detect`, and use the matching target by hand." % record.codename
        )
        return lines
    lines.append("Last saved device: %s (%s). Reconnect it over its normal cable." % (device.name, device.codename))
    if record.legacy:
        lines.append(
            "The saved progress is from an old codename-only journal. Rebirth will "
            "not skip those steps for this device; run the target and confirm them "
            "again."
        )
    if device.codename == "kindle":
        lines.append("A Kindle mounts as a USB drive; there is no adb or fastboot step. Open the mounted Kindle drive and run the same target again when it appears.")
    elif device.codename == "karat":
        lines.append(
            "Reconnect the Stick over micro-USB with ADB debugging on. If the "
            "unlock was interrupted, unbricking needs Linux: amonet's "
            "bootrom-step.sh, then fastboot-step.sh."
        )
    elif device.codename in ("firetablet", "firetv"):
        lines.append(
            "On the device, turn on Developer Options and USB debugging, plug in the "
            "data cable, and accept the RSA prompt. Then run `rebirth detect`."
        )
    else:
        lines.append(modes.summary(device))
        for mode in modes.modes_for(device):
            if mode.id in ("fastboot", "twrp", "bootrom"):
                lines.append("%s: %s" % (mode.name, mode.keys))
    if not record.legacy and record.focus() is not None and record.focus().complete:
        lines.append(
            "The saved target is complete. Reconnect only if you need to inspect it; "
            "do not rerun the target just for recovery."
        )
    else:
        lines.append("Then resume with: `%s`" % _resume_command(record))
    return lines


def _advice(found: List[detect.Detected], journal: JournalView) -> List[str]:
    lines: List[str] = []
    supported = [
        item
        for item in found
        if item.device is not None and (_live(item) or item.kind in ("bootrom", "preloader"))
    ]
    serials = {
        clean_serial(item.serial)
        for item in supported
        if item.kind in ("adb", "fastboot") and clean_serial(item.serial)
    }
    if len(serials) > 1:
        lines.append(
            "More than one device serial is visible. Unplug all but one before doing "
            "anything else; the journal is keyed by serial and Rebirth will not guess."
        )
        return lines

    matched: List[Tuple[SavedDevice, detect.Detected]] = []
    for record in journal.records:
        hit = next((item for item in supported if _matches(item, record)), None)
        if hit is not None:
            matched.append((record, hit))

    if not found:
        lines.append(
            "No ADB, fastboot or known USB device is visible. Use a data cable (not "
            "charge-only), keep the device's own power connected, and try a direct "
            "rear USB port instead of a hub."
        )
        if journal.records:
            latest = journal.latest()
            if latest is not None:
                lines.extend(_reconnect_steps(latest))
        else:
            lines.append("Run `rebirth detect` after reconnecting; if it stays empty, run `rebirth doctor drivers` on Windows.")
        return lines

    for item in found:
        mode_match = next((record for record, hit in matched if hit is item), None)
        lines.extend(_mode_advice(item, mode_match))

    if matched:
        for record, _item in matched:
            if record.legacy:
                lines.append(
                    "The matched journal entry is old (codename-only), so Rebirth "
                    "will not skip steps from it. The resume command still starts "
                    "the right target; confirm the steps it shows."
                )
        for record, item in matched:
            focus = record.focus()
            if focus is not None and focus.next_step is not None:
                if item.kind == "adb" and (item.state or "").lower() == "device":
                    lines.append(
                        "Saved progress is for serial %s. The next step is %s; run the "
                        "resume command above and Rebirth will skip the completed steps."
                        % (record.serial or "unrecorded", focus.next_step.title)
                    )
    elif journal.records and supported:
        latest = journal.latest()
        if latest is not None:
            lines.append(
                "The connected device does not match any saved serial. Rebirth will "
                "start this device's target from the beginning; old progress stays "
                "with serial %s." % (latest.serial or "unrecorded")
            )
    elif journal.records:
        latest = journal.latest()
        if latest is not None:
            lines.extend(_reconnect_steps(latest))
    elif not journal.records:
        lines.append("No saved run exists on this computer. Choose the device and target with `rebirth detect`, then run it once.")

    if not any(_live(item) or item.kind in ("bootrom", "preloader") for item in found):
        lines.append(
            "If the mode is still wrong, use the model's boot keys from `rebirth modes <codename>`; this guide never changes the device for you."
        )
    return lines


def build_report(
    state_path: Optional[str] = None,
    found: Optional[List[detect.Detected]] = None,
) -> RecoveryReport:
    """Collect the read-only state and build the user-facing guide."""
    if found is None:
        try:
            found = detect.detect()
        except Exception:
            found = []
    journal = read_journal(state_path)
    advice = _advice(found, journal)

    lines: List[str] = [
        "READ-ONLY: this guide reads USB, adb, fastboot and the saved journal. It runs no reboot, flash, download, package change or journal save.",
        "",
        "WHAT REBIRTH SEES",
        "Tools:",
        "  " + _tool_line("adb"),
        "  " + _tool_line("fastboot"),
        "",
        "ADB:",
    ]
    adb = [item for item in found if _live(item) and item.kind == "adb"]
    fastboot = [item for item in found if _live(item) and item.kind == "fastboot"]
    usb = [item for item in found if not _live(item)]
    if adb:
        lines.extend("  " + _item_line(item) for item in adb)
    else:
        lines.append("  (none)")
    lines.append("FASTBOOT:")
    if fastboot:
        lines.extend("  " + _item_line(item) for item in fastboot)
    else:
        lines.append("  (none)")
    lines.append("USB / BOOTROM / PRELOADER:")
    if usb:
        lines.extend("  " + _item_line(item) for item in usb)
    else:
        lines.append("  (none)")

    lines.extend(["", "LAST SAVED RUN", "Journal: %s" % journal.path])
    if journal.note:
        lines.append("Note: %s" % journal.note)
    if journal.records:
        for record in journal.records:
            lines.extend("  " + line for line in _journal_line(record))
    else:
        lines.append("  No saved steps are available on this computer.")

    lines.extend(["", "WHAT TO DO NOW"])
    if advice:
        for index, item in enumerate(advice, 1):
            lines.append("%d. %s" % (index, item))
    else:
        lines.append("1. Run `rebirth detect`; the device state above does not need a special recovery step.")
    lines.extend(
        [
            "",
            "Nothing on the device or in the journal was changed. Move the device or fix the cable/tool, then run `rebirth recover` again.",
        ]
    )
    return RecoveryReport(text="\n".join(lines), found=found, journal=journal)


def report_lines(report: RecoveryReport) -> List[str]:
    """The report as lines, for callers that want to style or wrap them."""
    return report.text.splitlines()