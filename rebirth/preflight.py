"""Check the host before a device is touched.

Nothing here changes the machine. Every missing piece comes with the exact command
that fixes it, per operating system.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from dataclasses import dataclass
from typing import List, Optional

from . import detect
from .state import data_dir

HARD_REQUIREMENTS = frozenset({"python", "adb", "fastboot", "assets"})


@dataclass
class ToolCheck:
    key: str
    name: str
    ok: bool
    version: str
    install: str
    note: str = ""
    required: bool = True


def is_admin() -> bool:
    if os.name == "nt":
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    try:
        return os.geteuid() == 0
    except AttributeError:
        return False


def _os_install(windows: str, macos: str, linux: str) -> str:
    if os.name == "nt":
        return windows
    if sys.platform == "darwin":
        return macos
    return linux


def install_tool_command(key: str):
    """Return the host package-manager command for a missing tool, or None.

    Windows uses winget. macOS uses Homebrew when it is installed. Linux has
    several package managers, so this returns None and the install hint names
    the command the person should run by hand.
    """
    if key not in ("adb", "fastboot", "uv"):
        return None
    if os.name == "nt":
        winget = shutil.which("winget")
        if not winget:
            return None
        package = "astral-sh.uv" if key == "uv" else "Google.PlatformTools"
        return [
            winget,
            "install",
            "--id",
            package,
            "-e",
            "--accept-source-agreements",
            "--accept-package-agreements",
        ]
    if sys.platform == "darwin":
        brew = shutil.which("brew") or next(
            (
                path
                for path in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew")
                if os.path.isfile(path)
            ),
            None,
        )
        if not brew:
            return None
        if key == "uv":
            return [brew, "install", "uv"]
        return [brew, "install", "--cask", "android-platform-tools"]
    return None


def install_tool_name(key: str) -> str:
    """Name the installer shown in prompts for this host."""
    if os.name == "nt":
        return "winget"
    if sys.platform == "darwin":
        return "Homebrew"
    return "your package manager"


def install_uv_hint() -> str:
    """Short command that installs uv on this operating system."""
    return _os_install(
        "winget install astral-sh.uv",
        "brew install uv",
        "curl -LsSf https://astral.sh/uv/install.sh | sh",
    )


def check_python() -> ToolCheck:
    version = "%d.%d.%d" % sys.version_info[:3]
    return ToolCheck(
        key="python",
        name="Python",
        ok=sys.version_info >= (3, 8),
        version=version,
        install="Python 3.8 or newer.",
        required=True,
    )


def check_adb() -> ToolCheck:
    path = detect.find_tool("adb")
    version = detect.tool_version("adb") if path else ""
    return ToolCheck(
        key="adb",
        name="adb",
        ok=path is not None,
        version=version or (path or ""),
        install=_os_install(
            "winget install Google.PlatformTools",
            "brew install --cask android-platform-tools",
            "sudo apt install android-tools-adb",
        ),
        note="Android platform-tools. Used to read firmware and to verify TWRP.",
    )


def check_fastboot() -> ToolCheck:
    path = detect.find_tool("fastboot")
    version = detect.tool_version("fastboot") if path else ""
    return ToolCheck(
        key="fastboot",
        name="fastboot",
        ok=path is not None,
        version=version or (path or ""),
        install=_os_install(
            "winget install Google.PlatformTools",
            "brew install --cask android-platform-tools",
            "sudo apt install android-tools-fastboot",
        ),
        note="Talks to the bootloader. fastbrick also ships its own copy.",
    )


def check_uv() -> ToolCheck:
    # A desktop app does not get the shell PATH, so check the folders uv
    # installs into as well as PATH.
    path = detect.find_tool("uv")
    version = ""
    if path:
        code, out, err = detect.run([path, "--version"])
        version = (out or err).strip().splitlines()[0] if (out or err).strip() else ""
    return ToolCheck(
        key="uv",
        name="uv",
        ok=path is not None,
        version=version or ("not found" if not path else ""),
        install=_os_install(
            "winget install astral-sh.uv   (or: py -3 -m pip install --user uv)",
            "brew install uv",
            "curl -LsSf https://astral.sh/uv/install.sh | sh",
        ),
        note="Runs firebreak for the Echo routes without a manual install.",
    )


def check_firebreak() -> ToolCheck:
    spec = importlib.util.find_spec("firebreak")
    return ToolCheck(
        key="firebreak",
        name="firebreak",
        ok=spec is not None,
        version="installed" if spec else "not installed (uvx can run it on demand)",
        install=_os_install(
            "py -3 -m pip install --user firebreak",
            "python3 -m pip install --user firebreak",
            "python3 -m pip install --user firebreak",
        ),
        note="Fallback runner when uv is unavailable.",
        required=False,
    )


def check_powershell() -> ToolCheck:
    if os.name != "nt":
        return ToolCheck(
            key="powershell",
            name="PowerShell",
            ok=True,
            version="not needed",
            install="",
            required=False,
        )
    path = shutil.which("powershell.exe") or shutil.which("pwsh")
    return ToolCheck(
        key="powershell",
        name="PowerShell",
        ok=path is not None,
        version=path or "not found",
        install="Windows PowerShell ships with Windows.",
        note="Used to read USB devices and to run firebreak's driver setup.",
        required=False,
    )


def check_drivers() -> ToolCheck:
    if os.name != "nt":
        return ToolCheck(
            key="drivers",
            name="USB drivers",
            ok=True,
            version="not needed on this OS",
            install="",
            required=False,
        )
    from . import drivers

    pieces = drivers.status()
    bad = [piece for piece in pieces if not piece.ok]
    if not pieces:
        detail = "could not read the driver store"
    elif bad:
        detail = "missing: " + ", ".join(piece.name for piece in bad)
    else:
        detail = "all installed"
    return ToolCheck(
        key="drivers",
        name="Windows USB drivers",
        ok=bool(pieces) and not bad,
        version=detail,
        install="rebirth doctor drivers --install",
        note="Bootloader, MediaTek VCOM, fastboot WinUSB, UsbDk and libusb.",
        required=False,
    )


def check_assets() -> ToolCheck:
    directory = os.path.join(data_dir(), "assets")
    try:
        os.makedirs(directory, exist_ok=True)
        probe = os.path.join(directory, ".write-test")
        with open(probe, "w") as handle:
            handle.write("ok")
        os.remove(probe)
        writable = True
    except OSError:
        writable = False
    return ToolCheck(
        key="assets",
        name="Workspace",
        ok=writable,
        version=directory,
        install="Set REBIRTH_HOME to a writable folder.",
        note="ZIPs, ROMs and logs live here.",
    )


def refresh_path() -> None:
    """Pick up tools installed while this process is already running.

    Windows does not update a running process's PATH when winget (or uv's
    installer) drops a new shim, so a successful install can still look missing
    until the app is restarted. Add the two folders those installers use.
    """
    if os.name != "nt":
        return
    local = os.environ.get("LOCALAPPDATA", "")
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(local, "Microsoft", "WinGet", "Links"),
        os.path.join(home, ".local", "bin"),
    ]
    parts = [part for part in os.environ.get("PATH", "").split(os.pathsep) if part]
    for candidate in candidates:
        if os.path.isdir(candidate) and candidate not in parts:
            parts.insert(0, candidate)
    os.environ["PATH"] = os.pathsep.join(parts)


def checks() -> List[ToolCheck]:
    refresh_path()
    return [
        check_python(),
        check_adb(),
        check_fastboot(),
        check_uv(),
        check_firebreak(),
        check_powershell(),
        check_drivers(),
        check_assets(),
    ]


def requirements_for(device: str, option: str) -> List[ToolCheck]:
    """Only the checks that matter for this device and target."""
    all_checks = {check.key: check for check in checks()}
    if device == "kindle":
        # A Kindle is a mounted drive: adb, fastboot and USB drivers are not
        # part of the jailbreak at all.
        keys = ["python", "assets"]
    else:
        keys = ["python", "adb", "fastboot", "assets"]
        if device in ("biscuit", "radar", "donut"):
            keys.append("uv")
        if os.name == "nt":
            keys.append("powershell")
            keys.append("drivers")
    return [all_checks[key] for key in keys if key in all_checks]


def missing(required: List[ToolCheck]) -> List[ToolCheck]:
    return [check for check in required if not check.ok and check.required]


def windows_driver_notes() -> str:
    return (
        "Windows needs a USB driver for each mode the Echo appears in.\n"
        "\n"
        "  adb / TWRP       Install Amazon's Kindle Fire driver, or Google's USB\n"
        "                   driver: https://developer.amazon.com/docs/fire-tablets/\n"
        "                   connecting-adb-to-device.html\n"
        "\n"
        "  fastboot         firebreak's README installs 'Android Bootloader\n"
        "                   Interface' (0bb4:0c01) from the Microsoft Update\n"
        "                   Catalog. fastbrick's ZIP also carries its own fastboot.\n"
        "\n"
        "  MediaTek BROM    The Dot 2's bootrom shows up as 0e8d:0003. Without\n"
        "                   MediaTek's VCOM driver (cdc-acm.inf, 'MediaTek USB\n"
        "                   Port') Windows calls it an unknown device. firebreak's\n"
        "                   setup block installs it with pnputil.\n"
        "\n"
        "Run `rebirth doctor drivers` for the full copy-paste block."
    )


def print_report() -> None:
    from . import ui

    ui.section("Host check")
    rows = []
    for check in checks():
        rows.append(
            [
                "OK" if check.ok else ("missing" if check.required else "optional"),
                check.name,
                check.version[:56],
            ]
        )
    ui.table(["", "Tool", "Version / path"], rows)
    ui.blank()
    if is_admin():
        ui.ok("Running elevated (administrator).")
    elif os.name == "nt":
        ui.warning(
            "Not elevated. Driver installs and firebreak's Windows setup need an "
            "Administrator PowerShell."
        )
    for check in checks():
        if not check.ok and check.install:
            ui.info("%s: %s" % (check.name, check.install))
    if os.name == "nt":
        ui.blank()
        ui.info("Workspace: %s" % os.path.join(data_dir(), "assets"))
        ui.para(
            "Drivers are the most common Windows blocker. Details are in "
            "docs/WINDOWS.md; `rebirth doctor drivers` prints the block."
        )


def print_drivers() -> None:
    from . import drivers, ui

    drivers.print_status()
    ui.blank()
    ui.section("What each piece is for")
    ui.preformatted(windows_driver_notes(), indent=2)
    ui.blank()
    ui.para(
        "`rebirth doctor drivers --install` runs the whole setup: platform-tools, "
        "the two signed driver packages, UsbDk and libusb. The manual block is "
        "still in docs/WINDOWS.md for anyone who prefers to run it by hand."
    )
