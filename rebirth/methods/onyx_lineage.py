"""Fire HD 8 / HD 8 Plus (10th gen) - onyx LineageOS 24.0.

This target runs after the Windows unlock flow in ``fire_unlock``. It follows
the published onyx LineageOS 24.0 install steps:

  1. Make sure amonet-onyx is current in TWRP.
  2. Fetch the official release ZIP, recovery.img, MindTheGapps 17 arm64 and
     Magisk v31.1.
  3. Reboot to hacked fastboot, flash LineageOS recovery and boot it.
  4. Format data in LineageOS recovery.
  5. Sideload the ROM, then MindTheGapps, and reboot.
  6. Patch boot.img from the ROM ZIP with Magisk, flash it in fastboot, and
     install the Magisk app over adb.

There is also a root-only target for a tablet that already runs LineageOS.
It fetches the LineageOS ZIP and Magisk, then reuses the two root steps. It
never checks for or expects Fire OS. The unlock target still provides TWRP
and Magisk root for Fire OS.

The ROM is unofficial.
"""

from __future__ import annotations

import glob
import os
import time
import zipfile
from typing import List, Optional

from .. import detect, downloads, drivers, magisk_boot, ui
from ..catalog import Device
from ..runner import Context, Step, Stop
from ..shellquote import quote
from ..state import serial_token, serials_match
from . import magisk

LINEAGE_THREAD = (
    "https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-10th-gen-2020-onyx.4811493/"
)
LINEAGE_PAGE = "https://github.com/amazon-oss/releases/releases"
ROM_PATTERN = "lineage-24.0-*-onyx.zip"
ROM_ASSET = "lineage-*-onyx.zip"
ROM_TAG = "lineage-24-onyx-"
# Keep the recovery file name tied to onyx. A recovery image for another board
# can leave the tablet unable to boot, so never reuse a shared recovery.img.
RECOVERY_PATTERN = "onyx-recovery*.img"
RECOVERY_ASSET = "recovery.img"
RECOVERY_FILENAME = "onyx-recovery.img"
GAPPS_PATTERN = "MindTheGapps-17.0.0-arm64-*.zip"
ROOT_BOOT_NAME = "onyx-boot-magisk.img"
MAGISK_PAGE = magisk.MAGISK_PAGE
FASTBOOT_WAIT_SECONDS = 20


# --------------------------------------------------------------------------- files
def _find_rom(ctx: Context, key: str, pattern: str, label: str, hint: str) -> str:
    explicit = ctx.extra.get(key)
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("%s not found: %s" % (label, path), hint)
    matches = sorted(glob.glob(ctx.path(pattern)))
    if not matches:
        matches = sorted(
            glob.glob(os.path.join(os.path.expanduser("~"), "Downloads", pattern))
        )
    if not matches:
        raise Stop(
            "%s is not in the workspace." % label,
            "%s\n\nRun this step again so Rebirth downloads it, or pass its path "
            "with the matching flag." % hint,
        )
    ctx.extra[key] = matches[0]
    return matches[0]


def _fetch_github(
    ctx: Context,
    key: str,
    repo: str,
    asset_pattern: str,
    tag_prefix: str,
    local_pattern: str,
    label: str,
    filename: str = "",
    magic: str = "PK",
) -> str:
    existing = ctx.extra.get(key)
    if existing and os.path.isfile(existing):
        return existing
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, local_pattern)))
        if matches:
            ctx.extra[key] = matches[0]
            ui.ok("%s is already here: %s" % (label, os.path.basename(matches[0])))
            return matches[0]

    source = downloads.github_source(repo, asset_pattern, tag_prefix, label)
    if source is None:
        raise Stop(
            "%s could not be downloaded." % label,
            "That is usually a network or GitHub API problem. Check the internet "
            "connection, then run this step again. Rebirth downloads the file "
            "itself.",
        )
    name = downloads.safe_name(filename or source.url, "download.bin")
    asset = downloads.Asset(
        filename=name,
        label=label,
        sources=[source],
        magic=magic,
    )
    path = downloads.download(asset, ctx.path(name), cancel=ctx.cancel)
    ctx.extra[key] = path
    return path


def ensure_rom_files(ctx: Context) -> None:
    _fetch_github(
        ctx,
        "rom",
        "amazon-oss/releases",
        ROM_ASSET,
        ROM_TAG,
        ROM_PATTERN,
        "LineageOS 24.0 for onyx",
    )
    _fetch_github(
        ctx,
        "recovery",
        "amazon-oss/releases",
        RECOVERY_ASSET,
        ROM_TAG,
        RECOVERY_PATTERN,
        "LineageOS recovery for onyx",
        filename=RECOVERY_FILENAME,
        magic="",
    )
    _fetch_github(
        ctx,
        "gapps",
        "MindTheGapps/17.0.0-arm64",
        GAPPS_PATTERN,
        "",
        GAPPS_PATTERN,
        "MindTheGapps 17 (arm64)",
    )
    magisk.find_magisk(ctx)


def ensure_root_files(ctx: Context) -> None:
    """Fetch only the files the LineageOS root-only target needs.

    The ROM ZIP supplies the stock boot.img that matches the installed build;
    Magisk v31.1 patches it. Recovery and GApps are not needed, and no Fire OS
    file or unlock package is fetched.
    """
    _fetch_github(
        ctx,
        "rom",
        "amazon-oss/releases",
        ROM_ASSET,
        ROM_TAG,
        ROM_PATTERN,
        "LineageOS 24.0 for onyx",
    )
    magisk.find_magisk(ctx)


# --------------------------------------------------------------------------- adb
def _tool_prefix(ctx: Context, name: str) -> str:
    """Quoted tool path plus `-s <serial>` when the serial is safe to use."""
    tool = quote(detect.find_tool(name) or name)
    serial = serial_token(ctx.serial)
    if serial:
        return "%s -s %s" % (tool, serial)
    return tool


def _adb_command(ctx: Context, *args: str) -> List[str]:
    adb = detect.find_tool("adb") or "adb"
    command = [adb]
    serial = serial_token(ctx.serial)
    if serial:
        command.extend(["-s", serial])
    command.extend(args)
    return command


def _adb_entries() -> List[List[str]]:
    adb = detect.find_tool("adb")
    if not adb:
        return []
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    rows = []
    for line in (out or "").splitlines():
        parts = line.split()
        if (
            len(parts) >= 2
            and parts[1]
            in ("device", "recovery", "sideload", "unauthorized", "offline")
        ):
            rows.append(parts[:2])
    return rows


def _adb_getprop(adb: str, serial: str, name: str) -> str:
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "getprop", name], timeout=10
    )
    return (out or "").strip() if code == 0 else ""


def _adb_ready(ctx: Context) -> Optional[str]:
    """Check adb sees the onyx tablet before asking it to reboot."""
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return (
            "adb is not installed.\n"
            "Install Android platform-tools (`winget install Google.PlatformTools`) "
            "or run `rebirth doctor drivers --install`, then run this step again."
        )
    entries = _adb_entries()
    if ctx.serial:
        entries = [row for row in entries if serials_match(row[0], ctx.serial)]
    states = {state for _serial, state in entries}
    if "unauthorized" in states:
        return (
            "The tablet sees the PC, but the USB debugging prompt is not "
            "accepted.\nUnlock the tablet, tap Allow on 'Allow USB debugging?' "
            "and tick 'Always allow from this computer', then run this step again."
        )
    if "offline" in states:
        return (
            "adb lists the tablet as offline.\n"
            "Unplug and reconnect the USB cable, then run this step again."
        )
    usable = [
        serial
        for serial, state in entries
        if state in ("device", "recovery")
    ]
    if ctx.serial:
        usable = [serial for serial in usable if serials_match(serial, ctx.serial)]
    if not usable:
        return (
            "adb cannot see the tablet.\n"
            "Leave it booted, connect a USB data cable and accept the USB "
            "debugging prompt, then run this step again."
        )
    product = _adb_getprop(adb, usable[0], "ro.product.device").lower()
    if product and not product.startswith("onyx"):
        return (
            "adb sees `%s`, not a Fire HD 8 / HD 8 Plus 10th gen (onyx).\n"
            "Connect the onyx tablet and run this step again." % product
        )
    return None


def _lineage_adb_ready(ctx: Context) -> Optional[str]:
    """Check adb sees the tablet booted in LineageOS (for adb install)."""
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return (
            "adb is not installed.\n"
            "Install Android platform-tools (`winget install Google.PlatformTools`) "
            "or run `rebirth doctor drivers --install`, then run this step again."
        )
    entries = _adb_entries()
    if ctx.serial:
        entries = [row for row in entries if serials_match(row[0], ctx.serial)]
    if any(state == "device" for _serial, state in entries):
        return None
    states = {state for _serial, state in entries}
    if "unauthorized" in states:
        return (
            "The tablet sees the PC, but the USB debugging prompt is not "
            "accepted.\nUnlock LineageOS, tap Allow on 'Allow USB debugging?' and "
            "tick 'Always allow from this computer', then run this step again."
        )
    if states & {"recovery", "sideload"}:
        return (
            "The tablet is in recovery, not in LineageOS.\nChoose Reboot system "
            "now on the tablet, wait for LineageOS to start, then run this step again."
        )
    return (
        "adb cannot see the tablet booted in LineageOS.\n"
        "Finish the first-start setup, then open Settings > About tablet and tap "
        "Build number seven times. Open Settings > System > Developer options, "
        "turn on USB debugging, connect the USB cable, and tap Allow on the "
        "tablet. Then run this step again."
    )


def _sideload_ready(ctx: Context) -> Optional[str]:
    """Check that LineageOS recovery waits for a sideload."""
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return (
            "adb is not installed.\n"
            "Install Android platform-tools (`winget install Google.PlatformTools`) "
            "or run `rebirth doctor drivers --install`, then run this step again."
        )
    entries = _adb_entries()
    if ctx.serial:
        entries = [row for row in entries if serials_match(row[0], ctx.serial)]
    states = {state for _serial, state in entries}
    if "sideload" in states:
        return None
    if "recovery" in states:
        return (
            "The tablet is on the LineageOS recovery main menu, not in sideload "
            "mode yet.\n"
            "On the tablet choose Apply update > Apply from ADB. When the screen "
            "says 'Now send the package...', press Run step again. Keep the USB "
            "cable connected."
        )
    if "unauthorized" in states:
        return (
            "adb sees the tablet as unauthorized.\n"
            "On the tablet choose Apply update > Apply from ADB, or reconnect the "
            "USB cable and accept the USB debugging prompt, then run this step "
            "again."
        )
    if "offline" in states:
        return (
            "adb sees the tablet as offline.\n"
            "Unplug and reconnect the USB cable, then run this step again."
        )
    return (
        "adb cannot see the tablet in sideload mode.\n"
        "In LineageOS recovery choose Apply update > Apply from ADB, keep the USB "
        "cable connected, then run this step again."
    )


def _adb_running_note(ctx: Optional[Context] = None) -> str:
    """Say which OS adb sees, so the root target never asks for Fire OS."""
    adb = detect.find_tool("adb")
    if not adb:
        return ""
    code, out, _err = detect.run([adb, "devices"], timeout=8)
    if code != 0:
        return ""
    wanted = ctx.serial if ctx is not None else ""
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) < 2 or parts[1] != "device":
            continue
        serial = parts[0]
        if wanted and not serials_match(serial, wanted):
            continue
        _code, name, _err = detect.run(
            [adb, "-s", serial, "shell", "getprop", "ro.build.version.name"],
            timeout=8,
        )
        text = (name or "").strip()
        low = text.lower()
        if "lineage" in low:
            return "Rebirth sees LineageOS on the tablet (%s). " % text
        if "fire os" in low:
            return (
                "Rebirth sees Fire OS on the tablet (%s). This target roots "
                "LineageOS. Choose 'Unlock + TWRP + Magisk root (keep Fire OS)' "
                "for Fire OS, or install LineageOS first. " % text
            )
    return ""


def _fastboot_present(ctx: Context) -> Optional[str]:
    """Wait for hacked fastboot and explain the key gesture if it is absent."""
    if ctx.dry_run:
        return None
    tool = detect.find_tool("fastboot")
    if not tool:
        return (
            "fastboot is not installed.\n"
            "Install Android platform-tools (`rebirth doctor drivers --install` on "
            "Windows installs them), then run this step again."
        )
    deadline = time.monotonic() + FASTBOOT_WAIT_SECONDS
    announced = False
    # Windows sees the onyx fastboot interface (USB 1949:0580) even when no
    # driver is bound. Give Windows a few seconds to finish binding, then stop
    # early with the driver fix instead of waiting out the whole timeout.
    driver_state: Optional[str] = None
    driver_since: Optional[float] = None
    while True:
        _code, out, _err = detect.run([tool, "devices"], timeout=8)
        rows = []
        for line in (out or "").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "fastboot":
                rows.append(parts[0])
        if ctx.serial:
            if any(serials_match(serial, ctx.serial) for serial in rows):
                ctx.extra["fastboot"] = tool
                return None
            if rows:
                return (
                    "fastboot sees %s, not this run's tablet (serial %s).\n"
                    "Unplug the other device and reconnect the onyx tablet, then "
                    "run this step again." % (", ".join(rows), ctx.serial)
                )
        elif len(rows) == 1:
            # Pin the rest of this run to the one tablet that is in fastboot.
            ctx.serial = serial_token(rows[0])
            ctx.extra["fastboot"] = tool
            return None
        elif len(rows) > 1:
            return (
                "fastboot sees more than one device: %s.\n"
                "Unplug all but the onyx tablet, then run this step again."
                % ", ".join(rows)
            )
        state = drivers.fastboot_interface_status()
        if state:
            if driver_state is None:
                driver_state = state
                driver_since = time.monotonic()
            elif driver_since is not None and time.monotonic() - driver_since >= 4:
                return drivers.fastboot_driver_problem(driver_state)
        else:
            driver_state = None
            driver_since = None
        if time.monotonic() >= deadline:
            break
        if not announced:
            ui.info(
                "Waiting up to %d seconds for the tablet to appear in fastboot..."
                % FASTBOOT_WAIT_SECONDS
            )
            announced = True
        time.sleep(1.5)
    if driver_state is not None:
        return drivers.fastboot_driver_problem(driver_state)
    return (
        "%sfastboot cannot see the tablet after %d seconds.\n"
        "Power it off, then hold VOLUME DOWN only while connecting the USB "
        "cable. If the tablet shows the hacked fastboot screen, run "
        "`rebirth doctor drivers --install` to install the WinUSB fastboot "
        "driver, then run this step again."
        % (_adb_running_note(ctx), FASTBOOT_WAIT_SECONDS)
    )


# --------------------------------------------------------------------------- commands
def _sideload_command(ctx: Context, key: str) -> str:
    if key == "rom":
        path = _find_rom(
            ctx, "rom", ROM_PATTERN, "The LineageOS ZIP", LINEAGE_THREAD
        )
    else:
        path = _find_rom(
            ctx, "gapps", GAPPS_PATTERN, "MindTheGapps 17 arm64", LINEAGE_THREAD
        )
    return "%s sideload %s" % (_tool_prefix(ctx, "adb"), quote(path))


def prepare_magisk_boot(ctx: Context) -> None:
    """Build the Magisk-rooted boot.img from the onyx LineageOS ZIP.

    The stock boot image comes from inside the ROM ZIP so it matches the
    installed build. Magisk's arm64 payloads come from the pinned v31.1 APK.
    """
    rom = _find_rom(
        ctx, "rom", ROM_PATTERN, "The LineageOS ZIP", LINEAGE_THREAD
    )
    try:
        with zipfile.ZipFile(rom) as archive:
            boot = archive.read("boot.img")
    except (OSError, KeyError, zipfile.BadZipFile) as error:
        raise Stop(
            "Could not read boot.img from the LineageOS ZIP: %s" % error,
            "Use the original lineage-24.0-*-onyx.zip from the ROM thread.",
        )
    apk = magisk.find_magisk(ctx)
    try:
        rooted = magisk_boot.patch_boot_image(boot, apk)
    except (OSError, ValueError) as error:
        raise Stop(
            "Could not build the Magisk boot image: %s" % error,
            "Make sure the ROM ZIP is the onyx LineageOS 24.0 build and the "
            "APK is the official Magisk v31.1 release.",
        )
    destination = ctx.path(ROOT_BOOT_NAME)
    temporary = destination + ".part"
    with open(temporary, "wb") as handle:
        handle.write(rooted)
    os.replace(temporary, destination)
    ctx.extra["boot_flash"] = destination
    ui.ok(
        "Prepared Magisk v31.1 boot image: %s"
        % os.path.basename(destination)
    )


def _fastboot_prefix(ctx: Context) -> str:
    """fastboot command prefix pinned to this run's serial."""
    return _tool_prefix(ctx, "fastboot")


def _flash_boot_command(ctx: Context) -> str:
    """Flash the prepared rooted boot image from the hacked fastboot."""
    boot = ctx.extra.get("boot_flash") or ctx.path(ROOT_BOOT_NAME)
    if not os.path.isfile(boot):
        raise Stop(
            "The Magisk boot image is not prepared.",
            "Run this step again so Rebirth builds it from the LineageOS ZIP "
            "and the Magisk APK.",
        )
    prefix = _fastboot_prefix(ctx)
    return "%s flash boot %s && %s reboot" % (prefix, quote(boot), prefix)


def _install_magisk_app_command(ctx: Context) -> str:
    """Install or update the Magisk app on the booted tablet over adb."""
    apk = magisk.find_magisk(ctx)
    return "%s install -r %s" % (_tool_prefix(ctx, "adb"), quote(apk))


def _flash_recovery_command(ctx: Context) -> str:
    prefix = _fastboot_prefix(ctx)
    recovery = ctx.extra.get("recovery")
    if not recovery or not os.path.isfile(recovery):
        recovery = _find_rom(
            ctx, "recovery", RECOVERY_PATTERN, "recovery.img", LINEAGE_THREAD
        )
    return "%s flash recovery %s && %s reboot recovery" % (
        prefix,
        quote(recovery),
        prefix,
    )


# --------------------------------------------------------------------------- steps
def lineage_steps(device: Device, ctx: Context) -> List[Step]:
    return [
        Step(
            id="amonet-latest",
            title="Make sure amonet-onyx is the current release",
            what="Flash the latest amonet-onyx ZIP in TWRP if the tablet was unlocked with an older one.",
            why=(
                "The LineageOS 24.0 thread says to flash the latest amonet in "
                "TWRP before installing the ROM. It updates the exploit that "
                "provides the unlocked bootloader and recovery."
            ),
            do=(
                "If the unlock steps just ran, they already installed "
                "amonet-onyx-v1.0.1.zip: tick this off and move on. Otherwise "
                "copy amonet-onyx-v1.0.1.zip to the tablet and install it in "
                "TWRP > Install, then come back."
            ),
            expect="The tablet is unlocked, in TWRP, and running the current amonet release.",
            risk="Low. Flashing the ZIP in TWRP is how the exploit is updated.",
            source=LINEAGE_THREAD,
            manual=True,
        ),
        Step(
            id="rom-files",
            title="Download LineageOS 24.0, recovery.img, MindTheGapps and Magisk",
            what="Fetch the ROM, LineageOS recovery, Google apps and Magisk from their releases.",
            why=(
                "LineageOS 24.0 for onyx is an unofficial Android 17 build in "
                "amazon-oss/releases. It installs through LineageOS recovery, "
                "so recovery.img is needed with the ROM. MindTheGapps 17 arm64 "
                "adds the Play Store, and Magisk v31.1 patches the boot image "
                "for root."
            ),
            do=(
                "Nothing. Rebirth picks the newest lineage-24-onyx build and "
                "downloads all four files. Pass --rom, --recovery or --gapps to "
                "use files you already have; a local Magisk-v31.1.apk is used too."
            ),
            expect="The ROM ZIP, onyx recovery image, GApps ZIP and Magisk APK are in the workspace.",
            risk="None. Nothing is flashed yet.",
            source=LINEAGE_PAGE,
            prepare=ensure_rom_files,
        ),
        Step(
            id="boot-fastboot",
            title="Reboot into the hacked fastboot",
            what="Restart the tablet into the unlocked bootloader.",
            why=(
                "recovery.img is written with fastboot, not from TWRP. The "
                "amonet bootloader is unlocked, so it accepts the write."
            ),
            do="Nothing. The tablet reboots into fastboot and stops there.",
            expect="The screen shows the bootloader and `fastboot devices` lists the tablet.",
            risk="None. Nothing is written yet.",
            source=LINEAGE_THREAD,
            gate=_adb_ready,
            command=lambda ctx: _adb_command(ctx, "reboot", "bootloader"),
        ),
        Step(
            id="flash-recovery",
            title="Flash LineageOS recovery and boot it",
            what="Write the onyx recovery image and restart into it.",
            why=(
                "LineageOS 24.0 for onyx is installed by LineageOS recovery, "
                "which replaces TWRP in the recovery partition. The ROM and "
                "GApps are then sideloaded from the PC."
            ),
            do=(
                "Nothing. Rebirth flashes the onyx recovery image and reboots "
                "into it. Never flash a recovery image for another Fire model."
            ),
            expect="fastboot reports OKAY, then the LineageOS recovery menu appears.",
            risk=(
                "Medium. Only recovery is written; LK, preloader and TZ are "
                "never touched. Keep the cable connected until the reboot."
            ),
            source=LINEAGE_THREAD,
            gate=_fastboot_present,
            command=lambda ctx: _flash_recovery_command(ctx),
            destructive=True,
        ),
        Step(
            id="format-data",
            title="Format data in LineageOS recovery",
            what="Erase Fire OS user data so Android 17 can start clean.",
            why=(
                "LineageOS 24.0 forces encryption, so it cannot inherit "
                "Amazon's encrypted /data. Formatting data is required when "
                "coming from Fire OS or LineageOS 18.1."
            ),
            do=(
                "On the tablet: Factory Reset > Format data / factory reset > "
                "confirm. This erases everything on internal storage."
            ),
            expect="Recovery reports the format finished, and the main menu returns.",
            risk=(
                "Erases all user data. Copy anything you want to keep off the "
                "tablet first. Keep the battery above 50%."
            ),
            source=LINEAGE_THREAD,
            manual=True,
        ),
        Step(
            id="sideload-rom",
            title="Sideload LineageOS 24.0",
            what="Send the onyx ROM ZIP to recovery over adb.",
            why=(
                "LineageOS recovery has no file browser; it installs from a "
                "sideload. This replaces the system partition with Android 17."
            ),
            do=(
                "On the tablet choose Apply update > Apply from ADB. When the "
                "screen says 'Now send the package...', press Run step here. "
                "Rebirth sends the ZIP and prints the percentage. Do not unplug "
                "the cable."
            ),
            expect="Recovery reports the install finished and returns to the menu.",
            risk=(
                "Medium. Interrupting the sideload leaves the tablet needing "
                "recovery again, which is still installed."
            ),
            source=LINEAGE_THREAD,
            manual=True,
            gate=_sideload_ready,
            command=lambda ctx: _sideload_command(ctx, "rom"),
        ),
        Step(
            id="sideload-gapps",
            title="Sideload MindTheGapps 17 arm64",
            what="Send the Google apps package after the ROM.",
            why=(
                "Without it there is no Play Store and no Google account "
                "support. Install it before the first boot, in the same "
                "recovery session. On a 2 GB model upstream advises against "
                "GApps because it can make the tablet slow."
            ),
            do=(
                "After the ROM finishes, recovery returns to its main menu. On "
                "the tablet choose Apply update > Apply from ADB again. When "
                "the screen says 'Now send the package...', press Run step "
                "here. When the tablet shows 'Signature verification failed / "
                "Install anyway?', press Volume Down once to highlight Yes, "
                "then press Power. The signature warning is expected for GApps."
            ),
            expect="Recovery reports the GApps install finished.",
            risk=(
                "Low. If it fails or you answer No, the ROM still boots "
                "without Google apps; sideload them again later."
            ),
            source=LINEAGE_THREAD,
            note="The package is arm64 for Android 17 (MindTheGapps 17).",
            manual=True,
            allow_fail=True,
            gate=_sideload_ready,
            command=lambda ctx: _sideload_command(ctx, "gapps"),
        ),
        Step(
            id="rom-reboot",
            title="Reboot into LineageOS",
            what="Start Android 17 for the first time.",
            why=(
                "First boot takes several minutes: Android builds its runtime "
                "and encrypts data. Let the tablet settle for about 10 minutes "
                "after setup."
            ),
            do="Nothing. If adb has already dropped, choose Reboot system now in recovery.",
            expect="The LineageOS boot animation, then the Android setup screen.",
            risk="None.",
            source=LINEAGE_THREAD,
            allow_fail=True,
            command=lambda ctx: _adb_command(ctx, "reboot"),
        ),
    ] + _root_steps()


def _root_steps() -> List[Step]:
    """The two root steps shared by the LineageOS and root-only targets."""
    return [
        Step(
            id="root-magisk",
            title="Root LineageOS 24.0 with Magisk 31.1",
            what="Flash a Magisk-patched boot image so LineageOS starts with root.",
            why=(
                "Rebirth takes the stock boot.img from the LineageOS ZIP, adds "
                "Magisk v31.1, and writes PREINITDEVICE from the boot image "
                "fstab (metadata on onyx), so the Magisk app shows root as "
                "installed without an extra setup prompt. Onyx's amonet "
                "bootloader adds skip_initramfs to the kernel command line at "
                "normal boot, so the patch renames it to skip_initramfz inside "
                "magiskinit. Magisk then takes the two-stage init path on "
                "Android 17 instead of the legacy path."
            ),
            do=(
                "If the tablet is still starting LineageOS, wait for it to finish "
                "first. Then power it off, hold VOLUME DOWN, and connect the USB "
                "cable to reach hacked fastboot. Press Run step. Rebirth builds "
                "the rooted boot image on this PC, flashes the boot partition, "
                "and reboots into LineageOS."
            ),
            expect="fastboot reports OKAY for boot, then LineageOS starts with Magisk root active.",
            risk=(
                "Medium. Only the boot partition is written. If LineageOS does "
                "not start, enter hacked fastboot again and flash the original "
                "boot.img from the LineageOS ZIP to undo root."
            ),
            source=MAGISK_PAGE,
            note=(
                "The rooted image is %s in the workspace. The stock boot.img "
                "stays inside the LineageOS ZIP, so the same step can rebuild "
                "the image on any PC with no prebuilt file." % ROOT_BOOT_NAME
            ),
            gate=_fastboot_present,
            prepare=prepare_magisk_boot,
            command=lambda ctx: _flash_boot_command(ctx),
            destructive=True,
        ),
        Step(
            id="magisk-app",
            title="Install the Magisk app",
            what="Install Magisk Manager so you can manage root and approve superuser requests.",
            why=(
                "The rooted boot image runs Magisk. The Magisk app adds the "
                "Superuser tab, modules and updates, and shows whether root is active."
            ),
            do=(
                "Let LineageOS finish starting. On the tablet open Settings > About "
                "tablet and tap Build number seven times. Open Settings > System > "
                "Developer options, turn on USB debugging, connect the USB cable, "
                "and tap Allow on the tablet. Then press Run step. If Magisk is "
                "already installed, this updates it. Open Magisk and check the "
                "Magisk card shows version 31.1 (31100)."
            ),
            expect="Magisk v31.1 opens on the tablet and shows root is installed.",
            risk="None. Installs one app over adb.",
            source=MAGISK_PAGE,
            gate=_lineage_adb_ready,
            command=lambda ctx: _install_magisk_app_command(ctx),
        ),
    ]


def root_steps(device: Device, ctx: Context) -> List[Step]:
    """Root an unlocked onyx that already runs LineageOS 24.0.

    This target never asks for Fire OS, TWRP or the unlock package. It gets
    boot.img from the LineageOS ZIP, patches it with Magisk v31.1, flashes it
    in hacked fastboot and installs the Magisk app over adb.
    """
    return [
        Step(
            id="root-files",
            title="Get the LineageOS ZIP and Magisk 31.1",
            what="Fetch the stock boot.img source and the Magisk v31.1 APK.",
            why=(
                "Root changes only the boot partition. Rebirth takes boot.img "
                "from the LineageOS ZIP, so it needs the same "
                "lineage-24.0-*-onyx.zip build that is installed, plus Magisk "
                "v31.1. Fire OS, recovery, GApps and your data are not needed "
                "and are not touched."
            ),
            do=(
                "Nothing. Rebirth uses the LineageOS ZIP in the workspace or "
                "Downloads, or downloads the newest one, then gets "
                "Magisk-v31.1.apk. If your installed LineageOS build is older "
                "than the newest release, pick that build's ZIP at the ready "
                "check or pass it with `--rom`."
            ),
            expect="The LineageOS ZIP and Magisk-v31.1.apk are in the workspace.",
            risk="None. Nothing is flashed yet.",
            source=LINEAGE_PAGE,
            prepare=ensure_root_files,
        ),
    ] + _root_steps()
