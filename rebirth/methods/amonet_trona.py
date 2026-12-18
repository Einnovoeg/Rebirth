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
are sideloaded. Root is included too: Rebirth extracts boot.img from the ROM
ZIP, patches it with Magisk v31.1 plus the trona skip_initramfs fix, flashes it
in fastboot, and installs the Magisk app.
"""

from __future__ import annotations

import glob
import lzma
import os
import re
import shutil
import struct
import subprocess
import time
import zipfile
from typing import List, Optional

from .. import detect, downloads, drivers, guides, ui
from ..catalog import FirmwareOption, firmware_verdict
from ..magisk_boot import patch_boot_image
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
GHOSTLOCK_PATTERN = "ghostlock-trona-*.zip"
GHOSTLOCK_SCRIPTS = ("root.bat", "root.sh", "mac.sh")
AMONET_NEEDLES = ("amonet", "trona")
GHOSTLOCK_NEEDLES = ("ghostlock", "trona")
AMAZON_ADB_GUIDE = (
    "https://developer.amazon.com/docs/fire-tablets/connecting-adb-to-device.html"
)
ROM_PATTERN = "lineage-24.0-*-trona.zip"
ROM_ASSET = "lineage-*-trona.zip"
ROM_TAG = "lineage-24-trona-"
RECOVERY_PATTERN = "recovery*.img"
RECOVERY_ASSET = "recovery.img"
# The patched copy is named so it never matches RECOVERY_PATTERN again, or a
# later run would pick it up instead of the downloaded recovery.img.
SIDELOAD_RECOVERY_NAME = "trona-recovery-sideload.img"
GAPPS_PATTERN = "MindTheGapps-17.0.0-arm64-*.zip"
MAGISK_PATTERN = "Magisk-v31.1.apk"
MAGISK_PAGE = "https://github.com/topjohnwu/Magisk/releases/tag/v31.1"
MAGISK_SHA256 = "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7"
# The rooted boot image is written here before fastboot flashes it. It is not
# a recovery*.img name, so the recovery downloader never mistakes it for stock.
ROOT_BOOT_NAME = "trona-boot-magisk.img"

FASTBOOT_WAIT_SECONDS = 20

# Both GHOSTLOCK_ASSET and AMONET_ASSET are XDA attachments. XDA puts a
# JavaScript challenge (BunnyCDN, 403) in front of attachments for scripts, so
# the Internet Archive copy of the same attachment is the source that works.
# The SHA-256 values were computed from the archived ZIPs and each ZIP was
# opened to confirm it holds root.bat / unlock.bat. Pinning the archive copy
# makes a substituted or truncated download fail instead of flashing the wrong
# package. Keep the direct XDA link first: if XDA ever allows scripts, that is
# the freshest copy.
AMONET_SHA256 = "078910347f4163b92b3694391fb0ec5a3ab5eef8887b7b9e57ee17657b7441a7"
GHOSTLOCK_SHA256 = "96ca7071e288be7bce4e007e5d3aa0e3e83b48891862ab9ac179f89ea58fe7fb"

AMONET_ASSET = downloads.Asset(
    filename="amonet-trona-v1.2.0.zip",
    label="amonet-trona v1.2.0",
    page=UNLOCK_PAGE,
    sources=[
        downloads.Source(
            "https://xdaforums.com/attachments/amonet-trona-v1-2-0-zip.6408899/"
            "?hash=46ada4813082611eef296c7f864c8816",
            "XDA (current release)",
        ),
        downloads.Source(
            "https://web.archive.org/web/20261202001249id_/"
            "https://xdaforums.com/attachments/amonet-trona-v1-2-0-zip.6408899/"
            "?hash=46ada4813082611eef296c7f864c8816",
            "Internet Archive (v1.2.0)",
            AMONET_SHA256,
        ),
    ],
)

MAGISK_ASSET = downloads.Asset(
    filename="Magisk-v31.1.apk",
    label="Magisk v31.1",
    page=MAGISK_PAGE,
    sources=[
        downloads.Source(
            "https://github.com/topjohnwu/Magisk/releases/download/v31.1/"
            "Magisk-v31.1.apk",
            "GitHub release",
            MAGISK_SHA256,
        )
    ],
)

GHOSTLOCK_ASSET = downloads.Asset(
    filename="ghostlock-trona-v1.0.1.zip",
    label="ghostlock-trona v1.0.1",
    page=TEMP_ROOT_PAGE,
    sources=[
        downloads.Source(
            "https://xdaforums.com/attachments/ghostlock-trona-v1-0-1-zip.6404099/"
            "?hash=9d07c3dba6fe9f67c4ed1cb5f2e1b790",
            "XDA (current release)",
        ),
        downloads.Source(
            "https://web.archive.org/web/20261107125805id_/"
            "https://xdaforums.com/attachments/ghostlock-trona-v1-0-1-zip.6404099/"
            "?hash=9d07c3dba6fe9f67c4ed1cb5f2e1b790",
            "Internet Archive (v1.0.1)",
            GHOSTLOCK_SHA256,
        ),
    ],
)

# Fire OS reports this board's build as PS7331.4463N, and the property that
# holds it is not the same one the Echoes use. The last 3-5 digits are the
# number the threads quote.
_BUILD_NUMBER = re.compile(r"(\d{3,5})\D*$")


def parse_build(text: str) -> Optional[int]:
    value = (text or "").strip()
    if not value:
        return None
    # ro.build.version.number on trona is a 13-digit internal number
    # (for example 0012345678901); its last digits are not the build number.
    # Only short numbers like 4463 are a build number on their own.
    if value.isdigit() and len(value) > 5:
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


def _is_zip(path: str) -> bool:
    """True when the file starts with a ZIP header, whatever its name."""
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"PK\x03\x04"
    except OSError:
        return False


def _local_archive(
    ctx: Context, needles, explicit: Optional[str] = None
) -> Optional[str]:
    """Find the user's ZIP by name, with or without a .zip suffix.

    A browser saves an XDA attachment as ``amonet-trona-v1-2-0-zip.6408899``:
    hyphens instead of dots, a number after a final dot, no .zip suffix. Every
    candidate must contain the needles and start with a ZIP header.
    """
    def usable(path: str) -> bool:
        name = os.path.basename(path).lower()
        return (
            all(needle in name for needle in needles)
            and os.path.isfile(path)
            and _is_zip(path)
        )

    # A path the user passed explicitly always wins, even when it keeps the
    # browser's XDA attachment name and a .zip copy also sits in Downloads.
    if explicit:
        chosen = os.path.abspath(os.path.expanduser(explicit))
        if usable(chosen):
            return chosen
    candidates = []
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        try:
            names = os.listdir(root)
        except OSError:
            continue
        candidates.extend(os.path.join(root, name) for name in names)
    found = []
    for path in candidates:
        if not usable(path):
            continue
        name = os.path.basename(path).lower()
        found.append((0 if name.endswith(".zip") else 1, path))
    if not found:
        return None
    found.sort()
    return found[0][1]


def _existing_archive(ctx: Context) -> Optional[str]:
    return _local_archive(ctx, AMONET_NEEDLES, ctx.extra.get("amonet"))


def ensure_amonet(ctx: Context) -> None:
    destination = ctx.path("amonet")
    found = _find(destination, UNLOCK_SCRIPTS)
    if found:
        ctx.extra["amonet_root"] = os.path.dirname(found)
        ui.ok("amonet-trona is ready: %s" % ctx.extra["amonet_root"])
        return

    archive_path = _existing_archive(ctx)
    if not archive_path:
        archive_path = downloads.download(
            AMONET_ASSET, ctx.path(AMONET_ASSET.filename), cancel=ctx.cancel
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
            "Delete %s and run this step again: Rebirth downloads it for you."
            % archive_path,
        )
    found = _find(destination, UNLOCK_SCRIPTS)
    if not found:
        raise Stop(
            "The ZIP does not contain unlock.bat or unlock.sh.",
            "That is not the amonet-trona package. Delete %s and run this step "
            "again so the checked copy is fetched." % archive_path,
        )
    ctx.extra["amonet_root"] = os.path.dirname(found)
    ui.ok("Extracted to %s" % ctx.extra["amonet_root"])


def _existing_ghostlock(ctx: Context) -> Optional[str]:
    return _local_archive(ctx, GHOSTLOCK_NEEDLES, ctx.extra.get("ghostlock"))


def ensure_ghostlock(ctx: Context) -> None:
    """Download (or reuse) and unpack the GhostLock ZIP for trona."""
    destination = ctx.path("ghostlock")
    found = _find(destination, GHOSTLOCK_SCRIPTS)
    if found:
        ctx.extra["ghostlock_root"] = os.path.dirname(found)
        ui.ok("GhostLock is ready: %s" % ctx.extra["ghostlock_root"])
        return

    archive_path = _existing_ghostlock(ctx)
    if not archive_path:
        archive_path = downloads.download(
            GHOSTLOCK_ASSET, ctx.path(GHOSTLOCK_ASSET.filename), cancel=ctx.cancel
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
            "Could not extract the GhostLock ZIP: %s" % error,
            "Delete %s and run this step again: Rebirth downloads it for you."
            % archive_path,
        )
    found = _find(destination, GHOSTLOCK_SCRIPTS)
    if not found:
        raise Stop(
            "The ZIP does not contain root.bat or root.sh.",
            "That is not the GhostLock trona package. Delete %s and run this "
            "step again so the checked copy is fetched." % archive_path,
        )
    ctx.extra["ghostlock_root"] = os.path.dirname(found)
    ui.ok("Extracted to %s" % ctx.extra["ghostlock_root"])


def _ghostlock_root(ctx: Context) -> str:
    cached = ctx.extra.get("ghostlock_root")
    if cached and os.path.isdir(cached):
        return cached
    found = _find(ctx.path("ghostlock"), GHOSTLOCK_SCRIPTS)
    if found:
        ctx.extra["ghostlock_root"] = os.path.dirname(found)
        return ctx.extra["ghostlock_root"]
    raise Stop(
        "The GhostLock package is not extracted.",
        "Run the GhostLock step again so its ZIP is checked and extracted.",
    )


def _ghostlock_command(ctx: Context) -> str:
    root = _ghostlock_root(ctx)
    names = ("root.bat",) if os.name == "nt" else ("root.sh", "mac.sh")
    for name in names:
        script = os.path.join(root, name)
        if os.path.isfile(script):
            if os.name == "nt":
                return 'cd /d "%s" && %s' % (root, name)
            try:
                os.chmod(script, 0o755)
            except OSError:
                pass
            return 'cd "%s" && ./%s' % (root, name)
    raise Stop(
        "The GhostLock package does not contain %s." % " or ".join(names),
        "Delete the extracted folder and run the GhostLock step again.",
    )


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
        "Run the 'Get and extract the amonet-trona package' step again (or "
        "press Start over in the app), and make sure %s holds unlock.bat."
        % ctx.path("amonet"),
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


def _find_magisk(ctx: Context) -> str:
    """Return the local Magisk v31.1 APK, downloading the pinned release."""
    explicit = ctx.extra.get("magisk")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop(
            "Magisk APK not found: %s" % path,
            "Download Magisk v31.1 from %s and save it in %s, or pass it "
            "through the Magisk file slot." % (MAGISK_PAGE, ctx.workdir),
        )
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, MAGISK_PATTERN)))
        if matches:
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
    _find_magisk(ctx)


def ensure_root_files(ctx: Context) -> None:
    """Fetch only the files the root-only target needs.

    The ROM ZIP supplies the stock boot.img that matches the installed build;
    Magisk v31.1 patches it. Recovery and GApps are not needed.
    """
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
    _find_magisk(ctx)


def _adb_public_key() -> bytes:
    """Read this PC's ADB RSA public key, or return empty bytes.

    Rebirth runs on many PCs, so the recovery image is patched on the PC that
    flashes it. The public key is not secret and is never stored in the
    project. With no key file, the auth-off properties alone still work.
    """
    candidates = []
    user_home = os.environ.get("ANDROID_USER_HOME")
    if user_home:
        candidates.append(os.path.join(user_home, "adbkey.pub"))
    candidates.append(os.path.join(os.path.expanduser("~"), ".android", "adbkey.pub"))
    for path in candidates:
        try:
            with open(path, "rb") as handle:
                data = handle.read().strip()
        except OSError:
            continue
        if data:
            return data + b"\n"
    return b""


def _patch_recovery_adb(source: str, destination: str) -> None:
    """Write a copy of trona LineageOS recovery that accepts this PC's ADB.

    The v0.1 trona recovery image sets ro.adb.secure=1 and points adb_keys at
    /product/etc/security/adb_keys, which recovery does not mount. Format Data
    also wipes /data/misc/adb/adb_keys, so every host is unauthorized. The
    recovery menu has an Enable ADB action, but some builds or screens do not
    show it, and setting it at runtime is lost when recovery restarts into
    sideload. Patch the ramdisk itself instead: set ro.adb.secure=0 and
    ro.adb.secure.recovery=0 in prop.default, and replace the broken adb_keys
    symlink with a real file holding this PC's public key. Each PC adds its
    own key at flash time, so the same Rebirth works everywhere.

    The image is a standard Android boot image (version 1 or 2) whose ramdisk
    is a newc cpio archive compressed with xz. Any other layout raises
    ValueError so the caller can report it instead of flashing a broken image.
    """
    raw = open(source, "rb").read()
    if len(raw) < 2048 or raw[:8] != b"ANDROID!":
        raise ValueError("not an Android boot image")
    (
        _magic,
        kernel_size,
        _kernel_addr,
        ramdisk_size,
        _ramdisk_addr,
        second_size,
        _second_addr,
        _tags_addr,
        page_size,
        header_version,
        _os_version,
    ) = struct.unpack_from("<8s10I", raw, 0)
    if header_version not in (1, 2) or page_size == 0 or second_size != 0:
        raise ValueError("unsupported boot image layout")

    def padded(size: int) -> int:
        return (size + page_size - 1) // page_size * page_size

    kernel_offset = page_size
    kernel = raw[kernel_offset:kernel_offset + kernel_size]
    ramdisk_offset = kernel_offset + padded(kernel_size)
    ramdisk_xz = raw[ramdisk_offset:ramdisk_offset + ramdisk_size]
    if len(ramdisk_xz) != ramdisk_size:
        raise ValueError("truncated ramdisk")
    if not ramdisk_xz.startswith(b"\xfd7zXZ\x00"):
        raise ValueError("ramdisk is not xz compressed")
    ramdisk = lzma.decompress(ramdisk_xz)

    entries = []
    pos = 0
    while True:
        if ramdisk[pos:pos + 6] not in (b"070701", b"070702"):
            raise ValueError("ramdisk is not a newc cpio archive")
        header = bytes(ramdisk[pos:pos + 110])
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        (
            ino,
            mode,
            uid,
            gid,
            nlink,
            mtime,
            size,
            dev_major,
            dev_minor,
            rdev_major,
            rdev_minor,
            namesize,
            check,
        ) = fields
        name = bytes(ramdisk[pos + 110:pos + 110 + namesize - 1])
        data_offset = (pos + 110 + namesize + 3) & ~3
        data = bytes(ramdisk[data_offset:data_offset + size])
        pos = (data_offset + size + 3) & ~3
        entries.append(
            [
                ino,
                mode,
                uid,
                gid,
                nlink,
                mtime,
                size,
                dev_major,
                dev_minor,
                rdev_major,
                rdev_minor,
                check,
                name,
                data,
            ]
        )
        if name == b"TRAILER!!!":
            break

    host_key = _adb_public_key()
    found_props = False
    found_keys = False
    for entry in entries:
        name = entry[12]
        if name == b"prop.default":
            text = entry[13]
            text = text.replace(b"ro.adb.secure=1\n", b"ro.adb.secure=0\n")
            if b"ro.adb.secure.recovery=" not in text:
                if b"ro.adb.secure=0\n" in text:
                    text = text.replace(
                        b"ro.adb.secure=0\n",
                        b"ro.adb.secure=0\nro.adb.secure.recovery=0\n",
                    )
                else:
                    text = b"ro.adb.secure=0\nro.adb.secure.recovery=0\n" + text
            entry[6] = len(text)
            entry[13] = text
            found_props = True
        elif name == b"adb_keys":
            # Regular file (mode 0100644), not a dangling symlink. It holds
            # this PC's public key when one exists; otherwise it stays empty
            # and the auth-off properties above grant access.
            entry[1] = 0o100644
            entry[4] = 1
            entry[6] = len(host_key)
            entry[13] = host_key
            found_keys = True
    if not found_props:
        raise ValueError("prop.default is missing from the ramdisk")

    archive = bytearray()
    for entry in entries:
        (
            ino,
            mode,
            uid,
            gid,
            nlink,
            mtime,
            size,
            dev_major,
            dev_minor,
            rdev_major,
            rdev_minor,
            check,
            name,
            data,
        ) = entry
        fields = [
            ino,
            mode,
            uid,
            gid,
            nlink,
            mtime,
            size,
            dev_major,
            dev_minor,
            rdev_major,
            rdev_minor,
            len(name) + 1,
            check,
        ]
        archive += b"070701" + b"".join(b"%08x" % value for value in fields)
        archive += name + b"\x00"
        archive += b"\x00" * ((4 - len(archive) % 4) % 4)
        archive += data
        archive += b"\x00" * ((4 - len(archive) % 4) % 4)

    # Preset 9 matches the compression ratio of the released ramdisk, so the
    # patched image stays about the same size as the original.
    new_xz = lzma.compress(
        bytes(archive),
        format=lzma.FORMAT_XZ,
        check=lzma.CHECK_CRC32,
        preset=9,
    )
    boot_header = bytearray(raw[:page_size])
    struct.pack_into("<I", boot_header, 16, len(new_xz))
    image = (
        bytes(boot_header)
        + kernel
        + b"\x00" * (padded(len(kernel)) - len(kernel))
        + new_xz
        + b"\x00" * (padded(len(new_xz)) - len(new_xz))
    )
    temporary = destination + ".part"
    with open(temporary, "wb") as handle:
        handle.write(image)
    os.replace(temporary, destination)
    if not found_keys:
        ui.warning("recovery.img has no adb_keys entry; ADB auth is still off.")


def prepare_recovery_image(ctx: Context) -> None:
    """Patch recovery.img with working recovery ADB before fastboot writes it."""
    source = _find_rom(
        ctx, "recovery", RECOVERY_PATTERN, "recovery.img", LINEAGE_THREAD
    )
    destination = ctx.path(SIDELOAD_RECOVERY_NAME)
    try:
        _patch_recovery_adb(source, destination)
    except (OSError, ValueError, lzma.LZMAError) as error:
        raise Stop(
            "Could not prepare recovery.img for ADB sideload: %s" % error,
            "The recovery image format is not the expected LineageOS 24 boot "
            "image. Flash recovery.img by hand and use Advanced > Enable ADB "
            "on the tablet if that menu exists, then run the sideload steps "
            "again.",
        )
    ctx.extra["recovery_flash"] = destination
    ui.ok(
        "Prepared recovery for this PC's ADB: %s"
        % os.path.basename(destination)
    )


def prepare_magisk_boot(ctx: Context) -> None:
    """Build the Magisk-rooted boot.img from the LineageOS ZIP.

    The stock boot image comes from inside the ROM ZIP so it always matches the
    installed build. Magisk's arm64 payloads come from the pinned v31.1 APK,
    and the patcher applies the trona skip_initramfs -> skip_initramfz fix.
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
            "Use the original lineage-24.0-*-trona.zip from the ROM thread.",
        )
    apk = _find_magisk(ctx)
    try:
        rooted = patch_boot_image(boot, apk)
    except (OSError, ValueError) as error:
        raise Stop(
            "Could not build the Magisk boot image: %s" % error,
            "Make sure the ROM ZIP is the trona LineageOS 24.0 build and the "
            "APK is the official Magisk v31.1 release.",
        )
    destination = ctx.path(ROOT_BOOT_NAME)
    temporary = destination + ".part"
    with open(temporary, "wb") as handle:
        handle.write(rooted)
    os.replace(temporary, destination)
    ctx.extra["boot_flash"] = destination
    ui.ok(
        "Prepared Magisk v31.1 boot image (with trona init fix): %s"
        % os.path.basename(destination)
    )


def _flash_boot_command(ctx: Context) -> str:
    """Flash the prepared rooted boot image from the hacked fastboot."""
    tool = _fastboot_tool()
    boot = ctx.extra.get("boot_flash") or ctx.path(ROOT_BOOT_NAME)
    if not os.path.isfile(boot):
        raise Stop(
            "The Magisk boot image is not prepared.",
            "Run this step again so Rebirth builds it from the LineageOS ZIP "
            "and the Magisk APK.",
        )
    return '"%s" flash boot "%s" && "%s" reboot' % (tool, boot, tool)


# --------------------------------------------------------------------------- checks
def _adb_command(ctx: Context, *args: str) -> List[str]:
    adb = detect.find_tool("adb") or "adb"
    command = [adb]
    if ctx.serial:
        command.extend(["-s", ctx.serial])
    command.extend(args)
    return command


def _trona_serial(adb: str) -> str:
    """Return the serial of the connected trona tablet, or "".

    A second adb device (an Echo Dot on the same hub, say) makes plain
    `adb shell` fail with "more than one device", so find the trona entry
    first. Never fall back to another product: its build is not this tablet's.
    """
    for serial, _state in _adb_states():
        product = _adb_getprop(adb, serial, "ro.product.device").lower()
        if product.startswith("trona"):
            return serial
    return ""


def read_build(serial: str = "") -> Optional[int]:
    """Read the build number over adb for this tablet.

    ro.build.id (PS7331.4463N) is the value Fire OS calls the Build number;
    ro.build.version.name (Fire OS 7.3.3.1 (PS7331/4463)) is the fallback.
    ro.build.version.number is skipped: on trona it is a long internal number
    whose last digits are not the build number. With no serial, the connected
    trona device is picked by product; no trona device means no build.
    """
    adb = detect.find_tool("adb")
    if not adb:
        return None
    if not serial:
        serial = _trona_serial(adb)
        if not serial:
            return None
    for prop in ("ro.build.id", "ro.build.version.name"):
        code, out, _err = detect.run(
            [adb, "-s", serial, "shell", "getprop", prop], timeout=10
        )
        if code == 0:
            build = parse_build(out)
            if build is not None:
                return build
    return None


def _adb_entries() -> List[List[str]]:
    """Every adb entry with its state, including unauthorized and offline."""
    adb = detect.find_tool("adb")
    if not adb:
        return []
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    rows = []
    for line in (out or "").splitlines():
        parts = line.split()
        if (
            len(parts) >= 2
            and parts[1] in ("device", "recovery", "sideload", "unauthorized", "offline")
        ):
            rows.append(parts[:2])
    return rows


def _adb_states() -> List[List[str]]:
    return [
        row for row in _adb_entries() if row[1] in ("device", "recovery", "sideload")
    ]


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


def _root_probe(serial: str = "") -> Optional[str]:
    """Return a note when a temporary root shell answers, else None.

    GhostLock leaves three doors: a plain root shell on some runs, `su` on the
    device (the usual one), and a root bind shell on port 9999. Try all three
    before saying the root is gone.

    `serial` is the tablet this run belongs to. When it is empty (a run with no
    saved serial), the first ready adb device is used, as before. When it is
    set, only that tablet is asked, so another connected device (an Echo, say)
    can never answer for it.
    """
    adb = detect.find_tool("adb")
    if not adb:
        return None
    if not serial:
        for row in _adb_states():
            if row[1] == "device":
                serial = row[0]
                break
    base = [adb] + (["-s", serial] if serial else []) + ["shell"]
    code, out, _err = detect.run(base + ["su", "-c", "id"], timeout=15)
    if code == 0 and "uid=0" in (out or ""):
        return "`su -c id` answered uid=0"
    code, out, _err = detect.run(base + ["id", "-u"], timeout=10)
    if code == 0 and (out or "").strip() == "0":
        return "`adb shell id -u` answered 0"
    code, out, _err = detect.run(
        base + ["echo id | nc 127.0.0.1 9999"], timeout=10
    )
    if code == 0 and "uid=0" in (out or ""):
        return "the bind shell on port 9999 answered uid=0"
    return None


def _temp_root_ready(ctx: Context) -> Optional[str]:
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return "adb is not installed, so the temporary root cannot be checked."
    if not _adb_states():
        return (
            "adb cannot see the tablet.\n"
            "Use a USB-C data cable, unlock the screen once to accept the RSA "
            "prompt, and turn USB debugging on in Developer Options. Then run "
            "this step again."
        )
    note = _root_probe(ctx.serial)
    if note:
        ui.ok("The tablet is answering as root (%s)." % note)
        return None
    return (
        "The tablet does not have a temporary root shell yet.\n"
        "Run the GhostLock step again (root.bat). It reboots the tablet, may "
        "need a few tries, and ends with `trona:/ #`. Check by hand: "
        "`adb shell su -c id` must print uid=0; `adb shell id -u` prints 0 only "
        "on some runs, and the bind shell is `adb shell -t \"nc 127.0.0.1 9999\"`. "
        "Leave the tablet locked on the lock screen and do not reboot it.\n"
        "Thread: %s" % TEMP_ROOT_PAGE
    )


def gate_connect(ctx: Context) -> Optional[str]:
    """Check adb sees the tablet as trona, with USB debugging accepted."""
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if not adb:
        return (
            "adb is not installed.\n"
            "Install Android platform-tools (winget install Google.PlatformTools) "
            "or run `rebirth doctor drivers --install`, then run this step again."
        )
    entries = _adb_entries()
    if not entries:
        return (
            "adb cannot see the tablet.\n"
            "1. On the tablet: Settings > Device Options > About Fire Tablet, "
            "then tap Serial Number 7 times.\n"
            "2. Go back to Settings > Device Options > Developer Options, then "
            "turn on Developer options and USB debugging.\n"
            "3. Connect a USB-A to USB-C data cable to the PC.\n"
            "4. On the tablet tap Allow (or OK) on 'Allow USB debugging?' and tick "
            "'Always allow from this computer'.\n"
            "Then run this step again. Amazon's guide: %s" % AMAZON_ADB_GUIDE
        )
    states = {state for _serial, state in entries}
    if "device" not in states:
        if "unauthorized" in states:
            return (
                "The tablet sees the PC, but the USB debugging prompt is not "
                "accepted.\nUnlock the tablet, tap Allow (or OK) on 'Allow USB "
                "debugging?' and tick 'Always allow from this computer', then run "
                "this step again."
            )
        return (
            "adb lists the tablet as %s, not as a ready device.\n"
            "Unplug and reconnect the USB cable, accept the USB debugging prompt, "
            "then run this step again." % ", ".join(sorted(states))
        )
    serial = next(item for item, state in entries if state == "device")
    product = _adb_getprop(adb, serial, "ro.product.device").lower()
    if product and not product.startswith("trona"):
        return (
            "adb sees `%s`, not a Fire HD 10 / HD 10 Plus 11th gen (trona).\n"
            "Check the USB cable is in the tablet, or pick the 11th gen entry "
            "(KFTRWI / KFTRPWI) for this tablet." % product
        )
    name = _adb_getprop(adb, serial, "ro.build.version.name")
    number = _adb_getprop(adb, serial, "ro.build.version.number")
    ui.ok("adb sees the tablet: %s %s (serial %s)." % (name, number, serial))
    return None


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
        ready = any(
            serial == ctx.serial and state == "device" for serial, state in entries
        )
        if ready:
            return None
    elif any(state == "device" for _serial, state in entries):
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


def _fastboot_tool() -> str:
    return detect.find_tool("fastboot") or "fastboot"


def _fastboot_interface_status() -> Optional[str]:
    """Windows' status for the hacked fastboot interface, or None if absent.

    The amonet bootloader identifies as USB 1949:05e0 (Amazon, class FF /
    subclass 42 / protocol 03). Windows has no signed driver that matches that
    interface, so a fresh PC shows it with Status "Error" (problem code 28)
    and `fastboot devices` stays empty while the tablet screen correctly shows
    the hacked fastboot. Read the status with PowerShell, because adb is gone
    in fastboot and no other tool reports the PnP state. Only Windows has this
    problem; elsewhere the check returns None and the normal wait applies.
    """
    if os.name != "nt":
        return None
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$d=Get-PnpDevice -PresentOnly | "
        "Where-Object { $_.InstanceId -match 'VID_1949&PID_05E0' } | "
        "Select-Object -First 1;"
        "if ($d) { [string]$d.Status }"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.decode("utf-8", "replace").strip() or None


def _fastboot_driver_problem(status: str) -> str:
    """The message for a fastboot interface Windows cannot use, with the fix."""
    if status.upper() == "OK":
        return (
            "fastboot cannot see the tablet, although Windows has a driver bound "
            "to its hacked fastboot interface (USB 1949:05e0).\n"
            "That usually means the driver does not publish Android's interface "
            "GUID. Install the WinUSB fastboot driver from this folder:\n  %s\n"
            "Its README explains the one-shot build-and-install.ps1 script (it needs "
            "makecat.exe and signtool.exe from the Windows SDK). When "
            "`fastboot devices` lists the tablet, run this step again."
            % WINDOWS_FASTBOOT
        )
    return (
        "The tablet shows the hacked fastboot screen, but Windows has no working "
        "driver for its fastboot interface (USB 1949:05e0), so fastboot cannot see "
        "it. This is a Windows driver problem, not a tablet problem.\n"
        "Install the WinUSB fastboot driver for Windows from this folder:\n  %s\n"
        "Its README explains how: build-and-install.ps1 builds, signs and installs "
        "the driver in one run (accept the Administrator prompt; it needs makecat.exe "
        "and signtool.exe from the Windows SDK).\n"
        "When `fastboot devices` lists the tablet, run this step again."
        % WINDOWS_FASTBOOT
    )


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
    # Windows can see the hacked fastboot interface while no driver is bound,
    # so the tablet looks correct on screen and fastboot still lists nothing.
    # Remember since when the interface is visible: give Windows a few seconds
    # to finish binding, then explain the driver problem instead of waiting out
    # the full timeout.
    driver_state: Optional[str] = None
    driver_since: Optional[float] = None
    while True:
        _code, out, _err = detect.run([tool, "devices"], timeout=8)
        for line in (out or "").splitlines():
            if line.split()[-1:] == ["fastboot"]:
                ctx.extra["fastboot"] = tool
                return None
        state = _fastboot_interface_status()
        if state:
            if driver_state is None:
                driver_state = state
                driver_since = time.monotonic()
            elif driver_since is not None and time.monotonic() - driver_since >= 4:
                return _fastboot_driver_problem(driver_state)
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
        return _fastboot_driver_problem(driver_state)
    return (
        "fastboot cannot see the tablet after %d seconds.\n"
        "Power it off, then hold VOLUME DOWN only while connecting the power "
        "cable. If the tablet screen shows the hacked fastboot, Windows may need "
        "the WinUSB fastboot driver from the ROM thread:\n  %s\n"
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
    """Check that recovery waits for a sideload.

    `adb devices` lists LineageOS recovery as `recovery` on its main menu and
    as `sideload` only after the user chooses Apply update > Apply from ADB on
    the tablet. When the first package finishes, recovery returns to the menu,
    so the next sideload step sees `recovery` again. Do not call
    `adb reboot sideload` here: on trona that command only restarts recovery
    into the main menu and never starts minadbd, so it looks like the step
    "just restarts the tablet". Instead explain the exact menu path and let the
    user run the step again once the sideload screen is open.
    """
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
    states = {state for _serial, state in entries}
    if "sideload" in states:
        return None
    if "recovery" in states:
        return (
            "The tablet is on the LineageOS recovery main menu, not in sideload "
            "mode yet.\n"
            "On the tablet press Volume Down to highlight 'Apply update', press "
            "Power to open it, highlight 'Apply from ADB' and press Power. When "
            "the screen says 'Now send the package...', press Run again here. "
            "Keep the USB cable connected."
        )
    if "unauthorized" in states:
        # The unpatched LineageOS 24 recovery image ships ro.adb.secure=1
        # with a broken /adb_keys link, so every PC is unauthorized. Rebirth
        # now patches that recovery image before flashing it, so this message
        # means the tablet still runs an older unpatched recovery.
        return (
            "adb sees the tablet as unauthorized. The trona LineageOS 24 "
            "recovery image rejects ADB unless it was flashed by this version "
            "of Rebirth.\n"
            "Power the tablet off, hold VOLUME DOWN while connecting the USB "
            "cable to reach hacked fastboot, then open the step screen, pick "
            "'Flash LineageOS recovery and boot it' in Go to step, press Run "
            "again, and continue to this step.\n"
            "If the tablet is booted into Android instead, turn on Developer "
            "options > USB debugging and tap Allow on the tablet."
        )
    if "offline" in states:
        return (
            "adb sees the tablet as offline.\n"
            "Unplug and reconnect the USB cable, then run this step again."
        )
    if not entries:
        # No adb device at all. A USB interface Windows cannot start is a driver
        # problem; saying that is more useful than asking about the menu again.
        try:
            usb = detect.usb_devices()
        except Exception:  # noqa: BLE001 - a USB probe must not hide the message
            usb = []
        broken = [item for item in usb if item.kind == "driver-error"]
        if broken:
            item = broken[0]
            return (
                "The tablet is connected, but Windows cannot use its USB device "
                "(%s: %s).\n"
                "Install or update the Android USB driver (`rebirth doctor drivers "
                "--install`), unplug and reconnect the cable, then run this step "
                "again."
                % (
                    item.vid_pid or "unknown ID",
                    item.name or "driver error",
                )
            )
    return (
        "adb cannot see the tablet in sideload mode.\n"
        "In LineageOS recovery choose Apply update > Apply from ADB, keep the "
        "USB cable connected, then run this step again. If that menu is already "
        "open, unplug and reconnect the USB cable."
    )


# --------------------------------------------------------------------------- gates
def gate_firmware(ctx: Context) -> Optional[str]:
    build = read_build(ctx.serial)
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
            "Fire HD 10 build number (Settings > Device Options > About Fire "
            "Tablet > Build number, for example PS7331.4463N), blank if unsure"
        )
        build = parse_build(answer)
        if build is None:
            return (
                "No build number was given, so Rebirth cannot tell whether the "
                "tablet is on the patched release.\nRead it in Settings > Device "
                "Options > About Fire Tablet > Build number (for example "
                "PS7331.4463N) and run this step again."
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


def _install_magisk_app_command(ctx: Context) -> str:
    """Install or update the Magisk app on the booted tablet over adb."""
    adb = detect.find_tool("adb") or "adb"
    apk = _find_magisk(ctx)
    prefix = '"%s"' % adb
    if ctx.serial:
        prefix += " -s %s" % ctx.serial
    return '%s install -r "%s"' % (prefix, apk)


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
    # Pin the tablet serial when the journal knows it, so a second adb device
    # (an Echo, say) can never receive the package instead.
    prefix = '"%s"' % adb
    if ctx.serial:
        prefix += " -s %s" % ctx.serial
    return '%s sideload "%s"' % (prefix, path)


def _flash_recovery_command(ctx: Context):
    tool = _fastboot_tool()
    recovery = ctx.extra.get("recovery_flash")
    if not recovery or not os.path.isfile(recovery):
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
            id="connect",
            title="Turn on USB debugging and connect the tablet",
            what="Make adb see the Fire HD 10 over USB before anything else runs.",
            why=(
                "Every step talks to the tablet over adb: the build check, GhostLock "
                "and unlock.bat. Without USB debugging on and the prompt accepted, "
                "adb sees nothing."
            ),
            do=(
                "On the tablet: Settings > Device Options > About Fire Tablet, tap "
                "Serial Number 7 times. Go back to Settings > Device Options > "
                "Developer Options, turn Developer options ON, then turn USB "
                "debugging ON. Connect a USB-A to USB-C data cable to the PC. On the "
                "tablet tap Allow (or OK) on 'Allow USB debugging?' and tick "
                "'Always allow from this computer'. Then press Run step."
            ),
            expect="`adb devices` lists the tablet as `device`, and its product is `trona`.",
            risk="None. This step only reads.",
            source=AMAZON_ADB_GUIDE,
            gate=gate_connect,
        ),
        Step(
            id="offline",
            title="Turn Wi-Fi off and keep the battery above 50%",
            what="Keep the tablet off Wi-Fi and charged before the unlock starts.",
            why=(
                device.firmware_note
                + " The tablet also does not charge in recovery or fastboot."
            ),
            do=(
                "Take the tablet off Wi-Fi (forget the network) and charge it above "
                "50%. Open Settings > Device Options > About Fire Tablet and check "
                "the Build number: 4494 (shown as PS7331.4494N) is patched."
            ),
            expect="Wi-Fi is off and the battery is above 50%.",
            risk="An OTA can patch GhostLock for good. A low battery can stop a flash.",
            source=UNLOCK_PAGE,
            manual=True,
        ),
        Step(
            id="modes",
            title="The modes this tablet uses",
            what="Learn the buttons before anything restarts.",
            why=(
                "The unlock starts from Android, so no button starts it. After the "
                "unlock, VOLUME UP is TWRP and VOLUME DOWN is hacked fastboot."
            ),
            do="Read the card. Nothing to press yet.",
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
                "Build 4494 (Fire OS 7.3.3.1, PS7331/4494) patches GhostLock, the "
                "temporary root the unlock needs."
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
                "Windows needs the Kindle Fire driver for adb and a fastboot-capable "
                "driver for the bootloader."
            ),
            do=(
                "Nothing on Windows: Rebirth checks the driver store and offers to "
                "install what is missing. Open a new terminal afterwards. On Linux "
                "or macOS there is nothing to install."
            ),
            expect="The step reports every driver piece present.",
            risk="None for the tablet. Driver installation changes this PC.",
            source=UNLOCK_PAGE,
            gate=drivers.gate,
            command=drivers.install_command,
            console=True,
        ),
        Step(
            id="ghostlock",
            title="Run GhostLock for the temporary root shell",
            what="Download and unpack the GhostLock ZIP, then run its root.bat against the tablet.",
            why=(
                "GhostLock is the kernel exploit that gives a root shell over adb. "
                "unlock.bat needs that shell. The root lasts only until the tablet "
                "reboots or the screen is unlocked."
            ),
            do=(
                "Press Run step. Rebirth downloads ghostlock-trona-v1.0.1.zip "
                "from the XDA attachment or its Internet Archive copy (SHA-256 "
                "pinned), unpacks it, and opens a separate console window that "
                "runs root.bat. The tablet reboots by itself, the script prints "
                "its log, and it stops at the root prompt `trona:/ #`. Rebirth "
                "does not wait for that window to close: go straight to 'Confirm "
                "the temporary root shell' after you see the prompt. Do not "
                "unplug the cable and do not touch the tablet while the script "
                "runs. If Windows Defender flags the ZIP, allow it: the exploit "
                "is unsigned."
            ),
            expect=(
                "The GhostLock console shows `trona:/ #` (or `[ROOT] uid=0`), and "
                "the tablet stays on the lock screen. Then the temp-root step "
                "prints uid=0."
            ),
            risk=(
                "Medium. The exploit is unstable and may need a few tries. It "
                "writes nothing persistent; a failed run boots Fire OS normally."
            ),
            source=TEMP_ROOT_PAGE,
            confirm="Run GhostLock root.bat now? Keep the cable connected.",
            prepare=ensure_ghostlock,
            command=_ghostlock_command,
            console=True,
            # root.bat ends in an interactive root shell (trona:/ #) and then a
            # `pause`: waiting for it would hold the app on this step forever.
            detached=True,
            note=(
                "Leave the GhostLock window open at `trona:/ #` while the next "
                "steps run. Do not type `exit` there, do not unlock the screen "
                "and do not reboot the tablet."
            ),
        ),
        Step(
            id="temp-root",
            title="Confirm the temporary root shell",
            what="Check that the root shell answers before unlock.bat is allowed.",
            why=(
                "unlock.bat cannot start without root. A reboot, an unlocked screen "
                "or a failed exploit leaves the tablet without it."
            ),
            do=(
                "If the check fails, run the GhostLock step again. By hand: "
                "`adb shell su -c id` must print uid=0; the fallback bind shell is "
                "`adb shell -t \"nc 127.0.0.1 9999\"`. Leave the tablet locked."
            ),
            expect="`adb shell su -c id` or `adb shell id -u` prints uid=0, with no reboot since GhostLock.",
            risk="None. This step only reads.",
            source=TEMP_ROOT_PAGE,
            manual=True,
            gate=_temp_root_ready,
            note="Build 4494 patches this exploit; the firmware step refuses that build before you get here.",
        ),
        Step(
            id="amonet",
            title="Get and extract the amonet-trona package",
            what="Download and unpack amonet-trona next to the other assets.",
            why=(
                "The package contains unlock.bat, the bootrom and preloader "
                "payloads, the patched LK, TWRP and unbrick-step.bat. Rebirth "
                "runs the vendor's script unchanged."
            ),
            do=(
                "Nothing. Rebirth downloads amonet-trona-v1.2.0.zip from the XDA "
                "attachment or its Internet Archive copy (SHA-256 pinned), "
                "checks that unlock.bat is inside, and extracts it. An existing "
                "copy in the workspace or Downloads is used first."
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
                "unlock.bat uses the root shell to write the exploit: patched LK, "
                "unlocked fastboot and TWRP. This part is persistent."
            ),
            do=(
                "Do not unlock the screen or reboot the tablet since GhostLock. "
                "Click Run step, accept the script's disclaimer in the console, "
                "leave the tablet alone, and wait for 'Unlock OK' and 'Rebooting "
                "to TWRP'. Do not unplug the cable or let the PC sleep."
            ),
            expect="The console ends with 'Done, device should reboot to TWRP', and the tablet shows TWRP.",
            risk=(
                "HIGH. This writes boot-chain partitions. An interrupted write can "
                "brick the tablet; unbrick-step.bat in the same folder is the way "
                "back while the preloader is alive."
            ),
            source=UNLOCK_PAGE,
            confirm="Run unlock.bat now? Do not interrupt it once it starts.",
            gate=_temp_root_ready,
            already=_unlock_done,
            command=lambda ctx: _unlock_command(ctx),
            console=True,
            note=(
                "If it stops before 'Unlock OK', nothing has been written yet: "
                "reconnect and try again. If a later flash fails and the tablet "
                "will not boot, connect USB first and then power, and run "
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
            do=(
                "Nothing. If it failed, power the tablet off and hold VOLUME UP "
                "while connecting the power cable, or run `adb reboot recovery` "
                "from rooted Fire OS."
            ),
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
            title="Download LineageOS 24.0, recovery.img, MindTheGapps and Magisk",
            what="Fetch the ROM, recovery, GApps and Magisk from their releases.",
            why=(
                "LineageOS 24.0 for trona is a beta published in "
                "amazon-oss/releases. It installs through LineageOS recovery, not "
                "TWRP, so recovery.img is needed as well as the ROM. MindTheGapps 17 "
                "is the arm64 package for Android 17, and Magisk v31.1 patches the "
                "boot image for root."
            ),
            do=(
                "Nothing. Rebirth picks the newest lineage-24-trona build and "
                "downloads all four files. Pass --rom, --recovery or --gapps to use "
                "files you already have; a local Magisk-v31.1.apk is used too."
            ),
            expect="The ROM ZIP, recovery.img, GApps ZIP and Magisk APK are in the workspace.",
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
                "Nothing. Rebirth patches a copy of recovery.img so recovery ADB "
                "works on this PC, then flashes that copy and reboots into it. If "
                "the release lists more images, the thread says to flash those "
                "first with `fastboot flash <partition> <file>`."
            ),
            expect="fastboot reports OKAY, then the LineageOS recovery menu appears.",
            risk=(
                "Medium. Only recovery is written; LK, preloader and TZ are never "
                "touched. Keep the cable connected until the reboot."
            ),
            source=LINEAGE_THREAD,
            note=(
                "The hacked fastboot interface is USB 1949:05e0. Windows has no "
                "built-in driver for it, so `fastboot devices` can stay empty while "
                "the tablet screen shows fastboot. Install the WinUSB fastboot "
                "driver linked from the ROM thread:\n  %s" % WINDOWS_FASTBOOT
            ),
            gate=_fastboot_present,
            prepare=prepare_recovery_image,
            command=lambda ctx: _flash_recovery_command(ctx),
            destructive=True,
        ),
        Step(
            id="format-data",
            title="Format data in LineageOS recovery",
            what="Erase Fire OS's user data so Android 17 can start clean.",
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
                "sideload. This replaces the system partition with Android 17."
            ),
            do=(
                "On the tablet choose Apply update > Apply from ADB. The screen "
                "will say 'Now send the package...'. Then press Run step here. "
                "Rebirth sends the ZIP and prints the percentage. Do not unplug "
                "the cable."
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
                "After the ROM finishes, recovery returns to its main menu. On the "
                "tablet choose Apply update > Apply from ADB again. When the "
                "screen says 'Now send the package...', press Run step here. "
                "When the tablet shows 'Signature verification failed / Install "
                "anyway?', No is highlighted by default. Press Volume Down once "
                "to highlight Yes, then press Power. Pressing Power while No is "
                "highlighted gives Error 21. The signature warning is expected for "
                "GApps and is not an error."
            ),
            expect="Recovery reports the GApps install finished.",
            risk="Low. If it fails or you answer No, the ROM still boots without Google apps; sideload them again later.",
            source=LINEAGE_THREAD,
            note="The APK set is arm64 for Android 17 (MindTheGapps 17). The ARM/ARM64 mix-up that breaks the Echo Show does not apply here.",
            manual=True,
            allow_fail=True,
            gate=_sideload_ready,
            command=lambda ctx: _sideload_command(ctx, "gapps"),
        ),
        Step(
            id="rom-reboot",
            title="Reboot into LineageOS",
            what="Start Android 17 for the first time.",
            why="First boot takes several minutes: it is building the runtime and encrypting data, not stuck.",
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
                "Magisk v31.1, and writes PREINITDEVICE from the boot image fstab "
                "(metadata on trona) so the Magisk app shows root as installed "
                "without an extra setup prompt. It also applies the trona fix "
                "from the ROM thread: rename the single skip_initramfs string "
                "inside magiskinit to skip_initramfz. Without that fix trona's "
                "bootloader sends Magisk down the legacy path and Android 17 "
                "panics."
            ),
            do=(
                "If the tablet is still starting LineageOS, wait for it to finish "
                "first. Then power it off, hold VOLUME DOWN, and connect the USB "
                "cable to reach hacked fastboot. Press Run step. Rebirth builds the "
                "rooted boot image on this PC, flashes the boot partition, and "
                "reboots into LineageOS."
            ),
            expect="fastboot reports OKAY for boot, then LineageOS starts with Magisk root active.",
            risk=(
                "Medium. Only the boot partition is written. If LineageOS does not "
                "start, enter hacked fastboot again and flash the original boot.img "
                "from the LineageOS ZIP to undo root."
            ),
            source=LINEAGE_THREAD,
            note=(
                "The rooted image is %s in the workspace. The stock boot.img stays "
                "inside the LineageOS ZIP, so the same step can rebuild the image "
                "on any PC with no PC key or prebuilt file. Do not use the Magisk "
                "app's Install button on this tablet: its patcher does not apply "
                "the trona fix and leaves LineageOS unable to start. If that "
                "happens, run this step again in Rebirth." % ROOT_BOOT_NAME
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
                "Magisk card shows version 31.1 (31100). Cancel any prompt that "
                "asks to install again."
            ),
            expect="Magisk v31.1 opens on the tablet and shows root is installed without asking for additional setup.",
            risk="None. Installs one app over adb.",
            source=MAGISK_PAGE,
            gate=_lineage_adb_ready,
            command=lambda ctx: _install_magisk_app_command(ctx),
        ),
    ]


def _root_only_steps() -> List[Step]:
    """Root an unlocked trona that already runs LineageOS 24.0.

    This plan skips unlock, recovery, data format and ROM/GApps sideload. It
    only fetches boot.img's source ZIP and Magisk, then reuses the same root
    flash and app install steps as the full LineageOS target.
    """
    return [
        Step(
            id="root-files",
            title="Get the LineageOS ZIP and Magisk 31.1",
            what="Fetch the stock boot.img source and the Magisk v31.1 APK.",
            why=(
                "Root changes only the boot partition. Rebirth takes boot.img "
                "from the LineageOS ZIP, so it needs the same "
                "lineage-24.0-*-trona.zip build that is installed, plus Magisk "
                "v31.1. Recovery, GApps and your data are not touched."
            ),
            do=(
                "Nothing. Rebirth uses the LineageOS ZIP in the workspace or "
                "Downloads, or downloads the newest one, then gets "
                "Magisk-v31.1.apk. If your installed LineageOS build is older "
                "than the newest release, save that build's ZIP in the workspace "
                "first."
            ),
            expect="The LineageOS ZIP and Magisk-v31.1.apk are in the workspace.",
            risk="None. Nothing is flashed yet.",
            source=LINEAGE_PAGE,
            prepare=ensure_root_files,
        ),
    ] + _root_steps()


def steps(device, option: FirmwareOption, ctx: Context) -> List[Step]:
    common = _unlock_steps(device, ctx)
    if option.id == "root":
        return _root_only_steps()
    if option.id == "lineageos":
        return common + _lineage_steps(device, ctx)
    return common
