"""Echo Dot (2nd gen) - biscuit.

Four routes leave this file:

  * rooted Fire OS, factory-reset and stock - firebreak does the device work,
  * postmarketOS - TWRP zips from liamtw22/pmaports-biscuit,
  * EchoMuse's emOS - a browser wizard that writes the boot partition,
  * Fire OS back over postmarketOS - the project's stock-restore zip.

firebreak is still the unlock. Nothing here reimplements it, amonet or the
postmarketOS installer: Rebirth drives their own tools, checks the results and
explains what each step does to the device.
"""

from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from typing import Dict, List, Optional

from .. import detect, downloads, drivers, finddot, guides, modes, preflight, ui
from ..catalog import BISCUIT, FirmwareOption
from ..runner import Context, Step, Stop
from ..shellquote import device_name, quote
from ..state import serial_token, serials_match
from . import biscuit_reinstall, magisk

FIREBREAK = "https://github.com/bboe/firebreak"

PMOS_REPO = "https://github.com/liamtw22/pmaports-biscuit"
PMOS_RELEASES = PMOS_REPO + "/releases"
PMOS_GUIDE = PMOS_REPO + "/blob/main/installer/INSTALL.md"
FIRMWARE_ID = "com.amazon.biscuit.android.os"
FIREOS_PATTERN = "update-kindle-biscuit*.bin"

# The post-install network check waits for the Dot to boot (about ninety
# seconds) and for the phone setup to join it to Wi-Fi. Three minutes covers
# both with some slack. The check asks the local network every few seconds.
PMOS_NETWORK_WAIT = 180
PMOS_NETWORK_INTERVAL = 4
PMOS_HOTSPOT_URL = "http://192.168.4.1/"


def check_pmos_network(ctx: Context) -> None:
    """Find the postmarketOS Dot on Wi-Fi and print the page to open.

    Runs as the prepare step after a postmarketOS reboot and setup. It waits
    for the Dot to answer on port 8080 (the settings page), or notices when
    this computer is joined to the Dot's own ``biscuit-XXXX`` hotspot, where
    the setup page is ``http://192.168.4.1/``. On success it prints the IP
    address and the exact URL to open. On timeout it stops with the hotspot
    instructions so the step can be run again once the Dot is on Wi-Fi.
    """
    if ctx.dry_run:
        return
    hotspot = finddot.hotspot_url()
    if hotspot:
        ctx.extra["pmos_url"] = hotspot
        ui.ok("This computer is on the Echo Dot's own Wi-Fi.")
        ui.ok("Open the setup page to finish setup: %s" % hotspot)
        ui.info(
            "The Dot's own IP address on the normal Wi-Fi appears after Setup "
            "finishes. Reconnect this computer to your normal Wi-Fi and run "
            "this step again, or use Find my Dot on Wi-Fi."
        )
        return
    ui.info(
        "Looking for the Echo Dot on this Wi-Fi on port 8080. This can take "
        "up to %d seconds while the Dot boots and joins the network."
        % PMOS_NETWORK_WAIT
    )
    ui.info(
        "If setup is not finished, join biscuit-XXXX from a phone and open %s "
        "first." % PMOS_HOTSPOT_URL
    )
    deadline = time.monotonic() + PMOS_NETWORK_WAIT
    while True:
        if ctx.cancel is not None and ctx.cancel():
            raise Stop(
                "The network search was stopped by you.",
                "Run this step again to search for the Dot.",
            )
        found = finddot.find_dots(timeout=0.35, workers=128)
        if found:
            dot = found[0]
            ctx.extra["pmos_ip"] = dot["ip"]
            ctx.extra["pmos_url"] = dot["url"]
            ui.ok("Found the Echo Dot at IP address %s." % dot["ip"])
            if len(found) > 1:
                ui.info(
                    "More than one settings page answered: %s"
                    % ", ".join(item["url"] for item in found)
                )
            ui.ok("Open this page in a browser: %s" % dot["url"])
            ui.info(
                "Use plain HTTP, not HTTPS. Open it from a phone or computer "
                "on the same Wi-Fi as the Dot."
            )
            return
        # The computer may have joined the Dot's hotspot during the wait. In
        # that case the setup page is at 192.168.4.1, not on port 8080.
        hotspot = finddot.hotspot_url()
        if hotspot:
            ctx.extra["pmos_url"] = hotspot
            ui.ok("This computer is on the Echo Dot's own Wi-Fi.")
            ui.ok("Open the setup page to finish setup: %s" % hotspot)
            ui.info(
                "After Setup finishes, reconnect this computer to your normal "
                "Wi-Fi and run this step again to get the Dot's IP address."
            )
            return
        if time.monotonic() >= deadline:
            raise Stop(
                "The Echo Dot did not answer on this Wi-Fi within %d seconds."
                % PMOS_NETWORK_WAIT,
                "Set the Dot up from a phone first: join `biscuit-XXXX` and open "
                "%s. Then check that this computer is on the same Wi-Fi as the "
                "Dot and run this step again. You can also press Find my Dot on "
                "Wi-Fi." % PMOS_HOTSPOT_URL,
            )
        time.sleep(PMOS_NETWORK_INTERVAL)


def _pmos_network_step(step_id: str) -> Step:
    """The post-install network check shared by both postmarketOS plans."""
    return Step(
        id=step_id,
        title="Find the Dot on Wi-Fi and open its page",
        what=(
            "Search the local network for the Dot's settings page on port 8080 "
            "and print the IP address and URL to open."
        ),
        why=(
            "After setup the Dot joins your Wi-Fi and gets an address from the "
            "router. The address can change, and `<name>.local` does not work "
            "on every network, so Rebirth asks the network for the Dot's "
            "settings server and prints the exact page to open."
        ),
        do=(
            "Finish setup on your phone first if you have not: join "
            "`biscuit-XXXX` and open http://192.168.4.1/. Keep this computer "
            "on the same Wi-Fi as the Dot. Rebirth checks for up to three "
            "minutes. If this computer is joined to the Dot's own hotspot, it "
            "prints http://192.168.4.1/ instead."
        ),
        expect=(
            "The step prints the Dot's IP address and its settings URL, "
            "http://<ip>:8080/, or the setup page http://192.168.4.1/ when "
            "this computer is on the Dot's hotspot."
        ),
        risk="None. This step only reads the local network.",
        source=PMOS_GUIDE,
        prepare=check_pmos_network,
    )


def fireos_ota_asset() -> Optional[downloads.Asset]:
    """Newest live Fire OS 6 update for biscuit from FTVDB."""
    return downloads.ftvdb_asset(
        FIRMWARE_ID,
        FIREOS_PATTERN,
        "Fire OS 6 update for biscuit",
        as_zip=False,
    )


def ensure_fireos_ota(ctx: Context) -> str:
    """Download the Fire OS 6 update, or reuse a copy already on disk."""
    explicit = ctx.extra.get("fireos")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("The Fire OS 6 update was not found: %s" % path, "Pass the path again.")
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, FIREOS_PATTERN)))
        if matches:
            ctx.extra["fireos"] = matches[0]
            ui.ok("The Fire OS 6 update is already here: %s" % os.path.basename(matches[0]))
            return matches[0]
    asset = fireos_ota_asset()
    if asset is None:
        raise Stop(
            "FTVDB has no live Fire OS 6 update for biscuit.",
            "Check the internet connection, then run this step again. Rebirth "
            "reads FTVDB's database and checks the update against its MD5.",
        )
    path = downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)
    ctx.extra["fireos"] = path
    return path

ECHOMUSE = "https://github.com/wilbowes/EchoMuse"
ECHOMUSE_GUIDE = ECHOMUSE + "/blob/main/docs/quickstart.md"

# Targets that do not go through firebreak's unlock at all.
LINUX_OPTIONS = (
    "postmarketos",
    "postmarketos-reinstall",
    "echomuse",
    "postmarketos-stock",
)

# Files a stock restore needs from the biscuit-backup folder.
BACKUP_RAW_FILES = (
    "gpt-head.bin",
    "gpt-tail.bin",
    "persist.img",
    "boot_a.img",
    "boot_b.img",
    "misc.img",
)


# --------------------------------------------------------------------------- firebreak

def _firebreak_command(target: str) -> Optional[List[str]]:
    """Prefer uvx; fall back to an installed firebreak module."""
    uvx = detect.find_tool("uvx")
    if uvx:
        command = [uvx, "--managed-python", "firebreak@latest"]
        command.extend(target.split())
        return command
    uv = detect.find_tool("uv")
    if uv:
        # --python makes uv fetch a managed interpreter instead of reusing a
        # Microsoft Store Python, which adb and fastboot cannot read files from.
        command = [uv, "tool", "run", "--python", "3.12", "firebreak@latest"]
        command.extend(target.split())
        return command
    if _module_present():
        command = [sys.executable, "-m", "firebreak"]
        command.extend(target.split())
        return command
    return None


def _firebreak_present() -> bool:
    return bool(detect.find_tool("uvx") or detect.find_tool("uv")) or _module_present()


def _module_present() -> bool:
    if getattr(sys, "frozen", False):
        # The one-file exe cannot import packages from the host's site-packages.
        return False
    try:
        import importlib.util

        return importlib.util.find_spec("firebreak") is not None
    except Exception:
        return False


def gate_runner(ctx: Context) -> Optional[str]:
    preflight.refresh_path()
    if _firebreak_present():
        return None
    ui.warning("Neither uv nor the firebreak module is installed.")
    pip = "py -3" if os.name == "nt" else "python3"
    manual = (
        "firebreak is required and is not installed. Install uv (%s) or "
        "firebreak (%s -m pip install --user firebreak), then run again."
        % (preflight.install_uv_hint(), pip)
    )
    if ctx.assume_yes or ctx.dry_run:
        return manual
    command = preflight.install_tool_command("uv")
    manager = preflight.install_tool_name("uv")
    if command is None:
        return manual
    if ui.confirm("Install uv now with %s? (recommended)" % manager, default=True):
        try:
            code = subprocess.run(command, check=False).returncode
        except OSError as error:
            return "Could not start %s: %s" % (manager, error)
        if code != 0:
            return "uv installation did not complete. Install it manually and run again."
        preflight.refresh_path()
        if _firebreak_present():
            ui.ok("uv installed.")
            return None
        return (
            "uv was installed but is not on this shell's PATH yet. Close this window, "
            "open a new terminal, and run the same command again."
        )
    return manual


def gate_admin(ctx: Context) -> Optional[str]:
    if os.name != "nt":
        return None
    if preflight.is_admin():
        ui.ok("Running elevated.")
        return None
    ui.warning(
        "Not running as Administrator. firebreak's Windows notes say setup and the "
        "run were tested from an Administrator PowerShell, and driver installs need it."
    )
    if ctx.assume_yes or ctx.dry_run:
        return None
    if ui.confirm("Continue anyway?", default=False):
        return None
    return (
        "Close this window, open PowerShell as Administrator, and run the same command."
    )


def _select(ctx: Optional[Context]) -> List[str]:
    """adb target arguments for this run, so another device cannot answer."""
    if ctx is not None:
        serial = serial_token(ctx.serial)
        if serial:
            return ["-s", serial]
    return []


def _adb_prefix(ctx: Context, adb: Optional[str] = None) -> str:
    """Quoted adb command prefix pinned to this run's serial."""
    tool = quote(adb or _adb())
    serial = serial_token(ctx.serial)
    if serial:
        return "%s -s %s" % (tool, serial)
    return tool


def _adb_args(ctx: Context, *args: str) -> List[str]:
    """adb command as an argument list, pinned to this run's serial."""
    return [detect.find_tool("adb") or "adb"] + _select(ctx) + list(args)


def run_firebreak_command(ctx: Context) -> Optional[List[str]]:
    if not _firebreak_present():
        raise Stop(
            "firebreak is not installed.",
            "Install uv (winget install astral-sh.uv) or firebreak "
            "(py -3 -m pip install --user firebreak), then run again.",
        )
    target = target_for(ctx.option)
    if ctx.option.id == "postmarketos":
        # postmarketOS erases Fire OS and replaces it. Keeping the Dot's setup
        # is pointless, and the default unlock fails when slot a's system does
        # not mount or no Fire OS 5 setup exists to migrate. Always erase and
        # install Fire OS 6 + TWRP first; the later backup and install steps
        # take what they need from that fresh Fire OS.
        target = "unlock fireos6 --factory-reset"
    command = _firebreak_command(target)
    if command is None:
        raise Stop(
            "Could not build the firebreak command.",
            "Install uv and open a new terminal so it is on PATH.",
        )
    return command


def gate_root(ctx: Context) -> Optional[str]:
    adb = detect.find_tool("adb")
    if not adb:
        return "adb is not installed, so root cannot be verified. Install platform-tools and run again."
    code, out, _ = detect.run([adb] + _select(ctx) + ["shell", "id", "-u"], timeout=10)
    value = (out or "").strip()
    if value == "0":
        ui.ok("Root shell confirmed (uid 0).")
        return None
    return (
        "The %s answered adb but not as root (uid=%r). If firebreak finished, "
        "reconnect the cable and try `adb shell id -u` by hand; if it did not "
        "finish, re-run the unlock." % (ctx.device.name, value)
    )


def target_for(option: FirmwareOption) -> str:
    if option.id == "fireos5":
        return "unlock fireos5"
    if option.id == "factory-reset":
        return "unlock fireos6 --factory-reset"
    if option.id == "stock":
        return "stock"
    return "unlock"


# firebreak stops with this line when TWRP cannot mount the active slot's
# system. It leaves the Echo in TWRP and writes nothing.
FIREBREAK_MOUNT_FAILURE = re.compile(
    r"did not mount slot ([ab])'s system", re.IGNORECASE
)
# The by-name directory TWRP uses on these MediaTek Echoes (same as firebreak).
FIREBREAK_BY_NAME = "/dev/block/platform/mtk-msdc.0/by-name"


def _shell_text(ctx: Context, adb: str, command: str, timeout: int = 30) -> str:
    """Run one read-only device shell command and return its stdout."""
    args = [adb] + _select(ctx) + ["shell", "-n", command]
    code, out, _err = detect.run(args, timeout=timeout)
    if code != 0:
        return ""
    return (out or "").replace("\r", "")


def _unmountable_active_slot(ctx: Context) -> str:
    """Letter of the active Fire OS slot whose system TWRP cannot mount.

    This repeats the read-only check firebreak's `unlock` makes before it
    writes: it reads the active slot with TWRP's `bcbtool` once update_engine
    is idle, then tries to mount that slot's system read-only. It runs only
    after a failed firebreak step, so the Echo should still be in TWRP. Any
    other answer returns an empty string and keeps the generic error.
    """
    adb = detect.find_tool("adb")
    if not adb:
        return ""
    if not _shell_text(ctx, adb, "getprop ro.twrp.version", timeout=10).strip():
        return ""
    said = _shell_text(
        ctx,
        adb,
        "ps -A | grep -c update_engine; bcbtool get_active; echo slot-ok",
        timeout=30,
    )
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    if lines[-1:] != ["slot-ok"] or len(lines) < 3:
        return ""
    if lines[-3] != "0" or lines[-2] not in ("a", "b"):
        return ""
    slot = lines[-2]
    mount = _shell_text(
        ctx,
        adb,
        "m=/tmp/rebirth-slot; mkdir -p $m; umount $m 2>/dev/null; "
        "mount -o ro %s/system_%s $m && echo mount-ok; "
        "umount $m 2>/dev/null; echo check-done" % (FIREBREAK_BY_NAME, slot),
        timeout=60,
    )
    words = [line.strip() for line in mount.splitlines() if line.strip()]
    if "check-done" not in words:
        return ""
    if "mount-ok" in words:
        return ""
    return slot


def diagnose_firebreak_unlock(ctx: Context, output: List[str]) -> Optional[Stop]:
    """Explain a firebreak unlock that stopped on an unmountable system slot.

    firebreak's `unlock` mounts the active system slot before it writes. When
    TWRP cannot mount it, firebreak stops with "did not mount slot a's
    system" and leaves the Echo in TWRP; its Fire OS and data are unchanged.
    Running the same target again stops at the same point. The erased target
    (`unlock fireos6 --factory-reset`, shown as "Fire OS 6 + TWRP, erased")
    installs Fire OS 6 and TWRP without reading that slot.

    The slot comes from the output when it was captured, and otherwise from
    the read-only adb probe above, because firebreak runs in its own console.
    Returns None for every other failure so the normal error stays.
    """
    if ctx.dry_run:
        return None
    if ctx.option.id not in ("fireos6", "magisk"):
        return None  # already erased, a different chain, or the stock target
    slot = ""
    match = FIREBREAK_MOUNT_FAILURE.search("\n".join(output or []))
    if match:
        slot = match.group(1).lower()
    else:
        slot = _unmountable_active_slot(ctx)
    if not slot:
        return None
    offered = ctx.device.option("factory-reset")
    if offered is None or offered.id == ctx.option.id:
        return None
    name = ctx.device.name
    command = "rebirth unlock %s --option %s" % (ctx.device.codename, offered.id)
    message = 'firebreak stopped with "did not mount slot %s\'s system".' % slot
    hint = (
        "The %s is still in TWRP and its Fire OS and data were not changed. "
        "The default target reads the installed Fire OS slot before it writes, "
        "so running that same target again stops at the same point.\n\n"
        "Recovery steps:\n"
        "1. Keep the %s on USB and power. If it left TWRP, return to TWRP "
        "with the button gesture from the Modes step (Echo Dot 2: unplug it, "
        "hold VOLUME UP, plug the micro-USB cable back in and let go when the "
        "ring turns white).\n"
        "2. Use the \"%s\" target instead: run `%s`. In the desktop app return "
        "to step 2 and choose \"%s\".\n"
        "3. That target runs `firebreak unlock fireos6 --factory-reset`. It "
        "writes Fire OS 6 and TWRP without reading the broken slot, and it "
        "erases the %s's setup and data."
        % (name, name, offered.name, command, offered.name, name)
    )
    return Stop(message, hint, offer=offered.id)


# --------------------------------------------------------------------------- shared text

def _offline_step() -> Step:
    return Step(
        id="offline",
        title="Keep the Dot offline for now",
        what="Do not connect the Dot to Wi-Fi or register it until the install is finished.",
        why=(
            "firebreak reads the bootloader and picks a route that matches it, so "
            "there is no build to avoid in advance. Updates still add risk for no "
            "benefit, and an unregistered Dot is easier to reset if a step stops. "
            "The postmarketOS install also reuses Fire OS's own firmware files, and "
            "an OTA can change those underneath it."
        ),
        do="Leave the Dot unplugged from the mains until the next step asks for it.",
        expect="The Dot has no network and no pending setup.",
        risk="Low, but an update during an unlock is a needless variable.",
        source=FIREBREAK,
        manual=True,
    )


def _modes_step() -> Step:
    return Step(
        id="modes",
        title="The modes this Dot uses, and the buttons that reach them",
        what="There is no screen on a Dot 2, so the ring is the display and the buttons are the only way in.",
        why=(
            "Every recovery route on this device is a button held while power is "
            "applied, and which button reaches TWRP depends on the amonet version "
            "the unlock installed. Knowing all four modes up front is what turns a "
            "stuck run into a two-second fix."
        ),
        do="Nothing yet. Read the table, then use it whenever a step asks for TWRP, fastboot or the bootrom.",
        diagram=modes.card(BISCUIT),
        expect="You know the button for TWRP on this Dot, and what each ring colour means.",
        risk="None.",
        source=PMOS_GUIDE,
        note="`rebirth detect` names the mode the Dot is in right now, so you never have to guess.",
    )


# --------------------------------------------------------------------------- modes / gates

def _adb_recovery(adb: str, serial: str = "") -> bool:
    """True when adb lists a device in recovery (TWRP).

    When `serial` is set, only that device counts, so a Dot in TWRP cannot
    answer for a different device on the same hub.
    """
    _code, out, _ = detect.run([adb, "devices"], timeout=10)
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "recovery":
            if not serial or serials_match(parts[0], serial):
                return True
    return False


def _adb_state(adb: str, serial: str = "") -> str:
    """Return the adb state for this serial (for example recovery, sideload), or "".

    A Dot left in TWRP's sideload mode answers adb with state `sideload`, not
    `recovery`. Both are TWRP; tools that run `adb shell` only work in recovery.
    """
    _code, out, _ = detect.run([adb, "devices"], timeout=10)
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and (not serial or serials_match(parts[0], serial)):
            return parts[1]
    return ""


def gate_twrp_reinstall(ctx: Context) -> Optional[str]:
    """Accept TWRP in recovery or already waiting in sideload mode.

    A stopped sideload leaves the Dot in TWRP's sideload mode. The reinstall
    step streams the zip with `adb sideload` directly, so it can continue from
    there instead of failing on `adb shell twrp sideload`.
    """
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed, so TWRP cannot be reached.",
            "Install Android platform-tools (winget install Google.PlatformTools) "
            "and run again.",
        )
    state = _adb_state(adb, ctx.serial)
    if state in ("recovery", "sideload"):
        ui.ok("TWRP is answering adb (%s)." % state)
        return None
    raise Stop(
        "TWRP is not answering adb.",
        "A Dot that is still locked has no TWRP: run the unlock step first, or "
        "`rebirth unlock biscuit --option fireos6`, which installs amonet v2 and "
        "TWRP. On the amonet v2 unlock, unplug the Dot, hold VOLUME UP, plug the "
        "micro-USB cable back in and let go when the ring turns white. On amonet "
        "v1 (installed by `unlock fireos5`) the TWRP button is MUTE instead, but "
        "postmarketOS needs amonet v2. Then run the same command again.",
    )


def gate_twrp(ctx: Context) -> Optional[str]:
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed, so TWRP cannot be reached.",
            "Install Android platform-tools (winget install Google.PlatformTools) "
            "and run again.",
        )
    if _adb_recovery(adb, ctx.serial):
        ui.ok("TWRP is answering adb.")
        return None
    raise Stop(
        "TWRP is not answering adb.",
        "A Dot that is still locked has no TWRP: run the unlock step first, or "
        "`rebirth unlock biscuit --option fireos6`, which installs amonet v2 and "
        "TWRP. On the amonet v2 unlock, unplug the Dot, hold VOLUME UP, plug the "
        "micro-USB cable back in and let go when the ring turns white. On amonet "
        "v1 (installed by `unlock fireos5`) the TWRP button is MUTE instead, but "
        "postmarketOS needs amonet v2. Then run the same command again.",
    )


def gate_unlocked(ctx: Context) -> Optional[str]:
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed.",
            "Install Android platform-tools (winget install Google.PlatformTools) "
            "and run again.",
        )
    code, out, _ = detect.run([adb, "devices"], timeout=10)
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "recovery":
            if ctx.serial and not serials_match(parts[0], ctx.serial):
                continue
            ui.ok("TWRP is answering adb, so the Dot is unlocked.")
            return None
    code, out, _ = detect.run([adb] + _select(ctx) + ["shell", "id", "-u"], timeout=10)
    if (out or "").strip() == "0":
        ui.ok("Root adb answers, so the Dot is unlocked.")
        return None
    raise Stop(
        "The Dot is not unlocked yet, or it is not answering adb.",
        "EchoMuse and postmarketOS both install on top of amonet's unlock. Run "
        "`rebirth unlock biscuit --option fireos6` first, or hold VOLUME UP while "
        "plugging the Dot in to reach TWRP.",
    )


def _is_fireos6(name: str) -> bool:
    """True for the Fire OS 6 version string, with or without its prefix."""
    text = (name or "").strip()
    if text.startswith("Fire OS"):
        text = text[len("Fire OS"):].strip()
    return text.startswith("6")


AMONET_V2_LK = "63cb91b-20221007_072309"
AMONET_V1_1_LK = "f379dba-20170906_000423"


def _twrp_chain(ctx: Context, adb: Optional[str] = None) -> Optional[str]:
    """Read-only: which amonet chain the TWRP that answers adb runs.

    Returns "v2" for amonet v2's TWRP, "v1" for amonet v1.1.0's TWRP, and
    "" when TWRP is still starting or reports unknown properties. amonet v1
    also has TWRP (reached with MUTE), so recovery alone proves nothing. These
    are the properties firebreak's own recovery probe reads: the LK build
    string tells the chain, and a digit-leading ro.twrp.version keeps a
    half-started TWRP from being read as v2.
    """
    adb = adb or detect.find_tool("adb")
    if not adb:
        return None
    if not _adb_recovery(adb, ctx.serial):
        return None
    select = _select(ctx)

    def prop(name: str) -> str:
        code, out, _err = detect.run(
            [adb] + select + ["shell", "getprop", name], timeout=10
        )
        if code != 0:
            return ""
        return (out or "").strip()

    version = prop("ro.twrp.version")
    lk = prop("ro.boot.lk_build_desc")
    if lk == AMONET_V1_1_LK or "bboe2" in version:
        return "v1"
    if lk == AMONET_V2_LK and version[:1].isdigit():
        return "v2"
    return ""


def twrp_amonet_v2(ctx: Context) -> bool:
    """True when TWRP answering adb is proven to be amonet v2's TWRP."""
    return _twrp_chain(ctx) == "v2"


def _probe_pmos_base(ctx: Context) -> Optional[str]:
    """Read-only: is the Dot already on amonet v2 with Fire OS 6 or TWRP?

    Upstream's prerequisite is amonet-biscuit v2, Fire OS 6 and TWRP. Root adb
    on Fire OS 6 proves it, because Fire OS 6 has no root without amonet v2.
    A Dot already in TWRP is just as ready: postmarketOS installs from TWRP.
    TWRP alone is not proof, so the LK build string and TWRP version must
    match amonet v2; amonet v1 (`unlock fireos5`) has TWRP too and is not
    supported. A locked Dot, Fire OS 5 or an unknown chain returns None and
    the unlock step runs (or its gate explains what is wrong).
    """
    adb = detect.find_tool("adb")
    if not adb:
        return None
    select = _select(ctx)
    _code, out, _ = detect.run(
        [adb] + select + ["shell", "getprop", "ro.build.version.name"], timeout=10
    )
    fireos = (out or "").strip()
    if fireos:
        _code, out, _ = detect.run([adb] + select + ["shell", "id", "-u"], timeout=10)
        if (out or "").strip() == "0" and _is_fireos6(fireos):
            return "root adb is already answering on %s" % fireos
    if _twrp_chain(ctx, adb) == "v2":
        return "TWRP on amonet v2 is already answering adb"
    return None


def gate_pmos_unlock(ctx: Context) -> Optional[str]:
    """Allow TWRP on amonet v2; refuse firebreak from TWRP on v1 or unknown.

    firebreak's unlock starts from Fire OS, but postmarketOS installs from
    TWRP. When TWRP proves amonet v2, the unlock is already done and this
    step is skipped; there is no reason to reboot to Fire OS first. On
    amonet v1.1.0's TWRP (or while TWRP has not reported its properties)
    firebreak must not start, so explain the way forward.
    """
    if ctx.dry_run:
        return None
    adb = detect.find_tool("adb")
    if adb and _adb_recovery(adb, ctx.serial):
        chain = _twrp_chain(ctx, adb)
        if chain == "v2":
            return None
        if chain == "v1":
            return (
                "The Dot is in TWRP on amonet v1.1.0, which postmarketOS does "
                "not support. Reboot it to Fire OS (TWRP: Reboot > System, or "
                "`adb reboot`), then run the default firebreak unlock to install "
                "amonet v2 (`rebirth unlock biscuit --option fireos6`). Hold "
                "VOLUME UP while plugging the micro-USB cable back in to reach "
                "the new TWRP."
            )
        return (
            "The Dot is in TWRP now, but it has not reported the amonet v2 "
            "properties yet, or it is on an unknown chain. Wait a few seconds "
            "for TWRP to finish starting and run this step again. If it still "
            "stops, reboot to Fire OS (TWRP: Reboot > System, or `adb reboot`): "
            "the unlock starts from Fire OS, and this step skips itself on "
            "amonet v2 with Fire OS 6. A Dot on amonet v1.1.0 (`unlock "
            "fireos5`) needs the default unlock first; postmarketOS needs "
            "amonet v2."
        )
    return None


# --------------------------------------------------------------------------- files

def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _locate(
    ctx: Context,
    key: str,
    pattern: str,
    label: str,
    hint: str,
    required: bool = True,
) -> Optional[str]:
    explicit = ctx.extra.get(key)
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path):
            return path
        raise Stop("%s not found: %s" % (label, path), hint)
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, pattern)))
        if matches:
            ctx.extra[key] = matches[0]
            return matches[0]
    if not required:
        return None
    raise Stop(
        "%s is not here." % label,
        "%s\n\nRun this step again so Rebirth downloads it, or pass its path "
        "on the command line." % hint,
    )


def _sums(ctx: Context) -> Dict[str, str]:
    """Parse a SHA256SUMS file if one is next to the zips."""
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        candidate = os.path.join(root, "SHA256SUMS")
        if not os.path.isfile(candidate):
            continue
        parsed: Dict[str, str] = {}
        try:
            with open(candidate, "r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    parts = line.split()
                    if len(parts) >= 2:
                        parsed[os.path.basename(parts[-1])] = parts[0].lower()
        except OSError:
            continue
        if parsed:
            return parsed
    return {}


def _verify(path: str, sums: Dict[str, str], label: str) -> None:
    digest = _sha256(path)
    expected = sums.get(os.path.basename(path))
    if expected is None:
        ui.warning(
            "%s: no SHA256SUMS entry found. Its SHA-256 is %s" % (label, digest)
        )
        return
    if digest != expected:
        raise Stop(
            "%s does not match its SHA-256." % label,
            "The download is corrupt or the wrong file. Delete it and run this "
            "step again so Rebirth downloads it fresh from the same release.",
        )
    ui.ok("%s matches SHA256SUMS." % label)


def _fetch(
    ctx: Context,
    key: str,
    asset_pattern: str,
    local_pattern: str,
    label: str,
    required: bool = True,
) -> Optional[str]:
    """Use a local copy, download it from the port's release, or return None."""
    explicit = ctx.extra.get(key)
    if explicit and os.path.isfile(os.path.abspath(os.path.expanduser(explicit))):
        return os.path.abspath(os.path.expanduser(explicit))
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, local_pattern)))
        if matches:
            ctx.extra[key] = matches[0]
            ui.ok("%s is already here: %s" % (label, os.path.basename(matches[0])))
            return matches[0]
    if not required:
        return None
    source = downloads.github_source("liamtw22/pmaports-biscuit", asset_pattern, "v", label)
    if source is None:
        raise Stop(
            "%s could not be downloaded." % label,
            "Check the internet connection, then run this step again. Rebirth "
            "reads the release at %s itself." % PMOS_RELEASES,
        )
    asset = downloads.Asset(
        filename=downloads.safe_name(source.url, "download.zip"),
        label=label,
        sources=[source],
    )
    return downloads.download(asset, ctx.path(asset.filename), cancel=ctx.cancel)


def _ensure_sums(ctx: Context) -> Dict[str, str]:
    sums = _sums(ctx)
    if sums:
        return sums
    source = downloads.github_source("liamtw22/pmaports-biscuit", "SHA256SUMS", "v", "SHA256SUMS")
    if source is None:
        return {}
    try:
        downloads.download(
            downloads.Asset(
                filename="SHA256SUMS",
                label="SHA256SUMS",
                sources=[source],
                magic="",  # plain text: the first byte is a hex digit, not a signature
            ),
            ctx.path("SHA256SUMS"),
            cancel=ctx.cancel,
        )
    except Stop:
        return {}
    return _sums(ctx)


def prepare_pmos_files(ctx: Context) -> None:
    ctx.extra["pmos_backup"] = _fetch(
        ctx, "pmos_backup", "amazon-biscuit-backup.zip", "amazon-biscuit-backup.zip",
        "amazon-biscuit-backup",
    ) or ""
    ctx.extra["pmos"] = _fetch(
        ctx, "pmos", "pmos-amazon-biscuit-*.zip", "pmos-amazon-biscuit-*.zip",
        "pmos-amazon-biscuit",
    ) or ""
    ensure_fireos_ota(ctx)
    sums = _ensure_sums(ctx)
    if not sums:
        ui.warning("SHA256SUMS could not be read, so the zips cannot be checked automatically.")
    for key, label in (("pmos_backup", "amazon-biscuit-backup"), ("pmos", "pmos-amazon-biscuit")):
        path = ctx.extra.get(key)
        if path and sums:
            _verify(path, sums, label)


def prepare_pmos_undo(ctx: Context) -> None:
    stock = _fetch(
        ctx, "pmos_stock", "amazon-biscuit-stock-restore.zip",
        "amazon-biscuit-stock-restore.zip", "amazon-biscuit-stock-restore",
    )
    ctx.extra["pmos_stock"] = stock or ""
    folder = _backup_dir(ctx)
    if not folder:
        raise Stop(
            "The biscuit-backup folder from the original install is not here.",
            "Copy the `biscuit-backup` folder the install pulled off the Dot into:\n"
            "  %s\nIt holds this unit's partition table and calibration, and the "
            "stock-restore zip refuses to run without it." % ctx.workdir,
        )
    ctx.extra["pmos_backup_dir"] = folder
    ensure_fireos_ota(ctx)


def build_pmos_reinstall_zip(source: str, dest: str) -> str:
    """Write a copy of the postmarketOS zip with the in-place installer.

    Only META-INF/com/google/android/update-binary changes; every other entry
    is copied with its mode and timestamp. The result is written beside the
    destination first so a failed build never leaves a half-written zip.
    """
    binary = "META-INF/com/google/android/update-binary"
    temp = dest + ".tmp"
    try:
        with zipfile.ZipFile(source) as zin:
            try:
                original = zin.read(binary).decode("utf-8")
            except KeyError:
                raise Stop(
                    "The postmarketOS zip has no installer script.",
                    "Download pmos-amazon-biscuit-*.zip again from the port's "
                    "release.",
                )
            try:
                patched = biscuit_reinstall.patch_update_binary(original).encode("utf-8")
            except ValueError as error:
                raise Stop(
                    "The postmarketOS zip is not one this reinstall can patch: %s." % error,
                    "Install the newest Rebirth or use the normal postmarketOS "
                    "target with a backup folder.",
                )
            with zipfile.ZipFile(temp, "w") as zout:
                for item in zin.infolist():
                    data = patched if item.filename == binary else zin.read(item.filename)
                    copy = zipfile.ZipInfo(item.filename, date_time=item.date_time)
                    copy.external_attr = item.external_attr
                    copy.compress_type = zipfile.ZIP_DEFLATED
                    zout.writestr(copy, data)
        os.replace(temp, dest)
    finally:
        if os.path.exists(temp):
            try:
                os.remove(temp)
            except OSError:
                pass
    return dest


def prepare_pmos_reinstall(ctx: Context) -> None:
    """Fetch the postmarketOS zip and build the in-place reinstall zip.

    No backup is needed. The Dot's settings store (persist, label
    biscuit-opt) already holds the firmware, sounds and ring animations from
    the earlier install, and the patched installer reuses them in place.
    """
    path = _fetch(
        ctx, "pmos", "pmos-amazon-biscuit-*.zip", "pmos-amazon-biscuit-*.zip",
        "pmos-amazon-biscuit",
    ) or ""
    ctx.extra["pmos"] = path
    sums = _ensure_sums(ctx)
    if not sums:
        ui.warning("SHA256SUMS could not be read, so the zip cannot be checked automatically.")
    if path and sums:
        _verify(path, sums, "pmos-amazon-biscuit")
    if not path:
        raise Stop(
            "The postmarketOS zip was not found.",
            "Run this step again so Rebirth downloads it.",
        )
    dest = ctx.path(biscuit_reinstall.REINSTALL_ZIP_NAME)
    ctx.extra["pmos_reinstall"] = build_pmos_reinstall_zip(path, dest)
    ui.ok("Built the in-place reinstall zip: %s" % os.path.basename(dest))


def _backup_dir(ctx: Context) -> Optional[str]:
    """Find the original biscuit-backup/<serial> folder on this computer."""
    explicit = ctx.extra.get("pmos_backup_dir")
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if os.path.isfile(path) and os.path.basename(path) == "info.txt":
            path = os.path.dirname(path)
        if os.path.isfile(os.path.join(path, "info.txt")):
            return path
    roots = [ctx.workdir]
    home = os.path.expanduser("~")
    roots += [os.path.join(home, name) for name in ("Documents", "Downloads", "Desktop")]
    for root in roots:
        for match in sorted(glob.glob(os.path.join(root, "biscuit-backup", "*", "info.txt"))):
            return os.path.dirname(match)
    return None


# --------------------------------------------------------------------------- commands

def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _push_and_install(ctx: Context, path: str) -> str:
    prefix = _adb_prefix(ctx)
    name = device_name(path)
    return " && ".join(
        [
            "%s push %s /tmp/%s" % (prefix, quote(path), name),
            "%s shell twrp install /tmp/%s" % (prefix, name),
        ]
    )


def _pmos_file(ctx: Context, key: str, label: str, hints: str) -> str:
    """Find a postmarketOS file even when earlier download steps are done.

    A resumed run starts at the first pending step, so the download step's
    prepare code does not run again and ctx.extra is empty. Look in the
    workspace and Downloads before asking the person to fetch it again.
    """
    patterns = {
        "pmos_backup": "amazon-biscuit-backup.zip",
        "pmos": "pmos-amazon-biscuit-*.zip",
        "pmos_stock": "amazon-biscuit-stock-restore.zip",
    }
    pattern = patterns[key]
    path = _locate(
        ctx,
        key,
        pattern,
        label,
        "Run '%s' again, or use 'Use local' on that step to pick the file." % hints,
        required=False,
    )
    if not path:
        raise Stop(
            "%s is not in the workspace." % label,
            "Run the step that downloads it again, or choose the file on the "
            "Ready check.",
        )
    return path


def _pmos_backup_command(ctx: Context) -> str:
    path = _pmos_file(
        ctx, "pmos_backup", "The backup zip", "Get the postmarketOS zips and check them"
    )
    return _push_and_install(ctx, path)


def _pmos_install_command(ctx: Context) -> str:
    path = _pmos_file(
        ctx, "pmos", "The postmarketOS zip", "Get the postmarketOS zips and check them"
    )
    return _push_and_install(ctx, path)


def _backup_pull_command(ctx: Context) -> str:
    prefix = _adb_prefix(ctx)
    destination = ctx.path("biscuit-backup")
    return "%s pull /sdcard/biscuit-backup %s" % (prefix, quote(destination))


def _backup_remote_dirs(ctx: Context) -> List[str]:
    """The folders inside /sdcard/biscuit-backup, read over adb.

    The path is resolved here instead of leaving a `*` in the command: adb quotes
    its arguments, so the device shell receives the star literally and `touch`
    fails with "No such file or directory".
    """
    adb = _adb()
    code, out, _err = detect.run(
        [adb] + _select(ctx) + ["shell", "ls", "/sdcard/biscuit-backup"], timeout=20
    )
    if code != 0:
        return []
    names: List[str] = []
    for line in (out or "").splitlines():
        name = line.strip()
        if not name or name in ("lost+found", ".", ".."):
            continue
        if "/" in name or "\\" in name or name.startswith("ls:"):
            continue
        # The name comes from the device and goes into a shell command, so
        # only names that are already plain words are accepted.
        if device_name(name, "") != name:
            continue
        names.append(name)
    return names


def _backup_mark_command(ctx: Context) -> str:
    # The installer refuses to run until COPIED exists, so this is not optional.
    names = _backup_remote_dirs(ctx)
    if not names:
        raise Stop(
            "The backup folder is not on the Dot.",
            "Make sure TWRP still answers adb, then run the backup step again. "
            "The folder it creates is /sdcard/biscuit-backup/<serial>/.",
        )
    prefix = _adb_prefix(ctx)
    return " && ".join(
        "%s shell touch %s"
        % (prefix, quote("/sdcard/biscuit-backup/%s/COPIED" % name))
        for name in names
    )


def _flash_fireos6(ctx: Context):
    """Flash Fire OS 6 to both slots."""
    path = ctx.extra.get("fireos")
    if not path or not os.path.isfile(path):
        path = _locate(
            ctx, "fireos", FIREOS_PATTERN, "The Fire OS 6 update", "", required=False
        ) or ""
    if not path:
        if ctx.dry_run:
            raise Stop(
                "The Fire OS 6 update has not been downloaded yet.",
                "Run the files step to fetch the newest biscuit update from FTVDB.",
            )
        path = ensure_fireos_ota(ctx)
    prefix = _adb_prefix(ctx)
    push = "%s push %s /tmp/update.zip" % (prefix, quote(path))
    install = "%s shell twrp install /tmp/update.zip" % prefix
    return " && ".join(
        [
            push,
            install,
            "%s reboot recovery" % prefix,
            "%s wait-for-recovery" % prefix,
            push,
            install,
        ]
    )


def _pmos_stock_command(ctx: Context) -> str:
    prefix = _adb_prefix(ctx)
    folder = ctx.extra.get("pmos_backup_dir") or _backup_dir(ctx)
    if folder:
        ctx.extra["pmos_backup_dir"] = folder
    zip_path = _pmos_file(
        ctx, "pmos_stock", "The stock-restore zip", "Get the restore zip and Fire OS 6 update"
    )
    if not folder:
        raise Stop(
            "The biscuit-backup folder from the original install is not here.",
            "Copy the `biscuit-backup` folder the install pulled off the Dot into "
            "the workspace, then run this step again.",
        )
    name = device_name(zip_path)
    return " && ".join(
        [
            "%s push %s /tmp/biscuit-backup/" % (prefix, quote(folder)),
            "%s push %s /tmp/%s" % (prefix, quote(zip_path), name),
            "%s shell twrp install /tmp/%s" % (prefix, name),
        ]
    )


def _pmos_reinstall_zip(ctx: Context) -> str:
    """Return the patched reinstall zip, rebuilding it when it is missing."""
    dest = ctx.path(biscuit_reinstall.REINSTALL_ZIP_NAME)
    source = _pmos_file(
        ctx, "pmos", "The postmarketOS zip", "Check TWRP and the postmarketOS zip"
    )
    if not os.path.isfile(dest) or os.path.getmtime(dest) < os.path.getmtime(source):
        dest = build_pmos_reinstall_zip(source, dest)
    return dest


def _reinstall_sideload_command(ctx: Context) -> str:
    """Stream the in-place reinstall zip from the computer with adb sideload.

    TWRP's /tmp is too small for the 170 MB zip, so it is streamed from the
    computer instead of pushed. adb sideload exits 0 even when the zip stops
    with an error, so the next step reads /tmp/biscuit-install.txt.
    """
    path = _pmos_reinstall_zip(ctx)
    prefix = _adb_prefix(ctx)
    adb = detect.find_tool("adb") or "adb"
    parts: List[str] = []
    if _adb_state(adb, ctx.serial) != "sideload":
        # Only recovery answers `adb shell`; entering sideload again while the
        # Dot already waits there fails with "error: closed".
        parts += [
            "%s shell twrp sideload" % prefix,
            "%s wait-for-sideload" % prefix,
        ]
    parts += [
        "%s sideload %s" % (prefix, quote(path)),
        "%s wait-for-recovery" % prefix,
    ]
    return " && ".join(parts)


def _postmarketos_reinstall_steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    return [
        _modes_step(),
        Step(
            id="reinstall-files",
            title="Check TWRP and the postmarketOS zip",
            what=(
                "Fetch pmos-amazon-biscuit and build an in-place reinstall zip "
                "from it."
            ),
            why=(
                "The upstream zip refuses to run on the merged postmarketOS "
                "layout and asks for a backup. A Dot that already runs "
                "postmarketOS keeps its firmware, sounds and ring animations in "
                "its settings store, so the patched zip reuses them and needs no "
                "backup and no restore to the stock layout."
            ),
            do="Keep the Dot in TWRP. Rebirth downloads the zip if needed and checks it.",
            expect="TWRP answers adb, the zip matches SHA256SUMS, and the reinstall zip is built.",
            risk="None. This step only reads and downloads.",
            source=PMOS_GUIDE,
            gate=gate_twrp_reinstall,
            prepare=prepare_pmos_reinstall,
        ),
        Step(
            id="reinstall-install",
            title="Reinstall postmarketOS",
            what="Stream the in-place reinstall zip through adb sideload. About six minutes.",
            why=(
                "The zip keeps the merged partition table, clears userdata, "
                "writes postmarketOS, rebuilds the boot image with this Dot's "
                "firmware and rewrites its settings store. No backup folder and "
                "no stock-restore zip are used. adb sideload sends the zip from "
                "the computer because TWRP's /tmp is too small to hold it."
            ),
            do="Nothing. Do not unplug the Dot.",
            expect="The install log ends with 'postmarketOS is installed.'",
            risk="Erases postmarketOS data and settings on the Dot. No backup is taken.",
            source=PMOS_GUIDE,
            confirm="Reinstall postmarketOS now? This erases the Dot.",
            command=_reinstall_sideload_command,
            destructive=True,
        ),
        Step(
            id="reinstall-verify",
            title="Verify the install",
            what="Read the installer's own report from TWRP.",
            why="adb sideload reports success even when the zip stopped with an error.",
            do="Nothing. Do not unplug the Dot.",
            expect="postmarketOS is installed.",
            risk="None.",
            source=PMOS_GUIDE,
            gate=gate_pmos_installed,
        ),
        Step(
            id="reinstall-reboot",
            title="Reboot into postmarketOS",
            what="Start the reinstalled system for the first time.",
            why="It boots in about ninety seconds, opens a Wi-Fi network and chimes.",
            do="Nothing.",
            expect="The ring lights; about a minute and a half later a `biscuit-XXXX` network appears.",
            risk="None.",
            source=PMOS_GUIDE,
            command=lambda ctx: _adb_args(ctx, "reboot"),
        ),
        Step(
            id="reinstall-setup",
            title="Set it up from a phone",
            what="Join the Dot's own network and use its setup page.",
            why=(
                "The setup page creates your account, joins your Wi-Fi and "
                "installs the optional voice and music apps. Until it finishes "
                "the Dot has postmarketOS's default account (user / 147147)."
            ),
            do=(
                "Join `biscuit-XXXX` from a phone; the page opens by itself, or "
                "browse to http://192.168.4.1/. Password must be WPA2. After "
                "Connect, the hotspot closes and the setup page stops loading; "
                "the next step finds the Dot on your Wi-Fi and prints the "
                "settings URL (http://<ip>:8080/) to open over plain HTTP."
            ),
            expect="PROVISIONING COMPLETE, and the ring fills and turns white.",
            risk="None.",
            source=PMOS_GUIDE,
        ),
        _pmos_network_step("reinstall-network"),
    ]


def gate_pmos_installed(ctx: Context) -> Optional[str]:
    """Read the installer's own report. adb sideload lies; this does not."""
    adb = detect.find_tool("adb")
    if not adb:
        raise Stop(
            "adb is not installed, so the install cannot be verified.",
            "Install Android platform-tools and read /tmp/biscuit-install.txt by hand.",
        )
    code, out, _ = detect.run(
        [adb] + _select(ctx) + ["shell", "cat", "/tmp/biscuit-install.txt"],
        timeout=20,
    )
    text = out or ""
    if "postmarketOS is installed." not in text:
        raise Stop(
            "The postmarketOS installer did not report success.",
            "Its log is in /tmp/biscuit-install.txt and /tmp/biscuit-install.log "
            "while TWRP is still running. Run `amazon-biscuit-stock-restore.zip` "
            "from the same release to get back to the stock layout, then start "
            "again. Do not reboot into a half-written install.",
        )
    ui.ok("The installer reported: postmarketOS is installed.")
    return None


# --------------------------------------------------------------------------- plans

def _fireos_steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    target = target_for(option)

    sequence: List[Step] = [
        _modes_step(),
        _offline_step(),
        Step(
            id="runner",
            title="Make sure firebreak can run",
            what="Check for uv (or a firebreak install) and offer to install it.",
            why=(
                "firebreak is distributed on PyPI. `uvx --managed-python` runs the "
                "latest release without touching your Python, which is why its README "
                "recommends it. The --managed-python flag matters on Windows: the "
                "Microsoft Store Python keeps files where adb and fastboot cannot see "
                "them."
            ),
            do="Nothing if uv is present. Otherwise Rebirth offers to install it with winget.",
            expect="`uvx --version` or `python -m firebreak --help` works.",
            risk="Installing a tool changes your machine, so it asks first.",
            source=FIREBREAK,
            gate=gate_runner,
        ),
        Step(
            id="drivers",
            title="Windows drivers and USB port",
            what="Install the drivers the Dot needs as it moves from adb to bootrom, or check them.",
            why=(
                "The Dot appears in four different USB modes, and each needs a driver: "
                "adb (1949), fastboot (0bb4:0c01), the MediaTek bootrom (0e8d:0003) "
                "and a serial port. Windows libusb cannot open a device a kernel driver "
                "holds, which is why firebreak uses UsbDk as a filter driver. Rebirth "
                "installs all of it from one script instead of asking you to copy a "
                "PowerShell block."
            ),
            do=(
                "Nothing, on Windows: Rebirth offers to install the missing pieces "
                "and Windows asks for Administrator once. Open a new terminal "
                "afterwards so PATH is fresh. On Linux install firebreak's udev "
                "rules; on macOS `brew install libusb uv`. Prefer a USB 3 port: "
                "firebreak's notes record Dots dropping off USB 2 ports during "
                "TWRP writes."
            ),
            expect="No unknown devices in Device Manager when the Dot changes mode.",
            risk="Driver installation needs Administrator and a reboot may be asked for.",
            source=FIREBREAK,
            note="On Linux, install the udev rules firebreak prints; on macOS, `brew install libusb uv`.",
            gate=gate_admin,
        ),
        Step(
            id="drivers-install",
            title="Install the Windows drivers",
            what="Run Rebirth's driver setup: platform-tools, the two signed drivers, UsbDk and libusb.",
            why=(
                "Copying the firebreak setup block by hand is where most Windows runs "
                "stop. The script does the same work with each step independent, so a "
                "dead download does not abort the rest, and it reports what landed."
            ),
            do=(
                "Approve the Administrator prompt. It downloads from Microsoft's "
                "Update Catalog, GitHub and winget, then prints a summary."
            ),
            expect="Every line of the summary says OK.",
            risk="It installs drivers and adds libusb to your user PATH. Nothing else changes.",
            source=FIREBREAK,
            gate=drivers.gate,
            command=drivers.install_command,
            console=True,
        ),
        Step(
            id="unlock",
            title="Run firebreak: %s" % target,
            what="Let firebreak identify the Dot's bootloader and apply the matching amonet route.",
            why=(
                "For this Dot the chain is: USB BROM handshake -> amonet payload -> "
                "patched preloader and LK. On the default target it then installs "
                "root adb on Fire OS 6 build 8349, using Amazon's 4315 bridge build "
                "when the Dot is still on Fire OS 5.5.5.4. The fireos5 target instead "
                "installs rooted 5.5.5.4 on amonet v1.1.0 with TWRP 3.7.0_9-bboe2."
            ),
            do=(
                "Plug the Dot's micro-USB into the PC and its power adapter into the "
                "mains. Follow the ring: solid blue means it is waiting on you, green "
                "is fastboot, a rotating rainbow is amonet's fastboot, white is TWRP. "
                "If firebreak asks you to hold the action button, do it until it says "
                "to let go."
            ),
            diagram=guides.DOT2_RINGS,
            expect="The run ends with root adb (uid 0), or with TWRP for the fireos5 target.",
            risk=(
                "Medium. firebreak writes the boot chain. A power cut in the wrong "
                "window can leave the Dot needing its bootrom, but firebreak can "
                "resume a stopped run rather than starting over."
            ),
            source=FIREBREAK,
            confirm="Start firebreak now? Keep the Dot's power connected.",
            command=run_firebreak_command,
            console=True,
            diagnose=diagnose_firebreak_unlock,
        ),
        Step(
            id="verify",
            title="Verify root",
            what="Ask the Dot what user the shell runs as.",
            why="`adb shell id -u` returning 0 is the only meaningful check; a ring colour is not proof.",
            do="Nothing. Give Fire OS a moment to finish booting.",
            expect="0",
            risk="None.",
            source=FIREBREAK,
            gate=gate_root,
            command=lambda ctx: _adb_args(ctx, "shell", "id", "-u"),
        ),
    ]

    if option.id == "magisk":
        sequence.extend(magisk_steps())

    if option.id == "stock":
        # The confirmation has to come before the write, not after it.
        position = next(index for index, item in enumerate(sequence) if item.id == "unlock")
        sequence.insert(
            position,
            Step(
                id="stock-safety",
                title="Confirm the erase",
                what="Return the Dot to Amazon's firmware and lock the bootloader.",
                why="This is the undo. It erases the Dot and removes root.",
                do="Nothing. Rebirth asks once.",
                expect="You confirmed the erase.",
                risk="HIGH. Everything on the Dot is erased.",
                source=FIREBREAK,
                confirm="Erase the Dot and return it to stock?",
            ),
        )

    return sequence


def magisk_steps(label: str = "Dot") -> List[Step]:
    """Reboot to TWRP, flash Magisk, reboot, install the app, verify su.

    `label` is the short device name used in the messages: "Dot" for the
    Echo Dot (2nd gen), and "Echo" or "Echo Dot" for the firebreak Echoes.
    """
    def twrp_command(ctx: Context):
        command = _firebreak_command("twrp")
        if command is None:
            return magisk.twrp_command_fallback(ctx)
        return command

    return [
        Step(
            id="magisk-twrp",
            title="Boot the %s into TWRP" % label,
            what=(
                "Restart the unlocked %s into its recovery so Magisk can be "
                "flashed." % label
            ),
            why=(
                "Magisk installs by patching the boot image from recovery. The "
                "%s already has TWRP from the unlock; firebreak can boot it "
                "without guessing the button." % label
            ),
            do=(
                "Nothing. Rebirth asks firebreak to reboot the %s into TWRP. If "
                "firebreak is not installed, unplug the %s, hold VOLUME UP, plug "
                "the micro-USB cable back in and let go when the ring turns white."
                % (label, label)
            ),
            expect=(
                "`adb devices` lists the %s as `recovery` and the ring is white."
                % label
            ),
            risk="None. This only reboots into recovery.",
            source=FIREBREAK,
            command=twrp_command,
        ),
        magisk.magisk_flash_step("Fire OS 6"),
        magisk.magisk_reboot_step(),
        magisk.magisk_app_step(),
        magisk.magisk_verify_step(),
    ]


def _postmarketos_steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    return [
        _modes_step(),
        _offline_step(),
        Step(
            id="pmos-unlock",
            title="Unlock the Dot: amonet v2, TWRP and Fire OS 6",
            what=(
                "postmarketOS installs from TWRP, and a locked Dot has no TWRP. "
                "Unlock it first with firebreak, which erases the Dot and "
                "installs amonet v2, its TWRP and Fire OS 6. A Dot already in "
                "TWRP on amonet v2 skips this step and installs straight from "
                "recovery."
            ),
            why=(
                "Upstream requires an Echo unlocked with amonet-biscuit v2 and "
                "running Fire OS 6. On a stock Dot there is no adb and no TWRP, "
                "so holding VOLUME UP does nothing. Rebirth always runs "
                "`unlock fireos6 --factory-reset`: postmarketOS erases Fire OS "
                "anyway, and the default `unlock` fails when the old system slot "
                "does not mount or no Fire OS 5 setup exists to copy. The erased "
                "unlock writes amonet v2.0.1 with its TWRP to recovery, then "
                "Fire OS 6 8888 with root adb; that is the base postmarketOS "
                "needs. Do not use the Fire OS 5 target for this: it installs "
                "amonet v1.1.0, a different chain that postmarketOS does not "
                "support."
            ),
            do=(
                "Plug the Dot's micro-USB into the PC and its power adapter into "
                "the mains. Follow the ring: solid blue means it is waiting on "
                "you, green is fastboot, a rotating rainbow is amonet's fastboot, "
                "white is TWRP. If firebreak asks you to hold the action button, "
                "do it until it says to let go."
            ),
            diagram=guides.DOT2_RINGS,
            expect=(
                "The run ends with TWRP installed in recovery (and root adb on "
                "Fire OS 6 when the Dot's setup was kept)."
            ),
            risk=(
                "Medium. firebreak writes the boot chain and amonet replaces the "
                "stock bootloader. A Dot with no setup is erased. Keep the power "
                "connected; a stopped run can resume, and the backup later in "
                "this plan is the way back."
            ),
            source=FIREBREAK,
            already=_probe_pmos_base,
            gate=gate_pmos_unlock,
            confirm="Start firebreak unlock now? Keep the Dot's power connected.",
            command=run_firebreak_command,
            console=True,
        ),
        Step(
            id="pmos-prereq",
            title="Put the unlocked Dot in TWRP",
            what=(
                "postmarketOS is installed from TWRP, so the Dot must be in "
                "recovery before anything is pushed."
            ),
            why=(
                "The port is a set of TWRP zips, not a fastboot image. On the "
                "amonet v2 unlock from the step before, TWRP is reached by "
                "holding VOLUME UP while the micro-USB cable goes back in. A "
                "locked Dot cannot reach TWRP at all, and a Dot on amonet v1 "
                "(`unlock fireos5`) uses MUTE instead and is not the base "
                "postmarketOS needs."
            ),
            do=(
                "Unplug the Dot, hold VOLUME UP, plug the micro-USB cable back "
                "in and let go when the ring turns white. Wait a few seconds, "
                "then check that `adb devices` lists the Dot as `recovery`."
            ),
            expect="`adb devices` lists the Dot as `recovery` and the ring is white.",
            risk="None.",
            source=PMOS_GUIDE,
            gate=gate_twrp,
        ),
        Step(
            id="pmos-files",
            title="Get the postmarketOS zips and check them",
            what=(
                "Fetch amazon-biscuit-backup.zip, pmos-amazon-biscuit-*.zip "
                "and the Fire OS 6 update."
            ),
            why=(
                "The project publishes four zips per release. Each prints its own "
                "version, and the SHA256SUMS file in the same release is the only "
                "reliable way to know a download is intact. The backup zip collects "
                "this unit's factory calibration and the Amazon firmware the Linux "
                "install needs, so it has to be the same release as the install zip. "
                "Fire OS 6 comes from FTVDB and is checked against its MD5."
            ),
            do=(
                "Nothing. Rebirth downloads both zips, the SHA256SUMS file from "
                "%s and the newest Fire OS 6 update from FTVDB, then verifies them "
                "and keeps them in its own workspace. A copy already in the "
                "workspace or in Downloads is used instead of downloading again."
                % PMOS_RELEASES
            ),
            expect=(
                "Both zips and the Fire OS 6 update found; each zip matches its "
                "SHA256SUMS line, and the update matches FTVDB's MD5."
            ),
            risk="None. Nothing is written to the Dot yet.",
            source=PMOS_GUIDE,
            prepare=prepare_pmos_files,
        ),
        Step(
            id="pmos-firmware",
            title="Fire OS 6 on both slots",
            what="Make sure the Dot is running Fire OS 6, flashed twice, before postmarketOS replaces it.",
            why=(
                "The postmarketOS zip takes the Wi-Fi, Bluetooth and microphone "
                "firmware and the speaker correction curve from Fire OS 6's system "
                "partition. On an empty slot it cannot, and the install stops. The Dot "
                "has two system slots, so the update is flashed once per slot."
            ),
            do=(
                "If you already flashed Fire OS 6 twice after unlocking, nothing: move "
                "on. Otherwise Rebirth pushes the Fire OS 6 update downloaded earlier "
                "and installs it twice."
            ),
            expect="Fire OS 6 present on both slots; the second install reports success.",
            risk="Erases both Fire OS data partitions. Nothing on the Dot is set up yet at this point.",
            source=PMOS_GUIDE,
            command=_flash_fireos6,
            destructive=True,
        ),
        Step(
            id="pmos-backup",
            title="Back up the Dot",
            what="Install amazon-biscuit-backup.zip through TWRP: about 110 MB of things that exist nowhere else.",
            why=(
                "The backup holds the partition tables, both eMMC boot areas (one of "
                "them is this unit's factory calibration), partitions 1-12, the "
                "Wi-Fi/Bluetooth/microphone firmware, the speaker curve, the sounds "
                "and 265 ring animations. Installing postmarketOS erases the only "
                "other copy."
            ),
            do="Nothing. Do not unplug the Dot.",
            expect="The zip reports 4 firmware files, 4 fireos6 files, 1 speaker file, 67 earcons and 265 ring animations.",
            risk="None. It only reads the Dot and writes to /sdcard.",
            source=PMOS_GUIDE,
            command=_pmos_backup_command,
        ),
        Step(
            id="pmos-backup-pull",
            title="Copy the backup to this computer",
            what="Pull /sdcard/biscuit-backup off the Dot and keep it.",
            why=(
                "This folder is the only way back to Fire OS, and the next step erases "
                "the storage it currently sits on. The install refuses to run until "
                "it sees the COPIED marker, which is what the following step writes."
            ),
            do="Nothing. It is about a minute.",
            expect="A biscuit-backup folder in the workspace, with info.txt inside.",
            risk="None.",
            source=PMOS_GUIDE,
            command=_backup_pull_command,
        ),
        Step(
            id="pmos-backup-mark",
            title="Mark the backup as copied",
            what="Create the COPIED marker the installer checks for.",
            why="It is a deliberate speed bump: the zip will not erase the Dot until you have the backup somewhere else.",
            do="Nothing.",
            expect="The next step no longer refuses with 'backup not copied'.",
            risk="None.",
            source=PMOS_GUIDE,
            command=_backup_mark_command,
        ),
        Step(
            id="pmos-install",
            title="Install postmarketOS",
            what="Flash pmos-amazon-biscuit through TWRP. About five minutes.",
            why=(
                "The zip checks the backup, builds this Dot's boot image from its own "
                "kernel in memory, merges the Fire OS system, cache and userdata "
                "partitions, writes and verifies the system, and writes the boot image "
                "to both slots. The bootloaders, amonet and TWRP are not touched, so "
                "the Dot stays recoverable."
            ),
            do="Nothing. Do not unplug the Dot while it runs.",
            expect="The zip prints `postmarketOS is installed.`",
            risk=(
                "Medium. It rewrites the partition layout. If it stops, the stock-restore "
                "zip is how you get back; do not reboot into a half-written install."
            ),
            source=PMOS_GUIDE,
            confirm="Erase Fire OS and install postmarketOS on this Dot?",
            command=_pmos_install_command,
            destructive=True,
        ),
        Step(
            id="pmos-verify",
            title="Check the installer's own report",
            what="Read /tmp/biscuit-install.txt instead of trusting the exit code.",
            why="`adb sideload` and TWRP both report success for a zip that stopped with an error, and that report is the only reliable proof.",
            do="Nothing.",
            expect="It ends with the line `postmarketOS is installed.`",
            risk="None.",
            source=PMOS_GUIDE,
            gate=gate_pmos_installed,
        ),
        Step(
            id="pmos-reboot",
            title="Reboot into postmarketOS",
            what="Start the new system for the first time.",
            why="It boots in about ninety seconds, opens a Wi-Fi network and chimes.",
            do="Nothing.",
            expect="The ring lights; about a minute and a half later a `biscuit-XXXX` network appears.",
            risk="None.",
            source=PMOS_GUIDE,
            command=lambda ctx: _adb_args(ctx, "reboot"),
        ),
        Step(
            id="pmos-setup",
            title="Set it up from a phone",
            what="Join the Dot's own network and use its setup page.",
            why=(
                "The setup page creates your account, checks you are standing in front "
                "of the right Dot, joins your Wi-Fi and installs the optional voice and "
                "music apps. Until it finishes the Dot has postmarketOS's default "
                "account (user / 147147), so do not leave it half set up."
            ),
            do=(
                "Join `biscuit-XXXX` from a phone; the page opens by itself, or browse "
                "to http://192.168.4.1/. Password must be WPA2: WPA3-only networks fail. "
                "After Connect, the Dot joins your Wi-Fi and the setup hotspot closes, "
                "so the setup page stops loading. The next step finds the Dot on your "
                "Wi-Fi and prints the settings URL (http://<ip>:8080/) to open over "
                "plain HTTP."
            ),
            expect="PROVISIONING COMPLETE, and the ring fills and turns white.",
            risk="None.",
            source=PMOS_GUIDE,
            note=(
                "The settings page is plain HTTP and the setup hotspot is open, so "
                "finish setup where the network is yours. Port 80 is not used; a "
                "browser that forces HTTPS cannot open the settings page."
            ),
        ),
        _pmos_network_step("pmos-network"),
    ]


def _echomuse_steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    return [
        _modes_step(),
        _offline_step(),
        Step(
            id="emuse-prereq",
            title="The Dot must already be unlocked",
            what="EchoMuse installs on top of amonet's unlock. It does not unlock anything itself.",
            why=(
                "The emOS wizard writes the boot partition and keeps the original in "
                "the second slot. Without amonet and TWRP underneath, there is no way "
                "back from a bad write."
            ),
            do="Run `rebirth unlock biscuit` first if you have not. Then leave the Dot plugged in.",
            expect="TWRP or root adb answers.",
            risk="None. This step only checks.",
            source=ECHOMUSE_GUIDE,
            gate=gate_unlocked,
        ),
        Step(
            id="emuse-controller",
            title="Install the EchoMuse controller in Home Assistant",
            what="Add the EchoMuse app to Home Assistant OS and start it.",
            why=(
                "The controller is the other half: it detects the wake word, manages "
                "the Dot and serves the provisioning wizard. Home Assistant Container "
                "cannot install apps, so the Docker route in the README is the "
                "alternative."
            ),
            do=(
                "In Home Assistant: Settings > Apps > App store > EchoMuse > Install, "
                "then Start. Open its web UI. Copy the controller LAN address it "
                "prints in the log if Home Assistant has more than one interface."
            ),
            expect="The EchoMuse dashboard opens and offers `Provision Device`.",
            risk="None on the Dot.",
            source=ECHOMUSE_GUIDE,
        ),
        Step(
            id="emuse-twrp",
            title="Put the Dot in TWRP",
            what="The wizard talks to TWRP, so start the Dot in recovery.",
            why=(
                "firebreak can do it for you, which avoids guessing the button. If "
                "firebreak is not installed, the button is VOLUME UP while plugging "
                "in (MUTE on amonet v1)."
            ),
            do="Nothing if firebreak is installed. Otherwise unplug, hold the button, plug back in.",
            expect="`adb devices` shows the Dot as `recovery`, and the ring is white.",
            risk="None.",
            source=ECHOMUSE_GUIDE,
            note="Moving the cable to another computer restarts the Dot out of TWRP, so run the wizard where the Dot is plugged in.",
            command=lambda ctx: _firebreak_command("twrp"),
        ),
        Step(
            id="emuse-wizard",
            title="Run the wizard: eight steps, Chrome or Edge only",
            what="Replace the boot partition with emOS through the browser.",
            why=(
                "The wizard uses WebUSB, which only Chromium browsers have, and needs "
                "a secure page. It escrows the original boot image to your computer, "
                "installs EchoMuse, builds emOS from your Dot's own kernel, flashes it, "
                "verifies the write and then walks the Wi-Fi setup."
            ),
            do=(
                "Open the dashboard in Chrome or Edge, `Provision Device`, then follow "
                "steps 1-8. Keep `Wipe data and cache` off. KEEP the "
                "echomuse-stock-boot-*.img file it downloads: it is your undo. Do not "
                "unplug the Dot at any point; the cable is its power."
            ),
            expect="The transcript says `emOS is running.` and the ring shows two blue segments waiting for Wi-Fi.",
            risk=(
                "Medium. It writes the boot partition. The wizard's `Restore escrowed "
                "boot image` puts it back in about ten seconds, so keep that file."
            ),
            source=ECHOMUSE_GUIDE,
            note=(
                "If the ring goes red and stops, or one segment orbits for over a "
                "minute, use Restore escrowed boot image. Solid amber means it is "
                "recovering by itself: do not unplug it."
            ),
        ),
        Step(
            id="emuse-verify",
            title="Confirm emOS is up",
            what="Check the ring and the console before you close the wizard.",
            why=(
                "A Dot has no screen. The ring pattern is the only status display, and "
                "the serial console over the same USB cable is the only log."
            ),
            do=(
                "Expect a blue arc while it starts, then the Wi-Fi setup. After setup "
                "the ring fills white. Reach TWRP again with VOLUME UP (MUTE on amonet "
                "v1) if you ever need the restore."
            ),
            expect="The ring is white and the wizard reports provisioning complete.",
            risk="None.",
            source=ECHOMUSE_GUIDE,
        ),
    ]


def _postmarketos_stock_steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    return [
        _modes_step(),
        Step(
            id="pmos-undo-files",
            title="Get the stock-restore zip, Fire OS 6 and the backup folder",
            what=(
                "Three things are needed: amazon-biscuit-stock-restore.zip, the "
                "Fire OS 6 update and the biscuit-backup folder from the first "
                "install."
            ),
            why=(
                "The stock-restore zip refuses to guess at a partition table. It uses "
                "this unit's own tables and partitions from the backup, then clears the "
                "space postmarketOS used. Fire OS 6 is downloaded from FTVDB and "
                "checked against its MD5."
            ),
            do=(
                "Nothing. Rebirth downloads the stock-restore zip from the same "
                "release as the install and the newest Fire OS 6 update from FTVDB. "
                "Point Rebirth at the backup folder only if it is not in the workspace."
            ),
            expect="Everything found; the backup has an info.txt and the Fire OS 6 update matches FTVDB's MD5.",
            risk="None yet.",
            source=PMOS_GUIDE,
            prepare=prepare_pmos_undo,
        ),
        Step(
            id="pmos-stock-restore",
            title="Put the stock layout back",
            what="Flash amazon-biscuit-stock-restore.zip. About three minutes.",
            why=(
                "This restores the stock partition table and this Dot's own persist, "
                "boot and misc partitions. amonet and TWRP stay installed, so the Dot "
                "stays unlocked."
            ),
            do="Nothing. Do not unplug the Dot.",
            expect="The zip prints the Fire OS install commands and finishes.",
            risk="Erases postmarketOS and everything installed on it.",
            source=PMOS_GUIDE,
            confirm="Erase postmarketOS and restore the stock layout?",
            command=_pmos_stock_command,
            destructive=True,
        ),
        Step(
            id="pmos-stock-fireos",
            title="Install Fire OS 6 twice, once per slot",
            what="Flash Amazon's update through TWRP, reboot recovery, flash it again.",
            why=(
                "The stock-restore leaves the data partition blank, and the Dot has two "
                "system slots. The update has to be installed once for each of them or "
                "the second slot boots nothing."
            ),
            do="Nothing. Rebirth pushes the Fire OS 6 update downloaded earlier and installs it twice.",
            expect="Both installs report success, and the Dot boots Fire OS 6.",
            risk="Medium. Only use an update that names biscuit.",
            source=PMOS_GUIDE,
            command=_flash_fireos6,
            destructive=True,
        ),
        Step(
            id="pmos-stock-reboot",
            title="Reboot",
            what="Start Fire OS again.",
            why="The stock layout is back, the update is on both slots, and TWRP is still there.",
            do="Nothing.",
            expect="Fire OS boots. Re-run `rebirth unlock biscuit` if you want root back.",
            risk="None.",
            source=PMOS_GUIDE,
            command=lambda ctx: _adb_args(ctx, "reboot"),
        ),
    ]


def steps(option: FirmwareOption, ctx: Context) -> List[Step]:
    if option.id == "postmarketos":
        return _postmarketos_steps(option, ctx)
    if option.id == "postmarketos-stock":
        return _postmarketos_stock_steps(option, ctx)
    if option.id == "postmarketos-reinstall":
        return _postmarketos_reinstall_steps(option, ctx)
    if option.id == "echomuse":
        return _echomuse_steps(option, ctx)
    return _fireos_steps(option, ctx)
