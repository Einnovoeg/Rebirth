"""Verified TWRP restore points for the Echo Show 5.

The LineageOS plan erases user data and replaces ``system`` and ``boot``. If the
ROM does not boot, the old way back was hunting for an Amazon OTA. This module
makes the way back part of the plan:

  * TWRP backs up the Fire OS ``system`` and ``boot`` partitions;
  * every file is pulled to the PC and compared with the sizes TWRP reports,
    and with the Show's own ``sha256sum`` when TWRP ships one;
  * a manifest records each file's size and SHA-256, and a RESTORE.md holds the
    restore plan next to the data;
  * ``restore()`` re-verifies the PC copy, pushes it back, checks it on the
    Show, restores it, and reboots.

Only ``system`` and ``boot`` are backed up. The wipe erases user data either
way, and an 8 GB Show cannot hold a second copy of it next to the system
backup. The data partition is therefore deliberately not part of the point.

TWRP's command line is asymmetric, as its source implements it:

  * ``backup SB <name>``       - partition letters first, name last;
  * ``restore <folder> SB``    - folder first, partition letters last.

The OpenRecoveryScript parser splits ``restore`` at the last space, so the
folder must come first. The TWRP FAQ shows the reverse; the source wins.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from typing import Callable, Dict, List, Optional, Tuple

from . import detect
from . import twrp as twrp_rules
from .runner import Stop, pretty_command

NAME_PREFIX = "lineage-preflash"
BACKUP_PARTS = "SB"                 # system + boot: the partitions LineageOS replaces
RESTORE_PARTS = "SB"
BACKUP_PARTITIONS = ("boot", "system")
TRANSFER_TIMEOUT = 3600             # 1.5 GB over USB with a slow eMMC
HASH_TIMEOUT = 1800
ROM_HEADROOM_KB = 1536 * 1024       # room for LineageOS + MindTheGapps afterwards
MIN_SPACE_HEADROOM_KB = 256 * 1024
TWRP_HINT = (
    "Boot the Show into TWRP first: unplug its power, hold VOLUME UP, plug the "
    "power back in, and let go when the TWRP screen appears. Then connect "
    "micro-USB. A booted Fire OS cannot make or restore this backup."
)


# --------------------------------------------------------------------------- helpers

def human_size(count: int) -> str:
    size = float(count)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return "%d B" % int(size)
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%d B" % count


def points_dir(workdir: str) -> str:
    return os.path.join(workdir, "restore-points")


def new_name(now: Optional[float] = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    return "%s-%s" % (NAME_PREFIX, stamp)


def device_root(serial: str) -> str:
    return "/sdcard/TWRP/BACKUPS/%s" % serial


def device_dir(serial: str, folder: str) -> str:
    return "%s/%s" % (device_root(serial), folder)


def file_sha256(path: str, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def parse_ls(text: str) -> List[Tuple[str, str, int]]:
    """Parse ``ls -l`` output into (permissions, name, size) rows.

    adb on Windows ends lines with CRLF, and toybox prints date, time and name
    in the usual order. Symlink targets are dropped from the name.
    """
    rows: List[Tuple[str, str, int]] = []
    for line in (text or "").splitlines():
        line = line.rstrip("\r")
        parts = line.split()
        if len(parts) < 8 or len(parts[0]) < 10:
            continue
        permissions = parts[0]
        if permissions[0] not in "-dlcbps":
            continue
        if not parts[4].isdigit():
            continue
        name = " ".join(parts[7:])
        if " -> " in name:
            name = name.split(" -> ", 1)[0].strip()
        if name:
            rows.append((permissions, name, int(parts[4])))
    return rows


def parse_df(text: str) -> Optional[Tuple[int, int]]:
    """(used KB, available KB) from ``df -k`` output, or None."""
    for line in (text or "").splitlines()[1:]:
        parts = line.split()
        if len(parts) < 5:
            continue
        percent = None
        for index, part in enumerate(parts):
            if part.endswith("%") and part[:-1].isdigit():
                percent = index
                break
        if percent is None or percent < 3:
            continue
        used, available = parts[percent - 2], parts[percent - 1]
        if used.isdigit() and available.isdigit():
            return int(used), int(available)
    return None


def partition_files(names) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for name in names:
        if ".win" not in name:
            continue
        partition = name.split(".", 1)[0]
        found.setdefault(partition, []).append(name)
    return found


def _adb_devices(adb: str) -> List[Tuple[str, str]]:
    _code, out, _err = detect.run([adb, "devices"], timeout=10)
    found: List[Tuple[str, str]] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "recovery"):
            found.append((parts[0], parts[1]))
    return found


def _prop(adb: str, serial: str, name: str) -> str:
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "getprop", name], timeout=10
    )
    return (out or "").strip() if code == 0 else ""


def twrp_target() -> Tuple[str, str, str]:
    """(adb, serial, TWRP version) for the Show that is in recovery right now."""
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed, so a TWRP backup cannot be made.",
            "Install Android platform-tools (`rebirth doctor drivers --install` "
            "on Windows installs it), then run this step again.",
        )
    devices = _adb_devices(adb)
    if not devices:
        raise Stop("No device answers adb, so there is no TWRP to back up.", TWRP_HINT)

    wrong: List[str] = []
    for serial, _state in devices:
        product = _prop(adb, serial, "ro.product.device").lower()
        if not product.startswith("checkers"):
            wrong.append("%s (%s)" % (serial, product or "unknown product"))
            continue
        twrp = _prop(adb, serial, "ro.twrp.version")
        if not twrp:
            raise Stop(
                "The Show answers adb but not as TWRP, so it cannot be backed up.",
                TWRP_HINT,
            )
        return adb, serial, twrp

    raise Stop(
        "The device answering adb is not the Echo Show 5.",
        "Found: %s. Connect the Show in TWRP and disconnect other Echoes, then "
        "run this step again." % ", ".join(wrong or ["nothing recognisable"]),
    )


def _run(emit: Callable[[str], None], command: List[str], timeout: int):
    emit("$ " + pretty_command(command))
    return detect.run(command, timeout=timeout)


def _ls_sizes(adb: str, serial: str, directory: str) -> Dict[str, int]:
    code, out, err = detect.run(
        [adb, "-s", serial, "shell", "ls", "-l", directory], timeout=60
    )
    if code != 0:
        raise Stop(
            "TWRP is not answering for %s." % directory,
            (err or out or "adb returned no output.").strip()
            + "\nReplug the Show's micro-USB cable and run this step again.",
        )
    sizes = {
        name: size
        for permissions, name, size in parse_ls(out)
        if not permissions.startswith("d")
    }
    if not sizes:
        raise Stop(
            "TWRP has no files in %s." % directory,
            "The backup did not start. Check that the Show is in TWRP and that "
            "its storage is mounted, then run this step again.",
        )
    return sizes


def _check_partitions(sizes: Dict[str, int]) -> None:
    found = partition_files(sizes)
    missing = [part for part in BACKUP_PARTITIONS if not found.get(part)]
    empty = [name for name, size in sizes.items() if size <= 0]
    if missing or empty:
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if empty:
            details.append("empty: " + ", ".join(sorted(empty)[:5]))
        raise Stop(
            "TWRP did not finish the boot and system backup (%s)." % "; ".join(details),
            "Nothing was wiped. The Show's storage may be full: in TWRP, open "
            "File Manager and delete old folders under /sdcard/TWRP/BACKUPS, "
            "then run this step again. If it still stops, open TWRP > Backup, "
            "tick Boot and System, name the backup lineage-preflash-manual, and "
            "swipe to back up by hand; running this step again pulls and "
            "verifies that folder.",
        )


def _check_space(adb: str, serial: str, emit: Callable[[str], None]) -> None:
    system = None
    storage = None
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "df", "-k", "/system"], timeout=20
    )
    if code == 0:
        system = parse_df(out)
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "df", "-k", "/sdcard"], timeout=20
    )
    if code == 0:
        storage = parse_df(out)
    if not system or not storage:
        emit("Could not read the Show's free space; TWRP will stop if it runs out.")
        return

    needed = system[0] + MIN_SPACE_HEADROOM_KB
    available = storage[1]
    if available < needed:
        raise Stop(
            "The Show has %s free, but the system backup needs about %s."
            % (human_size(available * 1024), human_size(needed * 1024)),
            "Nothing was written. In TWRP, open File Manager and delete old "
            "folders under /sdcard/TWRP/BACKUPS, then run this step again.",
        )
    emit(
        "The Show has %s free; the backup needs about %s."
        % (human_size(available * 1024), human_size(needed * 1024))
    )


def _backup_folders(adb: str, serial: str) -> List[str]:
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "ls", "-l", device_root(serial)], timeout=60
    )
    if code != 0:
        return []
    return [
        name
        for permissions, name, _size in parse_ls(out)
        if permissions.startswith("d")
    ]


def _find_backup_folder(adb: str, serial: str, requested: str) -> str:
    folders = _backup_folders(adb, serial)
    candidates = [name for name in folders if name == requested]
    if not candidates:
        candidates = [name for name in folders if requested in name]
    if not candidates:
        raise Stop(
            "TWRP did not leave a backup folder on the Show.",
            "It ran, but no folder matching %r exists under %s. Open TWRP > "
            "Backup and run Boot + System by hand; then run this step again so "
            "Rebirth can pull and verify it." % (requested, device_root(serial)),
        )
    return sorted(candidates)[-1]


def _device_free_kb(adb: str, serial: str) -> Optional[int]:
    """Free kilobytes on the Show's shared storage, or None."""
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "df", "-k", "/sdcard"], timeout=20
    )
    values = parse_df(out) if code == 0 else None
    return values[1] if values else None


def _device_backup_size(adb: str, serial: str, folder: str) -> Optional[int]:
    """Total bytes of one TWRP backup folder on the Show, or None."""
    if folder not in _backup_folders(adb, serial):
        return None
    try:
        sizes = _ls_sizes(adb, serial, device_dir(serial, folder))
    except Stop:
        return None
    return sum(sizes.values())


def _delete_device_folder(
    adb: str,
    serial: str,
    remote: str,
    local: str,
    total: int,
    emit: Callable[[str], None],
) -> bool:
    """Delete a verified backup folder from the Show and report the space freed."""
    if not remote.startswith("/sdcard/TWRP/BACKUPS/"):
        raise Stop("Refusing to remove an unexpected path: %s" % remote)
    code, _out, _err = detect.run(
        [adb, "-s", serial, "shell", "rm", "-rf", remote], timeout=120
    )
    if code == 0:
        emit(
            "[ok] Removed the device copy (%s freed). The restore point is this "
            "verified folder on the PC: %s" % (human_size(total), local)
        )
        return True
    emit(
        "[!] The device copy could not be removed; the verified PC copy is "
        "still at %s." % local
    )
    return False


def _handle_device_copy(
    ctx,
    emit: Callable[[str], None],
    adb: str,
    serial: str,
    folder: str,
    total: int,
    local: str,
    keep_device: Optional[bool],
) -> None:
    """Ask whether to delete the device copy; keep it when the user says no."""
    remote = device_dir(serial, folder)
    if keep_device is True:
        emit("[ok] The device copy stays on the Show at %s." % remote)
        return

    if keep_device is not False:
        free = _device_free_kb(adb, serial)
        size_text = human_size(total)
        low_space = free is not None and free < ROM_HEADROOM_KB
        if low_space:
            question = (
                "The Show has only %s free. Delete the backup copy on the Show to "
                "free %s for LineageOS? The verified PC copy stays at %s."
                % (human_size(free * 1024), size_text, local)
            )
        else:
            question = "Delete the backup copy on the Show to free %s?" % size_text
            if free is not None:
                question += " The Show has %s free." % human_size(free * 1024)
            question += " The verified PC copy stays at %s." % local
        if not ctx.confirm(question, default=True):
            if low_space:
                raise Stop(
                    "The backup copy stays on the Show, but the Show does not have "
                    "room for LineageOS.",
                    "The Show has %s free and needs about %s. Connect it in TWRP "
                    "and delete %s yourself, or run this step again and choose to "
                    "delete the device copy. The verified PC copy stays at %s."
                    % (
                        human_size(free * 1024),
                        human_size(ROM_HEADROOM_KB * 1024),
                        remote,
                        local,
                    ),
                )
            free_note = (
                "; %s free" % human_size(free * 1024) if free is not None else ""
            )
            emit(
                "[ok] The backup copy stays on the Show at %s (%s used%s). Delete "
                "it in TWRP later if you need the space."
                % (remote, size_text, free_note)
            )
            return
    if not _delete_device_folder(adb, serial, remote, local, total, emit):
        free = _device_free_kb(adb, serial)
        if free is not None and free < ROM_HEADROOM_KB:
            raise Stop(
                "The device copy could not be removed, and the Show does not have "
                "room for LineageOS.",
                "Delete %s in TWRP's File Manager, then run this step again. "
                "The verified PC copy is still at %s." % (remote, local),
            )


def _pending_device_point(
    adb: str, serial: str, parent: str
) -> Optional[Tuple[str, Dict[str, int]]]:
    """A complete lineage-preflash backup on the Show that is not verified here.

    This is how an interrupted pull, or a backup made by hand in TWRP, gets
    finished instead of prompting a second full backup that may not fit.
    """
    for folder in reversed(_backup_folders(adb, serial)):
        if NAME_PREFIX not in folder:
            continue
        try:
            sizes = _ls_sizes(adb, serial, device_dir(serial, folder))
            _check_partitions(sizes)
        except Stop:
            continue
        local = os.path.join(parent, folder)
        if os.path.isdir(local) and not verify_point(local, deep=True):
            continue
        return folder, sizes
    return None


def _device_hashes(
    adb: str, serial: str, remote: str, names: List[str]
) -> Dict[str, str]:
    """TWRP's own sha256sum, when the build has the toybox applet."""
    paths = [remote + "/" + name for name in names]
    code, out, _err = detect.run(
        [adb, "-s", serial, "shell", "sha256sum"] + paths, timeout=HASH_TIMEOUT
    )
    if code != 0:
        return {}
    hashes: Dict[str, str] = {}
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            hashes[os.path.basename(" ".join(parts[1:]))] = parts[0].lower()
    return hashes


def _write_text(path: str, text: str) -> None:
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=directory, delete=False, suffix=".tmp"
    )
    try:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    finally:
        handle.close()
    os.replace(handle.name, path)


def _write_manifest(path: str, manifest: Dict) -> None:
    _write_text(path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def load_manifest(path: str) -> Optional[Dict]:
    try:
        with open(os.path.join(path, "manifest.json"), "r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def verify_point(
    path: str,
    deep: bool = True,
    known_hashes: Optional[Dict[str, str]] = None,
) -> List[str]:
    """Every problem with a restore point; an empty list means it is intact.

    With ``deep=True`` every file is read and hashed again. A caller that has
    just hashed the same files in this run (``create``) can pass those hashes
    as ``known_hashes``: the written manifest is then checked against them
    instead of reading a 1-2 GB backup a second time. File presence and sizes
    are still checked on disk. Other callers keep the full re-read.
    """
    manifest = load_manifest(path)
    if not manifest:
        return ["manifest.json is missing or unreadable"]
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return ["manifest.json lists no files"]

    problems: List[str] = []
    total = 0
    seen: Dict[str, int] = {}
    for item in files:
        if not isinstance(item, dict):
            problems.append("manifest.json has an invalid file entry")
            continue
        name = item.get("name")
        size = item.get("size")
        digest = item.get("sha256")
        if not isinstance(name, str) or not name or os.path.basename(name) != name:
            problems.append("manifest.json has an unsafe file name: %r" % (name,))
            continue
        if not isinstance(size, int) or size <= 0:
            problems.append("%s has an invalid size in manifest.json" % name)
            continue
        target = os.path.join(path, name)
        if not os.path.isfile(target):
            problems.append("%s is missing from the PC copy" % name)
            continue
        if os.path.getsize(target) != size:
            problems.append(
                "%s is %d bytes on the PC but %d in the manifest"
                % (name, os.path.getsize(target), size)
            )
            continue
        if deep:
            if not isinstance(digest, str) or len(digest) != 64:
                problems.append("%s has no SHA-256 in manifest.json" % name)
                continue
            if known_hashes is not None:
                if known_hashes.get(name) != digest:
                    problems.append(
                        "%s does not match the SHA-256 computed in this run" % name
                    )
                    continue
            elif file_sha256(target) != digest:
                problems.append("%s does not match its recorded SHA-256" % name)
                continue
        seen[name] = size
        total += size

    found = partition_files(seen)
    for part in BACKUP_PARTITIONS:
        if not found.get(part):
            problems.append("the point has no %s backup file" % part)
    if isinstance(manifest.get("total_bytes"), int) and manifest["total_bytes"] != total:
        problems.append(
            "manifest.json says %d bytes but its files add up to %d"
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
        problems = verify_point(path, deep=False) if manifest else ["manifest.json is missing"]
        points.append(
            {
                "path": path,
                "name": manifest.get("name") or entry,
                "manifest": manifest,
                "problems": problems,
            }
        )
    points.sort(key=lambda item: str(item["manifest"].get("created", "")), reverse=True)
    return points


def find_verified_local(parent: str, serial: str) -> Optional[str]:
    """The newest local point for this Show whose hashes still match."""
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
            "There is no restore point on this PC yet.",
            "Run the Show 5 LineageOS target: its 'Make a restore point' step "
            "creates and verifies one before anything is wiped.",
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
        raise Stop(
            "Every restore point in this workspace is incomplete.",
            "Newest: %s. Its problems: %s"
            % (
                points[0]["name"],
                "; ".join(points[0]["problems"][:4]) or "unknown",
            ),
        )
    return complete[0]


# --------------------------------------------------------------------------- create

def _restore_markdown(manifest: Dict) -> str:
    name = manifest["name"]
    return """# Restore point {name}

Created **{created}** from the Echo Show 5 (codename `checkers`), serial
`{serial}`, running TWRP `{twrp}`.

This folder is a TWRP backup of the Fire OS **boot** and **system** partitions,
pulled to this PC and verified file by file. `manifest.json` records the size
and SHA-256 of every file; `verify_point()` in Rebirth checks them before using
the point.

## One-click restore

1. Boot the Show into TWRP: unplug its power, hold **VOLUME UP**, plug the
   power back in, and let go when the TWRP screen appears. Connect micro-USB.
2. Run:

   ```bat
   rebirth restore-point --restore {name}
   ```

   In the packaged build use `"RebirthCLI.exe" restore-point --restore {name}`.
3. Rebirth re-checks every hash, pushes this folder back, compares the sizes on
   the Show, runs `twrp restore {name} SB`, and reboots.

The folder does not have to keep its name. Rebirth reads `manifest.json`.

## Restore by hand

With TWRP running and the Show on micro-USB, from the folder that contains this
one:

```bat
adb shell mkdir -p /sdcard/TWRP/BACKUPS/{serial}
adb push "{name}" /sdcard/TWRP/BACKUPS/{serial}/
adb shell twrp restore {name} SB
```

If this folder was renamed, push it under `{name}` or use the one-click command,
which reads the name from the manifest. Or open **TWRP > Restore**, pick **{name}**, tick **Boot** and **System**, and
swipe to restore. Then reboot.

TWRP's own command line puts the folder before the partition letters; the
`{name} SB` order above is the one its parser implements.

## What this point contains

* `boot` - the Fire OS kernel and ramdisk.
* `system` - the Fire OS system partition.
* `manifest.json` and this file.

It does **not** contain `data` or internal storage. The LineageOS install wipes
data, so the user data was going to be erased either way, and an 8 GB Show
cannot hold a second copy of it next to the system backup. Restoring this point
brings Fire OS back with empty user data; set the Show up again afterwards.

This point belongs to the Show with serial `{serial}`. Rebirth refuses to
restore it onto a different serial.

## If a restore does not work

* **`Unable to locate backup`** - the push did not land. Re-run the same
  command; it pushes and verifies before restoring.
* **A SHA-256 mismatch** - the PC copy is damaged. Do not use it. Flash an
  Amazon OTA for `checkers` in TWRP instead.
* **The Show boots straight to LineageOS** - TWRP was not the recovery that
  ran. Unplug power, hold VOLUME UP, plug power back in, and retry.
* **The serial does not match** - that is a different Show. Backups are
  device-specific; do not edit `manifest.json` to get past the check.
""" .format(
        name=name,
        created=manifest.get("created", "unknown"),
        serial=manifest.get("serial", "unknown"),
        twrp=manifest.get("twrp", "unknown"),
    )


def create(
    ctx,
    name: Optional[str] = None,
    emit: Optional[Callable[[str], None]] = None,
    keep_device: Optional[bool] = None,
) -> str:
    """Make, pull and verify a restore point, returning its folder on the PC."""
    emit = emit or ctx.emit
    adb, serial, twrp = twrp_target()
    parent = points_dir(ctx.workdir)
    os.makedirs(parent, exist_ok=True)

    existing = find_verified_local(parent, serial)
    if existing:
        emit(
            "[ok] A verified restore point for this Show is already here: %s"
            % existing
        )
        emit(
            "Restore it with: rebirth restore-point --restore %s"
            % os.path.basename(existing)
        )
        manifest = load_manifest(existing) or {}
        folder = manifest.get("name") or os.path.basename(existing)
        size = _device_backup_size(adb, serial, folder)
        if size is not None:
            _handle_device_copy(
                ctx, emit, adb, serial, folder, size, existing, keep_device
            )
        ctx.extra["restore_point"] = existing
        return existing

    requested = name or ctx.extra.get("restore_point_name") or new_name()
    ctx.extra["restore_point_name"] = requested

    pending = _pending_device_point(adb, serial, parent)
    if pending:
        folder, sizes = pending
        emit(
            "Found an existing TWRP backup on the Show (%s). Finishing that "
            "instead of making a second one." % folder
        )
    else:
        _check_space(adb, serial, emit)
        emit(
            "Backing up system and boot with TWRP %s. This can take ten minutes "
            "on the Show's eMMC; do not unplug it." % twrp
        )
        code, out, err = _run(
            emit,
            [adb, "-s", serial, "shell", "twrp", "backup", BACKUP_PARTS, requested],
            TRANSFER_TIMEOUT,
        )
        # TWRP can print a backup error and still let adb exit 0. Stop here
        # so the failed backup is never treated as a finished restore point.
        failure = twrp_rules.twrp_failure((out or "") + "\n" + (err or ""))
        if failure:
            raise Stop(
                "TWRP reported an error while making the backup: %s" % failure,
                "Nothing was wiped. Check that the Show is still in TWRP and the "
                "USB cable is connected, then run this step again.",
            )
        if code != 0:
            emit(
                "[!] TWRP's backup command exited with code %d. "
                "Checking what it wrote." % code
            )
        folder = _find_backup_folder(adb, serial, requested)
        sizes = _ls_sizes(adb, serial, device_dir(serial, folder))
        _check_partitions(sizes)

    remote = device_dir(serial, folder)
    total = sum(sizes.values())
    free_bytes = shutil.disk_usage(parent).free
    if free_bytes < total + 64 * 1024 * 1024:
        raise Stop(
            "This PC has %s free, but the backup is %s."
            % (human_size(free_bytes), human_size(total)),
            "Nothing was wiped. The backup is still on the Show at %s. Free "
            "space on this PC and run this step again: Rebirth pulls the "
            "existing backup instead of making a new one." % remote,
        )
    emit(
        "The backup holds %d files (%s). Pulling them to the PC now..."
        % (len(sizes), human_size(total))
    )

    local = os.path.join(parent, folder)
    for attempt in (1, 2):
        if os.path.isdir(local):
            shutil.rmtree(local, ignore_errors=True)
        code, _out, err = _run(
            emit,
            [adb, "-s", serial, "pull", remote, parent],
            TRANSFER_TIMEOUT,
        )
        if code == 0 and os.path.isdir(local):
            local_sizes = {
                name: os.path.getsize(os.path.join(local, name))
                for name in os.listdir(local)
                if os.path.isfile(os.path.join(local, name))
            }
            missing = [
                name
                for name, size in sizes.items()
                if local_sizes.get(name) != size
            ]
            if not missing:
                break
            emit(
                "[!] The PC copy did not match the Show on attempt %d (%s). "
                "Trying again..." % (attempt, ", ".join(sorted(missing)[:3]))
            )
        else:
            emit(
                "[!] The pull did not finish on attempt %d%s. Trying again..."
                % (attempt, (": " + err.strip()) if (err or "").strip() else "")
            )
    else:
        raise Stop(
            "The backup is on the Show but this PC could not take a matching copy.",
            "Nothing was wiped. The TWRP folder is still at %s. Replug the "
            "micro-USB cable, free some space on this PC, and run this step "
            "again." % remote,
        )

    local_sizes = {
        name: os.path.getsize(os.path.join(local, name))
        for name in os.listdir(local)
        if os.path.isfile(os.path.join(local, name))
    }
    emit(
        "Pull finished. Checking every file with SHA-256; the Show's own "
        "hash check can take a few minutes on its eMMC..."
    )
    device_hashes = _device_hashes(adb, serial, remote, sorted(sizes))
    entries: List[Dict] = []
    hashed_on_device = 0
    for name in sorted(sizes):
        target = os.path.join(local, name)
        digest = file_sha256(target)
        recorded = device_hashes.get(name)
        if recorded and recorded != digest:
            raise Stop(
                "A backup file changed while it was copied: %s" % name,
                "The copy on the Show is still at %s. Replug the cable and run "
                "this step again; nothing was wiped." % remote,
            )
        if recorded:
            hashed_on_device += 1
        entries.append(
            {
                "name": name,
                "size": local_sizes[name],
                "sha256": digest,
                "partition": name.split(".", 1)[0],
            }
        )

    manifest = {
        "version": 1,
        "name": folder,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "device": "checkers",
        "serial": serial,
        "twrp": twrp,
        "partitions": list(BACKUP_PARTITIONS),
        "backup_parts": BACKUP_PARTS,
        "total_bytes": total,
        "device_dir": remote,
        "files": entries,
        "restore_command": "twrp restore %s %s" % (folder, RESTORE_PARTS),
    }
    _write_manifest(os.path.join(local, "manifest.json"), manifest)
    _write_text(os.path.join(local, "RESTORE.md"), _restore_markdown(manifest))

    # Every file was hashed just above and the manifest was written from those
    # digests. Check the written manifest, sizes and partitions against that
    # result instead of reading the whole backup a second time.
    known_hashes = {entry["name"]: entry["sha256"] for entry in entries}
    problems = verify_point(local, deep=True, known_hashes=known_hashes)
    if problems:
        raise Stop(
            "The restore point failed its final check.",
            "; ".join(problems[:5]),
        )

    emit(
        "[ok] Verified on the PC: %d files, %s. Sizes match the Show and every "
        "SHA-256 is recorded in manifest.json." % (len(entries), human_size(total))
    )
    if hashed_on_device:
        emit(
            "[ok] The Show's own sha256sum agrees on %d of %d files."
            % (hashed_on_device, len(entries))
        )

    _handle_device_copy(ctx, emit, adb, serial, folder, total, local, keep_device)

    emit("[ok] Restore point: %s" % local)
    emit(
        "Restore it with: rebirth restore-point --restore %s"
        % os.path.basename(local)
    )
    ctx.extra["restore_point"] = local
    return local


# --------------------------------------------------------------------------- restore

def restore(
    path: str,
    emit: Optional[Callable[[str], None]] = None,
    reboot: bool = True,
) -> None:
    """Verify a point on the PC, push it back, restore it, and reboot."""
    emit = emit or (lambda line: None)
    problems = verify_point(path, deep=True)
    if problems:
        raise Stop(
            "The restore point on the PC is not intact, so it was not used.",
            "; ".join(problems[:6])
            + "\nDo not restore a damaged backup. Flash an Amazon OTA for "
            "checkers in TWRP instead, or recover the point from a copy you kept.",
        )

    manifest = load_manifest(path) or {}
    folder = manifest.get("name")
    if not isinstance(folder, str) or not folder:
        raise Stop("The restore point has no backup name.", "manifest.json is incomplete.")

    adb, serial, _twrp = twrp_target()
    if manifest.get("serial") and manifest["serial"] != serial:
        raise Stop(
            "This restore point belongs to a different Show.",
            "The point was made on serial %s; the connected Show is %s. "
            "Backups are device-specific. Connect the original Show, or make a "
            "new point for this one." % (manifest["serial"], serial),
        )

    root = device_root(serial)
    remote = device_dir(serial, folder)
    _run(emit, [adb, "-s", serial, "shell", "mkdir", "-p", remote], 60)

    emit("Pushing the verified backup back to the Show...")
    for item in manifest.get("files", []):
        name = item.get("name")
        if not isinstance(name, str) or os.path.basename(name) != name:
            raise Stop("The manifest has an unsafe file name: %r" % (name,))
        source = os.path.join(path, name)
        code, _out, err = _run(
            emit,
            [adb, "-s", serial, "push", source, remote + "/" + name],
            TRANSFER_TIMEOUT,
        )
        if code != 0:
            raise Stop(
                "The backup could not be pushed back to the Show.",
                (err or "").strip()
                + "\nThe Show may have run out of space. The PC copy is still "
                "verified; free space in TWRP and run the restore again.",
            )

    remote_sizes = _ls_sizes(adb, serial, remote)
    short = [
        item["name"]
        for item in manifest.get("files", [])
        if remote_sizes.get(item["name"]) != item.get("size")
    ]
    if short:
        raise Stop(
            "The copy on the Show does not match the restore point.",
            "Different size: %s. Re-run the restore; Rebirth pushes and checks "
            "again before restoring." % ", ".join(sorted(short)[:5]),
        )

    emit("PC copy and the Show match. Restoring boot and system with TWRP...")
    command = [
        adb,
        "-s",
        serial,
        "shell",
        "twrp",
        "restore",
        folder,
        RESTORE_PARTS,
    ]
    code, out, err = _run(emit, command, TRANSFER_TIMEOUT)
    output = (out or "") + (err or "")
    failed_marker = twrp_rules.twrp_failure(output)
    if code != 0 or failed_marker:
        raise Stop(
            "TWRP did not accept the restore command.",
            "The verified backup is on the Show at %s. Open TWRP > Restore, "
            "pick %s, tick Boot and System, and swipe to restore."
            % (remote, folder),
        )

    emit("[ok] TWRP restored %s (system and boot)." % folder)
    if reboot:
        emit("Rebooting into Fire OS. Its user data is empty; set it up again.")
        code, _out, _err = detect.run(
            [adb, "-s", serial, "reboot"], timeout=30
        )
        if code != 0:
            emit("[!] The restore finished, but adb could not reboot the Show. "
                 "Choose Reboot > System in TWRP.")
        else:
            emit("[ok] Reboot sent.")
    else:
        emit("Restore finished. Reboot from TWRP when you are ready.")
