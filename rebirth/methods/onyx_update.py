"""Fire HD 8 10th gen (onyx): local Fire OS 7.3.3.1 (PS7331/4494) update.

Build PS7331/4460 runs a kernel the mali_jit_jm temporary-root exploit does
not know. Amazon's online updater can move the tablet past PS7331/4494 to a
newer build that patches the exploit, so this module never uses the online
updater. It fetches the exact official 4494 full update from FTVDB's Amazon
link, verifies the pinned MD5 and SHA-256, copies it to the tablet's internal
storage root with adb, and uses Fire OS's own sideload screen to install it
while Wi-Fi stays off.

The sideload file lands in /sdcard/ with the name Fire OS expects
(update-.*\\.bin). The OTA app notices it and Settings > System Updates shows
an UPDATE button. Rebirth opens that screen, finds the button in the UI
hierarchy and taps it with `input tap`. If the tap cannot be made, the person
can tap UPDATE on the tablet; the step still waits for the tablet to restart
and checks the new build over adb.
"""

from __future__ import annotations

import os
import re
import time
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

from .. import detect, downloads, ui
from ..catalog import Device
from ..runner import Context, Step, Stop
from ..state import serial_token

FTVDB_PAGE = "https://ftvdb.com/firetablet/firmware/com.amazon.onyx.android.os/"
FTVDB_DEVICE = "com.amazon.onyx.android.os"
UPDATE_VERSION = "7.3.3.1"
UPDATE_BUILD = "4494"
UPDATE_BUILD_CODE = "31575871108"
UPDATE_FILENAME = "update-kindle-onyx-PS7331_user_4494_0031575871108.bin"
UPDATE_URL = (
    "https://d1s31zyz7dcc2d.cloudfront.net/2026/11/11/"
    "c6793dbb-f3f0-4b9d-8013-d684c31234cb/" + UPDATE_FILENAME
)
# FTVDB publishes this MD5 for the 4494 record. The SHA-256 was measured from
# that same Amazon file and is pinned here so a swapped mirror is refused.
UPDATE_MD5 = "7ad8330144c4a0ea9d3b40b687e8e83b"
UPDATE_SHA256 = "e42681da8178918d869708d7ff0f2e3457ad833804db61d7d5b21f56427c26ae"
UPDATE_LABEL = "Fire OS %s (PS7331/%s) for onyx" % (UPDATE_VERSION, UPDATE_BUILD)
REMOTE_PATH = "/sdcard/" + UPDATE_FILENAME
UPDATE_WAIT_SECONDS = 20 * 60
POLL_SECONDS = 5
UI_DUMP_PATH = "/sdcard/rebirth-system-updates.xml"
BUTTON_ID = "com.amazon.settings.systemupdates:id/button_wrapper_button"
BUILD_RE = re.compile(r"PS7331[./](\d{4})")


# --------------------------------------------------------------------------- helpers
def display_build(text: str) -> str:
    """The four-digit build code out of `PS7331.4460N` or `PS7331/4494`."""
    match = BUILD_RE.search(text or "")
    return match.group(1) if match else ""


def update_sources() -> List[downloads.Source]:
    """Pinned Amazon file first, then any live FTVDB mirror of the same file."""
    sources = [
        downloads.Source(
            UPDATE_URL,
            "Amazon update server",
            sha256=UPDATE_SHA256,
            md5=UPDATE_MD5,
        )
    ]
    seen = {UPDATE_URL}
    for extra in downloads.ftvdb_sources(
        FTVDB_DEVICE, "*_%s_*.bin" % UPDATE_BUILD, "FTVDB mirror", UPDATE_SHA256
    ):
        if extra.url in seen:
            continue
        if str(extra.md5).lower() not in ("", UPDATE_MD5.lower()):
            continue
        extra.md5 = UPDATE_MD5
        extra.sha256 = UPDATE_SHA256
        sources.append(extra)
        seen.add(extra.url)
    return sources


def update_asset() -> downloads.Asset:
    """The exact 4494 update as a download Asset with pinned checksums."""
    return downloads.Asset(
        filename=UPDATE_FILENAME,
        label=UPDATE_LABEL,
        sources=update_sources(),
        magic="PK",
    )


def update_button_xy(xml_text: str) -> Optional[Tuple[int, int]]:
    """Center of the System Updates UPDATE button from a uiautomator dump."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    for node in root.iter("node"):
        if node.attrib.get("resource-id", "") != BUTTON_ID:
            continue
        if node.attrib.get("text", "").strip().upper() != "UPDATE":
            continue
        match = re.match(
            r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", "")
        )
        if not match:
            return None
        left, top, right, bottom = (int(value) for value in match.groups())
        return (left + right) // 2, (top + bottom) // 2
    return None


def _adb_command(ctx: Context, *args: str) -> List[str]:
    adb = detect.find_tool("adb") or "adb"
    command = [adb]
    serial = serial_token(ctx.serial)
    if serial:
        command.extend(["-s", serial])
    command.extend(args)
    return command


def _shell(ctx: Context, *args: str, timeout: int = 30):
    return detect.run(_adb_command(ctx, "shell", *args), timeout=timeout)


def _current_props(ctx: Context):
    from . import fire_unlock

    return fire_unlock._props(ctx)


def _already_updated(ctx: Context) -> Optional[str]:
    """Skip the step when the tablet already has a supported onyx kernel."""
    from . import fire_unlock

    props = _current_props(ctx)
    version = fire_unlock.fire_os_version(props)
    level, _message = fire_unlock.onyx_verdict(
        version, fire_unlock._build_detail(props)
    )
    if level == "ok":
        return "Fire OS %s already has a supported mali_jit_jm kernel." % version
    return None


def _gate_update(ctx: Context) -> Optional[str]:
    """Only allow an older unsupported build, with Wi-Fi off."""
    from . import fire_unlock

    profile = fire_unlock.profile_for("onyx")
    problem = fire_unlock.gate_booted(profile, ctx)
    if problem:
        return problem
    props = _current_props(ctx)
    version = fire_unlock.fire_os_version(props)
    level, message = fire_unlock.onyx_verdict(
        version, fire_unlock._build_detail(props)
    )
    if level == "ok":
        return None
    if level == "unknown":
        return message
    if level == "blocked" and fire_unlock._compare(version, UPDATE_VERSION) > 0:
        return message
    if level == "warn":
        return message
    code, out, _err = _shell(ctx, "settings", "get", "global", "wifi_on", timeout=15)
    if code == 0 and (out or "").strip() == "1":
        return (
            "Wi-Fi is on. Turn Wi-Fi off on the tablet, then run this step again. "
            "With Wi-Fi off, Fire OS cannot download a newer, patched update."
        )
    return None


def _free_kb(ctx: Context) -> int:
    """Free space under /sdcard in KB, or 0 when it cannot be read."""
    code, out, _err = _shell(ctx, "df", "-k", "/sdcard", timeout=20)
    if code != 0:
        return 0
    lines = [line.split() for line in (out or "").splitlines() if line.strip()]
    if len(lines) < 2:
        return 0
    # Android toybox df columns: Filesystem 1K-blocks Used Available Use% Mounted
    columns = lines[-1]
    if len(columns) >= 4 and columns[3].isdigit():
        return int(columns[3])
    return 0


def _remote_size(ctx: Context) -> int:
    code, out, _err = _shell(ctx, "stat", "-c", "%s", REMOTE_PATH, timeout=20)
    text = (out or "").strip()
    if code == 0 and text.isdigit():
        return int(text)
    return 0


def _ensure_local_file(ctx: Context) -> str:
    """Download the 4494 update once and verify its pinned hashes."""
    path = ctx.path(UPDATE_FILENAME)
    if os.path.isfile(path):
        if (
            os.path.getsize(path) > 0
            and downloads.md5(path) == UPDATE_MD5
            and downloads.sha256(path) == UPDATE_SHA256
        ):
            ui.ok("%s is already here and matches the pinned hashes." % UPDATE_FILENAME)
            return path
        try:
            os.remove(path)
        except OSError:
            pass
    asset = update_asset()
    return downloads.download(asset, path, emit=ctx.emit, cancel=ctx.cancel)


def _copy_to_tablet(ctx: Context, local: str) -> None:
    """Push the update to /sdcard and check that every byte arrived."""
    size = os.path.getsize(local)
    if _remote_size(ctx) == size:
        ui.ok("The update is already on the tablet with the right size.")
        return
    free = _free_kb(ctx)
    if free and free * 1024 < size + 64 * 1024 * 1024:
        raise Stop(
            "The tablet does not have enough free space for the update.",
            "It needs about %.1f MB free on internal storage. Free some "
            "space on the tablet, then run this step again."
            % ((size + 64 * 1024 * 1024) / (1024.0 * 1024.0)),
        )
    ui.info("Copying the update to the tablet (%.1f MB). This takes a minute." % (
        size / (1024.0 * 1024.0)
    ))
    # adb push takes longer on USB 2.0 ports; allow 30 minutes.
    code, out, err = detect.run(
        _adb_command(ctx, "push", local, REMOTE_PATH), timeout=1800
    )
    if code != 0:
        raise Stop(
            "Could not copy the update to the tablet.",
            (err or out or "").strip()
            + "\n\nCheck the USB cable and free space, then run this step again.",
        )
    if _remote_size(ctx) != size:
        raise Stop(
            "The update copy on the tablet is not the full size.",
            "Do not tap UPDATE yet. Run this step again to copy it again.",
        )
    ui.ok("The update is on the tablet: %s" % REMOTE_PATH)


def _open_system_updates(ctx: Context) -> bool:
    """Open Fire OS's System Updates screen and wait for the UPDATE button."""
    _shell(ctx, "rm", "-f", UI_DUMP_PATH, timeout=15)
    _shell(ctx, "am", "start", "-a", "com.amazon.settings.SYSTEM_UPDATES", timeout=20)
    time.sleep(3)
    for _attempt in range(4):
        code, _out, _err = _shell(
            ctx, "uiautomator", "dump", UI_DUMP_PATH, timeout=30
        )
        if code == 0:
            code, xml_text, _err = _shell(ctx, "cat", UI_DUMP_PATH, timeout=20)
            if code == 0:
                point = update_button_xy(xml_text)
                if point:
                    _shell(
                        ctx,
                        "input",
                        "tap",
                        str(point[0]),
                        str(point[1]),
                        timeout=20,
                    )
                    _shell(ctx, "rm", "-f", UI_DUMP_PATH, timeout=15)
                    return True
        time.sleep(3)
    _shell(ctx, "rm", "-f", UI_DUMP_PATH, timeout=15)
    return False


def _wait_for_update(ctx: Context) -> str:
    """Wait for the tablet to restart and report the supported build."""
    from . import fire_unlock

    ui.info("Waiting for the tablet to restart and install the update...")
    lines = [
        "On the tablet, open Settings > Device Options > System Updates and "
        "tap UPDATE. Keep the cable connected and Wi-Fi off.",
        "The tablet restarts and installs the update. This can take 10 to 20 "
        "minutes.",
    ]
    ui.info(lines[0])
    ui.info(lines[1])
    deadline = time.monotonic() + UPDATE_WAIT_SECONDS
    last_seen = ""
    while time.monotonic() < deadline:
        if ctx.cancel is not None and ctx.cancel():
            raise Stop(
                "The update wait was stopped by you.",
                "The update file is still on the tablet and on this PC. Run "
                "this step again when you are ready.",
            )
        code, out, _err = _shell(
            ctx, "getprop", "ro.build.display.id", timeout=15
        )
        display = (out or "").strip()
        if code == 0 and display and display != last_seen:
            last_seen = display
            build = display_build(display)
            if build and build in fire_unlock.ONYX_MALI_BUILDS:
                ui.ok("Fire OS now reports %s (build %s)." % (display, build))
                return display
            if build:
                ui.info("Tablet reports %s..." % display)
        time.sleep(POLL_SECONDS)
    raise Stop(
        "The tablet did not finish the update in time.",
        "The update file is still on the tablet at %s. On the tablet open "
        "Settings > Device Options > System Updates and tap UPDATE. Keep "
        "Wi-Fi off. Run this step again to check the result." % REMOTE_PATH,
    )


def _prepare_update(ctx: Context) -> None:
    """Download, verify, copy and install the 4494 update, then confirm it."""
    note = _already_updated(ctx)
    if note:
        ui.ok(note)
        return
    local = _ensure_local_file(ctx)
    _copy_to_tablet(ctx, local)
    if not _open_system_updates(ctx):
        ui.warning(
            "Could not find the UPDATE button automatically. Tap UPDATE on "
            "the tablet's System Updates screen, or open Settings > Device "
            "Options > System Updates."
        )
    _wait_for_update(ctx)


def _show_build_command(ctx: Context) -> List[str]:
    return _adb_command(ctx, "shell", "getprop", "ro.build.display.id")


# --------------------------------------------------------------------------- step
def update_step(device: Device, ctx: Context) -> Step:
    return Step(
        id="fire-update",
        title="Install Fire OS 7.3.3.1 (PS7331/4494) from a local file, with Wi-Fi off",
        what=(
            "Download the exact 4494 update, copy it to the tablet and start "
            "Fire OS's local update screen."
        ),
        why=(
            "Build PS7331/4460 uses a kernel that mali_jit_jm does not support. "
            "Amazon's online updater can move the tablet to a newer build that "
            "patches the exploit. This step fetches the official 4494 file from "
            "FTVDB's Amazon link, verifies its MD5 and SHA-256, and keeps "
            "Wi-Fi off so Fire OS cannot download another build."
        ),
        do=(
            "Nothing if the tablet is awake and unlocked. Rebirth opens "
            "Settings > System Updates and taps UPDATE. If the button is not "
            "pressed, tap UPDATE on the tablet. Keep the cable connected and "
            "Wi-Fi off."
        ),
        expect=(
            "The tablet restarts, and `adb shell getprop ro.build.display.id` "
            "shows PS7331.4494N."
        ),
        risk=(
            "Medium. Installs an official Fire OS update. User data stays, "
            "but do not unplug the cable or let the tablet lose power while "
            "it restarts."
        ),
        source=FTVDB_PAGE,
        confirm=(
            "Install Fire OS 7.3.3.1 (PS7331/4494) now? The tablet will "
            "restart."
        ),
        already=_already_updated,
        gate=_gate_update,
        prepare=_prepare_update,
        command=_show_build_command,
        note=(
            "If the update does not start, open Settings > Device Options > "
            "System Updates on the tablet and tap UPDATE, then run this step "
            "again."
        ),
    )
