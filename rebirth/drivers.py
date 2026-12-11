"""Windows USB drivers, installed by Rebirth instead of pasted by hand.

The Echo changes USB identity four times during an unlock, and Windows needs a
driver bound to each of those interfaces. Telling people to copy a PowerShell
block out of a document is where most of them stop, so this module does three
things:

  * reports which pieces are present (read-only),
  * writes a driver setup script next to the assets,
  * runs it through a small launcher that asks Windows for elevation.

It is a reimplementation of the setup block published by bboe/firebreak, with
each step independent so one dead download does not abort the rest. Nothing here
runs at import time, and nothing runs without the user asking for it.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Callable, List, Optional

from . import detect, ui
from .state import data_dir

FASTBOOT_CAB = (
    "https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/"
    "2016/10/20940218_0ae8695c01fb84d1fdea5c9a04baf336ec5b1ba7.cab"
)
MEDIATEK_CAB = (
    "https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/"
    "2016/07/20896845_fdc6bb5aa9a9bac99adf85d931d6c21d1130a96e.cab"
)
USBDK_MSI = (
    "https://github.com/daynix/UsbDk/releases/download/v1.00-22/UsbDk_1.0.22_x64.msi"
)
LIBUSB_7Z = (
    "https://github.com/libusb/libusb/releases/download/v1.0.30/libusb-1.0.30.7z"
)

_cache: Optional[List["DriverPiece"]] = None


@dataclass
class DriverPiece:
    name: str
    ok: bool
    detail: str


# --------------------------------------------------------------------------- status
_STATUS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$ids = 'VID_1949|VID_0E8D|VID_0BB4|VID_18D1'
$devices = @(
    Get-PnpDevice -PresentOnly |
        Where-Object { $_.InstanceId -match $ids } |
        ForEach-Object { [pscustomobject]@{ Status = [string]$_.Status; Id = [string]$_.InstanceId } }
)
$service = Get-Service -Name UsbDk
$store = @(& pnputil.exe /enum-drivers) -join "`n"
$dll = Join-Path $env:LOCALAPPDATA 'Programs\libusb\VS2022\MS64\dll\libusb-1.0.dll'
[pscustomobject]@{
    devices = $devices
    usbdk = [bool]$service
    store = $store
    libusb = (Test-Path $dll)
} | ConvertTo-Json -Depth 4 -Compress
"""


def _run_powershell(script: str, timeout: int = 30) -> str:
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.decode("utf-8", "replace").strip()


def _device_ok(devices, vid: str) -> bool:
    for item in devices or []:
        if not isinstance(item, dict):
            continue
        identifier = str(item.get("Id", "")).upper()
        status = str(item.get("Status", "")).upper()
        if ("VID_" + vid) in identifier and status == "OK":
            return True
    return False


def status(refresh: bool = False) -> List[DriverPiece]:
    """Which driver pieces are present. Empty off Windows."""
    global _cache
    if os.name != "nt":
        return []
    if _cache is not None and not refresh:
        return _cache

    payload = _run_powershell(_STATUS_SCRIPT, timeout=40)
    devices = []
    store = ""
    usbdk = False
    libusb = False
    if payload:
        try:
            data = json.loads(payload)
        except ValueError:
            data = {}
        devices = data.get("devices") or []
        store = str(data.get("store") or "").lower()
        usbdk = bool(data.get("usbdk"))
        libusb = bool(data.get("libusb"))

    adb = detect.find_tool("adb") is not None
    fastboot = detect.find_tool("fastboot") is not None
    bootloader_ok = ("tplink_winusb.inf" in store) or _device_ok(devices, "0BB4")
    mediatek_ok = ("cdc-acm.inf" in store) or _device_ok(devices, "0E8D")

    pieces = [
        DriverPiece(
            name="Android platform-tools (adb, fastboot)",
            ok=adb and fastboot,
            detail="found on PATH" if adb and fastboot else "winget install Google.PlatformTools",
        ),
        DriverPiece(
            name="Android Bootloader Interface (0bb4:0c01)",
            ok=bootloader_ok,
            detail=(
                "bound"
                if bootloader_ok
                else "fastbrick and firebreak cannot see fastboot without it"
            ),
        ),
        DriverPiece(
            name="MediaTek VCOM / preloader serial (0e8d:0003)",
            ok=mediatek_ok,
            detail=(
                "bound"
                if mediatek_ok
                else "the bootrom shows up as an unknown device without it"
            ),
        ),
        DriverPiece(
            name="UsbDk filter driver",
            ok=usbdk,
            detail=(
                "installed"
                if usbdk
                else "Windows libusb cannot open the bootrom while a kernel driver holds it"
            ),
        ),
        DriverPiece(
            name="libusb 1.0 DLL",
            ok=libusb,
            detail="%LOCALAPPDATA%\\Programs\\libusb" if libusb else "needed by firebreak's bootrom step",
        ),
    ]
    _cache = pieces
    return pieces


def hint() -> str:
    return "rebirth doctor drivers --install"


# --------------------------------------------------------------------------- scripts
SETUP_SCRIPT = r"""
# Rebirth - Windows driver setup for Amazon Echo devices.
# Written by `rebirth doctor drivers --install`. Based on the setup block
# published by bboe/firebreak. Every step is independent: a download that fails
# leaves the other pieces installed and is reported at the end.

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$script:results = @()

function Fetch([string]$Url, [string]$Out) {
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        & curl.exe -fsSL -o $Out $Url 2>$null
        return (Test-Path $Out)
    }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Out -ErrorAction Stop
        return $true
    } catch {
        return $false
    }
}

function Note([string]$Name, [bool]$Ok, [string]$Detail) {
    $script:results += [pscustomobject]@{ Name = $Name; Ok = $Ok; Detail = $Detail }
    if ($Ok) {
        Write-Host ("  OK    " + $Name) -ForegroundColor Green
    } else {
        Write-Host ("  FAIL  " + $Name + "  " + $Detail) -ForegroundColor Yellow
    }
}

$work = Join-Path $env:TEMP ("rebirth-drivers-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $work | Out-Null
$store = @(& pnputil.exe /enum-drivers 2>$null) -join "`n"

Write-Host ""
Write-Host "Rebirth driver setup" -ForegroundColor Cyan
Write-Host "This installs Android platform-tools, two signed Windows drivers,"
Write-Host "the UsbDk filter driver and the libusb DLL. It changes nothing else."
Write-Host ""

# 1 --------------------------------------------------------------------------
# Android platform-tools: adb and fastboot.
$adb = Get-Command adb.exe -ErrorAction SilentlyContinue
if (-not $adb -and (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Android platform-tools with winget..."
    & winget.exe install --id Google.PlatformTools -e --accept-source-agreements `
        --accept-package-agreements --disable-interactivity | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
    $adb = Get-Command adb.exe -ErrorAction SilentlyContinue
}
Note "Android platform-tools (adb, fastboot)" ($null -ne $adb) `
    $(if ($adb) { "already on PATH" } else { "winget install Google.PlatformTools" })

# 2 --------------------------------------------------------------------------
# Android Bootloader Interface, which 0bb4:0c01 needs. Google's own driver
# package does not list that id; this is the signed one from the Update Catalog.
if ($store -match 'tplink_winusb\.inf') {
    Note "Android Bootloader Interface (0bb4:0c01)" $true "already in the driver store"
} else {
    $cab = Join-Path $work "fastboot.cab"
    if (-not (Fetch '__FASTBOOT_CAB__' $cab)) {
        Note "Android Bootloader Interface (0bb4:0c01)" $false "download failed"
    } else {
        $dir = Join-Path $work "fastboot"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        & expand.exe -F:* $cab $dir | Out-Null
        $inf = Get-ChildItem $dir -Filter *.inf -Recurse | Select-Object -First 1
        if (-not $inf) {
            Note "Android Bootloader Interface (0bb4:0c01)" $false "no INF in the CAB"
        } else {
            & pnputil.exe /add-driver $inf.FullName /install | Out-Null
            Note "Android Bootloader Interface (0bb4:0c01)" ($LASTEXITCODE -eq 0) "pnputil"
        }
    }
}

# 3 --------------------------------------------------------------------------
# MediaTek VCOM: gives the bootrom and preloader a COM port instead of an
# "unknown device" entry. Required for the Echo Dot 2 route.
if ($store -match 'cdc-acm\.inf') {
    Note "MediaTek VCOM (0e8d:0003)" $true "already in the driver store"
} else {
    $cab = Join-Path $work "mtk.cab"
    if (-not (Fetch '__MEDIATEK_CAB__' $cab)) {
        Note "MediaTek VCOM (0e8d:0003)" $false "download failed"
    } else {
        $dir = Join-Path $work "mtk"
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        & expand.exe -F:* $cab $dir | Out-Null
        $inf = Get-ChildItem $dir -Filter cdc-acm.inf -Recurse | Select-Object -First 1
        if (-not $inf) {
            Note "MediaTek VCOM (0e8d:0003)" $false "no cdc-acm.inf in the CAB"
        } else {
            & pnputil.exe /add-driver $inf.FullName /install | Out-Null
            Note "MediaTek VCOM (0e8d:0003)" ($LASTEXITCODE -eq 0) "pnputil"
        }
    }
}

# 4 --------------------------------------------------------------------------
# UsbDk is a filter driver: it lets libusb open a device a kernel driver owns.
if (Get-Service -Name UsbDk -ErrorAction SilentlyContinue) {
    Note "UsbDk filter driver" $true "already installed"
} else {
    $msi = Join-Path $work "UsbDk.msi"
    if (-not (Fetch '__USBDK_MSI__' $msi)) {
        Note "UsbDk filter driver" $false "download failed"
    } else {
        $p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList @('/i', $msi, '/qn', '/norestart')
        Note "UsbDk filter driver" ($p.ExitCode -eq 0) ("msiexec exit " + $p.ExitCode)
    }
}

# 5 --------------------------------------------------------------------------
# libusb: firebreak's bootrom client loads this DLL.
$target = Join-Path $env:LOCALAPPDATA "Programs\libusb"
$dll = Join-Path $target "VS2022\MS64\dll\libusb-1.0.dll"
if (Test-Path $dll) {
    Note "libusb 1.0 DLL" $true "already extracted"
} else {
    $archive = Join-Path $work "libusb.7z"
    if (-not (Fetch '__LIBUSB_7Z__' $archive)) {
        Note "libusb 1.0 DLL" $false "download failed"
    } else {
        New-Item -ItemType Directory -Force -Path $target | Out-Null
        & tar.exe -xf $archive -C $target "VS2022/MS64/dll/libusb-1.0.dll" 2>$null
        Note "libusb 1.0 DLL" (Test-Path $dll) $target
    }
}
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike ("*" + $target + "*")) {
    [Environment]::SetEnvironmentVariable(
        "Path", $userPath + ";" + $target + "\VS2022\MS64\dll", "User")
}

Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "Summary" -ForegroundColor Cyan
$script:results | Format-Table -AutoSize | Out-String | Write-Host
$bad = @($script:results | Where-Object { -not $_.Ok })
if ($bad.Count -gt 0) {
    Write-Host "Some pieces did not install. Re-run this, or read docs/WINDOWS.md" -ForegroundColor Yellow
    Write-Host "for the manual block and the download links." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Open a new terminal before using adb or firebreak: the PATH changed."
    exit 1
}
Write-Host "All driver pieces are in place. Open a new terminal so PATH is fresh." -ForegroundColor Green
exit 0
"""

LAUNCHER_SCRIPT = r"""
# Rebirth - runs the driver setup with the elevation it needs.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$setup = Join-Path $here 'setup-drivers.ps1'
if (-not (Test-Path $setup)) {
    Write-Host "setup-drivers.ps1 is missing next to this launcher."
    exit 2
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    & $setup
    exit $LASTEXITCODE
}

Write-Host "Windows will ask for Administrator. Approve it to install the drivers."
try {
    $child = Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -PassThru `
        -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $setup)
    exit $child.ExitCode
} catch {
    Write-Host "Elevation was declined, so nothing was installed."
    Write-Host "Run this again, or use `rebirth doctor drivers --install` from an Administrator terminal."
    exit 1
}
"""


def script_directory() -> str:
    path = os.path.join(data_dir(), "drivers")
    os.makedirs(path, exist_ok=True)
    return path


def _write(name: str, text: str) -> str:
    path = os.path.join(script_directory(), name)
    with open(path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(text.lstrip("\n"))
    return path


def write_scripts() -> str:
    """Write both scripts, with the download URLs baked in, and return the launcher."""
    setup = SETUP_SCRIPT
    for token, url in (
        ("__FASTBOOT_CAB__", FASTBOOT_CAB),
        ("__MEDIATEK_CAB__", MEDIATEK_CAB),
        ("__USBDK_MSI__", USBDK_MSI),
        ("__LIBUSB_7Z__", LIBUSB_7Z),
    ):
        setup = setup.replace(token, url)
    _write("setup-drivers.ps1", setup)
    return _write("run-drivers.ps1", LAUNCHER_SCRIPT)


def command() -> List[str]:
    """The launcher command, for a step or for doctor."""
    return [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        write_scripts(),
    ]


def install(emit: Optional[Callable[[str], None]] = None) -> int:
    """Run the installer and return its exit code. Windows only."""
    if os.name != "nt":
        return 0
    command_line = command()
    try:
        child = subprocess.Popen(
            command_line,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as error:
        if emit:
            emit("Could not start PowerShell: %s" % error)
        return 1
    if child.stdout is not None:
        for line in child.stdout:
            line = line.rstrip("\r\n")
            if line and emit:
                emit(line)
    code = child.wait()
    global _cache
    _cache = None
    return code


def gate(ctx) -> Optional[str]:
    """Offer the install as part of a plan. Never fails the step."""
    if os.name != "nt":
        return None
    pieces = status()
    bad = [piece for piece in pieces if not piece.ok]
    if not bad:
        ui.ok("Windows drivers are in place.")
        ctx.extra["drivers_ready"] = "ok"
        return None
    ui.warning(
        "Missing: " + ", ".join(piece.name for piece in bad) + "."
    )
    if ctx.assume_yes or ctx.dry_run:
        ctx.extra["drivers_ready"] = "1"
        return None
    if ui.confirm(
        "Install the missing Windows drivers now? Windows will ask for Administrator.",
        default=True,
    ):
        ctx.extra["drivers_ready"] = "1"
    else:
        ui.warning(
            "Continuing without them. Steps that need the bootloader will fail "
            "until they are installed: " + hint()
        )
        ctx.extra["drivers_ready"] = "0"
    return None


def install_command(ctx):
    """Step command: the launcher, or nothing when the user declined."""
    if os.name != "nt" or ctx.extra.get("drivers_ready") != "1":
        return None
    return command()


def print_status() -> None:
    if os.name != "nt":
        ui.section("Windows drivers")
        ui.info("Not Windows: the kernel drivers are already there.")
        ui.para(
            "Linux needs the udev rules firebreak prints; macOS needs libusb "
            "(`brew install libusb`). Neither needs a driver package."
        )
        return
    pieces = status(refresh=True)
    ui.section("Windows drivers")
    rows = [
        ["OK" if piece.ok else "missing", piece.name, piece.detail]
        for piece in pieces
    ]
    ui.table(["", "Piece", "Detail"], rows)
    ui.blank()
    bad = [piece for piece in pieces if not piece.ok]
    if bad:
        ui.warning("%d piece(s) missing." % len(bad))
        ui.info("Install them now: " + hint())
        ui.para(
            "That runs one PowerShell script: platform-tools through winget, the two "
            "signed drivers through pnputil, UsbDk, and the libusb DLL. It asks for "
            "Administrator once."
        )
    else:
        ui.ok("Every piece is installed.")
        ui.para(
            "Enumeration problems after this are cabling: a charge-only cable, a hub, "
            "or a USB 2 port."
        )
