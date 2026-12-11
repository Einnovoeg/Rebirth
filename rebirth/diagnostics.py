"""One-file diagnostics bundle for support.

Collects what a helper needs to understand a failed run - versions, `doctor`
output with driver detail, the USB inventory, the resume journal and the logs -
and writes a single ZIP. Everything is read-only and stays on this computer;
the bundle is never uploaded anywhere.

The text is deliberately plain: no ANSI colour, no environment variables and no
adb keys. Logs and USB paths do contain device serial numbers and the local user
name, so the README inside the archive tells the user to read it before posting.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import __app_name__, __version__, detect, drivers, preflight
from .state import data_dir

MAX_LOG_BYTES = 1_000_000
BUNDLE_PREFIX = "rebirth-diagnostics-"
_ZIP_COMMENT = "Rebirth diagnostics"


@dataclass
class Bundle:
    path: str
    entries: List[str] = field(default_factory=list)

    @property
    def size(self) -> int:
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0


# --------------------------------------------------------------------------- paths
def default_directory() -> str:
    home = os.path.expanduser("~")
    for name in ("Downloads", "Desktop"):
        candidate = os.path.join(home, name)
        if os.path.isdir(candidate):
            return candidate
    return home


def bundle_name(now: Optional[time.struct_time] = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", now or time.localtime())
    return "%s%s.zip" % (BUNDLE_PREFIX, stamp)


def resolve_path(out: Optional[str] = None) -> str:
    """Accept a file path, an existing directory, or nothing at all."""
    name = bundle_name()
    if not out:
        return os.path.join(default_directory(), name)
    target = os.path.abspath(os.path.expanduser(out))
    if os.path.isdir(target) or out.endswith(("/", "\\")):
        return os.path.join(target, name)
    if not os.path.splitext(target)[1]:
        target += ".zip"
    return target


def human_size(size: int) -> str:
    if size < 1024:
        return "%d B" % size
    if size < 1024 * 1024:
        return "%.1f KB" % (size / 1024.0)
    return "%.1f MB" % (size / (1024.0 * 1024.0))


# --------------------------------------------------------------------------- text
def _stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def versions_text(assets: str) -> str:
    frozen = bool(getattr(sys, "frozen", False))
    lines = [
        "%s %s" % (__app_name__, __version__),
        "Generated: %s" % _stamp(),
        "Frozen build (PyInstaller): %s" % ("yes" if frozen else "no"),
        "Executable: %s" % sys.executable,
        "Python: %s" % sys.version.replace("\n", " "),
        "Platform: %s" % platform.platform(),
        "Machine: %s" % platform.machine(),
        "Processor: %s" % (platform.processor() or "unknown"),
        "Assets: %s" % assets,
        "Data directory: %s" % data_dir(),
        "Working directory: %s" % os.getcwd(),
        "Command line: %s" % " ".join(str(part) for part in sys.argv),
    ]
    return "\n".join(lines) + "\n"


def doctor_text() -> str:
    lines = [
        "Rebirth host check (doctor)",
        "Generated: %s" % _stamp(),
        "",
        "%-9s %-24s %s" % ("STATUS", "CHECK", "VERSION / PATH"),
    ]
    if os.name == "nt":
        # The GUI may have cached this before a driver install; ask again.
        try:
            drivers.status(refresh=True)
        except Exception:
            pass
    checks = preflight.checks()
    for check in checks:
        status = "OK" if check.ok else ("missing" if check.required else "optional")
        detail = (check.version or "").replace("\n", " ")
        lines.append("%-9s %-24s %s" % (status, check.name[:24], detail[:160]))
    lines.append("")
    lines.append("Administrator: %s" % ("yes" if preflight.is_admin() else "no"))
    hints = [check for check in checks if not check.ok and check.install]
    if hints:
        lines.append("")
        lines.append("How to install the missing pieces:")
        for check in hints:
            lines.append("  %s: %s" % (check.name, check.install))
    if os.name == "nt":
        pieces = drivers.status()
        if pieces:
            lines.append("")
            lines.append("Windows driver pieces:")
            for piece in pieces:
                detail = (" - " + piece.detail) if piece.detail else ""
                lines.append(
                    "[%s] %s%s" % ("ok" if piece.ok else "missing", piece.name, detail)
                )
    return "\n".join(lines).rstrip() + "\n"


def _windows_usb_rows() -> Tuple[List[Dict], str]:
    script = r"""
$ids = 'VID_1949|VID_0E8D|VID_0BB4|VID_18D1'
$items = @(Get-PnpDevice -PresentOnly | Where-Object {
    ($_.InstanceId -match $ids) -or (($_.InstanceId -like 'USB\*') -and ($_.Status -ne 'OK'))
})
$out = foreach ($item in $items) {
    $problem = $null
    $version = $null
    try { $problem = (Get-PnpDeviceProperty -InstanceId $item.InstanceId -KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction SilentlyContinue).Data } catch {}
    try { $version = (Get-PnpDeviceProperty -InstanceId $item.InstanceId -KeyName 'DEVPKEY_Device_DriverVersion' -ErrorAction SilentlyContinue).Data } catch {}
    [pscustomobject]@{
        Status = [string]$item.Status
        Class = [string]$item.Class
        Name = [string]$item.FriendlyName
        Instance = [string]$item.InstanceId
        Manufacturer = [string]$item.Manufacturer
        Service = [string]$item.Service
        Problem = $problem
        Driver = $version
    }
}
$out | ConvertTo-Json -Depth 3 -Compress
"""
    _code, out, err = detect.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=35,
    )
    if not out.strip():
        return [], (err.strip() or "PowerShell returned no USB data.")
    try:
        payload = json.loads(out)
    except ValueError:
        return [], "Could not parse the PowerShell USB output."
    if isinstance(payload, dict):
        payload = [payload]
    if not isinstance(payload, list):
        return [], "Unexpected PowerShell USB output."
    return [item for item in payload if isinstance(item, dict)], ""


def _windows_usb_text() -> str:
    rows, problem = _windows_usb_rows()
    lines = [
        "Windows USB devices",
        "Amazon (1949), MediaTek (0e8d), Android (0bb4/18d1), plus USB devices in a problem state.",
        "",
    ]
    if not rows:
        lines.append("No matching USB devices are present right now.")
        if problem:
            lines.append(problem)
        return "\n".join(lines) + "\n"
    for item in rows:
        instance = str(item.get("Instance") or "")
        match = re.search(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", instance)
        if match:
            kind, description = detect._id_mode(match.group(1).upper(), match.group(2).upper())
        else:
            kind, description = "usb", "USB device"
        status = str(item.get("Status") or "unknown")
        name = str(item.get("Name") or description)
        lines.append("[%s] %s  (%s)" % (status, name, kind))
        lines.append("    ID: %s" % instance)
        bits = []
        for key in ("Manufacturer", "Class", "Service", "Driver"):
            value = item.get(key)
            if value:
                bits.append("%s: %s" % (key, value))
        if bits:
            lines.append("    " + " | ".join(bits))
        problem_code = item.get("Problem")
        lines.append("    Problem code: %s" % (problem_code if problem_code is not None else "-"))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _linux_usb_text() -> str:
    base = "/sys/bus/usb/devices"
    lines = ["Linux USB tree (%s)" % base, ""]
    try:
        entries = sorted(os.listdir(base))
    except OSError as error:
        return "\n".join(lines + ["Could not read %s: %s" % (base, error)]) + "\n"

    def read(path: str) -> str:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read().strip()
        except OSError:
            return ""

    count = 0
    for entry in entries:
        directory = os.path.join(base, entry)
        vid = read(os.path.join(directory, "idVendor"))
        pid = read(os.path.join(directory, "idProduct"))
        if not vid or not pid:
            continue
        count += 1
        kind, description = detect._id_mode(vid.lower(), pid.lower())
        name = read(os.path.join(directory, "product")) or description
        lines.append("[%s:%s] %s  (%s)" % (vid, pid, name, kind))
        for label, attribute in (
            ("Manufacturer", "manufacturer"),
            ("Serial", "serial"),
            ("Bus", "busnum"),
            ("Device", "devnum"),
            ("Speed", "speed"),
        ):
            value = read(os.path.join(directory, attribute))
            if value:
                lines.append("    %s: %s" % (label, value))
        for child in sorted(os.listdir(directory)):
            if ":" not in child:
                continue
            link = os.path.join(directory, child, "driver")
            driver = os.path.basename(os.path.realpath(link)) if os.path.islink(link) else ""
            interface = read(os.path.join(directory, child, "bInterfaceClass"))
            if driver or interface:
                label = driver or "no driver bound"
                lines.append("    Interface %s: %s (class %s)" % (child, label, interface or "-"))
        lines.append("")
    if not count:
        lines.append("No USB devices were readable from sysfs.")
    return "\n".join(lines).rstrip() + "\n"


def _macos_usb_text() -> str:
    lines = [
        "USB devices reported by system_profiler",
        "Filtered to Amazon, MediaTek and Android IDs.",
        "",
    ]
    items = detect.usb_devices()
    if not items:
        lines.append("No matching USB devices are present right now.")
    for item in items:
        lines.append("[%s] %s  (%s)" % (item.kind.upper(), item.name or "-", item.vid_pid or "-"))
        if item.serial:
            lines.append("    Serial: %s" % item.serial)
    return "\n".join(lines) + "\n"


def usb_text() -> str:
    if os.name == "nt":
        return _windows_usb_text()
    if sys.platform == "darwin":
        return _macos_usb_text()
    return _linux_usb_text()


def devices_text() -> str:
    lines = ["adb and fastboot", "Generated: %s" % _stamp(), ""]
    for tool, arguments in (("adb", ["devices", "-l"]), ("fastboot", ["devices"])):
        path = detect.find_tool(tool)
        if not path:
            lines.append("%s: not found on PATH" % tool)
            lines.append("")
            continue
        code, out, err = detect.run([path] + arguments, timeout=12)
        lines.append("$ %s %s" % (tool, " ".join(arguments)))
        text = (out or "").strip()
        lines.append(text if text else "(no output)")
        if err.strip():
            lines.append("stderr: " + err.strip())
        lines.append("exit: %d" % code)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


_DESCRIPTIONS = {
    "README.txt": "This file.",
    "versions.txt": "Rebirth, Python, OS and workspace paths.",
    "doctor.txt": "Host check, Windows driver pieces and install hints.",
    "usb.txt": "USB devices and their status, with class and driver.",
    "devices.txt": "Raw `adb devices -l` and `fastboot devices` output.",
    "state.json": "Resume journal: completed steps per device serial, and past runs.",
    "state.txt": "No journal existed; this says where it would be.",
}


def _describe(name: str) -> str:
    if name.startswith("logs/"):
        return "Rebirth log (newest lines only; older ones may be cut)."
    return _DESCRIPTIONS.get(name, "")


def readme_text(entries: List[str]) -> str:
    lines = [
        "Rebirth diagnostics bundle",
        "=========================",
        "",
        "Created: %s" % _stamp(),
        "App: %s %s" % (__app_name__, __version__),
        "",
        "Contents",
        "--------",
    ]
    for entry in entries:
        description = _describe(entry)
        lines.append("  %s%s" % (entry, (" - " + description) if description else ""))
    lines += [
        "",
        "Privacy",
        "-------",
        "Written on this computer; nothing is uploaded automatically. It can contain",
        "device serial numbers, USB port paths, other USB device names, your user name",
        "in file paths, the command line (including --rom/--gapps/--pmos paths), and",
        "the last part of Rebirth's logs. It does not contain adb keys, Wi-Fi",
        "credentials, environment variables or passwords.",
        "",
        "Read it (or unzip it) before attaching it to a public post.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- files
def _tail(path: str, limit: int) -> str:
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        if size > limit:
            handle.seek(size - limit)
            prefix = "[... older lines omitted; showing the last %d of %d bytes ...]\n" % (
                limit,
                size,
            )
        else:
            prefix = ""
        data = handle.read()
    return prefix + data.decode("utf-8", "replace")


def log_entries(assets: str, limit: int = MAX_LOG_BYTES) -> Dict[str, str]:
    """Every *.log in the workspace's logs folder, newest content kept."""
    directory = os.path.join(assets, "logs")
    entries: Dict[str, str] = {}
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return entries
    for name in names:
        if not name.lower().endswith(".log"):
            continue
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        try:
            entries["logs/" + name] = _tail(path, limit)
        except OSError:
            continue
    return entries


def state_entry(state_path: Optional[str]) -> Dict[str, str]:
    path = state_path or os.path.join(data_dir(), "state.json")
    if not os.path.isfile(path):
        return {
            "state.txt": (
                "No resume journal exists at %s yet.\n"
                "Nothing has run on this computer, or REBIRTH_HOME points elsewhere.\n"
                % path
            )
        }
    try:
        with open(path, "rb") as handle:
            data = handle.read()
        text = data.decode("utf-8", "replace")
        if not text.endswith("\n"):
            text += "\n"
        return {"state.json": text}
    except OSError as error:
        return {"state.txt": "Could not read %s: %s\n" % (path, error)}


def environment_reports(assets: str) -> Dict[str, str]:
    reports: Dict[str, str] = {}
    builders = (
        ("versions.txt", lambda: versions_text(assets)),
        ("doctor.txt", doctor_text),
        ("usb.txt", usb_text),
        ("devices.txt", devices_text),
    )
    for name, builder in builders:
        try:
            reports[name] = builder()
        except Exception as error:  # noqa: BLE001 - one probe must not sink the bundle
            reports[name] = "%s could not be collected on this computer: %s\n" % (
                name.replace(".txt", ""),
                error,
            )
    return reports


# --------------------------------------------------------------------------- bundle
def create_bundle(
    out: Optional[str] = None,
    assets: Optional[str] = None,
    state_path: Optional[str] = None,
    reports: Optional[Dict[str, str]] = None,
    max_log_bytes: int = MAX_LOG_BYTES,
) -> Bundle:
    """Write the archive and return its path and contents.

    `reports` is for tests: pass the text reports to skip the host probes.
    """
    workspace = os.path.abspath(assets or os.path.join(data_dir(), "assets"))
    path = resolve_path(out)
    files: Dict[str, str] = {}
    if reports is None:
        reports = environment_reports(workspace)
    for name, text in reports.items():
        files[name] = text
    files.update(state_entry(state_path))
    files.update(log_entries(workspace, max_log_bytes))

    order = ["versions.txt", "doctor.txt", "usb.txt", "devices.txt"]
    entries = ["README.txt"] + [name for name in order if name in files]
    entries += [name for name in files if name not in entries]
    files["README.txt"] = readme_text(entries)

    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    temporary = path + ".part"
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            archive.comment = _ZIP_COMMENT.encode("ascii")
            for name in entries:
                archive.writestr(name, files[name])
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass
    return Bundle(path=path, entries=entries)
