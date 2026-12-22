"""Echo Show 5 (1st gen) - checkers.

The chain, in the order it happens:

  fastboot (stock LK)
      -> amonet's bootrom payload
          -> patched preloader
              -> patched LK (kaeru)
                  -> TWRP 3.7.0_9-0

fastbrick drives the whole thing over the micro-USB cable. On Windows it is
fastbrick.bat, which is why this model is usable without Linux.

Everything here is orchestration and explanation. The exploit itself is
R0rt1z2's amonet, published on XDA; Rebirth never reimplements or repackages it.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import time
import zipfile
from typing import List, Optional

from .. import detect, downloads, drivers, guides, modes, restorepoint, ui
from ..catalog import CHECKERS, FirmwareOption, firmware_verdict
from ..runner import Context, Step, Stop
from ..shellquote import device_name, quote
from ..state import serial_token
from . import magisk
from .packages import restore_zip_modes

AMONET_ZIP = "amonet-checkers-v2.0.2.zip"
AMONET_PATTERN = "amonet-checkers-v*.zip"
XDA_THREAD = (
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-1st-gen-2019-checkers.4762900/"
)
LINEAGE_THREAD = (
    "https://xdaforums.com/t/rom-unofficial-11-checkers-lineageos-18-1-for-the-amazon-echo-show-5-2019.4763475/"
)
LINEAGE_PAGE = "https://github.com/amazon-oss/releases/releases"
FIRMWARE_PAGE = "https://ftvdb.com/echo/firmware/com.amazon.checkers.android.os/"
FIRMWARE_ID = "com.amazon.checkers.android.os"
OTA_PATTERN = "update-kindle-checkers-*.bin"

# Both hashes below were checked against the value the upstream projects publish,
# and each ZIP was opened to confirm it holds the file the plan names. They pin
# the archive copies, so a substituted or truncated download is refused.
AMONET_ARCHIVE_SHA = "770324a8ed5ab922c0383f8ba072d70fc0190cc2c879f12f67b8d6cfa3ad30ee"
BOOTROOT_SHA = "b2474113a1f3a4a8de6728ff72774761051945641e1a5ffa78ee25c2b19a809e"

AMONET_ASSET = downloads.Asset(
    filename="amonet-checkers-v2.0.1.zip",
    label="amonet-checkers",
    sources=[
        downloads.Source(
            "https://xdaforums.com/attachments/amonet-checkers-v2-0-2-zip.6404631/"
            "?hash=8579db60735d565ab8c47134c7bb8d06",
            "XDA (current release)",
        ),
        downloads.Source(
            "https://web.archive.org/web/20261003180130id_/"
            "https://xdaforums.com/attachments/amonet-checkers-v2-0-1-zip.6373840/",
            "Internet Archive (v2.0.1)",
            AMONET_ARCHIVE_SHA,
        ),
    ],
)

BOOTROOT_ASSET = downloads.Asset(
    filename="boot-root.zip",
    label="boot-root.zip",
    sources=[
        downloads.Source(
            "https://xdaforums.com/attachments/boot-root-zip.6280867/",
            "XDA",
        ),
        downloads.Source(
            "https://web.archive.org/web/20251029150719id_/"
            "https://xdaforums.com/attachments/boot-root-zip.6280867/",
            "Internet Archive",
            BOOTROOT_SHA,
        ),
    ],
)


# --------------------------------------------------------------------------- assets

def _existing_archive(ctx: Context) -> Optional[str]:
    """Any amonet-checkers ZIP already on this machine, newest name first."""
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, AMONET_PATTERN)), reverse=True)
        if matches:
            return matches[0]
    return None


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


def _amonet_root(ctx: Context) -> str:
    cached = ctx.extra.get("amonet_root")
    if cached and os.path.isdir(cached):
        return cached
    base = ctx.path("amonet")
    found = _find(base, ("fastbrick.bat", "fastbrick.sh"))
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        return ctx.extra["amonet_root"]
    raise Stop(
        "The amonet package is not extracted.",
        "Re-run the 'Get the amonet package' step (remove the step from the journal "
        "with --restart, or delete %s)." % base,
    )


def ensure_amonet(ctx: Context) -> None:
    destination = ctx.path("amonet")
    found = _find(destination, ("fastbrick.bat", "fastbrick.sh"))
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        ui.ok("amonet is ready: %s" % ctx.extra["amonet_root"])
        return

    archive_path = _existing_archive(ctx)
    if not archive_path:
        archive_path = downloads.download(
            AMONET_ASSET, ctx.path(AMONET_ASSET.filename), cancel=ctx.cancel
        )
    ui.info("Using %s" % os.path.basename(archive_path))

    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            _safe_extract(archive, destination)
    except (zipfile.BadZipFile, OSError) as error:
        raise Stop(
            "Could not extract the amonet ZIP: %s" % error,
            "Delete %s and run this step again: Rebirth downloads it for you."
            % archive_path,
        )
    found = _find(destination, ("fastbrick.bat", "fastbrick.sh"))
    if not found:
        raise Stop(
            "The ZIP does not contain fastbrick.",
            "That is not the checkers package: the crown/cronos packages use the "
            "same file names inside and leave the Show in a boot loop. Delete %s "
            "and run this step again." % archive_path,
        )
    ctx.extra["amonet_root"] = os.path.dirname(found)
    ui.ok("Extracted to %s" % ctx.extra["amonet_root"])


def _bootroot_image(ctx: Context) -> Optional[str]:
    cached = ctx.extra.get("bootroot_img")
    if cached and os.path.isfile(cached):
        return cached
    found = _find(ctx.path("bootroot"), ("boot-root.img",))
    if found:
        ctx.extra["bootroot_img"] = found
    return found


def ensure_bootroot(ctx: Context) -> None:
    image = _bootroot_image(ctx)
    if image:
        ui.ok("boot-root.img is ready: %s" % image)
        return
    archive_path = ctx.path("boot-root.zip")
    if not os.path.isfile(archive_path):
        for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
            matches = sorted(glob.glob(os.path.join(root, "boot-root*.zip")))
            if matches:
                archive_path = matches[0]
                break
        else:
            archive_path = downloads.download(
                BOOTROOT_ASSET, ctx.path("boot-root.zip"), cancel=ctx.cancel
            )
    destination = ctx.path("bootroot")
    os.makedirs(destination, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            _safe_extract(archive, destination)
    except (zipfile.BadZipFile, OSError) as error:
        raise Stop(
            "Could not extract boot-root.zip: %s" % error,
            "Delete %s and run this step again: Rebirth downloads it for you."
            % archive_path,
        )
    image = _bootroot_image(ctx)
    if not image:
        raise Stop(
            "boot-root.zip does not contain boot-root.img.",
            "That is a different device's root image. Delete %s and run this step "
            "again so the checked copy is fetched." % archive_path,
        )
    ui.ok("Extracted %s" % image)


def _find_rom(ctx: Context, key: str, pattern: str, label: str, hint: str) -> str:
    explicit = ctx.extra.get(key)
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("%s not found: %s" % (label, path), hint)
    matches = sorted(glob.glob(ctx.path(pattern)))
    if not matches:
        matches = sorted(glob.glob(os.path.join(os.path.expanduser("~"), "Downloads", pattern)))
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
            "%s could not be downloaded." % label,
            "That is usually a network or GitHub API problem. Check the internet "
            "connection, then run this step again. Rebirth downloads the file "
            "itself.",
        )
    asset = downloads.Asset(
        filename=downloads.safe_name(source.url, "download.zip"),
        label=label,
        sources=[source],
    )
    return downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)


def stock_ota_asset() -> Optional[downloads.Asset]:
    """Newest live checkers OTA from FTVDB, saved under a .zip name for TWRP."""
    return downloads.ftvdb_asset(
        FIRMWARE_ID,
        OTA_PATTERN,
        "Stock checkers OTA",
        as_zip=True,
    )


def ensure_stock_ota(ctx: Context) -> str:
    """Fetch the stock checkers OTA automatically, or reuse a local copy."""
    explicit = ctx.extra.get("stock")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("The stock OTA not found: %s" % path, "Pass the path again.")
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, "update-kindle-checkers-*.zip")))
        if matches:
            ctx.extra["stock"] = matches[0]
            ui.ok("The stock OTA is already here: %s" % os.path.basename(matches[0]))
            return matches[0]
    asset = stock_ota_asset()
    if asset is None:
        raise Stop(
            "The stock checkers OTA could not be found on FTVDB.",
            "Check the internet connection, then run this step again. Rebirth "
            "fetches the newest FTVDB record itself and checks its MD5.",
        )
    path = downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)
    ctx.extra["stock"] = path
    return path


def ensure_rom_files(ctx: Context) -> None:
    """Both LineageOS files, downloaded from their own releases."""
    _fetch_github(
        ctx,
        "rom",
        "amazon-oss/releases",
        "lineage-*-checkers.zip",
        "lineage-18.1-checkers-",
        "lineage-*-checkers*.zip",
        "LineageOS 18.1 for checkers",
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
    """The version TWRP reports, when recovery answers adb."""
    adb = detect.find_tool("adb")
    if not adb:
        return None
    code, out, _err = detect.run([adb, "shell", "getprop", "ro.twrp.version"], timeout=10)
    version = (out or "").strip()
    return version if code == 0 and version else None


def _adb_getprop(adb: str, serial: str, name: str) -> str:
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "getprop", name], timeout=10
    )
    return (out or "").strip() if code == 0 else ""


def _booted_unlocked() -> Optional[str]:
    """A note when a normally booted Show reports an unlocked bootloader.

    TWRP and amonet's fastboot are handled separately. A Fire OS or LineageOS
    install can also already be on an unlocked Show, and Android exposes that
    through its boot properties. `ro.boot.flash.locked` is 0 when the
    bootloader is unlocked; `ro.boot.verifiedbootstate` is orange or yellow for
    an unlocked or custom-key boot; `ro.boot.vbmeta.device_state` says
    `unlocked` on devices that expose it.

    An absent property is not proof of anything, so a locked or unreadable
    device returns None and the real step still runs.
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
    # adb may be answering for a different Echo on the same PC. Only the Show
    # can satisfy the Show's fastbrick step.
    product = _adb_getprop(adb, serial, "ro.product.device").lower()
    if not product.startswith("checkers"):
        return None

    locked = _adb_getprop(adb, serial, "ro.boot.flash.locked")
    if locked == "0":
        return "the Show booted with an unlocked bootloader (ro.boot.flash.locked=0)"

    vbmeta = _adb_getprop(adb, serial, "ro.boot.vbmeta.device_state").lower()
    if vbmeta == "unlocked":
        return "the Show booted with an unlocked bootloader (vbmeta device state: unlocked)"

    verified = _adb_getprop(adb, serial, "ro.boot.verifiedbootstate").lower()
    if verified in ("orange", "yellow"):
        return (
            "the Show booted with an unlocked bootloader "
            "(verifiedbootstate: %s)" % verified
        )
    return None


FASTBOOT_WAIT_SECONDS = 60
KAERU_CONFIRM_SECONDS = 9.0
MODE_CONFIRM_SECONDS = 1.2
TWRP_WAIT_SECONDS = 60
TWRP_CONFIRM_SECONDS = 8.0


def _kaeru_probe(ctx: Context):
    """Return ``(fastboot_found, kaeru_version)`` for the connected Show.

    A stock bootloader answers `kaeru-version` with an empty line or an error.
    Only a real version on the same line as the variable name proves hacked
    fastboot; `detect.getvar_value` ignores empty values and trailing lines
    such as `Finished. Total time`.
    """
    for tool in _fastboot_candidates(ctx):
        _code, out, _err = detect.run([tool, "devices"], timeout=8)
        if not _fastboot_saw(out):
            continue
        ctx.extra["fastboot"] = tool
        _code, out, err = detect.run([tool, "getvar", "kaeru-version"], timeout=8)
        marker = detect.getvar_value(
            (out or "") + "\n" + (err or ""), "kaeru-version"
        )
        return True, marker or None
    return False, None


def _kaeru_marker(ctx: Context) -> Optional[str]:
    """The kaeru build, when the Show is in amonet's hacked fastboot."""
    return _kaeru_probe(ctx)[1]


def fastboot_mode(ctx: Context) -> str:
    """Return "hacked", "stock", or "" for the Show over fastboot.

    Stock fastboot has no kaeru-version, so the unlock has not run yet. A real
    kaeru-version means the patched LK is running. No fastboot answer is "".
    """
    found, marker = _kaeru_probe(ctx)
    if not found:
        return ""
    if marker:
        return "hacked"
    # Confirm a stock answer after a short pause. A bootloader that is still
    # restarting can answer `fastboot devices` before getvar is ready.
    if MODE_CONFIRM_SECONDS > 0:
        time.sleep(MODE_CONFIRM_SECONDS)
        found, marker = _kaeru_probe(ctx)
        if not found:
            return ""
        if marker:
            return "hacked"
    return "stock"


def _fastbrick_done(ctx: Context) -> Optional[str]:
    """A note when the unlock already happened, so fastbrick is never re-run."""
    version = _twrp_version()
    if version:
        return "TWRP %s already answers adb" % version
    booted = _booted_unlocked()
    if booted:
        return booted
    marker = _kaeru_marker(ctx)
    if marker:
        return "the Show is in hacked fastboot (kaeru %s)" % marker
    return None


def _not_twrp_problem(marker: Optional[str]) -> str:
    """Explain why the Show is not in TWRP yet."""
    if marker:
        return (
            "The Show is in hacked fastboot (kaeru %s), not TWRP.\n"
            "Unplug its power, hold VOLUME UP, plug the power back in, and let "
            "go when the TWRP screen appears. Then try this step again." % marker
        )
    return (
        "The Show is in stock fastboot, not TWRP. The unlock has not run "
        "yet.\nGo back and run fastbrick, then boot TWRP by unplugging "
        "power, holding VOLUME UP, and plugging power back in."
    )


def _twrp_present(ctx: Context) -> Optional[str]:
    """Wait for TWRP instead of deciding during the reboot."""
    if not detect.find_tool("adb"):
        return "adb is not installed."
    deadline = time.monotonic() + TWRP_WAIT_SECONDS
    announced = False
    adb_seen_at = None
    fastboot_seen_at = None
    last_marker = None
    last_fastboot_found = False
    while True:
        if _adb_answers():
            fastboot_seen_at = None
            last_fastboot_found = False
            version = _twrp_version()
            if version:
                ui.ok("TWRP %s" % version)
                return None
            now = time.monotonic()
            if adb_seen_at is None:
                adb_seen_at = now
                ui.info("The Show answers adb. Waiting for TWRP to finish starting...")
            elif now - adb_seen_at >= TWRP_CONFIRM_SECONDS:
                return "The device answers adb but not as TWRP (ro.twrp.version is empty)."
        else:
            adb_seen_at = None
            now = time.monotonic()
            found, marker = _kaeru_probe(ctx)
            last_fastboot_found = found
            last_marker = marker
            if found:
                if marker:
                    return _not_twrp_problem(marker)
                if fastboot_seen_at is None:
                    fastboot_seen_at = now
                    if TWRP_CONFIRM_SECONDS <= 0:
                        return _not_twrp_problem(None)
                    ui.info(
                        "The Show answers fastboot. Waiting to see whether it is "
                        "still rebooting into TWRP..."
                    )
                elif now - fastboot_seen_at >= TWRP_CONFIRM_SECONDS:
                    return _not_twrp_problem(None)
            else:
                fastboot_seen_at = None
        if time.monotonic() >= deadline:
            break
        if not announced:
            ui.info(
                "Waiting up to %d seconds for TWRP to answer adb; the Show may "
                "still be rebooting..." % TWRP_WAIT_SECONDS
            )
            announced = True
        time.sleep(1.5)
    version = _twrp_version()
    if version:
        ui.ok("TWRP %s" % version)
        return None
    if last_fastboot_found:
        return _not_twrp_problem(last_marker)
    return (
        "No device answers adb after waiting %d seconds for TWRP. Check the "
        "cable and the Show's screen." % TWRP_WAIT_SECONDS
    )


def _fastboot_saw(text: str) -> bool:
    """True for `serial<TAB>fastboot` lines, and nothing else."""
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1] == "fastboot":
            return True
    return False


def _fastboot_candidates(ctx: Context) -> List[str]:
    """Every fastboot worth asking, starting with the one fastbrick flashes with."""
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


def _fastboot_present(ctx: Context) -> Optional[str]:
    tools = _fastboot_candidates(ctx)
    if not tools:
        return "fastboot is not installed."

    deadline = time.monotonic() + FASTBOOT_WAIT_SECONDS
    announced = False
    next_notice = 0.0
    while True:
        for tool in tools:
            if _fastboot_sees(tool):
                ctx.extra["fastboot"] = tool
                return None
        now = time.monotonic()
        if now >= deadline:
            break
        if not announced:
            ui.info(
                "Waiting up to %d seconds for the Show to appear in fastboot... "
                "It may still be rebooting." % FASTBOOT_WAIT_SECONDS
            )
            announced = True
            next_notice = now + 10.0
        elif now >= next_notice:
            ui.info("Still waiting for fastboot; the Show may still be rebooting...")
            next_notice = now + 10.0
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


def _hacked_missing_message() -> str:
    return (
        "fastboot sees the Show, but it is in stock fastboot, not hacked "
        "fastboot (kaeru-version is missing).\n"
        "The unlock has not finished. Go back and run fastbrick. If the unlock "
        "already ran, power the Show off, hold MUTE while applying power, and "
        "connect micro-USB when it reaches hacked fastboot."
    )


def _hacked_fastboot_present(ctx: Context) -> Optional[str]:
    """Gate for steps that need amonet's hacked fastboot, not stock fastboot."""
    problem = _fastboot_present(ctx)
    if problem:
        return problem
    deadline = time.monotonic() + KAERU_CONFIRM_SECONDS
    announced = False
    stock_since = None
    last_found = False
    while True:
        found, marker = _kaeru_probe(ctx)
        last_found = found
        if found and marker:
            return None
        now = time.monotonic()
        if found and stock_since is None:
            stock_since = now
            if KAERU_CONFIRM_SECONDS <= 0:
                return _hacked_missing_message()
            if not announced:
                ui.info(
                    "Fastboot answers. Waiting for the hacked bootloader (kaeru) "
                    "to answer; the Show may still be restarting..."
                )
                announced = True
        elif found and now - stock_since >= KAERU_CONFIRM_SECONDS:
            return _hacked_missing_message()
        if now >= deadline:
            break
        time.sleep(1.5)
    if not last_found:
        return (
            "fastboot stopped answering while Rebirth checked for the hacked "
            "bootloader.\nReconnect the micro-USB cable, check the Show's screen, "
            "and try this step again."
        )
    return _hacked_missing_message()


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
        ui.warning("Could not read the build over adb (no device, or adb is not authorised).")
        if ctx.assume_yes or ctx.dry_run:
            ui.warning("Continuing without a firmware check. You must confirm the build yourself.")
            return None
        answer = ui.ask(
            "Fire OS build (Settings > Device Options > About > Device Software Version), "
            "blank if unsure"
        )
        digits = re.sub(r"\D", "", answer)
        if not digits:
            ui.warning("No build given. The unlock may fail on 8848.")
            return None
        build = int(digits)
    level, message = firmware_verdict(CHECKERS, build)
    if level == "blocked":
        return message
    if level == "warn":
        ui.warning(message)
    else:
        ui.ok(message)
    return None


# --------------------------------------------------------------------------- steps

def steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    common: List[Step] = [
        Step(
            id="offline",
            title="Keep the Show off Wi-Fi",
            what="Leave the Show disconnected from Wi-Fi until the unlock is finished.",
            why=(
                "The unlock lives in a hole in the boot chain. Amazon closed it in "
                "Fire OS 6575.1 build 8848, then reopened it in 8851. An OTA can "
                "move the Show onto a build that closes the door for good, and it "
                "can happen silently in the background."
            ),
            do=(
                "If the Show is already on Wi-Fi, go to Settings > Device Options > "
                "About and write down the build number. Then unplug it from the "
                "network (forget the network, or block it at the router) until this "
                "run is done."
            ),
            expect="The Show is not reachable on your network and has no pending update.",
            risk="An OTA arriving mid-unlock can leave the Show on an unlockable build or worse.",
            source=XDA_THREAD,
            manual=True,
        ),
        Step(
            id="modes",
            title="The modes this Show uses (there is no developer mode)",
            what="Fire OS on this model has no Developer Options, no USB debugging and no adb. The way in is the bootloader.",
            why=(
                "People lose hours looking for a USB-debugging switch that does not "
                "exist on this device. Nothing in Settings enables adb, and no app "
                "can change that. The stock bootloader is reachable only with the "
                "three-key gesture, and the unlock remaps the keys afterwards, so "
                "the button you need depends on whether the exploit has run yet."
            ),
            do="Nothing yet. Read the table, then follow the gesture in the fastboot step.",
            diagram=modes.card(CHECKERS),
            expect="You know which mode you need next, and which keys reach it.",
            risk="None.",
            source=XDA_THREAD,
            note="`rebirth modes checkers` prints this table at any time.",
        ),
        Step(
            id="firmware",
            title="Check the Fire OS build before anything else",
            what="Read the installed build and decide whether fastbrick can open this bootloader.",
            why=(
                "Build 8848 (Fire OS 6575.1) ships a bootloader patch that makes "
                "fastbrick fail after the handshake: the send completes and the "
                "unlock is refused. Every other known checkers build takes the "
                "fastbrick route. This check is read-only."
            ),
            do="Nothing yet. Rebirth reads the build over adb if it can.",
            expect="A build number and a green light, or a clear refusal.",
            risk="None. Reading a property writes nothing.",
            source=XDA_THREAD,
            gate=gate_firmware,
        ),
        Step(
            id="drivers",
            title="Windows USB drivers, installed for you",
            what="Install Android platform-tools and the bootloader driver, or check that they are already there.",
            why=(
                "fastbrick talks to the bootloader, and Windows needs a driver bound "
                "to that interface. Google's own driver package does not list "
                "0bb4:0c01, which is the one the Show uses, so the driver has to come "
                "from the Microsoft Update Catalog. Rebirth installs it with pnputil "
                "instead of asking you to copy a PowerShell block."
            ),
            do=(
                "Nothing, on Windows: Rebirth checks the driver store and offers to "
                "install anything missing. Windows asks for Administrator once; open "
                "a new terminal afterwards so PATH is fresh. On Linux or macOS there "
                "is nothing to install."
            ),
            expect="The step reports every driver piece present, and `adb devices` lists the Show once it boots.",
            risk="None for the Echo. Driver installation changes this PC.",
            source=XDA_THREAD,
            note="Not needed on Linux or macOS for this route, though Linux needs the udev rules in docs/WINDOWS.md.",
            gate=drivers.gate,
            command=drivers.install_command,
            console=True,
        ),
        Step(
            id="amonet",
            title="Get and extract the amonet package",
            what="Fetch the amonet-checkers package and unpack it next to the other assets.",
            why=(
                "This is R0rt1z2's exploit package: a bootrom payload, a preloader "
                "payload, a patched LK, TWRP, and the fastbrick driver script. "
                "Rebirth does not modify it; it runs the vendor's own script."
            ),
            do="Nothing. Rebirth downloads the ZIP, checks it against the published SHA-256 and unpacks fastbrick by itself; if the network is down it prints every URL it tried.",
            expect="fastbrick.bat (Windows) or fastbrick.sh (Linux) exists in the extracted folder.",
            risk="None. This step only writes files on the PC.",
            source=XDA_THREAD,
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
            source=XDA_THREAD,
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
                "with fastbrick, retries while Windows enumerates, then names every "
                "binary it tried."
            ),
            do=(
                "Connect the micro-USB cable, then click Run step. Rebirth keeps "
                "checking for up to 20 seconds while Windows finishes enumerating."
            ),
            expect="One device listed, ending in `fastboot`.",
            risk="None.",
            source=XDA_THREAD,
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
            source=XDA_THREAD,
            note=(
                "If it finishes the send and then says 'restricted on locked hw', the "
                "exploit did not start. Stop there and read docs/TP30.md instead of "
                "re-running it. fastbrick refuses an already-unlocked Show and waits "
                "for a keypress; Rebirth checks first, so that prompt cannot trap a run."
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
                "Everything after this point assumes TWRP: root, LineageOS and "
                "restoring stock all flash through it. If Fire OS booted instead, "
                "the unlock did not take."
            ),
            do=(
                "Nothing. Rebirth asks the Show. If it is still in fastboot, hold "
                "VOLUME UP while applying power to reach TWRP first."
            ),
            expect="ro.twrp.version returns a version such as 3.7.0_9-0.",
            risk="None.",
            source=XDA_THREAD,
            gate=_twrp_present,
            command=lambda ctx: _adb_command(ctx, "shell", "getprop", "ro.twrp.version"),
        ),
    ]

    if option.id == "rooted-stock":
        common.extend(
            [
                Step(
                    id="bootroot",
                    title="Get boot-root.img",
                    what="Fetch boot-root.zip and unpack the rooted boot image.",
                    why=(
                        "boot-root.img enables adb as root and a permissive su "
                        "domain. It is the least invasive way to get control: the "
                        "rest of Fire OS stays exactly as Amazon shipped it."
                    ),
                    do="Nothing. Rebirth downloads boot-root.zip, verifies its SHA-256 and extracts boot-root.img.",
                    expect="boot-root.img exists in the workspace.",
                    risk="None on the PC.",
                    source=XDA_THREAD,
                    prepare=ensure_bootroot,
                ),
                Step(
                    id="hacked-fastboot",
                    title="Boot into hacked fastboot",
                    what="Restart the Show into the unlocked bootloader.",
                    why="boot-root.img is flashed with fastboot, not from TWRP.",
                    do=(
                        "With the Show powered off, hold MUTE while applying power. "
                        "The Show comes up in hacked fastboot. Connect micro-USB."
                    ),
                    expect="`fastboot getvar kaeru-version` returns a version (hacked fastboot).",
                    risk="None.",
                    source=XDA_THREAD,
                    manual=True,
                    gate=_hacked_fastboot_present,
                ),
                Step(
                    id="fastboot-flags",
                    title="Enable adb in the bootloader",
                    what="Set the bootloader flag that turns adb back on.",
                    why=(
                        "An unlocked Show does not enable adb by itself. Flag 61 is "
                        "what the thread documents for checkers."
                    ),
                    do="Nothing. Rebirth verifies hacked fastboot, then sends the command.",
                    expect="OKAY from hacked fastboot.",
                    risk="Low. This is a boot flag, not a partition write.",
                    source=XDA_THREAD,
                    gate=_hacked_fastboot_present,
                    command=lambda ctx: _fastboot_command(ctx, "oem", "flags", "61"),
                ),
                Step(
                    id="flash-boot",
                    title="Flash boot-root.img",
                    what="Write the rooted boot image.",
                    why="This is the root itself: adb runs as uid 0 and su is permissive.",
                    do="Nothing. Rebirth flashes the image it unpacked.",
                    expect="fastboot reports OKAY, then the Show reboots into Fire OS.",
                    risk="Medium. A power loss during a boot flash can stop the Show booting; TWRP is still there to recover.",
                    source=XDA_THREAD,
                    gate=_hacked_fastboot_present,
                    command=lambda ctx: _fastboot_command(
                        ctx,
                        "flash",
                        "boot",
                        _bootroot_image(ctx) or "boot-root.img",
                    ),
                    destructive=True,
                ),
                Step(
                    id="root-reboot",
                    title="Reboot and verify root",
                    what="Start Fire OS and confirm the shell is root.",
                    why="`adb shell id -u` printing 0 is the only proof that matters.",
                    do="Nothing. Give it a minute to boot.",
                    expect="0",
                    risk="None.",
                    source=XDA_THREAD,
                    command=lambda ctx: _adb_command(ctx, "shell", "id", "-u"),
                ),
            ]
        )

    elif option.id == "lineageos":
        common.extend(
            [
                Step(
                    id="preflash-backup",
                    title="Make a restore point (TWRP backup)",
                    what=(
                        "Back up the Fire OS boot and system partitions, pull the "
                        "backup to this PC, and verify every file before LineageOS "
                        "replaces them."
                    ),
                    why=(
                        "The LineageOS install erases user data and overwrites "
                        "system and boot. If the ROM does not boot, this point is "
                        "the way back to Fire OS without hunting for an Amazon OTA. "
                        "The Show has no SD slot, so the verified copy is kept on "
                        "the PC."
                    ),
                    do=(
                        "Nothing. TWRP writes the backup, Rebirth pulls it, "
                        "compares every file with the size TWRP reported and "
                        "records its SHA-256. Rebirth then asks whether to delete "
                        "the copy on the Show to free its space; the verified PC "
                        "copy stays. If the Show has no room for the ROM and you "
                        "keep the device copy, the step stops before anything is "
                        "wiped. If a verified point for this Show already exists, "
                        "it is reused and Rebirth asks to remove its device copy "
                        "if one is still there."
                    ),
                    expect=(
                        "A restore-point folder containing boot, system, "
                        "manifest.json and RESTORE.md, with a line saying the PC "
                        "copy was verified."
                    ),
                    risk=(
                        "None. This step only reads the Show's partitions and "
                        "writes the backup; nothing is wiped or flashed."
                    ),
                    source="https://twrp.me/faq/openrecoveryscript.html",
                    note=(
                        "The point covers boot and system, the two partitions the "
                        "ROM replaces. User data is not in it: the wipe erases it "
                        "either way, and an 8 GB Show cannot hold a second copy of "
                        "it. Restore with `rebirth restore-point --restore`, or "
                        "read the RESTORE.md written next to the backup. The TWRP "
                        "command is `backup SB NAME`; the restore is "
                        "`restore NAME SB`."
                    ),
                    prepare=restorepoint.create,
                ),
                Step(
                    id="rom-files",
                    title="Download LineageOS and MindTheGapps",
                    what="Fetch the two ZIPs that will be flashed, from their own releases.",
                    why=(
                        "LineageOS 18.1 for checkers is an unofficial build published "
                        "in amazon-oss/releases. MindTheGapps 11 ARM supplies the "
                        "Google bits; the ARM (32-bit) package is the one this device "
                        "needs, not ARM64. Both are on GitHub, so Rebirth downloads "
                        "them itself instead of sending you to a page."
                    ),
                    do=(
                        "Nothing. Rebirth picks the newest checkers build, downloads "
                        "both ZIPs and shows the sizes. Pass --rom or --gapps to use "
                        "files you already have."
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
                    source=LINEAGE_THREAD,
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
                    source=LINEAGE_THREAD,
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
                    source=LINEAGE_THREAD,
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
                    source=LINEAGE_THREAD,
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
                    source=LINEAGE_THREAD,
                    command=lambda ctx: _adb_command(ctx, "reboot"),
                ),
                magisk.magisk_app_step(),
                magisk.magisk_verify_step(),
            ]
        )

    elif option.id == "root":
        # Root-only target for a Show that already runs LineageOS 18.1. It uses
        # TWRP, which the unlock installed in recovery, so no ROM ZIP is needed.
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
                    title="Download a stock checkers OTA",
                    what="Fetch the newest Amazon OTA package for checkers from FTVDB.",
                    why=(
                        "Amazon ships OTAs as .bin files that are ZIP archives. "
                        "Rebirth saves the newest live checkers OTA as a .zip so "
                        "TWRP can install it, and checks it against FTVDB's MD5 and "
                        "the ZIP signature. This is the supported way back to stock."
                    ),
                    do=(
                        "Nothing. Rebirth reads FTVDB's public database, picks the "
                        "newest live checkers OTA, downloads it, verifies its MD5 and "
                        "keeps it in the workspace as a .zip."
                    ),
                    expect="The OTA ZIP is downloaded and its name starts with update-kindle-checkers-.",
                    risk="None until it is flashed.",
                    source=FIRMWARE_PAGE,
                    prepare=ensure_stock_ota,
                ),
                Step(
                    id="stock-install",
                    title="Flash the stock OTA",
                    what="Install Amazon's firmware through TWRP.",
                    why="TWRP keeps the critical partitions intact, unlike a raw fastboot write.",
                    do="Nothing. Do not unplug the Show.",
                    expect="TWRP reports success, then the Show boots Fire OS.",
                    risk="Medium. Only flash an OTA that names checkers.",
                    source=XDA_THREAD,
                    command=lambda ctx: _twrp_install_command(ctx, "stock"),
                    destructive=True,
                ),
            ]
        )

    return common


# --------------------------------------------------------------------------- commands

def _fastbrick_command(ctx: Context):
    root = _amonet_root(ctx)
    script = os.path.join(root, "fastbrick.bat" if os.name == "nt" else "fastbrick.sh")
    if os.name == "nt":
        return "cd /d %s && fastbrick.bat" % quote(root)
    # Run through sh: a ZIP unpacked by Python may not keep the execute bit.
    return "cd %s && sudo sh ./fastbrick.sh" % quote(root)


def _push_command(ctx: Context):
    prefix = _adb_prefix(ctx)
    rom = _find_rom(ctx, "rom", "lineage-*-checkers*.zip", "The LineageOS ZIP", LINEAGE_THREAD)
    gapps = _find_rom(ctx, "gapps", "MindTheGapps-11*.zip", "MindTheGapps", LINEAGE_THREAD)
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
    if key == "rom":
        path = _find_rom(ctx, "rom", "lineage-*-checkers*.zip", "The LineageOS ZIP", LINEAGE_THREAD)
    elif key == "gapps":
        path = _find_rom(ctx, "gapps", "MindTheGapps-11*.zip", "MindTheGapps", LINEAGE_THREAD)
    else:
        path = _find_rom(ctx, "stock", "update-kindle-checkers-*.zip", "The stock OTA", XDA_THREAD)
        name = device_name(path)
        # The stock restore has no separate push step. Push first so TWRP sees
        # the OTA in /sdcard before it runs twrp install.
        return " && ".join(
            [
                "%s push %s /sdcard/%s" % (adb, quote(path), name),
                "%s shell twrp install %s" % (adb, quote("/sdcard/" + name)),
            ]
        )
    name = device_name(path)
    return "%s shell twrp install %s" % (adb, quote("/sdcard/" + name))
