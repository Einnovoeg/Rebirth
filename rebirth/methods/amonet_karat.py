"""Fire TV Stick 4K (2nd gen family) - GhostLock, then amonet-karat.

The 2023 4K family has no fastboot route from stock. The public unlock is two
stages:

1. **GhostLock** (CVE-2026-43499) runs a preload on the stick and leaves a root
   shell over adb. It does not survive a reboot.
2. **amonet-karat's `unlock.bat`** takes that shell, writes the kaeru bootloader,
   unlocks the bootloader and replaces the stock recovery with TWRP. That part is
   persistent.

Magisk, flashed from TWRP, is what makes root persistent. The temporary root
alone is not an unlock, and rebooting between the two stages loses it.

Only the 2nd generation family is supported: karat (4K Max, AFTKRT), mantra
(4K, AFTKM) and mantra_plus (4K Plus, AFTMA08C15). The 1st gen 4K Max is kara
and the 1st gen 4K is mantis; neither can use these files.

Fire OS 8.1.8.6 (RS8186/3977) patches GhostLock. A stick on it, or on anything
newer, cannot take the temporary root and therefore cannot be unlocked.
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from .. import detect, downloads, karatbackup, ui
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from .fireos import OTA_TV

UNLOCK_THREAD = (
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-2nd-gen-"
    "series-karat-mantra.4798951/"
)
TEMP_ROOT_THREAD = (
    "https://xdaforums.com/t/temp-root-fire-tv-stick-4k-2nd-gen-series-karat-"
    "mantra.4798627/"
)
POST_UNLOCK_THREAD = (
    "https://xdaforums.com/t/root-launcher-settings-ota-post-amonet-setup-for-"
    "fire-tv-stick-4k-2nd-gen.4800130/"
)
MAGISK_PAGE = "https://github.com/topjohnwu/Magisk/releases"
UNBRICK_NOTE = (
    "Unbricking a karat stick needs Linux: amonet's bootrom-step.sh, then "
    "fastboot-step.sh. Rebirth is Windows-native and cannot do that part."
)

# The three retail names, the product strings Fire OS reports, and the models.
PRODUCTS = ("karat", "mantra", "mantra_plus")
MODEL_IDS = ("AFTKRT", "AFTKM", "AFTMA08C15")
MODEL_NAMES = {
    "karat": "Fire TV Stick 4K Max (2nd gen), AFTKRT",
    "mantra": "Fire TV Stick 4K (2nd gen), AFTKM",
    "mantra_plus": "Fire TV Stick 4K Plus, AFTMA08C15",
}

# GhostLock matches exact kernel/build profiles. These are the ones the thread
# confirms. Anything newer than 8.1.8.5 is treated as patched until the thread
# says otherwise, because 8.1.8.6 is the build that closes the hole.
CONFIRMED_BUILDS = ("8.1.6.9", "8.1.7.4", "8.1.8.0", "8.1.8.5")
FIRST_SUPPORTED = "8.1.6.9"
FIRST_PATCHED = "8.1.8.6"

GHOSTLOCK_MARKER = "bin/preload"
AMONET_MARKER = "unlock.bat"

# adb states in which a command can be sent. TWRP reports itself as recovery.
ADB_STATES = ("device", "recovery")
MAX_UNPACKED = 512 * 1024 * 1024


# --------------------------------------------------------------------------- adb
def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _run(args: List[str], timeout: int = 30):
    return detect.run([_adb()] + list(args), timeout=timeout)


def _devices() -> List[Tuple[str, str]]:
    """Every serial adb lists with a state, including unauthorized and offline."""
    _code, out, _err = _run(["devices"], timeout=15)
    found: List[Tuple[str, str]] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("List", "*")):
            found.append((parts[0], parts[1]))
    return found


def _serial(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> str:
    """The one stick to use: the saved serial, or the only one in a wanted state.

    Returns "" when the choice is unclear. The gates turn that into a message,
    and every command then carries `-s`, so a phone on the same PC is never the
    target of the unlock.
    """
    found = [(serial, state) for serial, state in _devices() if state in states]
    if ctx.serial:
        return next((serial for serial, _state in found if serial == ctx.serial), "")
    return found[0][0] if len(found) == 1 else ""


def _serial_args(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> List[str]:
    serial = _serial(ctx, states)
    return ["-s", serial] if serial else []


def _shell(
    ctx: Context, *args: str, states: Tuple[str, ...] = ADB_STATES, timeout: int = 30
):
    return _run(_serial_args(ctx, states) + ["shell"] + list(args), timeout=timeout)


def _props(ctx: Context) -> Dict[str, str]:
    code, out, _err = _shell(ctx, "getprop", timeout=20)
    props: Dict[str, str] = {}
    if code != 0:
        return props
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("[") and "]: [" in line and line.endswith("]"):
            name, value = line[1:-1].split("]: [", 1)
            props[name] = value
    return props


# ---------------------------------------------------------------------- firmware
_VERSION = re.compile(r"(\d+\.\d+\.\d+(?:\.\d+)?)")


def fire_os_version(props: Dict[str, str]) -> str:
    """The dotted version out of `Fire OS 8.1.8.5 (RS8185.3898N)`."""
    name = props.get("ro.build.version.name", "")
    match = _VERSION.search(name or "")
    if match:
        return match.group(1)
    incremental = props.get("ro.build.version.incremental", "")
    match = _VERSION.search(incremental or "")
    return match.group(1) if match else ""


def _key(version: str) -> Tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())


def _compare(left: str, right: str) -> int:
    a, b = _key(left), _key(right)
    for index in range(max(len(a), len(b))):
        first = a[index] if index < len(a) else 0
        second = b[index] if index < len(b) else 0
        if first != second:
            return (first > second) - (first < second)
    return 0


def firmware_verdict(version: str) -> Tuple[str, str]:
    """ok, warn, blocked or unknown, with the sentence the step shows."""
    if not version:
        return (
            "unknown",
            "Fire OS did not report a version. Read it in Settings > My Fire TV > "
            "About > Fire TV, then run this step again.",
        )
    if _compare(version, FIRST_PATCHED) >= 0:
        return (
            "blocked",
            "Fire OS %s patches GhostLock, the kernel exploit the unlock needs. "
            "There is no temporary root on it, so there is no unlock." % version,
        )
    if _compare(version, FIRST_SUPPORTED) < 0:
        return (
            "blocked",
            "GhostLock does not support Fire OS %s. The thread says to update "
            "before rooting, but the current update is 8.1.8.6, which patches "
            "it: do not update blindly. Check the temp-root thread for the list "
            "of supported builds." % version,
        )
    if version in CONFIRMED_BUILDS:
        return (
            "ok",
            "Fire OS %s is one of the builds GhostLock confirms. Keep the stick "
            "off Wi-Fi until the unlock is done so it cannot update to 8.1.8.6."
            % version,
        )
    return (
        "warn",
        "Fire OS %s is inside the supported range but is not one of the builds "
        "the thread lists. GhostLock matches exact profiles: if the script never "
        "prints `Target: matched`, it will not work on this build." % version,
    )


ADB_HELP = (
    "On the stick: Settings > My Fire TV > Developer Options > ADB debugging. "
    "Use a micro-USB data cable (the power cable alone is not enough), accept "
    "the prompt on the TV, then run this step again."
)


def gate_device(ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so nothing can talk to the stick.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    names = [state for _serial_id, state in devices]
    if "unauthorized" in names:
        raise Stop(
            "The stick has not trusted this PC yet.",
            "On the TV, accept the USB debugging prompt with the remote. If no "
            "prompt appears, unplug the cable, turn ADB debugging off and on, "
            "then plug it back in and run this step again.",
        )
    if "offline" in names:
        raise Stop(
            "adb lists the stick as offline.",
            "Unplug the cable, wait five seconds, plug it back in, then run this "
            "step again. If it stays offline, restart the stick from the remote.",
        )
    usable = [serial for serial, state in devices if state in ADB_STATES]
    if not usable:
        raise Stop("No Fire TV Stick answers adb.", ADB_HELP)
    if ctx.serial and ctx.serial not in usable:
        raise Stop(
            "The stick Rebirth saved (%s) is not on adb." % ctx.serial,
            "Reconnect that stick, or run `rebirth detect` and choose this one.",
        )
    if not ctx.serial and len(usable) > 1:
        raise Stop(
            "More than one adb device answers, so the unlock could pick the wrong one.",
            "Unplug the others, or run `rebirth detect` and choose the stick, then "
            "run this step again.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "").lower()
    model = props.get("ro.product.model", "").upper()
    if "amazon" not in props.get("ro.product.manufacturer", "").lower():
        raise Stop(
            "The device on adb does not identify itself as an Amazon Fire device.",
            "It reports manufacturer %r. Connect the stick and try again."
            % props.get("ro.product.manufacturer", ""),
        )
    if product not in PRODUCTS and model not in MODEL_IDS:
        raise Stop(
            "That is not a 2nd generation Fire TV Stick 4K.",
            "It reports product %r, model %r. The unlock covers karat (4K Max "
            "2nd gen), mantra (4K 2nd gen) and mantra_plus (4K Plus) only; the "
            "1st gen kara and mantis cannot use these files.\n\nUse the Fire TV "
            "debloat target for that stick instead." % (product or "unknown", model or "unknown"),
        )
    ui.ok(
        "%s, %s, %s"
        % (
            MODEL_NAMES.get(product, model or "Fire TV Stick 4K"),
            props.get("ro.build.version.name", "Fire OS 8"),
            props.get("ro.build.version.incremental", ""),
        )
    )
    return None


def gate_firmware(ctx: Context) -> Optional[str]:
    level, message = firmware_verdict(fire_os_version(_props(ctx)))
    if level in ("blocked", "unknown"):
        raise Stop(
            message, "Do not update or downgrade blindly: " + TEMP_ROOT_THREAD
        )
    if level == "warn":
        ui.warning(message)
    else:
        ui.ok(message)
    return None


def gate_temp_root(ctx: Context) -> Optional[str]:
    code, out, _err = _shell(ctx, "su", "-c", "id", timeout=20)
    text = (out or "").strip()
    if code == 0 and "uid=0" in text:
        ui.ok("Temporary root shell is alive: %s" % text)
        return None
    raise Stop(
        "The stick has no temporary root shell.",
        "Run GhostLock's root.bat and wait for `root@karat:/ #`. If you rebooted "
        "the stick, the shell is gone: run GhostLock again. GhostLock also leaves "
        "a bind shell on port 9999 that `adb shell -t nc 127.0.0.1 9999` reaches.",
    )


def gate_recovery(ctx: Context) -> Optional[str]:
    if not _serial(ctx, ("recovery",)):
        raise Stop(
            "The stick is not in TWRP.",
            "The unlock reboots into TWRP by itself. If it booted Fire OS "
            "instead, run `boot-recovery.bat` from the amonet-karat folder and "
            "reconnect the cable, or run `adb reboot recovery`.",
        )
    code, out, _err = _shell(ctx, "getprop", "ro.twrp.version", states=("recovery",), timeout=15)
    version = (out or "").strip() if code == 0 else ""
    ui.ok("TWRP %s is running." % version if version else "TWRP is running.")
    return None


def _packages(ctx: Context, *flags: str) -> Optional[Set[str]]:
    """Package names from `pm list packages`, or only the disabled with -d."""
    code, out, _err = _shell(
        ctx, "pm", "list", "packages", *flags, states=("device",), timeout=30
    )
    if code != 0:
        return None
    return {
        line.strip().split(":", 1)[1].strip()
        for line in (out or "").splitlines()
        if line.strip().startswith("package:")
    }


def gate_ota(ctx: Context) -> Optional[str]:
    """Block the update packages with root, as the post-unlock guides do.

    Fire OS 7 and 8 answer the shell user with "Cannot disable a protected
    package" for the two OTA packages, and accept the same call from uid 0. So
    every call goes through `su -c` as one quoted string: su takes the whole
    command as a single argument, and separate words would leave it running
    only `pm`. What really changed is read back from `pm list packages -d`,
    not from the command's reply, which differs between builds.
    """
    installed = _packages(ctx)
    if installed is None:
        raise Stop(
            "Could not read the package list from the stick.",
            "Keep the cable connected and answer any adb prompt on the TV, then "
            "run this step again.",
        )
    wanted = [package for package in OTA_TV if package in installed]
    if not wanted:
        ui.warning(
            "This build has none of the packages that carry Fire OS updates, so "
            "nothing was blocked. Keep the stick off Wi-Fi until you know how it "
            "gets them."
        )
        return None
    for package in wanted:
        _shell(
            ctx,
            'su -c "pm disable-user --user 0 %s"' % package,
            states=("device",),
            timeout=60,
        )
    disabled = _packages(ctx, "-d") or set()
    blocked = [package for package in wanted if package in disabled]
    if not blocked:
        raise Stop(
            "Fire OS refused every update package (%s), so the stick can still "
            "update itself over Wi-Fi." % ", ".join(wanted),
            "Give Shell root in Magisk: open Superuser and tap Grant Superuser. "
            "Magisk 30.7 and older asks with a prompt on the TV instead. If it still "
            "refuses, keep the stick off Wi-Fi and block Amazon's update servers at "
            "the router, as the Fire TV debloat target also says.",
        )
    ui.ok("Fire OS updates are blocked: %s." % ", ".join(blocked))
    # OTA_TV[0] downloads and stages the update, so clearing it removes a
    # download that is already waiting for the next boot.
    if OTA_TV[0] in blocked:
        _shell(ctx, 'su -c "pm clear %s"' % OTA_TV[0], states=("device",), timeout=60)
        ui.ok(
            "Cleared the updater's data, which removes an update it already "
            "downloaded."
        )
    denied = [package for package in wanted if package not in disabled]
    if denied:
        ui.warning("Still enabled, so the stick can still update: %s." % ", ".join(denied))
    return None


def gate_root(ctx: Context) -> Optional[str]:
    # Only a booted Fire OS counts: TWRP's own shell is uid 0 without Magisk.
    code, out, _err = _shell(ctx, "su", "-c", "id", states=("device",), timeout=25)
    text = (out or "").strip()
    if code == 0 and "uid=0" in text:
        ui.ok("Persistent root: %s" % text)
        return None
    raise Stop(
        "The stick booted, but `su -c id` did not return uid 0.",
        "In Magisk, open Superuser and give Shell root. Magisk 30.7 and older "
        "asks with a prompt on the TV instead. Then run this step again. If "
        "Magisk is not installed, reboot to TWRP and run the Magisk step again.",
    )


# ------------------------------------------------------------------------ files
def _safe_unzip(archive: zipfile.ZipFile, destination: str) -> None:
    root = os.path.abspath(destination)
    total = 0
    for member in archive.infolist():
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The archive contains an unsafe path: %s" % member.filename)
        total += member.file_size
        if total > MAX_UNPACKED:
            raise Stop(
                "The archive unpacks to more than %d MB." % (MAX_UNPACKED // 1048576),
                "That is not one of the packages this plan expects. Download it "
                "again from the thread instead.",
            )
    archive.extractall(destination)


def _find_file(root: str, name: str) -> str:
    for base, _dirs, files in os.walk(root):
        if name in files:
            return os.path.join(base, name)
    return ""


def _is_zip(path: str) -> bool:
    """True when the file starts with a ZIP header, whatever its name."""
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"PK\x03\x04"
    except OSError:
        return False


def _local_archive(ctx: Context, needles: Tuple[str, ...]) -> str:
    """Find the user's ZIP by name, with or without a .zip suffix.

    XDA attachment downloads keep the attachment URL as the file name, for
    example ``ghostlock-karat-v1-0-4-zip.6386789``: no .zip suffix, hyphens
    instead of dots, a number after a final dot. A name match is not enough, so
    every candidate must also start with a ZIP header; the archive contents are
    checked again after unpacking.
    """
    roots = [ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")]
    found: List[Tuple[int, str]] = []
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            lower = name.lower()
            if not all(needle in lower for needle in needles):
                continue
            path = os.path.join(root, name)
            if not os.path.isfile(path) or not _is_zip(path):
                continue
            # A real .zip name wins over an extension-less attachment.
            found.append((0 if lower.endswith(".zip") else 1, path))
    if not found:
        return ""
    found.sort()
    return found[0][1]


@dataclass(frozen=True)
class Package:
    """One user-supplied ZIP: how to find it, where to unpack it, how to check it."""

    label: str
    folder: str
    needles: Tuple[str, ...]
    marker: str
    page: str


GHOSTLOCK = Package(
    "GhostLock", "ghostlock", ("ghostlock", "karat"), GHOSTLOCK_MARKER, TEMP_ROOT_THREAD
)
AMONET = Package(
    "amonet-karat", "amonet-karat", ("amonet", "karat"), AMONET_MARKER, UNLOCK_THREAD
)


def prepare_package(ctx: Context, package: Package) -> str:
    """Reuse an unpacked folder, or unpack the user's archive and check it."""
    destination = ctx.path(package.folder)
    if _find_file(destination, os.path.basename(package.marker)):
        ui.ok("%s is already unpacked." % package.label)
        return destination
    archive = _local_archive(ctx, package.needles)
    if not archive:
        raise Stop(
            "The %s ZIP is not in the workspace or Downloads." % package.label,
            "Download it from the thread:\n  %s\nPut the file in %s (or your "
            "Downloads folder) and run this step again. The file name must "
            "contain %s. A browser download keeps the XDA attachment name, "
            "like %s-zip.6386789, and that is accepted too."
            % (
                package.page,
                ctx.workdir,
                " and ".join(package.needles),
                package.needles[0],
            ),
        )
    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        with zipfile.ZipFile(archive) as opened:
            _safe_unzip(opened, destination)
    except (OSError, zipfile.BadZipFile) as error:
        raise Stop(
            "Could not unpack %s: %s" % (os.path.basename(archive), error),
            "Download it again from %s." % package.page,
        )
    if not _find_file(destination, os.path.basename(package.marker)):
        raise Stop(
            "The %s archive does not contain %s." % (package.label, package.marker),
            "That is not the release this plan expects. Download it from:\n  %s"
            % package.page,
        )
    ui.ok("%s is unpacked." % package.label)
    return destination


def _prepare_ghostlock(ctx: Context) -> str:
    return prepare_package(ctx, GHOSTLOCK)


def _prepare_amonet(ctx: Context) -> str:
    return prepare_package(ctx, AMONET)


def _script_command(folder: str, names: Tuple[str, ...]) -> str:
    script = ""
    for name in names:
        script = _find_file(folder, name)
        if script:
            break
    if not script:
        raise Stop(
            "The package does not contain %s." % " or ".join(names),
            "Delete the unpacked folder and run the package step again so the "
            "ZIP is checked and extracted clean.",
        )
    directory = os.path.dirname(script)
    if os.name == "nt":
        return 'cd /d "%s" && %s' % (directory, os.path.basename(script))
    try:
        os.chmod(script, 0o755)
    except OSError:
        pass
    return 'cd "%s" && ./%s' % (directory, os.path.basename(script))


def _ghostlock_command(ctx: Context) -> str:
    names = ("root.bat",) if os.name == "nt" else ("root.sh", "mac.sh")
    return _script_command(ctx.path(GHOSTLOCK.folder), names)


def _unlock_command(ctx: Context) -> str:
    names = ("unlock.bat",) if os.name == "nt" else ("unlock.sh",)
    return _script_command(ctx.path(AMONET.folder), names)


def prepare_magisk(ctx: Context) -> None:
    """Fetch Magisk and stage it where TWRP can install it."""
    archive = ctx.path("Magisk.apk")
    if os.path.isfile(archive) and not _is_zip(archive):
        ui.warning("The saved Magisk APK is not a ZIP; fetching it again.")
        try:
            os.remove(archive)
        except OSError:
            pass
    if not os.path.isfile(archive):
        source = downloads.github_source("topjohnwu/Magisk", "Magisk-v*.apk", "", "Magisk")
        if source is None:
            raise Stop(
                "The Magisk release could not be looked up.",
                "Download the newest Magisk APK from %s and put it in %s as "
                "Magisk.apk, then run this step again." % (MAGISK_PAGE, ctx.workdir),
            )
        archive = downloads.download(
            downloads.Asset(
                filename="Magisk.apk",
                label="Magisk",
                sources=[source],
                page=MAGISK_PAGE,
                magic="PK",
            ),
            archive,
            cancel=ctx.cancel,
        )
    code, out, err = _run(
        _serial_args(ctx) + ["push", archive, "/tmp/magisk.zip"], timeout=180
    )
    if code != 0:
        raise Stop(
            "Could not copy Magisk to the stick: %s"
            % ((out or "") + (err or "")).strip()[:300],
            "Check that the stick is still in TWRP and the cable is connected, "
            "then run this step again.",
        )
    ui.ok("Magisk is on the stick at /tmp/magisk.zip.")


def _magisk_install(ctx: Context) -> List[str]:
    return [_adb()] + _serial_args(ctx) + ["shell", "twrp", "install", "/tmp/magisk.zip"]


def _twrp_reboot(ctx: Context) -> List[str]:
    return [_adb()] + _serial_args(ctx) + ["shell", "twrp", "reboot"]


# ------------------------------------------------------------------------ steps
def _connect_step() -> Step:
    return Step(
        id="karat-connect",
        title="Connect the Stick over USB and check it",
        what="ADB over the micro-USB cable, with debugging on and the prompt accepted.",
        why=(
            "Both stages run over adb. The stick reports `karat`, `mantra` or "
            "`mantra_plus`; the file sets are not interchangeable with the 1st "
            "gen 4K Max (kara) or 4K (mantis)."
        ),
        do=(
            "On the stick: Settings > My Fire TV > Developer Options > ADB "
            "debugging. Connect a micro-USB data cable, accept the prompt on the "
            "TV with the remote, then run this step."
        ),
        expect="The stick answers adb, reports an AFTKRT/AFTKM/AFTMA08C15 model, and runs Fire OS 8.",
        risk="None. This step only reads.",
        source=UNLOCK_THREAD,
        gate=gate_device,
    )


def _firmware_step() -> Step:
    return Step(
        id="karat-firmware",
        title="Check the Fire OS build before anything else",
        what="GhostLock is a kernel exploit and only matches the builds the thread lists.",
        why=(
            "Fire OS 8.1.8.6 patches GhostLock. Without the temporary root, "
            "unlock.bat has nothing to run against, and there is no downgrade "
            "path on Windows. The sticky point is the update, not the model."
        ),
        do=(
            "Settings > My Fire TV > About > Fire TV. Compare the Fire OS "
            "version with the supported list: 8.1.6.9, 8.1.7.4, 8.1.8.0 and "
            "8.1.8.5. Keep the stick off Wi-Fi until the unlock is done."
        ),
        expect="Fire OS 8.1.6.9 to 8.1.8.5. 8.1.8.6 and newer are patched.",
        risk="None yet. This step only reads.",
        source=TEMP_ROOT_THREAD,
        gate=gate_firmware,
        note=(
            "An unlisted build inside the range may still work, but GhostLock "
            "matches exact kernel profiles. If the script never prints "
            "`Target: matched`, stop instead of forcing it."
        ),
    )


def _drivers_step() -> Step:
    return Step(
        id="karat-drivers",
        title="Windows drivers, and the exploit's false positive",
        what="Amazon's Kindle Fire drivers for adb and the recovery interface.",
        why=(
            "Windows does not bind the stick's adb and fastboot interfaces with a "
            "generic driver. The exploit also carries an unsigned preload, so "
            "Defender and browsers flag the ZIP."
        ),
        do=(
            "Install the Kindle Fire drivers from Amazon's developer page if adb "
            "has not already seen the stick. If Defender quarantines the ZIP, "
            "allow it and extract it again."
        ),
        expect="adb sees the stick without a driver error, and both ZIPs are extracted.",
        risk=(
            "None from the drivers. Do not disable Defender as a whole; allow the "
            "two downloaded files only."
        ),
        source=UNLOCK_THREAD,
        note=(
            "If adb works, this step is already done. It stays in the plan "
            "because a missing driver is the most common reason the scripts "
            "cannot see the stick."
        ),
    )


def _ghostlock_step() -> Step:
    return Step(
        id="karat-ghostlock",
        title="Run GhostLock for a temporary root shell",
        what="Unpack the GhostLock release and run its root.bat against the stick.",
        why=(
            "GhostLock's preload gets root in the running Fire OS. The shell is "
            "what unlock.bat uses; the exploit also blocks the OTA packages while "
            "it runs. It does not survive a reboot."
        ),
        do=(
            "Keep the cable connected. Press Run step: a separate console window "
            "opens and runs root.bat. The script reboots the stick, makes up to "
            "eight attempts, and stops at the root prompt `root@karat:/ #`. "
            "Rebirth does not wait for that window to close: go straight to "
            "'Confirm the temporary root shell' after you see the prompt. On a "
            "KASLR build it can take a few minutes or a few tries."
        ),
        expect=(
            "The GhostLock console shows `root@karat:/ #` (or `Su daemon ready`), "
            "then the temp-root step prints uid=0."
        ),
        risk=(
            "Do not unplug the cable while the script runs. If it fails, the "
            "stick boots normally; nothing is written to the flash."
        ),
        source=TEMP_ROOT_THREAD,
        prepare=_prepare_ghostlock,
        command=_ghostlock_command,
        console=True,
        # root.bat ends in an interactive root shell (root@karat:/ #) and then a
        # `pause`: waiting for it would hold the app on this step forever.
        detached=True,
        note=(
            "Leave the GhostLock console open at `root@karat:/ #`; do not type "
            "`exit` there. Rebooting after this loses the shell; go straight to "
            "the unlock."
        ),
    )


def _temp_root_step() -> Step:
    return Step(
        id="karat-temp-root",
        title="Confirm the temporary root shell",
        what="`adb shell su -c id` must print uid=0 before the unlock is allowed.",
        why=(
            "unlock.bat needs the shell GhostLock leaves behind. A reboot, or a "
            "failed exploit, leaves the stick without it, and the unlock cannot "
            "start."
        ),
        do=(
            "If the shell is missing, run GhostLock again. The exploit also "
            "leaves a bind shell: `adb shell -t \"nc 127.0.0.1 9999\"`."
        ),
        expect="`uid=0` on the stick, with no reboot since GhostLock finished.",
        risk="None. This step only reads.",
        source=TEMP_ROOT_THREAD,
        gate=gate_temp_root,
    )


def _package_step() -> Step:
    return Step(
        id="karat-package",
        title="Get and extract amonet-karat",
        what="Unpack the amonet-karat release so unlock.bat can be run.",
        why=(
            "The ZIP is an XDA attachment with no published hash, so Rebirth "
            "checks its name and contents instead: unlock.bat, bin/twrp.img and "
            "the fastboot payloads."
        ),
        do=(
            "Download amonet-karat-v1.4.0.zip from the unlock thread and put it "
            "in the workspace, or in Downloads. Then run this step."
        ),
        expect="`unlock.bat` and `bin/` are in the workspace.",
        risk="None. Nothing is run yet.",
        source=UNLOCK_THREAD,
        prepare=_prepare_amonet,
    )


def _unlock_step() -> Step:
    return Step(
        id="karat-unlock",
        title="Run unlock.bat (the unlock)",
        what="Write kaeru, unlock the bootloader and install TWRP.",
        why=(
            "The script takes the temporary root, patches LK with kaeru, rewrites "
            "the IDME data so the bootloader is unlocked, and replaces the stock "
            "recovery with TWRP. This is the part that persists."
        ),
        do=(
            "The console opens unlock.bat. Accept its disclaimer, keep the stick "
            "connected, and wait for `Unlock OK` and `Rebooting to TWRP...`. Do "
            "not unplug it during the write."
        ),
        expect="`Unlock OK`, then the stick reboots into TWRP.",
        risk=(
            "High. A failed write can brick the stick, and unbricking needs "
            "Linux. " + UNBRICK_NOTE
        ),
        source=UNLOCK_THREAD,
        confirm="Write the unlocked bootloader and TWRP to this stick?",
        destructive=True,
        gate=gate_temp_root,
        command=_unlock_command,
        console=True,
        note="If it reboots to Fire OS instead of TWRP, run boot-recovery.bat.",
    )


def _twrp_step() -> Step:
    return Step(
        id="karat-twrp",
        title="Confirm TWRP is running",
        what="The stick should be in TWRP with adb in recovery mode.",
        why=(
            "TWRP is where Magisk and stock firmware go. The stick has no "
            "touchscreen, so the options are an OTG mouse and keyboard, or "
            "TWRP's own `twrp` command over adb."
        ),
        do=(
            "If the stick booted Fire OS, run `boot-recovery.bat` from the "
            "amonet-karat folder and reconnect the cable, or run "
            "`adb reboot recovery` from a booted system."
        ),
        expect="`adb devices` lists the stick as `recovery`, and the TWRP screen is up.",
        risk="None. This step only reads.",
        source=UNLOCK_THREAD,
        gate=gate_recovery,
    )


def _backup_step() -> Step:
    return Step(
        id="karat-backup",
        title="Save boot, system and vendor before Magisk",
        what=(
            "Pull the boot, system and vendor partitions to this PC as image "
            "files, with a SHA-256 for each."
        ),
        why=(
            "Magisk patches the boot image. A bad patch leaves the Stick in a "
            "boot loop with no Fire OS to boot, and a re-unlock is not possible. "
            "With these images on the PC the stock boot chain goes back on from "
            "Windows: boot TWRP, run one restore command, reboot."
        ),
        do=(
            "Nothing. Keep the Stick in TWRP with the cable connected. Rebirth "
            "reads the three partitions and writes them to a restore-point "
            "folder in the workspace."
        ),
        expect=(
            "A folder with boot.img, system.img, vendor.img, manifest.json and "
            "RESTORE.md, and a line saying the PC copy was verified."
        ),
        risk=(
            "None. This step only reads the Stick's partitions; nothing is "
            "written to it."
        ),
        source=POST_UNLOCK_THREAD,
        gate=gate_recovery,
        prepare=karatbackup.create,
        note=(
            "TWRP's own backup command cannot select vendor on this Stick, so the "
            "images are pulled from the block devices and written back with "
            "`dd`, the route the post-unlock guide uses for boot. Restore with "
            "`rebirth restore-point --restore NAME`, or read RESTORE.md for the "
            "commands."
        ),
    )


def _magisk_step() -> Step:
    return Step(
        id="karat-magisk",
        title="Flash Magisk for persistent root",
        what="Download Magisk, push it to the stick and install it with TWRP.",
        why=(
            "The unlock gives an unlocked boot chain and TWRP, not root that "
            "survives a reboot. Magisk patches the boot image, which is what "
            "makes `su` permanent."
        ),
        do=(
            "Nothing beyond keeping the stick in TWRP. Rebirth downloads the "
            "newest Magisk and runs `twrp install /tmp/magisk.zip`."
        ),
        expect="TWRP reports the Magisk install finished without an error.",
        risk=(
            "Low. Only Magisk's own boot patch is written; the system partition "
            "is not touched."
        ),
        source=MAGISK_PAGE,
        destructive=True,
        gate=gate_recovery,
        prepare=prepare_magisk,
        command=_magisk_install,
        note="The APK is a flashable ZIP; Rebirth pushes it as magisk.zip.",
    )


def _reboot_step() -> Step:
    return Step(
        id="karat-reboot",
        title="Reboot into Fire OS",
        what="Leave TWRP and let the stick boot with the patched boot image.",
        why="Magisk applies its root patch on the first boot after the flash.",
        do="Nothing. The stick reboots and Fire OS starts.",
        expect="The home screen appears.",
        risk="None. Do not pull the power while it boots.",
        source=UNLOCK_THREAD,
        command=_twrp_reboot,
    )


def _verify_step() -> Step:
    return Step(
        id="karat-verify",
        title="Verify the persistent root",
        what="`adb shell su -c id` has to print uid=0 after the reboot.",
        why=(
            "This is the difference between an unlocked stick and a rooted one. "
            "If su is missing, Magisk did not patch the boot image, or Shell has "
            "no root grant."
        ),
        do=(
            "In Magisk, open Superuser and give Shell root; Magisk 30.7 and "
            "older asks with a prompt on the TV instead. Then run `adb shell su "
            "-c id`; reboot to TWRP and flash Magisk again if it still fails."
        ),
        expect="uid=0, and `adb shell su -c getprop ro.build.version.name` prints Fire OS 8.",
        risk="None. This step only reads.",
        source=UNLOCK_THREAD,
        gate=gate_root,
        note=(
            "After this, stock firmware goes on through TWRP (a .bin renamed to "
            ".zip), and Magisk survives it if you flash it again. The next step "
            "blocks the updates that would undo all of this."
        ),
    )


def _ota_step() -> Step:
    return Step(
        id="karat-ota",
        title="Block Fire OS updates, or an update removes the root",
        what=(
            "Disable the packages that download and install Fire OS updates, the "
            "same ones the Fire TV debloat target disables."
        ),
        why=(
            "An update writes a new boot image, and Magisk's root lives in the one "
            "it patched: `su` stops working. It also closes GhostLock, and 8.1.8.6 "
            "is the build that patches it, so the temporary root never comes back. "
            "An unlocked stick you cannot update is better than a locked one."
        ),
        do=(
            "Nothing. Rebirth runs `pm disable-user` and `pm clear` on the "
            "update packages as root. Keep the stick off Wi-Fi until this step "
            "passes."
        ),
        expect=(
            "`pm list packages -d` lists the update packages as disabled, now "
            "and after the next reboot."
        ),
        risk=(
            "None to Fire OS. `pm enable` turns the packages back on if you ever "
            "want Amazon's updates again."
        ),
        source=UNLOCK_THREAD,
        gate=gate_ota,
        note=(
            "A factory reset re-enables them. If the stick refuses them, block "
            "Amazon's update servers at the router instead."
        ),
    )


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    return [
        _connect_step(),
        _firmware_step(),
        _drivers_step(),
        _ghostlock_step(),
        _temp_root_step(),
        _package_step(),
        _unlock_step(),
        _twrp_step(),
        _backup_step(),
        _magisk_step(),
        _reboot_step(),
        _verify_step(),
        _ota_step(),
    ]
