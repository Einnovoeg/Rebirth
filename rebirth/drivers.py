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
from typing import Callable, List, Optional, Tuple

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
# Microsoft's Windows SDK web installer. Only the SigningTools feature is used:
# it gives makecat.exe (builds the driver catalog) and signtool.exe (signs it).
WINSDK_SETUP_URL = (
    "https://download.microsoft.com/download/4/2/2/"
    "42245968-6A79-4DA7-A5FB-08C0AD0AE661/windowssdk/winsdksetup.exe"
)
WINSDK_SETUP_SHA256 = (
    "2e28117e82b4d02fe30d564b835ace9976612609271265872f20f2256a9c506b"
)

# Amazon's unlocked fastboot interface uses the standard fastboot USB signature
# (Class FF / SubClass 42 / Prot 03) under Amazon's vendor id. Trona reports
# 1949:05e0 and onyx reports 1949:0580. Windows has no signed driver for
# either id, so fastboot lists nothing until a WinUSB driver is bound. The
# driver must publish Android's interface GUID, because fastboot.exe looks
# devices up by that GUID alone. 1.0.0.2 adds PID_0580 to the earlier 05e0
# package, so Windows treats it as an update.
FASTBOOT_PIDS = ("05E0", "0580")
FASTBOOT_INF = """; WinUSB function-driver INF for the Amazon unlocked fastboot interface.
; 1949:05e0 = trona (Fire HD 10, 11th gen), 1949:0580 = onyx (Fire HD 8, 10th gen).
; Windows ships no driver for the fastboot class (FF/42/03), and fastboot.exe
; only sees a device whose driver registers Android's interface GUID.
[Version]
Signature           = "$Windows NT$"
Class               = USBDevice
ClassGuid           = {88BAE032-5A81-49f0-BC3D-A4FF138216D6}
Provider            = %ManufacturerName%
CatalogFile         = fastboot-amzn.cat
DriverVer           = 12/19/2026,1.0.0.2
PnpLockdown         = 1

[Manufacturer]
%ManufacturerName%  = Standard,NTamd64

[Standard.NTamd64]
%DeviceNameTrona%  = USB_Install, USB\\VID_1949&PID_05E0
%DeviceNameOnyx%   = USB_Install, USB\\VID_1949&PID_0580

[USB_Install]
Include             = winusb.inf
Needs               = WINUSB.NT

[USB_Install.Services]
Include             = winusb.inf
Needs               = WINUSB.NT.Services

[USB_Install.HW]
AddReg              = Dev_AddReg

[Dev_AddReg]
HKR,,DeviceInterfaceGUIDs,0x10000,"{F72FE0D4-CBCB-407d-8814-9ED673D0DD6B}"

[Strings]
ManufacturerName    = "Local"
DeviceNameTrona     = "Android Fastboot (Amazon VID_1949 PID_05E0)"
DeviceNameOnyx      = "Android Fastboot (Amazon VID_1949 PID_0580)"
"""
FASTBOOT_CDF = """; Catalog definition for fastboot-amzn.inf, read by makecat.exe.
[CatalogHeader]
Name=fastboot-amzn.cat
ResultDir=.
PublicVersion=0x0000001
EncodingType=0x00010001
CATATTR1=0x10010001:OSAttr:2:10.0

[CatalogFiles]
<hash>fastboot-amzn.inf=fastboot-amzn.inf
"""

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
# The WinUSB fastboot package is usable only when the installed copy covers
# both Amazon fastboot ids (the old 1.0.0.1 package had only PID_05E0).
$fastboot = ''
$repo = Join-Path $env:WINDIR 'System32\DriverStore\FileRepository'
$pkgs = @(Get-ChildItem $repo -Directory -Filter 'fastboot-amzn.inf_*' -ErrorAction SilentlyContinue)
foreach ($pkg in $pkgs) {
    $text = Get-Content (Join-Path $pkg.FullName 'fastboot-amzn.inf') -Raw -ErrorAction SilentlyContinue
    if ($text -match 'PID_0580' -and $text -match 'PID_05E0') { $fastboot = 'ok' }
}
[pscustomobject]@{
    devices = $devices
    usbdk = [bool]$service
    store = $store
    libusb = (Test-Path $dll)
    fastboot = $fastboot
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
    fastboot_payload = ""
    if payload:
        try:
            data = json.loads(payload)
        except ValueError:
            data = {}
        devices = data.get("devices") or []
        store = str(data.get("store") or "").lower()
        usbdk = bool(data.get("usbdk"))
        libusb = bool(data.get("libusb"))
        fastboot_payload = str(data.get("fastboot") or "")

    adb = detect.find_tool("adb") is not None
    fastboot = detect.find_tool("fastboot") is not None
    bootloader_ok = ("tplink_winusb.inf" in store) or _device_ok(devices, "0BB4")
    mediatek_ok = ("cdc-acm.inf" in store) or _device_ok(devices, "0E8D")
    fastboot_winusb_ok = fastboot_payload == "ok"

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
            name="WinUSB fastboot driver (1949:05e0, 1949:0580)",
            ok=fastboot_winusb_ok,
            detail=(
                "installed"
                if fastboot_winusb_ok
                else "fastboot cannot see the tablet after the unlock without it"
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


def fastboot_interface_status() -> Optional[str]:
    """Windows' status for the unlocked fastboot interface, or None if absent.

    The amonet bootloader reports USB 1949:05e0 on trona and 1949:0580 on
    onyx, both with class FF / subclass 42 / protocol 03. Windows has no
    signed driver for that class, so a fresh PC shows the device with status
    "Error" (problem code 28) and `fastboot devices` stays empty.
    """
    if os.name != "nt":
        return None
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$d=Get-PnpDevice -PresentOnly | "
        "Where-Object { $_.InstanceId -match 'VID_1949&PID_(05E0|0580)' } | "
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


def fastboot_driver_problem(status: str) -> str:
    """The message for an unlocked fastboot interface Windows cannot use."""
    if status.upper() == "OK":
        return (
            "fastboot cannot see the tablet, although Windows has a driver bound "
            "to its fastboot interface (USB 1949:05e0 or 1949:0580).\n"
            "The driver probably does not publish Android's interface GUID. "
            "Run `rebirth doctor drivers --install` to replace it, then run this "
            "step again."
        )
    return (
        "The tablet is in fastboot, but Windows has no working driver for its "
        "fastboot interface (USB 1949:05e0 or 1949:0580), so fastboot cannot see "
        "it. This is a Windows driver problem, not a tablet problem.\n"
        "Run `rebirth doctor drivers --install` (Rebirth > Doctor > Install "
        "drivers). It installs a WinUSB driver for that interface and asks for "
        "Administrator once. Then run this step again."
    )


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
Write-Host "This installs Android platform-tools, three signed Windows drivers,"
Write-Host "the UsbDk filter driver, the libusb DLL and the WinUSB driver for the"
Write-Host "unlocked fastboot interface. It changes nothing else."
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
# WinUSB driver for the unlocked fastboot interface (1949:05e0 trona,
# 1949:0580 onyx). Windows ships no driver for the fastboot class
# (FF/42/03), and fastboot.exe finds devices only through Android's interface
# GUID, so this builds a small signed package, trusts its local signing
# certificate and adds the package to the driver store.
$fbdir = Join-Path $work "fbdrv"
New-Item -ItemType Directory -Force -Path $fbdir | Out-Null
$inf = Join-Path $fbdir "fastboot-amzn.inf"
$cdf = Join-Path $fbdir "fastboot-amzn.cdf"
$cat = Join-Path $fbdir "fastboot-amzn.cat"
Set-Content -Path $inf -Value @'
__FASTBOOT_INF__
'@ -Encoding ASCII
Set-Content -Path $cdf -Value @'
__FASTBOOT_CDF__
'@ -Encoding ASCII

function Find-KitTool([string]$Name) {
    foreach ($root in @('C:\Program Files (x86)\Windows Kits\10\bin',
                        'C:\Program Files\Windows Kits\10\bin')) {
        if (-not (Test-Path $root)) { continue }
        $hit = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName ("x64\" + $Name) } |
            Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($hit) { return $hit }
    }
    return $null
}

$makecatTool = Find-KitTool 'makecat.exe'
$signtoolTool = Find-KitTool 'signtool.exe'
if (-not $makecatTool -or -not $signtoolTool) {
    Write-Host "makecat or signtool is missing; installing the Windows SDK signing tools..."
    $sdk = Join-Path $work "winsdksetup.exe"
    if (Fetch '__WINSDK_SETUP_URL__' $sdk) {
        $hash = (Get-FileHash -Algorithm SHA256 $sdk).Hash.ToLower()
        if ($hash -eq '__WINSDK_SETUP_SHA256__') {
            $proc = Start-Process -FilePath $sdk -Wait -PassThru -ArgumentList @(
                '/features', 'OptionId.SigningTools', '/q', '/norestart', '/ceip', 'off')
            $makecatTool = Find-KitTool 'makecat.exe'
            $signtoolTool = Find-KitTool 'signtool.exe'
        }
    }
}

if (-not $makecatTool -or -not $signtoolTool) {
    Note "WinUSB fastboot driver (1949:05e0, 1949:0580)" $false "Windows SDK signing tools missing"
} else {
    $cert = Get-ChildItem Cert:\CurrentUser\My -ErrorAction SilentlyContinue |
        Where-Object { $_.Subject -eq 'CN=Local Fastboot WinUSB Signing' -and
                       $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) } |
        Select-Object -First 1
    if (-not $cert) {
        $cert = New-SelfSignedCertificate -Type CodeSigningCert `
            -Subject 'CN=Local Fastboot WinUSB Signing' `
            -CertStoreLocation Cert:\CurrentUser\My `
            -NotAfter (Get-Date).AddYears(2) `
            -KeyUsage DigitalSignature -KeyAlgorithm RSA -KeyLength 2048 `
            -KeyExportPolicy NonExportable -ErrorAction Stop
    }
    Push-Location $fbdir
    & $makecatTool -v $cdf | Out-Null
    Pop-Location
    if (-not (Test-Path $cat)) {
        Note "WinUSB fastboot driver (1949:05e0, 1949:0580)" $false "makecat failed"
    } else {
        & $signtoolTool sign /fd sha256 /sha1 $cert.Thumbprint $cat | Out-Null
        $cer = Join-Path $fbdir "signing-public.cer"
        Export-Certificate -Cert $cert -FilePath $cer -Force | Out-Null
        foreach ($storeName in 'Root', 'TrustedPublisher') {
            $loc = "Cert:\LocalMachine\$storeName"
            $already = Get-ChildItem $loc -ErrorAction SilentlyContinue |
                Where-Object { $_.Thumbprint -eq $cert.Thumbprint }
            if (-not $already) {
                Import-Certificate -FilePath $cer -CertStoreLocation $loc | Out-Null
            }
        }
        $out = & pnputil.exe /add-driver $inf /install 2>&1
        $fbok = ($LASTEXITCODE -eq 0)
        & pnputil.exe /scan-devices | Out-Null
        Note "WinUSB fastboot driver (1949:05e0, 1949:0580)" $fbok `
            $(if ($fbok) { "pnputil" } else { ($out | Select-Object -Last 1) })
    }
}

# 6 --------------------------------------------------------------------------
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
    for token, value in (
        ("__FASTBOOT_CAB__", FASTBOOT_CAB),
        ("__MEDIATEK_CAB__", MEDIATEK_CAB),
        ("__USBDK_MSI__", USBDK_MSI),
        ("__LIBUSB_7Z__", LIBUSB_7Z),
        ("__WINSDK_SETUP_URL__", WINSDK_SETUP_URL),
        ("__WINSDK_SETUP_SHA256__", WINSDK_SETUP_SHA256),
        ("__FASTBOOT_INF__", FASTBOOT_INF.strip("\n")),
        ("__FASTBOOT_CDF__", FASTBOOT_CDF.strip("\n")),
    ):
        setup = setup.replace(token, value)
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
