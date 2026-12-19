"""Patch a trona or onyx LineageOS 24.0 boot image with Magisk v31.1.

The Magisk app normally patches a boot image on Android. Rebirth runs on
Windows, so this module does the same small root patch in pure Python:

1. Read the stock ``boot.img`` inside the LineageOS ZIP (Android boot image,
   header version 1, xz-compressed newc cpio ramdisk).
2. Replace ``/init`` with Magisk's ``magiskinit`` and add the compressed
   ``magisk`` and ``init-ld`` payloads under ``overlay.d/sbin``. Save the
   originals in ``.backup`` and write ``.backup/.magisk`` config, matching
   Magisk's own ``boot_patch.sh``.
3. Write ``PREINITDEVICE=<partition>`` into that config. Magisk's app checks
   for the pre-init block device (``.magisk/device/preinit``) and, when it is
   missing, shows "Requires additional setup" and sends the user to the app's
   own Install button. That installer patches the boot image without the
   skip_initramfs fix, so the tablet then fails to start. The partition is
   taken from the boot image's own fstab with Magisk's own priority: metadata,
   cache, klogdump, persist, data.
4. Apply the skip_initramfs fix from the trona LineageOS 24 XDA thread: lk
   appends ``skip_initramfs`` to the kernel command line, which sends Magisk
   into the legacy system-as-root path and panics on Android 17. The amonet
   bootloaders for both trona and onyx hold the same command-line string
   (``skip_initramfs rootwait ro init=/init`` in trona-kaeru.bin and
   onyx-kaeru.bin), so both need the fix. Rename the single ``skip_initramfs``
   string inside ``magiskinit`` to ``skip_initramfz`` so it takes the modern
   two-stage-init path instead.
5. Compress the new ramdisk with xz (CRC32) and rebuild the boot image.

The Magisk binaries come from the official ``Magisk-v31.1.apk``. No binary is
bundled in the repository; the public key/sha256 check happens in the download
step in ``methods/magisk.py``.
"""

from __future__ import annotations

import hashlib
import lzma
import os
import struct
import zipfile
from dataclasses import dataclass
from typing import Dict

S_IFMT = 0o170000
S_IFREG = 0o100000
S_IFDIR = 0o040000
CPIO_MAGIC = (b"070701", b"070702")
XZ_MAGIC = b"\xfd7zXZ\x00"
MAGISK_LIBS = (
    "lib/arm64-v8a/libmagiskinit.so",
    "lib/arm64-v8a/libmagisk.so",
    "lib/arm64-v8a/libinit-ld.so",
)


@dataclass
class CpioEntry:
    """One newc cpio entry: type/mode plus data and device metadata."""

    mode: int
    uid: int
    gid: int
    rdevmajor: int
    rdevminor: int
    data: bytes


def _pad(size: int, page: int) -> int:
    return (size + page - 1) // page * page


def _compress_xz(data: bytes) -> bytes:
    """Compress with xz/CRC32. The XDA fix confirmed preset 6 works on trona;
    both LineageOS boot images use the same xz layout."""
    return lzma.compress(
        data, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32, preset=6
    )


def _split_boot_image(raw: bytes):
    """Return page size, header, kernel, compressed ramdisk and trailing bytes."""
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
    if header_version not in (1, 2) or page_size < 2048 or second_size != 0:
        raise ValueError("unsupported boot image layout")
    kernel_offset = page_size
    kernel = raw[kernel_offset:kernel_offset + kernel_size]
    ramdisk_offset = kernel_offset + _pad(kernel_size, page_size)
    ramdisk_xz = raw[ramdisk_offset:ramdisk_offset + ramdisk_size]
    if len(kernel) != kernel_size or len(ramdisk_xz) != ramdisk_size:
        raise ValueError("truncated boot image")
    if not ramdisk_xz.startswith(XZ_MAGIC):
        raise ValueError("boot ramdisk is not xz compressed")
    tail_offset = ramdisk_offset + _pad(ramdisk_size, page_size)
    tail = raw[tail_offset:]
    return page_size, raw[:page_size], kernel, ramdisk_xz, tail


def _read_cpio(raw: bytes) -> Dict[str, CpioEntry]:
    """Parse a newc cpio archive, keeping every entry's metadata and bytes."""
    entries: Dict[str, CpioEntry] = {}
    pos = 0
    while True:
        if raw[pos:pos + 6] not in CPIO_MAGIC:
            raise ValueError("ramdisk is not a newc cpio archive")
        header = raw[pos:pos + 110]
        if len(header) != 110:
            raise ValueError("truncated cpio header")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        mode = fields[1]
        size = fields[6]
        namesize = fields[11]
        name = raw[pos + 110:pos + 110 + namesize - 1].decode("utf-8")
        data_offset = (pos + 110 + namesize + 3) & ~3
        data = bytes(raw[data_offset:data_offset + size])
        pos = (data_offset + size + 3) & ~3
        if len(data) != size:
            raise ValueError("truncated cpio entry: %s" % name)
        if name == "TRAILER!!!":
            break
        entries[name] = CpioEntry(
            mode=mode,
            uid=fields[2],
            gid=fields[3],
            rdevmajor=fields[9],
            rdevminor=fields[10],
            data=data,
        )
    return entries


def _write_cpio(entries: Dict[str, CpioEntry]) -> bytes:
    """Write entries sorted by name, like Magisk's magiskboot dump."""
    out = bytearray()
    for index, name in enumerate(sorted(entries)):
        entry = entries[name]
        name_bytes = name.encode("utf-8")
        values = (
            300000 + index,
            entry.mode,
            entry.uid,
            entry.gid,
            1,
            0,
            len(entry.data),
            0,
            0,
            entry.rdevmajor,
            entry.rdevminor,
            len(name_bytes) + 1,
            0,
        )
        out += b"070701" + b"".join(b"%08x" % value for value in values)
        out += name_bytes + b"\x00"
        out += b"\x00" * ((-len(out)) % 4)
        out += entry.data
        out += b"\x00" * ((-len(out)) % 4)
    trailer = b"TRAILER!!!\x00"
    values = (
        300000 + len(entries),
        0o755,
        0,
        0,
        1,
        0,
        0,
        0,
        0,
        0,
        0,
        len(trailer),
        0,
    )
    out += b"070701" + b"".join(b"%08x" % value for value in values)
    out += trailer
    out += b"\x00" * ((-len(out)) % 4)
    return bytes(out)


def _remove_patterns(data: bytes, patterns) -> bytes:
    """Remove fstab flags exactly as Magisk's cpio patch step does.

    Magisk removes verity and force-encrypt options from top-level fstab files
    when KEEPVERITY/KEEPFORCEENCRYPT are false. On trona and onyx the fstab is
    under system/etc, so this normally changes nothing, but keep the logic for
    parity with boot_patch.sh.
    """
    out = bytearray()
    pos = 0
    while pos < len(data):
        start = pos + 1 if data[pos:pos + 1] == b"," else pos
        matched = 0
        for pattern in patterns:
            if data[start:start + len(pattern)] == pattern:
                end = start + len(pattern)
                if data[end:end + 1] == b"=":
                    while end < len(data) and data[end:end + 1] not in (
                        b" ", b"\n", b",", b"\x00"
                    ):
                        end += 1
                matched = end - pos
                break
        if matched:
            pos += matched
        else:
            out.append(data[pos])
            pos += 1
    return bytes(out)


def _patch_fstab(data: bytes) -> bytes:
    """Apply Magisk's verity/encryption removal to an fstab entry."""
    data = _remove_patterns(
        data,
        (
            b"verifyatboot",
            b"verify",
            b"avb_keys",
            b"avb",
            b"support_scfs",
            b"fsverity",
        ),
    )
    return _remove_patterns(
        data, (b"forceencrypt", b"forcefdeorfbe", b"fileencryption")
    )


# Magisk's find_preinit_device() priority, as mount points. The partition must
# be a writable ext4/f2fs mount that Magisk can keep files on across boots.
_PREINIT_TARGETS = (
    ("/metadata", "metadata"),
    ("/cache", "cache"),
    ("/klogdump", "klogdump"),
    ("/persist", "persist"),
    ("/mnt/vendor/persist", "persist"),
    ("/data", "data"),
)


def _preinit_device(original: Dict[str, CpioEntry]) -> str:
    """Pick the PREINITDEVICE partition from the ramdisk fstab files.

    Magisk writes PREINITDEVICE when it patches on the device, where it can see
    which partitions are mounted. Rebirth patches on the PC, so read the fstab
    in the boot ramdisk instead and use Magisk's own order: metadata, cache,
    klogdump, persist, data. Both trona and onyx mount /metadata ext4
    read-write with metadata encryption on /data, so the value is
    ``metadata``; that partition exists and is mounted before Magisk needs it.
    """
    found: Dict[str, str] = {}
    for name in sorted(original):
        base = name.rsplit("/", 1)[-1]
        if base != "fstab" and not base.startswith("fstab."):
            continue
        text = original[name].data.decode("utf-8", "replace")
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            source, mount_point, fs_type, flags = parts[:4]
            if fs_type not in ("ext4", "f2fs"):
                continue
            if "ro" in flags.split(","):
                continue
            for target, part in _PREINIT_TARGETS:
                if mount_point == target and part not in found:
                    found[part] = os.path.basename(source.rstrip("/"))
    for _target, part in _PREINIT_TARGETS:
        if part in found and found[part] and not found[part].startswith("dm-"):
            return found[part]
    return ""


def _read_magisk_libs(apk_path: str):
    """Read arm64 Magisk payload binaries from the official APK."""
    try:
        with zipfile.ZipFile(apk_path) as archive:
            missing = [name for name in MAGISK_LIBS if name not in archive.namelist()]
            if missing:
                raise ValueError(
                    "Magisk APK is missing %s" % ", ".join(missing)
                )
            return tuple(archive.read(name) for name in MAGISK_LIBS)
    except zipfile.BadZipFile as error:
        raise ValueError("Magisk APK is not a valid ZIP: %s" % error) from error


def _backup_original(
    original: Dict[str, CpioEntry], modified: Dict[str, CpioEntry]
) -> Dict[str, CpioEntry]:
    """Build Magisk's .backup entries and .backup/.rmlist list.

    Magisk stores any original file that changed or disappeared (compressed
    with xz when it is a regular file) and records new paths in .rmlist, so
    Magisk can restore the stock ramdisk when uninstalled.
    """
    backups: Dict[str, CpioEntry] = {}
    rmlist = bytearray()
    for name in sorted(original):
        if name.startswith(".backup"):
            continue
        old = original[name]
        new = modified.get(name)
        if new is not None and new.data == old.data:
            continue
        backup_name = ".backup/" + name
        backup_data = old.data
        if old.mode & S_IFMT == S_IFREG:
            backup_data = _compress_xz(old.data)
            backup_name += ".xz"
        backups[backup_name] = CpioEntry(
            mode=old.mode,
            uid=old.uid,
            gid=old.gid,
            rdevmajor=old.rdevmajor,
            rdevminor=old.rdevminor,
            data=backup_data,
        )
    for name in sorted(modified):
        if name not in original:
            rmlist += name.encode("utf-8") + b"\x00"
    if rmlist:
        backups[".backup/.rmlist"] = CpioEntry(
            mode=S_IFREG, uid=0, gid=0, rdevmajor=0, rdevminor=0, data=bytes(rmlist)
        )
    return backups


def patch_boot_image(boot_image: bytes, magisk_apk: str) -> bytes:
    """Return a Magisk-rooted copy of a trona or onyx LineageOS boot image.

    ``boot_image`` is the stock boot.img from the LineageOS ZIP. The result
    includes the one-byte-safe skip_initramfs -> skip_initramfz fix inside
    magiskinit. Raise ValueError for an unexpected image or APK layout instead
    of producing a boot image that cannot start.
    """
    page_size, header, kernel, ramdisk_xz, tail = _split_boot_image(boot_image)
    try:
        ramdisk = lzma.decompress(ramdisk_xz)
    except lzma.LZMAError as error:
        raise ValueError("cannot decompress boot ramdisk: %s" % error) from error
    original = _read_cpio(ramdisk)
    for marker in (".backup/.magisk", "init.magisk.rc", "overlay/init.magisk.rc"):
        if marker in original:
            raise ValueError("boot image is already patched with Magisk")

    magiskinit, magisk, init_ld = _read_magisk_libs(magisk_apk)
    # Both amonet bootloaders (trona-kaeru.bin and onyx-kaeru.bin) add
    # skip_initramfs to the kernel command line at normal boot. Magisk would
    # otherwise take the legacy SAR path and fail on Android 17's dynamic
    # partitions. The XDA fix replaces this one string inside magiskinit.
    if magiskinit.count(b"skip_initramfs") != 1:
        raise ValueError(
            "unexpected Magisk magiskinit layout: expected one skip_initramfs"
        )
    magiskinit = magiskinit.replace(b"skip_initramfs", b"skip_initramfz", 1)

    modified: Dict[str, CpioEntry] = {}
    for name, entry in original.items():
        mode = entry.mode
        data = entry.data
        if (
            mode & S_IFMT == S_IFREG
            and not name.startswith((".backup", "twrp", "recovery"))
            and name.startswith("fstab")
        ):
            data = _patch_fstab(data)
        if name == "verity_key":
            continue
        modified[name] = CpioEntry(
            mode=mode,
            uid=entry.uid,
            gid=entry.gid,
            rdevmajor=entry.rdevmajor,
            rdevminor=entry.rdevminor,
            data=data,
        )

    modified["init"] = CpioEntry(
        mode=S_IFREG | 0o750,
        uid=0,
        gid=0,
        rdevmajor=0,
        rdevminor=0,
        data=magiskinit,
    )
    modified["overlay.d"] = CpioEntry(
        mode=S_IFDIR | 0o750, uid=0, gid=0, rdevmajor=0, rdevminor=0, data=b""
    )
    modified["overlay.d/sbin"] = CpioEntry(
        mode=S_IFDIR | 0o750, uid=0, gid=0, rdevmajor=0, rdevminor=0, data=b""
    )
    modified["overlay.d/sbin/magisk.xz"] = CpioEntry(
        mode=S_IFREG | 0o644,
        uid=0,
        gid=0,
        rdevmajor=0,
        rdevminor=0,
        data=_compress_xz(magisk),
    )
    modified["overlay.d/sbin/init-ld.xz"] = CpioEntry(
        mode=S_IFREG | 0o644,
        uid=0,
        gid=0,
        rdevmajor=0,
        rdevminor=0,
        data=_compress_xz(init_ld),
    )

    config = (
        "KEEPVERITY=false\n"
        "KEEPFORCEENCRYPT=false\n"
        "RECOVERYMODE=false\n"
        "VENDORBOOT=false\n"
    )
    preinit = _preinit_device(original)
    if preinit:
        config += "PREINITDEVICE=%s\n" % preinit
    config += "SHA1=%s\n" % hashlib.sha1(boot_image).hexdigest()
    config = config.encode("ascii")

    backups = _backup_original(original, modified)
    modified[".backup"] = CpioEntry(
        mode=S_IFDIR, uid=0, gid=0, rdevmajor=0, rdevminor=0, data=b""
    )
    modified.update(backups)
    modified[".backup/.magisk"] = CpioEntry(
        mode=S_IFREG, uid=0, gid=0, rdevmajor=0, rdevminor=0, data=config
    )

    new_ramdisk_xz = _compress_xz(_write_cpio(modified))
    new_header = bytearray(header)
    struct.pack_into("<I", new_header, 16, len(new_ramdisk_xz))
    image = (
        bytes(new_header)
        + kernel
        + b"\x00" * (_pad(len(kernel), page_size) - len(kernel))
        + new_ramdisk_xz
        + b"\x00" * (_pad(len(new_ramdisk_xz), page_size) - len(new_ramdisk_xz))
        + tail
    )
    return image
