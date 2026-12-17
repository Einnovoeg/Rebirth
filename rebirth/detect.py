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

from .catalog import Device, device_for_product, fire_device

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
    ("1949", "0007"): ("adb", "Amazon ADB interface"),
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

    @property
    def supported(self) -> bool:
        return self.device is not None

    def label(self) -> str:
        if self.device is not None:
            return self.device.name
        if self.name:
            return self.name
        return "Unknown USB device"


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
        detected = Detected(
            kind="adb",
            serial=serial,
            state=state,
            codename=extra.get("device", ""),
            product=extra.get("product", ""),
            model=extra.get("model", ""),
            source="adb",
        )
        if state in ("device", "recovery"):
            props = _getprops(adb, serial)
            detected.codename = props.get("ro.product.device", detected.codename)
            detected.product = props.get("ro.product.name", detected.product)
            detected.model = props.get("ro.product.model", detected.model)
            detected.build = props.get("ro.build.version.number", "")
            detected.fire_os = props.get("ro.build.version.name", "")
        detected.device = device_for_product(detected.codename)
        if detected.device is None and state in ("device", "recovery"):
            props = _getprops(adb, serial)
            detected.device = fire_device(
                props.get("ro.product.manufacturer", ""),
                props.get("ro.build.characteristics", ""),
                props.get("ro.product.model", ""),
            )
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
                Detected(kind="fastboot", serial=parts[0], state="fastboot", source="fastboot")
            )
    return results


def fastboot_product(serial: str) -> str:
    fastboot = find_tool("fastboot")
    if not fastboot:
        return ""
    code, out, err = run([fastboot, "-s", serial, "getvar", "product"], timeout=10)
    text = out + err
    match = re.search(r"product:\s*(\S+)", text)
    return match.group(1) if match else ""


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
                source="sysfs",
            )
        )
    return results


def _usb_macos() -> List[Detected]:
    code, out, _ = run(["system_profiler", "SPUSBDataType", "-json"], timeout=25)
    if not out.strip():
        return []
    try:
        payload = json.loads(out)
    except ValueError:
        return []

    results: List[Detected] = []

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("_items",) or isinstance(value, (dict, list)):
                    walk(value)
            vendor = str(node.get("vendor_id", ""))
            product = str(node.get("product_id", ""))
            match_v = re.search(r"0x([0-9a-fA-F]{4})", vendor)
            match_p = re.search(r"0x([0-9a-fA-F]{4})", product)
            if match_v and match_p:
                vid, pid = match_v.group(1).lower(), match_p.group(1).lower()
                if vid in (AMAZON_VID, MTK_VID) or vid in FASTBOOT_VIDS:
                    mode, description = _id_mode(vid, pid)
                    results.append(
                        Detected(
                            kind=mode,
                            vid_pid="%s:%s" % (vid.upper(), pid.upper()),
                            name=str(node.get("_name") or description),
                            serial=str(node.get("serial_num") or ""),
                            source="system_profiler",
                        )
                    )
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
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
    found.extend(fastboot_devices())

    # Attach USB-only modes (bootrom, preloader) that adb/fastboot cannot see.
    usb = usb_devices()
    for item in usb:
        if item.kind in ("bootrom", "preloader", "serial", "driver-error", "usb"):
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

    # Fill in a codename for a fastboot device from its product string.
    for item in unique:
        if item.kind == "fastboot" and item.serial and not item.device:
            product = fastboot_product(item.serial)
            item.product = product or item.product
            item.device = device_for_product(product)
            if item.device:
                item.codename = item.device.codename

    order = {"adb": 0, "fastboot": 1, "bootrom": 2, "preloader": 3, "serial": 4, "usb": 5}
    unique.sort(key=lambda d: order.get(d.kind, 9))
    return unique


def serials_for(codename: str, found: Optional[List[Detected]] = None) -> List[str]:
    """Return distinct serials reported by the matching device(s).

    The strings are raw; callers canonicalise them with `state.clean_serial`.
    Keeping raw values lets a placeholder serial be told apart from a real one,
    while two unidentifiable devices remain ambiguous instead of sharing a key.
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
        text = (item.serial or "").strip()
        if not text or ":" in text:
            continue
        key = text.upper()
        if key in seen:
            continue
        seen.add(key)
        serials.append(text)
    return serials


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
    """A fresh serial check using only adb and fastboot.

    This is deliberately separate from the full USB scan: it is cheap enough to
    run again right before a step writes, and it cannot mistake a raw USB
    descriptor for a device serial.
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
    return "  ".join(bits)
