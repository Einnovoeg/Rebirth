"""Rebirth command line interface."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import (
    __app_name__,
    __version__,
    detect,
    diagnostics,
    drivers,
    guides,
    karatbackup,
    modes,
    preflight,
    recovery,
    restorepoint,
    ui,
)
from .catalog import DEVICES, Device, FirmwareOption, all_devices, firmware_verdict, resolve
from .methods import build_steps
from .queue import DeviceQueue, FAILED, PASSED, PENDING, RUNNING, SKIPPED
from . import entry
from .runner import Context, Stop, run_steps
from .state import JournalError, State, clean_serial, data_dir, serial_token, serials_match

# --------------------------------------------------------------------------- display

def _known_devices() -> str:
    """Every catalogue codename, for messages that list the valid choices."""
    return ", ".join(sorted(DEVICES))


def print_detections(found: List[detect.Detected]) -> None:
    ui.section("Connected right now")
    if not found:
        ui.warning("No Amazon device is on USB.")
        ui.blank()
        ui.para(
            "Checklist: a data cable (not charge-only), the device powered from its "
            "own adapter, and - on Windows - a driver bound to the interface. Run "
            "`rebirth doctor` if this stays empty."
        )
        return
    rows = []
    for item in found:
        rows.append(
            [
                (item.mode or detect.mode_label(item.kind, item.state, item)),
                item.device.name if item.device else (item.name or "unrecognised"),
                item.device.codename if item.device else "-",
                item.vid_pid or "-",
                item.serial or "-",
                item.good_state if hasattr(item, "good_state") else (item.state or "-"),
            ]
        )
    ui.table(["Boot mode", "Device", "Codename", "USB ID", "Serial", "State"], rows)
    ui.blank()
    for item in found:
        if item.kind == "bootrom":
            # MediaTek bootrom is shared by several Echo routes, so name the
            # families instead of assuming one model.
            ui.info(
                "A MediaTek bootrom is exposed. Rebirth uses it for the Echo unlock "
                "routes: firebreak (Echo Dot 2, Echo 2, Echo Dot 3), amonet on the "
                "Show 8/5 and TP30 on the Show 5. Pick your model and keep the cable "
                "connected."
            )
        elif item.device is not None and item.kind in ("adb", "fastboot"):
            # Any recognised Amazon device gets the same next-step hint.
            mode = item.mode or detect.mode_label(item.kind, item.state, item)
            ui.info(
                "%s is in %s. Run: rebirth unlock %s"
                % (item.device.name, mode, item.device.codename)
            )
        elif item.kind == "driver-error":
            ui.warning(
                "Windows cannot start %s (%s). That is a driver that is not bound, a "
                "cable that dropped mid-handshake, or a previous fastboot session "
                "left behind. Replug the device; if it stays in this state, install "
                "the driver (rebirth doctor drivers)."
                % (item.name, item.vid_pid or "unknown")
            )
        elif item.device is None:
            ui.warning(
                "USB ID %s is not mapped to a model. If this is your Amazon device, "
                "its driver may be missing." % (item.vid_pid or "unknown")
            )


def print_card(device: Device) -> None:
    ui.section(device.name)
    ui.kv("Codename", "%s   (%s, %d)" % (device.codename, device.model, device.year))
    ui.kv("SoC", device.soc)
    ui.kv("Way in", device.transport)
    ui.kv("Unlock", device.unlock)
    ui.kv("Difficulty", device.difficulty)
    ui.kv("Time", device.time_estimate)
    ui.blank()
    ui.kv("Firmware", device.firmware_note)
    ui.blank()
    ui.title("Firmware options")
    for index, option in enumerate(device.options, 1):
        ui.para("%d. %s   [%s]" % (index, option.name, option.family), indent=2)
        ui.para(option.tagline, indent=5)
        if option.needs:
            ui.para("needs: " + ", ".join(option.needs), indent=5)
    print_modes(device)
    ui.title("Notes")
    for note in device.notes:
        ui.bullet(note)
    ui.title("Sources")
    for label, url in device.sources:
        ui.bullet("%s - %s" % (label, url))


def print_modes(device: Device) -> None:
    ui.title("Boot modes")
    ui.para(modes.summary(device))
    for mode in modes.modes_for(device):
        ui.para("%s  -  %s" % (mode.name, mode.stage), indent=2)
        ui.kv("Keys", mode.keys, indent=5)
        ui.kv("Looks", mode.screen, indent=5)
        ui.kv("USB", mode.usb, indent=5)
        ui.kv("Used for", mode.used_for, indent=5)
        if mode.note:
            ui.para(mode.note, indent=5)


def print_all_devices() -> None:
    ui.section("Supported devices")
    rows = []
    for device in all_devices():
        rows.append([device.codename, device.name, device.model, device.unlock_short, device.difficulty])
    ui.table(["Codename", "Device", "Model", "Method", "Level"], rows)
    ui.blank()
    ui.para(
        "Echo devices unlock over micro-USB through amonet or firebreak. Kindles "
        "use a software jailbreak and mount as a drive, with no adb or fastboot. "
        "The Echo Show (1st gen, 2017) has no known unlock. Fire tablets and Fire "
        "TV get the no-root ADB plan here; their bootloader unlocks need a Linux "
        "live USB and, on some models, opening the case."
    )


def print_sources() -> None:
    ui.section("Credits and sources")
    ui.para(
        "Rebirth orchestrates other people's exploits. It does not contain or "
        "repackage their code; it runs the tools they publish."
    )
    for device in all_devices():
        ui.title(device.name)
        for label, url in device.sources:
            ui.bullet("%s - %s" % (label, url))
    ui.title("General")
    ui.bullet("bboe/firebreak - Windows-tested automation for the Dot 2 - https://github.com/bboe/firebreak")
    ui.bullet("R0rt1z2/amonet - bootrom/preloader/LK exploit - https://github.com/R0rt1z2/amonet")
    ui.bullet("KindleModding - the Kindle jailbreaks and the wizard - https://kindlemodding.org")
    ui.blank()
    ui.para(
        "Amazon, Echo, Echo Dot, Echo Show, Kindle, Fire, Fire TV and Alexa are "
        "trademarks of Amazon.com, Inc. or its affiliates. Rebirth is not "
        "affiliated with or endorsed by Amazon."
    )


# --------------------------------------------------------------------------- selection

def choose_device(preferred: Optional[str] = None) -> Optional[Device]:
    if preferred:
        device = resolve(preferred)
        if device is None:
            ui.warning(
                "No device matches %r. Known: %s."
                % (preferred, ", ".join(sorted(DEVICES)))
            )
            return None
        return device

    found = detect.detect()
    supported = []
    seen = set()
    for item in found:
        if item.device and item.device.codename not in seen:
            seen.add(item.device.codename)
            supported.append(item.device)

    entries = []
    for device in supported:
        entries.append(("%s  (%s)  - detected" % (device.name, device.codename), device))
    for device in all_devices():
        if device.codename in seen:
            continue
        entries.append(("%s  (%s)" % (device.name, device.codename), device))
    entries.append(("Show every device card", "cards"))
    entries.append(("Rescan USB", "rescan"))

    while True:
        ui.title("Which device?")
        index = ui.choose([label for label, _value in entries], prompt="Device")
        if index is None:
            return None
        value = entries[index][1]
        if value == "rescan":
            return choose_device(None)
        if value == "cards":
            for device in all_devices():
                print_card(device)
            continue
        return value


def choose_option(
    device: Device,
    state: State,
    preferred: Optional[str] = None,
    serial: Optional[str] = None,
) -> Optional[FirmwareOption]:
    if preferred:
        option = device.option(preferred)
        if option is None:
            ui.warning(
                "Unknown option %r. Choose one of: %s" % (preferred, ", ".join(device.option_ids))
            )
        return option

    last = state.journal(device.codename, serial).last_option()
    items = []
    default_index = 0
    for index, option in enumerate(device.options):
        marker = "  [last used]" if option.id == last else ""
        items.append("%s - %s%s" % (option.name, option.tagline, marker))
        if option.id == last:
            default_index = index
    items.append("Explain the options in detail")

    while True:
        ui.title("%s: what should it run?" % device.name)
        index = ui.choose(items, prompt="Target [%d]" % (default_index + 1))
        if index is None:
            return None
        if index == len(device.options):
            print_card(device)
            continue
        return device.options[index]


# --------------------------------------------------------------------------- run

def record_outcome(ctx: Context, outcome: str) -> None:
    try:
        ctx.journal.record_run(ctx.option.id, outcome)
    except JournalError as error:
        ui.warning(error.message)
        return
    warning = ctx.state.take_warning()
    if warning:
        ui.warning(warning)


def run_target(
    device: Device,
    option: FirmwareOption,
    args,
    dry_run: bool = False,
    serial: Optional[str] = None,
    queue_run: bool = False,
) -> int:
    required = preflight.requirements_for(device.codename, option.id)
    hard_missing = [
        check
        for check in required
        if not check.ok and check.key in preflight.HARD_REQUIREMENTS
    ]
    if hard_missing and not dry_run:
        ui.section("Missing prerequisites")
        rows = [["missing", check.name, check.install] for check in hard_missing]
        ui.table(["", "Tool", "Install"], rows)
        ui.blank()
        ui.para("Install those, open a new terminal, and run the same command again.")
        return 1

    if serial is None:
        serial = ""
        if not dry_run:
            try:
                targets = detect.tool_targets(device.codename)
            except Exception as error:  # noqa: BLE001 - fall back to no journal
                ui.warning("Could not check the device serial: %s" % error)
                targets = []
            if len(targets) > 1:
                ui.section("More than one matching device")
                ui.danger(
                    "Rebirth sees %d %s devices." % (len(targets), device.name)
                )
                for item in targets:
                    ui.para("  - " + detect.summarise(item))
                ui.para(
                    "Pass --serial <serial> to choose the exact device. Rebirth "
                    "will not guess which one receives the commands. Nothing was run."
                )
                return 1
            serial = targets[0].serial if targets else ""
    else:
        serial = serial_token(serial)

    assets = args.assets or os.path.join(data_dir(), "assets")
    os.makedirs(assets, exist_ok=True)
    logs = os.path.join(assets, "logs")
    os.makedirs(logs, exist_ok=True)
    state = State()
    ctx = Context(
        device=device,
        option=option,
        state=state,
        assets=assets,
        serial=serial or "",
        dry_run=dry_run,
        assume_yes=getattr(args, "yes", False) or dry_run,
        restart=getattr(args, "restart", False),
    )
    ctx.extra.update(getattr(args, "extra", {}) or {})

    if not dry_run:
        ui.open_log(os.path.join(logs, device.codename + ".log"))
        if not queue_run:
            ui.banner()
            for note in state.notes:
                ui.warning(note)
            ui.warning(
                "This rewrites a bootloader. Use a stable USB port and keep the device "
                "on its own power. Do not unplug anything during a write."
            )
            if not getattr(args, "yes", False):
                if not ui.confirm("I have read the warnings. Continue with %s?" % option.name, default=False):
                    ui.para("Stopped before anything was written.")
                    ui.close_log()
                    return 1

    switch_to: Optional[FirmwareOption] = None
    try:
        steps = build_steps(device, option, ctx)
        # Start from the detected boot mode, not always from step 1. The same
        # rule the desktop app uses: TWRP or hacked fastboot proves the unlock
        # already ran, stock fastboot skips only the button gestures, and a
        # normal Fire OS boot changes nothing. --restart keeps the old start.
        if not dry_run and not getattr(args, "restart", False):
            try:
                start = entry.landing(
                    device, option, steps, serial=serial or "", ctx=ctx
                )
            except Exception:  # noqa: BLE001 - a probe must not stop the run
                start = None
            if start is not None:
                for step_id in start.skip_ids:
                    ctx.journal.mark(option.id, step_id)
                for step_id in start.reset_ids:
                    ctx.journal.unmark(option.id, step_id)
                ui.info(start.note)
                if start.mode in ("hacked-fastboot", "stock-fastboot"):
                    ctx.extra["fastboot"] = detect.find_tool("fastboot") or "fastboot"
        run_steps(ctx, steps)
        if not dry_run:
            record_outcome(ctx, "done")
        return 0
    except Stop as error:
        ui.blank()
        ui.rule("=")
        ui.danger(error.message)
        if error.hint:
            ui.blank()
            ui.para(error.hint)
        ui.blank()
        if error.offer:
            # A known failure (the firebreak mount error) already explains the
            # recovery steps and the target to use. Telling the person to run
            # the same command again would bring the same failure back.
            ui.para(
                "Nothing later in the plan ran. Use the target shown above; "
                "running the same target again stops at the same point."
            )
        else:
            ui.para(
                "Nothing later in the plan ran. Steps saved so far are remembered: fix "
                "the cause and run the same command again to continue."
            )
        ui.rule("=")
        if not dry_run:
            record_outcome(ctx, "stopped")
        if (
            error.offer
            and not dry_run
            and not queue_run
            and not getattr(args, "yes", False)
            and bool(getattr(sys.stdin, "isatty", lambda: False)())
        ):
            candidate = device.option(error.offer)
            if candidate is not None and candidate.id != option.id:
                switch_to = candidate
    except ui.Quit:
        ui.blank()
        ui.para(
            "Stopped. Nothing further ran. Re-run the same command to continue from "
            "the last completed step."
        )
        if not dry_run:
            record_outcome(ctx, "quit")
        return 1
    finally:
        if not queue_run:
            ui.close_log()
    if switch_to is not None:
        ui.blank()
        if ui.confirm(
            'Switch to "%s" now? This erases the %s.'
            % (switch_to.name, device.name),
            default=False,
        ):
            return run_target(
                device,
                switch_to,
                args,
                dry_run=dry_run,
                serial=serial,
                queue_run=queue_run,
            )
    return 1


def _build_queue(specs, state: State):
    """Build a queue from DEVICE[:OPTION] strings, or ask for it interactively."""
    queue = DeviceQueue()
    if specs:
        for spec in specs:
            text = str(spec).strip()
            device_text, separator, option_id = text.rpartition(":")
            if not separator:
                device_text, option_id = text, ""
            device = resolve(device_text)
            if device is None:
                ui.warning(
                    "No device matches %r in queue item %r. Known: %s."
                    % (device_text, spec, ", ".join(sorted(DEVICES)))
                )
                return None
            if option_id:
                option = device.option(option_id)
                if option is None:
                    ui.warning(
                        "Unknown target %r for %s. Choose one of: %s."
                        % (option_id, device.name, ", ".join(device.option_ids))
                    )
                    return None
            elif len(specs) == 1:
                option = choose_option(device, state, None)
            else:
                ui.warning(
                    "Queue item %r needs a target. Write %s:<target>."
                    % (spec, device.codename)
                )
                return None
            if option is None:
                return None
            queue.add(device, option)
        return queue

    while True:
        device = choose_device(None)
        if device is None:
            if not queue:
                return None
            break
        option = choose_option(device, state, None)
        if option is None:
            continue
        queue.add(device, option)
        ui.ok("Queued %d: %s - %s" % (len(queue), device.name, option.name))
        if not ui.confirm("Add another device to the queue?", default=True):
            break
    return queue if queue else None


def _print_queue(queue: DeviceQueue) -> None:
    ui.section("Device queue")
    ui.para(
        "%d device%s will be set up one at a time. Rebirth pauses before each "
        "device so the cable can be moved. Each one gets its own journal."
        % (len(queue), "" if len(queue) == 1 else "s")
    )
    rows = [
        [str(index), entry.device.name, entry.option.name, entry.device.codename]
        for index, entry in enumerate(queue, 1)
    ]
    ui.table(["#", "Device", "Target", "Codename"], rows)
    for index, entry in enumerate(queue, 1):
        if entry.option.risk:
            ui.warning("%d. %s: %s" % (index, entry.option.name, entry.option.risk))
    if any(entry.device.codename in ("checkers", "biscuit", "radar", "donut") for entry in queue):
        ui.warning(
            "A bootloader unlock rewrites the boot chain. Use a stable USB port "
            "and keep the device on its own power; do not unplug during a write."
        )
    ui.blank()
    ui.para(
        "At each swap, Rebirth reads the new USB serial and reuses the ordinary "
        "per-device journal. An identical model therefore cannot inherit another "
        "device's completed steps."
    )


def _queue_missing(queue: DeviceQueue):
    """Unique hard prerequisites across the whole queue."""
    missing = []
    seen = set()
    for entry in queue:
        for check in preflight.requirements_for(entry.device.codename, entry.option.id):
            if check.ok or check.key not in preflight.HARD_REQUIREMENTS:
                continue
            key = (check.key, check.name, check.install)
            if key in seen:
                continue
            seen.add(key)
            missing.append(check)
    return missing


def _queue_connect(queue: DeviceQueue, index: int):
    """Pause for a cable swap, then return the new serial (or None to skip).

    An empty string is a real result: the model is visible but it exposes no
    trusted USB serial, so it gets a separate in-memory journal for this run.
    """
    entry = queue.entries[index]
    previous = queue.entries[index - 1] if index else None
    while True:
        ui.rule("=")
        if previous is None:
            ui.title("Connect device %d of %d" % (index + 1, len(queue)))
            ui.para(
                "Unplug every other supported device, then connect %s for %s."
                % (entry.device.name, entry.option.name)
            )
        else:
            ui.title("Cable swap: device %d of %d" % (index + 1, len(queue)))
            ui.para(
                "Unplug %s, then connect %s for %s."
                % (previous.device.name, entry.device.name, entry.option.name)
            )
        ui.kv("Device", "%s  (%s)" % (entry.device.name, entry.device.codename))
        ui.kv("Target", entry.option.name)
        ui.kv("Way in", entry.device.transport)
        answer = ui.pause(
            "when %s is connected and ready" % entry.device.name,
            allow_skip=True,
        )
        if answer == "skip":
            return None

        if entry.device.codename == "kindle":
            ui.warning(
                "A Kindle mounts as a USB drive. Rebirth cannot read a trusted "
                "serial for it, so this slot's journal will last for this run "
                "only."
            )
            if ui.confirm(
                "Continue with the Kindle for slot %d?" % (index + 1),
                default=False,
            ):
                entry.serial = ""
                return ""
            continue

        try:
            serials = detect.tool_serials(entry.device.codename)
        except Exception as error:  # noqa: BLE001 - ask the user to retry
            ui.warning("Could not read the USB serial: %s" % error)
            serials = []

        if len(serials) > 1:
            ui.warning(
                "Rebirth sees %d matching devices: %s. Unplug all but the one "
                "that belongs in slot %d."
                % (len(serials), ", ".join(serials), index + 1)
            )
            continue

        if serials:
            serial = serials[0].strip()
            if not clean_serial(serial):
                ui.warning(
                    "The serial reported (%s) is a generic bootloader value. "
                    "Its journal will last for this run only." % serial
                )
                if ui.confirm(
                    "Continue with device %d without a saved journal?" % (index + 1),
                    default=False,
                ):
                    entry.serial = serial
                    return serial
                continue
            owner = queue.serial_owner(serial, exclude=index)
            if owner is not None:
                ui.warning(
                    "%s is already used by queue item %d. Connect a different "
                    "physical device; one journal cannot belong to two queue slots."
                    % (serial, owner + 1)
                )
                continue
            entry.serial = serial
            ui.ok("Device %d is %s." % (index + 1, serial))
            return serial

        # Some supported devices (Kindles, and adb over Wi-Fi) expose no
        # trustworthy USB serial. Allow them through only with a clear warning;
        # the session then uses its own in-memory journal.
        try:
            found = detect.detect()
        except Exception:
            found = []
        matching = [
            item
            for item in found
            if item.device is not None
            and item.device.codename == entry.device.codename
        ]
        if not matching:
            ui.warning(
                "Rebirth does not see %s yet. Check the data cable, power and "
                "USB debugging, then try again." % entry.device.name
            )
            if ui.confirm("Try the connection again?", default=True):
                continue
            return None
        if len(matching) > 1:
            ui.warning(
                "Rebirth sees more than one %s but cannot read their serials. "
                "Unplug all but the device for slot %d."
                % (entry.device.name, index + 1)
            )
            continue
        ui.warning(
            "%s is visible, but it exposes no trusted USB serial. Its journal "
            "will last for this run only and cannot resume later."
            % entry.device.name
        )
        if ui.confirm(
            "Continue with device %d without a saved journal?" % (index + 1),
            default=False,
        ):
            entry.serial = ""
            return ""


def _print_queue_summary(queue: DeviceQueue) -> bool:
    """Print the final PASS/FAIL table and return True when every slot passed."""
    ui.rule("=")
    ui.section("Queue summary")
    ui.table(
        ["#", "Device", "Target", "Journal", "Result"],
        queue.summary_rows(),
    )
    counts = queue.counts()
    ran = counts[PASSED] + counts[FAILED]
    pending = counts[PENDING] + counts[RUNNING]
    if queue.entries and counts[PASSED] == len(queue.entries):
        ui.ok("All %d device%s passed." % (len(queue.entries), "" if len(queue.entries) == 1 else "s"))
    else:
        ui.warning(
            "%d passed, %d failed, %d skipped, %d not run."
            % (counts[PASSED], counts[FAILED], counts[SKIPPED], pending)
        )
    for index, entry in enumerate(queue, 1):
        if entry.status == FAILED:
            ui.para(
                "  #%d %s: failed. Its serial-keyed journal is kept when one was "
                "available; reconnect that device and run it again to continue."
                % (index, entry.device.name)
            )
        elif entry.status == SKIPPED:
            ui.para("  #%d %s: skipped." % (index, entry.device.name))
    if ran == 0:
        ui.para("No device run was started.")
    ui.rule("=")
    return bool(queue.entries) and counts[PASSED] == len(queue.entries)


def cmd_queue(args) -> int:
    state = State()
    try:
        queue = _build_queue(getattr(args, "plans", []) or [], state)
    except ui.Quit:
        ui.blank()
        return 0
    if queue is None or not queue:
        ui.para("No queue was built.")
        return 1

    args.extra = {}
    assets = getattr(args, "assets", None) or os.path.join(data_dir(), "assets")
    os.makedirs(assets, exist_ok=True)

    missing = _queue_missing(queue)
    if missing:
        ui.section("Missing prerequisites")
        ui.table(
            ["", "Tool", "Install"],
            [["missing", check.name, check.install] for check in missing],
        )
        ui.blank()
        ui.para("Install those, open a new terminal, and start the queue again.")
        return 1

    _print_queue(queue)
    for note in state.notes:
        ui.warning(note)
    ui.blank()
    ui.para(
        "Keep the previous device unplugged until its run has fully stopped. "
        "A failed or skipped device does not stop the rest of the queue."
    )
    if not getattr(args, "yes", False):
        if not ui.confirm("Start the queue?", default=False):
            ui.para("Stopped before any device work.")
            return 1

    current = None
    try:
        for index, entry in enumerate(queue):
            current = index
            serial = _queue_connect(queue, index)
            if serial is None:
                queue.mark(index, SKIPPED, "No device was connected or the swap was skipped.")
                ui.warning("Skipped slot %d: %s." % (index + 1, entry.device.name))
                continue
            queue.mark(index, RUNNING, "", serial)
            ui.blank()
            ui.rule("=")
            ui.title("Queue device %d of %d: %s" % (index + 1, len(queue), entry.device.name))
            ui.kv("Target", entry.option.name)
            ui.kv("Journal", entry.journal_label)
            try:
                code = run_target(
                    entry.device,
                    entry.option,
                    args,
                    serial=serial,
                    queue_run=True,
                )
            except (ui.Quit, KeyboardInterrupt):
                raise
            except Exception as error:  # noqa: BLE001 - one slot must not stop the queue
                ui.warning("Device %d stopped with an error: %s" % (index + 1, error))
                code = 1
            if code == 0:
                queue.mark(index, PASSED)
                ui.ok("Device %d passed: %s." % (index + 1, entry.device.name))
            else:
                queue.mark(index, FAILED, "The run stopped; see the output above.")
                ui.warning("Device %d failed: %s." % (index + 1, entry.device.name))
    except (ui.Quit, KeyboardInterrupt):
        if current is not None:
            entry = queue.entries[current]
            if entry.status in (PENDING, RUNNING):
                queue.mark(current, SKIPPED, "The queue was stopped by you.")
        ui.blank()
        ui.para("Queue stopped. The summary below covers every slot.")
    finally:
        ui.close_log()

    return 0 if _print_queue_summary(queue) else 1


def cmd_unlock(args) -> int:
    dry_run = bool(getattr(args, "dry_run", False))
    found = [] if dry_run else detect.detect()
    if getattr(args, "device", None):
        device = resolve(args.device)
        if device is None:
            ui.warning(
                "No device matches %r. Known devices: %s."
                % (args.device, _known_devices())
            )
            return 2
    else:
        # Auto: use the only supported device on USB, otherwise ask.
        supported = [item for item in found if item.device]
        unique = []
        for item in supported:
            if item.device not in unique:
                unique.append(item.device)
        if len(unique) == 1:
            device = unique[0]
            ui.ok("Detected %s (%s)." % (device.name, device.codename))
        elif len(unique) > 1:
            ui.para("More than one supported Amazon device is connected. Pick one.")
            device = choose_device(None)
        else:
            ui.warning("No supported Amazon device detected. Pick the model by hand.")
            device = choose_device(None)
        if device is None:
            return 1

    requested = getattr(args, "serial", None)
    if requested:
        serial = serial_token(requested)
        if not serial:
            ui.warning(
                "That serial is not a safe adb or fastboot target: %r" % requested
            )
            return 2
        if not dry_run:
            targets = detect.targets_for(device.codename, found)
            if targets and not any(
                serials_match(item.serial, serial) for item in targets
            ):
                ui.danger(
                    "No %s with serial %s answers adb or fastboot right now."
                    % (device.name, serial)
                )
                ui.para("Check the serial or reconnect the device. Nothing was run.")
                return 1
    else:
        targets = [] if dry_run else detect.targets_for(device.codename, found)
        if len(targets) > 1:
            ui.section("More than one matching device")
            ui.danger(
                "Rebirth sees %d %s devices." % (len(targets), device.name)
            )
            for item in targets:
                ui.para("  - " + detect.summarise(item))
            ui.para(
                "Pass --serial <serial> to choose the exact device. Rebirth will "
                "not guess which device receives the commands. Nothing was run."
            )
            return 1
        serial = targets[0].serial if targets else ""
    serial_arg = serial if (serial or requested or dry_run) else None

    state = State()
    option = choose_option(
        device, state, getattr(args, "option", None), serial=serial
    )
    if option is None:
        return 1

    if device.codename in ("checkers", "crown", "cronos", "trona") and not args.yes:
        build = None
        try:
            if device.codename == "trona":
                from .methods import amonet_trona

                build = amonet_trona.read_build(serial)
            else:
                from .methods import checkers as checkers_method

                build = checkers_method.read_build(serial)
        except Exception:
            build = None
        if build is not None:
            level, message = firmware_verdict(device, build)
            if level == "blocked":
                ui.danger(message)
                ui.para("Refusing to run. Nothing was written.")
                return 1
            ui.info(message)

    return run_target(device, option, args, dry_run=dry_run, serial=serial_arg)


def cmd_guide(args) -> int:
    device = resolve(args.device)
    if device is None:
        ui.warning(
            "No device matches %r. Known devices: %s." % (args.device, _known_devices())
        )
        return 2
    option = device.option(args.option) if args.option else device.options[0]
    if option is None:
        ui.warning("Unknown option. Choose one of: %s" % ", ".join(device.option_ids))
        return 2
    args.yes = True
    args.restart = False
    args.extra = {}
    return run_target(device, option, args, dry_run=True)


def cmd_card(args) -> int:
    device = resolve(args.device)
    if device is None:
        ui.warning(
            "No device matches %r. Known devices: %s." % (args.device, _known_devices())
        )
        return 2
    print_card(device)
    return 0


def cmd_modes(args) -> int:
    device = resolve(args.device)
    if device is None:
        ui.warning(
            "No device matches %r. Known devices: %s." % (args.device, _known_devices())
        )
        return 2
    ui.section("%s - boot modes" % device.name)
    print_modes(device)
    return 0


def cmd_search(args) -> int:
    from . import wiki

    query = " ".join(getattr(args, "query", []) or [])
    matched = wiki.search_devices(query)
    if not matched:
        ui.warning("No device matches %r. Try `rebirth list`." % query)
        return 1
    ui.section("Wiki search: %s" % query)
    for device in matched:
        ui.para(wiki.text_card(device))
        ui.blank()
    ui.para("%d device(s) matched." % len(matched))
    return 0


def print_bundle(bundle) -> None:
    ui.section("Diagnostics bundle")
    ui.kv("File", bundle.path)
    ui.kv("Size", diagnostics.human_size(bundle.size))
    ui.blank()
    for entry in bundle.entries:
        ui.bullet(entry)
    ui.blank()
    ui.warning(
        "Review it before sharing: logs include device serials and your user name."
    )


def cmd_diagnostics(args) -> int:
    try:
        bundle = diagnostics.create_bundle(
            getattr(args, "out", None), assets=getattr(args, "assets", None)
        )
    except OSError as error:
        ui.warning("Could not write the diagnostics bundle: %s" % error)
        return 1
    print_bundle(bundle)
    return 0


def _point_modules():
    return (("checkers", restorepoint), ("karat", karatbackup))


def _point_label(codename: str) -> str:
    """Catalogue name for a restore point's device, never one hardcoded model."""
    device = DEVICES.get(codename)
    return device.name if device is not None else codename


def _all_points(assets: str):
    """Every restore point in the workspace, newest first, with its device."""
    found = []
    for codename, module in _point_modules():
        for point in module.list_points(os.path.join(assets, codename)):
            found.append((codename, point))
    found.sort(
        key=lambda item: str(item[1]["manifest"].get("created", "")), reverse=True
    )
    return found


def _pick_point(points, name):
    if name:
        for codename, point in points:
            if name in (point["name"], os.path.basename(point["path"])):
                return codename, point
        known = ", ".join(point["name"] for _codename, point in points) or "none"
        raise Stop("No restore point is named %r." % name, "Known points: " + known)
    complete = [item for item in points if not item[1]["problems"]]
    if not complete:
        if not points:
            raise Stop(
                "There is no restore point on this PC yet.",
                "Both plans make one before they change anything: the Show 5 "
                "LineageOS target, and the Fire TV Stick 4K target.",
            )
        newest = points[0][1]
        raise Stop(
            "Every restore point in this workspace is incomplete.",
            "Newest: %s. Its problems: %s"
            % (newest["name"], "; ".join(newest["problems"][:4]) or "unknown"),
        )
    return complete[0]


def cmd_restore_point(args) -> int:
    """List, verify, or restore a TWRP restore point kept on this PC."""
    assets = getattr(args, "assets", None) or os.path.join(data_dir(), "assets")
    points = _all_points(assets)
    try:
        if args.verify is not None:
            codename, point = _pick_point(points, args.verify or None)
            module = dict(_point_modules())[codename]
            ui.section("Restore point: %s" % point["name"])
            ui.kv("Device", _point_label(codename))
            ui.kv("Folder", point["path"])
            problems = module.verify_point(point["path"], deep=True)
            if problems:
                ui.danger("This restore point is not intact.")
                for problem in problems:
                    ui.bullet(problem)
                ui.blank()
                ui.para(
                    "Do not restore it. Flash the stock firmware for this device "
                    "in TWRP, or recover a copy you kept."
                )
                return 1
            manifest = point["manifest"]
            count = len(manifest.get("files") or manifest.get("partitions") or [])
            ui.ok(
                "Every file matches manifest.json: %d files, %s."
                % (
                    count,
                    restorepoint.human_size(int(manifest.get("total_bytes", 0))),
                )
            )
            return 0

        if args.restore is not None:
            codename, point = _pick_point(points, args.restore or None)
            manifest = point["manifest"]
            ui.section("Restore point: %s" % point["name"])
            ui.kv("Created", manifest.get("created", "unknown"))
            ui.kv(
                "Device",
                "%s, serial %s, TWRP %s"
                % (
                    _point_label(codename),
                    manifest.get("serial", "unknown"),
                    manifest.get("twrp", "unknown"),
                ),
            )
            if codename == "karat":
                ui.kv(
                    "Contents",
                    "boot, system and vendor images, %s"
                    % restorepoint.human_size(int(manifest.get("total_bytes", 0))),
                )
            else:
                ui.kv(
                    "Contents",
                    "system and boot, %s"
                    % restorepoint.human_size(int(manifest.get("total_bytes", 0))),
                )
            ui.kv("Folder", point["path"])
            ui.blank()
            if codename == "karat":
                ui.warning(
                    "This writes boot, system and vendor back over the Stick. User "
                    "data is not in the point and is not restored."
                )
            else:
                ui.warning(
                    "This writes Fire OS system and boot back over the Show. User "
                    "data is not in the backup and is not restored."
                )
            if not getattr(args, "yes", False):
                if not ui.confirm("Restore it now?", default=False):
                    ui.para("Nothing was written.")
                    return 1
            module = dict(_point_modules())[codename]
            module.restore(
                point["path"],
                emit=ui.info,
                reboot=not getattr(args, "no_reboot", False),
            )
            ui.blank()
            ui.ok("Restore finished.")
            return 0

        ui.section("Restore points on this PC")
        if not points:
            ui.para(
                "No restore points yet. Each plan makes one before it changes the "
                "device: the Show 5 LineageOS target, and the Fire TV Stick 4K "
                "target."
            )
            for codename, module in _point_modules():
                ui.bullet(
                    "%s: %s"
                    % (
                        _point_label(codename),
                        module.points_dir(os.path.join(assets, codename)),
                    )
                )
            return 0
        rows = []
        for codename, point in points:
            manifest = point["manifest"]
            state = "ready" if not point["problems"] else "INCOMPLETE"
            rows.append(
                [
                    point["name"],
                    _point_label(codename),
                    manifest.get("created", "-"),
                    manifest.get("twrp", "-"),
                    restorepoint.human_size(int(manifest.get("total_bytes", 0))),
                    state,
                ]
            )
        ui.table(["Name", "Device", "Created", "TWRP", "Size", "State"], rows)
        ui.blank()
        for codename, module in _point_modules():
            ui.bullet(
                "%s: %s"
                % (
                    _point_label(codename),
                    module.points_dir(os.path.join(assets, codename)),
                )
            )
        ui.para("Verify one: rebirth restore-point --verify NAME")
        ui.para("Restore one: rebirth restore-point --restore NAME")
        return 0
    except Stop as error:
        ui.blank()
        ui.danger(error.message)
        if error.hint:
            ui.blank()
            ui.para(error.hint)
        return 1


def cmd_recover(args=None) -> int:
    """Print the read-only recovery guide; never touches the device."""
    report = recovery.build_report()
    ui.section("Recovery guide")
    ui.preformatted(report.text, indent=2)
    return 0


def cmd_doctor(args) -> int:
    if getattr(args, "topic", None) == "drivers":
        if getattr(args, "install", False):
            preflight.print_drivers()
            ui.blank()
            ui.warning(
                "This installs drivers and changes PATH. Windows will ask for "
                "Administrator, and a separate window shows the progress."
            )
            if not ui.confirm("Install the missing pieces now?", default=True):
                ui.para("Nothing was installed.")
                return 0
            code = drivers.install(emit=ui.info)
            ui.blank()
            if code == 0:
                ui.ok("Driver setup finished. Open a new terminal so PATH is fresh.")
            else:
                ui.warning("The setup did not finish cleanly (exit %d)." % code)
            preflight.print_drivers()
            return code
        preflight.print_drivers()
        return 0
    preflight.print_report()
    ui.blank()
    ui.section("Physical check for these two")
    ui.preformatted(guides.DOT2_CARD, indent=2)
    ui.preformatted(guides.SHOW5_CARD, indent=2)
    ui.preformatted(guides.CABLE_NOTE, indent=2)
    return 0


# --------------------------------------------------------------------------- interactive

def interactive() -> int:
    ui.banner()
    ui.para(
        "Echo speakers and displays unlock over micro-USB through amonet, "
        "firebreak or fastbrick. Kindles use software jailbreaks routed by "
        "firmware, with no bootloader work and no soldering. Fire tablets and "
        "Fire TV use the ADB and unlock routes in the device list."
    )
    ui.warning("Keep the device offline until it is unlocked. An OTA can close the hole.")

    while True:
        ui.blank()
        ui.rule("=")
        ui.title("What now?")
        items = [
            "Set up a device (detect, pick, run)",
            "Set up several devices in one run (queue)",
            "Show what is plugged in",
            "Device cards and firmware options",
            "Doctor: adb, fastboot, uv, drivers",
            "Recovery guide (read-only)",
            "Sources and credits",
            "Save a diagnostics bundle (one ZIP for support)",
            "Where files and logs live",
        ]
        index = ui.choose(items, prompt="Choice")
        if index is None:
            return 0

        if index == 0:
            device = choose_device(None)
            if device is None:
                continue
            print_card(device)
            option = choose_option(device, State(), None)
            if option is None:
                continue
            print_option_detail(device, option)
            class _Args:
                pass

            args = _Args()
            args.device = device.codename
            args.option = option.id
            args.yes = False
            args.dry_run = False
            args.restart = False
            args.assets = None
            args.extra = {}
            run_target(device, option, args, dry_run=False)

        elif index == 1:
            class _QueueArgs:
                pass

            queue_args = _QueueArgs()
            queue_args.plans = []
            queue_args.yes = False
            queue_args.assets = None
            cmd_queue(queue_args)

        elif index == 2:
            print_detections(detect.detect())

        elif index == 3:
            for device in all_devices():
                print_card(device)

        elif index == 4:
            preflight.print_report()

        elif index == 5:
            cmd_recover()

        elif index == 6:
            print_sources()

        elif index == 7:
            try:
                bundle = diagnostics.create_bundle()
            except OSError as error:
                ui.warning("Could not write the diagnostics bundle: %s" % error)
            else:
                print_bundle(bundle)

        elif index == 8:
            ui.section("Workspace")
            ui.kv("Assets", os.path.join(data_dir(), "assets"))
            ui.kv("Logs", os.path.join(data_dir(), "assets", "logs"))
            ui.kv("Journal", os.path.join(data_dir(), "state.json"))
            ui.blank()
            ui.para("Set REBIRTH_HOME to move all of it somewhere else.")


def print_option_detail(device: Device, option: FirmwareOption) -> None:
    ui.section(option.name)
    ui.para(option.detail)
    if option.risk:
        ui.warning(option.risk)
    if option.needs:
        ui.blank()
        ui.info("You will need: " + ", ".join(option.needs))


# --------------------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rebirth",
        description=(
            "Rebirth - unlock and debloat Amazon Echo, Kindle, Fire tablet and "
            "Fire TV devices. Windows first; macOS and Linux use the same "
            "commands."
        ),
    )
    parser.add_argument("--version", action="version", version="%s %s" % (__app_name__, __version__))
    parser.add_argument("--no-color", action="store_true", help="disable ANSI colour")
    parser.add_argument(
        "--assets",
        default=None,
        help="override the asset folder (default: <data dir>/assets)",
    )

    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", help="list supported devices")
    search = sub.add_parser(
        "search", help="search the device specification wiki by name, model or codename"
    )
    search.add_argument("query", nargs="+", help="words to match, e.g. KFONWI or 'fire hd 8'")
    sub.add_parser("detect", help="show what is on USB right now")
    sub.add_parser("sources", help="upstream projects, threads and credits")

    card = sub.add_parser("card", help="show one device card")
    card.add_argument("device")

    guide = sub.add_parser("guide", help="print the full plan for a device without changing anything")
    guide.add_argument("device")
    guide.add_argument("--option", default=None, help="firmware option id")

    modes_cmd = sub.add_parser(
        "modes", help="how to put a device into fastboot, TWRP, the bootrom and the rest"
    )
    modes_cmd.add_argument("device")

    unlock = sub.add_parser("unlock", help="run the unlock for a device")
    unlock.add_argument(
        "device", nargs="?", default=None, help="device codename; see `rebirth list`"
    )
    unlock.add_argument("--option", default=None, help="firmware option id")
    unlock.add_argument(
        "--serial",
        default=None,
        help="target this exact adb/fastboot serial, e.g. POSTMARKETOS or 192.168.1.20:5555",
    )
    unlock.add_argument("-y", "--yes", action="store_true", help="do not pause between steps")
    unlock.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    unlock.add_argument(
        "--restart",
        action="store_true",
        help="ignore saved steps for this target on this run",
    )
    unlock.add_argument("--rom", default=None, help="path to the LineageOS ZIP (checkers)")
    unlock.add_argument("--gapps", default=None, help="path to the MindTheGapps ZIP (checkers)")
    unlock.add_argument("--pmos", default=None, help="postmarketOS install ZIP (biscuit)")
    unlock.add_argument("--pmos-backup", default=None, help="amazon-biscuit-backup.zip (biscuit)")
    unlock.add_argument("--pmos-stock", default=None, help="amazon-biscuit-stock-restore.zip (biscuit)")
    unlock.add_argument(
        "--pmos-backup-dir",
        default=None,
        help="existing biscuit-backup/<serial> folder for postmarketos-stock (biscuit)",
    )
    unlock.add_argument("--fireos", default=None, help="Fire OS 6 update .bin (biscuit)")

    queue_cmd = sub.add_parser(
        "queue",
        help="set up several devices in one run, with one journal per device",
    )
    queue_cmd.add_argument(
        "plans",
        nargs="*",
        metavar="DEVICE:TARGET",
        help="repeat one per device, e.g. firetablet:debloat firetv:debloat",
    )
    queue_cmd.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="do not confirm or pause between steps; cable swaps still pause",
    )

    sub.add_parser(
        "recover",
        help="read-only recovery guide from USB/adb/fastboot and the last journal step",
    )

    doctor = sub.add_parser("doctor", help="check the host and print driver instructions")
    doctor.add_argument("topic", nargs="?", default=None, help="'drivers' for the Windows block")
    doctor.add_argument(
        "--install",
        action="store_true",
        help="install the missing Windows driver pieces (Administrator)",
    )

    bundle = sub.add_parser(
        "diagnostics", help="zip the logs, doctor output, USB inventory and journal"
    )
    bundle.add_argument(
        "--out",
        default=None,
        help="file or folder for the ZIP (default: Downloads)",
    )

    restore_point = sub.add_parser(
        "restore-point",
        help="list, verify or restore a TWRP restore point on this PC",
    )
    restore_point.add_argument(
        "--verify",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="check the PC copy against its manifest (default: newest)",
    )
    restore_point.add_argument(
        "--restore",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="push the point back and restore it through TWRP (default: newest)",
    )
    restore_point.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="do not ask before restoring",
    )
    restore_point.add_argument(
        "--no-reboot",
        action="store_true",
        help="leave the device in TWRP after restoring",
    )

    desktop = sub.add_parser("gui", help="open the click-through desktop app")
    desktop.add_argument("--device", default=None, help="start with this device selected")
    desktop.add_argument("--option", default=None, help="start with this firmware target selected")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "no_color", False):
        ui.set_color(False)

    if not getattr(args, "command", None):
        try:
            return interactive()
        except ui.Quit:
            ui.blank()
            return 0

    if args.command == "list":
        print_all_devices()
        return 0
    if args.command == "detect":
        print_detections(detect.detect())
        return 0
    if args.command == "sources":
        print_sources()
        return 0
    if args.command == "search":
        return cmd_search(args)
    if args.command == "card":
        return cmd_card(args)
    if args.command == "modes":
        return cmd_modes(args)
    if args.command == "guide":
        return cmd_guide(args)
    if args.command == "recover":
        return cmd_recover(args)
    if args.command == "doctor":
        return cmd_doctor(args)
    if args.command == "diagnostics":
        return cmd_diagnostics(args)
    if args.command == "restore-point":
        return cmd_restore_point(args)
    if args.command == "queue":
        try:
            return cmd_queue(args)
        except ui.Quit:
            ui.blank()
            return 0
    if args.command == "gui":
        from .gui import main as gui_main

        argv = []
        if getattr(args, "device", None):
            argv += ["--device", args.device]
        if getattr(args, "option", None):
            argv += ["--option", args.option]
        if getattr(args, "assets", None):
            argv += ["--assets", args.assets]
        return gui_main(argv)
    if args.command == "unlock":
        args.extra = {}
        if getattr(args, "rom", None):
            args.extra["rom"] = args.rom
        if getattr(args, "gapps", None):
            args.extra["gapps"] = args.gapps
        for key, value in (
            ("pmos", getattr(args, "pmos", None)),
            ("pmos_backup", getattr(args, "pmos_backup", None)),
            ("pmos_stock", getattr(args, "pmos_stock", None)),
            ("pmos_backup_dir", getattr(args, "pmos_backup_dir", None)),
            ("fireos", getattr(args, "fireos", None)),
        ):
            if value:
                args.extra[key] = value
        try:
            return cmd_unlock(args)
        except ui.Quit:
            ui.blank()
            return 0

    parser.print_help()
    return 2
