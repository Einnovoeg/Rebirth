"""Echo Show 8 (1st gen) - crown, and Echo Show 5 (2nd gen) - cronos.

Both boards walk the same chain as the Show 5 (1st gen):

  fastboot (stock LK)
      -> amonet's bootrom payload
          -> patched preloader
              -> patched LK (kaeru)
                  -> TWRP

What differs is the payload. amonet-crown and amonet-cronos each carry their own
preloader, LK, TWRP and LineageOS build, and the three Show packages look the
same inside: every one of them extracts to a fastbrick script next to a bin
folder. Handing one board's package to another leaves the Show in a boot loop.
So each board gets a ShowProfile here, and every file this module looks for is
named after the board it belongs to.

The exploit is R0rt1z2's amonet, published on XDA. Rebirth runs the vendor's
fastbrick script unchanged and repackages nothing. The crown and cronos releases
are XDA attachments; Rebirth downloads the pinned archive itself, checks its
SHA-256, name and layout, extracts it and runs it. Stock restore OTAs come from
FTVDB's public firmware database and are checked against its MD5.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import time
import zipfile
from dataclasses import dataclass
from typing import List, Optional

from .. import detect, downloads, drivers, guides, modes, ui
from ..catalog import FirmwareOption, firmware_verdict
from ..runner import Context, Step, Stop
from ..shellquote import device_name, quote
from ..state import serial_token
from . import magisk
from .packages import restore_zip_modes

LINEAGE_PAGE = "https://github.com/amazon-oss/releases/releases"

FASTBRICK_NAMES = ("fastbrick.bat", "fastbrick.ps1", "fastbrick.sh")
FASTBOOT_WAIT_SECONDS = 20


@dataclass(frozen=True)
class ShowProfile:
    codename: str
    label: str
    model: str
    # The amonet package, and the file name pattern that identifies it. The
    # pattern is the guard against running another board's package.
    amonet: str
    amonet_pattern: str
    amonet_page: str
    # The LineageOS release, from amazon-oss/releases.
    lineage_pattern: str
    lineage_asset: str
    lineage_tag: str
    lineage_label: str
    lineage_page: str
    # Amazon's OTA for the restore target, once the .bin is renamed.
    ota_pattern: str
    firmware_page: str
    # FTVDB device ID used to look up the newest stock OTA automatically.
    firmware_id: str = ""
    amonet_filename: str = ""
    amonet_url: str = ""
    amonet_sha256: str = ""


CROWN = ShowProfile(
    codename="crown",
    label="Echo Show 8 (1st gen)",
    model="C7H6N3",
    amonet="amonet-crown",
    amonet_pattern="amonet-crown-v*.zip",
    amonet_page=(
        "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-1st-gen-2019-crown.4766687/"
    ),
    amonet_filename="amonet-crown-v2.0.2.zip",
    amonet_url="https://xdaforums.com/attachments/amonet-crown-v2-0-2-zip.6404630/",
    amonet_sha256="45dd602d5ace0cbf477b3a955f4e74bdf471fb792476ad482b7640fee250742a",
    lineage_pattern="lineage-*-crown*.zip",
    lineage_asset="lineage-*-crown.zip",
    lineage_tag="lineage-18.1-crown-",
    lineage_label="LineageOS 18.1 for crown",
    lineage_page=(
        "https://xdaforums.com/t/rom-unofficial-11-crown-lineageos-18-1-for-the-amazon-echo-show-8-2019.4766709/"
    ),
    ota_pattern="update-kindle-crown-*.zip",
    firmware_page="https://ftvdb.com/echo/firmware/com.amazon.crown.android.os/",
    firmware_id="com.amazon.crown.android.os",
)

CRONOS = ShowProfile(
    codename="cronos",
    label="Echo Show 5 (2nd gen)",
    model="C76N8S",
    amonet="amonet-cronos",
    amonet_pattern="amonet-cronos-v*.zip",
    amonet_page=(
        "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-2nd-gen-2021-cronos.4772596/"
    ),
    amonet_filename="amonet-cronos-v2.0.2.zip",
    amonet_url="https://xdaforums.com/attachments/amonet-cronos-v2-0-2-zip.6404643/",
    amonet_sha256="7d0139c3122f926e4c9cee62013077570aa8d6e1bb00fbd93721810a1a72972d",
    lineage_pattern="lineage-*-cronos*.zip",
    lineage_asset="lineage-*-cronos.zip",
    lineage_tag="lineage-18.1-cronos-",
    lineage_label="LineageOS 18.1 for cronos",
    lineage_page=(
        "https://xdaforums.com/t/rom-unofficial-11-cronos-lineageos-18-1-for-the-amazon-echo-show-5-2021.4772598/"
    ),
    ota_pattern="update-kindle-cronos-*.zip",
    firmware_page="https://ftvdb.com/echo/firmware/com.amazon.cronos.android.os/",
    firmware_id="com.amazon.cronos.android.os",
)

PROFILES = {profile.codename: profile for profile in (CROWN, CRONOS)}


def profile_for(codename: str) -> ShowProfile:
    try:
        return PROFILES[codename]
    except KeyError:
        raise Stop(
            "No Show profile for %r." % codename,
            "This module covers crown and cronos only.",
        )


# --------------------------------------------------------------------------- assets
def _safe_extract(archive: zipfile.ZipFile, destination: str) -> None:
    root = os.path.abspath(destination)
    for member in archive.infolist():
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The ZIP contains an unsafe path: %s" % member.filename)
    archive.extractall(destination)
    restore_zip_modes(archive, destination)


def _find(root: str, names) -> Optional[str]:
    for current, _dirs, files in os.walk(root):
        for name in names:
            if name in files:
                return os.path.join(current, name)
    return None


def _existing_archive(ctx: Context, profile: ShowProfile) -> Optional[str]:
    """This board's amonet ZIP, newest name first, in the usual two places."""
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(
            glob.glob(os.path.join(root, profile.amonet_pattern)), reverse=True
        )
        if matches:
            return matches[0]
    return None


def ensure_amonet(ctx: Context) -> None:
    profile = profile_for(ctx.device.codename)
    destination = ctx.path("amonet")
    found = _find(destination, FASTBRICK_NAMES)
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        ui.ok("%s is ready: %s" % (profile.amonet, ctx.extra["amonet_root"]))
        return

    archive_path = _existing_archive(ctx, profile)
    if not archive_path and profile.amonet_url:
        archive_target = ctx.path(profile.amonet_filename or (profile.amonet + ".zip"))
        try:
            archive_path = downloads.download(
                downloads.Asset(
                    filename=os.path.basename(archive_target),
                    label=profile.amonet,
                    sources=[
                        downloads.Source(
                            profile.amonet_url,
                            "Release file",
                            profile.amonet_sha256,
                        )
                    ],
                ),
                archive_target,
                cancel=ctx.cancel,
            )
        except Stop as error:
            raise Stop(
                "The %s package could not be downloaded." % profile.amonet,
                "Check the internet connection, then run this step again. "
                "Rebirth downloads the release ZIP itself and checks its SHA-256. "
                "(%s)" % error.message,
            )
    if not archive_path:
        raise Stop(
            "The %s package could not be downloaded." % profile.amonet,
            "Check the internet connection, then run this step again. Rebirth "
            "downloads the release ZIP itself and checks its SHA-256.",
        )
    ui.info("Using %s" % os.path.basename(archive_path))

    name = os.path.basename(archive_path).lower()
    if profile.codename not in name:
        raise Stop(
            "%s is not the %s package." % (os.path.basename(archive_path), profile.amonet),
            "Use a file named like %s. The checkers, crown and cronos packages "
            "have the same file names inside, and flashing another board's leaves "
            "the Show in a boot loop." % profile.amonet_pattern,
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
            "Delete %s and run this step again so Rebirth downloads a fresh copy."
            % archive_path,
        )
    found = _find(destination, FASTBRICK_NAMES)
    if not found:
        raise Stop(
            "The ZIP does not contain fastbrick.",
            "That is not the %s package. Delete it and run this step again so "
            "Rebirth downloads the right release." % profile.label,
        )
    ctx.extra["amonet_root"] = os.path.dirname(found)
    ui.ok("Extracted to %s" % ctx.extra["amonet_root"])


def _amonet_root(ctx: Context) -> str:
    cached = ctx.extra.get("amonet_root")
    if cached and os.path.isdir(cached):
        return cached
    found = _find(ctx.path("amonet"), FASTBRICK_NAMES)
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
) -> str:
    """Use a file that is already here, or download it from its GitHub release."""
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
            "That is usually a network or GitHub API problem. Check the internet "
            "connection, then run this step again.",
        )
    asset = downloads.Asset(
        filename=downloads.safe_name(source.url, "download.zip"),
        label=label,
        sources=[source],
    )
    return downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)


def ensure_rom_files(ctx: Context) -> None:
    profile = profile_for(ctx.device.codename)
    _fetch_github(
        ctx,
        "rom",
        "amazon-oss/releases",
        profile.lineage_asset,
        profile.lineage_tag,
        profile.lineage_pattern,
        profile.lineage_label,
    )
    _fetch_github(
        ctx,
        "gapps",
        "MindTheGapps/11.0.0-arm",
        "MindTheGapps-11.0.0-arm-*.zip",
        "",
        "MindTheGapps-11*.zip",
        "MindTheGapps 11 (ARM)",
    )


def stock_ota_asset(profile: ShowProfile) -> Optional[downloads.Asset]:
    """Newest live OTA for this Show from FTVDB, saved as .zip for TWRP."""
    return downloads.ftvdb_asset(
        profile.firmware_id,
        "update-kindle-%s-*.bin" % profile.codename,
        "Stock %s OTA" % profile.codename,
        as_zip=True,
    )


def ensure_stock_ota(ctx: Context) -> str:
    """Fetch the stock OTA automatically, or reuse a copy already on disk."""
    profile = profile_for(ctx.device.codename)
    explicit = ctx.extra.get("stock")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("The stock OTA was not found: %s" % path, "Pass the path again.")
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, profile.ota_pattern)))
        if matches:
            ctx.extra["stock"] = matches[0]
            ui.ok("The stock OTA is already here: %s" % os.path.basename(matches[0]))
            return matches[0]
    asset = stock_ota_asset(profile)
    if asset is None:
        raise Stop(
            "The stock %s OTA could not be found on FTVDB." % profile.codename,
            "Check the internet connection, then run this step again. Rebirth "
            "fetches the newest FTVDB record itself and checks its MD5.",
        )
    path = downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)
    ctx.extra["stock"] = path
    return path


def _find_ota(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    return _find_rom(
        ctx,
        "stock",
        profile.ota_pattern,
        "The stock OTA",
        "Rebirth downloads update-kindle-%s-*.bin from FTVDB and saves it as a "
        ".zip. Run this step again to retry the download." % profile.codename,
    )


# --------------------------------------------------------------------------- checks
def read_build(serial: str = "") -> Optional[int]:
    adb = detect.find_tool("adb")
    if not adb:
        return None
    args = [adb]
    token = serial_token(serial)
    if token:
        args += ["-s", token]
    code, out, _ = detect.run(
        args + ["shell", "getprop", "ro.build.version.number"], timeout=10
    )
    if code != 0:
        return None
    digits = re.sub(r"\D", "", out or "")
    return int(digits) if digits else None


def _adb_answers() -> bool:
    adb = detect.find_tool("adb")
    if not adb:
        return False
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "recovery"):
            return True
    return False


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


def _booted_unlocked(codename: str) -> Optional[str]:
    """A note when a booted Show reports an unlocked bootloader.

    A Fire OS or LineageOS install on an unlocked board says so through its boot
    properties. An absent property proves nothing, so a locked or unreadable
    Show returns None and the real step still runs.
    """
    adb = detect.find_tool("adb")
    if not adb:
        return None
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    serial = ""
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            serial = parts[0]
            break
    if not serial:
        return None
    product = _adb_getprop(adb, serial, "ro.product.device").lower()
    if not product.startswith(codename):
        return None

    if _adb_getprop(adb, serial, "ro.boot.flash.locked") == "0":
        return "the Show booted with an unlocked bootloader (ro.boot.flash.locked=0)"
    if _adb_getprop(adb, serial, "ro.boot.vbmeta.device_state").lower() == "unlocked":
        return "the Show booted with an unlocked bootloader (vbmeta device state: unlocked)"
    verified = _adb_getprop(adb, serial, "ro.boot.verifiedbootstate").lower()
    if verified in ("orange", "yellow"):
        return "the Show booted with an unlocked bootloader (verifiedbootstate: %s)" % verified
    return None


def _fastboot_saw(text: str) -> bool:
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1] == "fastboot":
            return True
    return False


def _fastboot_candidates(ctx: Context) -> List[str]:
    candidates: List[str] = []
    try:
        root = _amonet_root(ctx)
    except Stop:
        root = ""
    if root:
        for name in ("fastboot.exe", "fastboot"):
            bundled = os.path.join(root, "bin", name)
            if os.path.isfile(bundled):
                candidates.append(bundled)
                break
    path = detect.find_tool("fastboot")
    if path:
        candidates.append(path)
    unique: List[str] = []
    seen = set()
    for candidate in candidates:
        key = os.path.normcase(os.path.abspath(candidate))
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _fastboot_sees(tool: str, timeout: int = 8) -> bool:
    _code, out, _err = detect.run([tool, "devices"], timeout=timeout)
    return _fastboot_saw(out)


def _fastboot_tool(ctx: Context) -> str:
    """The binary that saw the device, so the flash uses the same one."""
    chosen = ctx.extra.get("fastboot")
    if chosen and os.path.isfile(chosen):
        return chosen
    return detect.find_tool("fastboot") or "fastboot"


def _serial_args(ctx: Context) -> List[str]:
    serial = serial_token(ctx.serial)
    return ["-s", serial] if serial else []


def _adb_command(ctx: Context, *args: str) -> List[str]:
    adb = detect.find_tool("adb") or "adb"
    return [adb] + _serial_args(ctx) + list(args)


def _adb_prefix(ctx: Context) -> str:
    prefix = quote(detect.find_tool("adb") or "adb")
    serial = serial_token(ctx.serial)
    return "%s -s %s" % (prefix, serial) if serial else prefix


def _fastboot_command(ctx: Context, *args: str) -> List[str]:
    return [_fastboot_tool(ctx)] + _serial_args(ctx) + list(args)


def _kaeru_marker(ctx: Context) -> Optional[str]:
    """The kaeru build, when the Show is in amonet's hacked fastboot."""
    for tool in _fastboot_candidates(ctx):
        _code, out, _err = detect.run([tool, "devices"], timeout=8)
        if not _fastboot_saw(out):
            continue
        _code, out, err = detect.run([tool, "getvar", "kaeru-version"], timeout=8)
        marker = detect.getvar_value(
            (out or "") + "\n" + (err or ""), "kaeru-version"
        )
        if marker:
            ctx.extra["fastboot"] = tool
            return marker
    return None


def _fastbrick_done(ctx: Context) -> Optional[str]:
    """A note when the unlock already happened, so fastbrick is never re-run."""
    version = _twrp_version()
    if version:
        return "TWRP %s already answers adb" % version
    booted = _booted_unlocked(ctx.device.codename)
    if booted:
        return booted
    marker = _kaeru_marker(ctx)
    if marker:
        return "the Show is in hacked fastboot (kaeru %s)" % marker
    return None


def _fastboot_present(ctx: Context) -> Optional[str]:
    tools = _fastboot_candidates(ctx)
    if not tools:
        return "fastboot is not installed."

    deadline = time.monotonic() + FASTBOOT_WAIT_SECONDS
    announced = False
    while True:
        for tool in tools:
            if _fastboot_sees(tool):
                ctx.extra["fastboot"] = tool
                return None
        if time.monotonic() >= deadline:
            break
        if not announced:
            ui.info(
                "Waiting up to %d seconds for the Show to appear in fastboot..."
                % FASTBOOT_WAIT_SECONDS
            )
            announced = True
        time.sleep(1.5)

    details = []
    for tool in tools:
        _code, out, err = detect.run([tool, "devices"], timeout=10)
        lines = (out or err).strip().splitlines()
        details.append("  %s -> %s" % (tool, lines[0] if lines else "no output"))
    return (
        "fastboot cannot see the Show after %d seconds.\n%s\n"
        "Check that the screen says FASTBOOT and the cable is in the Show's back "
        "port. If `fastboot devices` lists it in a terminal, Rebirth is looking at "
        "a different fastboot." % (FASTBOOT_WAIT_SECONDS, "\n".join(details))
    )


def _twrp_present(ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        return "adb is not installed."
    if not _adb_answers():
        marker = _kaeru_marker(ctx)
        if marker:
            return (
                "The Show is in hacked fastboot (kaeru %s), not TWRP.\n"
                "Unplug its power, hold VOLUME UP, plug the power back in, and let "
                "go when the TWRP screen appears. Then try this step again." % marker
            )
        return "No device answers adb."
    version = _twrp_version()
    if version:
        ui.ok("TWRP %s" % version)
        return None
    return "The device answers adb but not as TWRP (ro.twrp.version is empty)."


# --------------------------------------------------------------------------- gates
def gate_firmware(ctx: Context) -> Optional[str]:
    # The device itself wins over anything typed in: a typo must not talk the
    # gate past a build the bootloader is really on.
    build = read_build(ctx.serial)
    if build is None:
        supplied = ctx.extra.get("build")
        if supplied:
            digits = re.sub(r"\D", "", str(supplied))
            build = int(digits) if digits else None
    if build is None:
        if ctx.dry_run:
            ui.warning(
                "No build read (this model has no adb in Fire OS). The real run "
                "asks for it before anything is written."
            )
            return None
        if ctx.assume_yes:
            return (
                "The Fire OS build could not be read, and this run is unattended.\n"
                "This model has no adb in Fire OS, so the build has to be typed in. "
                "Run this target without -y, or let Rebirth read it from a booted "
                "LineageOS install."
            )
        ui.warning(
            "Could not read the build over adb. That is normal here: Fire OS on "
            "this model has no USB debugging."
        )
        answer = ui.ask(
            "Fire OS build (Settings > Device Options > About > Device Software "
            "Version), blank if unsure"
        )
        digits = re.sub(r"\D", "", answer)
        if not digits:
            return (
                "No build was given, so Rebirth cannot tell whether this Show is on "
                "a patched release.\nRead it in Settings > Device Options > About > "
                "Device Software Version and run this step again."
            )
        build = int(digits)
    level, message = firmware_verdict(ctx.device, build)
    if level == "blocked":
        return message
    if level == "warn":
        ui.warning(message)
    else:
        ui.ok(message)
    return None


# --------------------------------------------------------------------------- steps
def steps(device, option: FirmwareOption, ctx: Context) -> List[Step]:
    profile = profile_for(device.codename)
    label = device.name
    common: List[Step] = [
        Step(
            id="offline",
            title="Keep the Show off Wi-Fi",
            what="Leave the %s disconnected from Wi-Fi until the unlock is finished." % label,
            why=(
                device.firmware_note
                + " An OTA can move the Show onto a patched build silently in the "
                "background, and then the route is gone."
            ),
            do=(
                "If the Show is already on Wi-Fi, go to Settings > Device Options > "
                "About and write down the build number. Then unplug it from the "
                "network (forget the network, or block it at the router) until this "
                "run is done."
            ),
            expect="The Show is not reachable on your network and has no pending update.",
            risk="An OTA arriving mid-unlock can leave the Show on a patched build.",
            source=profile.amonet_page,
            manual=True,
        ),
        Step(
            id="modes",
            title="The modes this Show uses (there is no developer mode)",
            what=(
                "Fire OS on this model has no Developer Options, no USB debugging "
                "and no adb. The way in is the bootloader."
            ),
            why=(
                "People lose hours looking for a USB-debugging switch that does not "
                "exist on this device. Nothing in Settings enables adb, and no app "
                "can change that. The stock bootloader is reachable only with the "
                "three-key gesture, and the unlock remaps the keys afterwards, so "
                "the button you need depends on whether the exploit has run yet."
            ),
            do="Nothing yet. Read the table, then follow the gesture in the fastboot step.",
            diagram=modes.card(device),
            expect="You know which mode you need next, and which keys reach it.",
            risk="None.",
            source=profile.amonet_page,
            note="`rebirth modes %s` prints this table at any time." % device.codename,
        ),
        Step(
            id="firmware",
            title="Check the Fire OS build before anything else",
            what="Read the installed build and decide whether fastbrick can open this bootloader.",
            why=(
                "Build 8848 (Fire OS 6575.1) ships a bootloader patch that makes "
                "fastbrick fail after the handshake: the send completes and the "
                "unlock is refused. On the Show 5 2nd gen Amazon reverted it in "
                "8851; on the Show 8 the patched LK and TEE are still in 8851. "
                "This check is read-only."
            ),
            do="Nothing yet. Rebirth reads the build over adb if it can, and asks if it cannot.",
            expect="A build number and a green light, or a clear refusal.",
            risk="None. Reading a property writes nothing.",
            source=profile.amonet_page,
            gate=gate_firmware,
        ),
        Step(
            id="drivers",
            title="Windows USB drivers, installed for you",
            what="Install Android platform-tools and the bootloader driver, or check that they are already there.",
            why=(
                "fastbrick talks to the bootloader, and Windows needs a driver bound "
                "to that interface. Google's own driver package does not list "
                "0bb4:0c01, which is the one this Show uses, so the driver has to "
                "come from the Microsoft Update Catalog. Rebirth installs it with "
                "pnputil instead of asking you to copy a PowerShell block."
            ),
            do=(
                "Nothing, on Windows: Rebirth checks the driver store and offers to "
                "install anything missing. Windows asks for Administrator once; open "
                "a new terminal afterwards so PATH is fresh. On Linux or macOS there "
                "is nothing to install."
            ),
            expect="The step reports every driver piece present, and `adb devices` lists the Show once it boots.",
            risk="None for the Show. Driver installation changes this PC.",
            source=profile.amonet_page,
            note="Not needed on Linux or macOS for this route, though Linux needs the udev rules in docs/WINDOWS.md.",
            gate=drivers.gate,
            command=drivers.install_command,
            console=True,
        ),
        Step(
            id="amonet",
            title="Get and extract the amonet package",
            what="Unpack the %s package next to the other assets." % profile.amonet,
            why=(
                "This is R0rt1z2's exploit package for this board: a bootrom "
                "payload, a preloader payload, a patched LK, TWRP and the fastbrick "
                "driver script. Rebirth does not modify it; it downloads the "
                "release ZIP, checks its SHA-256 and name, and runs the vendor's "
                "own script."
            ),
            do=(
                "Nothing. Rebirth downloads %s, checks that the name is this "
                "board's and that fastbrick is inside, and extracts it."
                % profile.amonet
            ),
            expect="fastbrick.bat, fastbrick.ps1 or fastbrick.sh exists in the extracted folder.",
            risk=(
                "None on the PC. Make sure it is this board's ZIP: the three Show "
                "packages look the same inside."
            ),
            source=profile.amonet_page,
            prepare=ensure_amonet,
        ),
        Step(
            id="fastboot-mode",
            title="Put the Show into fastboot",
            what="Boot the Show into its bootloader instead of Fire OS.",
            why=(
                "fastbrick needs the bootloader's USB interface. This model has no "
                "adb-based path into it, so the three-key gesture is the door."
            ),
            do=(
                "Unplug the Show's power. Hold MUTE + VOL- + VOL+ at the same time "
                "and keep holding. Plug the power adapter back in, still holding. "
                "Hold until the screen reads `=> FASTBOOT mode...`, then let go. "
                "Only then connect the micro-USB cable to the PC."
            ),
            diagram=guides.SHOW5_GESTURE,
            expect="The screen says FASTBOOT and the ring is not showing a normal boot.",
            risk="None. Nothing is written in this mode.",
            source=profile.amonet_page,
            manual=True,
            note=(
                "If Fire OS starts instead, one of the three keys was not held when "
                "power went in: unplug the power, let go, and start again. The USB "
                "cable goes in only after the screen changes, never before."
            ),
        ),
        Step(
            id="fastboot-verify",
            title="Confirm fastboot sees the Show",
            what="Ask the PC whether the bootloader is really there.",
            why=(
                "If Windows has no driver bound to the bootloader interface, or the "
                "gesture timed out, fastbrick would sit waiting and you would be "
                "debugging the wrong thing. Rebirth checks the fastboot copy bundled "
                "with amonet, retries while Windows enumerates, then names every "
                "binary it tried."
            ),
            do=(
                "Connect the micro-USB cable, then click Run step. Rebirth keeps "
                "checking for up to 20 seconds while Windows finishes enumerating."
            ),
            expect="One device listed, ending in `fastboot`.",
            risk="None.",
            source=profile.amonet_page,
            gate=_fastboot_present,
            command=lambda ctx: [_fastboot_tool(ctx), "devices"],
        ),
        Step(
            id="fastbrick",
            title="Run fastbrick (the unlock)",
            what="Rewrite the boot chain and install TWRP.",
            why=(
                "fastbrick sends amonet's bootrom payload, which unlocks the "
                "preloader and LK, then writes TWRP. This is the point of no return "
                "for the current boot chain: after the 10-second grace period an "
                "interruption can permanently brick the Show."
            ),
            do=(
                "Type YES when fastbrick asks. Do not unplug the Show, do not close "
                "the window, do not let the PC sleep. It can take up to five "
                "minutes, then the Show reboots into TWRP. If the Show is already "
                "unlocked, Rebirth marks this step done instead of starting "
                "fastbrick: the exploit must never run twice."
            ),
            expect="The Show reboots into TWRP (a recovery screen, not Fire OS).",
            risk=(
                "HIGH. Interrupting the boot-chain write after the grace period can "
                "brick the device. Use a stable USB port and keep power connected."
            ),
            source=profile.amonet_page,
            note=(
                "If it finishes the send and then says 'restricted on locked hw', the "
                "bootloader door is shut: the Show is on a patched build. Stop "
                "there; do not re-run it."
            ),
            confirm="Run fastbrick now? Do not interrupt it once it starts.",
            already=_fastbrick_done,
            command=lambda ctx: _fastbrick_command(ctx),
            console=True,
        ),
        Step(
            id="twrp-verify",
            title="Confirm TWRP is running",
            what="Check that recovery answers adb.",
            why=(
                "Everything after this point assumes TWRP: LineageOS and restoring "
                "stock both flash through it. If Fire OS booted instead, the unlock "
                "did not take."
            ),
            do=(
                "Nothing. Rebirth asks the Show. If it is still in fastboot, hold "
                "VOLUME UP while applying power to reach TWRP first."
            ),
            expect="ro.twrp.version returns a version string.",
            risk="None.",
            source=profile.amonet_page,
            gate=_twrp_present,
            command=lambda ctx: _adb_command(
                ctx, "shell", "getprop", "ro.twrp.version"
            ),
        ),
    ]

    if option.id == "lineageos":
        common.extend(
            [
                Step(
                    id="preflash-backup",
                    title="Make a TWRP backup before anything is erased",
                    what=(
                        "Back up the Fire OS boot and system partitions and pull the "
                        "backup to this PC."
                    ),
                    why=(
                        "The LineageOS install erases user data and overwrites system "
                        "and boot. Without this backup the only way back to Fire OS "
                        "is an Amazon OTA for %s. The Show 5 (1st gen) plan makes "
                        "this backup automatically; this board's plan does not yet, "
                        "so do it here." % profile.codename
                    ),
                    do=(
                        "In TWRP: Backup > tick Boot and System > Swipe to back up. "
                        "Then copy it off the Show:\n"
                        "  adb pull /sdcard/TWRP/BACKUPS/<serial> <folder on this PC>\n"
                        "or use TWRP's own file manager to copy it to a USB drive."
                    ),
                    expect="A TWRP backup of boot and system exists on this PC.",
                    risk="None. This step only reads the Show.",
                    source=profile.amonet_page,
                    note=(
                        "Keep that folder. It is the fastest way back to Fire OS, and "
                        "`rebirth restore-point` does not manage this board's backups."
                    ),
                    manual=True,
                ),
                Step(
                    id="rom-files",
                    title="Download LineageOS and MindTheGapps",
                    what="Fetch the two ZIPs that will be flashed, from their own releases.",
                    why=(
                        "%s is an unofficial build published in amazon-oss/releases. "
                        "MindTheGapps 11 ARM supplies the Google bits; the ARM "
                        "(32-bit) package is the one this device needs, not ARM64. "
                        "Both are on GitHub, so Rebirth downloads them itself instead "
                        "of sending you to a page." % profile.lineage_label
                    ),
                    do=(
                        "Nothing. Rebirth picks the newest %s build, downloads both "
                        "ZIPs and shows the sizes. Pass --rom or --gapps to use files "
                        "you already have." % profile.codename
                    ),
                    expect="Both ZIPs in the workspace, downloaded or already present.",
                    risk="None. Nothing is flashed yet.",
                    source=LINEAGE_PAGE,
                    prepare=ensure_rom_files,
                ),
                Step(
                    id="rom-push",
                    title="Copy the ZIPs to the Show",
                    what="Push both packages to /sdcard while TWRP is running.",
                    why="TWRP installs from the device's own storage; adb push is the reliable way in.",
                    do="Nothing. This copies about 1 GB, so give it a minute.",
                    expect="Two files on /sdcard with the same names.",
                    risk="None. This only writes to the data partition.",
                    source=profile.lineage_page,
                    command=lambda ctx: _push_command(ctx),
                ),
                Step(
                    id="rom-wipe",
                    title="Wipe data and cache",
                    what="Erase Fire OS's user data so Android can start clean.",
                    why=(
                        "LineageOS cannot inherit Amazon's encrypted /data. A clean "
                        "wipe is required, and it is also what removes the old "
                        "Amazon account from the device."
                    ),
                    do="Nothing. TWRP does it.",
                    expect="TWRP reports the wipe finished.",
                    risk="Erases everything on the Show. That is intended here.",
                    source=profile.lineage_page,
                    command=lambda ctx: " && ".join(_twrp_wipe_commands(ctx)),
                    destructive=True,
                ),
                Step(
                    id="rom-install",
                    title="Flash LineageOS",
                    what="Install the ROM ZIP from /sdcard.",
                    why="This replaces the system partition with Android 11.",
                    do="Nothing. Do not unplug the Show.",
                    expect="TWRP reports a successful install, then you return to the TWRP main screen.",
                    risk="Medium. Interrupting a system flash leaves the Show needing TWRP again, which is still installed.",
                    source=profile.lineage_page,
                    command=lambda ctx: _twrp_install_command(ctx, "rom"),
                    destructive=True,
                ),
                Step(
                    id="gapps-install",
                    title="Flash MindTheGapps",
                    what="Install the Google apps package on top of the ROM.",
                    why="Without it there is no Play Store and no Google account support.",
                    do="Nothing.",
                    expect="TWRP reports a successful install.",
                    risk="Low. If it fails, the ROM still boots without Google apps.",
                    source=profile.lineage_page,
                    command=lambda ctx: _twrp_install_command(ctx, "gapps"),
                    destructive=True,
                ),
                magisk.magisk_flash_step("LineageOS 18.1"),
                Step(
                    id="rom-reboot",
                    title="Reboot into LineageOS",
                    what="Start Android for the first time.",
                    why="First boot takes several minutes: it is building the runtime, not stuck.",
                    do="Nothing. Wait for the LineageOS boot animation to finish.",
                    expect="The Android setup screen appears.",
                    risk="None.",
                    source=profile.lineage_page,
                    command=lambda ctx: _adb_command(ctx, "reboot"),
                ),
                magisk.magisk_app_step(),
                magisk.magisk_verify_step(),
            ]
        )

    elif option.id == "root":
        # Root-only target for a Show that already runs LineageOS 18.1. Boot it
        # into TWRP (VOLUME UP while applying power), then flash only Magisk.
        return [
            magisk.magisk_flash_step("LineageOS 18.1"),
            magisk.magisk_reboot_step(),
            magisk.magisk_app_step(),
            magisk.magisk_verify_step(),
        ]

    elif option.id == "restore-stock":
        common.extend(
            [
                Step(
                    id="stock-file",
                    title="Download a stock %s OTA" % profile.codename,
                    what="Fetch the newest Amazon OTA package for this Show from FTVDB.",
                    why=(
                        "Amazon ships OTAs as .bin files that are ZIP archives. "
                        "Rebirth saves the newest live %s OTA as a .zip so TWRP "
                        "can install it, and checks it against FTVDB's MD5 and the "
                        "ZIP signature. This is the supported way back to stock."
                        % profile.codename
                    ),
                    do=(
                        "Nothing. Rebirth reads FTVDB's public database, picks the "
                        "newest live %s OTA, downloads it, verifies its MD5 and "
                        "keeps it in the workspace as a .zip." % profile.codename
                    ),
                    expect=(
                        "The OTA ZIP is downloaded and its name starts with "
                        "update-kindle-%s-." % profile.codename
                    ),
                    risk="None until it is flashed.",
                    source=profile.firmware_page,
                    prepare=ensure_stock_ota,
                ),
                Step(
                    id="stock-install",
                    title="Flash the stock OTA",
                    what="Install Amazon's firmware through TWRP.",
                    why="TWRP keeps the critical partitions intact, unlike a raw fastboot write.",
                    do="Nothing. Do not unplug the Show.",
                    expect="TWRP reports success, then the Show boots Fire OS.",
                    risk="Medium. Only flash an OTA that names %s." % profile.codename,
                    source=profile.amonet_page,
                    command=lambda ctx: _twrp_install_command(ctx, "stock"),
                    destructive=True,
                ),
            ]
        )

    return common


# --------------------------------------------------------------------------- commands
def _fastbrick_command(ctx: Context):
    root = _amonet_root(ctx)
    for name in FASTBRICK_NAMES:
        if not os.path.isfile(os.path.join(root, name)):
            continue
        if name.endswith(".bat"):
            return "cd /d %s && fastbrick.bat" % quote(root)
        if name.endswith(".ps1"):
            return (
                "cd /d %s && powershell.exe -NoProfile -ExecutionPolicy Bypass "
                "-File fastbrick.ps1" % quote(root)
            )
        # Run through sh: a ZIP unpacked by Python may not keep the execute bit.
        return "cd %s && sudo sh ./fastbrick.sh" % quote(root)
    raise Stop(
        "The amonet package has no fastbrick script.",
        "Re-run the 'Get the amonet package' step after deleting %s." % ctx.path("amonet"),
    )


def _find_rom_for(ctx: Context, key: str) -> str:
    profile = profile_for(ctx.device.codename)
    if key == "rom":
        return _find_rom(
            ctx,
            "rom",
            profile.lineage_pattern,
            "The LineageOS ZIP",
            profile.lineage_page,
        )
    if key == "gapps":
        return _find_rom(
            ctx, "gapps", "MindTheGapps-11*.zip", "MindTheGapps", profile.lineage_page
        )
    return _find_ota(ctx)


def _push_command(ctx: Context):
    prefix = _adb_prefix(ctx)
    rom = _find_rom_for(ctx, "rom")
    gapps = _find_rom_for(ctx, "gapps")
    return " && ".join(
        "%s push %s /sdcard/%s" % (prefix, quote(path), device_name(path))
        for path in (rom, gapps)
    )


def _twrp_wipe_commands(ctx: Context):
    prefix = _adb_prefix(ctx)
    return [
        "%s shell twrp wipe data" % prefix,
        "%s shell twrp wipe cache" % prefix,
    ]


def _twrp_install_command(ctx: Context, key: str):
    adb = _adb_prefix(ctx)
    path = _find_rom_for(ctx, key)
    if key == "stock":
        name = device_name(path)
        # Stock restore has no separate push step. Push the OTA to /sdcard
        # before telling TWRP to install it.
        return " && ".join(
            [
                "%s push %s /sdcard/%s" % (adb, quote(path), name),
                "%s shell twrp install %s" % (adb, quote("/sdcard/" + name)),
            ]
        )
    name = device_name(path)
    return "%s shell twrp install %s" % (adb, quote("/sdcard/" + name))
