"""Verified partition images for the Fire TV Stick 4K family (karat).

Magisk is flashed from TWRP and patches the boot image. A bad patch leaves the
Stick in a boot loop with no Fire OS to boot. The verified post-unlock guide
saves the stock boot image from TWRP with ``adb pull /dev/block/by-name/boot``
and writes it back with ``dd``, which works from Windows. This module does the
same for the three partitions that Magisk and a Fire OS update can change:

  * ``boot``   - the kernel and ramdisk Magisk patches;
  * ``system`` - the Fire OS system, a logical partition in ``super``;
  * ``vendor`` - the Fire OS vendor partition, also a logical partition.

TWRP's own command line cannot select vendor. Its ``backup`` letters cover
system, data, cache, recovery, boot, and-sec and sd-ext only, and the karat
fstab mounts system at ``/system_root`` anyway. So the images are pulled from
the partitions' block devices, and the same bytes are written back with
``dd``. That is the route the thread uses for boot.

Each image is hashed on the PC, and on the Stick too when TWRP has
``sha256sum``. A point belongs to one serial, and Rebirth refuses to write it
to another Stick.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from typing import Callable, Dict, List, Optional, Tuple

from . import detect
from .restorepoint import _write_manifest, _write_text, file_sha256, human_size
from .runner import Stop

NAME_PREFIX = "karat-preflash"
PULL_TIMEOUT = 3600
HASH_TIMEOUT = 1800
PUSH_TIMEOUT = 3600
WRITE_TIMEOUT = 1800
DEVICE_TMP = "/sdcard/rebirth-restore"
MIN_SPACE_HEADROOM = 64 * 1024 * 1024

# Partition name and the block device TWRP maps it to. The restore side writes
# to these paths only, never to a path read from a manifest.
PARTITIONS = (
    ("boot", "/dev/block/by-name/boot"),
    ("system", "/dev/block/mapper/system"),
    ("vendor", "/dev/block/mapper/vendor"),
)
PARTITION_DEVICES = dict(PARTITIONS)
PRODUCTS = ("karat", "mantra", "mantra_plus")

TWRP_HINT = (
    "Boot the Stick into TWRP first: run `boot-recovery.bat` from the "
    "amonet-karat folder, or `adb reboot recovery` from a booted Fire OS, then "
    "connect the micro-USB cable. A booted Fire OS cannot read these partitions."
)


# --------------------------------------------------------------------------- adb
def _prop(adb: str, serial: str, name: str) -> str:
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "getprop", name], timeout=10
    )
    return (out or "").strip() if code == 0 else ""


def _devices(adb: str) -> List[Tuple[str, str]]:
    _code, out, _err = detect.run([adb, "devices"], timeout=15)
    found: List[Tuple[str, str]] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "recovery"):
            found.append((parts[0], parts[1]))
    return found


def target(serial: str = "") -> Tuple[str, str, str]:
    """(adb, serial, TWRP version) for the Stick that is in recovery now."""
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed, so a backup of the Stick cannot be made.",
            "Install Android platform-tools (`winget install "
            "Google.PlatformTools`), then run this step again.",
        )
    devices = _devices(adb)
    if not devices:
        raise Stop("No device answers adb, so there is no TWRP to read.", TWRP_HINT)

    matches: List[Tuple[str, str]] = []
    wrong: List[str] = []
    for serial_id, _state in devices:
        product = _prop(adb, serial_id, "ro.product.device").lower()
        if product not in PRODUCTS:
            wrong.append("%s (%s)" % (serial_id, product or "unknown product"))
            continue
        twrp = _prop(adb, serial_id, "ro.twrp.version")
        if not twrp:
            raise Stop(
                "The Stick answers adb but not as TWRP, so it cannot be read.",
                TWRP_HINT,
            )
        matches.append((serial_id, twrp))

    if serial:
        for serial_id, twrp in matches:
            if serial_id == serial:
                return adb, serial_id, twrp
        raise Stop(
            "The Stick Rebirth saved (%s) is not in TWRP." % serial,
            "Reconnect that Stick and boot it into TWRP, or run `rebirth detect` "
            "and choose this one.",
        )
    if len(matches) == 1:
        return adb, matches[0][0], matches[0][1]
    if len(matches) > 1:
        raise Stop(
            "More than one Fire TV Stick is in TWRP, so the backup could read the "
            "wrong one.",
            "Unplug the others, or run `rebirth detect` and choose the Stick, then "
            "run this step again.",
        )
    raise Stop(
        "The device answering adb is not a 2nd generation Fire TV Stick 4K.",
        "Found: %s. This point is for karat, mantra and mantra_plus only."
        % ", ".join(wrong or ["nothing recognisable"]),
    )


def _device_size(adb: str, serial: str, device: str) -> Optional[int]:
    """The partition size in bytes, when TWRP has a working `blockdev`."""
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "blockdev", "--getsize64", device], timeout=30
    )
    text = (out or "").strip()
    return int(text) if code == 0 and text.isdigit() else None


def _device_hash(adb: str, serial: str, path: str) -> str:
    """SHA-256 of a file or block device on the Stick, or "" without the applet."""
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "sha256sum", path], timeout=HASH_TIMEOUT
    )
    match = re.search(r"\b[0-9a-fA-F]{64}\b", out or "") if code == 0 else None
    return match.group(0).lower() if match else ""


# ------------------------------------------------------------------------ naming
def points_dir(workdir: str) -> str:
    return os.path.join(workdir, "restore-points")


def new_name(now: Optional[float] = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return "%s-%s" % (NAME_PREFIX, stamp)


def load_manifest(path: str) -> Optional[Dict]:
    try:
        with open(os.path.join(path, "manifest.json"), "r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


# ------------------------------------------------------------------------ verify
def verify_point(path: str, deep: bool = True) -> List[str]:
    """Every problem with a point; an empty list means it is intact."""
    manifest = load_manifest(path)
    if not manifest:
        return ["manifest.json is missing or unreadable"]
    if manifest.get("kind") != "partition-images":
        return ["manifest.json is not a Stick partition image point"]
    entries = manifest.get("partitions")
    if not isinstance(entries, list) or not entries:
        return ["manifest.json lists no partitions"]

    problems: List[str] = []
    total = 0
    seen: List[str] = []
    for item in entries:
        if not isinstance(item, dict):
            problems.append("manifest.json has an invalid partition entry")
            continue
        name = item.get("name")
        filename = item.get("file")
        size = item.get("size")
        digest = item.get("sha256")
        if name not in PARTITION_DEVICES:
            problems.append("manifest.json names an unknown partition: %r" % (name,))
            continue
        if not isinstance(filename, str) or filename != name + ".img":
            problems.append("%s has an unexpected file name" % name)
            continue
        if not isinstance(size, int) or size <= 0:
            problems.append("%s has an invalid size in manifest.json" % name)
            continue
        target_path = os.path.join(path, filename)
        if not os.path.isfile(target_path):
            problems.append("%s is missing from the PC copy" % filename)
            continue
        if os.path.getsize(target_path) != size:
            problems.append(
                "%s is %d bytes on the PC but %d in the manifest"
                % (filename, os.path.getsize(target_path), size)
            )
            continue
        if deep:
            if not isinstance(digest, str) or len(digest) != 64:
                problems.append("%s has no SHA-256 in manifest.json" % name)
                continue
            if file_sha256(target_path) != digest:
                problems.append("%s does not match its recorded SHA-256" % name)
                continue
        seen.append(name)
        total += size

    missing = [name for name, _device in PARTITIONS if name not in seen]
    if missing:
        problems.append("the point has no %s image" % ", ".join(missing))
    if isinstance(manifest.get("total_bytes"), int) and manifest["total_bytes"] != total:
        problems.append(
            "manifest.json says %d bytes but its images add up to %d"
            % (manifest["total_bytes"], total)
        )
    return problems


def list_points(workdir: str) -> List[Dict]:
    """Every point in the workspace, newest first, with shallow checks."""
    parent = points_dir(workdir)
    if not os.path.isdir(parent):
        return []
    points: List[Dict] = []
    for entry in os.listdir(parent):
        path = os.path.join(parent, entry)
        if not os.path.isdir(path):
            continue
        manifest = load_manifest(path) or {}
        if manifest.get("kind") != "partition-images":
            continue
        points.append(
            {
                "path": path,
                "name": manifest.get("name") or entry,
                "manifest": manifest,
                "problems": verify_point(path, deep=False),
            }
        )
    points.sort(key=lambda item: str(item["manifest"].get("created", "")), reverse=True)
    return points


def find_verified_local(parent: str, serial: str) -> Optional[str]:
    """The newest complete local point for this Stick."""
    if not os.path.isdir(parent):
        return None
    candidates: List[Tuple[str, str]] = []
    for entry in os.listdir(parent):
        path = os.path.join(parent, entry)
        if not os.path.isdir(path):
            continue
        manifest = load_manifest(path)
        if not manifest or manifest.get("serial") != serial:
            continue
        candidates.append((str(manifest.get("created", "")), path))
    for _created, path in sorted(candidates, reverse=True):
        if not verify_point(path, deep=True):
            return path
    return None


def pick(workdir: str, name: Optional[str] = None) -> Dict:
    """One point by folder name, or the newest complete one."""
    points = list_points(workdir)
    if not points:
        raise Stop(
            "There is no Stick restore point in this workspace yet.",
            "Run the Fire TV Stick 4K plan: its backup step pulls boot, system and "
            "vendor before Magisk is flashed.",
        )
    if name:
        for point in points:
            if name in (point["name"], os.path.basename(point["path"])):
                return point
        raise Stop(
            "No restore point is named %r." % name,
            "Known points: " + ", ".join(point["name"] for point in points),
        )
    complete = [point for point in points if not point["problems"]]
    if not complete:
        newest = points[0]
        raise Stop(
            "Every Stick restore point in this workspace is incomplete.",
            "Newest: %s. Its problems: %s"
            % (newest["name"], "; ".join(newest["problems"][:4]) or "unknown"),
        )
    return complete[0]


# ------------------------------------------------------------------------ create
def _markdown(manifest: Dict) -> str:
    name = manifest["name"]
    serial = manifest.get("serial", "unknown")
    rows = "\n".join(
        "| `%s` | `%s` | `%s` |"
        % (item["name"], item["device"], human_size(int(item["size"])))
        for item in manifest.get("partitions", [])
    )
    commands = "\n".join(
        "adb -s {serial} push {file} /sdcard/rebirth-restore/{file}\n"
        "adb -s {serial} shell \"dd if=/sdcard/rebirth-restore/{file} "
        "of={device} bs=4M conv=fsync; sync\"".format(
            serial=serial, file=item["file"], device=item["device"]
        )
        for item in manifest.get("partitions", [])
    )
    return """# Fire TV Stick 4K restore point {name}

Created **{created}** from the Fire TV Stick 4K family (codename `karat`),
serial `{serial}`, running TWRP `{twrp}`.

This folder is a set of raw partition images pulled from the Stick to this PC
and hashed. `manifest.json` records the size and SHA-256 of every image.

| Partition | Block device on the Stick | Size |
|---|---|---|
{rows}

## One-click restore

1. Boot the Stick into TWRP: run `boot-recovery.bat` from the amonet-karat
   folder, or `adb reboot recovery` from a booted Fire OS. Connect the
   micro-USB cable.
2. Run:

   ```bat
   rebirth restore-point --restore {name}
   ```

   In the packaged build use `"Rebirth CLI.exe" restore-point --restore {name}`.

Rebirth re-checks every hash, pushes each image to `/sdcard/rebirth-restore/`,
checks it on the Stick, writes it with `dd` and reboots. It refuses a point
made on a different Stick.

## Restore by hand

With TWRP running and the Stick on micro-USB, from this folder:

```bat
{commands}
adb -s {serial} reboot
```

Each image is written over the whole partition, so the size must match. These
images belong to the Stick with serial `{serial}`; do not write them to another
one.

## What this point contains

* `boot.img` - the kernel and ramdisk, the partition Magisk patches.
* `system.img` - the Fire OS system partition.
* `vendor.img` - the Fire OS vendor partition.
* `manifest.json` and this file.

It does not contain user data, and it does not contain `super`, `vbmeta`, `lk`
or the TEE partitions. Restoring this point does not relock the bootloader and
does not remove TWRP.

## If a restore does not work

* **A SHA-256 mismatch** - the PC copy is damaged. Do not use it. Flash a stock
  Fire OS build for karat in TWRP instead.
* **`dd` stops with an error** - the image is still at
  `/sdcard/rebirth-restore/` on the Stick. Reboot to TWRP and run the command
  again.
* **The serial does not match** - that is a different Stick. Do not edit
  `manifest.json` to get past the check.
""".format(
        name=name,
        created=manifest.get("created", "unknown"),
        serial=serial,
        twrp=manifest.get("twrp", "unknown"),
        rows=rows,
        commands=commands,
    )


def _pull_all(
    adb: str,
    serial: str,
    path: str,
    sizes: Dict[str, Optional[int]],
    entries: List[Dict],
    emit: Callable[[str], None],
) -> None:
    """Pull, size-check and hash each partition into `entries`."""
    for part, device in PARTITIONS:
        local = os.path.join(path, part + ".img")
        code, out, err = detect.run(
            [adb, "-s", serial, "pull", device, local], timeout=PULL_TIMEOUT
        )
        if code != 0 or not os.path.isfile(local):
            raise Stop(
                "Could not read the %s partition from the Stick." % part,
                ((out or "") + (err or "")).strip()[:300]
                + "\nThe Stick has not been changed. Check that it is still in "
                "TWRP, replug the cable, and run this step again.",
            )
        size = os.path.getsize(local)
        if size <= 0:
            raise Stop(
                "The %s image came back empty." % part,
                "The Stick has not been changed. Run this step again; if it stays "
                "empty, back up that partition from TWRP's own Backup screen.",
            )
        known = sizes.get(part)
        if known and size != known:
            raise Stop(
                "The %s image is %s on the PC but %s on the Stick."
                % (part, human_size(size), human_size(known)),
                "That is a short transfer, so the copy is not a backup. The Stick "
                "has not been changed. Replug the cable and run this step again.",
            )
        digest = file_sha256(local)
        recorded = _device_hash(adb, serial, device)
        if recorded and recorded != digest:
            raise Stop(
                "The %s image changed while it was copied." % part,
                "The PC copy does not match the Stick's own hash. Replug the cable "
                "and run this step again; nothing was written to the Stick.",
            )
        emit(
            "[ok] %s: %s, SHA-256 %s%s"
            % (
                part,
                human_size(size),
                digest[:16],
                "" if recorded else " (the Stick has no sha256sum)",
            )
        )
        entries.append(
            {
                "name": part,
                "device": device,
                "file": part + ".img",
                "size": size,
                "sha256": digest,
            }
        )


def create(
    ctx,
    emit: Optional[Callable[[str], None]] = None,
    name: Optional[str] = None,
) -> str:
    """Pull boot, system and vendor to the workspace and verify them."""
    emit = emit or ctx.emit
    adb, serial, twrp = target(ctx.serial)
    parent = points_dir(ctx.workdir)
    os.makedirs(parent, exist_ok=True)

    existing = find_verified_local(parent, serial)
    if existing:
        emit("[ok] A verified restore point for this Stick is already here: %s" % existing)
        emit(
            "Restore it with: rebirth restore-point --restore %s"
            % os.path.basename(existing)
        )
        ctx.extra["restore_point"] = existing
        return existing

    sizes: Dict[str, Optional[int]] = {
        part: _device_size(adb, serial, device) for part, device in PARTITIONS
    }
    total = sum(size for size in sizes.values() if size)
    if total and shutil.disk_usage(parent).free < total + MIN_SPACE_HEADROOM:
        raise Stop(
            "This PC has %s free, but the three images need %s."
            % (human_size(shutil.disk_usage(parent).free), human_size(total)),
            "Nothing was read from the Stick. Free space on this PC and run this "
            "step again.",
        )

    folder = name or new_name()
    path = os.path.join(parent, folder)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    emit("Pulling boot, system and vendor from the Stick. This can take a few minutes.")

    entries: List[Dict] = []
    try:
        _pull_all(adb, serial, path, sizes, entries, emit)
    except Stop:
        # A half-written point is not a backup, and must not look like one.
        shutil.rmtree(path, ignore_errors=True)
        raise

    total = sum(item["size"] for item in entries)
    manifest = {
        "version": 1,
        "kind": "partition-images",
        "name": folder,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "device": "karat",
        "serial": serial,
        "twrp": twrp,
        "partitions": entries,
        "total_bytes": total,
        "device_dir": DEVICE_TMP,
        "restore_command": "rebirth restore-point --restore %s" % folder,
    }
    _write_manifest(os.path.join(path, "manifest.json"), manifest)
    _write_text(os.path.join(path, "RESTORE.md"), _markdown(manifest))

    problems = verify_point(path, deep=True)
    if problems:
        raise Stop(
            "The restore point failed its final check.",
            "; ".join(problems[:5]),
        )

    emit(
        "[ok] Verified on the PC: boot, system and vendor, %s. Every SHA-256 is "
        "in manifest.json." % human_size(total)
    )
    emit("[ok] Restore point: %s" % path)
    emit("Restore it with: rebirth restore-point --restore %s" % folder)
    ctx.extra["restore_point"] = path
    return path


# ----------------------------------------------------------------------- restore
def _storage_free(adb: str, serial: str) -> Optional[int]:
    """Free kilobytes under /sdcard, or None."""
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "df", "-k", "/sdcard"], timeout=20
    )
    if code != 0:
        return None
    for line in (out or "").splitlines()[1:]:
        parts = line.split()
        for index, part in enumerate(parts):
            if part.endswith("%") and part[:-1].isdigit() and index >= 2:
                available = parts[index - 1]
                return int(available) if available.isdigit() else None
    return None


def restore(
    path: str,
    emit: Optional[Callable[[str], None]] = None,
    reboot: bool = True,
) -> None:
    """Verify a point, write each image back with dd, and reboot."""
    emit = emit or (lambda line: None)
    problems = verify_point(path, deep=True)
    if problems:
        raise Stop(
            "The restore point on the PC is not intact, so it was not used.",
            "; ".join(problems[:6])
            + "\nDo not write a damaged backup. Flash a stock Fire OS build for "
            "karat in TWRP instead, or recover the point from a copy you kept.",
        )

    manifest = load_manifest(path) or {}
    folder = manifest.get("name")
    if not isinstance(folder, str) or not folder:
        raise Stop(
            "The restore point has no name.",
            "manifest.json is incomplete. Run `rebirth restore-point --verify`.",
        )

    adb, serial, _twrp = target()
    if manifest.get("serial") != serial:
        raise Stop(
            "This restore point belongs to a different Stick.",
            "The point was made on serial %s; the connected Stick is %s. Partition "
            "images are device-specific. Connect the original Stick, or make a new "
            "point for this one." % (manifest.get("serial", "unknown"), serial),
        )

    entries = []
    for item in manifest.get("partitions", []):
        name = item.get("name")
        device = PARTITION_DEVICES.get(name)
        if device is None:
            raise Stop(
                "The point names a partition Rebirth will not write: %r" % (name,),
                "Only boot, system and vendor are restored from this kind of point.",
            )
        entries.append((item, device))

    largest = max(item["size"] for item, _device in entries)
    free = _storage_free(adb, serial)
    if free is not None and free * 1024 < largest + MIN_SPACE_HEADROOM:
        raise Stop(
            "The Stick has %s free, but the largest image needs %s."
            % (human_size(free * 1024), human_size(largest)),
            "Nothing was written. In TWRP, open File Manager and delete old "
            "folders under /sdcard, then run the restore again.",
        )

    detect.run([adb, "-s", serial, "shell", "mkdir", "-p", DEVICE_TMP], timeout=60)
    emit("PC copy verified. Writing boot, system and vendor back to the Stick...")

    for item, device in entries:
        name = item["name"]
        remote = "%s/%s.img" % (DEVICE_TMP, name)
        source = os.path.join(path, item["file"])
        code, _out, err = detect.run(
            [adb, "-s", serial, "push", source, remote], timeout=PUSH_TIMEOUT
        )
        if code != 0:
            raise Stop(
                "The %s image could not be copied to the Stick." % name,
                (err or "").strip()
                + "\nNothing else was written. Free space in TWRP and run the "
                "restore again; the PC copy is still verified.",
            )
        recorded = _device_hash(adb, serial, remote)
        if recorded and recorded != item["sha256"]:
            raise Stop(
                "The %s image changed while it was copied to the Stick." % name,
                "Nothing was written to the partition. Replug the cable and run "
                "the restore again.",
            )
        command = "dd if=%s of=%s bs=4M conv=fsync; sync" % (remote, device)
        code, out, err = detect.run(
            [adb, "-s", serial, "shell", command], timeout=WRITE_TIMEOUT
        )
        if code != 0:
            raise Stop(
                "Writing the %s image to %s failed." % (name, device),
                ((out or "") + (err or "")).strip()[:300]
                + "\nThe image is still at %s. Boot TWRP and run the dd command "
                "by hand from RESTORE.md." % remote,
            )
        detect.run([adb, "-s", serial, "shell", "rm", "-rf", remote], timeout=120)
        emit("[ok] Wrote %s (%s) to %s." % (name, human_size(item["size"]), device))

    emit("[ok] boot, system and vendor are back on the Stick.")
    if reboot:
        emit("Rebooting into Fire OS.")
        code, _out, _err = detect.run([adb, "-s", serial, "reboot"], timeout=30)
        if code != 0:
            emit("[!] adb could not reboot the Stick. Choose Reboot > System in TWRP.")
        else:
            emit("[ok] Reboot sent.")
    else:
        emit("Restore finished. Reboot from TWRP when you are ready.")
