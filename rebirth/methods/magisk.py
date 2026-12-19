"""Shared Magisk v31.1 install steps for devices with TWRP.

The Echo Show family (checkers, crown, cronos) and the firebreak Echoes
(biscuit, radar, donut) all reach TWRP after their unlock. Magisk, flashed from
TWRP, patches the boot image and gives persistent root. This module holds the
single copy of those steps so every plan uses the same pinned APK, checks and
messages.

The Magisk APK is also a flashable ZIP: TWRP installs it when it is pushed as
``/tmp/magisk.zip``. After the reboot, the APK is installed as a normal app over
adb, so Superuser and modules are available. Nothing here is bundled in the
repository; the download is pinned to the official v31.1 release and its
SHA-256.
"""

from __future__ import annotations

import glob
import os
from typing import List, Optional

from .. import detect, downloads, ui
from ..runner import Context, Step, Stop
from ..shellquote import quote
from ..state import serial_token

MAGISK_PATTERN = "Magisk-v31.1.apk"
MAGISK_PAGE = "https://github.com/topjohnwu/Magisk/releases/tag/v31.1"
MAGISK_SHA256 = "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7"

MAGISK_ASSET = downloads.Asset(
    filename="Magisk-v31.1.apk",
    label="Magisk v31.1",
    sources=[
        downloads.Source(
            "https://github.com/topjohnwu/Magisk/releases/download/v31.1/"
            "Magisk-v31.1.apk",
            "GitHub release",
            MAGISK_SHA256,
        )
    ],
)


# --------------------------------------------------------------------------- adb
def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _serial_args(ctx: Context) -> List[str]:
    serial = serial_token(ctx.serial)
    return ["-s", serial] if serial else []


def _adb_command(ctx: Context, *args: str) -> List[str]:
    return [_adb()] + _serial_args(ctx) + list(args)


def _matches_device(ctx: Context, product: str) -> bool:
    """True when the reported product belongs to this catalogue entry."""
    value = (product or "").strip().lower()
    if not value:
        # Some recovery builds do not report a product; do not block on that.
        return True
    return value.startswith(ctx.device.codename.lower())


def _getprop(ctx: Context, name: str, states=("device", "recovery")) -> str:
    code, out, _err = detect.run(_adb_command(ctx, "shell", "getprop", name), timeout=10)
    return (out or "").strip() if code == 0 else ""


def _devices() -> List[tuple]:
    _code, out, _err = detect.run([_adb(), "devices"], timeout=10)
    found = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("List", "*")):
            found.append((parts[0], parts[1]))
    return found


def _state_for(ctx: Context, wanted: str) -> bool:
    """True when this run's device (or the only device) is in `wanted` state."""
    devices = _devices()
    if ctx.serial:
        return any(serial == ctx.serial and state == wanted for serial, state in devices)
    return any(state == wanted for _serial, state in devices)


# --------------------------------------------------------------------------- gates
def gate_twrp(ctx: Context) -> Optional[str]:
    """The device must be in TWRP, with adb in recovery mode."""
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so the device cannot be reached.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    if any(state == "unauthorized" for _serial, state in devices):
        raise Stop(
            "The device has not trusted this PC yet.",
            "Accept the USB debugging prompt on the device, then run this step again.",
        )
    if not _state_for(ctx, "recovery"):
        raise Stop(
            "The device is not in TWRP.",
            "Power it off, hold VOLUME UP while applying power, and let go when "
            "the TWRP screen (or the ring turning white) shows. Then run this "
            "step again.",
        )
    product = _getprop(ctx, "ro.product.device")
    if not _matches_device(ctx, product):
        raise Stop(
            "The device in TWRP does not match this target (it reports %r)."
            % (product or "unknown"),
            "It is a different Amazon model. Unplug it and connect the device "
            "this target is for.",
        )
    version = (detect.run(_adb_command(ctx, "shell", "getprop", "ro.twrp.version"), timeout=10)[1] or "").strip()
    ui.ok("TWRP %s is running." % version if version else "TWRP is running.")
    return None


def gate_booted(ctx: Context) -> Optional[str]:
    """The device must be booted into Android (LineageOS or Fire OS) over adb."""
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so the device cannot be reached.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    names = [state for _serial, state in devices]
    if "unauthorized" in names:
        raise Stop(
            "The device has not trusted this PC yet.",
            "On the device, tap Allow on the USB debugging prompt, then run this "
            "step again.",
        )
    if _state_for(ctx, "recovery"):
        raise Stop(
            "The device is still in TWRP.",
            "Choose Reboot > System (or run `adb reboot`) and wait for Android "
            "to finish starting, then run this step again.",
        )
    if not _state_for(ctx, "device"):
        raise Stop(
            "No booted device answers adb.",
            "Let the device start normally, turn on USB debugging if it is a "
            "LineageOS install, connect the USB cable, then run this step again.",
        )
    product = _getprop(ctx, "ro.product.device")
    if not _matches_device(ctx, product):
        raise Stop(
            "The device on adb does not match this target (it reports %r)."
            % (product or "unknown"),
            "Unplug it and connect the device this target is for.",
        )
    return None


def gate_root(ctx: Context) -> Optional[str]:
    """Check Magisk's su after the reboot: `su -c id` must print uid=0."""
    gate_booted(ctx)
    code, out, _err = detect.run(
        _adb_command(ctx, "shell", "su", "-c", "id"), timeout=25
    )
    text = (out or "").strip()
    if code == 0 and "uid=0" in text:
        ui.ok("Persistent root: %s" % text)
        return None
    raise Stop(
        "The device booted, but `su -c id` did not return uid 0.",
        "Open Magisk > Superuser, turn on Show system apps, find Shell and allow "
        "it. If Magisk is not installed, boot TWRP and run the Magisk step again.",
    )


# ----------------------------------------------------------------------- prepare
def _verify_local_apk(path: str, ctx: Context) -> None:
    """Refuse a local APK that is not the pinned official v31.1 file.

    Downloads check the pinned SHA-256 already. A file picked by hand or found
    in Downloads must pass the same check before it is pushed to the device and
    flashed as root. Dry runs only print the plan, so they skip the hash read.
    """
    if ctx.dry_run:
        return
    actual = downloads.sha256(path)
    if actual == MAGISK_SHA256:
        return
    raise Stop(
        "Magisk APK at %s is not the official v31.1 file." % path,
        "Its SHA-256 is %s. Magisk v31.1 must be %s. Delete or replace it with "
        "the official Magisk-v31.1.apk from %s, then run this step again."
        % (actual, MAGISK_SHA256, MAGISK_PAGE),
    )


def find_magisk(ctx: Context) -> str:
    """Return the local Magisk v31.1 APK, downloading the pinned release."""
    explicit = ctx.extra.get("magisk")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            _verify_local_apk(path, ctx)
            return path
        raise Stop(
            "Magisk APK not found: %s" % path,
            "Remove that path from the Magisk file slot, then run this step again. "
            "Rebirth downloads the pinned Magisk v31.1 APK itself.",
        )
    roots = [ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")]
    for root in roots:
        matches = sorted(glob.glob(os.path.join(root, MAGISK_PATTERN)))
        if matches:
            _verify_local_apk(matches[0], ctx)
            ctx.extra["magisk"] = matches[0]
            ui.ok("Magisk v31.1 is already here: %s" % os.path.basename(matches[0]))
            return matches[0]
    if ctx.dry_run:
        return ctx.path(MAGISK_ASSET.filename)
    path = downloads.download(
        MAGISK_ASSET, ctx.path(MAGISK_ASSET.filename), cancel=ctx.cancel
    )
    ctx.extra["magisk"] = path
    return path


def prepare_magisk(ctx: Context) -> None:
    find_magisk(ctx)


# ----------------------------------------------------------------------- commands
def install_command(ctx: Context) -> str:
    """Push the APK as a flashable ZIP to TWRP and install it."""
    apk = ctx.extra.get("magisk") or find_magisk(ctx)
    args = [_adb()] + _serial_args(ctx)
    prefix = " ".join(quote(part) for part in args)
    return " && ".join(
        [
            "%s push %s /tmp/magisk.zip" % (prefix, quote(apk)),
            "%s shell twrp install /tmp/magisk.zip" % prefix,
        ]
    )


def reboot_command(ctx: Context) -> List[str]:
    return _adb_command(ctx, "reboot")


def app_install_command(ctx: Context) -> List[str]:
    apk = ctx.extra.get("magisk") or find_magisk(ctx)
    return _adb_command(ctx, "install", "-r", apk)


# -------------------------------------------------------------------------- steps
def magisk_flash_step(verb: str = "LineageOS") -> Step:
    """Step that flashes Magisk from TWRP. Shared by every Magisk target."""
    return Step(
        id="root-magisk",
        title="Root %s with Magisk 31.1" % verb,
        what="Flash Magisk from TWRP to patch the boot image and keep root.",
        why=(
            "Root adb from an unlock is not persistent, and an unlocked boot "
            "chain alone does not give `su`. Magisk patches the boot image, so "
            "root survives every reboot."
        ),
        do=(
            "Nothing while it runs. Rebirth pushes Magisk-v31.1.apk to the "
            "device as /tmp/magisk.zip and asks TWRP to install it. If the "
            "device is not in TWRP yet, power it off, hold VOLUME UP while "
            "applying power, and let go when TWRP (or a white ring) shows."
        ),
        expect="TWRP reports the Magisk install finished without an error.",
        risk=(
            "Low. Only the boot image is patched. If the device does not start, "
            "flash Magisk's uninstall or restore the TWRP boot backup."
        ),
        source=MAGISK_PAGE,
        destructive=True,
        gate=gate_twrp,
        prepare=prepare_magisk,
        command=install_command,
        note="The Magisk APK is a flashable ZIP; Rebirth pushes it as magisk.zip.",
    )


def magisk_reboot_step() -> Step:
    return Step(
        id="magisk-reboot",
        title="Reboot with the Magisk boot image",
        what="Leave TWRP and let the device start normally.",
        why="Magisk applies its root patch on the first boot after the flash.",
        do="Nothing. Do not pull the cable or power while it starts.",
        expect="LineageOS (or Fire OS) starts normally.",
        risk="None.",
        source=MAGISK_PAGE,
        command=reboot_command,
    )


def magisk_app_step() -> Step:
    return Step(
        id="magisk-app",
        title="Install the Magisk app",
        what="Install Magisk Manager over adb so Superuser and modules can be managed.",
        why=(
            "The patched boot image runs Magisk. The app adds the Superuser tab "
            "and module manager, and shows whether root is active."
        ),
        do=(
            "Let the device finish starting. On LineageOS, open Settings > "
            "About and tap Build number seven times, turn on USB debugging in "
            "Developer options, connect USB, and tap Allow. Then run this step."
        ),
        expect="Magisk v31.1 is installed on the device and opens.",
        risk="None. Installs one app over adb.",
        source=MAGISK_PAGE,
        gate=gate_booted,
        prepare=prepare_magisk,
        command=app_install_command,
    )


def magisk_verify_step() -> Step:
    return Step(
        id="root-verify",
        title="Verify persistent root",
        what="`adb shell su -c id` must print uid=0 after the reboot.",
        why="This is the proof that Magisk patched the boot image.",
        do=(
            "If it fails, open Magisk > Superuser and give Shell root access, "
            "then run this step again."
        ),
        expect="uid=0.",
        risk="None. This step only reads.",
        source=MAGISK_PAGE,
        gate=gate_root,
    )


def twrp_command_fallback(ctx: Context) -> List[str]:
    """Reboot the device into recovery when no firebreak helper is available."""
    return _adb_command(ctx, "reboot", "recovery")
