"""Run the amonet/kamakiri BootROM scripts from Windows through WSL.

The BootROM scripts are Linux shell scripts.  On Windows, Rebirth can run them
in a WSL 2 distribution and share the USB device with WSL through usbipd-win.
This module has two jobs:

* Detection and preparation helpers used by ``fire_guide.py`` before the step
  starts.  They find a usable WSL distribution, install the small Python and
  fastboot dependencies when apt is available, copy the unpacked package into
  the WSL filesystem, and check or bind the USB device with usbipd-win.
* A small command-line runner that the step executes in a console window.  It
  keeps ``usbipd attach --auto-attach`` running while the scripts run, runs
  ``bootrom-step.sh`` and then ``fastboot-step.sh`` as root in WSL, waits for
  the device to answer fastboot, and always detaches the USB device afterwards
  so Windows can see TWRP again.

This module intentionally uses only the standard library and has no imports
from the rest of Rebirth.  That lets it run as a standalone script in the child
console window without depending on the current working directory.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Tuple

# WSL distributions that belong to container tools and cannot run the scripts.
# They look like normal distros to `wsl --list`, so skip them by name.
_SYSTEM_DISTROS = (
    "docker-desktop",
    "docker-desktop-data",
    "podman-machine-default",
    "rancher-desktop",
    "rancher-desktop-data",
    "wsl-vpnkit",
)

# Prefer a normal Ubuntu or Debian install when several distros exist.
_DISTRO_PREFERENCE = {
    "ubuntu": 0,
    "ubuntu-24.04": 0,
    "ubuntu-22.04": 0,
    "ubuntu-20.04": 0,
    "debian": 1,
}

# USB names that identify a Fire device in Fire OS/ADB or in MediaTek BootROM.
# usbipd list truncates long names but these words appear near the start.
_USB_WORDS = (
    "amazon",
    "kindle",
    "fire tv",
    "fire tablet",
    "mediatek",
    "preloader",
    "android",
    "mtp",
    "adb",
)
_USB_VID = re.compile(r"\b(1949|0e8d):[0-9a-f]{4}\b", re.IGNORECASE)
_BUSID = re.compile(r"^\d+-\d+(?:\.\d+)?$")
_CODENAME = re.compile(r"^[a-z0-9_]+$")


class WslUnavailable(Exception):
    """A prerequisite for the WSL BootROM path is missing."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint


@dataclass(frozen=True)
class WslEnvironment:
    wsl: str
    distro: str


@dataclass(frozen=True)
class UsbDevice:
    busid: str
    description: str
    state: str


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def decode_output(data: bytes) -> str:
    """Decode wsl.exe output, which is UTF-16LE on Windows."""
    if not data:
        return ""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")) or (
        len(data) > 1 and data[1] == 0
    ):
        try:
            text = data.decode("utf-16-le")
        except UnicodeDecodeError:
            text = data.decode("utf-16-le", "replace")
    else:
        text = data.decode("utf-8", "replace")
    return text.replace("\ufeff", "").replace("\x00", "")


def _run(args: List[str], timeout: int = 30) -> Tuple[int, str, str]:
    """Run a command with no console window, capturing and decoding output."""
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=_flags(),
        )
    except (OSError, subprocess.SubprocessError) as error:
        return 127, "", str(error)
    return proc.returncode, decode_output(proc.stdout), decode_output(proc.stderr)


def find_wsl() -> Optional[str]:
    """Return the path to wsl.exe, or None when WSL is not installed."""
    found = shutil.which("wsl") or shutil.which("wsl.exe")
    if found:
        return found
    root = os.environ.get("SystemRoot", r"C:\Windows")
    candidate = os.path.join(root, "System32", "wsl.exe")
    return candidate if os.path.isfile(candidate) else None


def parse_distro_names(output: str) -> List[str]:
    """Turn `wsl --list --quiet` text into clean distribution names."""
    names: List[str] = []
    for raw in output.splitlines():
        name = raw.replace("\x00", "").replace("\ufeff", "").strip()
        if not name:
            continue
        if name.startswith("*"):
            name = name[1:].strip()
        if name:
            names.append(name)
    return names


def _is_wsl2(wsl: str, distro: str) -> bool:
    """True when the distribution runs under WSL 2 (USB needs WSL 2)."""
    code, out, _err = _run(
        [wsl, "-d", distro, "--", "sh", "-lc", "uname -r"], timeout=30
    )
    if code != 0:
        return False
    kernel = out.strip().lower()
    return "wsl2" in kernel or "microsoft-standard" in kernel


def _has_tools(wsl: str, distro: str) -> bool:
    """True when the distro has bash and python3."""
    code, _out, _err = _run(
        [
            wsl,
            "-d",
            distro,
            "-u",
            "root",
            "--",
            "sh",
            "-lc",
            "command -v bash >/dev/null 2>&1 && "
            "command -v python3 >/dev/null 2>&1",
        ],
        timeout=30,
    )
    return code == 0


def find_environment() -> WslEnvironment:
    """Find a usable WSL 2 distribution, or raise WslUnavailable with a hint."""
    wsl = find_wsl()
    if not wsl:
        raise WslUnavailable(
            "WSL is not installed on this PC.",
            "Install WSL 2 and Ubuntu in an Administrator terminal: "
            "`wsl --install -d Ubuntu`. Restart Windows if it asks, then run "
            "this step again. A FireISO Linux live USB also works.",
        )
    code, out, err = _run([wsl, "--list", "--quiet"], timeout=30)
    names = parse_distro_names(out) if code == 0 else []
    usable = [
        name
        for name in names
        if name.lower() not in _SYSTEM_DISTROS
    ]
    if not usable:
        detail = (out or err or "").strip()
        hint = (
            "Install a Linux distribution in an Administrator terminal: "
            "`wsl --install -d Ubuntu`. Then open Ubuntu once to finish setup "
            "and run this step again. A FireISO Linux live USB also works."
        )
        if detail:
            hint = hint + " WSL said: " + detail[:240]
        raise WslUnavailable(
            "WSL is installed, but it has no Linux distribution to run.",
            hint,
        )

    ordered = sorted(
        usable, key=lambda name: (_DISTRO_PREFERENCE.get(name.lower(), 50), name.lower())
    )
    problems: List[str] = []
    for distro in ordered:
        if not _is_wsl2(wsl, distro):
            problems.append("%s is WSL 1" % distro)
            continue
        if not _has_tools(wsl, distro):
            problems.append("%s has no bash or python3" % distro)
            continue
        return WslEnvironment(wsl=wsl, distro=distro)
    raise WslUnavailable(
        "No WSL 2 distribution has bash and python3.",
        "Use `wsl --set-version Ubuntu 2` for a WSL 2 distro and install "
        "python3 inside it, or use a FireISO Linux live USB. Details: "
        + "; ".join(problems),
    )


def to_wsl_path(path: str) -> str:
    """Convert a Windows path like C:\\Users\\me\\x to /mnt/c/Users/me/x."""
    absolute = os.path.abspath(path) if os.name == "nt" else path
    match = re.match(r"^([A-Za-z]):[\\/](.*)$", absolute)
    if match:
        drive = match.group(1).lower()
        rest = match.group(2).replace("\\", "/")
        return "/mnt/%s/%s" % (drive, rest)
    return absolute.replace("\\", "/")


def find_usbipd() -> Optional[str]:
    """Return the path to usbipd.exe, or None when usbipd-win is missing."""
    found = shutil.which("usbipd") or shutil.which("usbipd.exe")
    if found:
        return found
    program = os.environ.get("ProgramFiles", r"C:\Program Files")
    candidates = [
        os.path.join(program, "usbipd-win", "usbipd.exe"),
        os.path.join(program, "usbipd-win", "usbipd"),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def parse_usb_devices(output: str) -> List[UsbDevice]:
    """Parse `usbipd list` output into bus ID, name and sharing state."""
    devices: List[UsbDevice] = []
    for line in output.splitlines():
        match = re.match(r"^\s*(\d+-\d+(?:\.\d+)?)\s+(.*)$", line)
        if not match:
            continue
        busid = match.group(1)
        rest = match.group(2).strip()
        lower = rest.lower()
        state = "unknown"
        description = rest
        for suffix, value in (
            ("not shared", "not_shared"),
            ("shared (forced)", "shared"),
            ("attached", "attached"),
            ("shared", "shared"),
        ):
            if lower.endswith(suffix):
                state = value
                description = rest[: -len(suffix)].strip()
                break
        devices.append(UsbDevice(busid=busid, description=description, state=state))
    return devices


def list_usb_devices(usbipd: str) -> List[UsbDevice]:
    """Ask usbipd for the connected USB devices."""
    code, out, err = _run([usbipd, "list"], timeout=30)
    if code != 0:
        raise WslUnavailable(
            "usbipd-win could not list the USB devices.",
            ((out or "") + (err or "")).strip()[:300]
            or "Install or repair usbipd-win (`winget install usbipd-win`).",
        )
    return parse_usb_devices(out)


def _is_fire_device(device: UsbDevice) -> bool:
    text = device.description.lower()
    return bool(_USB_VID.search(text)) or any(word in text for word in _USB_WORDS)


def pick_usb_device(devices: List[UsbDevice]) -> UsbDevice:
    """Pick the one connected Fire or MediaTek USB device."""
    matches = [device for device in devices if _is_fire_device(device)]
    if not matches:
        raise WslUnavailable(
            "usbipd-win does not see the Fire device.",
            "Connect the device in Fire OS with ADB debugging on, accept the "
            "RSA prompt, then run this step again. The USB device must be "
            "connected before the BootROM step starts.",
        )
    if len(matches) > 1:
        names = ", ".join(
            "%s (%s)" % (device.busid, device.description) for device in matches
        )
        raise WslUnavailable(
            "More than one possible Fire device is on USB.",
            "Unplug the others, then run this step again. Found: " + names[:300],
        )
    return matches[0]


def ensure_shared(usbipd: str, device: UsbDevice) -> None:
    """Make sure usbipd shares the device; bind once and keep it persistent."""
    if not _BUSID.match(device.busid):
        raise WslUnavailable(
            "usbipd returned an invalid bus ID: %r" % device.busid,
            "Run `usbipd list` in a terminal and check the output.",
        )
    if device.state in ("shared", "attached"):
        return
    code, out, err = _run([usbipd, "bind", "--busid", device.busid], timeout=60)
    if code != 0:
        detail = ((out or "") + (err or "")).strip()[:300]
        raise WslUnavailable(
            "Could not share the USB device with WSL.",
            "Start Rebirth as Administrator once, or run this in an "
            "Administrator terminal: `usbipd bind --busid %s`. Sharing is "
            "persistent. %s" % (device.busid, detail),
        )


def _install_dependencies(wsl: str, distro: str, emit) -> None:
    """Install python3-serial, python3-usb and fastboot on apt distros."""
    code, out, err = _run(
        [
            wsl,
            "-d",
            distro,
            "-u",
            "root",
            "--",
            "bash",
            "-lc",
            "python3 -c 'import serial, usb' >/dev/null 2>&1 && "
            "command -v fastboot >/dev/null 2>&1",
        ],
        timeout=45,
    )
    if code == 0:
        return
    probe = _run(
        [
            wsl,
            "-d",
            distro,
            "-u",
            "root",
            "--",
            "bash",
            "-lc",
            "command -v apt-get >/dev/null 2>&1 && echo apt",
        ],
        timeout=30,
    )
    if probe[1].strip() != "apt":
        raise WslUnavailable(
            "The WSL distribution is missing Python USB/serial tools or fastboot.",
            "Install python3, PySerial, PyUSB and fastboot in %s, then run "
            "this step again. On Ubuntu or Debian: `sudo apt install python3 "
            "python3-serial python3-usb fastboot`." % distro,
        )
    emit("[..] Installing Python serial/USB and fastboot inside %s..." % distro)
    code, out, err = _run(
        [
            wsl,
            "-d",
            distro,
            "-u",
            "root",
            "--",
            "bash",
            "-lc",
            "export DEBIAN_FRONTEND=noninteractive; "
            "apt-get update -qq && apt-get install -y python3 python3-serial "
            "python3-usb adb fastboot dos2unix",
        ],
        timeout=900,
    )
    if code != 0:
        detail = ((out or "") + (err or "")).strip()[-400:]
        raise WslUnavailable(
            "Could not install the WSL BootROM dependencies.",
            "Open %s and run: `sudo apt update && sudo apt install -y "
            "python3 python3-serial python3-usb fastboot`. WSL said: %s"
            % (distro, detail),
        )
    code, _out, _err = _run(
        [
            wsl,
            "-d",
            distro,
            "-u",
            "root",
            "--",
            "bash",
            "-lc",
            "python3 -c 'import serial, usb' >/dev/null 2>&1 && "
            "command -v fastboot >/dev/null 2>&1",
        ],
        timeout=45,
    )
    if code != 0:
        raise WslUnavailable(
            "The WSL BootROM dependencies are still missing after install.",
            "Open %s and check that python3-serial, python3-usb and fastboot "
            "installed correctly." % distro,
        )


def prepare_environment(env: WslEnvironment, emit=print) -> None:
    """Install missing WSL packages before the console step starts."""
    _install_dependencies(env.wsl, env.distro, emit)


def stage_package(
    env: WslEnvironment, source_dir: str, codename: str, emit=print
) -> str:
    """Copy the unpacked Windows package into WSL and make its files runnable.

    Zip extraction on Windows loses Unix execute bits.  The copy lives in
    /tmp/rebirth-<codename> so the scripts run from a native Linux filesystem
    and do not depend on /mnt/c permissions.
    """
    if not _CODENAME.match(codename):
        raise WslUnavailable(
            "Invalid device codename for the WSL workspace: %r" % codename,
            "This is a Rebirth bug; report it with the device name.",
        )
    source = to_wsl_path(source_dir)
    destination = "/tmp/rebirth-" + codename
    script = (
        "rm -rf {dest} && mkdir -p {dest} && "
        "cp -a {src}/. {dest}/ && "
        "find {dest} -type f -exec chmod 0755 {{}} + && "
        "test -f {dest}/bootrom-step.sh"
    ).format(dest=shlex.quote(destination), src=shlex.quote(source))
    emit("[..] Copying the BootROM package into %s..." % env.distro)
    code, out, err = _run(
        [env.wsl, "-d", env.distro, "-u", "root", "--", "bash", "-lc", script],
        timeout=180,
    )
    if code != 0:
        detail = ((out or "") + (err or "")).strip()[-300:]
        raise WslUnavailable(
            "Could not copy the BootROM package into WSL.",
            "Check that WSL is running and has free space in /tmp. %s" % detail,
        )
    return destination


def find_powershell() -> str:
    """Return the Windows PowerShell path used to run the helper script."""
    found = shutil.which("powershell.exe") or shutil.which("powershell")
    if found:
        return found
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(
        root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )


# This PowerShell script runs inside a visible console window.  PowerShell is
# always present on Windows and also works from the one-file PyInstaller exe,
# where starting another Python interpreter would relaunch the GUI instead.
RUNNER_SCRIPT = r'''param(
    [Parameter(Mandatory=$true)][string]$Wsl,
    [Parameter(Mandatory=$true)][string]$Distro,
    [Parameter(Mandatory=$true)][string]$Usbipd,
    [Parameter(Mandatory=$true)][string]$BusId,
    [Parameter(Mandatory=$true)][string]$WorkDir,
    [string]$Adb = ""
)

# Rebirth runs the amonet/kamakiri BootROM scripts in WSL.  The USB device is
# shared with WSL through usbipd-win, and --auto-attach keeps watching the same
# port so the device comes back after the BootROM reset and when it enters
# fastboot.  The device is always detached in finally so Windows can see TWRP.
$ErrorActionPreference = 'Stop'
$attach = $null
$code = 1
try {
    if ($WorkDir -notmatch '^/tmp/rebirth-[a-z0-9_]+$') {
        throw "Invalid WSL work directory: $WorkDir"
    }
    if ($BusId -notmatch '^\d+-\d+(\.\d+)?$') {
        throw "Invalid USB bus ID: $BusId"
    }

    # Start the distribution first so usbipd has a running WSL 2 VM to use.
    & $Wsl -d $Distro -u root -- true | Out-Null

    # Clear an old attachment so --auto-attach starts from a clean state.
    & $Usbipd detach --busid $BusId | Out-Null
    Write-Host "[..] Starting USB sharing with WSL ($Distro)..."
    $attach = Start-Process -FilePath $Usbipd -NoNewWindow -PassThru `
        -ArgumentList @('attach', '--wsl', '--distribution', $Distro, '--busid', $BusId, '--auto-attach')
    Start-Sleep -Seconds 2
    if ($attach.HasExited) {
        throw 'usbipd attach exited early. Check that the device is shared (`usbipd list`) and that usbipd-win is version 4 or newer.'
    }

    Write-Host '[..] BootROM scripts are running in WSL. Do the hardware step for this model now (button hold or pin short) while the script waits for the BootROM device.'
    $boot = 'systemctl stop ModemManager >/dev/null 2>&1 || true; ' +
            'pkill -x ModemManager >/dev/null 2>&1 || true; ' +
            "cd '$WorkDir' && bash ./bootrom-step.sh"
    & $Wsl -d $Distro -u root -- bash -lc $boot
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        Write-Host '[..] Waiting for the device to answer fastboot...'
        $fast = "cd '$WorkDir' && for i in `$(seq 1 60); do fastboot devices 2>/dev/null | grep -q . && break; sleep 1; done; bash ./fastboot-step.sh"
        & $Wsl -d $Distro -u root -- bash -lc $fast
        $code = $LASTEXITCODE
    }
} catch {
    Write-Host ("[!] " + $_.Exception.Message)
    $code = 1
} finally {
    if ($attach -and -not $attach.HasExited) {
        Stop-Process -Id $attach.Id -Force -ErrorAction SilentlyContinue
    }
    & $Usbipd detach --busid $BusId | Out-Null
    Write-Host "[..] USB device $BusId returned to Windows."
}

if ($code -eq 0 -and $Adb) {
    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        $out = & $Adb devices 2>$null
        if ($out -match '\srecovery\s*$') {
            Write-Host '[ok] TWRP is answering adb as recovery.'
            break
        }
        Start-Sleep -Seconds 2
    }
}
exit $code
'''


def write_runner(workdir: str) -> str:
    """Write the PowerShell runner into the device workspace and return it."""
    path = os.path.join(workdir, "wsl-bootrom.ps1")
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(RUNNER_SCRIPT)
    return path
