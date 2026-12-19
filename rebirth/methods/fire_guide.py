"""Fire devices whose bootloader unlock needs the Linux BootROM scripts.

These models have public unlocks whose flashing stage runs amonet/kamakiri
`bootrom-step.sh` on Linux. For sheldon (Fire TV Stick Lite / 3rd gen) and
mantis (Fire TV Stick 4K 1st gen) the GhostLock preloader downgrade runs on
Windows first; tank (Fire TV Stick 2nd gen), the micro-USB Fire 7 models (ford,
austin, mustang) and the legacy Fire tablets need the BootROM scripts too.

On Windows Rebirth runs the packaged BootROM stage in WSL 2 and shares the USB
device with WSL through usbipd-win. It copies the unpacked package into WSL,
runs `bootrom-step.sh` and `fastboot-step.sh` in a console, then detaches the
device so Windows can see TWRP. If WSL 2 or usbipd-win is missing, or the model
has no standard packaged script, the step still shows the exact Linux live USB
fallback. The rest of the plan installs LineageOS in TWRP.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple

from .. import detect, downloads, ui
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from ..shellquote import device_name, quote
from ..state import serial_token
from . import wsl_bootrom
from .packages import Package, find_file, prepare_package, script_command

FIREISO_PAGE = "https://github.com/amonet-kamakiri/fireiso/releases"
ADB_STATES = ("device", "recovery")
_VERSION = re.compile(r"(\d+\.\d+\.\d+(?:\.\d+)?)")


# --------------------------------------------------------------------------- adb
def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _run(args: List[str], timeout: int = 30):
    return detect.run([_adb()] + list(args), timeout=timeout)


def _devices() -> List[Tuple[str, str]]:
    _code, out, _err = _run(["devices"], timeout=15)
    found: List[Tuple[str, str]] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("List", "*")):
            found.append((parts[0], parts[1]))
    return found


def _serial(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> str:
    found = [(serial, state) for serial, state in _devices() if state in states]
    if ctx.serial:
        return next((serial for serial, _state in found if serial == ctx.serial), "")
    return found[0][0] if len(found) == 1 else ""


def _serial_args(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> List[str]:
    serial = serial_token(_serial(ctx, states))
    return ["-s", serial] if serial else []


def _shell(ctx: Context, *args: str, timeout: int = 30):
    return _run(_serial_args(ctx) + ["shell"] + list(args), timeout=timeout)


def _props(ctx: Context) -> Dict[str, str]:
    code, out, _err = _shell(ctx, "getprop", timeout=20)
    props: Dict[str, str] = {}
    if code != 0:
        return props
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("[") and "]: [" in line and line.endswith("]"):
            name, value = line[1:-1].split("]: [", 1)
            props[name] = value
    return props


def _key(version: str) -> Tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())


def _compare(left: str, right: str) -> int:
    a, b = _key(left), _key(right)
    for index in range(max(len(a), len(b))):
        first = a[index] if index < len(a) else 0
        second = b[index] if index < len(b) else 0
        if first != second:
            return (first > second) - (first < second)
    return 0


def fire_os_version(props: Dict[str, str]) -> str:
    name = props.get("ro.build.version.name", "")
    match = _VERSION.search(name or "")
    if match:
        return match.group(1)
    match = _VERSION.search(props.get("ro.build.version.incremental", "") or "")
    return match.group(1) if match else ""


# ----------------------------------------------------------------------- profile
@dataclass(frozen=True)
class GuideProfile:
    """One Linux-assisted Fire model: names, pages, Windows prep and notes."""

    codename: str
    name: str
    products: Tuple[str, ...]
    models: Tuple[str, ...]
    unlock_page: str
    lineage_page: str
    lineage_name: str
    ghostlock_pattern: str = ""
    ghostlock_needles: Tuple[str, ...] = ()
    # Automatic package and ROM download metadata. The app fetches the archives
    # and checks their hashes; no step asks the user to download a file.
    ghostlock_filename: str = ""
    ghostlock_url: str = ""
    ghostlock_sha256: str = ""
    unlock_filename: str = ""
    unlock_url: str = ""
    # Some XDA attachments are also pinned in the Internet Archive. Rebirth
    # tries the direct URL first and the archived copy if the forum blocks it.
    unlock_fallback_url: str = ""
    unlock_sha256: str = ""
    unlock_marker: str = "bootrom-step.sh"
    rom_repo: str = "amazon-oss/releases"
    rom_pattern: str = ""
    rom_tag_prefix: str = ""
    rom_label: str = ""
    # Free-standing ROMs (Google Drive or a project page) have a fixed URL and
    # file name instead of a GitHub release feed.
    rom_url: str = ""
    rom_filename: str = ""
    # Optional extra ZIP from the same release feed, installed before the ROM
    # (sheldon needs its tz firmware on the first install).
    rom_pre_repo: str = "amazon-oss/releases"
    rom_pre_pattern: str = ""
    rom_pre_tag_prefix: str = ""
    rom_pre_label: str = ""
    firmware_floor: str = ""
    firmware_ceiling: str = ""
    firmware_note: str = ""
    linux_steps: str = ""
    hardware_note: str = ""
    lineage_steps: str = ""
    unbrick: str = ""
    fire_os_major: int = 0
    extras: Tuple[str, ...] = ()


PROFILES: Dict[str, GuideProfile] = {
    "sheldon": GuideProfile(
        codename="sheldon",
        name="Fire TV Stick Lite / Fire TV Stick (3rd gen)",
        products=("sheldon", "sheldonp"),
        models=("AFTSS", "AFTSSS"),
        unlock_page=(
            "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-3-and-fire-tv-stick-lite-sheldon-p.4410297/"
        ),
        lineage_page="https://xdaforums.com/t/rom-unofficial-13-lineageos-20-for-fire-tv-stick-lite-3rd-gen-sheldon-p.4792510",
        lineage_name="LineageOS 20 (Android 13)",
        ghostlock_pattern="ghostlock-sheldon-*.zip",
        ghostlock_needles=("ghostlock", "sheldon"),
        firmware_ceiling="7.7.1.7",
        firmware_note=(
            "Fire OS 7.2.7.3 and newer need the GhostLock preloader downgrade "
            "first; older builds can skip the GhostLock steps and run kamakiri "
            "directly. GhostLock supports 7.2.3.4 through 7.7.1.7."
        ),
        linux_steps=(
            "Boot a Linux live USB (FireISO has the patched kernel: %s). Stop "
            "ModemManager (`sudo systemctl stop ModemManager`). From the "
            "kamakiri-sheldon folder run `sudo ./bootrom-step.sh`, then "
            "`./fastboot-step.sh`. No case opening is needed on this stick."
            % FIREISO_PAGE
        ),
        hardware_note=(
            "If bootrom-step stops at `Recheck rpmb`, the thread uses "
            "`rpmb-sheldon-v2.zip` from the GhostLock thread page 2."
        ),
        lineage_steps=(
            "Rebirth downloads the newest LineageOS 20 build from "
            "amazon-oss/releases and sheldon-tz-PS7669.zip, then installs the tz "
            "ZIP first (it is required on the first install) and the LineageOS "
            "ZIP. /e/OS T 4.1 is an alternative from the same guide. LineageOS "
            "21+ is not offered: the stick has 1 GB RAM."
        ),
        unbrick=(
            "Unbricking sheldon needs the same BootROM tools "
            "(bootrom-step.sh). A WSL or Linux host can run them, but Rebirth "
            "has no automatic unbrick target."
        ),
        fire_os_major=7,
    ),
    "mantis": GuideProfile(
        codename="mantis",
        name="Fire TV Stick 4K (1st gen)",
        products=("mantis",),
        models=("AFTMM",),
        unlock_page="https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-mantis.3978459/",
        lineage_page="https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-tv-stick-4k-mantis.4705783",
        lineage_name="LineageOS 14.1 (Android 7.1.2)",
        ghostlock_pattern="ghostlock-mantis-*.zip",
        ghostlock_needles=("ghostlock", "mantis"),
        firmware_ceiling="6.7.1.1",
        firmware_note=(
            "Sticks with Fire OS below 6.2.8.7 can run kamakiri directly. On "
            "6.7.1.1 and newer the preloader needs the GhostLock downgrade "
            "first (Windows root.bat + downgrade.bat)."
        ),
        linux_steps=(
            "Open the stick and unclip the heatshield on the side without the "
            "antennas. Boot FireISO or another Linux with a patched kernel "
            "(%s), run `sudo ./bootrom-step.sh`, short CLK (easier) or DAT0 to "
            "shield ground while plugging USB in, release on the prompt, then "
            "run `./fastboot-step.sh` for TWRP." % FIREISO_PAGE
        ),
        hardware_note=(
            "Sticks whose serial contains VM190 or higher have the BootROM "
            "download mode fused off and cannot use kamakiri."
        ),
        lineage_steps=(
            "Rebirth downloads the newest LineageOS 14.1 build for mantis from "
            "the project's GitHub releases and installs it in TWRP. Known gaps: "
            "HDR, Dolby E-AC-3, Alexa voice search, SELinux permissive. "
            "Unlocking drops Widevine to L3 (SD Netflix/Prime)."
        ),
        unbrick="Unbricking mantis needs a Linux live USB and the same BootROM scripts.",
        fire_os_major=6,
    ),
    "tank": GuideProfile(
        codename="tank",
        name="Fire TV Stick (2nd gen)",
        products=("tank",),
        models=("AFTT",),
        unlock_page="https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-2nd-gen-tank.3907002/",
        lineage_page="https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-tv-stick-2nd-gen-tank.4808133",
        lineage_name="LineageOS 14.1 (Android 7.1.2)",
        linux_steps=(
            "Open the stick and short CLK to shield ground while plugging USB "
            "in. On a Linux live USB (%s) run `sudo ./bootrom-step.sh` from "
            "amonet-tank-v1.2.2, then `./fastboot-step.sh` to reach TWRP. "
            "Before starting, stop ModemManager and install python3-serial."
            % FIREISO_PAGE
        ),
        hardware_note=(
            "Sticks made December 2019 or later have the BootROM download mode "
            "disabled and cannot be unlocked."
        ),
        lineage_steps=(
            "Rebirth downloads the newest LineageOS 14.1 build for tank from "
            "amazon-oss/releases and installs it in TWRP. Netflix and Dolby do "
            "not work according to the thread; the older LineageOS 12.1 route "
            "also exists."
        ),
        unbrick="Unbricking tank needs the same BootROM scripts on Linux or WSL.",
        fire_os_major=5,
    ),
    "ford": GuideProfile(
        codename="ford",
        name="Fire 7 (5th gen, 2015)",
        products=("ford",),
        models=("KFFOWI",),
        unlock_page="https://xdaforums.com/t/unlock-root-twrp-unbrick-downgrade-fire-7-ford-and-austin.3899860",
        lineage_page="https://xdaforums.com/t/rom-unlocked-ford-austin-lineage-14-1-21-jun-2023.3962457",
        lineage_name="LineageOS 14.1 (Android 7.1.2)",
        linux_steps=(
            "On a Linux live USB (%s) run `sudo ./bootrom-step.sh` from "
            "amonet-ford-v1.4.1, then `./fastboot-step.sh` for TWRP. If the "
            "preloader is Fire OS 5.3.2 or older, hold the left volume button "
            "while plugging USB in. Newer firmware needs the back opened and a "
            "pin shorted to ground; the thread has photos. A 5th-gen-only "
            "software path downgrades to Fire OS 5.0.1 over adb first."
            % FIREISO_PAGE
        ),
        hardware_note="VMs do not work for the BootROM handshake: boot a real Linux live USB.",
        lineage_steps=(
            "Rebirth downloads LineageOS 14.1 (June 2023 build) and installs it "
            "in TWRP. LineageOS 12.1 is older; an 18.1 Go build for ford is "
            "experimental and needs a repartitioner. Only flash boot and recovery "
            "from TWRP. 1 GB RAM: keep apps light."
        ),
        unbrick=(
            "The same thread has the downgrade/unbrick steps, and "
            "`sudo ./stock-recovery.sh` returns to Amazon recovery for a "
            "sideload."
        ),
        fire_os_major=5,
    ),
    "austin": GuideProfile(
        codename="austin",
        name="Fire 7 (7th gen, 2017)",
        products=("austin",),
        models=("KFAUWI",),
        unlock_page="https://xdaforums.com/t/unlock-root-twrp-unbrick-downgrade-fire-7-ford-and-austin.3899860",
        lineage_page="https://xdaforums.com/t/rom-unlocked-ford-austin-lineage-14-1-21-jun-2023.3962457",
        lineage_name="LineageOS 14.1 (Android 7.1.2)",
        linux_steps=(
            "Open the tablet, short a motherboard pin to ground, plug USB into "
            "a Linux live USB (%s), and run `sudo ./bootrom-step.sh` from "
            "amonet-austin-v1.4.1, then `./fastboot-step.sh` for TWRP."
            % FIREISO_PAGE
        ),
        hardware_note="The thread has pin photos; VMs do not work for the BootROM handshake.",
        lineage_steps=(
            "Rebirth downloads LineageOS 14.1 (June 2023 build) for austin and "
            "installs it in TWRP. LineageOS 12.1 is older. Only flash boot and "
            "recovery from TWRP. 1 GB RAM: keep apps light."
        ),
        unbrick="The same thread and `sudo ./stock-recovery.sh` restore stock recovery.",
        fire_os_major=5,
    ),
    "mustang": GuideProfile(
        codename="mustang",
        name="Fire 7 (9th gen, 2019)",
        products=("mustang",),
        models=("KFMUWI",),
        unlock_page="https://xdaforums.com/t/fire-7-2019-mustang-unbrick-downgrade-unlock-root.3944365",
        lineage_page="https://xdaforums.com/t/rom-17-unofficial-lineageos-24-0-for-amazon-fire-7-2019-mustang.4812152",
        lineage_name="LineageOS 24.0 (Android 17)",
        linux_steps=(
            "On Fire OS 6.3.1.2 (build 0002517050244) or older, first run "
            "mtk-su for temporary root, `dd` the first bytes of mmcblk0boot0 "
            "as the thread says, and reboot. On newer builds, open the back and "
            "short the testpoint/capacitor to the shield. Then, on a Linux live "
            "USB (%s), run `sudo ./bootrom-step.sh` and `./fastboot-step.sh` "
            "from amonet-mustang for TWRP." % FIREISO_PAGE
        ),
        hardware_note=(
            "Do not install Fire OS 7 on mustang; reports say it breaks "
            "amonet. Do not use a VM: the thread says to use a live USB."
        ),
        lineage_steps=(
            "Rebirth downloads the newest LineageOS 24.0 build for mustang from "
            "the project's GitHub releases and installs it in TWRP. Older 14.1 "
            "and 16.0 builds are also on the ROM thread."
        ),
        unbrick="Bricked units follow the same amonet thread as-is; Linux is required.",
        fire_os_major=5,
    ),
}


# ---------------------------------------------------------------------------
# Profiles added with the wider device catalogue. All of these are Linux or
# manual routes: fire_guide checks the model and build over adb, then gives
# the exact steps from each upstream thread. No Windows automation is claimed
# where none exists.

def _extra(
    codename: str,
    name: str,
    products: Tuple[str, ...],
    models: Tuple[str, ...],
    page: str,
    linux_steps: str,
    hardware_note: str,
    lineage_name: str = "Custom ROM from the thread",
    lineage_steps: str = "",
    firmware_note: str = "",
    ceiling: str = "",
    fire_os_major: int = 0,
) -> GuideProfile:
    return GuideProfile(
        codename=codename,
        name=name,
        products=products,
        models=models,
        unlock_page=page,
        lineage_page=page,
        lineage_name=lineage_name,
        firmware_note=firmware_note,
        firmware_ceiling=ceiling,
        linux_steps=linux_steps,
        hardware_note=hardware_note,
        lineage_steps=lineage_steps or (
            "Download the ROM builds linked in the thread and install the ZIP "
            "in TWRP. Flash only the build made for this exact model."
        ),
        unbrick=(
            "Unbricking uses the same BootROM scripts from the thread on Linux "
            "or WSL; Rebirth has no automatic unbrick target."
        ),
        fire_os_major=fire_os_major,
    )


def _legacy_amonet_profile(
    codename: str, name: str, model: str, package: str, page: str, note: str = ""
) -> GuideProfile:
    return _extra(
        codename,
        name,
        (codename,),
        (model,),
        page,
        "On a Linux live USB (%s) unpack %s and run `sudo ./bootrom-step.sh` "
        "from its folder. Follow the thread for the key hold or test-point "
        "short while plugging USB in, then run `./fastboot-step.sh` to install "
        "TWRP. %s" % (FIREISO_PAGE, package, note),
        "A wrong package or an interrupted BootROM write can brick the tablet. "
        "Use only %s from the thread." % package,
        lineage_name="LineageOS / legacy ROMs from the thread",
        fire_os_major=5,
    )


PROFILES.update(
    {
        profile.codename: profile
        for profile in (
            _legacy_amonet_profile(
                "ariel", "Fire HD 6 (4th gen, 2014)", "KFARWI", "amonet-ariel",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/",
            ),
            _legacy_amonet_profile(
                "aston", "Fire HD 7 (4th gen, 2014)", "KFASWI", "amonet-ariel",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/",
            ),
            _legacy_amonet_profile(
                "memphis", "Fire HD 8 (5th gen, 2015)", "KFMEWI", "amonet-thempis",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-10-2015-thebes-and-memphis.4680312",
            ),
            _legacy_amonet_profile(
                "thebes", "Fire HD 10 (5th gen, 2015)", "KFTBWI", "amonet-thempis",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-10-2015-thebes-and-memphis.4680312",
            ),
            _legacy_amonet_profile(
                "giza", "Fire HD 8 (6th gen, 2016)", "KFGIWI", "amonet-giza",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2016-giza.4303443",
            ),
            _legacy_amonet_profile(
                "douglas", "Fire HD 8 (7th gen, 2017)", "KFDOWI", "amonet-douglas",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2017-douglas.3962846/",
            ),
            _legacy_amonet_profile(
                "suez", "Fire HD 10 (7th gen, 2017)", "KFSUWI", "amonet-suez",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-10-2017-suez.3913639",
            ),
            _legacy_amonet_profile(
                "karnak", "Fire HD 8 (8th gen, 2018)", "KFKAWI", "amonet-karnak",
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2018-karnak-amonet-3.3963496",
                "On Fire OS 6.3.1.2 mtk-su can give temporary root first; the thread has that shortcut.",
            ),
            _extra(
                "athena", "Echo Show 8 (2nd gen, 2021)", ("athena",), ("A8H3N2",),
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-2nd-gen-2021-athena.4804958/",
                "saiyaku-athena v1.1.1 uses the serial port pads TP103 (TX) and "
                "TP104 (RX). Follow the thread's photos to open the Show and "
                "connect a 3.3V USB-serial adapter, run the Linux tool for the "
                "matching build profile (7561-7574), then let it write TWRP. "
                "Thread: " + "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-2nd-gen-2021-athena.4804958/",
                "Opening the Show and probing pads can damage it. Check the pad "
                "map in the thread before touching anything.",
                "/ LineageOS builds linked from the thread",
                fire_os_major=6,
            ),
            _extra(
                "cupcake", "Echo Input (2018)", ("cupcake",), ("C1125P",),
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-input-2018-cupcake.4797603/",
                "On a Linux live USB (%s) unpack kamakiri-cupcake-v1.0.0 and run "
                "`sudo ./bootrom-step.sh`, then `./fastboot-step.sh` for TWRP. "
                "No soldering is needed on this model. Thread: "
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-input-2018-cupcake.4797603/" % FIREISO_PAGE,
                "Keep the Echo Input offline until the unlock is done.",
                fire_os_major=5,
            ),
            _extra(
                "brownie", "Echo Dot (4th gen, 2020)", ("brownie",), ("B7W64E",),
                "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md",
                "This is a community route only (one confirmed unit). Open the Dot "
                "and solder wires to the USB test pads shown in the fork's "
                "devices.md, then use Gamer92000's firebreak fork: `unlock "
                "--device brownie`. Thread: "
                "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md",
                "Micro-soldering can destroy the Dot. The route is community-supported, not vendor-tested.",
                fire_os_major=6,
            ),
            _extra(
                "cannoli", "Echo Dot (5th gen, 2022)", ("cannoli",), ("C2N6L4",),
                "https://github.com/bboe/firebreak",
                "Open the Dot and solder wires to the USB pads shown in the "
                "firebreak README and Pinna docs. The bl2-cannoli v1.0.0 route "
                "bypasses the U-Boot FIT check (CVE-2026-46728). Follow the "
                "`unlock --device cannoli` steps from firebreak. Thread: "
                "https://github.com/bboe/firebreak",
                "Micro-soldering and a new community exploit: a failed run can brick the Dot.",
                fire_os_major=6,
            ),
            _extra(
                "laser", "Echo (4th gen, 2020)", ("laser",), ("L4S3RE",),
                "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md",
                "Use Gamer92000's firebreak fork: `unlock --device laser` "
                "RAM-boots an access loader and writes rooted slot B. Follow the "
                "fork's docs for the exact steps. Thread: "
                "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md",
                "Community-supported route; check the fork's notes before starting.",
                fire_os_major=6,
            ),
            _extra(
                "bueller", "Fire TV (1st gen, 2014)", ("bueller",), ("AFTB",),
                "https://xdaforums.com/t/firetv-1-bueller-full-bootloader-unlock.3031867",
                "cuber (CVE-2014-0973) only works on firmware 51.1.0.2 or older. "
                "Follow the bueller thread's cuber steps and fastboot commands. "
                "Thread: https://xdaforums.com/t/firetv-1-bueller-full-bootloader-unlock.3031867",
                "A newer firmware closes cuber. Do not try it on a newer box.",
                ceiling="51.1.0.2",
                fire_os_major=3,
            ),
            _extra(
                "sloane", "Fire TV (2nd gen, 2015)", ("sloane",), ("AFTS",),
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2-sloane.4222331/",
                "On a Linux live USB (%s) run `sudo ./bootrom-step.sh` from "
                "amonet-sloane, then `./fastboot-step.sh` for TWRP. Amazon never "
                "patched this route. Thread: "
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2-sloane.4222331/" % FIREISO_PAGE,
                "Open the box and follow the thread for the entry gesture.",
                fire_os_major=5,
            ),
            _extra(
                "needle", "Fire TV (3rd gen, 2017)", ("needle",), ("AFTN",),
                "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
                "firefu works only on Fire OS 6.2.5.8 or older. Follow the "
                "firefu thread's USB steps. Thread: "
                "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
                "Firmware newer than 6.2.5.8 patches firefu.",
                ceiling="6.2.5.8",
                fire_os_major=6,
            ),
            _extra(
                "stark", "Fire TV Cube (1st gen, 2018)", ("stark",), ("AFTA",),
                "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
                "firefu works only on Fire OS 6.2.5.8 or older. Follow the "
                "firefu thread's USB steps. Thread: "
                "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
                "Firmware newer than 6.2.5.8 patches firefu.",
                ceiling="6.2.5.8",
                fire_os_major=6,
            ),
            _extra(
                "raven", "Fire TV Cube (2nd gen, 2019)", ("raven",), ("AFTR",),
                "https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2nd-gen-cube-raven-ps7242.4445971/",
                "Up to PS7292 use amonet-raven on Linux: run `sudo "
                "./bootrom-step.sh`, then `./fastboot-step.sh` for TWRP. On newer "
                "builds (PS7713) use the GhostLock temp-root port from "
                "https://xdaforums.com/t/temp-root-firetv-3rd-gen-cube-gazelle-ps7715-2nd-gen-cube-raven-ps7713.4799743/",
                "A wrong preloader write can brick the Cube; unbricking needs Linux.",
                fire_os_major=7,
            ),
            _extra(
                "gazelle", "Fire TV Cube (3rd gen, 2022)", ("gazelle",), ("AFTGAZL",),
                "https://xdaforums.com/t/unlock-magisk-twrp-firetv-3nd-gen-cube-gazelle-ps7717.4800530/",
                "Download gazelle_unlock v1.2 from the thread. With ADB debugging "
                "on, run gazl_ghostlock for a temporary root shell, then "
                "gazl_unlock.sh to write TWRP and Magisk and enable unrestricted "
                "fastboot. Supported up to PS7717. Thread: "
                "https://xdaforums.com/t/unlock-magisk-twrp-firetv-3nd-gen-cube-gazelle-ps7717.4800530/",
                "Firmware newer than PS7717 is not supported. Keep the cable connected.",
                ceiling="7.7.1.7",
                fire_os_major=7,
            ),
            _extra(
                "thor", "Fire HDX 7 (3rd gen, 2013)", ("thor",), ("KFTHWI", "KFTHWA"),
                "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
                "Legacy Qualcomm aboot unlock: root on 3.2.8 and older with "
                "towelroot (4.x needs 4.5.2), then follow the HDX thread's "
                "fastboot/aboot commands. Thread: "
                "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
                "Old-firmware only. A bad aboot write bricks the tablet.",
                fire_os_major=4,
            ),
            _extra(
                "apollo", "Fire HDX 8.9 (3rd gen, 2013)", ("apollo",), ("KFAPWI", "KFAPWA"),
                "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
                "Legacy Qualcomm aboot unlock: root on 3.2.8 and older with "
                "towelroot (4.x needs 4.5.2), then follow the HDX thread's "
                "fastboot/aboot commands. Thread: "
                "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
                "Old-firmware only. A bad aboot write bricks the tablet.",
                fire_os_major=4,
            ),
        )
    }
)


# Downloads for the guided devices. Each URL is the release file from the
# model's own thread or the amazon-oss release feed; the SHA-256 was computed
# from the downloaded archive so a changed or truncated file is refused.
_GUIDE_META = {
    "sheldon": {
        "ghostlock_filename": "ghostlock-sheldon-v1.2.0.zip",
        "ghostlock_url": "https://xdaforums.com/attachments/ghostlock-sheldon-v1-2-0-zip.6404196/",
        "ghostlock_sha256": "7e4b092d3e73ac50675a67c754a4d3f6829ff29668dd428e790415b2c5d778b4",
        "unlock_filename": "kamakiri-sheldon-v1.0.zip",
        "unlock_url": "https://xdaforums.com/attachments/kamakiri-sheldon-1-0-zip.5551015/",
        "unlock_sha256": "1b07161d9f894935e5918a9b8f9a230f67b9487e9863c242e758338e8c6c5784",
        "rom_pattern": "lineage-*-sheldon*.zip",
        "rom_tag_prefix": "lineage-20-sheldon-",
        "rom_label": "LineageOS 20 for sheldon",
        "rom_pre_pattern": "sheldon-tz-*.zip",
        "rom_pre_tag_prefix": "lineage-20-sheldon-",
        "rom_pre_label": "sheldon tz zip",
    },
    "mantis": {
        "ghostlock_filename": "ghostlock-mantis-v1.0.0.zip",
        "ghostlock_url": "https://xdaforums.com/attachments/ghostlock-mantis-v1-0-0-zip.6408908/",
        "ghostlock_sha256": "dd8f50f18c97c6c9da5dfb5b8bac2956efa1e6b4281fd6a6bc1bf040c6bdaf8f",
        "unlock_filename": "kamakiri-mantis-v2.0.1.zip",
        "unlock_url": "https://xdaforums.com/attachments/kamakiri-mantis-v2-0-1-zip.5552679/?hash=27e12b310250ee8d6b94120626cd6e8e",
        "unlock_sha256": "7352c459f6260419a1a33c6e3c6bec8e60a3244df7684346178b3a3dcf1d3126",
        "rom_pattern": "lineage-14.1-*-mantis*.zip",
        "rom_tag_prefix": "cm-14.1-mantis-",
        "rom_label": "LineageOS 14.1 for mantis",
    },
    "tank": {
        "unlock_filename": "amonet-tank-v1.2.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-tank-v1-2-2-zip.4732187/",
        "unlock_sha256": "a7ca4f818787e8380a17601b2db1780112b82cb22988e327f5c79fba67b52334",
        "rom_pattern": "lineage-*-tank*.zip",
        "rom_tag_prefix": "lineage-14.1-tank-",
        "rom_label": "LineageOS 14.1 for tank",
    },
    "mustang": {
        "unlock_filename": "amonet-mustang.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-mustang-zip.4785431/",
        "unlock_sha256": "996146d2ef9982d8b635f7ef4dc98550fec76aecaba75ae4eaec8efe9bcc9430",
        "rom_repo": "sonseh/fire7-mustang-lineage",
        "rom_pattern": "lineage-24.0-*-mustang.zip",
        "rom_tag_prefix": "24.0-",
        "rom_label": "LineageOS 24.0 for mustang",
    },
    "ford": {
        "unlock_filename": "amonet-ford-v1.4.1.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-ford-v1-4-1-zip.4732194/",
        "unlock_fallback_url": (
            "https://web.archive.org/web/20240703173940id_/"
            "https://xdaforums.com/attachments/amonet-ford-v1-4-1-zip.4732194/"
        ),
        "unlock_sha256": "a178cf32b8910a1d90a0ca4d99fbb5ab734e2f233df9d7e4138bb9fb1411bfdd",
        "rom_filename": "lineage-14.1-20230621-UNOFFICIAL-ford.zip",
        "rom_url": (
            "https://drive.usercontent.google.com/download?"
            "id=18ZYI_tx4eA77cuwSrp1uSiU07AHpu4Eg&export=download&confirm=t"
        ),
        "rom_pattern": "lineage-14.1-*-ford*.zip",
        "rom_label": "LineageOS 14.1 for ford",
    },
    "austin": {
        "unlock_filename": "amonet-austin-v1.4.1.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-austin-v1-4-1-zip.4732195/",
        "unlock_fallback_url": (
            "https://web.archive.org/web/20250628162533id_/"
            "https://xdaforums.com/attachments/amonet-austin-v1-4-1-zip.4732195/"
        ),
        "unlock_sha256": "6b9801be4af02fd33cb1ca7a13abc37c2dfb97829c7fd75b70648a8f34c18ce3",
        "rom_filename": "lineage-14.1-20230621-UNOFFICIAL-austin.zip",
        "rom_url": (
            "https://drive.usercontent.google.com/download?"
            "id=1nXsWmGv3WzPuJJcgKHPvuSOw9lepq3_Y&export=download&confirm=t"
        ),
        "rom_pattern": "lineage-14.1-*-austin*.zip",
        "rom_label": "LineageOS 14.1 for austin",
    },
    "ariel": {
        "unlock_filename": "amonet-ariel-v1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-ariel-v1-2-zip.6188503/",
        "unlock_sha256": "f08a4a191b0d1632dafb5f46a45ef976138d00ead78489922597860477027d1c",
        "rom_pattern": "lineage-12.1-*-ariel*.zip",
        "rom_tag_prefix": "cm-12.1-ariel-",
        "rom_label": "LineageOS 12.1 for ariel",
    },
    "aston": {
        "unlock_filename": "amonet-ariel-v1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-ariel-v1-2-zip.6188503/",
        "unlock_sha256": "f08a4a191b0d1632dafb5f46a45ef976138d00ead78489922597860477027d1c",
        "rom_pattern": "lineage-12.1-*-ariel*.zip",
        "rom_tag_prefix": "cm-12.1-ariel-",
        "rom_label": "LineageOS 12.1 for ariel/aston",
    },
    "memphis": {
        "unlock_filename": "amonet-thempis-v1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-thempis-v1-2-zip.6162645/",
        "unlock_sha256": "723147b1c11d2937e1703a42fe84037978574e9a569acd0706a790143fb6c24c",
        "rom_pattern": "lineage-12.1-*-thempis*.zip",
        "rom_tag_prefix": "cm-12.1-thempis-",
        "rom_label": "LineageOS 12.1 for thempis",
    },
    "thebes": {
        "unlock_filename": "amonet-thempis-v1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-thempis-v1-2-zip.6162645/",
        "unlock_sha256": "723147b1c11d2937e1703a42fe84037978574e9a569acd0706a790143fb6c24c",
        "rom_pattern": "lineage-12.1-*-thempis*.zip",
        "rom_tag_prefix": "cm-12.1-thempis-",
        "rom_label": "LineageOS 12.1 for thempis",
    },
    "giza": {
        "unlock_filename": "amonet-giza-v1.3.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-giza-v1-3-zip.5551753/",
        "unlock_sha256": "6cf9b4d5fa99c6044daaf2d1bb99710e0a54e20ef20e4b1fe6af81ec69d49044",
        "rom_pattern": "lineage-*-giza*.zip",
        "rom_tag_prefix": "lineage-18.1-giza-",
        "rom_label": "LineageOS 18.1 for giza",
    },
    "douglas": {
        "unlock_filename": "amonet-douglas-v1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-douglas-v1-2-zip.4845269/",
        "unlock_sha256": "6647dd0b5b9d2c04a2f167f6ccc7a2cfbcaa6f1f93f8251c7a39455db77119b2",
        "rom_pattern": "lineage-*-douglas*.zip",
        "rom_tag_prefix": "lineage-18.1-douglas-",
        "rom_label": "LineageOS 18.1 for douglas",
    },
    "suez": {
        "unlock_marker": "step-1.sh",
        "unlock_filename": "amonet-suez-v1.1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-suez-v1-1-2-zip.4731548/",
        "unlock_sha256": "d5f439df03a4ae911bebd05d1c4afaa7e6740ebc596a87c55b5d2571a750f59f",
        "rom_filename": "lineage-16.0-20220705-UNOFFICIAL-suez.zip",
        "rom_url": (
            "https://drive.usercontent.google.com/download?"
            "id=18c8Px5xW3Px3kYpFcNC2F05Yc_WJptVs&export=download&confirm=t"
        ),
        "rom_pattern": "lineage-16.0-*-suez*.zip",
        "rom_label": "LineageOS 16.0 for suez",
        "lineage_name": "LineageOS 16.0",
    },
    "karnak": {
        "unlock_filename": "amonet-karnak-v3.0.1.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-karnak-v3-0-1-zip.4818373/",
        "unlock_sha256": "d5365d360d3fb2d515e69501b176544b237d4d20818993064efe2815065173a6",
    },
    "athena": {
        "unlock_filename": "saiyaku-athena-v1.1.2.zip",
        "unlock_url": "https://xdaforums.com/attachments/saiyaku-athena-v1-1-2-zip.6422865/",
        "unlock_sha256": "3d10b07ece666db7352efe44ebdca8b2a50a25298846d215a405608d799e33ac",
        "unlock_marker": "meta-step.sh",
        "rom_pattern": "lineage-*-athena*.zip",
        "rom_tag_prefix": "lineage-18.1-athena-",
        "rom_label": "LineageOS 18.1 for athena",
    },
    "cupcake": {
        "unlock_filename": "kamakiri-cupcake-v1.0.0.zip",
        "unlock_url": "https://xdaforums.com/attachments/kamakiri-cupcake-v1-0-0-zip.6371470/",
        "unlock_sha256": "bb76e4a86c90015ac80b5bd2aacb5e75b4caa3919f900f202ef480708cf6616f",
    },
    "sloane": {
        "unlock_filename": "amonet-sloane-v1.1.zip",
        "unlock_url": "https://xdaforums.com/attachments/amonet-sloane-v1-1-zip.5222415/",
        "unlock_sha256": "73a837e652952cfd202bf9b52e9ff462b02b173d0cf1998729ea93e91f7abf27",
    },
    "thor": {
        "rom_filename": "lineage-14.1-20220317-UNOFFICIAL-thor.zip",
        "rom_url": (
            "https://drive.usercontent.google.com/download?"
            "id=1YnjBhLxNRIy_XFyAFfYnH2aO-0JS90BJ&export=download&confirm=t"
        ),
        "rom_pattern": "lineage-14.1-*-thor*.zip",
        "rom_label": "LineageOS 14.1 for thor",
        "lineage_name": "LineageOS 14.1",
    },
    "apollo": {
        "rom_filename": "lineage-14.1-20220317-UNOFFICIAL-apollo.zip",
        "rom_url": (
            "https://drive.usercontent.google.com/download?"
            "id=1FH0a791b1RZwO9v2CBiZaeKnUtTY0agJ&export=download&confirm=t"
        ),
        "rom_pattern": "lineage-14.1-*-apollo*.zip",
        "rom_label": "LineageOS 14.1 for apollo",
        "lineage_name": "LineageOS 14.1",
    },
}
for _code, _fields in _GUIDE_META.items():
    if _code in PROFILES:
        PROFILES[_code] = replace(PROFILES[_code], **_fields)


def profile_for(codename: str) -> GuideProfile:
    return PROFILES[codename]


def ghostlock_package(profile: GuideProfile) -> Optional[Package]:
    if not profile.ghostlock_pattern:
        return None
    return Package(
        label="GhostLock %s" % profile.codename,
        folder="ghostlock-%s" % profile.codename,
        needles=profile.ghostlock_needles,
        marker="downgrade.bat",
        filename=profile.ghostlock_filename,
        urls=(profile.ghostlock_url,) if profile.ghostlock_url else (),
        sha256=profile.ghostlock_sha256,
    )


def unlock_package(profile: GuideProfile) -> Optional[Package]:
    """The amonet/kamakiri/saiyaku ZIP that runs on the Linux BootROM stage."""
    if not profile.unlock_url:
        return None
    urls = tuple(
        url for url in (profile.unlock_url, profile.unlock_fallback_url) if url
    )
    return Package(
        label=profile.unlock_filename or ("unlock package for " + profile.codename),
        folder="unlock-%s" % profile.codename,
        needles=(profile.codename if profile.codename != "aston" else "ariel",),
        marker=profile.unlock_marker,
        filename=profile.unlock_filename,
        urls=urls,
        sha256=profile.unlock_sha256,
    )


# ------------------------------------------------------------------------ gates
def gate_device(profile: GuideProfile, ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so the device cannot be checked.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    names = [state for _serial_id, state in devices]
    if "unauthorized" in names:
        raise Stop(
            "The device has not trusted this PC yet.",
            "Accept the USB debugging prompt on the device, then run this step again.",
        )
    usable = [serial for serial, state in devices if state in ADB_STATES]
    if not usable:
        raise Stop(
            "No Fire device answers adb.",
            "Turn on Developer Options and ADB debugging on the device, use a "
            "data cable, accept the RSA prompt, then run this step again.",
        )
    if ctx.serial and ctx.serial not in usable:
        raise Stop(
            "The device Rebirth saved (%s) is not on adb." % ctx.serial,
            "Reconnect that device, or run `rebirth detect` and choose this one.",
        )
    if not ctx.serial and len(usable) > 1:
        raise Stop(
            "More than one adb device answers.",
            "Unplug the others, or run `rebirth detect` and choose this device.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "").lower()
    model = props.get("ro.product.model", "").upper()
    if "amazon" not in props.get("ro.product.manufacturer", "").lower():
        raise Stop(
            "The device on adb does not identify itself as an Amazon Fire device.",
            "It reports manufacturer %r. Connect the device and try again."
            % props.get("ro.product.manufacturer", ""),
        )
    if product not in profile.products and model not in profile.models:
        raise Stop(
            "That is not a %s." % profile.name,
            "It reports product %r, model %r. The files in this plan are for "
            "%s only." % (product or "unknown", model or "unknown", profile.name),
        )
    ui.ok(
        "%s, %s, %s"
        % (
            props.get("ro.product.model", profile.name),
            props.get("ro.build.version.name", "Fire OS"),
            props.get("ro.build.version.incremental", ""),
        )
    )
    return None


def gate_firmware(profile: GuideProfile, ctx: Context) -> Optional[str]:
    props = _props(ctx)
    version = fire_os_version(props)
    if profile.firmware_ceiling and version:
        if _compare(version, profile.firmware_ceiling) > 0:
            raise Stop(
                "Fire OS %s is newer than the newest build this route documents "
                "(%s)." % (version, profile.firmware_ceiling),
                profile.firmware_note
                + "\nCheck the thread before you start: "
                + profile.unlock_page,
            )
    if profile.firmware_floor and version:
        if _compare(version, profile.firmware_floor) < 0:
            raise Stop(
                "Fire OS %s is older than the range the GhostLock package "
                "documents (%s and up)." % (version, profile.firmware_floor),
                profile.firmware_note + "\nThread: " + profile.unlock_page,
            )
    if version:
        ui.ok(
            "Fire OS %s. %s" % (version, profile.firmware_note)
            if profile.firmware_note
            else "Fire OS %s." % version
        )
    else:
        ui.warning(
            "Fire OS did not report a version. Read it in Settings and check "
            "the thread before starting: " + profile.unlock_page
        )
    return None


def gate_temp_root(profile: GuideProfile, ctx: Context) -> Optional[str]:
    for args in (("su", "-c", "id"), ("id",)):
        code, out, _err = _shell(ctx, *args, timeout=20)
        text = (out or "").strip()
        if code == 0 and "uid=0" in text:
            ui.ok("Temporary root shell is alive: %s" % text)
            return None
    raise Stop(
        "The device has no temporary root shell.",
        "Run GhostLock's root.bat from the step before and wait for the root "
        "prompt. If the device rebooted, the shell is gone: run root.bat again. "
        "Thread: " + profile.unlock_page,
    )


def gate_recovery(profile: GuideProfile, ctx: Context) -> Optional[str]:
    if not _serial(ctx, ("recovery",)):
        raise Stop(
            "The device is not in TWRP.",
            "After the BootROM stage the device should boot TWRP. If it booted "
            "Fire OS, go back to the BootROM step and run it again.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "").lower()
    model = props.get("ro.product.model", "").upper()
    if product and product not in profile.products and model not in profile.models:
        raise Stop(
            "The recovery that answered is not this model (product %r, model %r)."
            % (product, model or "unknown"),
            "Unplug it and connect the device this plan is for.",
        )
    version = (props.get("ro.twrp.version") or "").strip()
    ui.ok("TWRP %s is running." % version if version else "TWRP is running.")
    return None


# ------------------------------------------------------------------------ files
def _prepare_ghostlock(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    package = ghostlock_package(profile)
    if package is None:
        raise Stop("This device has no GhostLock package.")
    return prepare_package(ctx, package)


def _ghostlock_command(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    package = ghostlock_package(profile)
    if package is None:
        raise Stop("This device has no GhostLock package.")
    names = ("root.bat",) if os.name == "nt" else ("root.sh", "mac.sh")
    return script_command(ctx.path(package.folder), names)


def _downgrade_command(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    package = ghostlock_package(profile)
    if package is None:
        raise Stop("This device has no GhostLock package.")
    names = ("downgrade.bat",) if os.name == "nt" else ("downgrade.sh",)
    return script_command(ctx.path(package.folder), names)


def _prepare_unlock_package(ctx: Context) -> str:
    """Download, verify and unpack the Linux-stage exploit package."""
    profile = profile_for(ctx.device.codename)
    package = unlock_package(profile)
    if package is None:
        raise Stop(
            "This model has no packaged BootROM ZIP.",
            "Its unlock uses the tools from the source page; Rebirth cannot "
            "fetch a release ZIP for this model.",
        )
    return prepare_package(ctx, package)


def supports_wsl_bootrom(profile: GuideProfile) -> bool:
    """True when the package has the standard bootrom-step.sh script."""
    return bool(profile.unlock_url) and profile.unlock_marker == "bootrom-step.sh"


def _prepare_bootrom(ctx: Context) -> None:
    """Prepare the WSL environment, copied package and shared USB device."""
    profile = profile_for(ctx.device.codename)
    if not supports_wsl_bootrom(profile):
        raise Stop(
            "This model has no standard bootrom-step.sh package.",
            "Use the Linux steps in Do to run this model's BootROM route.",
        )
    folder = _prepare_unlock_package(ctx)
    script = find_file(folder, "bootrom-step.sh")
    if not script:
        raise Stop(
            "The unlock package does not contain bootrom-step.sh.",
            "Delete the unpacked folder and run this step again so the ZIP "
            "downloads and unpacks clean.",
        )
    source_dir = os.path.dirname(script)

    # On a real Linux host, run the scripts directly in the console window.
    if os.name != "nt":
        ctx.extra["bootrom_dir"] = source_dir
        return

    try:
        env = wsl_bootrom.find_environment()
        usbipd = wsl_bootrom.find_usbipd()
        if not usbipd:
            raise wsl_bootrom.WslUnavailable(
                "usbipd-win is not installed.",
                "Install it with `winget install usbipd-win`, restart Rebirth, "
                "then run this step again. It shares the USB device with WSL.",
            )
        devices = wsl_bootrom.list_usb_devices(usbipd)
        device = wsl_bootrom.pick_usb_device(devices)
        wsl_bootrom.ensure_shared(usbipd, device)
        wsl_bootrom.prepare_environment(env, ctx.emit)
        workdir = wsl_bootrom.stage_package(
            env, source_dir, profile.codename, ctx.emit
        )
        runner = wsl_bootrom.write_runner(ctx.workdir)
    except wsl_bootrom.WslUnavailable as error:
        raise Stop(error.message, error.hint)

    ctx.extra.update(
        {
            "bootrom_wsl": env.wsl,
            "bootrom_distro": env.distro,
            "bootrom_usbipd": usbipd,
            "bootrom_busid": device.busid,
            "bootrom_workdir": workdir,
            "bootrom_runner": runner,
        }
    )
    ctx.emit(
        "[ok] WSL %s is ready. USB device %s will be shared while the "
        "BootROM scripts run." % (env.distro, device.busid)
    )


def _bootrom_command(ctx: Context):
    """Build the WSL runner command, or the native Linux shell command."""
    if os.name != "nt":
        directory = ctx.extra.get("bootrom_dir", "")
        if not directory or not os.path.isdir(directory):
            raise Stop(
                "The BootROM folder is not ready.",
                "Run this step again so Rebirth unpacks the package.",
            )
        command = "cd %s && sudo bash ./bootrom-step.sh" % shlex.quote(directory)
        fast = find_file(directory, "fastboot-step.sh")
        if fast:
            command += " && cd %s && bash ./fastboot-step.sh" % shlex.quote(
                os.path.dirname(fast)
            )
        return command

    values = {
        "wsl": ctx.extra.get("bootrom_wsl", ""),
        "distro": ctx.extra.get("bootrom_distro", ""),
        "usbipd": ctx.extra.get("bootrom_usbipd", ""),
        "busid": ctx.extra.get("bootrom_busid", ""),
        "workdir": ctx.extra.get("bootrom_workdir", ""),
        "runner": ctx.extra.get("bootrom_runner", ""),
    }
    if not all(values.values()) or not os.path.isfile(values["runner"]):
        raise Stop(
            "WSL was not prepared for this boot.",
            "Run this step again; Rebirth will check WSL 2, usbipd-win and the "
            "connected USB device.",
        )
    command = [
        wsl_bootrom.find_powershell(),
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        values["runner"],
        "-Wsl",
        values["wsl"],
        "-Distro",
        values["distro"],
        "-Usbipd",
        values["usbipd"],
        "-BusId",
        values["busid"],
        "-WorkDir",
        values["workdir"],
    ]
    adb = detect.find_tool("adb")
    if adb:
        command += ["-Adb", adb]
    return command


def _prepare_rom(ctx: Context) -> str:
    """Download the newest ROM build for this model and remember its path."""
    profile = profile_for(ctx.device.codename)
    if not profile.rom_pattern and not profile.rom_url:
        raise Stop(
            "No ready-built ROM is published for this model.",
            "The unlock package still installs TWRP. This model has no fixed "
            "ROM release source in Rebirth.",
        )
    label = profile.rom_label or ("ROM for " + profile.codename)
    if profile.rom_url:
        # A fixed file (Google Drive or project page) has a stable URL and name.
        source = downloads.Source(profile.rom_url, "Project download")
        filename = profile.rom_filename or downloads.safe_name(
            profile.rom_url, "rom.zip"
        )
    else:
        source = downloads.github_source(
            profile.rom_repo,
            profile.rom_pattern,
            profile.rom_tag_prefix,
            label,
        )
        if source is None:
            raise Stop(
                "Could not find the ROM release for %s." % profile.name,
                "Check the internet connection, then run this step again.",
            )
        filename = downloads.safe_name(source.url, "rom.zip")
    destination = ctx.path(filename)
    downloads.download(
        downloads.Asset(filename=filename, label=label, sources=[source]),
        destination,
        cancel=ctx.cancel,
    )
    ctx.extra["guide_rom"] = destination

    # Some models need a second ZIP from the same release installed first.
    ctx.extra.pop("guide_rom_pre", None)
    if profile.rom_pre_pattern:
        pre_source = downloads.github_source(
            profile.rom_pre_repo,
            profile.rom_pre_pattern,
            profile.rom_pre_tag_prefix,
            profile.rom_pre_label or ("prerequisite for " + profile.codename),
        )
        if pre_source is None:
            raise Stop(
                "Could not find %s for %s." % (profile.rom_pre_label, profile.name),
                "Check the internet connection, then run this step again.",
            )
        pre_name = downloads.safe_name(pre_source.url, "prerequisite.zip")
        pre_destination = ctx.path(pre_name)
        downloads.download(
            downloads.Asset(
                filename=pre_name,
                label=profile.rom_pre_label or pre_name,
                sources=[pre_source],
            ),
            pre_destination,
            cancel=ctx.cancel,
        )
        ctx.extra["guide_rom_pre"] = pre_destination
    return destination


def _rom_twrp_command(ctx: Context) -> str:
    """Push the downloaded ROM to /sdcard and install it with TWRP."""
    path = ctx.extra.get("guide_rom", "")
    if not path or not os.path.isfile(path):
        raise Stop("The ROM file is missing.", "Run this step again.")
    pre = ctx.extra.get("guide_rom_pre", "")
    if pre and not os.path.isfile(pre):
        raise Stop("The prerequisite ZIP is missing.", "Run this step again.")
    adb = _adb()
    serial = serial_token(_serial(ctx, ("recovery",)))
    prefix = quote(adb) + ((" -s " + serial) if serial else "")
    paths = [item for item in (pre, path) if item]
    names = [(item, device_name(item)) for item in paths]
    # Push every file first, then install the prerequisite (if any) and ROM.
    pushes = [
        '%s push %s /sdcard/%s' % (prefix, quote(item), name)
        for item, name in names
    ]
    installs = [
        '%s shell twrp install %s' % (prefix, quote("/sdcard/" + name))
        for _item, name in names
    ]
    return " && ".join(pushes + installs)


# ------------------------------------------------------------------------ steps
def _connect_step(profile: GuideProfile) -> Step:
    return Step(
        id="guide-connect",
        title="Turn on ADB debugging and check the model",
        what="Make adb see the %s and confirm its product name." % profile.name,
        why=(
            "The Windows GhostLock steps and the build check need adb. Several "
            "Amazon models look alike, and the wrong package bricks the device."
        ),
        do=(
            "On the device turn on Developer Options and ADB debugging, connect "
            "a data cable, accept the RSA prompt, then run this step. On a "
            "Fire TV: Settings > My Fire TV > Developer Options > ADB debugging."
        ),
        expect="The device answers adb and reports model %s."
        % " / ".join(profile.models),
        risk="None. This step only reads.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_device(profile, ctx),
    )


def _firmware_step(profile: GuideProfile) -> Step:
    return Step(
        id="guide-firmware",
        title="Check the Fire OS build",
        what="Read the Fire OS version and compare it with what the route supports.",
        why=(
            profile.firmware_note
            or "Old Fire OS builds may need a different entry method than newer ones."
        ),
        do="Nothing. Rebirth reads the version over adb.",
        expect="A Fire OS version inside the documented range, or a clear refusal.",
        risk="None. Reading a property writes nothing.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_firmware(profile, ctx),
    )


def _ghostlock_steps(profile: GuideProfile) -> List[Step]:
    if not profile.ghostlock_pattern:
        return []
    return [
        Step(
            id="prep-ghostlock",
            title="Run GhostLock root.bat (Windows prep)",
            what="Unpack %s and get a temporary root shell over adb."
            % profile.ghostlock_pattern,
            why=(
                "The preloader downgrade scripts run as root. GhostLock gives "
                "that shell without unlocking anything yet; it is lost on reboot."
            ),
            do=(
                "Press Run step. Rebirth downloads %s, checks its SHA-256 and "
                "unpacks it, then opens a console running root.bat. Wait for "
                "the root prompt, then go to the next step. Do not reboot the "
                "device. If Fire OS is older than 7.2.7.3, you can skip the "
                "GhostLock steps and go straight to the Linux step."
                % profile.ghostlock_pattern
            ),
            expect="The GhostLock console reaches a root prompt and the next step prints uid=0.",
            risk=(
                "Medium. The exploit is unstable and may need a few tries; it "
                "writes nothing persistent. Keep the cable connected."
            ),
            source=profile.unlock_page,
            confirm="Run GhostLock root.bat now? Keep the cable connected.",
            prepare=_prepare_ghostlock,
            command=_ghostlock_command,
            console=True,
            # root.bat drops to an interactive root shell and pauses at the end.
            detached=True,
        ),
        Step(
            id="prep-root-check",
            title="Confirm the temporary root shell",
            what="`adb shell su -c id` must print uid=0.",
            why="downgrade.bat needs root; a reboot removes the shell.",
            do="If the check fails, run the GhostLock step again.",
            expect="uid=0 over adb.",
            risk="None. This step only reads.",
            source=profile.unlock_page,
            # The detached GhostLock step is complete only when root answers.
            confirms=("prep-ghostlock",),
            gate=lambda ctx: gate_temp_root(profile, ctx),
        ),
        Step(
            id="prep-downgrade",
            title="Run GhostLock downgrade.bat (preloader downgrade)",
            what="Downgrade the preloader so kamakiri can reach the BootROM.",
            why=(
                "Newer Fire OS builds ship a preloader that blocks kamakiri's "
                "BootROM download mode. The downgrade writes the older "
                "preloader through the temporary root shell."
            ),
            do=(
                "Keep the cable connected. Press Run step and follow the "
                "console. Do not unplug the device while it writes."
            ),
            expect="The console reports the downgrade finished and the device still boots.",
            risk=(
                "Medium. A wrong preloader can stop the device booting; only "
                "the matching package from the thread will do. " + profile.unbrick
            ),
            source=profile.unlock_page,
            confirm="Run downgrade.bat now? Do not unplug the device.",
            destructive=True,
            gate=lambda ctx: gate_temp_root(profile, ctx),
            prepare=_prepare_ghostlock,
            command=_downgrade_command,
            console=True,
            note=(
                "Now move to the BootROM step. On Windows Rebirth runs it in "
                "WSL 2 when WSL and usbipd-win are installed; otherwise use a "
                "FireISO Linux live USB on the same PC."
            ),
        ),
    ]


def _package_step(profile: GuideProfile) -> Step:
    """Fetch and unpack the BootROM package before the guided stage starts."""
    package = unlock_package(profile)
    if package is None:
        return Step(
            id="guide-package",
            title="Prepare the BootROM files",
            what="No standalone release ZIP is published for this model.",
            why=(
                "This model's route uses tools linked from its source page. "
                "Rebirth still checks the model and firmware first."
            ),
            do="Nothing yet. Continue to the Linux stage for this model.",
            expect="You know that no packaged ZIP exists for this model.",
            risk="None. This step only explains.",
            source=profile.unlock_page,
        )
    return Step(
        id="guide-package",
        title="Get and unpack the BootROM package",
        what="Rebirth downloads %s, checks its SHA-256 and unpacks it."
        % (profile.unlock_filename or package.label),
        why=(
            "The BootROM stage runs the scripts from this archive. Fetching it "
            "first means the WSL or Linux stage needs no browser or manual "
            "download."
        ),
        do="Nothing. Rebirth does the download and extraction.",
        expect="The expected script is present in the unpacked folder.",
        risk="None. Nothing is run yet.",
        source=profile.unlock_page,
        prepare=_prepare_unlock_package,
    )


def _no_links(text: str) -> str:
    """Remove URLs and thread pointers from step instructions."""
    text = re.sub(r"\s*Thread:\s*\S+", "", text or "")
    return re.sub(r"\s*https?://\S+", "", text).strip()


def _linux_step(profile: GuideProfile) -> Step:
    risk = "HIGH. " + profile.hardware_note + " " + profile.unbrick
    fallback = _no_links(profile.linux_steps)
    if supports_wsl_bootrom(profile):
        return Step(
            id="linux-bootrom",
            title="Run the BootROM unlock (kamakiri / amonet)",
            what=(
                "Rebirth runs bootrom-step.sh and fastboot-step.sh in WSL "
                "and detaches the device when TWRP starts."
            ),
            why=(
                "The BootROM handshake needs Linux tools and, for some models, "
                "a patched kernel. On Windows Rebirth runs the packaged scripts "
                "in WSL 2 and passes the USB device with usbipd-win. If the WSL "
                "handshake cannot finish, the FireISO Linux live USB steps are "
                "the fallback."
            ),
            do=(
                "Connect the device in Fire OS or ADB, then press Run step and "
                "follow the console window. Do the hardware entry for this "
                "model when the console waits: hold the button or short the "
                "pin. Keep the cable connected until the console finishes."
            ),
            expect="TWRP starts on the device, and `adb devices` lists it as `recovery`.",
            risk=risk,
            source=profile.unlock_page,
            console=True,
            prepare=_prepare_bootrom,
            command=_bootrom_command,
            note=(
                "The package is downloaded and unpacked for you. If WSL is "
                "missing or the handshake fails, the Linux live USB fallback "
                "is: " + fallback
            ),
        )

    # Models without a standard bootrom-step.sh package still need the source
    # thread's own tools, so keep the honest step-by-step fallback.
    notes = (
        "This model has no standard bootrom-step.sh package. Windows cannot "
        "run its unlock route in WSL, so follow these Linux steps."
    )
    if profile.unlock_filename:
        notes = (
            "The package is already downloaded and unpacked in the Rebirth "
            "workspace. " + notes
        )
    return Step(
        id="linux-bootrom",
        title="Run the BootROM stage from Linux",
        what="Run this model's BootROM or unlock tool on a Linux machine.",
        why=(
            "The BootROM handshake needs Linux tools and, for some models, a "
            "patched kernel. This model has no standard packaged script, so "
            "Rebirth shows the exact steps from its source page."
        ),
        do=fallback,
        expect="TWRP starts on the device, and `adb devices` lists it as `recovery`.",
        risk=risk,
        source=profile.unlock_page,
        manual=True,
        note=notes,
    )


def _twrp_step(profile: GuideProfile) -> Step:
    return Step(
        id="guide-twrp",
        title="Confirm TWRP is running",
        what="Check that recovery answers adb after the BootROM step.",
        why="TWRP is where the ROM goes. If it did not start, the BootROM stage did not finish.",
        do=(
            "Boot TWRP (kamakiri/fastboot-step.sh reboots into it). If it did "
            "not start, repeat the BootROM step and watch its output."
        ),
        expect="`adb devices` lists the device as `recovery`.",
        risk="None. This step only reads.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_recovery(profile, ctx),
    )


def _lineage_step(profile: GuideProfile) -> Step:
    note = (
        "Unlocking drops DRM to Widevine L3 on the Sticks, so Netflix and "
        "Prime Video play in SD at best. 1 GB RAM models: use light apps or "
        "F-Droid/microG instead of full Google services."
    )
    if profile.rom_pattern or profile.rom_url:
        extra = " and %s" % profile.rom_pre_label if profile.rom_pre_label else ""
        return Step(
            id="lineage-install",
            title="Install %s" % (profile.rom_label or profile.lineage_name),
            what=(
                "Rebirth downloads the newest ROM build for this model%s, "
                "pushes it to /sdcard and installs it in TWRP." % extra
            ),
            why=(
                "The unlock on its own leaves Fire OS. The ROM build gives a "
                "plain Android system without Amazon services."
            ),
            do=(
                "Nothing beyond keeping the cable connected. Rebirth selects "
                "the matching release for this exact model, downloads it and any "
                "required prerequisite, pushes them to /sdcard and runs the TWRP "
                "installs."
            ),
            expect="TWRP reports the install finished, and the ROM boots after a reboot.",
            risk=(
                "Medium. Flash only the ZIP for this exact model, and only in "
                "TWRP. Keep the ROM file: it is also the way back if a later "
                "flash fails."
            ),
            source=profile.lineage_page,
            destructive=True,
            gate=lambda ctx: gate_recovery(profile, ctx),
            prepare=_prepare_rom,
            command=_rom_twrp_command,
            note=note,
        )
    return Step(
        id="lineage-install",
        title="Install %s" % profile.lineage_name,
        what="Flash a ROM build for this model in TWRP.",
        why=(
            "The unlock on its own leaves Fire OS. A custom ROM gives a plain "
            "Android system without Amazon services."
        ),
        do=_no_links(profile.lineage_steps),
        expect="TWRP reports the install finished, and the ROM boots after a reboot.",
        risk=(
            "Medium. Flash only the ZIP for this exact model, and only in TWRP. "
            "Keep the ROM file: it is also the way back if a later flash fails."
        ),
        source=profile.lineage_page,
        manual=True,
        note=note,
    )


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    profile = profile_for(device.codename)
    return (
        [_connect_step(profile), _firmware_step(profile), _package_step(profile)]
        + _ghostlock_steps(profile)
        + [
            _linux_step(profile),
            _twrp_step(profile),
            _lineage_step(profile),
        ]
    )
