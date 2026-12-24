"""Echo (2nd Generation) and Echo Dot (3rd Generation) - firebreak routes.

Both devices are MediaTek Echoes that firebreak unlocks over the micro-USB port:
radar through amonet-radar, donut through kamakiri-donut. The plan is the same
shape as the Dot 2's, with the device-specific button hold and warning text
filled in from the catalogue.

No exploit code lives here. firebreak is run from PyPI with uvx, exactly as its
README describes, and this module only sequences it and checks the result.
"""

from __future__ import annotations

import os
from typing import List, Optional

from .. import detect, drivers, guides, modes, preflight
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from . import biscuit

FIREBREAK = biscuit.FIREBREAK


def target_for(option: FirmwareOption) -> str:
    if option.id == "stock":
        return "stock"
    if option.id == "factory-reset":
        return "unlock fireos6 --factory-reset"
    if option.id == "fireos5":
        return "unlock fireos5"
    return "unlock"


def _command(ctx: Context) -> List[str]:
    command = biscuit._firebreak_command(target_for(ctx.option))
    if command is None:
        pip = "py -3" if os.name == "nt" else "python3"
        raise Stop(
            "firebreak is not installed.",
            "Install uv (%s) or firebreak (%s -m pip install --user firebreak), "
            "then run this step again."
            % (preflight.install_uv_hint(), pip),
        )
    return command


def _modes_step(device: Device) -> Step:
    return Step(
        id="modes",
        title="The modes this %s uses" % device.name,
        what="There is no screen, so the light ring and the buttons are the only status display.",
        why=(
            "Every route into this device is a button held while power is applied. "
            "firebreak asks for the right one at the right time, and knowing what "
            "each ring colour means is what turns a stuck run into a two-second fix."
        ),
        do="Nothing yet. Read the table, then use it whenever a step asks for a button.",
        diagram=modes.card(device),
        expect="You know which button reaches TWRP and which one reaches the bootrom.",
        risk="None.",
        source=FIREBREAK,
        note="`rebirth detect` names the mode the device is in right now.",
    )


def _offline_step(device: Device) -> Step:
    return Step(
        id="offline",
        title="Keep the %s offline for now" % device.name,
        what="Do not connect it to Wi-Fi or register it until the install is finished.",
        why=(
            "firebreak reads the bootloader and picks a route that matches it, so "
            "there is no single build to avoid. Updates still add risk for no "
            "benefit, and an unregistered device is easier to reset if a step stops."
        ),
        do="Leave it unplugged from the mains until the next step asks for it.",
        expect="The device has no network and no pending setup.",
        risk="Low, but an update during an unlock is a needless variable.",
        source=FIREBREAK,
        manual=True,
    )


def _runner_step() -> Step:
    return Step(
        id="runner",
        title="Make sure firebreak can run",
        what="Check for uv (or a firebreak install) and offer to install it.",
        why=(
            "firebreak is distributed on PyPI. `uvx --managed-python` runs the "
            "latest release without touching your Python, which matters on "
            "Windows: the Microsoft Store Python keeps files where adb, fastboot "
            "and the bootrom cannot see them."
        ),
        do="Nothing if uv is present. Otherwise Rebirth offers to install it with winget.",
        expect="`uvx --version` or `python -m firebreak --help` works.",
        risk="Installing a tool changes your machine, so it asks first.",
        source=FIREBREAK,
        gate=biscuit.gate_runner,
    )


def _drivers_step(device: Device) -> Step:
    return Step(
        id="drivers",
        title="Windows drivers and USB port",
        what="Install the drivers the %s needs as it moves through bootrom, fastboot and TWRP." % device.name,
        why=(
            "The device appears in several USB modes, and each needs a driver: adb, "
            "the MediaTek bootrom (0e8d:0003) and fastboot (0bb4:0c01). Rebirth "
            "installs all of it from one script instead of asking you to copy a "
            "PowerShell block."
        ),
        do=(
            "Nothing, on Windows: Rebirth offers to install the missing pieces and "
            "Windows asks for Administrator once. Open a new terminal afterwards "
            "so PATH is fresh. On Linux install firebreak's udev rules; on macOS "
            "`brew install libusb uv`."
        ),
        expect="No unknown devices in Device Manager when the device changes mode.",
        risk="Driver installation needs Administrator and a reboot may be asked for.",
        source=FIREBREAK,
        gate=biscuit.gate_admin,
    )


def _drivers_install_step() -> Step:
    return Step(
        id="drivers-install",
        title="Install the Windows drivers",
        what="Run Rebirth's driver setup: platform-tools, the signed drivers, UsbDk and libusb.",
        why=(
            "Copying firebreak's setup block by hand is where most Windows runs "
            "stop. The script does the same work with each step independent, so a "
            "dead download does not abort the rest, and it reports what landed."
        ),
        do="Approve the Administrator prompt. It downloads from Microsoft, GitHub and winget.",
        expect="Every line of the summary says OK.",
        risk="It installs drivers and adds libusb to your user PATH. Nothing else changes.",
        source=FIREBREAK,
        gate=drivers.gate,
        command=drivers.install_command,
        console=True,
    )


def _unlock_step(device: Device, option: FirmwareOption) -> Step:
    target = target_for(option)
    if option.id == "stock":
        what = "Write Amazon's stock Fire OS and lock the bootloader again."
        why = (
            "`firebreak stock` restores the device's own tables and writes a stock "
            "build. It is the undo for the unlock, and it erases the device."
        )
        do = "Nothing beyond the confirmation. Keep the cable and power connected."
        expect = "The run ends in stock Fire OS, erased and locked."
        risk = "HIGH. Everything on the device is erased and root is removed."
    else:
        what = "Let firebreak identify the bootloader and apply the matching route."
        why = (
            "For this device the chain is: USB bootrom -> amonet payload -> patched "
            "preloader and LK -> TWRP. On the default target it then installs root "
            "adb on the Fire OS 6 build that is already running, without erasing "
            "the device's setup."
        )
        do = (
            "Plug the micro-USB cable in and follow firebreak. It asks for the "
            "button hold at the right moment; keep holding until it says to let "
            "go. A solid blue ring means it is waiting on you, green is fastboot, "
            "a rotating rainbow is amonet's fastboot and white is TWRP."
        )
        expect = "The run ends with root adb (uid 0) and TWRP available."
        risk = (
            "Medium. firebreak writes the boot chain. A power cut in the wrong "
            "window can leave the device needing its bootrom, but firebreak can "
            "resume a stopped run rather than starting over."
        )
    return Step(
        id="unlock",
        title="Run firebreak: %s" % target,
        what=what,
        why=why,
        do=do,
        diagram=guides.DOT2_RINGS if device.codename == "radar" else "",
        expect=expect,
        risk=risk,
        source=FIREBREAK,
        confirm=(
            "Erase this %s and return it to stock?" % device.name
            if option.id == "stock"
            else "Start firebreak now? Keep the %s's power connected." % device.name
        ),
        command=_command,
        console=True,
        diagnose=biscuit.diagnose_firebreak_unlock,
    )


def _verify_step() -> Step:
    return Step(
        id="verify",
        title="Verify root",
        what="Ask the device what user the shell runs as.",
        why="`adb shell id -u` returning 0 is the only meaningful check; a ring colour is not proof.",
        do="Nothing. Give Fire OS a moment to finish booting.",
        expect="0",
        risk="None.",
        source=FIREBREAK,
        gate=biscuit.gate_root,
        command=lambda ctx: biscuit._adb_args(ctx, "shell", "id", "-u"),
    )


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    sequence: List[Step] = [
        _modes_step(device),
        _offline_step(device),
        _runner_step(),
        _drivers_step(device),
        _drivers_install_step(),
        _unlock_step(device, option),
        _verify_step(),
    ]
    if option.id == "stock":
        position = next(index for index, item in enumerate(sequence) if item.id == "unlock")
        sequence.insert(
            position,
            Step(
                id="stock-safety",
                title="Confirm the erase",
                what="Return the device to Amazon's firmware and lock the bootloader.",
                why="This is the undo. It erases the device and removes root.",
                do="Nothing. Rebirth asks once.",
                expect="You confirmed the erase.",
                risk="HIGH. Everything on the device is erased.",
                source=FIREBREAK,
                confirm="Erase the device and return it to stock?",
            ),
        )
    if option.id == "magisk":
        label = "Echo Dot" if device.codename == "donut" else "Echo"
        sequence.extend(biscuit.magisk_steps(label))
    return sequence
