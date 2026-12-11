"""Fire HD 10 / HD 10 Plus (11th gen) - trona.

The unlock is two stages:

  GhostLock (temporary root over adb)
      -> amonet-trona's unlock.bat
          -> patched LK, unlocked fastboot, TWRP

The second stage is R0rt1z2's amonet-trona; Rebirth runs the vendor's
unlock.bat unchanged and repackages nothing. The first stage is a kernel exploit
that gives a root shell only until the next reboot or screen unlock. That is
enough for unlock.bat, and it is deliberately not automated here: Rebirth stops,
sends you to the GhostLock thread, then checks `adb shell id -u` and refuses to
run the unlock without uid 0.

LineageOS 24.0 is the optional target. It installs through LineageOS recovery
rather than TWRP: fastboot writes recovery.img, then the ROM and MindTheGapps
are sideloaded.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import time
import zipfile
from typing import List, Optional

from .. import detect, downloads, drivers, guides, ui
from ..catalog import FirmwareOption, firmware_verdict
from ..runner import Context, Step, Stop

UNLOCK_PAGE = (
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4805805/"
)
TEMP_ROOT_PAGE = (
    "https://xdaforums.com/t/temp-root-fire-fire-hd-10-fire-hd-10-plus-11th-gen-trona-trona_plus.4805804/"
)
LINEAGE_THREAD = (
    "https://xdaforums.com/t/rom-17-unofficial-lineageos-24-0-for-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4808519/"
)
LINEAGE_PAGE = "https://github.com/amazon-oss/releases/releases"
GAPPS_PAGE = "https://github.com/MindTheGapps/17.0.0-arm64/releases"
WINDOWS_FASTBOOT = (
    "https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot"
)

AMONET_PATTERN = "amonet-trona-v*.zip"
UNLOCK_SCRIPTS = ("unlock.bat", "unlock.sh")
ROM_PATTERN = "lineage-24.0-*-trona.zip"
ROM_ASSET = "lineage-*-trona.zip"
ROM_TAG = "lineage-24-trona-"
RECOVERY_PATTERN = "recovery*.img"
RECOVERY_ASSET = "recovery.img"
GAPPS_PATTERN = "MindTheGapps-17.0.0-arm64-*.zip"

FASTBOOT_WAIT_SECONDS = 20

# Fire OS reports this board's build as PS7331.4463N, and the property that
# holds it is not the same one the Echoes use. The last 3-5 digits are the
# number the threads quote.
_BUILD_NUMBER = re.compile(r"(\d{3,5})\D*$")


def parse_build(text: str) -> Optional[int]:
    value = (text or "").strip()
    if not value:
        return None
    match = _BUILD_NUMBER.search(value)
    return int(match.group(1)) if match else None


# --------------------------------------------------------------------------- assets
def _safe_extract(archive: zipfile.ZipFile, destination: str) -> None:
    root = os.path.abspath(destination)
    for member in archive.infolist():
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The ZIP contains an unsafe path: %s" % member.filename)
    archive.extractall(destination)


def _find(root: str, names) -> Optional[str]:
    for current, _dirs, files in os.walk(root):
        for name in names:
            if name in files:
                return os.path.join(current, name)
    return None


def _existing_archive(ctx: Context) -> Optional[str]:
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, AMONET_PATTERN)), reverse=True)
        if matches:
            return matches[0]
    return None


def ensure_amonet(ctx: Context) -> None:
    destination = ctx.path("amonet")
    found = _find(destination, UNLOCK_SCRIPTS)
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        ui.ok("amonet-trona is ready: %s" % ctx.extra["amonet_root"])
        return

    archive_path = _existing_archive(ctx)
    if not archive_path:
        raise Stop(
            "The amonet-trona package is not on this PC.",
            "Download amonet-trona-v1.2.0.zip from\n  %s\n"
            "and save it in:\n  %s\n"
            "or in your Downloads folder, then run this step again.\n\n"
            "Rebirth does not fetch this one for you: it is published only as a "
            "forum attachment, with no published SHA-256 to pin it to."
            % (UNLOCK_PAGE, ctx.workdir),
        )
    ui.info("Using %s" % os.path.basename(archive_path))

    if "trona" not in os.path.basename(archive_path).lower():
        raise Stop(
            "%s is not the amonet-trona package." % os.path.basename(archive_path),
            "Use a file named like amonet-trona-v*.zip. The other Echo and Fire "
            "packages leave this tablet unable to boot if they are run on it.",
        )

    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            _safe_extract(archive, destination)
    except (zipfile.BadZipFile, OSError) as error:
        raise Stop(
            "Could not extract the amonet ZIP: %s" % error,
            "Delete %s and download it again from %s." % (archive_path, UNLOCK_PAGE),
        )
    found = _find(destination, UNLOCK_SCRIPTS)
    if not found:
        raise Stop(
            "The ZIP does not contain unlock.bat or unlock.sh.",
            "That is not the amonet-trona package. Download it from %s and save "
            "it in:\n  %s" % (UNLOCK_PAGE, ctx.workdir),
        )
    ctx.extra["amonet_root"] = os.path.dirname(found)
    ui.ok("Extracted to %s" % ctx.extra["amonet_root"])


def _amonet_root(ctx: Context) -> str:
    cached = ctx.extra.get("amonet_root")
    if cached and os.path.isdir(cached):
        return cached
    found = _find(ctx.path("amonet"), UNLOCK_SCRIPTS)
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        return ctx.extra["amonet_root"]
    raise Stop(
        "The amonet package is not extracted.",
        "Re-run the 'Get the amonet package' step (remove the step from the "
        "journal with --restart, or delete %s)." % ctx.path("amonet"),
    )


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
            "%s\n\nSave it in:\n  %s\nor pass its path with the matching flag."
            % (hint, ctx.workdir),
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
    page: str,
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
            "%s is not here and its release could not be looked up." % label,
            "That is usually a network or GitHub API problem. Open %s and download "
            "it by hand; Rebirth finds it in the workspace or your Downloads "
            "folder." % page,
        )
    asset = downloads.Asset(
        filename=os.path.basename(source.url),
        label=label,
        sources=[source],
        page=page,
        magic=magic,
    )
    return downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)


def ensure_rom_files(ctx: Context) -> None:
    _fetch_github(
        ctx,
        "rom",
        "amazon-oss/releases",
        ROM_ASSET,
        ROM_TAG,
        ROM_PATTERN,
        "LineageOS 24.0 for trona",
        LINEAGE_PAGE,
    )
    _fetch_github(
        ctx,
        "recovery",
        "amazon-oss/releases",
        RECOVERY_ASSET,
        ROM_TAG,
        RECOVERY_PATTERN,
        "LineageOS recovery for trona",
        LINEAGE_PAGE,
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
        GAPPS_PAGE,
    )


# --------------------------------------------------------------------------- checks
def _adb_command(ctx: Context, *args: str) -> List[str]:
    adb = detect.find_tool("adb") or "adb"
    command = [adb]
    if ctx.serial:
        command.extend(["-s", ctx.serial])
    command.extend(args)
    return command


def read_build() -> Optional[int]:
    adb = detect.find_tool("adb")
    if not adb:
        return None
    for prop in ("ro.build.version.number", "ro.build.id"):
        code, out, _err = detect.run([adb, "shell", "getprop", prop], timeout=10)
        if code == 0:
            build = parse_build(out)
            if build is not None:
                return build
    return None


def _adb_states() -> List[List[str]]:
    adb = detect.find_tool("adb")
    if not adb:
        return []
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    rows = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "recovery", "sideload"):
            rows.append(parts[:2])
    return rows


def _twrp_version() -> Optional[str]:
    adb = detect.find_tool("adb")
    if not adb:
        return None
    code, out, _err = detect.run([adb, "shell", "getprop", "ro.twrp.version"], timeout=10)
    version = (out or "").strip()
    return version if code == 0 and version else None


def _adb_getprop(adb: str, serial: str, name: str) -> str:
    code, out, _err = detect.run([adb, "-s", serial, "shell", "getprop", name], timeout=10)
    return (out or "").strip() if code == 0 else ""


def _booted_unlocked() -> Optional[str]:
    adb = detect.find_tool("adb")
    if not adb:
        return None
    serial = ""
    for row in _adb_states():
        if row[1] == "device":
            serial = row[0]
            break
    if not serial:
        return None
    product = _adb_getprop(adb, serial, "ro.product.device").lower()
    if not product.startswith("trona"):
        return None
    if _adb_getprop(adb, serial, "ro.boot.flash.locked") == "0":
        return "the tablet booted with an unlocked bootloader (ro.boot.flash.locked=0)"
    if _adb_getprop(adb, serial, "ro.boot.vbmeta.device_state").lower() == "unlocked":
        return "the tablet booted with an unlocked bootloader (vbmeta device state: unlocked)"
    verified = _adb_getprop(adb, serial, "ro.boot.verifiedbootstate").lower()
    if verified in ("orange", "yellow"):
        return "the tablet booted with an unlocked bootloader (verifiedbootstate: %s)" % verified
    return None


def _unlock_done(ctx: Context) -> Optional[str]:
    version = _twrp_version()
    if version:
        return "TWRP %s already answers adb" % version
    return _booted_unlocked()


def _temp_root_ready(ctx: Context) -> Optional[str]:
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return "adb is not installed, so the temporary root cannot be checked."
    if not _adb_states():
        return (
            "adb cannot see the tablet.\n"
            "Use a data cable, unlock the screen once to accept the RSA prompt, "
            "and turn USB debugging on in Developer Options. Then run the "
            "GhostLock steps again."
        )
    code, out, _err = detect.run(_adb_command(ctx, "shell", "id", "-u"), timeout=10)
    if code == 0 and (out or "").strip() == "0":
        ui.ok("The tablet is answering as uid 0.")
        return None
    return (
        "The tablet does not have a temporary root shell yet.\n"
        "Follow the GhostLock temporary-root thread:\n  %s\n"
        "When `adb shell id -u` prints 0, leave the tablet locked on the lock "
        "screen and come straight back to this step. Do not reboot it."
        % TEMP_ROOT_PAGE
    )


def _adb_ready(ctx: Context) -> Optional[str]:
    if ctx.dry_run:
        return None
    if _adb_states():
        return None
    return (
        "adb cannot see the tablet.\n"
        "Leave it booted, connect the USB cable and accept the RSA prompt, then "
        "run this step again."
    )


def _fastboot_tool() -> str:
    return detect.find_tool("fastboot") or "fastboot"


def _fastboot_present(ctx: Context) -> Optional[str]:
    tool = detect.find_tool("fastboot")
    if not tool:
        return (
            "fastboot is not installed.\n"
            "Install Android platform-tools (`rebirth doctor drivers --install` on "
            "Windows installs them), then run this step again."
        )
    deadline = time.monotonic() + FASTBOOT_WAIT_SECONDS
    announced = False
    while True:
        _code, out, _err = detect.run([tool, "devices"], timeout=8)
        for line in (out or "").splitlines():
            if line.split()[-1:] == ["fastboot"]:
                ctx.extra["fastboot"] = tool
                return None
        if time.monotonic() >= deadline:
            break
        if not announced:
            ui.info(
                "Waiting up to %d seconds for the tablet to appear in fastboot..."
                % FASTBOOT_WAIT_SECONDS
            )
            announced = True
        time.sleep(1.5)
    return (
        "fastboot cannot see the tablet after %d seconds.\n"
        "Power it off, then hold VOLUME DOWN only while connecting the power "
        "cable. On Windows the hacked fastboot interface may need the WinUSB "
        "driver from the ROM thread:\n  %s\n"
        "Then run this step again." % (FASTBOOT_WAIT_SECONDS, WINDOWS_FASTBOOT)
    )


def _twrp_present(ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        return "adb is not installed."
    states = _adb_states()
    if not states:
        return (
            "No device answers adb.\n"
            "Power the tablet off, then hold VOLUME UP only while connecting the "
            "power cable to reach TWRP."
        )
    version = _twrp_version()
    if version:
        ui.ok("TWRP %s" % version)
        return None
    return "The device answers adb but not as TWRP (ro.twrp.version is empty)."


def _sideload_ready(ctx: Context) -> Optional[str]:
    if ctx.dry_run:
        return None
    for _serial, state in _adb_states():
        if state == "sideload":
            return None
    return (
        "adb cannot see the tablet in sideload mode.\n"
        "In LineageOS recovery choose Apply update > Apply from ADB, connect the "
        "USB cable, then run this step again."
    )


# --------------------------------------------------------------------------- gates
def gate_firmware(ctx: Context) -> Optional[str]:
    build = read_build()
    if build is None:
        supplied = ctx.extra.get("build")
        if supplied:
            build = parse_build(str(supplied))
    if build is None:
        if ctx.dry_run:
            ui.warning("No build read yet. The real run asks for it before anything is written.")
            return None
        if ctx.assume_yes:
            return (
                "The Fire OS build could not be read, and this run is unattended.\n"
                "Build 4494 patches GhostLock, so the build has to be confirmed "
                "first. Run this target without -y."
            )
        ui.warning("Could not read the build over adb.")
        answer = ui.ask(
            "Fire OS build (Settings > Device Options > About > Fire OS version, "
            "for example PS7331.4463N), blank if unsure"
        )
        build = parse_build(answer)
        if build is None:
            return (
                "No build was given, so Rebirth cannot tell whether the tablet is "
                "on the patched release.\nRead it in Settings > Device Options > "
                "About and run this step again."
            )
    level, message = firmware_verdict(ctx.device, build)
    if level == "blocked":
        return message
    if level == "warn":
        ui.warning(message)
    else:
        ui.ok(message)
    return None


# --------------------------------------------------------------------------- commands
def _unlock_command(ctx: Context):
    root = _amonet_root(ctx)
    if os.name == "nt":
        return 'cd /d "%s" && unlock.bat' % root
    return 'cd "%s" && sudo ./unlock.sh' % root


def _sideload_command(ctx: Context, key: str):
    adb = detect.find_tool("adb") or "adb"
    if key == "rom":
        path = _find_rom(
            ctx, "rom", ROM_PATTERN, "The LineageOS ZIP", LINEAGE_THREAD
        )
    else:
        path = _find_rom(
            ctx, "gapps", GAPPS_PATTERN, "MindTheGapps 17 arm64", LINEAGE_THREAD
        )
    return '"%s" sideload "%s"' % (adb, path)


def _flash_recovery_command(ctx: Context):
    tool = _fastboot_tool()
    recovery = _find_rom(
        ctx, "recovery", RECOVERY_PATTERN, "recovery.img", LINEAGE_THREAD
    )
    return '"%s" flash recovery "%s" && "%s" reboot recovery' % (
        tool,
        recovery,
        tool,
    )


# --------------------------------------------------------------------------- steps
def _unlock_steps(device, ctx: Context) -> List[Step]:
    return [
        Step(
            id="offline",
            title="Keep the tablet off Wi-Fi until it is unlocked",
            what="Block Amazon's updates before anything else.",
            why=(
                device.firmware_note
                + " OTA updates arrive silently, and an update cannot be undone "
                "on a locked tablet."
            ),
            do=(
                "Read the build first: Settings > Device Options > About > Fire OS "
                "version. Then take the tablet off Wi-Fi (forget the network, or "
                "block it at the router) until the unlock is finished."
            ),
            expect="The tablet is not reachable on your network and shows no pending update.",
            risk="An OTA arriving now can remove the unlock for good.",
            source=UNLOCK_PAGE,
            manual=True,
        ),
        Step(
            id="modes",
            title="The modes this tablet uses",
            what="Learn the buttons before anything restarts.",
            why=(
                "The unlock runs from Android with a temporary root shell, so there "
                "is no key gesture to start it. Afterwards amonet remaps the volume "
                "keys: VOLUME UP is TWRP and VOLUME DOWN is hacked fastboot. Those "
                "two are the only ways back into recovery, and recovery is where "
                "every later flash happens."
            ),
            do="Read the table. Nothing to press yet.",
            diagram=guides.TRONA_CARD,
            expect="You know which key reaches TWRP and which reaches fastboot.",
            risk="None.",
            source=UNLOCK_PAGE,
            note="`rebirth modes trona` prints this at any time.",
        ),
        Step(
            id="firmware",
            title="Check the Fire OS build first",
            what="Read the build and decide whether GhostLock still works.",
            why=(
                "GhostLock is the temporary root the unlock depends on. Build 4494 "
                "(Fire OS 7.3.3.1, PS7331/4494) patches it, so unlock.bat has no root "
                "shell to work with. This check is read-only."
            ),
            do="Nothing. Rebirth reads the build over adb.",
            expect="A build number and a green light, or a clear refusal.",
            risk="None. Reading a property writes nothing.",
            source=UNLOCK_PAGE,
            gate=gate_firmware,
        ),
        Step(
            id="drivers",
            title="Windows USB drivers",
            what="Install Android platform-tools and the Kindle Fire USB driver.",
            why=(
                "The unlock talks to the tablet over adb and then to the bootloader "
                "over USB. Windows needs the Kindle Fire driver for the first part, "
                "and a fastboot-capable driver for the second."
            ),
            do=(
                "Nothing on Windows: Rebirth checks the driver store and offers to "
                "install what is missing. Open a new terminal afterwards so PATH is "
                "fresh. On Linux or macOS there is nothing to install."
            ),
            expect="The step reports every driver piece present.",
            risk="None for the tablet. Driver installation changes this PC.",
            source=UNLOCK_PAGE,
            gate=drivers.gate,
            command=drivers.install_command,
            console=True,
        ),
        Step(
            id="temp-root",
            title="Get the temporary root shell (GhostLock)",
            what="Run the GhostLock exploit so adb has uid 0, then leave the tablet alone.",
            why=(
                "unlock.bat talks to the bootloader through a root shell. GhostLock "
                "is a kernel bug that gives root only until the tablet reboots or "
                "the screen is unlocked: enough for the unlock, and it installs "
                "nothing that survives. This is the one step Rebirth does not run "
                "for you, because the exploit belongs to its author and needs to be "
                "followed from the thread."
            ),
            do=(
                "Open the GhostLock thread:\n  %s\n"
                "Follow its steps on the tablet. When `adb shell id -u` prints 0, "
                "do NOT touch the tablet - leave it locked on the lock screen - and "
                "run this step to have Rebirth check the shell."
                % TEMP_ROOT_PAGE
            ),
            expect="`adb shell id -u` prints 0 and the tablet is still on the lock screen.",
            risk=(
                "Temporary root is still root while it lasts. Do not unlock the "
                "screen or reboot, or it is gone and you start again."
            ),
            source=TEMP_ROOT_PAGE,
            manual=True,
            gate=_temp_root_ready,
            note="Build 4494 patches this exploit; the firmware step refuses that build before you get here.",
        ),
        Step(
            id="amonet",
            title="Get and extract the amonet-trona package",
            what="Unpack amonet-trona next to the other assets.",
            why=(
                "The package contains unlock.bat, the bootrom and preloader "
                "payloads, the patched LK, TWRP and unbrick-step.bat. Rebirth "
                "does not modify it; it runs the vendor's script."
            ),
            do=(
                "Download amonet-trona-v1.2.0.zip from the thread and save it in:\n"
                "  %s\nor in Downloads. Rebirth checks the name, checks that "
                "unlock.bat is inside, and extracts it." % ctx.workdir
            ),
            expect="unlock.bat (or unlock.sh) exists in the extracted folder.",
            risk="None on the PC. Make sure it is the trona package, not another Fire or Echo one.",
            source=UNLOCK_PAGE,
            prepare=ensure_amonet,
        ),
        Step(
            id="unlock",
            title="Run unlock.bat (the unlock)",
            what="Write the patched LK, unlock fastboot and install TWRP.",
            why=(
                "unlock.bat takes the root shell, talks to the MediaTek bootloader "
                "and writes the exploit. It is persistent: TWRP and the unlocked "
                "fastboot stay until a stock update or a manual relock."
            ),
            do=(
                "Click Run step. Accept the script's disclaimer in the console, "
                "leave the tablet alone, and wait for 'Unlock OK' and 'Rebooting to "
                "TWRP'. Do not unplug the cable or let the PC sleep."
            ),
            expect="The console ends with 'Done, device should reboot to TWRP', and the tablet shows TWRP.",
            risk=(
                "HIGH. This writes boot-chain partitions. An interrupted write can "
                "brick the tablet; unbrick-step.bat in the same folder is the way "
                "back while the preloader is alive."
            ),
            source=UNLOCK_PAGE,
            confirm="Run unlock.bat now? Do not interrupt it once it starts.",
            already=_unlock_done,
            command=lambda ctx: _unlock_command(ctx),
            console=True,
            note=(
                "If it stops before 'Unlock OK', nothing has been written yet: "
                "reconnect and try again. If a later flash fails and the tablet "
                "will not boot, connect micro-USB first and then power, and run "
                "unbrick-step.bat."
            ),
        ),
        Step(
            id="twrp-verify",
            title="Confirm TWRP is running",
            what="Check that recovery answers adb.",
            why=(
                "TWRP is where the amonet update, stock firmware and Magisk go. If "
                "the tablet booted Fire OS instead, the unlock did not take."
            ),
            do="Nothing. Rebirth asks the tablet.",
            expect="ro.twrp.version returns a version.",
            risk="None.",
            source=UNLOCK_PAGE,
            gate=_twrp_present,
            command=lambda ctx: _adb_command(ctx, "shell", "getprop", "ro.twrp.version"),
        ),
    ]


def _lineage_steps(device, ctx: Context) -> List[Step]:
    return [
        Step(
            id="amonet-latest",
            title="Make sure the exploit is the current release",
            what="Flash the latest amonet-trona ZIP in TWRP if this tablet was unlocked with an older one.",
            why=(
                "The ROM thread says to update amonet before LineageOS 24.0. "
                "amonet-trona v1.2.0 fixes TWRP occasionally being replaced by the "
                "stock recovery, which would take your only recovery away."
            ),
            do=(
                "If you unlocked with this run, it already installed v1.2.0: tick "
                "this off and move on. Otherwise copy amonet-trona-v1.2.0.zip to "
                "the tablet and install it in TWRP > Install, then come back."
            ),
            expect="The tablet is unlocked, in TWRP, and running the current amonet release.",
            risk="Low. Flashing the ZIP in TWRP is how the exploit is updated.",
            source=LINEAGE_THREAD,
            manual=True,
        ),
        Step(
            id="rom-files",
            title="Download LineageOS 24.0, recovery.img and MindTheGapps",
            what="Fetch the ROM, the LineageOS recovery image, and GApps from their releases.",
            why=(
                "LineageOS 24.0 for trona is a beta published in "
                "amazon-oss/releases as lineage-24-trona-v0.1. It installs through "
                "LineageOS recovery, not TWRP, so recovery.img is needed as well as "
                "the ROM. MindTheGapps 17 is the arm64 package for Android 15."
            ),
            do=(
                "Nothing. Rebirth picks the newest lineage-24-trona build and "
                "downloads all three. Pass --rom, --recovery or --gapps to use files "
                "you already have."
            ),
            expect="The ROM ZIP, recovery.img and the GApps ZIP are in the workspace.",
            risk="None. Nothing is flashed yet.",
            source=LINEAGE_PAGE,
            prepare=ensure_rom_files,
        ),
        Step(
            id="boot-fastboot",
            title="Reboot into the hacked fastboot",
            what="Restart the tablet into the unlocked bootloader.",
            why=(
                "recovery.img is written with fastboot, not from TWRP. amonet's "
                "fastboot is unlocked, so it accepts the write."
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
            what="Write recovery.img and restart into it.",
            why=(
                "LineageOS 24.0 for trona is installed by LineageOS recovery, which "
                "replaces TWRP in the recovery partition. The ROM and GApps are "
                "then sideloaded from the PC."
            ),
            do=(
                "Nothing. Rebirth flashes recovery.img and reboots into it. If the "
                "release lists more images, the thread says to flash those first "
                "with `fastboot flash <partition> <file>`."
            ),
            expect="fastboot reports OKAY, then the LineageOS recovery menu appears.",
            risk=(
                "Medium. Only recovery is written; LK, preloader and TZ are never "
                "touched. Keep the cable connected until the reboot."
            ),
            source=LINEAGE_THREAD,
            note=(
                "If fastboot cannot see the tablet on Windows, the ROM thread links "
                "a WinUSB fastboot build:\n  %s" % WINDOWS_FASTBOOT
            ),
            gate=_fastboot_present,
            command=lambda ctx: _flash_recovery_command(ctx),
            destructive=True,
        ),
        Step(
            id="format-data",
            title="Format data in LineageOS recovery",
            what="Erase Fire OS's user data so Android 15 can start clean.",
            why=(
                "LineageOS 24.0 forces encryption, so it cannot inherit Amazon's "
                "encrypted /data. This also removes the old Amazon account and is "
                "required when coming from LineageOS 18.1."
            ),
            do=(
                "On the tablet: Factory reset > Format data / factory reset > "
                "confirm. This erases everything on internal storage."
            ),
            expect="Recovery reports the format finished, and the main menu returns.",
            risk="Erases all user data. Copy anything you want to keep off the tablet first; the tablet does not charge in recovery, so keep it above 50%.",
            source=LINEAGE_THREAD,
            manual=True,
        ),
        Step(
            id="sideload-rom",
            title="Sideload LineageOS 24.0",
            what="Send the ROM ZIP to recovery over adb.",
            why=(
                "LineageOS recovery has no file browser; it installs from a "
                "sideload. This replaces the system partition with Android 15."
            ),
            do=(
                "On the tablet choose Apply update > Apply from ADB. Then run this "
                "step: Rebirth sends the ZIP and prints the percentage. Do not "
                "unplug the cable."
            ),
            expect="Recovery reports the install finished and returns to the menu.",
            risk="Medium. Interrupting the sideload leaves the tablet needing recovery again, which is still installed.",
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
                "Without it there is no Play Store and no Google account support. "
                "Flash it before the first boot, in the same recovery session."
            ),
            do=(
                "Choose Apply update > Apply from ADB again and run this step. "
                "Recovery will say the signature verification failed: press Yes on "
                "the tablet. That is expected for GApps and is not an error."
            ),
            expect="Recovery reports the GApps install finished.",
            risk="Low. If it fails or you answer No, the ROM still boots without Google apps; sideload them again later.",
            source=LINEAGE_THREAD,
            note="The APK set is arm64 for Android 15 (MindTheGapps 17). The ARM/ARM64 mix-up that breaks the Echo Show does not apply here.",
            manual=True,
            allow_fail=True,
            gate=_sideload_ready,
            command=lambda ctx: _sideload_command(ctx, "gapps"),
        ),
        Step(
            id="rom-reboot",
            title="Reboot into LineageOS",
            what="Start Android 15 for the first time.",
            why="First boot takes several minutes: it is building the runtime and encrypting data, not stuck.",
            do="Nothing. If adb has already dropped, choose Reboot system now in recovery.",
            expect="The LineageOS boot animation, then the Android setup screen.",
            risk="None.",
            source=LINEAGE_THREAD,
            allow_fail=True,
            command=lambda ctx: _adb_command(ctx, "reboot"),
        ),
    ]


def steps(device, option: FirmwareOption, ctx: Context) -> List[Step]:
    common = _unlock_steps(device, ctx)
    if option.id == "lineageos":
        return common + _lineage_steps(device, ctx)
    return common
