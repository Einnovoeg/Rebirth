"""Find the Echo on this computer.

Three independent sources are merged:

  * adb      - a booted or recovery-mode device that answers Android tooling
  * fastboot - a device sitting in its bootloader
  * USB      - raw enumeration, which is the only thing that sees a MediaTek
               bootrom (0e8d:0003) or preloader. Neither has an adb interface.

Windows has no lsusb, so this asks PowerShell's PnP inventory. Linux reads
/sys/bus/usb and macOS asks system_profiler.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .catalog import Device, device_for_product, fire_device, normalise
from .state import serial_token

AMAZON_VID = "1949"
MTK_VID = "0e8d"
FASTBOOT_VIDS = ("0bb4", "18d1")

KNOWN_IDS: Dict[Tuple[str, str], Tuple[str, str]] = {
    ("0e8d", "0003"): ("bootrom", "MediaTek BROM - USB download mode"),
    ("0e8d", "2000"): ("preloader", "MediaTek preloader"),
    ("0e8d", "2001"): ("preloader", "MediaTek preloader"),
    ("0e8d", "201c"): ("preloader", "MediaTek preloader"),
    ("0bb4", "0c01"): ("fastboot", "Amazon / MediaTek fastboot"),
    ("18d1", "4ee2"): ("fastboot", "Android fastboot"),
    ("18d1", "d001"): ("fastboot", "Android fastboot"),
    ("1949", "05e0"): ("fastboot", "Amazon unlocked fastboot (kaeru)"),
    ("1949", "0580"): ("fastboot", "Amazon unlocked fastboot (kaeru)"),
    ("1949", "0007"): ("adb", "Amazon ADB interface"),
    ("1949", "0006"): ("mtp", "Amazon MTP storage (Kindle / Fire tablet)"),
    ("1949", "0004"): ("mtp", "Amazon MTP storage (Kindle / Fire tablet)"),
    ("1949", "2007"): ("serial", "Amazon serial"),
}


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def run(cmd: List[str], timeout: int = 8) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=_flags(),
        )
        return (
            proc.returncode,
            proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"),
        )
    except (OSError, subprocess.SubprocessError):
        return 127, "", ""


# --------------------------------------------------------------------------- tools

def find_tool(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    candidates: List[str] = []
    exe = name + ".exe" if os.name == "nt" else name
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        program = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates += [
            os.path.join(local, "Android", "Sdk", "platform-tools", exe),
            os.path.join(program, "Android", "platform-tools", exe),
            r"C:\platform-tools\%s" % exe,
            r"C:\ProgramData\chocolatey\lib\adb\tools\platform-tools\%s" % exe,
            r"C:\ProgramData\chocolatey\bin\%s" % exe,
        ]
    else:
        candidates += [
            os.path.expanduser("~/.local/bin/" + name),
            os.path.expanduser("~/.cargo/bin/" + name),
            "/usr/local/bin/" + name,
            "/opt/homebrew/bin/" + name,
            os.path.expanduser("~/Library/Android/sdk/platform-tools/" + name),
        ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def tool_version(name: str) -> str:
    path = find_tool(name)
    if not path:
        return ""
    code, out, err = run([path, "--version"])
    text = (out or err).strip().splitlines()
    return text[0].strip() if text else ""


# --------------------------------------------------------------------------- model

@dataclass
class Detected:
    kind: str
    serial: str = ""
    state: str = ""
    codename: str = ""
    product: str = ""
    model: str = ""
    build: str = ""
    fire_os: str = ""
    vid_pid: str = ""
    name: str = ""
    device: Optional[Device] = None
    detail: str = ""
    source: str = ""
    # Human-readable boot mode, for example "Fire OS (normal boot)" or
    # "Fastboot / bootloader". The GUI and CLI show it so the user can see
    # which step the device is already past.
    mode: str = ""
    recovery_name: str = ""
    # Fastboot subtype from the bootloader itself: "hacked" when the amonet
    # kaeru bootloader answers, "stock" when the bootloader has no kaeru.
    # Empty when no fastboot probe ran or the mode is not fastboot.
    fastboot_kind: str = ""
    # True when adb reached the device over a network (TCP/IP or mDNS).
    # The connected-device UI lists only devices attached by USB.
    wireless: bool = False

    @property
    def supported(self) -> bool:
        return self.device is not None

    def label(self) -> str:
        if self.device is not None:
            return self.device.name
        if self.name:
            return self.name
        # An unsupported Android device still has a product model in its adb
        # properties (for example "moto_g___2025"). Show that instead of a
        # vague "Unknown USB device" so the card tells the user what is attached.
        if self.model:
            model = " ".join(self.model.replace("_", " ").split())
            if model:
                return model
        return "Unknown USB device"


def mode_label(kind: str, state: str = "", item: Optional[Detected] = None) -> str:
    """A short name for the boot mode the device is in right now."""
    if kind == "adb":
        if state == "recovery":
            return (
                "TWRP recovery (adb)"
                if getattr(item, "recovery_name", "") == "twrp"
                else "Stock recovery (adb)"
            )
        if state == "sideload":
            return "ADB sideload (recovery)"
        if state == "unauthorized":
            return "ADB unauthorized (accept the USB debugging prompt)"
        if state == "offline":
            return "ADB offline (replug the cable)"
        if state == "device":
            return "Fire OS / Android (normal boot)"
        return "ADB (%s)" % (state or "unknown")
    if kind == "fastboot" and getattr(item, "fastboot_kind", "") == "hacked":
        return "Hacked fastboot (kaeru)"
    return {
        "fastboot": "Stock fastboot / bootloader",
        "bootrom": "MediaTek BootROM (download mode)",
        "preloader": "MediaTek preloader",
        "mtp": "MTP storage (Kindle / Fire tablet)",
        "serial": "Serial / storage",
        "driver-error": "USB driver error (Windows cannot start it)",
        "usb": "USB device (unknown mode)",
    }.get(kind, kind.title() or "Unknown")


def _id_mode(vid: str, pid: str) -> Tuple[str, str]:
    known = KNOWN_IDS.get((vid.lower(), pid.lower()))
    if known:
        return known
    if vid == AMAZON_VID:
        return ("adb", "Amazon device")
    if vid == MTK_VID:
        return ("preloader", "MediaTek device")
    if vid in FASTBOOT_VIDS:
        return ("fastboot", "Android device")
    return ("usb", "USB device")


def is_wireless_serial(serial: str) -> bool:
    """True when an adb serial names a network endpoint, not a USB device.

    Wireless debugging uses either an IP/hostname with a port (for example
    ``192.168.1.20:5555``) or an mDNS service name (for example
    ``adb-R5CT...-abc._adb-tls-connect._tcp``). Neither is a cable-connected
    device, so both must stay out of the USB device lists.
    """
    text = (serial or "").strip().lower()
    if not text:
        return False
    if "_adb-tls-" in text or "._adb._tcp" in text:
        return True
    if text.startswith("adb-") and "._adb" in text:
        return True
    if re.match(r"^(?:\[[0-9a-f:]+\]|(?:\d{1,3}\.){3}\d{1,3}):\d+$", text):
        return True
    # A hostname with a port is a TCP endpoint too. USB serials do not have a
    # colon; the synthetic "usb:" prefix in adb -l is handled before this call.
    return ":" in text and not text.startswith("usb:")


def device_for_usb_name(name: str) -> Optional[Device]:
    """Map a USB product string to a device, without guessing from a family word.

    USB descriptors can be as vague as "Echo" or "Android". `catalog.resolve`
    matches substrings, so "Echo" would become the first Echo alias in the
    catalogue (Echo Show 5). A USB string only names a device here when it
    matches an alias, a device name or a model exactly.
    """
    key = normalise(name or "")
    if not key:
        return None
    from .catalog import ALIASES, DEVICES

    if key in ALIASES:
        return DEVICES[ALIASES[key]]
    if key in DEVICES:
        return DEVICES[key]
    for device in DEVICES.values():
        if key in (normalise(device.name), normalise(device.model)):
            return device
    return None


def is_amazon_detected(item: "Detected") -> bool:
    """True only for an Amazon device, or a low-level Echo USB mode.

    adb can see any Android phone on the machine or network, and fastboot can
    see non-Amazon phones as well. Those entries have no catalogue device and
    no Amazon/MediaTek identity, so they are not relevant to Rebirth.
    """
    if item.device is not None:
        return True
    vid = (item.vid_pid or "").split(":", 1)[0].lower()
    if vid == AMAZON_VID:
        return True
    # MediaTek BootROM/preloader cannot report a model. They are physical USB
    # modes used by the Echo Dot unlock, so keep them as possible Echo modes.
    if item.kind in ("bootrom", "preloader"):
        return True
    # 0bb4:0c01 is the known Amazon/MediaTek fastboot descriptor.
    if item.kind == "fastboot" and (item.vid_pid or "").lower() == "0bb4:0c01":
        return True
    return False


# --------------------------------------------------------------------------- adb

def _adb_path() -> Optional[str]:
    return find_tool("adb")


def adb_devices() -> List[Detected]:
    adb = _adb_path()
    if not adb:
        return []
    code, out, err = run([adb, "devices", "-l"], timeout=10)
    if code != 0 and not out:
        return []
    results: List[Detected] = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        extra: Dict[str, str] = {}
        for token in parts[2:]:
            if ":" in token:
                key, value = token.split(":", 1)
                extra[key] = value
        # adb -l prints a "usb:<port>" token for a cable connection. Wireless
        # TCP/IP and mDNS entries omit it; some newer wireless serials are mDNS
        # names without a colon, so check both the serial and the usb token.
        wireless = "usb" not in extra and is_wireless_serial(serial)
        detected = Detected(
            kind="adb",
            serial=serial,
            state=state,
            codename=extra.get("device", ""),
            product=extra.get("product", ""),
            model=extra.get("model", ""),
            source="adb",
            wireless=wireless,
        )
        props: Dict[str, str] = {}
        if not wireless and state in ("device", "recovery"):
            props = _getprops(adb, serial)
            if state == "recovery" and ("twrp" in (props.get("ro.product.device", "") + props.get("ro.build.version.name", "")).lower() or props.get("ro.twrp.version")):
                detected.recovery_name = "twrp"
            elif state == "recovery":
                detected.recovery_name = "stock"
            detected.codename = props.get("ro.product.device", detected.codename)
            detected.product = props.get("ro.product.name", detected.product)
            detected.model = props.get("ro.product.model", detected.model)
            detected.build = props.get("ro.build.version.number", "")
            detected.fire_os = props.get("ro.build.version.name", "")
        if detected.mode == "":
            detected.mode = mode_label(detected.kind, state, detected)
        detected.device = device_for_product(detected.codename)
        if detected.device is None and props and state in ("device", "recovery"):
            detected.device = fire_device(
                props.get("ro.product.manufacturer", ""),
                props.get("ro.build.characteristics", ""),
                props.get("ro.product.model", ""),
            )
        detected.mode = mode_label(detected.kind, state, detected)
        results.append(detected)
    return results


def _getprops(adb: str, serial: str) -> Dict[str, str]:
    code, out, _ = run([adb, "-s", serial, "shell", "getprop"], timeout=10)
    props: Dict[str, str] = {}
    if code != 0:
        return props
    for line in out.splitlines():
        match = re.match(r"\[([^\]]+)\]:\s*\[([^\]]*)\]", line.strip())
        if match:
            props[match.group(1)] = match.group(2)
    return props


# --------------------------------------------------------------------------- fastboot

def fastboot_devices() -> List[Detected]:
    fastboot = find_tool("fastboot")
    if not fastboot:
        return []
    code, out, err = run([fastboot, "devices"], timeout=10)
    results: List[Detected] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "fastboot":
            results.append(
                Detected(
                    kind="fastboot",
                    serial=parts[0],
                    state="fastboot",
                    mode=mode_label("fastboot", "fastboot"),
                    source="fastboot",
                )
            )
    return results


def getvar_value(text: str, name: str) -> str:
    """Return one `fastboot getvar` value from stdout/stderr, or "".

    Parse one line at a time and require the value to sit on the same line as
    the variable name. Stock bootloaders can answer with an empty
    `kaeru-version:` line; a multi-line regular expression would then capture
    the next line (for example `Finished. Total time: ...`) and wrongly report
    each stock fastboot as hacked fastboot.
    """
    wanted = (name or "").strip().lower()
    if not wanted:
        return ""
    for raw in (text or "").splitlines():
        match = re.match(
            r"^(?:\(bootloader\)\s*)?([A-Za-z0-9_.-]+):\s*(.*?)\s*$", raw.strip()
        )
        if not match or match.group(1).lower() != wanted:
            continue
        value = match.group(2).strip()
        if not value:
            return ""
        first = value.split()[0]
        if first.lower() in {
            "failed",
            "finished",
            "finished.",
            "okay",
            "0",
            "none",
            "null",
            "unknown",
        }:
            return ""
        return first
    return ""


def fastboot_product(serial: str) -> str:
    fastboot = find_tool("fastboot")
    if not fastboot:
        return ""
    code, out, err = run([fastboot, "-s", serial, "getvar", "product"], timeout=10)
    return getvar_value((out or "") + "\n" + (err or ""), "product")


# Bootloader interfaces that only exist after the amonet/kaeru unlock. Seeing
# one of these proves the device is in hacked fastboot even if the getvar probe
# is slow or the bootloader does not answer it.
HACKED_FASTBOOT_IDS = {"1949:05E0", "1949:0580"}


def fastboot_kaeru(serial: str) -> str:
    """Kaeru build string when this fastboot device runs the unlocked bootloader.

    Stock bootloaders answer the kaeru-version getvar with an empty line or an
    error. A non-empty value proves amonet's patched LK is running, which means
    the unlock already happened. The read is short and read-only.
    """
    fastboot = find_tool("fastboot")
    if not fastboot or not serial:
        return ""
    code, out, err = run(
        [fastboot, "-s", serial, "getvar", "kaeru-version"], timeout=6
    )
    return getvar_value((out or "") + "\n" + (err or ""), "kaeru-version")


def fastboot_kind_for(item: "Detected", kaeru: str = "") -> str:
    """Classify one fastboot entry as hacked (kaeru) or stock.

    A kaeru version or an unlocked-only USB interface is hacked fastboot.
    A real fastboot answer without kaeru is stock fastboot, unless the model has
    no stock fastboot at all (Fire tablets and Fire TV after the unlock), where
    any fastboot entry is the hacked bootloader.
    """
    if kaeru or (item.vid_pid or "").upper() in HACKED_FASTBOOT_IDS:
        return "hacked"
    if item.device is None and item.source != "fastboot":
        return ""
    codename = item.device.codename if item.device is not None else ""
    if codename in (
        "trona", "onyx", "raspite", "quartz", "maverick", "sunstone",
        "tungsten", "kara", "karat", "sheldon", "mantis", "tank", "ford",
        "austin", "mustang", "ariel", "aston", "memphis", "thebes", "giza",
        "douglas", "suez", "karnak", "athena", "cupcake", "brownie",
        "cannoli", "laser", "bueller", "sloane", "needle", "stark", "raven",
        "gazelle", "thor", "apollo",
    ):
        return "hacked"
    return "stock"


# --------------------------------------------------------------------------- USB

def _usb_windows() -> List[Detected]:
    script = (
        "$ids='VID_1949|VID_0E8D|VID_0BB4|VID_18D1';"
        "Get-PnpDevice -PresentOnly |"
        " Where-Object { $_.InstanceId -match $ids } |"
        " Select-Object Status,Class,FriendlyName,InstanceId,Manufacturer |"
        " ConvertTo-Json -Compress"
    )
    code, out, _ = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], timeout=25)
    if not out.strip():
        return []
    try:
        payload = json.loads(out)
    except ValueError:
        return []
    if isinstance(payload, dict):
        payload = [payload]
    results: List[Detected] = []
    for item in payload:
        instance = str(item.get("InstanceId", ""))
        match = re.search(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", instance)
        if not match:
            continue
        vid, pid = match.group(1).upper(), match.group(2).upper()
        mode, description = _id_mode(vid, pid)
        status = str(item.get("Status") or "")
        friendly = str(item.get("FriendlyName") or "")
        if friendly.strip().lower() == "android":
            friendly = ""
        # A device Windows cannot start is not a usable fastboot/adb target. Report
        # it as a driver problem instead of pretending a device is in fastboot.
        if status and status.upper() != "OK":
            mode = "driver-error"
            description = "%s (Windows status: %s)" % (description, status)
        results.append(
            Detected(
                kind=mode,
                vid_pid="%s:%s" % (vid, pid),
                name=friendly or description,
                serial=_windows_serial(instance),
                detail=status,
                mode=mode_label(mode),
                source="pnputil",
            )
        )
    return results


def _windows_serial(instance: str) -> str:
    """A PnP parent instance ends in a serial; hub paths contain '&'."""
    if "\\" not in instance:
        return ""
    suffix = instance.rsplit("\\", 1)[-1].strip()
    if not suffix or "&" in suffix:
        return ""
    if suffix.upper().startswith(("VID_", "PID_")):
        return ""
    return suffix


def _usb_linux() -> List[Detected]:
    results: List[Detected] = []
    base = "/sys/bus/usb/devices"
    try:
        entries = os.listdir(base)
    except OSError:
        return results
    for entry in entries:
        directory = os.path.join(base, entry)
        try:
            with open(os.path.join(directory, "idVendor")) as handle:
                vid = handle.read().strip()
            with open(os.path.join(directory, "idProduct")) as handle:
                pid = handle.read().strip()
        except OSError:
            continue
        if vid not in (AMAZON_VID, MTK_VID) and vid not in FASTBOOT_VIDS:
            continue
        name = ""
        for attribute in ("product", "manufacturer"):
            try:
                with open(os.path.join(directory, attribute)) as handle:
                    value = handle.read().strip()
                if value and not value.startswith("0x"):
                    name = value if not name else name + " " + value
            except OSError:
                pass
        serial = ""
        try:
            with open(os.path.join(directory, "serial"), "r", encoding="utf-8") as handle:
                serial = handle.read().strip()
        except OSError:
            pass
        mode, description = _id_mode(vid, pid)
        results.append(
            Detected(
                kind=mode,
                vid_pid="%s:%s" % (vid, pid),
                name=name or description,
                serial=serial,
                mode=mode_label(mode),
                source="sysfs",
            )
        )
    return results


def _mac_usb_nodes(payload) -> List[dict]:
    """Collect USB device dictionaries from a system_profiler JSON tree.

    macOS 27 only reports host USB devices under SPUSBHostDataType, with
    USBDeviceKey* field names. Older releases use SPUSBDataType and the
    short vendor_id/product_id/serial_num keys. Both nest children in
    `_items`.
    """
    nodes: List[dict] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            has_vendor = "USBDeviceKeyVendorID" in node or "vendor_id" in node
            has_product = "USBDeviceKeyProductID" in node or "product_id" in node
            if has_vendor and has_product:
                nodes.append(node)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return nodes


def _usb_macos() -> List[Detected]:
    nodes: List[dict] = []
    for data_type in ("SPUSBHostDataType", "SPUSBDataType"):
        code, out, _ = run(["system_profiler", data_type, "-json"], timeout=25)
        if not out.strip():
            continue
        try:
            payload = json.loads(out)
        except ValueError:
            continue
        nodes = _mac_usb_nodes(payload)
        if nodes:
            break

    results: List[Detected] = []
    for node in nodes:
        vendor = str(node.get("USBDeviceKeyVendorID") or node.get("vendor_id") or "")
        product = str(node.get("USBDeviceKeyProductID") or node.get("product_id") or "")
        match_v = re.search(r"0x([0-9a-fA-F]{4})", vendor)
        match_p = re.search(r"0x([0-9a-fA-F]{4})", product)
        if not (match_v and match_p):
            continue
        vid, pid = match_v.group(1).lower(), match_p.group(1).lower()
        if vid not in (AMAZON_VID, MTK_VID) and vid not in FASTBOOT_VIDS:
            continue
        mode, description = _id_mode(vid, pid)
        serial = node.get("USBDeviceKeySerialNumber") or node.get("serial_num") or ""
        results.append(
            Detected(
                kind=mode,
                vid_pid="%s:%s" % (vid.upper(), pid.upper()),
                name=str(node.get("_name") or description),
                serial=str(serial),
                mode=mode_label(mode),
                source="system_profiler",
            )
        )
    return results


def usb_devices() -> List[Detected]:
    try:
        if os.name == "nt":
            return _usb_windows()
        if sys.platform == "darwin":
            return _usb_macos()
        return _usb_linux()
    except Exception:
        return []


# --------------------------------------------------------------------------- merge

def detect() -> List[Detected]:
    found: List[Detected] = []
    found.extend(adb_devices())
    fastboot_found = fastboot_devices()
    fastboot_serials = {item.serial for item in fastboot_found if item.serial}
    found.extend(fastboot_found)

    # Attach USB-only modes (bootrom, preloader) that adb/fastboot cannot see.
    usb = usb_devices()
    for item in usb:
        if item.kind in ("bootrom", "preloader", "serial", "driver-error", "usb", "mtp"):
            found.append(item)
        elif item.kind == "fastboot" and not any(d.kind == "fastboot" for d in found):
            found.append(item)
        elif item.kind == "adb" and not any(d.kind == "adb" for d in found):
            found.append(item)

    # De-duplicate on (kind, vid_pid, serial).
    unique: List[Detected] = []
    seen = set()
    for item in found:
        key = (item.kind, item.vid_pid, item.serial)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)

    # The same physical device can appear twice: an Echo Dot in TWRP sideload
    # answers adb and also exposes a USB interface (18d1:4ee2) whose serial is
    # the Dot's. That USB entry is the same device, not a second one in
    # fastboot, so drop it when its serial already answered adb or fastboot.
    claimed = {
        item.serial.upper()
        for item in found
        if item.serial and item.source in ("adb", "fastboot")
    }
    found = [
        item
        for item in found
        if not (
            item.kind == "fastboot"
            and item.source != "fastboot"
            and item.serial
            and item.serial.upper() in claimed
        )
    ]

    # Fill in a codename for a fastboot device. Ask fastboot for the product
    # only when fastboot itself listed that serial; a USB-only fastboot entry
    # (for example postmarketOS on the Echo Dot 2) would otherwise block until
    # fastboot's timeout. Those entries can still name the model in their USB
    # product string, so match that against the catalogue.
    for item in unique:
        if item.kind == "fastboot":
            kaeru = ""
            if not item.device:
                product = ""
                if item.serial and item.serial in fastboot_serials:
                    product = fastboot_product(item.serial)
                item.product = product or item.product
                item.device = device_for_product(product)
                if item.device is None and item.name:
                    item.device = device_for_usb_name(item.name)
                if item.device:
                    item.codename = item.device.codename
            # Only ask the bootloader itself for the kaeru marker when the
            # fastboot tool listed this serial. A USB-only entry (for example a
            # Dot running postmarketOS U-Boot) must not block the scan.
            if item.serial and item.serial in fastboot_serials:
                kaeru = fastboot_kaeru(item.serial)
            item.fastboot_kind = fastboot_kind_for(item, kaeru)
            item.mode = mode_label(item.kind, item.state, item)
        elif item.kind in ("bootrom", "preloader") and not item.device and item.name:
            item.device = device_for_usb_name(item.name)
            if item.device:
                item.codename = item.device.codename

    # Keep only USB-attached Amazon devices. adb also sees phones on Wi-Fi and
    # other Android hardware; Rebirth must not present them as connected USB
    # targets. Resolve fastboot products first so a supported Echo can pass.
    unique = [
        item
        for item in unique
        if not getattr(item, "wireless", False)
        and not is_wireless_serial(item.serial)
        and is_amazon_detected(item)
    ]

    order = {"adb": 0, "fastboot": 1, "bootrom": 2, "preloader": 3, "mtp": 4, "serial": 5, "usb": 6}
    unique.sort(key=lambda d: order.get(d.kind, 9))
    return unique


def serials_for(codename: str, found: Optional[List[Detected]] = None) -> List[str]:
    """Return distinct physical USB serials reported by the matching device(s).

    The strings are raw; callers canonicalise them with `state.clean_serial`.
    Keeping raw values lets a placeholder serial be told apart from a real one,
    while two unidentifiable devices remain ambiguous instead of sharing a key.
    Network adb entries are excluded here because a network address is not a
    stable physical identity. Use `targets_for` to see every USB device that
    can be targeted.
    """
    items = found if found is not None else detect()
    serials: List[str] = []
    seen = set()
    for item in items:
        if item.device is None or item.device.codename != codename:
            continue
        # USB descriptors are useful diagnostics, but only adb and fastboot
        # report the serial the device itself uses. A bootrom or preloader
        # serial that cannot be confirmed leaves the journal unpublished.
        if item.kind not in ("adb", "fastboot"):
            continue
        if getattr(item, "wireless", False):
            continue
        text = (item.serial or "").strip()
        if not text or is_wireless_serial(text) or ":" in text:
            continue
        key = text.upper()
        if key in seen:
            continue
        seen.add(key)
        serials.append(text)
    return serials


def targets_for(codename: str, found: Optional[List[Detected]] = None) -> List[Detected]:
    """Return every matching USB adb/fastboot device that can be targeted.

    Unlike `serials_for`, this keeps generic serials (for example
    `postmarketOS`), because a command can still use `-s <serial>` to target
    them. Wireless adb entries are excluded.
    """
    items = found if found is not None else detect()
    targets: List[Detected] = []
    seen = set()
    for item in items:
        if item.device is None or item.device.codename != codename:
            continue
        if item.kind not in ("adb", "fastboot"):
            continue
        # Only USB-attached targets are supported in the connected-device list.
        if getattr(item, "wireless", False) or is_wireless_serial(item.serial):
            continue
        token = serial_token(item.serial)
        if not token:
            continue
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        targets.append(item)
    targets.sort(
        key=lambda item: (
            0 if item.kind == "adb" else 1,
            serial_token(item.serial).lower(),
        )
    )
    return targets


def tool_targets(codename: str) -> List[Detected]:
    """A fresh USB-only target list using only adb and fastboot.

    The desktop app calls this right before starting and before writing, so the
    exact device picked in the drop-down is still present and is the only one
    that receives pinned commands. Wireless adb endpoints are excluded.
    """
    found = adb_devices() + fastboot_devices()
    _resolve_fastboot_products(found)
    return targets_for(codename, found)


def _resolve_fastboot_products(found: List[Detected]) -> None:
    """Fill in the codename of every fastboot device from `getvar product`.

    fastboot reports only a serial in `fastboot devices`; the product string is
    what tells a trona tablet apart from another fastboot device.
    """
    for item in found:
        if item.kind == "fastboot" and item.serial and not item.device:
            product = fastboot_product(item.serial)
            item.product = product or item.product
            item.device = device_for_product(product)
            if item.device:
                item.codename = item.device.codename


def tool_serials(codename: str) -> List[str]:
    """A fresh physical serial check using only adb and fastboot.

    This is deliberately separate from the full USB scan: it is cheap enough to
    run again right before a step writes, and it cannot mistake a raw USB
    descriptor for a device serial. Wireless adb entries are excluded here too.
    """
    found = adb_devices() + fastboot_devices()
    _resolve_fastboot_products(found)
    return serials_for(codename, found)


def fastboot_serials(codename: str) -> List[str]:
    """Serials of matching devices that are in fastboot right now.

    The desktop app uses this to notice that a trona tablet is already sitting
    in its hacked bootloader, so the adb-only unlock steps do not have to be
    repeated after the app is started again.
    """
    found = fastboot_devices()
    _resolve_fastboot_products(found)
    return serials_for(codename, found)


def summarise(item: Detected) -> str:
    bits = [item.kind.upper()]
    if item.vid_pid:
        bits.append(item.vid_pid)
    if item.serial:
        bits.append("serial " + item.serial)
    if item.state:
        bits.append(item.state)
    if item.device:
        bits.append(item.device.codename)
    if item.mode:
        bits.append(item.mode)
    return "  ".join(bits)
