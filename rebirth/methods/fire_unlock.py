"""Fire HD 8 family (10th and 12th gen) - unlock, TWRP and Magisk root.

Both 2020-2024 Fire HD 8 generations have a Windows unlock flow:

  * onyx (Fire HD 8 / HD 8 Plus, 10th gen, 2020, KFONWI): a temporary root from
    the mali_jit_jm exploit (CVE-2023-6241), then amonet-onyx's `unlock.bat`.
  * raspite (Fire HD 8 / HD 8 Plus, 12th gen, 2022-2024, KFRAWI / KFRAPWI /
    KFRASWI): GhostLock (CVE-2026-43499) for the temporary root, then
    amonet-raspite's `unlock.bat`.

`unlock.bat` writes the exploit, unlocks fastboot and installs TWRP. Magisk,
flashed from TWRP, makes root survive reboots. Rebirth runs the vendor's
scripts unchanged and repackages nothing.

The unlock packages and GhostLock ZIPs are XDA attachments. Rebirth downloads
them itself, checks the pinned SHA-256, and checks the name, the ZIP header and
the files inside (unlock.bat, root.bat, ...) before running anything.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .. import detect, drivers, ui
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from ..shellquote import quote
from ..state import serial_token
from . import magisk
from .fireos import OTA_TABLET
from .packages import Package, find_file, prepare_package, script_command

MAGISK_PAGE = magisk.MAGISK_PAGE

ONYX_UNLOCK_PAGE = (
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-10th-gen-2020-onyx.4808149/"
)
ONYX_TEMP_ROOT_PAGE = (
    "https://xdaforums.com/t/temp-root-fire-fire-hd-8-hd-8-plus-10th-gen-onyx.4808148/"
)
ONYX_LINEAGE_THREAD = (
    "https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-10th-gen-2020-onyx.4811493/"
)
RASPITE_UNLOCK_PAGE = (
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-12th-gen-2022-2024-raspite.4808518/"
)
RASPITE_TEMP_ROOT_PAGE = (
    "https://xdaforums.com/t/temp-root-amazon-fire-hd-8-hd-8-plus-12th-gen-raspite.4808516/"
)
RASPITE_LINEAGE_THREAD = (
    "https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-hd-8-plus-12th-gen-2022-2024-raspite.4809791/"
)
QUARTZ_UNLOCK_PAGE = "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-7-12th-gen-2022-quartz.4810061"
QUARTZ_TEMP_ROOT_PAGE = "https://xdaforums.com/t/temp-root-amazon-fire-7-12th-gen-quartz.4810054"
QUARTZ_LINEAGE_THREAD = "https://wiki.lineageos.org/devices/quartz/"
MAVERICK_UNLOCK_PAGE = "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-9th-gen-2019-maverick.4811708/"
MAVERICK_TEMP_ROOT_PAGE = "https://xdaforums.com/t/temp-root-amazon-fire-hd-10-9th-gen-maverick.4811436/"
MAVERICK_LINEAGE_THREAD = "https://github.com/amazon-oss/releases/releases/tag/lineage-24-maverick-v0.1"
SUNSTONE_UNLOCK_PAGE = "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-max-11-2023-sunstone.4800303"
SUNSTONE_TEMP_ROOT_PAGE = "https://xdaforums.com/t/temp-root-fire-max-11-2023-sunstone.4798590/"
SUNSTONE_LINEAGE_THREAD = "https://github.com/amazon-oss/releases"
TUNGSTEN_UNLOCK_PAGE = "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-13th-gen-2023-tungsten.4809028"
TUNGSTEN_TEMP_ROOT_PAGE = "https://xdaforums.com/t/temp-root-amazon-fire-hd-10-13th-gen-2023-tungsten.4809027"
TUNGSTEN_LINEAGE_THREAD = "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-13th-gen-2023-tungsten.4809028"
KARA_UNLOCK_PAGE = "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-max-1st-gen-kara.4810185/"
KARA_TEMP_ROOT_PAGE = "https://xdaforums.com/t/temp-root-fire-tv-stick-4k-max-1st-gen-kara.4801361/"
KARA_LINEAGE_THREAD = "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-max-1st-gen-kara.4810185/"

ADB_STATES = ("device", "recovery")
_VERSION = re.compile(r"(\d+\.\d+\.\d+(?:\.\d+)?)")


# --------------------------------------------------------------------------- adb
def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _run(args: List[str], timeout: int = 30):
    return detect.run([_adb()] + list(args), timeout=timeout)


def _devices() -> List[Tuple[str, str]]:
    """Every serial adb lists with a state, including unauthorized and offline."""
    _code, out, _err = _run(["devices"], timeout=15)
    found: List[Tuple[str, str]] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and not line.startswith(("List", "*")):
            found.append((parts[0], parts[1]))
    return found


def _serial(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> str:
    """The one tablet to use: the saved serial, or the only one in a wanted state."""
    found = [(serial, state) for serial, state in _devices() if state in states]
    if ctx.serial:
        return next((serial for serial, _state in found if serial == ctx.serial), "")
    return found[0][0] if len(found) == 1 else ""


def _serial_args(ctx: Context, states: Tuple[str, ...] = ADB_STATES) -> List[str]:
    serial = serial_token(_serial(ctx, states))
    return ["-s", serial] if serial else []


def _shell(
    ctx: Context, *args: str, states: Tuple[str, ...] = ADB_STATES, timeout: int = 30
):
    return _run(_serial_args(ctx, states) + ["shell"] + list(args), timeout=timeout)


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


# ---------------------------------------------------------------------- firmware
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
    """The dotted version out of `Fire OS 7.3.3.1 (PS7331/4494)`."""
    name = props.get("ro.build.version.name", "")
    match = _VERSION.search(name or "")
    if match:
        return match.group(1)
    match = _VERSION.search(props.get("ro.build.version.incremental", "") or "")
    return match.group(1) if match else ""


def _build_detail(props: Dict[str, str]) -> str:
    """Everything that tells two same-version builds apart (e.g. 3339 vs 3358)."""
    names = (
        "ro.build.version.name",
        "ro.build.version.incremental",
        "ro.build.version.number",
        "ro.build.display.id",
        "ro.build.description",
    )
    return " ".join(props.get(name, "") for name in names)


def generic_verdict(version: str, _detail: str) -> Tuple[str, str]:
    """For builds whose exact supported list lives in the XDA thread."""
    if not version:
        return (
            "unknown",
            "Fire OS did not report a version. Read it in Settings > About, then "
            "run this step again.",
        )
    return (
        "warn",
        "Fire OS %s is reported. Compare it with the supported builds in the "
        "unlock and temp-root threads before you start; later builds patch "
        "the temporary root. Keep the device off Wi-Fi until the unlock is "
        "done." % version,
    )


# Build codes embedded in the kernels that the published mali_jit_jm
# binary actually recognises. Its profiles.h has one banner per build, and it
# exits with "unsupported kernel" for anything else. Rejecting unsupported
# builds here is safer than sending the tablet through a round of reboots that
# can never produce a root shell.
ONYX_MALI_BUILDS = (
    "4494",  # 7.3.3.1, kernel 2026-11-05
    "4463",  # 7.3.3.1, kernel 2025-05-03
    "3851",  # 7.3.2.9
    "3336",  # 7.3.2.7
    "3329",  # 7.3.2.7
    "3183",  # 7.3.2.6
    "3178",  # 7.3.2.6
    "3016",  # 7.3.2.4
    "2834",  # 7.3.2.3
    "2519",  # 7.3.2.2
    "2319",  # 7.3.2.1
    "1958",  # 7.3.1.5
    "1957",  # 7.3.1.8
    "1804",  # 7.3.1.7
    "1726",  # 7.3.1.9
    "1449",  # 7.3.1.4
    "1443",  # 7.3.1.4
)
ONYX_BUILD_RE = re.compile(r"PS7331[./](\d{4})")


def onyx_verdict(version: str, detail: str) -> Tuple[str, str]:
    """Fire OS 7 on onyx: accept only builds with a mali_jit_jm kernel profile.

    PS7331/4460 is the important trap: its version string is 7.3.3.1, but its
    October 2024 kernel is not in the exploit's profile table. The exploit
    prints `[-] unsupported kernel` immediately, so the firmware gate has to
    stop before the reboot loop starts. Updating to the latest PS7331/4494
    build gives the exploit a supported kernel.
    """
    if not version:
        return (
            "unknown",
            "Fire OS did not report a version. Read it in Settings > Device "
            "Options > About Fire Tablet, then run this step again.",
        )
    if _compare(version, "7.3.3.1") > 0:
        return (
            "blocked",
            "Fire OS %s is newer than the newest onyx build that mali_jit_jm "
            "supports (7.3.3.1, PS7331/4494). Do not update the tablet again "
            "until the temp-root thread lists this build." % version,
        )
    match = ONYX_BUILD_RE.search(detail or "")
    build = match.group(1) if match else ""
    if build and build not in ONYX_MALI_BUILDS:
        return (
            "blocked",
            "Fire OS %s (PS7331/%s) uses a kernel that mali_jit_jm does not "
            "support. Update Fire OS to 7.3.3.1 (PS7331/4494) from the tablet "
            "updater or FTVDB, then run this step again. Keep Wi-Fi off after "
            "the update." % (version, build),
        )
    if not build:
        return (
            "warn",
            "Fire OS %s is reported, but Rebirth could not read its build "
            "code. Check that mali_jit_jm lists this kernel before starting: %s"
            % (version, ONYX_TEMP_ROOT_PAGE),
        )
    return (
        "ok",
        "Fire OS %s (PS7331/%s) has a kernel profile in mali_jit_jm. Keep "
        "the tablet off Wi-Fi until the unlock is done." % (version, build),
    )


def raspite_verdict(version: str, detail: str) -> Tuple[str, str]:
    """Fire OS 8 on raspite: 8.3.3.8 split into rootable 3339 and patched 3358."""
    if not version:
        return (
            "unknown",
            "Fire OS did not report a version. Read it in Settings > Device "
            "Options > About Fire Tablet, then run this step again.",
        )
    if _compare(version, "8.3.3.8") > 0:
        return (
            "blocked",
            "Fire OS %s is newer than 8.3.3.8. Amazon patches GhostLock in the "
            "8.3.3.8 RS8338/3358 build and in later updates, so there is no "
            "temporary root and no unlock." % version,
        )
    if _compare(version, "8.3.3.8") == 0:
        if "3358" in detail:
            return (
                "blocked",
                "This is Fire OS 8.3.3.8 build RS8338/3358. That build patches "
                "GhostLock, so there is no temporary root and no unlock. Only "
                "RS8338/3339 is rootable.",
            )
        if "3339" in detail:
            return (
                "ok",
                "Fire OS 8.3.3.8 (RS8338/3339) is the last rootable build. Keep "
                "the tablet off Wi-Fi until the unlock is done so it cannot "
                "update to RS8338/3358.",
            )
        return (
            "warn",
            "Fire OS 8.3.3.8 has two builds: RS8338/3339 is rootable and "
            "RS8338/3358 patches GhostLock. Rebirth could not read which one "
            "this is. Check Settings > Device Options > About Fire Tablet and "
            "the temp-root thread before you start.",
        )
    return (
        "ok",
        "Fire OS %s is below 8.3.3.8, so GhostLock should work. Keep the "
        "tablet off Wi-Fi until the unlock is done: later builds patch it."
        % version,
    )


# ----------------------------------------------------------------------- profile
@dataclass(frozen=True)
class Profile:
    """One Fire HD 8 generation: models, pages, packages and firmware rules."""

    codename: str
    products: Tuple[str, ...]
    models: Tuple[str, ...]
    name: str
    unlock_page: str
    temp_root_page: str
    lineage_thread: str
    unlock_pattern: str
    unlock_needles: Tuple[str, ...]
    # Direct release URLs and hashes. prepare_package downloads the archive when
    # it is not already present, so no step asks the user to use a browser.
    unlock_filename: str = ""
    unlock_url: str = ""
    unlock_sha256: str = ""
    ghostlock_pattern: str = ""
    ghostlock_needles: Tuple[str, ...] = ()
    ghostlock_filename: str = ""
    ghostlock_url: str = ""
    ghostlock_sha256: str = ""
    temp_filename: str = ""
    temp_url: str = ""
    temp_sha256: str = ""
    temp_marker: str = ""
    temp_needles: Tuple[str, ...] = ()
    manual_temp: bool = False
    # Text for the manual temporary-root step (onyx uses mali_jit_jm, maverick
    # uses SnuSnuRoot or the CVE-2024-31317 variant).
    manual_title: str = ""
    manual_why: str = ""
    manual_do: str = ""
    manual_risk: str = ""
    manual_check_do: str = ""
    # ADB instructions for the connect step; TV sticks use a different menu.
    connect_do: str = ""
    noun: str = "tablet"
    verdict: Callable[[str, str], Tuple[str, str]] = onyx_verdict
    unbrick: str = (
        "Never write LK, preloader or TZ: there is no working BROM recovery "
        "on this tablet, so damage there is permanent. Restore stock firmware "
        "only through TWRP (rename Amazon's .bin to .zip)."
    )


PROFILES: Dict[str, Profile] = {
    "onyx": Profile(
        codename="onyx",
        products=("onyx", "onix"),
        models=("KFONWI",),
        unlock_filename='amonet-onyx-v1.0.1.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-onyx-v1-0-1-zip.6408443/?hash=e680a37e312608913365684715ca2ef5',
        unlock_sha256='0cb68a3e815f99a8ea3e308a54f37ca824a7fec998d8319e64d46e952f1d7422',
        temp_filename='mali_jit_jm.zip',
        temp_url='https://xdaforums.com/attachments/mali_jit_jm-zip.6411992/',
        temp_sha256='25f51142ff4303ef4199d8fcb08f6c0523e0fa141f6f34b4574d50dd8e0aebeb',
        temp_marker='mali_jit_jm',
        temp_needles=('mali_jit_jm',),
        name="Fire HD 8 / HD 8 Plus (10th gen)",
        unlock_page=ONYX_UNLOCK_PAGE,
        temp_root_page=ONYX_TEMP_ROOT_PAGE,
        lineage_thread=ONYX_LINEAGE_THREAD,
        unlock_pattern="amonet-onyx-*.zip",
        unlock_needles=("amonet", "onyx"),
        verdict=onyx_verdict,
    ),
    "raspite": Profile(
        codename="raspite",
        products=("raspite",),
        models=("KFRAWI", "KFRAPWI", "KFRASWI"),
        unlock_filename='amonet-raspite-v1.1.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-raspite-v1-1-0-zip.6413375/?hash=6ffd3c6e8292d9ee6f2c13f967e45215',
        unlock_sha256='6bdd0a7740b17a259acf54ffbf6b38b836b574de5e14c409efbedbac442db6c6',
        ghostlock_filename='ghostlock-raspite-v1.0.0.zip',
        ghostlock_url='https://xdaforums.com/attachments/ghostlock-raspite-v1-0-0-zip.6408886/?hash=6bfba64677bcdec4eac0fb8ffa84652d',
        ghostlock_sha256='42b38f749a590c07df559c5874a055f5ebcdd782ce5423e98f9a9cb172c17f79',
        name="Fire HD 8 / HD 8 Plus (12th gen)",
        unlock_page=RASPITE_UNLOCK_PAGE,
        temp_root_page=RASPITE_TEMP_ROOT_PAGE,
        lineage_thread=RASPITE_LINEAGE_THREAD,
        unlock_pattern="amonet-raspite-*.zip",
        unlock_needles=("amonet", "raspite"),
        ghostlock_pattern="ghostlock-raspite-*.zip",
        ghostlock_needles=("ghostlock", "raspite"),
        verdict=raspite_verdict,
    ),
    "quartz": Profile(
        codename="quartz",
        products=("quartz",),
        models=("KFQUWI",),
        unlock_filename='amonet-quartz-v1.0.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-quartz-v1-0-0-zip.6414284/',
        unlock_sha256='dca257fceab1bf54150305c5af8a6f57bf533f7f59dcca46b4454a9fb697338d',
        ghostlock_filename='ghostlock-quartz-v1.1.0.zip',
        ghostlock_url='https://xdaforums.com/attachments/ghostlock-quartz-v1-1-0-zip.6423989/?hash=ed5964d3b27e328c853ec6e2ef61252a',
        ghostlock_sha256='69d23a30028aa173fc8c851e725861a6f9387b94cc0c1f59cbeeee866d5e8c13',
        name="Fire 7 (12th gen)",
        unlock_page=QUARTZ_UNLOCK_PAGE,
        temp_root_page=QUARTZ_TEMP_ROOT_PAGE,
        lineage_thread=QUARTZ_LINEAGE_THREAD,
        unlock_pattern="amonet-quartz-*.zip",
        unlock_needles=("amonet", "quartz"),
        ghostlock_pattern="ghostlock-quartz-*.zip",
        ghostlock_needles=("ghostlock", "quartz"),
        verdict=raspite_verdict,
    ),
    "maverick": Profile(
        codename="maverick",
        products=("maverick",),
        models=("KFMAWI",),
        unlock_filename='amonet-maverick-v1.1.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-maverick-v1-1-0-zip.6422515/?hash=402873149206dfb655b8613a3c9a0014',
        unlock_sha256='f5ae63b55b534d2eceeed774d27c67799a71a52eb22993d9131e355eb6f68a81',
        temp_filename='snusnuroot-maverick-1.0.zip',
        temp_url='https://xdaforums.com/attachments/snusnuroot-maverick-1-0-zip.6419397/',
        temp_sha256='ea636348924bebfdc76bfd09f67e5ca95755955f9a409a75f8cada5e11c938a7',
        temp_marker='root.sh',
        temp_needles=('snusnuroot',),
        name="Fire HD 10 (9th gen)",
        unlock_page=MAVERICK_UNLOCK_PAGE,
        temp_root_page=MAVERICK_TEMP_ROOT_PAGE,
        lineage_thread=MAVERICK_LINEAGE_THREAD,
        unlock_pattern="amonet-maverick-*.zip",
        unlock_needles=("amonet", "maverick"),
        manual_title="Run the temporary root exploit (SnuSnuRoot or CVE-2024-31317)",
        manual_why=(
            "The maverick unlock needs a root shell over adb before unlock.bat "
            "can write anything. The temporary-root thread lists two packages: "
            "SnuSnuRoot (CVE-2019-2181) and a CVE-2024-31317 variant. Older "
            "builds also used mtk-su. Pick the one the thread lists for your "
            "Fire OS build."
        ),
        manual_do=(
            "Open %s and the unlock thread, find the Fire OS build the tablet "
            "reports, and follow the matching temporary-root package. Wait "
            "until `adb shell su -c id` prints uid=0. Leave the tablet on and "
            "do not let Fire OS update, then run the next step."
            % MAVERICK_TEMP_ROOT_PAGE
        ),
        manual_risk=(
            "Medium. A kernel exploit can fail or reboot the tablet; nothing "
            "is written to flash. Do not let the tablet update."
        ),
        manual_check_do="If the check fails, run the matching temporary-root package again.",
        verdict=generic_verdict,
    ),
    "sunstone": Profile(
        codename="sunstone",
        products=("sunstone",),
        models=("KFSNWI",),
        unlock_filename='amonet-sunstone-v1.1.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-sunstone-v1-1-0-zip.6410106/?hash=ded39881c20c2baae8e5ec3a52bc22a4',
        unlock_sha256='6665dc2f37024813100d0206399beb9f0d542396306aa5e3a72398e48172a8c1',
        ghostlock_filename='ghostlock-sunstone-v1.0.0.zip',
        ghostlock_url='https://xdaforums.com/attachments/ghostlock-sunstone-v1-0-0-zip.6410719/',
        ghostlock_sha256='69691dfca0175db649c2571b536355049df129aa14eb51caf9ec4471597d61c7',
        name="Fire Max 11 (13th gen)",
        unlock_page=SUNSTONE_UNLOCK_PAGE,
        temp_root_page=SUNSTONE_TEMP_ROOT_PAGE,
        lineage_thread=SUNSTONE_LINEAGE_THREAD,
        unlock_pattern="amonet-sunstone-*.zip",
        unlock_needles=("amonet", "sunstone"),
        ghostlock_pattern="ghostlock-sunstone-*.zip",
        ghostlock_needles=("ghostlock", "sunstone"),
        verdict=raspite_verdict,
    ),
    "tungsten": Profile(
        codename="tungsten",
        products=("tungsten",),
        models=("KFTUWI",),
        unlock_filename='amonet-tungsten-v1.1.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-tungsten-v1-1-0-zip.6412853/?hash=dbdf8fe037bd8327128b579872dedbac',
        unlock_sha256='ec9af4bd0061bf454f88f418a3fbdc0871f1968015d63017cfdee56acd532ed3',
        ghostlock_filename='ghostlock-tungsten-v1.0.0.zip',
        ghostlock_url='https://xdaforums.com/attachments/ghostlock-tungsten-v1-0-0-zip.6410717/?hash=524c667f87064f377acaf33f553ca710',
        ghostlock_sha256='319ad0036c83fa80d24b6a899f4d19fd72a8a6f81cca266451b4d042a34ecbe8',
        name="Fire HD 10 (13th gen)",
        unlock_page=TUNGSTEN_UNLOCK_PAGE,
        temp_root_page=TUNGSTEN_TEMP_ROOT_PAGE,
        lineage_thread=TUNGSTEN_LINEAGE_THREAD,
        unlock_pattern="amonet-tungsten-*.zip",
        unlock_needles=("amonet", "tungsten"),
        ghostlock_pattern="ghostlock-tungsten-*.zip",
        ghostlock_needles=("ghostlock", "tungsten"),
        verdict=raspite_verdict,
    ),
    "kara": Profile(
        codename="kara",
        products=("kara",),
        models=("AFTKA", "K2R2TE"),
        unlock_filename='amonet-kara-v1.1.0.zip',
        unlock_url='https://xdaforums.com/attachments/amonet-kara-v1-1-0-zip.6415087/?hash=09575c3d712d0ebf1ca5fe2dfda99560',
        unlock_sha256='45cb124dba93266436989856f76da82e263cb42c15c8183e04b5e692d72f8c9a',
        ghostlock_filename='ghostlock-kara-v1.0.0.zip',
        ghostlock_url='https://xdaforums.com/attachments/ghostlock-kara-v1-0-0-zip.6384489/?hash=1f04917403ba619fffbe49ee95464df0',
        ghostlock_sha256='c585bf132e350cdcb96c57d63a23b8cb663195eaccd7d4001c7b59c8e5e6facf',
        name="Fire TV Stick 4K Max (1st gen)",
        unlock_page=KARA_UNLOCK_PAGE,
        temp_root_page=KARA_TEMP_ROOT_PAGE,
        lineage_thread=KARA_LINEAGE_THREAD,
        unlock_pattern="amonet-kara-*.zip",
        unlock_needles=("amonet", "kara"),
        ghostlock_pattern="ghostlock-kara-*.zip",
        ghostlock_needles=("ghostlock", "kara"),
        verdict=generic_verdict,
        noun="stick",
        connect_do=(
            "On the Fire TV Stick: Settings > My Fire TV > Developer Options, "
            "turn ADB debugging ON. Connect the micro-USB data cable to the PC, "
            "accept the 'Allow USB debugging?' prompt and tick 'Always allow "
            "from this computer'. Then press Run step."
        ),
    ),
}


def profile_for(codename: str) -> Profile:
    return PROFILES[codename]


def ghostlock_package(profile: Profile) -> Optional[Package]:
    if not profile.ghostlock_pattern:
        return None
    return Package(
        label="GhostLock %s" % profile.codename,
        folder="ghostlock-%s" % profile.codename,
        needles=profile.ghostlock_needles,
        marker="root.bat",
        filename=profile.ghostlock_filename,
        urls=(profile.ghostlock_url,) if profile.ghostlock_url else (),
        sha256=profile.ghostlock_sha256,
    )


def amonet_package(profile: Profile) -> Package:
    return Package(
        label="amonet-%s" % profile.codename,
        folder="amonet-%s" % profile.codename,
        needles=profile.unlock_needles,
        marker="unlock.bat",
        filename=profile.unlock_filename,
        urls=(profile.unlock_url,) if profile.unlock_url else (),
        sha256=profile.unlock_sha256,
    )


def temp_package(profile: Profile) -> Optional[Package]:
    """The temporary-root ZIP for models that use a standalone exploit."""
    if not profile.temp_url:
        return None
    return Package(
        label=profile.temp_filename or "temp root",
        folder="temp-root-%s" % profile.codename,
        needles=profile.temp_needles or (profile.codename,),
        marker=profile.temp_marker or "root.sh",
        filename=profile.temp_filename,
        urls=(profile.temp_url,),
        sha256=profile.temp_sha256,
    )


# ------------------------------------------------------------------------ gates
def gate_device(profile: Profile, ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so nothing can talk to the tablet.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    names = [state for _serial_id, state in devices]
    if "unauthorized" in names:
        raise Stop(
            "The tablet has not trusted this PC yet.",
            "On the tablet, tap Allow on the 'Allow USB debugging?' prompt, then "
            "run this step again.",
        )
    if "offline" in names:
        raise Stop(
            "adb lists the tablet as offline.",
            "Unplug the cable, wait five seconds, plug it back in, then run this "
            "step again.",
        )
    usable = [serial for serial, state in devices if state in ADB_STATES]
    if not usable:
        raise Stop(
            "No Fire device answers adb.",
            "Turn on Developer Options and USB/ADB debugging, connect a data "
            "cable, accept the RSA prompt, then run this step again. On a Fire "
            "TV the menu is Settings > My Fire TV > Developer Options.",
        )
    if ctx.serial and ctx.serial not in usable:
        raise Stop(
            "The tablet Rebirth saved (%s) is not on adb." % ctx.serial,
            "Reconnect that tablet, or run `rebirth detect` and choose this one.",
        )
    if not ctx.serial and len(usable) > 1:
        raise Stop(
            "More than one adb device answers, so the unlock could pick the wrong one.",
            "Unplug the others, or run `rebirth detect` and choose the tablet, "
            "then run this step again.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "").lower()
    model = props.get("ro.product.model", "").upper()
    if "amazon" not in props.get("ro.product.manufacturer", "").lower():
        raise Stop(
            "The device on adb does not identify itself as an Amazon Fire tablet.",
            "It reports manufacturer %r. Connect the tablet and try again."
            % props.get("ro.product.manufacturer", ""),
        )
    if product not in profile.products and model not in profile.models:
        raise Stop(
            "That is not a %s." % profile.name,
            "It reports product %r, model %r. This unlock covers %s (%s) only; "
            "other Fire models use different packages."
            % (
                product or "unknown",
                model or "unknown",
                profile.name,
                " / ".join(profile.models),
            ),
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


def _is_lineage(props: Dict[str, str]) -> bool:
    """True when the properties describe LineageOS rather than Fire OS."""
    blob = " ".join(
        props.get(name, "")
        for name in (
            "ro.build.version.name",
            "ro.build.display.id",
            "ro.build.description",
            "ro.lineage.version",
            "ro.modversion",
        )
    )
    return "lineage" in blob.lower()


def gate_firmware(
    profile: Profile, ctx: Context, allow_update: bool = False
) -> Optional[str]:
    """Refuse builds that cannot get temporary root.

    allow_update is set only on the check step that comes before onyx's local
    update step. It lets an older unsupported build pass with a warning so the
    update step can install PS7331/4494. The temporary-root step always calls
    this gate with allow_update off, so the exploit cannot run on the old build.
    """
    props = _props(ctx)
    if profile.codename == "onyx" and _is_lineage(props):
        name = props.get("ro.build.version.name") or "LineageOS"
        raise Stop(
            "The tablet runs %s, not Fire OS." % name,
            "This is the Fire OS unlock target. Go back and choose "
            "'Root LineageOS 24.0 only (Magisk 31.1)' to install Magisk and "
            "root LineageOS without Fire OS.",
        )
    version = fire_os_version(props)
    level, message = profile.verdict(version, _build_detail(props))
    if level in ("blocked", "unknown"):
        updatable = (
            allow_update
            and profile.codename == "onyx"
            and level == "blocked"
            and bool(version)
            and _compare(version, "7.3.3.1") <= 0
        )
        if updatable:
            ui.warning(
                message
                + " The next step installs Fire OS 7.3.3.1 (PS7331/4494) from "
                "a local file with Wi-Fi off."
            )
            return None
        raise Stop(message, "Do not update or downgrade blindly: " + profile.temp_root_page)
    if level == "warn":
        ui.warning(message)
    else:
        ui.ok(message)
    return None


def gate_temp_root(profile: Profile, ctx: Context) -> Optional[str]:
    """The temporary root shell GhostLock or mali_jit_jm leaves behind."""
    for args in (("su", "-c", "id"), ("id",)):
        code, out, _err = _shell(ctx, *args, timeout=20)
        text = (out or "").strip()
        if code == 0 and "uid=0" in text:
            ui.ok("Temporary root shell is alive: %s" % text)
            return None
    hint = (
        "Run the temporary-root step again and wait for its root prompt. "
        "If the tablet rebooted, the shell is gone: the step sets it up "
        "again. The exploit is unstable, so a few tries may be needed."
    )
    raise Stop("The tablet has no temporary root shell.", hint)


def _matches(profile: Profile, product: str, model: str) -> bool:
    value = product.strip().lower()
    model_id = model.strip().upper()
    if value and value in profile.products:
        return True
    if model_id and model_id in profile.models:
        return True
    return not value and not model_id


def gate_recovery(profile: Profile, ctx: Context) -> Optional[str]:
    if not _serial(ctx, ("recovery",)):
        raise Stop(
            "The tablet is not in TWRP.",
            "The unlock reboots into TWRP by itself. If it booted Fire OS "
            "instead, run `adb reboot recovery` if Fire OS is rooted, or power "
            "it off and hold VOLUME UP while connecting the power cable.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "")
    model = props.get("ro.product.model", "")
    if not _matches(profile, product, model):
        raise Stop(
            "The recovery that answered does not belong to this tablet (it "
            "reports product %r, model %r)." % (product or "unknown", model or "unknown"),
            "Unplug it and connect the tablet this plan is for.",
        )
    version = (props.get("ro.twrp.version") or "").strip()
    ui.ok("TWRP %s is running." % version if version else "TWRP is running.")
    return None


def gate_booted(profile: Profile, ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so the tablet cannot be reached.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    devices = _devices()
    names = [state for _serial_id, state in devices]
    if "unauthorized" in names:
        raise Stop(
            "The tablet has not trusted this PC yet.",
            "On the tablet, tap Allow on the USB debugging prompt, then run this "
            "step again.",
        )
    if _serial(ctx, ("recovery",)):
        raise Stop(
            "The tablet is still in TWRP.",
            "Choose Reboot > System (or run `adb reboot`) and wait for Fire OS "
            "to finish starting, then run this step again.",
        )
    if not _serial(ctx, ("device",)):
        raise Stop(
            "No booted tablet answers adb.",
            "Let Fire OS start, connect the USB cable, accept the RSA prompt, "
            "then run this step again.",
        )
    props = _props(ctx)
    product = props.get("ro.product.device", "")
    model = props.get("ro.product.model", "")
    if not _matches(profile, product, model):
        raise Stop(
            "The device on adb does not match this target (it reports %r, %r)."
            % (product or "unknown", model or "unknown"),
            "Unplug it and connect the tablet this target is for.",
        )
    return None


def gate_root(profile: Profile, ctx: Context) -> Optional[str]:
    gate_booted(profile, ctx)
    code, out, _err = _shell(ctx, "su", "-c", "id", states=("device",), timeout=25)
    text = (out or "").strip()
    if code == 0 and "uid=0" in text:
        ui.ok("Persistent root: %s" % text)
        return None
    raise Stop(
        "The tablet booted, but `su -c id` did not return uid 0.",
        "Open Magisk > Superuser, turn on Show system apps, find Shell and allow "
        "it. If Magisk is not installed, boot TWRP and run the Magisk step again.",
    )


def _packages(ctx: Context, *flags: str) -> Optional[Set[str]]:
    code, out, _err = _shell(
        ctx, "pm", "list", "packages", *flags, states=("device",), timeout=30
    )
    if code != 0:
        return None
    return {
        line.strip().split(":", 1)[1].strip()
        for line in (out or "").splitlines()
        if line.strip().startswith("package:")
    }


def gate_ota(profile: Profile, ctx: Context) -> Optional[str]:
    """Block the Fire OS update packages with root so an OTA cannot undo all this."""
    gate_root(profile, ctx)
    installed = _packages(ctx)
    if installed is None:
        raise Stop(
            "Could not read the package list from the tablet.",
            "Keep the cable connected and answer any adb prompt, then run this "
            "step again.",
        )
    wanted = [package for package in OTA_TABLET if package in installed]
    if not wanted:
        ui.warning(
            "This build has none of the packages that carry Fire OS updates, so "
            "nothing was blocked. Keep the tablet off Wi-Fi until you know how "
            "it gets them."
        )
        return None
    for package in wanted:
        _shell(
            ctx,
            'su -c "pm disable-user --user 0 %s"' % package,
            states=("device",),
            timeout=60,
        )
    disabled = _packages(ctx, "-d") or set()
    blocked = [package for package in wanted if package in disabled]
    if not blocked:
        raise Stop(
            "Fire OS refused every update package (%s), so the tablet can still "
            "update itself over Wi-Fi." % ", ".join(wanted),
            "Give Shell root in Magisk: open Superuser and allow Shell. If it "
            "still refuses, block Amazon's update servers at the router.",
        )
    ui.ok("Fire OS updates are blocked: %s." % ", ".join(blocked))
    if OTA_TABLET[0] in blocked:
        _shell(ctx, 'su -c "pm clear %s"' % OTA_TABLET[0], states=("device",), timeout=60)
        ui.ok("Cleared the updater's data, which removes any downloaded update.")
    denied = [package for package in wanted if package not in disabled]
    if denied:
        ui.warning("Still enabled, so the tablet can still update: %s." % ", ".join(denied))
    return None


# ------------------------------------------------------------------------ files
def _prepare_ghostlock(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    package = ghostlock_package(profile)
    if package is None:
        raise Stop("This tablet has no GhostLock package.")
    return prepare_package(ctx, package)


def _prepare_temp(ctx: Context) -> str:
    """Download, verify and unpack the standalone temporary-root package."""
    profile = profile_for(ctx.device.codename)
    package = temp_package(profile)
    if package is None:
        raise Stop("This model has no separate temporary-root package.")
    return prepare_package(ctx, package)


def _quote(value: str) -> str:
    """Quote a path or value for the command shell the runner uses."""
    return quote(value)


def _onyx_temp_command(ctx: Context) -> str:
    """Push mali_jit_jm, reboot, and start it as soon as adb returns."""
    profile = profile_for(ctx.device.codename)
    package = temp_package(profile)
    if package is None:
        raise Stop("This tablet has no temporary-root package.")
    binary = find_file(ctx.path(package.folder), "mali_jit_jm")
    if not binary:
        raise Stop("The mali_jit_jm binary is missing from the unpacked package.")
    adb = _adb()
    args = _serial_args(ctx)
    base = ' '.join([_quote(adb)] + args)
    return (
        base
        + " push "
        + _quote(binary)
        + " /data/local/tmp/mali_jit_jm && "
        + base
        + " shell chmod 755 /data/local/tmp/mali_jit_jm && "
        + base
        + " reboot && "
        + base
        + " wait-for-device && "
        + base
        + " shell -t /data/local/tmp/mali_jit_jm"
    )


def _maverick_temp_command(ctx: Context) -> str:
    """Run SnuSnuRoot's one-shot script through the shell it expects."""
    profile = profile_for(ctx.device.codename)
    package = temp_package(profile)
    if package is None:
        raise Stop("This tablet has no temporary-root package.")
    folder = ctx.path(package.folder)
    script = find_file(folder, "root.sh")
    if not script:
        raise Stop("The SnuSnuRoot package does not contain root.sh.")
    bash = shutil.which("bash")
    if not bash:
        raise Stop(
            "SnuSnuRoot needs a bash shell, and this PC has none.",
            "Install Git for Windows or WSL, then run this step again. Rebirth "
            "does the download and the exploit itself.",
        )
    adb = detect.find_tool("adb") or "adb"
    serial = serial_token(_serial(ctx))
    directory = os.path.dirname(script)
    name = os.path.basename(script)
    if os.name == "nt":
        prefix = 'cd /d %s && set "ADB=%s" && ' % (_quote(directory), adb)
        if serial:
            prefix += 'set "SERIAL=%s" && ' % serial
        return prefix + "%s %s 1" % (_quote(bash), name)
    prefix = 'cd %s && ADB=%s ' % (_quote(directory), _quote(adb))
    if serial:
        prefix += "SERIAL=%s " % serial
    return prefix + "%s ./%s 1" % (_quote(bash), name)


def _prepare_amonet(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    return prepare_package(ctx, amonet_package(profile))


def _ghostlock_command(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    package = ghostlock_package(profile)
    if package is None:
        raise Stop("This tablet has no GhostLock package.")
    names = ("root.bat",) if os.name == "nt" else ("root.sh", "mac.sh")
    return script_command(ctx.path(package.folder), names)


def _unlock_command(ctx: Context) -> str:
    profile = profile_for(ctx.device.codename)
    names = ("unlock.bat",) if os.name == "nt" else ("unlock.sh",)
    return script_command(ctx.path(amonet_package(profile).folder), names)


# ------------------------------------------------------------------------ steps
def _connect_step(profile: Profile) -> Step:
    return Step(
        id="fire-connect",
        title="Turn on USB debugging and connect the tablet",
        what="Make adb see the %s over USB before anything else runs." % profile.name,
        why=(
            "Every step talks to the tablet over adb: the build check, the "
            "temporary root and unlock.bat. Without USB debugging on and the "
            "prompt accepted, adb sees nothing."
        ),
        do=profile.connect_do
        or (
            "On the tablet: Settings > Device Options > About Fire Tablet, tap "
            "Serial Number 7 times. Go back to Settings > Device Options > "
            "Developer Options, turn Developer options ON, then turn USB "
            "debugging ON. Connect a USB data cable to the PC, accept the "
            "'Allow USB debugging?' prompt and tick 'Always allow from this "
            "computer'. Then press Run step."
        ),
        expect="`adb devices` lists the device as `device`, and its model is %s."
        % " / ".join(profile.models),
        risk="None. This step only reads.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_device(profile, ctx),
    )


def _firmware_step(profile: Profile) -> Step:
    return Step(
        id="fire-firmware",
        title="Check the Fire OS build before anything else",
        what="Read the Fire OS version over adb and decide whether the temporary root still works.",
        why=(
            "The unlock needs the temporary root exploit first. Amazon patches "
            "those exploits in Fire OS updates, so the build decides whether "
            "the route is open at all."
        ),
        do="Nothing. Rebirth reads the build over adb.",
        expect="A supported Fire OS version, or a refusal that says why not.",
        risk="None. Reading a property writes nothing.",
        source=profile.temp_root_page,
        gate=lambda ctx: gate_firmware(
            profile, ctx, allow_update=(profile.codename == "onyx")
        ),
    )


def _drivers_step(profile: Profile) -> Step:
    return Step(
        id="fire-drivers",
        title="Windows drivers, and the exploit's false positive",
        what=(
            "Install the Windows drivers Rebirth needs: adb, fastboot and the "
            "unlocked fastboot interface."
        ),
        why=(
            "Windows does not bind the tablet's adb and fastboot interfaces with "
            "a generic driver. The unlocked fastboot interface (USB 1949:05e0 on "
            "trona, 1949:0580 on onyx) has no Microsoft or Amazon driver at all, "
            "so fastboot cannot see the tablet after the unlock until a WinUSB "
            "driver is installed. The exploit ZIP is unsigned, so Defender and "
            "browsers may flag it."
        ),
        do=(
            "Press Run step. Rebirth installs the missing pieces and asks Windows "
            "for Administrator once. If Defender quarantines the ZIP, allow that "
            "file only and extract it again."
        ),
        expect=(
            "adb sees the tablet, and the WinUSB fastboot driver is in the "
            "driver store."
        ),
        risk=(
            "None from the drivers. Do not disable Defender as a whole; allow the "
            "two downloaded files only."
        ),
        source=profile.unlock_page,
        note=(
            "The WinUSB fastboot driver is signed locally and its certificate "
            "is trusted on this PC, which is what lets fastboot see the tablet. "
            "It is installed with the other driver pieces."
        ),
        gate=lambda ctx: drivers.gate(ctx),
        command=drivers.install_command,
    )


def _temp_root_steps(profile: Profile) -> List[Step]:
    """Temporary-root steps. Every package is fetched and unpacked by Rebirth."""
    if profile.codename == "onyx":
        run_step = Step(
            id="temp-root-run",
            title="Run mali_jit_jm for a temporary root shell",
            what="Rebirth downloads mali_jit_jm, pushes it, reboots the tablet and runs it over adb.",
            why=(
                "The unlock needs a root shell before unlock.bat can write. "
                "mali_jit_jm (CVE-2023-6241) installs a temporary su on this "
                "Fire OS build; it is lost on reboot."
            ),
            do=(
                "Press Run step and keep the tablet connected. Rebirth does the "
                "download and reboot. A console opens with the exploit output; "
                "wait for the root prompt, then run the next step. Do not touch "
                "the tablet while the exploit runs."
            ),
            expect="The console shows rooted and the next step prints uid=0.",
            risk=(
                "Medium. A kernel exploit can fail or reboot the tablet; "
                "nothing is written to flash. It can take a few attempts."
            ),
            source=profile.temp_root_page,
            confirm="Run mali_jit_jm now? The tablet will reboot and unlock its shell.",
            # Step 2 may already be marked done from an older build, so check
            # the build again here. An unsupported kernel cannot get root, and
            # the exploit would only reboot the tablet for nothing.
            gate=lambda ctx: gate_firmware(profile, ctx),
            prepare=_prepare_temp,
            command=_onyx_temp_command,
            console=True,
            # The exploit ends in an interactive root shell. Keep that window
            # open; the next step checks `su -c id` over adb.
            detached=True,
            note=(
                "Leave the exploit console open at the root prompt. If the "
                "race misses, run this step again after the tablet boots."
            ),
        )
    elif profile.codename == "maverick":
        run_step = Step(
            id="temp-root-run",
            title="Run SnuSnuRoot for a temporary root shell",
            what="Rebirth downloads SnuSnuRoot-Maverick and runs its one-shot root script.",
            why=(
                "SnuSnuRoot uses CVE-2019-2181 to set SELinux permissive and "
                "start a temporary root shell. The maverick unlock needs it."
            ),
            do=(
                "Press Run step and keep the tablet connected. Rebirth downloads "
                "the package, reboots the tablet and runs root.sh. Wait until "
                "the console reports ROOT or a root shell, then run the next step."
            ),
            expect="The console reports ROOT or a root shell, and the next step prints uid=0.",
            risk=(
                "Medium. The exploit reboots the tablet and can take a few "
                "attempts; it writes nothing to the flash."
            ),
            source=profile.temp_root_page,
            confirm="Run SnuSnuRoot now? The tablet will reboot several times.",
            prepare=_prepare_temp,
            command=_maverick_temp_command,
            console=True,
            detached=True,
            note=(
                "Keep the console open. If the first boot misses the race, run "
                "this step again; the script handles repeated boots."
            ),
        )
    else:
        gh = ghostlock_package(profile)
        if gh is None:
            raise Stop("This model has no temporary-root package.")
        run_step = Step(
            id="temp-root-run",
            title="Run GhostLock for a temporary root shell",
            what="Rebirth downloads and unpacks GhostLock %s, then runs its root script." % profile.codename,
            why=(
                "GhostLock (CVE-2026-43499) gives root in the running Fire OS. "
                "unlock.bat uses that shell; it does not survive a reboot. "
                "GhostLock also disables OTA downloads while it runs."
            ),
            do=(
                "Press Run step and keep the device connected. Rebirth fetches "
                "the ZIP, checks its SHA-256, unpacks it and opens the GhostLock "
                "console. Wait for the root prompt, then go to the next step. "
                "The exploit is unstable, so a few tries may be needed."
            ),
            expect="The GhostLock console shows a root prompt, and the next step prints uid=0.",
            risk=(
                "Medium. The exploit is unstable but writes nothing persistent; "
                "a failed run boots Fire OS normally. Do not unplug the cable."
            ),
            source=profile.temp_root_page,
            confirm="Run GhostLock now? Keep the cable connected.",
            prepare=_prepare_ghostlock,
            command=_ghostlock_command,
            console=True,
            detached=True,
            note=(
                "Leave the GhostLock window open at the root prompt while the "
                "next steps run. Do not type `exit` there and do not reboot."
            ),
        )
    return [
        run_step,
        Step(
            id="temp-root-check",
            title="Confirm the temporary root shell",
            what="`adb shell su -c id` must print uid=0 before the unlock is allowed.",
            why=(
                "unlock.bat needs the shell the temporary-root step leaves behind. "
                "A reboot or a failed exploit leaves the device without it."
            ),
            do="If the shell is missing, run the previous step again.",
            expect="uid=0 over adb, with no reboot since the exploit finished.",
            risk="None. This step only reads.",
            source=profile.temp_root_page,
            # This gate proves the detached exploit above actually worked.
            confirms=("temp-root-run",),
            gate=lambda ctx: gate_temp_root(profile, ctx),
        ),
    ]


def _package_step(profile: Profile) -> Step:
    return Step(
        id="unlock-package",
        title="Get and extract amonet-%s" % profile.codename,
        what="Unpack the amonet-%s release so unlock.bat can be run." % profile.codename,
        why=(
            "Rebirth downloads the release ZIP itself and checks its SHA-256 "
            "and its contents before unlock.bat is allowed to run."
        ),
        do=(
            "Nothing. Rebirth downloads and unpacks amonet-%s, then checks that "
            "unlock.bat and its payloads are present." % profile.codename
        ),
        expect="`unlock.bat` exists in the extracted folder and the hash matches.",
        risk="None. Nothing is run yet.",
        source=profile.unlock_page,
        prepare=_prepare_amonet,
    )


def _unlock_step(profile: Profile) -> Step:
    return Step(
        id="unlock",
        title="Run unlock.bat (the unlock)",
        what="Write the exploit, unlock fastboot and install TWRP.",
        why=(
            "unlock.bat uses the temporary root shell to write the boot chain "
            "exploit, enable unlocked fastboot and replace stock recovery with "
            "TWRP. This part persists across reboots."
        ),
        do=(
            "Do not reboot the tablet since the temporary root. Click Run step, "
            "accept the script's disclaimer in the console, leave the tablet "
            "alone, and wait for the unlock to finish and the tablet to reboot "
            "into TWRP. Do not unplug the cable or let the PC sleep."
        ),
        expect="The console reports the unlock finished, and the tablet shows TWRP.",
        risk=(
            "HIGH. This writes boot-chain partitions. An interrupted write can "
            "brick the tablet. " + profile.unbrick
        ),
        source=profile.unlock_page,
        confirm="Run unlock.bat now? Do not interrupt it once it starts.",
        destructive=True,
        gate=lambda ctx: gate_temp_root(profile, ctx),
        command=_unlock_command,
        console=True,
        note=(
            "If it stops before writing, reconnect and try again. After the "
            "unlock, hold VOLUME UP while applying power for TWRP and VOLUME "
            "DOWN for hacked fastboot."
        ),
    )


def _twrp_step(profile: Profile) -> Step:
    return Step(
        id="twrp",
        title="Confirm TWRP is running",
        what="Recovery should answer adb and report the TWRP version.",
        why=(
            "TWRP is where the backup, stock firmware and Magisk go. If the "
            "tablet booted Fire OS instead, the unlock did not take."
        ),
        do=(
            "If TWRP is not up, power the tablet off, hold VOLUME UP, and "
            "connect the USB or power cable. `adb devices` should show it as "
            "`recovery`."
        ),
        expect="`adb devices` lists the tablet as `recovery`, and TWRP is on screen.",
        risk="None. This step only reads.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_recovery(profile, ctx),
    )


def _backup_step(profile: Profile) -> Step:
    return Step(
        id="twrp-backup",
        title="Back up boot and system in TWRP",
        what="Save the stock boot image before Magisk patches it.",
        why=(
            "Magisk replaces the boot image. If the patched image does not "
            "start, the TWRP backup is the quick way back to a booting tablet."
        ),
        do=(
            "In TWRP open Backup, select Boot and System (leave Data out if you "
            "want it fast), and swipe to back up. Keep the backup folder. Then "
            "run this step."
        ),
        expect="TWRP reports 'Backup Complete' and the backup is listed under Restore.",
        risk="None. This step only copies partitions.",
        source=profile.unlock_page,
        manual=True,
        note=(
            "An unlocked tablet also accepts stock firmware in TWRP: rename "
            "Amazon's update-kindle-*.bin to .zip and install it."
        ),
    )


def _magisk_step(profile: Profile) -> Step:
    step = magisk.magisk_flash_step(profile.name)
    return Step(
        id=step.id,
        title=step.title,
        what=step.what,
        why=step.why,
        do=step.do,
        expect=step.expect,
        risk=step.risk,
        source=step.source,
        destructive=True,
        gate=lambda ctx: gate_recovery(profile, ctx),
        prepare=magisk.prepare_magisk,
        command=magisk.install_command,
        note="The Magisk APK is a flashable ZIP; Rebirth pushes it as magisk.zip.",
    )


def _reboot_step(profile: Profile) -> Step:
    return Step(
        id="magisk-reboot",
        title="Reboot into Fire OS",
        what="Leave TWRP and let the tablet boot with the patched boot image.",
        why="Magisk applies its root patch on the first boot after the flash.",
        do="Nothing. The tablet reboots and Fire OS starts.",
        expect="The lock screen or home screen appears.",
        risk="None. Do not pull the cable or power while it boots.",
        source=profile.unlock_page,
        command=magisk.reboot_command,
    )


def _app_step(profile: Profile) -> Step:
    return Step(
        id="magisk-app",
        title="Install the Magisk app",
        what="Install Magisk Manager over adb so Superuser and modules can be managed.",
        why=(
            "The patched boot image runs Magisk. The app adds the Superuser tab "
            "and module manager, and shows whether root is active."
        ),
        do=(
            "Let Fire OS finish starting. Keep USB debugging on, accept the RSA "
            "prompt if it appears, then run this step. It installs the same "
            "Magisk-v31.1.apk that was flashed."
        ),
        expect="Magisk v31.1 is installed on the tablet and opens.",
        risk="None. Installs one app over adb.",
        source=MAGISK_PAGE,
        gate=lambda ctx: gate_booted(profile, ctx),
        prepare=magisk.prepare_magisk,
        command=magisk.app_install_command,
    )


def _verify_step(profile: Profile) -> Step:
    return Step(
        id="root-verify",
        title="Verify the persistent root",
        what="`adb shell su -c id` has to print uid=0 after the reboot.",
        why=(
            "This separates an unlocked tablet from a rooted one. If su is "
            "missing, Magisk did not patch the boot image, or Shell has no root "
            "grant."
        ),
        do=(
            "In Magisk open Superuser, turn on Show system apps, find Shell and "
            "allow it, then run this step again. If Magisk is not installed, "
            "boot TWRP and repeat the Magisk step."
        ),
        expect="uid=0 from `adb shell su -c id`.",
        risk="None. This step only reads.",
        source=profile.unlock_page,
        gate=lambda ctx: gate_root(profile, ctx),
    )


def _ota_step(profile: Profile) -> Step:
    return Step(
        id="ota-block",
        title="Block Fire OS updates, or an update removes the root",
        what="Disable the packages that download and install Fire OS updates.",
        why=(
            "An update writes a new boot image, so Magisk's root stops working, "
            "and new Fire OS builds patch the temporary root exploit. An "
            "unlocked tablet you cannot update is better than a locked one."
        ),
        do=(
            "Nothing. Rebirth runs `pm disable-user` and `pm clear` on the "
            "update packages as root. Keep the tablet off Wi-Fi until this step "
            "passes."
        ),
        expect="`pm list packages -d` lists the update packages as disabled.",
        risk=(
            "None to Fire OS. `pm enable` turns the packages back on if you ever "
            "want Amazon's updates again."
        ),
        source=profile.unlock_page,
        gate=lambda ctx: gate_ota(profile, ctx),
        note=(
            "A factory reset re-enables them. If the tablet refuses, block "
            "Amazon's update servers at the router instead."
        ),
    )


def unlock_steps(device: Device, ctx: Context) -> List[Step]:
    """Steps that unlock the bootloader and end in TWRP."""
    profile = profile_for(device.codename)
    steps = [
        _connect_step(profile),
        _firmware_step(profile),
        _drivers_step(profile),
    ]
    if profile.codename == "onyx":
        from . import onyx_update

        steps.append(onyx_update.update_step(device, ctx))
    return (
        steps
        + _temp_root_steps(profile)
        + [
            _package_step(profile),
            _unlock_step(profile),
            _twrp_step(profile),
        ]
    )


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    profile = profile_for(device.codename)
    return unlock_steps(device, ctx) + [
        _backup_step(profile),
        _magisk_step(profile),
        _reboot_step(profile),
        _app_step(profile),
        _verify_step(profile),
        _ota_step(profile),
    ]
