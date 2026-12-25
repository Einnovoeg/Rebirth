"""Start every plan from the boot mode the device is in right now.

A device that is already in TWRP, in sideload, in stock recovery, in stock
fastboot or in amonet's hacked fastboot has already passed some of the plan's
steps. Starting at step 1 and failing each gate in turn is both confusing and
slow. This module reads the live USB mode for the selected device, decides
which earlier steps the mode proves are already done, and names the first step
that can run from there.

The rules are deliberately conservative:

  * TWRP or hacked fastboot proves the unlock is already installed. For a
    plan that starts with an unlock, the pre-unlock steps and the unlock step
    itself are marked complete, and the plan lands on its first recovery or
    fastboot step.
  * A stock bootloader (stock fastboot, stock recovery) does not prove an
    unlock. A Show already in stock fastboot skips only the button gesture and
    the "put it in fastboot" steps; the build check, drivers and amonet package
    still run before fastbrick.
  * A normal boot (Fire OS) changes nothing, so the plan starts at step 1.
  * BootROM and preloader are used by the unlock step itself, so they change
    nothing either.

Nothing here writes to a device. It only returns step ids for the caller to
mark in the journal, plus a short note for the log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Set

from . import detect
from .catalog import Device, FirmwareOption
from .runner import Context, Step
from .state import serials_match

# Mode names used in notes and by the desktop app.
MODE_NAMES = {
    "twrp": "TWRP recovery",
    "sideload": "TWRP sideload",
    "stock-recovery": "stock recovery",
    "hacked-fastboot": "hacked fastboot",
    "stock-fastboot": "stock fastboot",
    "bootrom": "BootROM",
    "preloader": "preloader",
    "normal": "Fire OS normal boot",
}


@dataclass
class Landing:
    """Where a plan starts from the live boot mode."""

    mode: str
    mode_name: str
    skip_ids: List[str] = field(default_factory=list)
    reset_ids: List[str] = field(default_factory=list)
    note: str = ""


def _family(codename: str) -> str:
    """Group devices by the plan builder that owns their steps."""
    if codename in ("biscuit", "radar", "donut", "rook"):
        return "firebreak-echo"
    if codename == "trona":
        return "trona"
    if codename == "karat":
        return "karat"
    if codename in ("checkers", "crown", "cronos"):
        return "show"
    from .methods import fire_guide, fire_unlock

    if codename in fire_unlock.PROFILES:
        return "fire-unlock"
    if codename in fire_guide.PROFILES:
        return "fire-guide"
    return "other"


def _fastboot_mode(device: Device, item: detect.Detected) -> str:
    """Classify a live fastboot entry for this device."""
    if item.fastboot_kind in ("hacked", "stock"):
        return "hacked-fastboot" if item.fastboot_kind == "hacked" else "stock-fastboot"
    if (item.vid_pid or "").upper() in detect.HACKED_FASTBOOT_IDS:
        return "hacked-fastboot"
    family = _family(device.codename)
    # These devices have no stock fastboot interface at all: any fastboot they
    # show is the unlocked bootloader from amonet/kaeru.
    if family in ("fire-unlock", "trona", "karat", "fire-guide"):
        return "hacked-fastboot"
    # Echo Show and Firebreak Echoes use stock fastboot before the unlock.
    return "stock-fastboot"


def current_mode(
    device: Device,
    serial: str = "",
    found: Optional[List[detect.Detected]] = None,
) -> str:
    """Return the live boot mode for this device, or \"\" when unknown.

    Only the selected device counts: when a serial is given, entries with a
    different serial are ignored so another device on the hub cannot make the
    plan skip steps. The order picks the most specific mode when the same
    device exposes more than one USB interface.
    """
    if found is None:
        try:
            found = detect.detect()
        except Exception:  # noqa: BLE001 - detection must not stop a plan
            found = []
    items = [
        item
        for item in found
        if item.device is not None and item.device.codename == device.codename
    ]
    if serial:
        matched = [item for item in items if serials_match(item.serial, serial)]
        if matched:
            items = matched
    modes: Set[str] = set()
    for item in items:
        if item.kind == "adb":
            if item.state == "recovery":
                modes.add("twrp" if item.recovery_name == "twrp" else "stock-recovery")
            elif item.state == "sideload":
                modes.add("sideload")
            elif item.state == "device":
                modes.add("normal")
        elif item.kind == "fastboot":
            modes.add(_fastboot_mode(device, item))
        elif item.kind in ("bootrom", "preloader"):
            modes.add(item.kind)
    for candidate in (
        "twrp",
        "sideload",
        "hacked-fastboot",
        "stock-fastboot",
        "stock-recovery",
        "bootrom",
        "preloader",
        "normal",
    ):
        if candidate in modes:
            return candidate
    return ""


def _upto(ids: List[str], target: str) -> List[str]:
    """Every step id up to and including target, or [] when target is absent."""
    if target not in ids:
        return []
    return ids[: ids.index(target) + 1]


def _before(ids: List[str], target: str) -> List[str]:
    """Every step id before target, or [] when target is absent."""
    if target not in ids:
        return []
    return ids[: ids.index(target)]


def _named(ids: List[str], *names: str) -> List[str]:
    """The listed ids that exist in this plan."""
    wanted = set(names)
    return [step_id for step_id in ids if step_id in wanted]


def _title_for(steps: List[Step], skip_ids: Set[str]) -> str:
    """Title of the first step that can run after the skip list."""
    for step in steps:
        if step.id not in skip_ids:
            return step.title
    return ""


def _firebreak_echo_skip(
    option_id: str,
    ids: List[str],
    mode: str,
    ctx: Optional[Context],
    reset_ids: List[str],
) -> Optional[List[str]]:
    """Skip rules for biscuit, radar, donut and rook.

    In TWRP the unlock is already installed, so the firebreak unlock step and
    everything before it are complete. Which post-unlock step comes first
    depends on the target: the postmarketOS install starts at its TWRP check,
    Magisk starts at the flash, EchoMuse at its unlock check, and plain Fire OS
    targets at their root check.
    """
    if mode in ("twrp", "sideload"):
        if option_id == "postmarketos":
            # Do not skip the unlock step on a chain that is not proven amonet
            # v2: the unlock gate refuses amonet v1 and gives the way forward.
            if ctx is None:
                return None
            from .methods import biscuit

            try:
                if not biscuit.twrp_amonet_v2(ctx):
                    return None
            except Exception:  # noqa: BLE001 - fall back to the gate
                return None
            return _named(ids, "modes", "offline") + _upto(ids, "pmos-unlock")
        if option_id == "echomuse":
            return _named(ids, "modes", "offline")
        if option_id in ("postmarketos-reinstall", "postmarketos-stock"):
            return _named(ids, "modes")
        if option_id == "magisk":
            # The Magisk plan checks root right after unlock, then reboots to
            # TWRP for the flash. In TWRP both of those are already behind us.
            return _upto(ids, "unlock") + _named(ids, "verify", "magisk-twrp")
        if option_id == "stock":
            # firebreak stock is the restore itself; keep its erase confirmation
            # (stock-safety), so only the preparation steps before it are done.
            return _named(ids, "modes", "offline", "runner", "drivers", "drivers-install")
        # fireos6, fireos5 and factory-reset: firebreak unlock is done, so
        # only the root check remains in this plan.
        return _upto(ids, "unlock")
    if mode == "hacked-fastboot":
        if option_id == "postmarketos":
            return _upto(ids, "pmos-unlock")
        if option_id == "echomuse":
            return _named(ids, "modes", "offline")
        if option_id == "magisk":
            return _upto(ids, "unlock") + _named(ids, "verify")
        if option_id == "postmarketos-stock":
            return _named(ids, "modes")
        if option_id == "stock":
            # Keep the erase confirmation before firebreak stock runs.
            return _named(ids, "modes", "offline", "runner", "drivers", "drivers-install")
        return _upto(ids, "unlock")
    if mode == "stock-fastboot":
        return _named(ids, "modes", "offline")
    return None


def landing(
    device: Device,
    option: FirmwareOption,
    steps: List[Step],
    serial: str = "",
    found: Optional[List[detect.Detected]] = None,
    ctx: Optional[Context] = None,
) -> Optional[Landing]:
    """Return the mode-aware start for one plan, or None for no change.

    The caller marks ``skip_ids`` done (and clears ``reset_ids``), then jumps
    to the first step that is not done. ``ctx`` is optional and only used for
    the Dot's amonet v2 TWRP probe; without it that one case stays on the
    unlock gate instead of guessing.
    """
    mode = current_mode(device, serial=serial, found=found)
    if mode in ("", "normal", "stock-recovery", "bootrom", "preloader"):
        return None
    ids = [step.id for step in steps]
    family = _family(device.codename)
    skip: Optional[List[str]] = None
    reset_ids: List[str] = []
    mode_name = MODE_NAMES.get(mode, mode)
    extra_note = ""

    if family == "firebreak-echo":
        skip = _firebreak_echo_skip(option.id, ids, mode, ctx, reset_ids)
        if mode in ("twrp", "sideload") and option.id in (
            "fireos6",
            "fireos5",
            "factory-reset",
        ):
            extra_note = (
                " To flash a new system from here, choose postmarketOS or Magisk."
            )
    elif family == "fire-unlock":
        if option.id == "root":
            skip = None
        elif mode in ("twrp", "sideload"):
            skip = _upto(ids, "unlock") if option.id != "lineageos" else _before(ids, "twrp")
        elif mode == "hacked-fastboot":
            if option.id == "lineageos" and "flash-recovery" in ids:
                skip = _before(ids, "flash-recovery")
                if "flash-recovery" in ids:
                    reset_ids.append("flash-recovery")
            else:
                skip = _upto(ids, "unlock")
    elif family == "trona":
        if option.id == "root":
            skip = None
        elif mode in ("twrp", "sideload"):
            skip = _before(ids, "twrp-verify") if "twrp-verify" in ids else _upto(ids, "unlock")
        elif mode == "hacked-fastboot":
            if option.id == "lineageos" and "flash-recovery" in ids:
                skip = _before(ids, "flash-recovery")
                reset_ids.append("flash-recovery")
            elif option.id == "unlock" and "unlock" in ids:
                skip = _upto(ids, "unlock")
    elif family == "karat":
        if option.id == "unlock":
            skip = _upto(ids, "karat-unlock") if mode in (
                "twrp",
                "sideload",
                "hacked-fastboot",
            ) else None
    elif family == "show":
        if mode == "stock-fastboot":
            # The Show is already in stock fastboot. Only the button gestures
            # are behind it; keep the build check, drivers, amonet package and
            # fastboot check so fastbrick has everything it needs.
            skip = _named(ids, "offline", "modes", "fastboot-mode")
        elif option.id in ("lineageos", "twrp-only", "restore-stock"):
            if mode in ("twrp", "sideload"):
                skip = _before(ids, "twrp-verify") if "twrp-verify" in ids else _upto(ids, "fastbrick")
            elif mode == "hacked-fastboot":
                skip = _upto(ids, "fastbrick")
        elif option.id == "rooted-stock":
            if mode in ("twrp", "sideload"):
                skip = _before(ids, "twrp-verify") if "twrp-verify" in ids else _upto(ids, "fastbrick")
            elif mode == "hacked-fastboot":
                # Bootloader unlocked. Skip the unlock, the TWRP check (not in
                # TWRP now) and the button step; land on boot-root download or
                # straight at fastboot-flags when that image is already there.
                skip = _upto(ids, "twrp-verify") + _named(ids, "hacked-fastboot")
                if "bootroot" in ids:
                    skip = [step_id for step_id in skip if step_id != "bootroot"]
    elif family == "fire-guide":
        if option.id == "linux-unlock" and mode in ("twrp", "sideload", "hacked-fastboot"):
            # The BootROM stage is done. Land on the TWRP check: from hacked
            # fastboot it explains the button to reach TWRP, and in TWRP the
            # gate passes at once.
            skip = _upto(ids, "linux-bootrom") if "linux-bootrom" in ids else None

    if skip is None:
        return None

    skip = list(dict.fromkeys(skip))
    skip = [step_id for step_id in skip if step_id in ids]
    skip_set = set(skip)
    next_title = _title_for(steps, skip_set)
    if not next_title:
        return None
    next_title = _title_for(steps, skip_set)
    note = (
        "Device is in %s. Rebirth marked %d earlier step%s complete and "
        "starts at: %s.%s"
        % (mode_name, len(skip), "" if len(skip) == 1 else "s", next_title, extra_note)
    )
    return Landing(
        mode=mode,
        mode_name=mode_name,
        skip_ids=skip,
        reset_ids=[step_id for step_id in reset_ids if step_id in ids],
        note=note,
    )
