"""Rebirth desktop app - the whole jailbreak as a click-through wizard.

Tkinter only, no extra dependencies. The terminal app and this one share the same
catalogue, preflight checks, step text and exploit runners; this file adds the
window, the device/target pickers, the ready check and the Next button.

Nothing here reimplements an exploit. Commands still run through the step engine,
their output is streamed into the window (and the log file), and fastbrick or
firebreak get a real console window when they need to ask a question.
"""

from __future__ import annotations

import argparse
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from typing import Dict, List, Optional

from . import (
    __app_name__,
    __version__,
    detect,
    diagnostics,
    downloads,
    drivers,
    finddot,
    modes,
    preflight,
    recovery,
    ui,
)
from . import wiki
from . import settings as settings_store
from .catalog import Device, FirmwareOption, all_devices, firmware_verdict, resolve
from .methods import checkers as checkers_method
from .queue import DeviceQueue, FAILED, PASSED, PENDING, RUNNING, SKIPPED
from .runner import Stop
from .session import FileSlot, Session, default_assets, fetch_slot, file_slots, slot_path
from .state import JournalError, State, clean_serial, serial_token, serials_match

try:
    import tkinter as tk
    from tkinter import filedialog, font as tkfont
    from tkinter import messagebox, simpledialog, ttk
except Exception:  # pragma: no cover - tkinter ships with python.org builds
    tk = None


# --------------------------------------------------------------------------- look
BG = "#101217"
RAIL = "#0b0d11"
PANEL = "#191c24"
PANEL_2 = "#222630"
BORDER = "#2c313d"
GHOST_HOVER = "#2b313d"
TEXT = "#e7eaf1"
MUTED = "#98a2b4"
ACCENT = "#ff6b35"
ACCENT_HOVER = "#ff8255"
ACCENT_INK = "#171310"
OK = "#46d99b"
WARN = "#ffc857"
BAD = "#ff6b6b"
LINK = "#79c0ff"

# Secondary text, status chips, step boxes and the output log use their own
# tokens. Each theme supplies every token, so a light theme never inherits a
# dark status box or a badge with unreadable text.
FAINT = "#808a9c"
DISABLED = "#929cad"
SUBTLE = "#8b95a7"
DIM = "#8b95a7"
SOFT = "#c3cad7"
OK_TEXT = "#b9e4cf"
WARN_TEXT = "#e8cf94"
BAD_TEXT = "#ff9a9a"
BAD_HINT = "#e0b7b7"
OK_BG = "#1b352c"
WARN_BG = "#3a3220"
BAD_BG = "#3a2226"
ACCENT_BG = "#33201a"
INFO_BG = "#1b2530"
OK_BOX = "#12261f"
OK_BORDER = "#2a5a45"
WARN_BOX = "#221b10"
WARN_BORDER = "#5a4a2a"
BAD_BOX = "#261a1d"
BAD_BORDER = "#4e2c33"
LOG_BG = "#0a0c10"
LOG_BORDER = "#232833"
LOG_TEXT = "#b7c0ce"
# Stronger outline for clickable cards and list boxes. BORDER is deliberately
# quiet; this line is visible enough to show where one option ends and the next
# begins.
CARD_LINE = "#3d4656"

THEMES = {
    "dark": {
        "BG": "#101217", "RAIL": "#0b0d11", "PANEL": "#191c24", "PANEL_2": "#222630",
        "BORDER": "#2c313d", "CARD_LINE": "#3d4656", "GHOST_HOVER": "#2b313d", "TEXT": "#e7eaf1", "MUTED": "#98a2b4",
        "ACCENT": "#ff6b35", "ACCENT_HOVER": "#ff8255", "ACCENT_INK": "#171310",
        "OK": "#46d99b", "WARN": "#ffc857", "BAD": "#ff6b6b", "LINK": "#79c0ff",
        "FAINT": "#808a9c", "DISABLED": "#929cad", "SUBTLE": "#8b95a7", "DIM": "#8b95a7",
        "SOFT": "#c3cad7", "OK_TEXT": "#b9e4cf", "WARN_TEXT": "#e8cf94",
        "BAD_TEXT": "#ff9a9a", "BAD_HINT": "#e0b7b7",
        "OK_BG": "#1b352c", "WARN_BG": "#3a3220", "BAD_BG": "#3a2226",
        "ACCENT_BG": "#33201a", "INFO_BG": "#1b2530",
        "OK_BOX": "#12261f", "OK_BORDER": "#2a5a45",
        "WARN_BOX": "#221b10", "WARN_BORDER": "#5a4a2a",
        "BAD_BOX": "#261a1d", "BAD_BORDER": "#4e2c33",
        "LOG_BG": "#0a0c10", "LOG_BORDER": "#232833", "LOG_TEXT": "#b7c0ce",
    },
    "light": {
        "BG": "#f6f7f9", "RAIL": "#e9edf2", "PANEL": "#ffffff", "PANEL_2": "#eef1f5",
        "BORDER": "#c8cfd9", "CARD_LINE": "#aeb8c7", "GHOST_HOVER": "#dfe4ec", "TEXT": "#18202c", "MUTED": "#556070",
        "ACCENT": "#b23f0e", "ACCENT_HOVER": "#973308", "ACCENT_INK": "#ffffff",
        "OK": "#116f3f", "WARN": "#8a5a00", "BAD": "#b42318", "LINK": "#0b5cad",
        "FAINT": "#5f6b7a", "DISABLED": "#5c6878", "SUBTLE": "#5c6777", "DIM": "#636e7d",
        "SOFT": "#344054", "OK_TEXT": "#145c3a", "WARN_TEXT": "#6b4a00",
        "BAD_TEXT": "#9e1c14", "BAD_HINT": "#7c2d29",
        "OK_BG": "#dff5e8", "WARN_BG": "#fff1cc", "BAD_BG": "#fde7e5",
        "ACCENT_BG": "#fde4d8", "INFO_BG": "#e0efff",
        "OK_BOX": "#eaf7ef", "OK_BORDER": "#8ac7a5",
        "WARN_BOX": "#fff8e6", "WARN_BORDER": "#d9b25c",
        "BAD_BOX": "#fdf0ef", "BAD_BORDER": "#d99a96",
        "LOG_BG": "#fbfcfd", "LOG_BORDER": "#d5dae2", "LOG_TEXT": "#26303f",
    },
    "midnight": {
        "BG": "#0c1420", "RAIL": "#080e17", "PANEL": "#131e2d", "PANEL_2": "#1b2a3d",
        "BORDER": "#273a52", "CARD_LINE": "#3a526f", "GHOST_HOVER": "#243850", "TEXT": "#e6edf7", "MUTED": "#94a6bf",
        "ACCENT": "#ff8a4c", "ACCENT_HOVER": "#ffa06b", "ACCENT_INK": "#17120e",
        "OK": "#4adeaa", "WARN": "#ffd166", "BAD": "#ff7580", "LINK": "#7cc4ff",
        "FAINT": "#7b8ea8", "DISABLED": "#8d9fba", "SUBTLE": "#879ab5", "DIM": "#8194ae",
        "SOFT": "#c9d7ea", "OK_TEXT": "#b8e6d5", "WARN_TEXT": "#ecd79a",
        "BAD_TEXT": "#ff9fa7", "BAD_HINT": "#e2bcc0",
        "OK_BG": "#17362f", "WARN_BG": "#3a3120", "BAD_BG": "#3a2229",
        "ACCENT_BG": "#33221a", "INFO_BG": "#1b2a3c",
        "OK_BOX": "#102a25", "OK_BORDER": "#285a50",
        "WARN_BOX": "#241d12", "WARN_BORDER": "#5c4a2c",
        "BAD_BOX": "#28191d", "BAD_BORDER": "#542d35",
        "LOG_BG": "#080f19", "LOG_BORDER": "#223247", "LOG_TEXT": "#bccbe0",
    },
    "graphite": {
        "BG": "#17181a", "RAIL": "#101113", "PANEL": "#202226", "PANEL_2": "#2a2d33",
        "BORDER": "#383c44", "CARD_LINE": "#4b515e", "GHOST_HOVER": "#343840", "TEXT": "#eceef2", "MUTED": "#a0a7b3",
        "ACCENT": "#ffb454", "ACCENT_HOVER": "#ffc57a", "ACCENT_INK": "#1a1510",
        "OK": "#5ee0a5", "WARN": "#ffd166", "BAD": "#ff7a7a", "LINK": "#8ec5ff",
        "FAINT": "#808894", "DISABLED": "#939aa5", "SUBTLE": "#8f96a1", "DIM": "#8f96a1",
        "SOFT": "#d0d4db", "OK_TEXT": "#bfe3d0", "WARN_TEXT": "#ecd7a2",
        "BAD_TEXT": "#ffa3a3", "BAD_HINT": "#e4bcbc",
        "OK_BG": "#1e362c", "WARN_BG": "#3a3324", "BAD_BG": "#3a2528",
        "ACCENT_BG": "#33271c", "INFO_BG": "#202b36",
        "OK_BOX": "#14251f", "OK_BORDER": "#2f5646",
        "WARN_BOX": "#241e14", "WARN_BORDER": "#5a4a30",
        "BAD_BOX": "#281c1e", "BAD_BORDER": "#523235",
        "LOG_BG": "#0e0f11", "LOG_BORDER": "#2c2f35", "LOG_TEXT": "#c3c7cf",
    },
    "contrast": {
        "BG": "#000000", "RAIL": "#000000", "PANEL": "#0d0d0d", "PANEL_2": "#1c1c1c",
        "BORDER": "#6b6b6b", "CARD_LINE": "#9a9a9a", "GHOST_HOVER": "#333333", "TEXT": "#ffffff", "MUTED": "#c7c7c7",
        "ACCENT": "#ffd400", "ACCENT_HOVER": "#ffe14d", "ACCENT_INK": "#000000",
        "OK": "#5cff9d", "WARN": "#ffd400", "BAD": "#ff5555", "LINK": "#7cc4ff",
        "FAINT": "#b3b3b3", "DISABLED": "#a6a6a6", "SUBTLE": "#bfbfbf", "DIM": "#9a9a9a",
        "SOFT": "#e6e6e6", "OK_TEXT": "#5cff9d", "WARN_TEXT": "#ffd400",
        "BAD_TEXT": "#ff8080", "BAD_HINT": "#ffb3b3",
        "OK_BG": "#0d2e1b", "WARN_BG": "#332a00", "BAD_BG": "#3a1212",
        "ACCENT_BG": "#332b00", "INFO_BG": "#0e2233",
        "OK_BOX": "#0d2e1b", "OK_BORDER": "#5cff9d",
        "WARN_BOX": "#1c1700", "WARN_BORDER": "#ffd400",
        "BAD_BOX": "#260b0b", "BAD_BORDER": "#ff5555",
        "LOG_BG": "#000000", "LOG_BORDER": "#6b6b6b", "LOG_TEXT": "#ffffff",
    },
}


def apply_theme(name: str) -> str:
    """Set the module colour palette; unknown names fall back to Dark."""
    key = name if name in THEMES else "dark"
    globals().update(THEMES[key])
    return key


# Tools the ready check can install with one click. preflight builds the
# platform command (winget on Windows, Homebrew on macOS).
INSTALLABLE_TOOLS = ("adb", "fastboot", "uv")

STEP_SLOTS = {
    "amonet": ("amonet",),
    "unlock-package": ("amonet",),
    "temp-root-run": (),
    "prep-ghostlock": ("ghostlock",),
    "prep-downgrade": ("ghostlock",),
    "bootroot": ("bootroot",),
    "rom-files": ("rom", "gapps"),
    "root-files": ("rom", "magisk"),
    "stock-file": ("stock",),
    "pmos-files": ("pmos_backup", "pmos", "fireos"),
    "pmos-undo-files": ("pmos_stock", "fireos"),
    "pmos-backup": ("pmos_backup",),
    "pmos-install": ("pmos",),
}

# Steps that fetch a file, so the only one that can use a Cancel button.
DOWNLOAD_STEPS = {
    "amonet",
    "bootroot",
    "rom-files",
    "stock-file",
    "guide-package",
    "pmos-files",
    "pmos-undo-files",
    "kindle-books",
    "kindle-files",
    "fire-play",
}


def asset_path(name: str) -> str:
    """Path to a bundled asset, also from inside the one-file PyInstaller exe.

    PyInstaller unpacks the bundle into ``sys._MEIPASS``; a source run keeps the
    files in ``rebirth/assets``. Missing files are not an error: the window then
    keeps Tk's default icon instead of failing to start.
    """
    base = getattr(sys, "_MEIPASS", "")
    if base:
        candidate = os.path.join(base, "rebirth", "assets", name)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", name)


def _write_crash_log(assets: str, text: str) -> str:
    """Append an unexpected error to the GUI log and return its path.

    Windowed builds have no console, so an error that is not written to a file
    can disappear. Every top-level error path goes through this helper.
    """
    path = os.path.join(assets or default_assets(), "logs", "gui.log")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text.rstrip() + "\n\n")
    except OSError:
        pass
    return path


def step_needs_run(step) -> bool:
    """True when clicking the primary button has work to do.

    A read-only page with nothing to execute is a single click: Next marks it
    read and moves on. Gated or confirmed pages still go through the step engine,
    because the gate or the confirmation is the work.
    """
    if step.command is not None or step.prepare is not None:
        return True
    if step.gate is not None or step.confirm:
        return True
    return False


def auto_action(step, done: bool) -> str:
    """What automatic mode should do with this step.

    advance: already done, just move on. read: a page with nothing to run, so
    skip it without a click. run: start it by itself (downloads, commands,
    console scripts and confirmed flashes all count once auto mode is on).
    manual: the step needs work on the device first, so stop and explain.
    """
    if done:
        return "advance"
    # A manual step asks for work on the device (buttons held, a cable moved,
    # a backup taken). Stop for it even when it has no command or gate; the
    # next step checks the result, but nobody performed the work yet.
    if getattr(step, "manual", False):
        return "manual"
    # Advice-only pages ("read the modes table") have nothing to run.
    if step.command is None and step.prepare is None and step.gate is None:
        return "read"
    return "run"

def rewind_stale_fastbrick(session) -> str:
    """Undo a stale 'fastbrick done' mark when the Show is in stock fastboot.

    A stock bootloader has no kaeru-version. In that mode the unlock has not
    run, even if an older Rebirth build wrongly saved fastbrick as completed.
    Clear that step and every later done mark, then let the caller start at
    fastbrick instead of stopping at the TWRP check and asking for a step back.
    """
    if session is None or session.device.codename != "checkers":
        return ""
    ids = [step.id for step in session.steps]
    if "fastbrick" not in ids:
        return ""
    index = ids.index("fastbrick")
    if session.first_pending() <= index:
        return ""
    if checkers_method.fastboot_mode(session.ctx) != "stock":
        return ""
    for step in session.steps[index:]:
        if session.is_done(step):
            session.mark_pending(step)
    return (
        "The Show is in stock fastboot, so the unlock has not run. "
        "Rebirth moved back to step %d: %s."
        % (index + 1, session.steps[index].title)
    )


NEXT_STEPS = {
    ("checkers", "rooted-stock"): [
        "Fire OS is still Amazon's. Block updates before you reconnect Wi-Fi, or an OTA can undo this.",
        "To use a normal launcher, install its APK, then disable the Amazon launcher. The XDA thread has the exact settings.",
    ],
    ("checkers", "lineageos"): [
        "First boot takes several minutes; that is the runtime being built, not a hang.",
        "Set the Show up like any Android 11 tablet. Play Store is there through MindTheGapps.",
        "The verified pre-flash restore point is in the workspace: `rebirth restore-point --restore` brings Fire OS back.",
    ],
    ("trona", "lineageos"): [
        "First boot takes several minutes; that is Android building its runtime, not a hang.",
        "Root is part of the step list: power off, hold VOLUME DOWN, connect USB for hacked fastboot, then run the Magisk root step.",
        "If LineageOS does not start after root, flash the original boot.img from the LineageOS ZIP in fastboot to undo root.",
    ],
    ("onyx", "lineageos"): [
        "First boot takes several minutes; let the tablet settle for about 10 minutes after setup.",
        "Play Store comes from MindTheGapps. On a 2 GB model, upstream advises against GApps because it can make LineageOS slow.",
        "Root is part of this target: when LineageOS is up, the last two steps flash a Magisk 31.1 boot image in hacked fastboot and install the Magisk app.",
        "If you are already on LineageOS 24.0, choose Root LineageOS 24.0 only (Magisk 31.1) instead of the Fire OS unlock target.",
    ],
    ("onyx", "root"): [
        "This target works on LineageOS 24.0 only. It does not need Fire OS, TWRP, recovery or the unlock package.",
        "Power off, hold VOLUME DOWN, connect USB for hacked fastboot, then run the root step. LineageOS and your data stay as they are.",
        "If Magisk shows root is active, open Magisk > Settings and turn on Superuser access as needed.",
    ],
    ("trona", "root"): [
        "The tablet keeps its current LineageOS data. Only the boot partition was changed.",
        "If Magisk is installed but adb shell su is denied, open Magisk > Settings > Superuser and turn on Show system apps.",
        "If LineageOS does not start, enter hacked fastboot and flash the original boot.img from the LineageOS ZIP to undo root.",
    ],
    ("checkers", "twrp-only"): [
        "Fire OS is untouched. Hold Volume Up while applying power to boot TWRP.",
        "Hold Volume Down while applying power for fastboot; MUTE + Volume Down + power gives the insecure preloader.",
    ],
    ("checkers", "restore-stock"): [
        "The Show is back on Amazon's firmware. Reconnect it and set it up as usual.",
    ],
    ("biscuit", "fireos6"): [
        "Root adb is live over USB; adb shell id -u returns 0.",
        "Keep your adb key safe: anyone with it has root on the Dot.",
    ],
    ("biscuit", "fireos5"): [
        "Fire OS 5.5.5.4 is installed with TWRP 3.7.0_9-bboe2.",
        "Vol Up while applying power boots TWRP.",
    ],
    ("biscuit", "factory-reset"): [
        "The Dot is erased and running rooted Fire OS 6 with TWRP available.",
    ],
    ("biscuit", "stock"): [
        "The Dot is erased and back on Amazon's firmware, with the bootloader locked again.",
    ],
    ("biscuit", "postmarketos"): [
        "The Dot runs postmarketOS. The last step finds its IP and prints the settings URL (http://<ip>:8080/); the Find my Dot on Wi-Fi button finds it again later.",
        "Updates come over the network from that page; a new install zip is only needed for a fresh install.",
        "Keep the biscuit-backup folder from the install: it is the only way back to Fire OS.",
    ],
    ("biscuit", "echomuse"): [
        "emOS is installed; the EchoMuse controller in Home Assistant manages it from here.",
        "Keep the echomuse-stock-boot-*.img the wizard downloaded: it restores the original boot image in about ten seconds.",
        "Volume Up while applying power reaches TWRP; on amonet v1 it is Mute instead.",
    ],
    ("biscuit", "postmarketos-reinstall"): [
        "postmarketOS is installed again, in place, with no backup step. The last step finds the Dot's IP and prints the settings URL (http://<ip>:8080/).",
        "Settings and files on the Dot were erased. Its firmware and sounds were kept from its settings store.",
        "Join the `biscuit-XXXX` network from a phone and finish setup to replace the default account.",
    ],
    ("biscuit", "postmarketos-stock"): [
        "The stock layout and Fire OS 6 are back. amonet and TWRP are still installed, so the Dot is still unlocked.",
        "Run `rebirth unlock biscuit --option fireos6` if you want root adb again.",
    ],
    ("firetablet", "google-play"): [
        "If Play still says the tablet is uncertified, give Google up to 24 hours, then recheck Play Store > Settings > About.",
        "Fire OS 6 uses the legacy Android 7.1 Google stack. If the install/update test failed, run the Debloat target instead and use Fire Toolbox for Play.",
        "Turn USB debugging off when you are done; ADB access is powerful.",
        "Restore Amazon apps re-enables every package this plan disabled, including the updater.",
    ],
    ("firetablet", "debloat"): [
        "The tablet stays on Fire OS with its bootloader locked; this is not root or a custom ROM.",
        "Rebirth checks the home screen after each batch and automatically re-enables every changed package if it stops responding.",
        "Restore Amazon apps undoes the package changes if an Amazon service is missed.",
    ],
    ("firetablet", "restore"): [
        "Updates and telemetry are back on. Nothing was reinstalled, only re-enabled.",
    ],
    ("firetv", "debloat"): [
        "Turn ADB debugging back off under Settings > My Fire TV > Developer Options.",
        "If Fire OS protected the OTA client, block updates at the router instead.",
        "A bootloader unlock exists for some 4K models, but it needs Linux and TWRP; it is not part of this build.",
    ],
    ("firetv", "restore"): [
        "Ads, telemetry and updates are back on. Nothing was reinstalled, only re-enabled.",
    ],
    ("onyx", "unlock"): [
        "The tablet stays on Fire OS with TWRP and Magisk root. VOLUME UP at power reaches TWRP, VOLUME DOWN reaches hacked fastboot.",
        "To replace Fire OS, choose the LineageOS target for onyx.",
        "Never write LK, preloader or TZ: there is no working BROM recovery on this tablet.",
    ],
    ("raspite", "unlock"): [
        "The tablet stays on Fire OS with TWRP and Magisk root. VOLUME UP at power reaches TWRP, VOLUME DOWN reaches hacked fastboot.",
        "LineageOS 24.0 is official for raspite. Flash the latest amonet-raspite in TWRP first, then follow the LineageOS install guide.",
        "Never write LK, preloader or TZ: there is no working BROM recovery on this tablet.",
    ],
    ("sheldon", "linux-unlock"): [
        "The Windows GhostLock steps prepare the preloader. On Windows, Rebirth runs the BootROM stage in WSL 2 with usbipd-win; a FireISO Linux live USB is the fallback.",
        "In TWRP flash sheldon-tz-PS7669.zip first, then the LineageOS 20 ZIP from amazon-oss/releases.",
        "Unlocking drops Widevine to L3, so Netflix and Prime Video play in SD at best.",
    ],
    ("mantis", "linux-unlock"): [
        "The Windows GhostLock steps prepare the preloader. On Windows, Rebirth runs the BootROM stage in WSL 2 with usbipd-win; a FireISO Linux live USB is the fallback.",
        "Only LineageOS 14.1 exists for mantis. Known gaps: HDR, Dolby E-AC-3 and Alexa voice search.",
    ],
    ("tank", "linux-unlock"): [
        "The BootROM stage runs in WSL 2 with usbipd-win, or from a Linux live USB; open the case and short CLK.",
        "Install the LineageOS 14.1 build for tank from amazon-oss/releases in TWRP. Netflix and Dolby do not work.",
    ],
    ("ford", "linux-unlock"): [
        "The BootROM stage runs in WSL 2 with usbipd-win, or from a Linux live USB. Older preloaders use the volume button; newer ones need a pin short.",
        "Flash LineageOS 14.1 (or 12.1) for ford/austin in TWRP. 1 GB RAM: keep apps light.",
    ],
    ("austin", "linux-unlock"): [
        "The BootROM stage runs in WSL 2 with usbipd-win, or from a Linux live USB; open the case and short the pin.",
        "Flash LineageOS 14.1 (or 12.1) for ford/austin in TWRP. 1 GB RAM: keep apps light.",
    ],
    ("mustang", "linux-unlock"): [
        "The BootROM stage runs in WSL 2 with usbipd-win, or from a Linux live USB. On Fire OS 6.3.1.2 or older you can use mtk-su first; newer builds need the pin short.",
        "LineageOS 14.1, 16.0 and 18.1 exist for mustang; the 18.1 microphone does not work.",
    ],
}


# --------------------------------------------------------------------------- widgets
class ScrollFrame:
    """A frame that scrolls inside a canvas, with the mouse wheel wired up.

    Composition rather than subclassing keeps `import rebirth.gui` working even
    on a Python without tkinter, so the launcher can print a useful message.
    """

    def __init__(self, master, bg=None):
        bg = BG if bg is None else bg
        self.frame = tk.Frame(master, bg=bg)
        self.canvas = tk.Canvas(self.frame, bg=bg, bd=0, highlightthickness=0)
        self.bar = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="right", fill="y")
        self._bar_packed = True
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._body_changed)
        self.canvas.bind("<Configure>", self._canvas_changed)
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", self._wheel_linux, add="+")
        self.canvas.bind_all("<Button-5>", self._wheel_linux, add="+")

    def pack(self, **kwargs):
        self.frame.pack(**kwargs)

    def _body_changed(self, event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._sync_bar()

    def _canvas_changed(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self._sync_bar()

    def _sync_bar(self) -> None:
        """Only show the scrollbar when the page is actually taller than the view."""
        try:
            box = self.canvas.bbox("all")
            if not box:
                return
            needed = (box[3] - box[1]) > self.canvas.winfo_height() + 2
            if needed and not self._bar_packed:
                self.bar.pack(side="right", fill="y")
                self._bar_packed = True
            elif not needed and self._bar_packed:
                self.bar.pack_forget()
                self._bar_packed = False
        except tk.TclError:
            pass

    def _under_pointer(self, event) -> bool:
        try:
            if not self.frame.winfo_exists():
                return False
            widget = self.frame.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return False
        while widget is not None:
            if widget is self.frame:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _scroll(self, units: int) -> None:
        try:
            first, last = self.canvas.yview()
        except tk.TclError:
            return
        if first <= 0.0 and last >= 1.0:
            return
        self.canvas.yview_scroll(units, "units")

    def _wheel(self, event) -> None:
        if not self._under_pointer(event):
            return
        delta = event.delta
        if delta == 0:
            return
        self._scroll(-1 if delta > 0 else 1)

    def _wheel_linux(self, event) -> None:
        if not self._under_pointer(event):
            return
        self._scroll(-1 if event.num == 4 else 1)


def _enable_dpi_awareness() -> None:
    """Declare this process DPI-aware before any Tk window exists.

    Without this, Windows renders the window at 96 DPI and bitmap-stretches it
    on a scaled display: everything is blurry, and a 620-pixel minimum is
    multiplied by the scale until it no longer fits a 768-pixel-tall laptop.
    """
    if os.name != "nt":
        return
    try:
        import ctypes
    except ImportError:
        return
    try:
        # PER_MONITOR_AWARE_V2, Windows 10 1703 and later.
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError, ValueError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except (AttributeError, OSError, ValueError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError, ValueError):
        pass


TIP_DELAY = 450


class Tooltip:
    """A short hover hint for one widget, shown in a single shared popup.

    The popup is created on first use and reused, so moving the pointer across a
    row of buttons never stacks windows. It appears after `delay` milliseconds,
    sits just below the pointer, and is clamped to the screen edge. A click, a
    leave, or the widget being destroyed withdraws it. Every Tk call is guarded,
    because a page change can destroy the widget while the delay is pending.
    """

    _popup: Optional[tk.Toplevel] = None
    _label: Optional[tk.Label] = None
    font = ("Segoe UI", 9)
    enabled = True

    def __init__(self, widget, text: str, delay: int = TIP_DELAY):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._job = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        """Start the delay again from zero on every fresh hover."""
        self._cancel()
        if not Tooltip.enabled:
            return
        try:
            self._job = self.widget.after(self.delay, self._show)
        except tk.TclError:
            self._job = None

    def _cancel(self) -> None:
        if self._job is None:
            return
        try:
            self.widget.after_cancel(self._job)
        except tk.TclError:
            pass
        self._job = None

    def _show(self) -> None:
        self._job = None
        if not self.text or not Tooltip.enabled:
            return
        try:
            if not self.widget.winfo_exists():
                return
            x = self.widget.winfo_pointerx() + 14
            y = self.widget.winfo_pointery() + 18
            screen_width = self.widget.winfo_screenwidth()
            screen_height = self.widget.winfo_screenheight()
        except tk.TclError:
            return

        popup = Tooltip._popup
        label = Tooltip._label
        # A page redraw can destroy the old popup. Drop dead handles so the
        # next hover builds a fresh popup instead of failing on a dead window.
        try:
            if popup is not None and not popup.winfo_exists():
                popup = None
        except tk.TclError:
            popup = None
        if popup is None or label is None:
            popup = None
            label = None
            Tooltip._popup = None
            Tooltip._label = None
        try:
            if popup is None:
                # Owned by the top-level window, not by a page widget, so a
                # page redraw does not destroy it under a pending hover.
                popup = tk.Toplevel(self.widget.winfo_toplevel())
                popup.wm_overrideredirect(True)
                label = tk.Label(
                    popup,
                    text="",
                    font=Tooltip.font,
                    justify="left",
                    wraplength=420,
                    padx=10,
                    pady=6,
                )
                label.pack(padx=1, pady=1)
                Tooltip._popup = popup
                Tooltip._label = label
            # Read the colours now so a theme change shows in the next tip.
            popup.configure(bg=BORDER)
            label.configure(text=self.text, bg=PANEL_2, fg=TEXT)
            width = label.winfo_reqwidth()
            height = label.winfo_reqheight()
            x = max(4, min(x, screen_width - width - 8))
            y = max(4, min(y, screen_height - height - 8))
            popup.geometry("+%d+%d" % (x, y))
            popup.deiconify()
            popup.lift()
        except tk.TclError:
            return

    def _hide(self, _event=None) -> None:
        self._cancel()
        Tooltip.hide_popup()

    @classmethod
    def hide_popup(cls) -> None:
        """Hide the shared popup; forget it if the window is already gone."""
        popup = cls._popup
        if popup is None:
            return
        try:
            popup.withdraw()
        except tk.TclError:
            cls._popup = None
            cls._label = None

    @classmethod
    def reset(cls) -> None:
        """Drop the shared popup before a full window redraw.

        A theme change destroys every page widget. Destroying the old popup
        here stops a stale tip from floating over the new window and clears
        the class handles, so later hovers build a popup in the new colours.
        """
        popup = cls._popup
        cls._popup = None
        cls._label = None
        if popup is None:
            return
        try:
            popup.destroy()
        except tk.TclError:
            pass


class RebirthApp:
    """The desktop wizard: one window, one page per stage of a plan."""

    def __init__(
        self,
        device: Optional[Device] = None,
        option: Optional[FirmwareOption] = None,
        assets: Optional[str] = None,
    ):
        if tk is None:
            raise RuntimeError("tkinter is not available")
        _enable_dpi_awareness()
        self.settings = settings_store.load()
        apply_theme(str(self.settings.get("theme", "dark")))
        # macOS uses small point sizes by default, which are hard to read on a
        # Retina or external display. Enlarge text, buttons and cards there.
        self.ui_scale = 1.35 if sys.platform == "darwin" else 1.0
        Tooltip.enabled = bool(self.settings.get("hover_tips", True))
        self.root = tk.Tk()
        self.root.title("%s %s  -  Amazon device unlock" % (__app_name__, __version__))
        self.root.configure(bg=BG)
        self._set_window_icon()
        self.auto_var = tk.BooleanVar(
            master=self.root, value=bool(self.settings.get("auto_advance", True))
        )
        self.scale = self._apply_dpi()
        # The layout is designed at 900x520; scale that minimum with the display
        # so it still fits a 1366x768 laptop at 125% (where it becomes 1125x650).
        min_width = int(900 * self.scale)
        min_height = int(520 * self.scale)
        self.root.minsize(min_width, min_height)

        self._pick_fonts()
        self._style()

        work_x, work_y, work_w, work_h = self._work_area()
        base_width = 1320 if sys.platform == "darwin" else 1180
        base_height = 920 if sys.platform == "darwin" else 800
        width = min(int(base_width * self.scale), max(min_width, work_w - 80))
        height = min(int(base_height * self.scale), max(min_height, work_h - 80))
        x = work_x + max(8, (work_w - width) // 2)
        y = work_y + max(8, (work_h - height) // 3)
        self.root.geometry("%dx%d+%d+%d" % (width, height, x, y))

        self.state = State()
        self.assets = os.path.abspath(assets or default_assets())
        os.makedirs(self.assets, exist_ok=True)
        # Tk callback errors are silent in windowed builds; show and log them.
        self.root.report_callback_exception = self._tk_error

        self.device = device
        self.option = option
        self.session: Optional[Session] = None
        self.slots: List[FileSlot] = []
        self.files: Dict[str, str] = {}

        # A queue is built before it starts. Entries get their serial at the
        # cable-swap screen; queue_mode is true only while that sequence runs.
        self.device_queue = DeviceQueue()
        self.queue_mode = False
        self.queue_index = 0
        self.queue_serial = ""
        self.queue_transition = False

        self.index = 0
        self.busy = False
        self.cancel_event = threading.Event()
        self.closing = False
        self.finished_recorded = False

        # Unattended running and the live "still working" spinner. `manual`
        # steps pause the run; everything else is advanced automatically.
        self.auto_run = False
        self.auto_advance = bool(self.settings.get("auto_advance", True))
        self._resume_auto = False
        self.launched_step = None
        self._advance_job = None
        self._auto_job = None
        self._spin_job = None
        self._spin_angle = 0
        self._busy_since = 0.0
        self._busy_label = "Working"
        self.spinner = None
        self._spin_arc = None
        self.attention_box = None
        self.auto_check = None
        self.runall_btn = None

        self.screen = ""
        self.log: Optional[tk.Text] = None
        self.log_empty = True
        self.primary: Optional[tk.Button] = None
        self.back_btn: Optional[tk.Button] = None
        self.skip_btn: Optional[tk.Button] = None
        self.jump_box = None
        self.jump_var = None
        self.status_label: Optional[tk.Label] = None
        self.fetch_label: Optional[tk.Label] = None
        self.fetching = False
        self.scan_label: Optional[tk.Label] = None
        self.firmware_label: Optional[tk.Label] = None
        self.diagnostics_link: Optional[tk.Label] = None
        self.diagnostics_busy = False
        self.recovery_link: Optional[tk.Label] = None
        self.recovery_busy = False
        self.finddot_busy = False
        self.finddot_link: Optional[tk.Label] = None
        self.build_text = ""
        self._chips: Dict[str, tk.Label] = {}
        self.stage_widgets = []
        self.detected = set()
        self.serials: Dict[str, List[str]] = {}
        self.detected_items: List[dict] = []
        self.device_choices: List[dict] = []
        self.selected_serial = ""
        self._device_choice_missing = False
        self.device_choice_box = None
        self.device_choice_var = None
        self.device_choice_note = None
        self.search_text = ""
        self.scanning = False
        self.pending_asks = []
        self.probe_token = 0

        self.queue: "queue.Queue" = queue.Queue()
        ui.set_output(self._thread_emit)
        ui.set_prompts(ask=self._ask, confirm=self._confirm)

        self._build_shell()

        if self.device is not None and self.option is not None:
            self.show_ready()
        elif self.device is not None:
            self.show_target()
        else:
            self.show_welcome()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(60, self._pump)
        self._scan()
        self.root.after(3500, self._auto_scan)

    # ------------------------------------------------------------------ setup
    def _work_area(self):
        """The desktop minus the taskbar, so the window never opens under it."""
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes

                rect = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(
                    0x0030, 0, ctypes.byref(rect), 0
                ):
                    return (
                        rect.left,
                        rect.top,
                        rect.right - rect.left,
                        rect.bottom - rect.top,
                    )
            except (AttributeError, OSError, ValueError):
                pass
        return (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())

    def _apply_dpi(self) -> float:
        """Match Tk's point sizes to the real display DPI, and return the scale."""
        dpi = 0
        if os.name == "nt":
            try:
                import ctypes

                dpi = int(ctypes.windll.user32.GetDpiForWindow(self.root.winfo_id()))
            except (AttributeError, OSError, ValueError):
                dpi = 0
        if dpi <= 0:
            try:
                dpi = int(round(self.root.winfo_fpixels("1i")))
            except tk.TclError:
                dpi = 96
        dpi = max(96, min(dpi, 288))
        try:
            self.root.tk.call("tk", "scaling", dpi / 72.0)
        except tk.TclError:
            pass
        return dpi / 96.0

    def _pick_fonts(self) -> None:
        try:
            families = set(tkfont.families(self.root))
        except Exception:
            families = set()
        family = next((name for name in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Helvetica") if name in families), "Helvetica")
        mono = next((name for name in ("Consolas", "Menlo", "Courier New") if name in families), "Courier New")
        self.family = family
        scale = getattr(self, "ui_scale", 1.0)

        def pt(size: int) -> int:
            return max(9, int(round(size * scale)))

        Tooltip.font = (family, pt(10))
        self.f_small = (family, pt(9))
        self.f_small_bold = (family, pt(9), "bold")
        self.f_body = (family, pt(10))
        self.f_bold = (family, pt(10), "bold")
        self.f_medium = (family, pt(11))
        self.f_medium_bold = (family, pt(11), "bold")
        self.f_h2 = (family, pt(15), "bold")
        self.f_h1 = (family, pt(24), "bold")
        self.f_logo = (family, pt(20), "bold")
        self.f_tag = (family, pt(9), "bold")
        self.f_mono = (mono, pt(9))
        self.f_mono_big = (mono, pt(10))

    def _style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Rebirth.Horizontal.TProgressbar",
            troughcolor=PANEL_2,
            background=ACCENT,
            bordercolor=PANEL_2,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=6,
        )
        # Scrollbar thumbs use BORDER and brighten to MUTED on hover, so the
        # bar and its arrows stay visible on every theme background.
        for scrollbar in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.configure(
                scrollbar,
                background=BORDER,
                troughcolor=BG,
                bordercolor=BG,
                arrowcolor=MUTED,
                darkcolor=BORDER,
                lightcolor=BORDER,
                relief="flat",
                borderwidth=0,
                arrowsize=10,
            )
            style.map(
                scrollbar,
                background=[("active", MUTED), ("!active", BORDER)],
            )
        # Themed drop-down used by the step picker. The option database colours
        # the popup list too; ttk's clam theme otherwise draws a white list.
        combo_pad = 6 if sys.platform == "darwin" else 4
        style.configure(
            "Rebirth.TCombobox",
            fieldbackground=PANEL_2,
            background=PANEL_2,
            foreground=TEXT,
            arrowcolor=MUTED,
            bordercolor=BORDER,
            lightcolor=PANEL_2,
            darkcolor=PANEL_2,
            selectbackground=PANEL_2,
            selectforeground=TEXT,
            padding=combo_pad,
            font=self.f_small,
        )
        style.map(
            "Rebirth.TCombobox",
            fieldbackground=[("readonly", PANEL_2), ("disabled", PANEL)],
            # Tk's macOS clam theme maps background to a pale default for the
            # active/pressed arrow. Map every state explicitly so the arrow box
            # stays dark after a device is selected.
            background=[
                ("disabled", PANEL),
                ("active", PANEL_2),
                ("pressed", PANEL_2),
                ("readonly", PANEL_2),
                ("!disabled", PANEL_2),
            ],
            foreground=[("readonly", TEXT), ("disabled", MUTED)],
            selectbackground=[("readonly", PANEL_2)],
            selectforeground=[("readonly", TEXT)],
            arrowcolor=[("disabled", DISABLED), ("!disabled", MUTED)],
            bordercolor=[("focus", ACCENT), ("!focus", BORDER)],
            lightcolor=[
                ("disabled", PANEL),
                ("active", PANEL_2),
                ("pressed", PANEL_2),
                ("!disabled", PANEL_2),
            ],
            darkcolor=[
                ("disabled", PANEL),
                ("active", PANEL_2),
                ("pressed", PANEL_2),
                ("!disabled", PANEL_2),
            ],
        )
        self.root.option_add("*TCombobox*Listbox.background", PANEL_2)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", ACCENT_INK)
        self.root.option_add("*TCombobox*Listbox.font", self.f_small)

        # macOS Tk draws plain tk.Button and tk.Checkbutton with native Aqua
        # controls, which ignore the app palette. ttk's clam theme is drawn by
        # Tk itself, so the same styles and colours work on every platform.
        # Each button kind has a normal and a compact style; disabled, hover
        # and pressed states are mapped so every control stays readable.
        button_styles = {
            "Primary": (ACCENT, ACCENT_INK, ACCENT_HOVER, PANEL_2),
            "Ghost": (PANEL_2, TEXT, GHOST_HOVER, PANEL_2),
            "Subtle": (PANEL, MUTED, PANEL_2, PANEL),
        }
        button_pad = (
            int(round(16 * self.ui_scale)),
            int(round(9 * self.ui_scale)),
        )
        small_pad = (
            int(round(11 * self.ui_scale)),
            int(round(6 * self.ui_scale)),
        )
        for label, (base_bg, base_fg, hover_bg, disabled_bg) in button_styles.items():
            for prefix, padding, font in (
                ("Rebirth.", button_pad, self.f_medium_bold),
                ("Rebirth.Small.", small_pad, self.f_small_bold),
            ):
                name = prefix + label + ".TButton"
                style.configure(
                    name,
                    background=base_bg,
                    foreground=base_fg,
                    padding=padding,
                    font=font,
                    relief="flat",
                    borderwidth=0,
                    bordercolor=base_bg,
                    lightcolor=base_bg,
                    darkcolor=base_bg,
                    focuscolor=base_fg,
                    anchor="center",
                )
                style.map(
                    name,
                    background=[
                        ("disabled", disabled_bg),
                        ("pressed", hover_bg),
                        ("active", hover_bg),
                    ],
                    foreground=[("disabled", DISABLED), ("!disabled", base_fg)],
                    bordercolor=[
                        ("disabled", disabled_bg),
                        ("pressed", hover_bg),
                        ("active", hover_bg),
                        ("!disabled", base_bg),
                    ],
                    lightcolor=[
                        ("disabled", disabled_bg),
                        ("pressed", hover_bg),
                        ("active", hover_bg),
                        ("!disabled", base_bg),
                    ],
                    darkcolor=[
                        ("disabled", disabled_bg),
                        ("pressed", hover_bg),
                        ("active", hover_bg),
                        ("!disabled", base_bg),
                    ],
                )
        # The Next button after a completed step keeps the accent fill and
        # gets a green edge, matching the complete box below the step.
        complete = "Rebirth.Complete.TButton"
        style.configure(
            complete,
            background=ACCENT,
            foreground=ACCENT_INK,
            padding=(16, 8),
            font=self.f_medium_bold,
            relief="flat",
            borderwidth=2,
            bordercolor=OK,
            lightcolor=OK,
            darkcolor=OK,
            focuscolor=ACCENT_INK,
            anchor="center",
        )
        style.map(
            complete,
            background=[
                ("disabled", PANEL_2),
                ("pressed", ACCENT_HOVER),
                ("active", ACCENT_HOVER),
            ],
            foreground=[("disabled", DISABLED), ("!disabled", ACCENT_INK)],
            bordercolor=[("disabled", PANEL_2), ("!disabled", OK)],
            lightcolor=[("disabled", PANEL_2), ("!disabled", OK)],
            darkcolor=[("disabled", PANEL_2), ("!disabled", OK)],
        )
        # Checkboxes use the same drawn theme: the box fills with the accent
        # colour when ticked, and the tick itself uses the accent ink colour.
        for name, background, foreground, font, padding in (
            ("Rebirth.TCheckbutton", PANEL, TEXT, self.f_body, (2, 4)),
            ("RebirthBar.TCheckbutton", BG, MUTED, self.f_small, (4, 2)),
        ):
            style.configure(
                name,
                background=background,
                foreground=foreground,
                font=font,
                padding=padding,
                focuscolor=background,
                indicatorbackground=PANEL_2,
                indicatorforeground=ACCENT,
                indicatormargin=(1, 1, 8, 1),
                upperbordercolor=BORDER,
                lowerbordercolor=BORDER,
            )
            style.map(
                name,
                background=[("active", background)],
                foreground=[("disabled", DISABLED), ("!disabled", foreground)],
                indicatorbackground=[
                    ("selected", ACCENT),
                    ("pressed", PANEL_2),
                    ("!selected", PANEL_2),
                ],
                indicatorforeground=[
                    ("selected", ACCENT_INK),
                    ("!selected", foreground),
                ],
                upperbordercolor=[
                    ("selected", ACCENT),
                    ("disabled", BORDER),
                    ("!selected", BORDER),
                ],
                lowerbordercolor=[
                    ("selected", ACCENT),
                    ("disabled", BORDER),
                    ("!selected", BORDER),
                ],
            )

    def _build_shell(self) -> None:
        self.root.grid_rowconfigure(0, weight=0)
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        rail = tk.Frame(self.root, bg=RAIL, width=252)
        rail.grid(row=0, column=0, rowspan=2, sticky="ns")
        rail.grid_propagate(False)

        brand = tk.Frame(rail, bg=RAIL)
        brand.pack(fill="x", padx=24, pady=(30, 26))
        tk.Label(brand, text="REBIRTH", bg=RAIL, fg=TEXT, font=self.f_logo).pack(anchor="w")
        tk.Label(
            brand,
            text="Amazon device unlock toolkit",
            bg=RAIL,
            fg=ACCENT,
            font=self.f_small_bold,
        ).pack(anchor="w", pady=(2, 0))

        # Always-visible way back to the first screen. It is in the rail (not a
        # page footer) so it stays in the same place on every screen, including
        # the steps screen where Back only moves one step at a time.
        self.home_btn = self._button(
            rail,
            "Home",
            self._go_home,
            "ghost",
            tip="Go back to the main menu. Completed steps and queued devices are kept.",
        )
        self.home_btn.pack(fill="x", padx=24, pady=(0, 18))

        stages = tk.Frame(rail, bg=RAIL)
        stages.pack(fill="x", padx=24)
        for number, name in enumerate(
            ["Pick the device", "Choose the target", "Ready check", "Run the steps"], 1
        ):
            row = tk.Frame(stages, bg=RAIL)
            row.pack(fill="x", pady=4)
            badge = tk.Label(
                row,
                text=str(number),
                width=3,
                bg=PANEL_2,
                fg=MUTED,
                font=self.f_small_bold,
                padx=2,
                pady=3,
            )
            badge.pack(side="left")
            label = tk.Label(row, text=name, bg=RAIL, fg=MUTED, font=self.f_body)
            label.pack(side="left", padx=(10, 0))
            self.stage_widgets.append((badge, label, name))

        bottom = tk.Frame(rail, bg=RAIL)
        bottom.pack(side="bottom", fill="x", padx=24, pady=(0, 22))
        tk.Label(
            bottom,
            text="v%s" % __version__,
            bg=RAIL,
            fg=FAINT,
            font=self.f_small,
        ).pack(anchor="w")
        settings_link = tk.Label(
            bottom,
            text="Settings",
            bg=RAIL,
            fg=MUTED,
            font=self.f_small,
            cursor="hand2",
        )
        settings_link.pack(anchor="w", pady=(6, 0))
        settings_link.bind("<Button-1>", lambda event: self.show_settings())
        Tooltip(settings_link, "Theme and behaviour choices for Rebirth.")
        sources = tk.Label(
            bottom,
            text="Sources & credits",
            bg=RAIL,
            fg=MUTED,
            font=self.f_small,
            cursor="hand2",
        )
        sources.pack(anchor="w", pady=(6, 0))
        sources.bind("<Button-1>", lambda event: self._show_sources())
        Tooltip(sources, "Every upstream project Rebirth drives, with links.")
        recovery_link = tk.Label(
            bottom,
            text="Recovery guide",
            bg=RAIL,
            fg=MUTED,
            font=self.f_small,
            cursor="hand2",
        )
        recovery_link.pack(anchor="w", pady=(6, 0))
        recovery_link.bind("<Button-1>", lambda event: self._show_recovery())
        self.recovery_link = recovery_link
        Tooltip(recovery_link, "What to do when a run stops on the device.")
        bundle_link = tk.Label(
            bottom,
            text="Diagnostics bundle",
            bg=RAIL,
            fg=MUTED,
            font=self.f_small,
            cursor="hand2",
        )
        bundle_link.pack(anchor="w", pady=(4, 0))
        bundle_link.bind("<Button-1>", lambda event: self._save_diagnostics())
        self.diagnostics_link = bundle_link
        Tooltip(bundle_link, "Bundle the logs, doctor output and journal into one ZIP.")

        self.rail_summary = tk.Frame(rail, bg=RAIL)
        self.rail_summary.pack(side="bottom", fill="x", padx=24, pady=(0, 16))

        # The mode bar stays above every page: current USB mode on top and the
        # button/ring guide for the selected device below, so it is on screen
        # while a step is running and while a mode has to be changed.
        self.mode_bar = tk.Frame(self.root, bg=PANEL)
        self.mode_bar.grid(row=0, column=1, sticky="ew")
        self.content = tk.Frame(self.root, bg=BG)
        self.content.grid(row=1, column=1, sticky="nsew")

    # ------------------------------------------------------------------ helpers
    def _button(self, parent, text, command, kind="ghost", tip="", small=False, **kwargs):
        """Make one flat button in the app's palette.

        The ttk clam styles keep the palette on macOS, where a plain Tk button
        would turn into a native grey Aqua button. `tip` is a short hover hint;
        it is attached here so every button gets the same delay and popup.
        `kind` picks the colours: primary for the one orange call to action on
        a page, ghost for a normal grey action, subtle for a quiet one.
        """
        label = {"primary": "Primary", "ghost": "Ghost", "subtle": "Subtle"}.get(
            kind, "Ghost"
        )
        prefix = "Rebirth.Small." if small else "Rebirth."
        button = ttk.Button(
            parent,
            text=text,
            command=command,
            style=prefix + label + ".TButton",
            cursor="hand2",
            takefocus=True,
            **kwargs,
        )
        if tip:
            Tooltip(button, tip)
        return button

    def _small_button(self, parent, text, command, kind="ghost", tip=""):
        """A compact button for dense rows; the style uses a smaller font and padding."""
        return self._button(parent, text, command, kind, tip=tip, small=True)

    def _set_primary(self, text, command, enabled=True):
        """Re-label and re-point the primary button, or grey it out."""
        if self.primary is None:
            return
        self.primary.configure(
            text=text,
            command=command,
            state="normal" if enabled else "disabled",
            style="Rebirth.Primary.TButton",
            cursor="hand2" if enabled else "arrow",
        )

    def _chip(self, parent, text, fg=MUTED, bg=PANEL_2):
        """A small inline status pill, for firmware state and similar facts."""
        return tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=self.f_small_bold,
            padx=8,
            pady=2,
        )

    def _set_stage(self, active: int) -> None:
        """Light the rail's stage badges up to and including `active`."""
        for index, (badge, label, name) in enumerate(self.stage_widgets):
            if index < active:
                badge.configure(text="\u2713", bg=OK_BG, fg=OK)
                label.configure(text=name, fg=MUTED, font=self.f_body)
            elif index == active:
                badge.configure(text=str(index + 1), bg=ACCENT, fg=ACCENT_INK)
                label.configure(text=name, fg=TEXT, font=self.f_bold)
            else:
                badge.configure(text=str(index + 1), bg=PANEL_2, fg=MUTED)
                label.configure(text=name, fg=MUTED, font=self.f_body)

    def _clear(self) -> None:
        """Destroy the current page and forget the widget handles it owned."""
        self._page_scroll = None
        self._cancel_job("_advance_job")
        self._cancel_job("_auto_job")
        self._cancel_job("_spin_job")
        self.spinner = None
        self._spin_arc = None
        self.attention_box = None
        self.auto_check = None
        self.runall_btn = None
        self.device_choice_box = None
        self.device_choice_var = None
        self.device_choice_note = None
        self.log = None
        self.primary = None
        self.back_btn = None
        self.skip_btn = None
        self.jump_box = None
        self.jump_var = None
        self.status_label = None
        self.fetch_label = None
        self.scan_label = None
        self.firmware_label = None
        self._chips = {}
        for child in self.content.winfo_children():
            child.destroy()
        self._render_mode_bar()

    def _mode_device(self) -> Optional[Device]:
        if self.device is not None:
            return self.device
        for item in getattr(self, "detected_items", []) or []:
            codename = item.get("codename") if isinstance(item, dict) else ""
            if not codename:
                continue
            for device in all_devices():
                if device.codename == codename:
                    return device
        return None

    def _mode_status(self, active: Optional[Device]):
        """Return the one-line Current mode text and the full hover text.

        The header is a fixed-height strip, so it must stay on one line even
        when several USB devices are connected or the window is narrow. With
        one device the line shows its name, mode and ring/light look. With
        several devices it shows a count and up to three short entries; the
        full list, including every look, is returned as the second value for
        the hover hint where it can wrap without moving the page.
        """
        items = [
            item for item in (getattr(self, "detected_items", []) or []) if isinstance(item, dict)
        ]
        if not items:
            # The scan looks for every supported Amazon device, so the empty
            # state must stay generic and never name one model.
            if getattr(self, "scanning", False):
                text = "Scanning USB..."
            else:
                text = (
                    "No supported Amazon device detected. Plug the device in "
                    "and turn it on."
                )
            return text, text
        rows = []
        for item in items:
            name = item.get("name") or item.get("codename") or "Device"
            mode_text = item.get("mode") or item.get("kind") or "unknown mode"
            short = "%s: %s" % (name, mode_text)
            full = short
            codename = item.get("codename") or ""
            device = active if active is not None and active.codename == codename else None
            if device is None and codename:
                for candidate in all_devices():
                    if candidate.codename == codename:
                        device = candidate
                        break
            if device is not None and item.get("state") != "sideload":
                matched = modes.match_mode(
                    device,
                    item.get("kind", ""),
                    item.get("state", ""),
                    item.get("recovery_name", ""),
                )
                if matched is not None and matched.screen:
                    full += "  -  Looks: " + matched.screen
            rows.append((short, full))
        if len(rows) == 1:
            return rows[0][1], rows[0][1]
        shown = [short for short, _full in rows[:3]]
        header = "%d devices: %s" % (len(rows), "; ".join(shown))
        if len(rows) > 3:
            header += "; +%d more" % (len(rows) - 3)
        detail = "Detected over USB (%d device%s):\n" % (
            len(rows),
            "" if len(rows) == 1 else "s",
        ) + "\n".join("  -  " + full for _short, full in rows)
        return header, detail

    def _render_mode_bar(self) -> None:
        bar = getattr(self, "mode_bar", None)
        if bar is None:
            return
        try:
            for child in bar.winfo_children():
                child.destroy()
        except tk.TclError:
            return
        tk.Frame(bar, bg=BORDER, height=1).pack(side="bottom", fill="x")
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(fill="x", padx=44, pady=(7, 7))

        active = self._mode_device()
        head = tk.Frame(inner, bg=PANEL)
        head.pack(fill="x")
        tk.Label(
            head, text="Current mode", bg=PANEL, fg=ACCENT, font=self.f_tag
        ).pack(side="left", anchor="n")
        has_device = bool(getattr(self, "detected_items", []) or [])
        header_text, detail_text = self._mode_status(active)
        status_font = self.f_small_bold if has_device else self.f_small
        status = tk.Label(
            head,
            text=header_text,
            bg=PANEL,
            fg=TEXT if has_device else MUTED,
            font=status_font,
            justify="left",
            anchor="w",
        )
        if detail_text:
            # The header stays on one line; hovering it shows the complete
            # list when several devices make the line shorten with an ellipsis.
            Tooltip(status, detail_text)
        mode_button = self._small_button(
            head,
            "Mode guide",
            self._show_mode_guide,
            kind="subtle",
            tip="Buttons and light codes for each mode of this device.",
        )
        mode_button.pack(side="right", padx=(10, 0), anchor="n")
        status.pack(side="left", fill="x", expand=True, padx=(10, 0))
        # Reserve room for the "Current mode" label, the Mode guide button and
        # their gaps. One line with an ellipsis keeps the header the same height
        # for one device, several devices and no device on Windows and macOS.
        self._fit_single_line(
            status,
            head,
            header_text,
            font_spec=status_font,
            reserve=270,
            floor=160,
        )

    def _show_mode_guide(self) -> None:
        """Open the compact button and light guide for the active device."""
        active = self._mode_device()
        rows = modes.guide(active) if active is not None else []
        if not rows:
            hint = (
                "Pick a device or plug one in. Its buttons and light codes show here."
                if active is None
                else "No button guide for this device yet."
            )
            messagebox.showinfo("Mode guide", hint, parent=self.root)
            return
        text = self._text_dialog(
            "Rebirth - mode guide",
            "HOW TO GET INTO EACH MODE",
            active.name,
            "Buttons and light codes for each mode. The top bar shows the mode the device is in now.",
            720,
            560,
        )
        text.tag_configure("head", foreground=TEXT, font=self.f_medium_bold, spacing1=8)
        text.tag_configure("plain", foreground=MUTED, font=self.f_small, spacing1=2)
        for name, keys, look in rows:
            text.insert("end", name + "\n", ("head",))
            text.insert("end", "Keys: " + keys + "\n", ("plain",))
            text.insert("end", "Looks: " + look + "\n\n", ("plain",))
        text.configure(state="disabled")

    def _header(self, parent, kicker, title, subtitle=""):
        """The kicker, title and optional wrapped subtitle at the top of a page."""
        box = tk.Frame(parent, bg=BG)
        tk.Label(box, text=kicker, bg=BG, fg=ACCENT, font=self.f_tag).pack(anchor="w")
        tk.Label(box, text=title, bg=BG, fg=TEXT, font=self.f_h1).pack(anchor="w", pady=(2, 4))
        if subtitle:
            note = tk.Label(
                box,
                text=subtitle,
                bg=BG,
                fg=MUTED,
                font=self.f_body,
                justify="left",
                wraplength=660,
            )
            note.pack(anchor="w")
            self._fit_wrap(note, box)
        return box

    def _page(self, kicker, title, subtitle=""):
        """Clear the content area and lay out a scrolling page with a footer."""
        self._clear()
        outer = tk.Frame(self.content, bg=BG)
        outer.pack(fill="both", expand=True)

        footer = tk.Frame(outer, bg=BG)
        footer.pack(side="bottom", fill="x", padx=44, pady=(12, 22))
        tk.Frame(outer, bg=BORDER, height=1).pack(side="bottom", fill="x", padx=44)

        head = self._header(outer, kicker, title, subtitle)
        head.pack(fill="x", padx=44, pady=(32, 6))

        scroll = ScrollFrame(outer, BG)
        scroll.pack(fill="both", expand=True, padx=(44, 26), pady=(0, 0))
        # Keep the current scroll frame so the welcome page can pin its search
        # bar above the scrolling area and return to the top on new devices.
        self._page_scroll = scroll
        inner = tk.Frame(scroll.body, bg=BG)
        inner.pack(fill="both", expand=True, padx=(0, 12), pady=(10, 16))

        left = tk.Frame(footer, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        right = tk.Frame(footer, bg=BG)
        right.pack(side="right")
        return inner, left, right

    def _subhead(self, parent, text, note=""):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(20, 8))
        tk.Label(row, text=text, bg=BG, fg=TEXT, font=self.f_medium_bold).pack(side="left")
        if note:
            tk.Label(row, text=note, bg=BG, fg=MUTED, font=self.f_small).pack(
                side="left", padx=(10, 0)
            )
        return row

    def _panel(self, parent):
        outer = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        inner = tk.Frame(outer, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=18, pady=14)
        outer.pack(fill="x", pady=(0, 4))
        return inner

    def _fit_wrap(self, label, container, reserve=0, floor=200):
        """Keep wrapped text inside its column instead of clipping at small sizes."""
        def fit(event):
            room = event.width - reserve
            if room >= floor:
                try:
                    label.configure(wraplength=room)
                except tk.TclError:
                    pass

        container.bind("<Configure>", fit, add="+")
        return label

    def _fit_single_line(self, label, container, text, font_spec, reserve=0, floor=120):
        """Put `text` on one line, shortening it with an ellipsis when needed.

        A plain Tk label clips long text without a marker. This callback measures
        the real font so the header never wraps to several lines on Windows or
        macOS, wherever the platform font is wider. It cuts at a separator near
        the end when possible, so the remaining words stay readable. The caller
        keeps the full text in a tooltip.
        """
        try:
            measure = tkfont.Font(root=self.root, font=font_spec).measure
        except Exception:
            measure = None

        def shorten(room: int) -> str:
            if measure is None or room <= 0 or measure(text) <= room:
                return text
            ellipsis = "\u2026"
            low, high = 0, len(text)
            while low < high:
                mid = (low + high + 1) // 2
                if measure(text[:mid].rstrip() + ellipsis) <= room:
                    low = mid
                else:
                    high = mid - 1
            if low <= 0:
                return ellipsis
            clipped = text[:low].rstrip()
            for separator in ("  -  ", ": ", "; ", " - ", " "):
                cut = clipped.rfind(separator)
                if cut >= len(clipped) * 3 // 4:
                    clipped = clipped[:cut].rstrip()
                    break
            return clipped + ellipsis

        def fit(event=None) -> None:
            width = event.width if event is not None else container.winfo_width()
            room = max(floor, int(width) - reserve)
            try:
                label.configure(text=shorten(room))
            except tk.TclError:
                pass

        container.bind("<Configure>", fit, add="+")
        fit()
        return label

    def _place_dialog(self, window, width, height):
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 3)
        x = max(8, min(x, self.root.winfo_screenwidth() - width - 8))
        y = max(8, min(y, self.root.winfo_screenheight() - height - 56))
        window.geometry("%dx%d+%d+%d" % (width, height, x, y))

    def _update_rail(self) -> None:
        self._render_mode_bar()
        for child in self.rail_summary.winfo_children():
            child.destroy()
        if self.screen in ("queue", "queue_connect", "queue_summary") and self.device_queue:
            tk.Label(
                self.rail_summary,
                text="QUEUE",
                bg=RAIL,
                fg=FAINT,
                font=self.f_tag,
            ).pack(anchor="w")
            if self.screen == "queue_summary":
                value = "%d of %d passed" % (
                    self.device_queue.passed,
                    len(self.device_queue),
                )
            elif self.screen == "queue_connect" and self.queue_mode:
                value = "Device %d of %d" % (
                    self.queue_index + 1,
                    len(self.device_queue),
                )
            else:
                value = "%d device%s" % (
                    len(self.device_queue),
                    "" if len(self.device_queue) == 1 else "s",
                )
            tk.Label(
                self.rail_summary,
                text=value,
                bg=RAIL,
                fg=TEXT,
                font=self.f_bold,
                wraplength=180,
                justify="left",
            ).pack(anchor="w", pady=(3, 10))
            if self.screen == "queue_connect" and self.queue_mode:
                entry = self.device_queue.entries[self.queue_index]
                tk.Label(
                    self.rail_summary,
                    text="TARGET",
                    bg=RAIL,
                    fg=FAINT,
                    font=self.f_tag,
                ).pack(anchor="w")
                tk.Label(
                    self.rail_summary,
                    text=entry.option.name,
                    bg=RAIL,
                    fg=MUTED,
                    font=self.f_small,
                    wraplength=180,
                    justify="left",
                ).pack(anchor="w", pady=(3, 0))
            return
        if self.device is None:
            tk.Label(
                self.rail_summary,
                text="No device selected",
                bg=RAIL,
                fg=FAINT,
                font=self.f_tag,
            ).pack(anchor="w")
            return
        tk.Label(
            self.rail_summary,
            text="DEVICE",
            bg=RAIL,
            fg=FAINT,
            font=self.f_tag,
        ).pack(anchor="w")
        tk.Label(
            self.rail_summary,
            text=self.device.name,
            bg=RAIL,
            fg=TEXT,
            font=self.f_bold,
            wraplength=180,
            justify="left",
        ).pack(anchor="w", pady=(3, 10))
        if self.option is not None:
            tk.Label(
                self.rail_summary,
                text="TARGET",
                bg=RAIL,
                fg=FAINT,
                font=self.f_tag,
            ).pack(anchor="w")
            tk.Label(
                self.rail_summary,
                text=self.option.name,
                bg=RAIL,
                fg=MUTED,
                font=self.f_small,
                wraplength=180,
                justify="left",
            ).pack(anchor="w", pady=(3, 0))

    def _bind_click(self, widget, command) -> None:
        widget.configure(cursor="hand2")
        widget.bind("<Button-1>", lambda event: command())
        for child in widget.winfo_children():
            self._bind_click(child, command)

    def _bind_tooltip_tree(self, widget, text: str) -> None:
        """Attach the same hover hint to a widget and all of its children.

        Pointer events land on the deepest child under the cursor, so a hint
        attached only to a card frame never appears over its labels. Device
        picker rows are built from several frames and labels; every part of a
        row carries the hint so it shows wherever the pointer rests.
        """
        if not text:
            return
        Tooltip(widget, text)
        for child in widget.winfo_children():
            self._bind_tooltip_tree(child, text)

    def _open_path(self, path: str) -> None:
        try:
            if os.name == "nt":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as error:
            messagebox.showerror("Rebirth", "Could not open:\n%s\n\n%s" % (path, error))

    def _open_workspace(self) -> None:
        self._open_path(self.workdir if self.device else self.assets)

    @property
    def workdir(self) -> str:
        if self.device is None:
            return self.assets
        return os.path.join(self.assets, self.device.codename)

    # ------------------------------------------------------------------ settings
    def _refuse_while_busy(self) -> bool:
        """Warn and return True when a step is running.

        A running step owns its widgets and the device. Every screen builder
        calls this first, so no route can tear the page down under it.
        """
        if not self.busy:
            return False
        messagebox.showinfo(
            "Rebirth",
            "A step is running. Wait for it to finish, then change screen.",
            parent=self.root,
        )
        return True

    def _sync_root_bg(self) -> None:
        """Paint the window background with the active theme colour."""
        try:
            self.root.configure(bg=BG)
        except tk.TclError:
            pass

    def _save_settings(self) -> bool:
        """Write settings to disk; on failure show a clear warning."""
        try:
            self.settings = settings_store.save(self.settings)
        except OSError as error:
            messagebox.showerror(
                "Settings not saved",
                "Could not save settings:\n\n%s\n\nYour last change was "
                "not kept, and the old value is still in use." % error,
                parent=self.root,
            )
            return False
        return True

    def _setting_toggle(self, parent, key: str, text: str, tip: str):
        var = tk.BooleanVar(master=self.root, value=bool(self.settings.get(key, False)))

        def changed():
            previous = bool(self.settings.get(key, False))
            wanted = bool(var.get())
            if wanted == previous:
                return
            self.settings[key] = wanted
            if not self._save_settings():
                # The write failed: put the tick back so the screen matches
                # the value that is still saved on disk.
                self.settings[key] = previous
                var.set(previous)
                return
            if key == "hover_tips":
                Tooltip.enabled = wanted
                if not wanted:
                    Tooltip.hide_popup()
            elif key == "auto_advance":
                self.auto_advance = wanted
                try:
                    self.auto_var.set(wanted)
                except tk.TclError:
                    pass

        check = ttk.Checkbutton(
            parent,
            text=text,
            variable=var,
            command=changed,
            style="Rebirth.TCheckbutton",
            cursor="hand2",
            takefocus=True,
        )
        check.pack(anchor="w", fill="x")
        Tooltip(check, tip)
        return check

    def _rebuild_ui(self) -> bool:
        """Redraw the window after a theme change, keeping saved progress.

        Returns True when the window was redrawn. A busy step refuses the
        redraw so active step widgets are never destroyed.
        """
        if self.busy:
            messagebox.showinfo(
                "Settings",
                "A step is running. Change the theme after it finishes.",
                parent=self.root,
            )
            return False
        self._pause_auto("")
        for job in ("_advance_job", "_auto_job", "_spin_job"):
            self._cancel_job(job)
        # Destroy the old hover popup before its widgets go, so no stale tip
        # stays on screen and no dead window handle is kept.
        Tooltip.reset()
        for child in list(self.root.winfo_children()):
            child.destroy()
        self.stage_widgets = []
        self.spinner = None
        self._spin_arc = None
        self.attention_box = None
        self.attention_title = None
        self.attention_note = None
        self.auto_check = None
        self.runall_btn = None
        self.log = None
        self.log_empty = True
        self.primary = None
        self.back_btn = None
        self.skip_btn = None
        self.jump_box = None
        self.jump_var = None
        self.status_label = None
        self.fetch_label = None
        self.scan_label = None
        self.firmware_label = None
        self.diagnostics_link = None
        self.recovery_link = None
        self.finddot_link = None
        self.step_chip = None
        self.complete_box = None
        self._chips = {}
        self._style()
        self._build_shell()
        self.show_settings()
        return True

    def _change_theme(self, name: str) -> None:
        """Save and apply a theme pick from the Settings page."""
        if name not in settings_store.THEMES or name == self.settings.get("theme"):
            return
        if self.busy:
            messagebox.showinfo(
                "Settings",
                "A step is running. Change the theme after it finishes.",
                parent=self.root,
            )
            return
        previous = str(self.settings.get("theme", "dark"))
        self.settings["theme"] = name
        if not self._save_settings():
            self.settings["theme"] = previous
            return
        apply_theme(name)
        self._sync_root_bg()
        if not self._rebuild_ui():
            # The redraw was refused: return to the saved theme so the
            # palette and the screen still agree.
            apply_theme(previous)
            self._sync_root_bg()
            self.settings["theme"] = previous
            self._save_settings()

    def _reset_settings(self) -> None:
        if not messagebox.askyesno(
            "Reset settings",
            "Return every setting to its default?\n\nThis does not touch the "
            "device journal or any files.",
            parent=self.root,
            default="no",
        ):
            return
        if self.busy:
            messagebox.showinfo(
                "Settings",
                "A step is running. Reset settings after it finishes.",
                parent=self.root,
            )
            return
        previous = dict(self.settings)
        previous_theme = str(previous.get("theme", "dark"))
        self.settings = dict(settings_store.DEFAULTS)
        if not self._save_settings():
            self.settings = previous
            return
        Tooltip.enabled = bool(self.settings.get("hover_tips", True))
        if not Tooltip.enabled:
            Tooltip.hide_popup()
        self.auto_advance = bool(self.settings.get("auto_advance", True))
        try:
            self.auto_var.set(self.auto_advance)
        except tk.TclError:
            pass
        target_theme = str(self.settings.get("theme", "dark"))
        if previous_theme != target_theme:
            apply_theme(target_theme)
            self._sync_root_bg()
            if not self._rebuild_ui():
                apply_theme(previous_theme)
                self._sync_root_bg()
                self.settings = previous
                self._save_settings()
        else:
            self.show_settings()

    def show_settings(self) -> None:
        if self.busy:
            messagebox.showinfo(
                "Settings",
                "A step is running. Wait for it to finish, then open Settings again.",
                parent=self.root,
            )
            return
        # Leaving a step page cancels its pending auto-advance. Stop automatic
        # mode too, so no job can fire later against widgets that are gone.
        if self.screen == "steps" and self.auto_run:
            self._pause_auto("")
        self.screen = "settings"
        self._set_stage(-1)
        body, left, right = self._page(
            "Settings",
            "Make Rebirth yours",
            "Changes save as you make them. Nothing here touches a connected device.",
        )

        self._subhead(body, "Appearance", "Pick a theme")
        theme_row = tk.Frame(body, bg=BG)
        theme_row.pack(fill="x", pady=(0, 8))
        current = str(self.settings.get("theme", "dark"))
        for key, label in settings_store.THEMES.items():
            kind = "primary" if key == current else "ghost"
            button = self._small_button(
                theme_row,
                label,
                lambda name=key: self._change_theme(name),
                kind=kind,
                tip="Switch to the %s theme now." % label.lower(),
            )
            button.pack(side="left", padx=(0, 8))
        tk.Label(
            body,
            text="The selected theme is saved for the next time you open Rebirth.",
            bg=BG,
            fg=MUTED,
            font=self.f_small,
        ).pack(anchor="w", pady=(0, 6))

        self._subhead(body, "Behaviour", "Tick the options you want")
        panel = self._panel(body)
        self._setting_toggle(
            panel,
            "auto_scan",
            "Scan for devices automatically",
            "Check USB every few seconds and keep the mode bar current.",
        )
        self._setting_toggle(
            panel,
            "auto_advance",
            "Move to the next step by itself",
            "Start the next step when the current one finishes. Manual steps still wait for you.",
        )
        self._setting_toggle(
            panel,
            "remember_target",
            "Reuse the last target for this device",
            "Preselect the target you chose last time for the same device.",
        )
        self._setting_toggle(
            panel,
            "reduce_motion",
            "Reduce motion",
            "Stop the spinner animation. The timer still updates while a step runs.",
        )
        self._setting_toggle(
            panel,
            "hover_tips",
            "Show hover tips",
            "Show the short hint when the pointer rests on a button or field.",
        )
        self._setting_toggle(
            panel,
            "confirm_close",
            "Ask before closing during a step",
            "Warn before closing the window while a step is still running.",
        )

        self._subhead(body, "Files and help", "Settings are stored as plain JSON")
        links = tk.Frame(body, bg=BG)
        links.pack(fill="x", pady=(0, 8))
        for text, command, tip in (
            (
                "Open settings folder",
                lambda: self._open_path(os.path.dirname(settings_store.settings_path())),
                "Open the folder that holds settings.json and the device journal.",
            ),
            (
                "Open workspace",
                self._open_workspace,
                "Open the folder with downloaded files and logs.",
            ),
            (
                "Recovery guide",
                self._show_recovery,
                "Read the last saved step and what to do next.",
            ),
            (
                "Reset settings",
                self._reset_settings,
                "Put every option on this page back to its default.",
            ),
        ):
            button = self._small_button(links, text, command, "subtle", tip=tip)
            button.pack(side="left", padx=(0, 8))

        tk.Label(
            left,
            text="Saved automatically. Rebirth stores no personal data in settings.",
            bg=BG,
            fg=MUTED,
            font=self.f_small,
        ).pack(side="left")
        self._button(
            right,
            "Back to Home",
            self.show_welcome,
            "primary",
            tip="Return to the device picker.",
        ).pack(side="right")
        self._update_rail()

    # ------------------------------------------------------------------ screen 1
    # ------------------------------------------------------------ welcome / wiki
    @staticmethod
    def _support_color(kind: str) -> str:
        return {"ok": OK, "warn": WARN, "bad": BAD}.get(kind, MUTED)

    def _device_photo(self, filename: str):
        """Load a bundled category image; missing files are not an error."""
        if not filename:
            return None
        try:
            path = asset_path(os.path.join("devices", filename))
            if os.path.exists(path):
                return tk.PhotoImage(file=path)
        except Exception:
            pass
        return None

    def show_welcome(self) -> None:
        if self._refuse_while_busy():
            return
        self.screen = "welcome"
        self._set_stage(0)
        body, left, right = self._page(
            "Step 1 of 4",
            "Which Amazon device is on your desk?",
            "Search the device wiki for any Amazon model before you plug it "
            "in. When a device is detected on USB, its name, specs, boot mode "
            "and available options appear at the top automatically.",
        )

        # Keep the search bar above the scroll area so it never scrolls away
        # while the device list is long. It uses the same margins as the
        # scrolling content inside the page.
        scroll = getattr(self, "_page_scroll", None)
        if scroll is not None:
            pinned = tk.Frame(scroll.frame.master, bg=BG)
            pinned.pack(fill="x", padx=(44, 38), pady=(4, 0), before=scroll.frame)
            search_parent = pinned
        else:
            search_parent = body

        # Search bar: matches name, model number (KFONWI), codename, year,
        # SoC, method text and notes. The list below filters as you type.
        search_row = tk.Frame(search_parent, bg=BG)
        search_row.pack(fill="x", pady=(8, 10))
        tk.Label(search_row, text="Search devices", bg=BG, fg=ACCENT, font=self.f_tag).pack(
            side="left", padx=(0, 10)
        )
        self.search_var = tk.StringVar(value=getattr(self, "search_text", ""))
        self._search_entry = tk.Entry(
            search_row,
            textvariable=self.search_var,
            bg=PANEL,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=self.f_body,
        )
        self._search_entry.pack(side="left", fill="x", expand=True, ipady=6)
        Tooltip(
            self._search_entry,
            "Type a device name, model number (for example KFONWI), codename, "
            "year or feature. Press Down or Enter to move to the first match, "
            "or Tab to the device list.",
        )
        # Keyboard route from the search box into the device list. Down and
        # Return both select the first visible row and give it focus, so the
        # arrow keys work at once and the detail panel follows the selection.
        self._search_entry.bind("<Down>", self._focus_first_wiki_row)
        self._search_entry.bind("<Return>", self._focus_first_wiki_row)
        self._search_entry.bind("<KP_Enter>", self._focus_first_wiki_row)
        self._small_button(
            search_row,
            "Clear",
            lambda: self.search_var.set(""),
            "ghost",
            tip="Clear the search so every device shows again.",
        ).pack(side="left", padx=(8, 0))
        self.finddot_link = self._small_button(
            search_row,
            "Find my Dot on Wi-Fi",
            self._find_dot,
            "ghost",
            tip=(
                "Search your Wi-Fi network for a postmarketOS Echo Dot. "
                "It looks for the Dot's settings page on port 8080 and "
                "shows the IP address and URL."
            ),
        )
        self.finddot_link.pack(side="left", padx=(8, 0))
        self.search_var.trace_add("write", lambda *args: self._apply_wiki_filter())

        # Live detected-device panel, rebuilt by _update_detection_ui().
        self._detected_frame = tk.Frame(body, bg=BG)
        self._detected_frame.pack(fill="x", pady=(2, 8))

        # Specification panel for the selected wiki entry. It sits above the
        # list so a detected or searched device is readable without scrolling.
        self._wiki_detail = tk.Frame(
            body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER
        )
        self._wiki_detail.pack(fill="x", pady=(0, 12))
        self._wiki_photo = None

        self._wiki_count = tk.Label(body, text="", bg=BG, fg=MUTED, font=self.f_small)
        self._wiki_count.pack(anchor="w", pady=(0, 6))
        self._wiki_list = tk.Frame(body, bg=BG)
        self._wiki_list.pack(fill="x")
        self._wiki_rows: Dict[str, tuple] = {}
        self._wiki_order: List[str] = []
        self._wiki_focused: Optional[str] = None
        self._chips = {}

        self._detection_note = tk.Label(
            body,
            text="",
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            justify="left",
            wraplength=660,
        )
        self._detection_note.pack(anchor="w", pady=(10, 0))

        tk.Label(
            body,
            text=(
                "Badges: METHOD AVAILABLE (Windows or software route), GUIDED "
                "(BootROM/WSL or device steps), LEGACY / LIMITED (old firmware only), "
                "NO PUBLIC METHOD (nothing published). The wiki lists "
                "unsupported models too so a search gives a clear answer."
            ),
            bg=BG,
            fg=SUBTLE,
            font=self.f_small,
            justify="left",
            wraplength=660,
        ).pack(anchor="w", pady=(8, 0))

        self.scan_label = tk.Label(left, text="", bg=BG, fg=MUTED, font=self.f_small)
        self.scan_label.pack(side="left")
        self._button(
            left,
            "Rescan USB",
            self._scan,
            "ghost",
            tip="Scan USB again and refresh the detected device cards.",
        ).pack(side="left", padx=(14, 0))
        self._button(
            left,
            "Recovery guide",
            self._show_recovery,
            "ghost",
            tip="Read what to do if a device is stuck or a step stops.",
        ).pack(side="left", padx=(8, 0))
        self.primary = self._button(
            right,
            "Continue",
            self._welcome_continue,
            "primary",
            tip="Open the target list for the selected device.",
        )
        self.primary.pack(side="right")
        queue_label = "Queue (%d)" % len(self.device_queue) if self.device_queue else "Queue several"
        self._button(
            right,
            queue_label,
            self.show_queue,
            "ghost",
            tip="Queue several devices and run them one after another.",
        ).pack(side="right", padx=(0, 8))

        initial = self.device.codename if self.device is not None else None
        self._select_device(initial)
        self._apply_wiki_filter()
        self._update_detection_ui()
        self._update_rail()
        # Start keyboard users in the search box. Tab reaches Clear and then the
        # device rows, each of which is focusable and works with the arrow keys.
        try:
            self._search_entry.focus_set()
        except tk.TclError:
            pass

    def _apply_wiki_filter(self) -> None:
        """Filter the device list with the search box and redraw the rows."""
        if self.screen != "welcome" or not hasattr(self, "_wiki_list"):
            return
        try:
            query = self.search_var.get()
        except tk.TclError:
            return
        self.search_text = query
        all_list = all_devices()
        ordered = wiki.search_devices(query, all_list, detected=self.detected)
        # Remember a row that holds keyboard focus before the list is rebuilt,
        # so a background USB scan that reorders rows does not drop the user's
        # place in the device picker.
        old_focus = None
        try:
            focused_widget = self.root.focus_get()
        except (tk.TclError, KeyError):
            focused_widget = None
        for old_code, (old_row, _old_bar) in getattr(self, "_wiki_rows", {}).items():
            if focused_widget is old_row:
                old_focus = old_code
                break
        try:
            self._wiki_count.configure(
                text="%d of %d devices%s"
                % (
                    len(ordered),
                    len(all_list),
                    " - detected first" if self.detected else "",
                )
            )
            for child in self._wiki_list.winfo_children():
                child.destroy()
        except tk.TclError:
            return
        self._wiki_rows = {}
        self._wiki_order = [device.codename for device in ordered]
        self._wiki_focused = None
        if not ordered:
            tk.Label(
                self._wiki_list,
                text="No device matches that search. Try a model number like KFONWI, a name like Fire HD 8, or a codename.",
                bg=BG,
                fg=MUTED,
                font=self.f_body,
                justify="left",
                wraplength=640,
            ).pack(anchor="w", pady=8)
            return
        for device in ordered:
            entry = wiki.entry_for(device)
            row = tk.Frame(
                self._wiki_list, bg=PANEL, highlightthickness=2, highlightbackground=CARD_LINE
            )
            row.pack(fill="x", pady=4)
            bar = tk.Frame(row, bg=CARD_LINE, width=6)
            bar.pack(side="left", fill="y")
            pad = tk.Frame(row, bg=PANEL)
            pad.pack(side="left", fill="x", expand=True, padx=14, pady=10)
            title_row = tk.Frame(pad, bg=PANEL)
            title_row.pack(fill="x")
            title = tk.Label(
                title_row, text=device.name, bg=PANEL, fg=TEXT, font=self.f_bold,
                anchor="w", justify="left", wraplength=340,
            )
            chip_text = entry["badge"]
            chip_color = self._support_color(entry["badge_kind"])
            if device.codename in self.detected:
                chip_text = "ON USB  ·  " + chip_text
                chip_color = OK
            chip = tk.Label(
                title_row,
                text=chip_text,
                bg=PANEL_2,
                fg=chip_color,
                font=self.f_small_bold,
                padx=8,
                pady=2,
            )
            # Pack the badge first so a long device name cannot clip it.
            chip.pack(side="right", anchor="n")
            title.pack(side="left", anchor="w")
            self._fit_wrap(title, title_row, reserve=170, floor=140)
            meta = tk.Label(
                pad,
                text="%s  ·  %s  ·  %d  ·  %s"
                % (device.model, device.codename, device.year, device.unlock_short),
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
                anchor="w",
                justify="left",
                wraplength=460,
            )
            meta.pack(fill="x", pady=(2, 0))
            self._fit_wrap(meta, pad, reserve=4)
            self._wiki_rows[device.codename] = (row, bar)
            # Keyboard and hover support for the device picker. The row frame
            # takes focus so Tab reaches it; Return or Space selects it; Up and
            # Down move between visible rows, so a filtered result list works
            # without a mouse. _highlight_wiki_row paints the focus ring.
            code = device.codename
            row.configure(takefocus=True)
            row.bind("<FocusIn>", lambda event, c=code: self._wiki_focus(c, True))
            row.bind("<FocusOut>", lambda event, c=code: self._wiki_focus(c, False))
            row.bind("<Return>", lambda event, c=code: self._focus_wiki_row(c))
            row.bind("<KP_Enter>", lambda event, c=code: self._focus_wiki_row(c))
            row.bind("<space>", lambda event, c=code: self._focus_wiki_row(c))
            row.bind("<Up>", lambda event, c=code: self._wiki_row_step(c, -1))
            row.bind("<Down>", lambda event, c=code: self._wiki_row_step(c, 1))
            row.bind("<Home>", lambda event: self._focus_wiki_edge(False))
            row.bind("<End>", lambda event: self._focus_wiki_edge(True))
            for widget in (row, bar, pad, title_row, title, meta, chip):
                self._bind_click(
                    widget,
                    lambda c=code, target=row: self._choose_wiki_row(c, target),
                )
            tip = "Select %s (%s) for this run." % (device.name, device.model)
            if code in self.detected:
                tip = "On USB. " + tip
            self._bind_tooltip_tree(
                row,
                tip
                + " Press Enter or Space to choose it, or use the Up and Down "
                "arrow keys to move through the list.",
            )
        if old_focus in self._wiki_rows:
            self._wiki_focused = old_focus
            try:
                self._wiki_rows[old_focus][0].focus_set()
            except tk.TclError:
                pass
        self._highlight_wiki_row()

    def _highlight_wiki_row(self) -> None:
        """Paint the selected row and the row that has keyboard focus.

        The selected row gets the orange outline in every theme. A row that
        holds keyboard focus gets a thicker outline, so a keyboard user can see
        where Enter or Space acts even before the row is selected.
        """
        selected = self.device.codename if self.device is not None else None
        focused = getattr(self, "_wiki_focused", None)
        for key, (row, bar) in getattr(self, "_wiki_rows", {}).items():
            try:
                active = key == selected
                ring = key == focused
                row.configure(
                    highlightbackground=ACCENT if (active or ring) else CARD_LINE,
                    highlightthickness=3 if ring else 2,
                )
                bar.configure(bg=ACCENT if (active or ring) else CARD_LINE)
            except tk.TclError:
                continue

    def _wiki_focus(self, codename: str, focused: bool) -> None:
        """Remember which device picker row holds keyboard focus."""
        if focused:
            self._wiki_focused = codename
        elif getattr(self, "_wiki_focused", None) == codename:
            self._wiki_focused = None
        self._highlight_wiki_row()

    def _choose_wiki_row(self, codename: str, row=None) -> None:
        """Select a device from the picker and give its row keyboard focus."""
        self._wiki_focused = codename
        self._select_device(codename)
        if row is not None:
            try:
                row.focus_set()
            except tk.TclError:
                pass

    def _scroll_widget_into_view(self, widget) -> None:
        """Scroll the page just enough to show a keyboard-focused row."""
        scroll = getattr(self, "_page_scroll", None)
        if scroll is None:
            return
        try:
            canvas = scroll.canvas
            body = scroll.body
            canvas.update_idletasks()
            total = max(1, body.winfo_height())
            top = widget.winfo_rooty() - body.winfo_rooty()
            bottom = top + widget.winfo_height()
            view_top = canvas.canvasy(0)
            view_height = canvas.winfo_height()
            view_bottom = view_top + view_height
            if top < view_top:
                canvas.yview_moveto(max(0.0, (top - 12) / total))
            elif bottom > view_bottom:
                canvas.yview_moveto(
                    max(0.0, (bottom - view_height + 12) / total)
                )
        except tk.TclError:
            pass

    def _focus_wiki_row(self, codename: str):
        """Select and focus one visible device row from the keyboard."""
        entry = getattr(self, "_wiki_rows", {}).get(codename)
        if entry is None:
            return "break"
        row, _bar = entry
        self._choose_wiki_row(codename, row)
        self._scroll_widget_into_view(row)
        return "break"

    def _wiki_row_step(self, codename: str, delta: int):
        """Move selection and keyboard focus to the previous or next row."""
        order = list(getattr(self, "_wiki_order", []) or [])
        if not order:
            return "break"
        try:
            index = order.index(codename)
        except ValueError:
            index = 0 if delta > 0 else len(order) - 1
        updated = max(0, min(len(order) - 1, index + delta))
        if delta < 0 and index == 0 and updated == 0:
            # Up from the first match returns to the search box, so the search
            # and the picker behave like one keyboard list.
            try:
                self._search_entry.focus_set()
            except tk.TclError:
                pass
            return "break"
        return self._focus_wiki_row(order[updated])

    def _focus_wiki_edge(self, last: bool = False):
        """Jump keyboard focus to the first or last visible device row."""
        order = list(getattr(self, "_wiki_order", []) or [])
        if not order:
            return "break"
        return self._focus_wiki_row(order[-1] if last else order[0])

    def _focus_first_wiki_row(self, _event=None):
        """Move from the search box to the first visible device row."""
        return self._focus_wiki_edge(False)

    def _select_device(self, codename: Optional[str]) -> None:
        previous = self.device.codename if self.device is not None else None
        self.device = None
        if codename:
            for device in all_devices():
                if device.codename == codename:
                    self.device = device
                    break
        if codename != previous:
            self.selected_serial = ""
            self._device_choice_missing = False
            self.device_choices = []
        self.option = None if self.device is not None else self.option
        self._highlight_wiki_row()
        self._update_wiki_detail()
        self._update_rail()
        if self.primary is not None:
            self._set_primary("Continue", self._welcome_continue, self.device is not None)

    def _update_wiki_detail(self) -> None:
        panel = getattr(self, "_wiki_detail", None)
        if panel is None:
            return
        try:
            for child in panel.winfo_children():
                child.destroy()
        except tk.TclError:
            return
        if self.device is None:
            tk.Label(
                panel,
                text="Search or pick a device to see its specifications, method and available options.",
                bg=PANEL,
                fg=MUTED,
                font=self.f_body,
                justify="left",
            ).pack(anchor="w", padx=16, pady=16)
            return
        entry = wiki.entry_for(self.device)
        wrap = tk.Frame(panel, bg=PANEL)
        wrap.pack(fill="x", padx=16, pady=14)
        photo = self._device_photo(entry["image"])
        if photo is not None:
            self._wiki_photo = photo
            tk.Label(wrap, image=photo, bg=PANEL).pack(side="left", anchor="n", padx=(0, 16))
        info = tk.Frame(wrap, bg=PANEL)
        info.pack(side="left", fill="x", expand=True)
        heading = tk.Frame(info, bg=PANEL)
        heading.pack(fill="x")
        # Pack the badge first so a long device name cannot clip it.
        tk.Label(
            heading, text=entry["badge"], bg=PANEL_2, fg=self._support_color(entry["badge_kind"]),
            font=self.f_tag, padx=8, pady=3,
        ).pack(side="right", anchor="n")
        name_label = tk.Label(
            heading, text=entry["name"], bg=PANEL, fg=TEXT, font=self.f_medium_bold,
            justify="left", anchor="w", wraplength=360,
        )
        name_label.pack(side="left", anchor="w")
        self._fit_wrap(name_label, heading, reserve=150, floor=140)
        meta_label = tk.Label(
            info,
            text=entry["meta"] + ("  ·  ON USB" if entry["codename"] in self.detected else ""),
            bg=PANEL, fg=MUTED, font=self.f_small, justify="left", anchor="w",
            wraplength=440,
        )
        meta_label.pack(fill="x", pady=(2, 8))
        self._fit_wrap(meta_label, info, reserve=4)
        for text, color in (
            ("Specs: " + entry["specs"], TEXT),
            ("Method: " + entry["method"], self._support_color(entry["badge_kind"])),
            ("Options: " + " ; ".join(entry["options"]), SOFT),
            (entry["detail"], TEXT),
            ("Firmware: " + entry["firmware"], MUTED),
        ):
            line = tk.Label(
                info, text=text, bg=PANEL, fg=color, font=self.f_small,
                justify="left", anchor="w", wraplength=440,
            )
            line.pack(fill="x", pady=(0, 4))
            self._fit_wrap(line, info, reserve=4)
        if entry["notes"]:
            note_label = tk.Label(
                info, text="Notes: " + entry["notes"], bg=PANEL, fg=MUTED,
                font=self.f_small, justify="left", anchor="w", wraplength=440,
            )
            note_label.pack(fill="x", pady=(0, 4))
            self._fit_wrap(note_label, info, reserve=4)
        if entry["source_url"]:
            link = tk.Label(
                info, text="Source: " + entry["source_name"], bg=PANEL, fg=LINK,
                font=self.f_small, cursor="hand2",
            )
            link.pack(anchor="w", pady=(2, 0))
            link.bind("<Button-1>", lambda event, url=entry["source_url"]: webbrowser.open(url))

    def _render_detected_panel(self) -> None:
        panel = getattr(self, "_detected_frame", None)
        if panel is None:
            return
        try:
            for child in panel.winfo_children():
                child.destroy()
        except tk.TclError:
            return
        self._detected_photos = []
        items = getattr(self, "detected_items", []) or []
        if self.scanning and not items:
            tk.Label(panel, text="Scanning USB...", bg=BG, fg=MUTED, font=self.f_small).pack(
                anchor="w"
            )
            return
        if not items:
            return
        tk.Label(panel, text="Detected on USB", bg=BG, fg=OK, font=self.f_tag).pack(
            anchor="w", pady=(0, 4)
        )
        for item in items[:4]:
            view = wiki.detected_for(item)
            card = tk.Frame(panel, bg=PANEL, highlightthickness=1, highlightbackground=OK)
            card.pack(fill="x", pady=(0, 8))
            inner = tk.Frame(card, bg=PANEL)
            inner.pack(fill="x", padx=14, pady=12)
            photo = self._device_photo(view["image"])
            if photo is not None:
                self._detected_photos.append(photo)
                tk.Label(inner, image=photo, bg=PANEL).pack(side="left", anchor="n", padx=(0, 14))
            text = tk.Frame(inner, bg=PANEL)
            text.pack(side="left", fill="x", expand=True)
            title_row = tk.Frame(text, bg=PANEL)
            title_row.pack(fill="x")
            tk.Label(title_row, text="ON USB", bg=OK_BG, fg=OK, font=self.f_tag, padx=8, pady=2).pack(
                side="right", anchor="n"
            )
            card_title = tk.Label(
                title_row, text=view["title"], bg=PANEL, fg=TEXT,
                font=self.f_medium_bold, justify="left", anchor="w", wraplength=360,
            )
            card_title.pack(side="left", anchor="w")
            self._fit_wrap(card_title, title_row, reserve=70, floor=120)
            if view["meta"]:
                tk.Label(text, text=view["meta"], bg=PANEL, fg=MUTED, font=self.f_small).pack(
                    anchor="w", pady=(2, 4)
                )
            tk.Label(
                text, text="Mode: " + view["mode"], bg=PANEL, fg=ACCENT, font=self.f_small_bold,
                justify="left", wraplength=560,
            ).pack(anchor="w", pady=(0, 4))
            if view["bits"]:
                tk.Label(
                    text, text="  ·  ".join(view["bits"]), bg=PANEL, fg=MUTED,
                    font=self.f_small, justify="left", wraplength=560,
                ).pack(anchor="w")
            if view["specs"]:
                tk.Label(
                    text, text="Specs: " + view["specs"], bg=PANEL, fg=TEXT,
                    font=self.f_small, justify="left", wraplength=560,
                ).pack(anchor="w", pady=(4, 2))
            if view["device"] is not None:
                tk.Label(
                    text, text="Method: " + view["badge"], bg=PANEL,
                    fg=self._support_color(view["badge_kind"]), font=self.f_small_bold,
                ).pack(anchor="w", pady=(2, 2))
                tk.Label(
                    text, text="Options available:", bg=PANEL, fg=MUTED, font=self.f_small_bold
                ).pack(anchor="w", pady=(4, 0))
                for option_id, option_name in view["options"]:
                    row = tk.Frame(text, bg=PANEL)
                    row.pack(fill="x", pady=1)
                    self._small_button(
                        row,
                        "Use",
                        lambda c=view["codename"], o=option_id: self._quick_start(c, o),
                        "ghost",
                        tip="Select this device and option, then continue.",
                    ).pack(side="right")
                    option_label = tk.Label(
                        row, text="• " + option_name, bg=PANEL, fg=TEXT,
                        font=self.f_small, justify="left", anchor="w", wraplength=360,
                    )
                    option_label.pack(side="left", fill="x", expand=True, anchor="w")
                    self._fit_wrap(option_label, row, reserve=60, floor=120)
                self._small_button(
                    text,
                    "Choose device",
                    lambda c=view["codename"]: self._select_device_and_continue(c),
                    "ghost",
                    tip="Show this device and all its options on the next screen.",
                ).pack(anchor="w", pady=(8, 0))
            elif view["hint"]:
                hint = view["hint"]
                if view.get("kind") in ("bootrom", "preloader", "fastboot"):
                    # BootROM, preloader and fastboot do not report the model.
                    # Every Amazon device is a candidate, so point at the full
                    # device list instead of offering one model's targets.
                    hint = (
                        "This USB mode does not report the device model. Pick your "
                        "Amazon device from the list below to continue. BootROM is "
                        "0e8d:0003; fastboot is 0bb4:0c01 or 18d1:d001."
                    )
                tk.Label(
                    text, text=hint, bg=PANEL, fg=MUTED, font=self.f_small,
                    justify="left", wraplength=560,
                ).pack(anchor="w", pady=(4, 0))

    def _select_device_and_continue(self, codename: str) -> None:
        self._select_device(codename)
        if self.device is not None:
            self.show_target()

    def _quick_start(self, codename: str, option_id: str) -> None:
        self._select_device(codename)
        if self.device is None:
            return
        option = self.device.option(option_id)
        if option is None:
            return
        self.option = option
        self.show_ready()

    def _ordered_devices(self) -> List[Device]:
        """Catalogue devices with the detected ones first, in catalogue order."""
        devices = all_devices()
        found = [device for device in devices if device.codename in self.detected]
        rest = [device for device in devices if device.codename not in self.detected]
        return found + rest

    def _welcome_continue(self) -> None:
        if self.device is None:
            return
        self.show_target()

    def _scroll_welcome_top(self) -> None:
        """Bring the detected device card back into view when USB changes."""
        scroll = getattr(self, "_page_scroll", None)
        if scroll is None:
            return
        try:
            scroll.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _refresh_scan_label(self) -> None:
        """Update only the small USB status line, without rebuilding the page."""
        if self.scan_label is not None and self.screen == "welcome":
            try:
                if self.scanning:
                    self.scan_label.configure(text="Scanning USB...", fg=MUTED)
                elif self.detected:
                    names = [
                        device.name
                        for device in self._ordered_devices()
                        if device.codename in self.detected
                    ]
                    # Keep the footer line short so it cannot push the
                    # buttons off a small window.
                    if len(names) == 1:
                        found_text = "Found: " + names[0]
                    else:
                        found_text = "Found %d devices" % len(names)
                    self.scan_label.configure(text=found_text, fg=OK)
                elif getattr(self, "detected_items", None):
                    self.scan_label.configure(
                        text="USB device found, but no supported Amazon model matches it.",
                        fg=WARN,
                    )
                else:
                    self.scan_label.configure(
                        text="No supported Amazon device detected. Plug one in and rescan.",
                        fg=MUTED,
                    )
            except tk.TclError:
                pass

    def _update_detection_ui(self) -> None:
        if self.screen == "welcome":
            if self.detected:
                preferred = self.device.codename if self.device is not None else None
                if preferred not in self.detected:
                    for device in self._ordered_devices():
                        if device.codename in self.detected:
                            self._select_device(device.codename)
                            break
            self._render_detected_panel()
            self._apply_wiki_filter()
        self._refresh_scan_label()
        if getattr(self, "_detection_note", None) is not None and self.screen == "welcome":
            try:
                if self.detected:
                    modes = []
                    for item in self.detected_items:
                        mode = item.get("mode") if isinstance(item, dict) else getattr(item, "mode", "")
                        if mode and mode not in modes:
                            modes.append(mode)
                    self._detection_note.configure(
                        text=(
                            "Detected mode: %s. The device is at the top of the list "
                            "and its available options are shown above."
                            % (", ".join(modes) or "unknown")
                        ),
                        fg=OK,
                    )
                elif self.detected_items:
                    self._detection_note.configure(
                        text=(
                            "USB device found, but it does not match an Amazon model. "
                            "Pick your device from the list below."
                        ),
                        fg=WARN,
                    )
                else:
                    # Keep this note generic: Rebirth detects every supported
                    # Amazon device, not only the last model that was selected.
                    self._detection_note.configure(
                        text=(
                            "Use a data cable and keep the device connected. A device "
                            "in fastboot, recovery, BootROM or MTP is identified by its "
                            "USB mode. A Kindle is picked by hand after it mounts as a drive."
                        ),
                        fg=MUTED,
                    )
            except tk.TclError:
                pass
        self._render_mode_bar()

    # ------------------------------------------------------------------ queue
    def show_queue(self) -> None:
        """Build or review the list of devices for one queue run."""
        if self._refuse_while_busy():
            return
        self.queue_mode = False
        self.screen = "queue"
        self._set_stage(0)
        body, left, right = self._page(
            "Queue",
            "Set up several devices in one run",
            "Build the list now, then move the cable when Rebirth asks. Each "
            "physical device keeps its own journal.",
        )

        if not self.device_queue:
            panel = self._panel(body)
            tk.Label(
                panel,
                text=(
                    "No devices queued yet. Add one or more model-and-target "
                    "plans. Rebirth runs them in order and pauses before every "
                    "cable swap."
                ),
                bg=PANEL,
                fg=MUTED,
                font=self.f_body,
                justify="left",
                wraplength=640,
            ).pack(anchor="w")
        else:
            self._subhead(body, "Plans", "run in this order")
            labels = {
                PENDING: ("READY", MUTED, PANEL_2),
                RUNNING: ("STOPPED", WARN, WARN_BG),
                PASSED: ("PASS", OK, OK_BG),
                FAILED: ("FAIL", BAD, BAD_BG),
                SKIPPED: ("SKIPPED", WARN, WARN_BG),
            }
            for index, entry in enumerate(self.device_queue, 1):
                panel = self._panel(body)
                row = tk.Frame(panel, bg=PANEL)
                row.pack(fill="x")
                status_text, status_fg, status_bg = labels.get(
                    entry.status, (entry.status.upper(), MUTED, PANEL_2)
                )
                self._chip(row, "  %s  " % status_text, status_fg, status_bg).pack(
                    side="left", anchor="n"
                )
                # Pack Remove first so a long name cannot push it off the row.
                remove = self._small_button(
                    row, "Remove", lambda item=index - 1: self._queue_remove(item)
                )
                remove.pack(side="right", anchor="n")
                column = tk.Frame(row, bg=PANEL)
                column.pack(side="left", fill="x", expand=True, padx=(10, 0))
                queue_name = tk.Label(
                    column,
                    text="%d. %s" % (index, entry.device.name),
                    bg=PANEL,
                    fg=TEXT,
                    font=self.f_bold,
                    wraplength=380,
                    justify="left",
                    anchor="w",
                )
                queue_name.pack(fill="x")
                self._fit_wrap(queue_name, column, reserve=4)
                queue_target = tk.Label(
                    column,
                    text=entry.option.name,
                    bg=PANEL,
                    fg=MUTED,
                    font=self.f_body,
                    wraplength=380,
                    justify="left",
                    anchor="w",
                )
                queue_target.pack(fill="x")
                self._fit_wrap(queue_target, column, reserve=4)
                if entry.serial:
                    queue_serial = tk.Label(
                        column,
                        text="serial %s" % entry.serial,
                        bg=PANEL,
                        fg=OK if entry.status == PASSED else MUTED,
                        font=self.f_small,
                        justify="left",
                        anchor="w",
                        wraplength=380,
                    )
                    queue_serial.pack(fill="x")
                    self._fit_wrap(queue_serial, column, reserve=4)
            note = tk.Label(
                body,
                text=(
                    "Starting the queue resets these PASS/FAIL marks. The "
                    "journals on disk stay as they are."
                ),
                bg=BG,
                fg=MUTED,
                font=self.f_small,
                justify="left",
            )
            note.pack(anchor="w", pady=(10, 0))
            self._fit_wrap(note, body)

        add = self._button(left, "Add a device", self._queue_add_dialog, "ghost")
        add.pack(side="left")
        back = self._button(left, "Back", self.show_welcome, "subtle")
        back.pack(side="left", padx=(8, 0))
        if self.device_queue:
            clear = self._button(left, "Clear queue", self._queue_clear, "subtle")
            clear.pack(side="left", padx=(8, 0))
        self.primary = self._button(
            right,
            "Start queue (%d)" % len(self.device_queue)
            if self.device_queue
            else "Add a device first",
            self._queue_start,
            "primary",
        )
        self.primary.pack(side="right")
        self._set_primary(
            self.primary.cget("text"), self._queue_start, bool(self.device_queue)
        )
        self._update_rail()

    def _queue_add_dialog(self) -> None:
        """Pick one model and target without disturbing the main wizard."""
        if self._refuse_while_busy():
            return
        window = tk.Toplevel(self.root)
        window.title("Rebirth - add a device")
        window.configure(bg=BG)
        self._place_dialog(window, 760, 590)
        window.transient(self.root)

        tk.Label(window, text="QUEUE", bg=BG, fg=ACCENT, font=self.f_tag).pack(
            anchor="w", padx=24, pady=(22, 2)
        )
        tk.Label(
            window,
            text="Add a device",
            bg=BG,
            fg=TEXT,
            font=self.f_h2,
        ).pack(anchor="w", padx=24)
        tk.Label(
            window,
            text=(
                "Pick the model, then the target. You can add the same model more "
                "than once; each cable swap gets a separate journal."
            ),
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            wraplength=700,
            justify="left",
        ).pack(anchor="w", padx=24, pady=(4, 12))

        footer = tk.Frame(window, bg=BG)
        footer.pack(side="bottom", fill="x", padx=24, pady=(8, 20))
        body = tk.Frame(window, bg=BG)
        body.pack(fill="both", expand=True, padx=24)
        body.grid_columnconfigure(0, weight=1, uniform="queue-list")
        body.grid_columnconfigure(1, weight=1, uniform="queue-list")
        body.grid_rowconfigure(1, weight=1)

        tk.Label(body, text="DEVICE", bg=BG, fg=MUTED, font=self.f_tag).grid(
            row=0, column=0, sticky="w", pady=(0, 6)
        )
        tk.Label(body, text="TARGET", bg=BG, fg=MUTED, font=self.f_tag).grid(
            row=0, column=1, sticky="w", padx=(16, 0), pady=(0, 6)
        )
        devices = all_devices()
        device_list = tk.Listbox(
            body,
            exportselection=False,
            selectmode="browse",
            takefocus=True,
            bg=PANEL,
            fg=TEXT,
            selectbackground=ACCENT,
            selectforeground=ACCENT_INK,
            highlightthickness=2,
            highlightbackground=CARD_LINE,
            highlightcolor=ACCENT,
            relief="flat",
            font=self.f_body,
            activestyle="none",
            height=9,
        )
        device_list.grid(row=1, column=0, sticky="nsew")
        Tooltip(
            device_list,
            "Pick the Amazon device to work on. Tab to this list, use the Up and "
            "Down arrow keys, then press Enter to add it. Scroll sideways to "
            "read a long name.",
        )
        option_list = tk.Listbox(
            body,
            exportselection=False,
            selectmode="browse",
            takefocus=True,
            bg=PANEL,
            fg=TEXT,
            selectbackground=ACCENT,
            selectforeground=ACCENT_INK,
            highlightthickness=2,
            highlightbackground=CARD_LINE,
            highlightcolor=ACCENT,
            relief="flat",
            font=self.f_body,
            activestyle="none",
            height=9,
        )
        option_list.grid(row=1, column=1, sticky="nsew", padx=(16, 0))
        Tooltip(
            option_list,
            "Pick what this device should end up as. Tab to this list, use the Up "
            "and Down arrow keys, then press Enter to add it. Scroll sideways to "
            "read a long name.",
        )
        for device in devices:
            device_list.insert("end", "%s  (%s)" % (device.name, device.codename))
        # Long names are wider than one column, so each list gets a horizontal
        # scrollbar. The full selected device and target also print below.
        device_scroll = ttk.Scrollbar(
            body, orient="horizontal", command=device_list.xview
        )
        device_scroll.grid(row=2, column=0, sticky="ew")
        device_list.configure(xscrollcommand=device_scroll.set)
        Tooltip(device_scroll, "Scroll the device list sideways to read a long name.")
        option_scroll = ttk.Scrollbar(
            body, orient="horizontal", command=option_list.xview
        )
        option_scroll.grid(row=2, column=1, sticky="ew", padx=(16, 0))
        option_list.configure(xscrollcommand=option_scroll.set)
        Tooltip(option_scroll, "Scroll the target list sideways to read a long name.")

        detail = tk.Label(
            body,
            text="",
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            justify="left",
            wraplength=700,
            anchor="w",
        )
        detail.grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))

        def selected_plan():
            device_choice = device_list.curselection()
            option_choice = option_list.curselection()
            if not device_choice or not option_choice:
                return None, None
            device = devices[device_choice[0]]
            option = device.options[option_choice[0]]
            return device, option

        def sync_detail(_event=None):
            """Print the full selected device and target under the lists."""
            device_choice = device_list.curselection()
            option_choice = option_list.curselection()
            if not device_choice:
                detail.configure(text="")
                return
            device = devices[device_choice[0]]
            lines = [
                "%s  \u00b7  %s  \u00b7  %s"
                % (device.name, device.transport, device.unlock_short)
            ]
            if option_choice:
                lines.append("Target: " + device.options[option_choice[0]].name)
            detail.configure(text="\n".join(lines))

        def sync_options(_event=None):
            choice = device_list.curselection()
            if not choice:
                return
            device = devices[choice[0]]
            option_list.delete(0, "end")
            for option in device.options:
                option_list.insert("end", option.name)
            if device.options:
                option_list.selection_set(0)
            option_list.xview_moveto(0)
            sync_detail()

        def add():
            device, option = selected_plan()
            if device is None or option is None:
                messagebox.showwarning(
                    "Rebirth", "Pick a device and a target first.", parent=window
                )
                return
            self.device_queue.add(device, option)
            close()
            self.show_queue()

        def close():
            try:
                window.grab_release()
            except tk.TclError:
                pass
            window.destroy()

        device_list.bind("<<ListboxSelect>>", sync_options)
        option_list.bind("<<ListboxSelect>>", sync_detail)
        device_list.selection_set(0)
        sync_options()

        def on_list_activate(_event=None):
            """Enter in either list adds the current device and target."""
            add()
            return "break"

        for listbox in (device_list, option_list):
            listbox.bind("<Return>", on_list_activate)
            listbox.bind("<KP_Enter>", on_list_activate)

        add_button = self._button(
            footer,
            "Add to queue",
            add,
            "primary",
            tip="Queue this device and target, then pick the next one.",
        )
        add_button.pack(side="right")
        cancel = self._button(
            footer, "Cancel", close, "ghost", tip="Close without adding a device."
        )
        cancel.pack(side="right", padx=(0, 8))
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda event: close())
        try:
            window.grab_set()
        except tk.TclError:
            pass
        # Put keyboard focus on the device list once the dialog is mapped, so
        # arrow keys and Enter work at once. macOS can ignore a focus request
        # made before the transient window is visible, so defer it one idle turn.
        try:
            window.after_idle(device_list.focus_set)
        except tk.TclError:
            pass

    def _queue_remove(self, index: int) -> None:
        if self._refuse_while_busy():
            return
        if 0 <= index < len(self.device_queue):
            del self.device_queue.entries[index]
        self.show_queue()

    def _queue_clear(self) -> None:
        if self._refuse_while_busy():
            return
        if not self.device_queue:
            return
        if not messagebox.askyesno(
            "Clear the queue",
            "Remove every queued device? Nothing on any device is changed.",
            default="no",
            parent=self.root,
        ):
            return
        self.device_queue.clear()
        self.show_queue()

    def _queue_start(self) -> None:
        if not self.device_queue:
            return
        try:
            ui.close_log()
        except Exception:
            pass
        for entry in self.device_queue:
            entry.status = PENDING
            entry.serial = ""
            entry.message = ""
        self.queue_mode = True
        self.queue_index = 0
        self.queue_serial = ""
        self.queue_transition = False
        self.session = None
        self.finished_recorded = False
        self.files = {}
        self.build_text = ""
        self.index = 0
        self.auto_run = False
        self._queue_show_connect()

    def _queue_show_connect(self) -> None:
        """The cable-swap pause for the current queue slot."""
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            self.show_queue_summary()
            return
        entry = self.device_queue.entries[self.queue_index]
        self.device = entry.device
        self.option = entry.option
        self.session = None
        self.queue_serial = ""
        self.finished_recorded = False
        self.files = {}
        self.build_text = ""
        self.slots = []
        self.index = 0
        self.screen = "queue_connect"
        self._set_stage(1)
        previous = self.device_queue.entries[self.queue_index - 1] if self.queue_index else None
        if previous is None:
            title = "Connect %s" % entry.device.name
            subtitle = (
                "Unplug every other supported device, then connect this one. "
                "Rebirth reads its USB serial before anything is changed."
            )
        else:
            title = "Swap to %s" % entry.device.name
            previous_serial = previous.serial or "no saved journal"
            subtitle = (
                "Unplug the previous device (%s, %s), then connect this one. "
                "Its journal is separate from every other queue slot."
                % (previous.device.name, previous_serial)
            )
        body, left, right = self._page(
            "Queue device %d of %d" % (self.queue_index + 1, len(self.device_queue)),
            title,
            subtitle,
        )
        panel = self._panel(body)
        for label, value in (
            ("Device", entry.device.name),
            ("Codename", entry.device.codename),
            ("Target", entry.option.name),
            ("Way in", entry.device.transport),
        ):
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill="x", pady=3)
            tk.Label(
                row,
                text=label.upper(),
                bg=PANEL,
                fg=SUBTLE,
                font=self.f_tag,
                width=9,
                anchor="w",
            ).pack(side="left")
            value_label = tk.Label(
                row,
                text=value,
                bg=PANEL,
                fg=TEXT,
                font=self.f_body,
                wraplength=420,
                justify="left",
                anchor="w",
            )
            value_label.pack(side="left", fill="x", expand=True)
            self._fit_wrap(value_label, row, reserve=84)
        note = tk.Label(
            body,
            text=(
                "Wait until the device is visible to this computer, then press "
                "the button. If the model exposes no trusted serial, Rebirth "
                "will ask before continuing with a run-only journal."
            ),
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            wraplength=660,
            justify="left",
        )
        note.pack(anchor="w", pady=(10, 0))
        self._fit_wrap(note, body)

        back = self._button(left, "Back to queue", self.show_queue, "ghost")
        back.pack(side="left")
        skip = self._button(left, "Skip this device", self._queue_skip_connect, "subtle")
        skip.pack(side="left", padx=(8, 0))
        self.primary = self._button(
            right, "Device is connected", self._queue_check_connection, "primary"
        )
        self.primary.pack(side="right")
        self._update_rail()

    def _queue_check_connection(self) -> None:
        """Validate the newly connected device before showing its ready screen."""
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            return
        entry = self.device_queue.entries[self.queue_index]
        if entry.device.codename == "kindle":
            if not messagebox.askyesno(
                "No saved journal for this Kindle",
                "A Kindle mounts as a USB drive. Rebirth cannot read a trusted "
                "serial for it, so queue slot %d will keep its journal for this "
                "run only. Continue?" % (self.queue_index + 1),
                default="no",
                parent=self.root,
            ):
                return
            self.queue_serial = ""
            entry.serial = ""
            self.device_queue.mark(self.queue_index, RUNNING, "", serial="")
            self.show_ready()
            return
        try:
            serials = detect.tool_serials(entry.device.codename)
        except Exception as error:  # noqa: BLE001 - shown to the user
            messagebox.showerror(
                "Rebirth", "Could not read the USB serial:\n\n%s" % error, parent=self.root
            )
            return
        if len(serials) > 1:
            messagebox.showwarning(
                "More than one matching device",
                "Rebirth sees these serials:\n\n%s\n\nUnplug all but the device "
                "for queue slot %d." % ("\n".join(serials), self.queue_index + 1),
                parent=self.root,
            )
            return
        serial = serials[0].strip() if serials else ""
        if serial:
            if not clean_serial(serial):
                if not messagebox.askyesno(
                    "No saved journal for this device",
                    "The serial reported (%s) is a generic bootloader value. Queue "
                    "slot %d will keep its journal for this run only. Continue?"
                    % (serial, self.queue_index + 1),
                    default="no",
                    parent=self.root,
                ):
                    return
                self.queue_serial = serial_token(serial)
                entry.serial = serial
                self.device_queue.mark(self.queue_index, RUNNING, "", serial=serial)
                self.show_ready()
                return
            owner = self.device_queue.serial_owner(serial, exclude=self.queue_index)
            if owner is not None:
                messagebox.showwarning(
                    "That device is already in the queue",
                    "%s is already used by queue slot %d.\n\nConnect a different "
                    "physical device for this slot; a journal cannot belong to two "
                    "devices." % (serial, owner + 1),
                    parent=self.root,
                )
                return
            self.queue_serial = serial
            entry.serial = serial
            self.device_queue.mark(self.queue_index, RUNNING, "", serial=serial)
            self.show_ready()
            return

        try:
            found = detect.detect()
        except Exception:
            found = []
        matching = [
            item
            for item in found
            if item.device is not None
            and item.device.codename == entry.device.codename
        ]
        if not matching:
            messagebox.showwarning(
                "Device not found",
                "Rebirth does not see %s yet.\n\nCheck the data cable, power and "
                "USB debugging, then try again." % entry.device.name,
                parent=self.root,
            )
            return
        if len(matching) > 1:
            messagebox.showwarning(
                "More than one matching device",
                "Rebirth sees more than one %s but cannot read their serials. "
                "Unplug all but the device for queue slot %d."
                % (entry.device.name, self.queue_index + 1),
                parent=self.root,
            )
            return
        if not messagebox.askyesno(
            "No saved journal for this device",
            "%s is visible, but it exposes no trusted USB serial.\n\nIts progress "
            "will be kept for this run only and cannot be resumed later. Continue "
            "with queue slot %d?" % (entry.device.name, self.queue_index + 1),
            default="no",
            parent=self.root,
        ):
            return
        self.queue_serial = ""
        entry.serial = ""
        self.device_queue.mark(self.queue_index, RUNNING, "", serial="")
        self.show_ready()

    def _queue_advance(self) -> None:
        """Move to the next slot, or to the final summary."""
        if self._refuse_while_busy():
            return
        self.session = None
        self.queue_serial = ""
        try:
            ui.close_log()
        except Exception:
            pass
        self.queue_index += 1
        if self.queue_index >= len(self.device_queue):
            self.queue_mode = False
            self.show_queue_summary()
            return
        self._queue_show_connect()

    def _queue_record_current(self, passed: bool, message: str = "") -> None:
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            return
        if self.session is not None and not self.finished_recorded:
            try:
                self.session.record("done" if passed else "stopped")
            except Stop as error:
                self._log_line("[!] " + error.message, "warn")
            self.finished_recorded = True
        status = PASSED if passed else FAILED
        self.device_queue.mark(
            self.queue_index,
            status,
            message,
            serial=self.queue_serial,
        )

    def _queue_mark_failed(self, message: str) -> None:
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            return
        entry = self.device_queue.entries[self.queue_index]
        if entry.status != PASSED:
            entry.status = FAILED
            entry.message = message
            if self.queue_serial:
                entry.serial = self.queue_serial

    def _queue_skip_connect(self) -> None:
        if self._refuse_while_busy():
            return
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            return
        self.device_queue.mark(
            self.queue_index,
            SKIPPED,
            "No device was connected for this slot.",
            serial=self.queue_serial,
        )
        self._queue_advance()

    def _queue_skip_failed(self) -> None:
        if self._refuse_while_busy():
            return
        if not self.queue_mode or self.queue_index >= len(self.device_queue):
            return
        entry = self.device_queue.entries[self.queue_index]
        entry.status = FAILED
        entry.message = entry.message or "Stopped after an error."
        if self.session is not None and not self.finished_recorded:
            try:
                self.session.record("stopped")
            except Stop as error:
                self._log_line("[!] " + error.message, "warn")
            self.finished_recorded = True
        self._queue_advance()

    def show_queue_summary(self) -> None:
        """The pass/fail result of the whole queue."""
        if self._refuse_while_busy():
            return
        self.queue_mode = False
        try:
            ui.close_log()
        except Exception:
            pass
        self.screen = "queue_summary"
        self._set_stage(4)
        passed = self.device_queue.passed
        total = len(self.device_queue)
        if total and passed == total:
            title = "Queue complete."
            subtitle = "All %d devices passed. Their journals are separate." % total
        else:
            title = "Queue finished with failures."
            subtitle = (
                "%d of %d devices passed. A failed device keeps the work it "
                "finished, and a serial-backed journal stays on disk so it can "
                "be fixed and run again on its own." % (passed, total)
            )
        body, left, right = self._page("Queue summary", title, subtitle)

        # One card per queued device. A five-column table was wider than the
        # page on a small window and clipped the last columns.
        result_color = {
            PASSED: OK,
            FAILED: BAD,
            SKIPPED: WARN,
            RUNNING: WARN,
            PENDING: MUTED,
        }
        result_bg = {
            PASSED: OK_BG,
            FAILED: BAD_BG,
            SKIPPED: WARN_BG,
            RUNNING: WARN_BG,
            PENDING: PANEL_2,
        }
        for row_index, row in enumerate(self.device_queue.summary_rows(), 1):
            status = self.device_queue.entries[row_index - 1].status
            panel = self._panel(body)
            line = tk.Frame(panel, bg=PANEL)
            line.pack(fill="x")
            self._chip(
                line,
                "  %s  " % row[4],
                result_color.get(status, MUTED),
                result_bg.get(status, PANEL_2),
            ).pack(side="left", anchor="n")
            column = tk.Frame(line, bg=PANEL)
            column.pack(side="left", fill="x", expand=True, padx=(10, 0))
            for text, fg, font in (
                ("%s. %s" % (row[0], row[1]), TEXT, self.f_bold),
                ("Target: " + row[2], MUTED, self.f_small),
                ("Journal: " + row[3], MUTED, self.f_small),
            ):
                summary_label = tk.Label(
                    column,
                    text=text,
                    bg=PANEL,
                    fg=fg,
                    font=font,
                    anchor="w",
                    justify="left",
                    wraplength=380,
                )
                summary_label.pack(fill="x")
                self._fit_wrap(summary_label, column, reserve=4)
        counts = self.device_queue.counts()
        note = tk.Label(
            body,
            text=(
                "%d passed, %d failed, %d skipped. Serial-keyed journals are kept "
                "on disk; a run-only slot has no saved journal. Reconnect one "
                "device and run its plan again to continue it."
                % (counts[PASSED], counts[FAILED], counts[SKIPPED])
            ),
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            wraplength=660,
            justify="left",
        )
        note.pack(anchor="w", pady=(10, 0))
        self._fit_wrap(note, body)

        queue = self._button(left, "Queue", self.show_queue, "ghost")
        queue.pack(side="left")
        folder = self._button(left, "Open folder", self._open_workspace, "subtle")
        folder.pack(side="left", padx=(8, 0))
        diagnostics_button = self._button(
            left, "Save diagnostics", self._save_diagnostics, "subtle"
        )
        diagnostics_button.pack(side="left", padx=(8, 0))
        again = self._button(right, "Start over", self._queue_start_over, "primary")
        again.pack(side="right")
        self._update_rail()

    def _queue_start_over(self) -> None:
        if self._refuse_while_busy():
            return
        self._start_over()

    # ------------------------------------------------------------------ screen 2
    def show_target(self) -> None:
        if self._refuse_while_busy():
            return
        if self.device is None:
            self.show_welcome()
            return
        self.screen = "target"
        self._set_stage(1)
        body, left, right = self._page(
            "Step 2 of 4",
            "What should it run?",
            self.device.firmware_note,
        )

        if self.option is None:
            last = self._journal().last_option() if self.settings.get("remember_target", True) else ""
            self.option = self.device.options[0]
            if last:
                for option in self.device.options:
                    if option.id == last:
                        self.option = option

        self._option_cards = {}
        self._option_chips = {}
        self._option_buttons = {}
        for option in self.device.options:
            outer = tk.Frame(
                body, bg=PANEL, highlightthickness=2, highlightbackground=CARD_LINE
            )
            outer.pack(fill="x", pady=(0, 14))
            inner = tk.Frame(outer, bg=PANEL)
            inner.pack(fill="both", expand=True)
            bar = tk.Frame(inner, bg=CARD_LINE, width=6)
            bar.pack(side="left", fill="y")
            pad = tk.Frame(inner, bg=PANEL)
            pad.pack(side="left", fill="both", expand=True, padx=22, pady=18)

            heading = tk.Frame(pad, bg=PANEL)
            heading.pack(fill="x")
            if option.id == self.option.id:
                chip = self._chip(heading, "  SELECTED  ", ACCENT, ACCENT_BG)
            else:
                chip = self._chip(heading, "  " + option.id.upper() + "  ", MUTED, PANEL_2)
            # Pack the badge first so a long option name cannot clip it.
            chip.pack(side="right", anchor="n")
            self._option_chips[option.id] = chip
            option_name = tk.Label(
                heading,
                text=option.name,
                bg=PANEL,
                fg=TEXT,
                font=self.f_medium_bold,
                wraplength=420,
                justify="left",
                anchor="w",
            )
            option_name.pack(side="left", anchor="w")
            self._fit_wrap(option_name, heading, reserve=130, floor=140)

            tagline = tk.Label(
                pad,
                text=option.tagline,
                bg=PANEL,
                fg=MUTED,
                font=self.f_body,
                wraplength=640,
                justify="left",
            )
            tagline.pack(anchor="w", pady=(4, 6))
            self._fit_wrap(tagline, pad)
            detail = tk.Label(
                pad,
                text=option.detail,
                bg=PANEL,
                fg=SOFT,
                font=self.f_body,
                wraplength=640,
                justify="left",
            )
            detail.pack(anchor="w")
            self._fit_wrap(detail, pad)
            if option.risk:
                risk = tk.Frame(pad, bg=PANEL)
                risk.pack(fill="x", pady=(8, 0))
                tk.Label(
                    risk, text="RISK", bg=PANEL, fg=WARN, font=self.f_tag, width=6, anchor="w"
                ).pack(side="left", anchor="n")
                risk_note = tk.Label(
                    risk,
                    text=option.risk,
                    bg=PANEL,
                    fg=WARN_TEXT,
                    font=self.f_small,
                    wraplength=560,
                    justify="left",
                )
                risk_note.pack(side="left", anchor="w")
                self._fit_wrap(risk_note, pad, reserve=56)
            if option.needs:
                needs = tk.Label(
                    pad,
                    text="Needs: " + ", ".join(option.needs),
                    bg=PANEL,
                    fg=MUTED,
                    font=self.f_mono,
                    wraplength=640,
                    justify="left",
                )
                needs.pack(anchor="w", pady=(8, 0))
                self._fit_wrap(needs, pad)

            select_button = self._button(
                pad,
                "Select this target",
                lambda opt=option: self._select_option(opt),
                "ghost",
                tip="Choose this target. The orange outline marks the selected card.",
            )
            select_button.pack(anchor="w", pady=(14, 0))
            self._option_buttons[option.id] = select_button
            self._option_cards[option.id] = (outer, bar)
            self._bind_click(outer, lambda opt=option: self._select_option(opt))

        self._select_option(self.option)

        back = self._button(
            left,
            "Back",
            self.show_welcome,
            "ghost",
            tip="Return to the device picker and choose another model.",
        )
        back.pack(side="left")
        self.primary = self._button(right, "Continue", self.show_ready, "primary")
        self.primary.pack(side="right")
        self._update_rail()

    def _select_option(self, option: FirmwareOption) -> None:
        self.option = option
        for key, (card, bar) in getattr(self, "_option_cards", {}).items():
            selected = key == option.id
            card.configure(highlightbackground=ACCENT if selected else CARD_LINE)
            bar.configure(bg=ACCENT if selected else CARD_LINE)
        for key, chip in getattr(self, "_option_chips", {}).items():
            if key == option.id:
                chip.configure(text="  SELECTED  ", bg=ACCENT_BG, fg=ACCENT)
            else:
                chip.configure(text="  " + key.upper() + "  ", bg=PANEL_2, fg=MUTED)
        for key, button in getattr(self, "_option_buttons", {}).items():
            selected = key == option.id
            button.configure(
                text="\u2713 Selected target" if selected else "Select this target",
                state="disabled" if selected else "normal",
                cursor="arrow" if selected else "hand2",
            )
        self._update_rail()

    # ------------------------------------------------------------------ screen 3
    def _raw_serials(self) -> List[str]:
        if self.device is None:
            return []
        values: List[str] = []
        seen = set()
        for raw in self.serials.get(self.device.codename, []):
            text = str(raw).strip()
            if not text or text.upper() in seen:
                continue
            seen.add(text.upper())
            values.append(text)
        return values

    def _matching_serials(self) -> List[str]:
        serial = clean_serial(self._selected_serial())
        return [serial] if serial else []

    def _connection_choices(self) -> List[dict]:
        """Every connected adb/fastboot target for this model, including Wi-Fi ADB."""
        if self.device is None:
            return []
        codename = self.device.codename
        choices: List[dict] = []
        seen = set()
        for item in getattr(self, "detected_items", []) or []:
            if not isinstance(item, dict) or item.get("codename") != codename:
                continue
            kind = item.get("kind", "")
            if kind not in ("adb", "fastboot"):
                continue
            if item.get("wireless") or detect.is_wireless_serial(str(item.get("serial") or "")):
                continue
            serial = serial_token(item.get("serial"))
            if not serial:
                continue
            key = serial.lower()
            if key in seen:
                continue
            seen.add(key)
            choices.append(
                {
                    "serial": serial,
                    "key": key,
                    "kind": kind,
                    "state": item.get("state") or "",
                    "mode": item.get("mode") or kind,
                    "wireless": False,
                    "trusted": bool(clean_serial(serial)),
                }
            )
        choices.sort(
            key=lambda choice: (
                0 if choice["kind"] == "adb" else 1,
                choice["key"],
            )
        )
        return choices

    @staticmethod
    def _choice_label(choice: dict) -> str:
        if choice["kind"] == "fastboot":
            transport = "USB fastboot"
        else:
            transport = "USB"
        serial = choice["serial"]
        if not choice["trusted"]:
            serial += " (generic serial)"
        return "%s  |  %s  |  %s" % (transport, serial, choice["mode"])

    def _sync_device_choice(self) -> List[dict]:
        """Refresh the picker state. Never silently switch to a different device."""
        choices = self._connection_choices()
        self.device_choices = choices
        match = None
        if self.selected_serial:
            match = next(
                (
                    choice
                    for choice in choices
                    if serials_match(choice["serial"], self.selected_serial)
                ),
                None,
            )
        if self.selected_serial and match is None:
            self.selected_serial = ""
            self._device_choice_missing = True
        elif match is not None:
            self.selected_serial = match["serial"]
            self._device_choice_missing = False
        elif not self._device_choice_missing and len(choices) == 1:
            self.selected_serial = choices[0]["serial"]
        return choices

    def _selected_connection(self) -> Optional[dict]:
        if not self.selected_serial:
            return None
        return next(
            (
                choice
                for choice in self.device_choices
                if serials_match(choice["serial"], self.selected_serial)
            ),
            None,
        )

    def _selected_serial(self) -> str:
        self._sync_device_choice()
        return self.selected_serial if self._selected_connection() is not None else ""

    def _update_device_choice_ui(self) -> None:
        choices = self._sync_device_choice()
        box = getattr(self, "device_choice_box", None)
        var = getattr(self, "device_choice_var", None)
        note = getattr(self, "device_choice_note", None)
        labels = [self._choice_label(choice) for choice in choices]
        selected = self._selected_connection()
        if box is not None and var is not None:
            try:
                box.configure(values=labels, state="readonly")
                var.set(self._choice_label(selected) if selected is not None else "")
            except tk.TclError:
                pass
        if note is not None:
            try:
                if selected is not None and not selected["trusted"]:
                    text = (
                        "Selected. This serial is generic, so progress is kept for "
                        "this run only. Commands still target it."
                    )
                    color = WARN
                elif selected is not None:
                    text = "Selected. Every command is pinned to this device."
                    color = OK
                elif self._device_choice_missing:
                    text = (
                        "The device you picked is no longer connected. Reconnect it "
                        "or pick another device."
                    )
                    color = BAD
                elif len(choices) > 1:
                    text = (
                        "%d matching devices are connected. Pick the exact one "
                        "before starting." % len(choices)
                    )
                    color = WARN
                elif getattr(self, "scanning", False):
                    text = "Scanning USB..."
                    color = MUTED
                else:
                    text = "No matching USB device detected yet."
                    color = MUTED
                note.configure(text=text, fg=color)
            except tk.TclError:
                pass

    def _on_device_choice(self, _event=None) -> None:
        var = getattr(self, "device_choice_var", None)
        if var is None:
            return
        try:
            label = var.get()
        except tk.TclError:
            return
        choice = next(
            (item for item in self.device_choices if self._choice_label(item) == label),
            None,
        )
        if choice is None:
            return
        self.selected_serial = choice["serial"]
        self._device_choice_missing = False
        self._update_device_choice_ui()
        self._update_identity()
        self._refresh_begin()

    def _journal(self):
        if self.device is None:
            raise RuntimeError("no device selected")
        serial = self.queue_serial if self.queue_mode else self._selected_serial()
        return self.state.journal(self.device.codename, clean_serial(serial))

    def _update_identity(self) -> None:
        label = getattr(self, "identity_label", None)
        if label is None:
            return
        if self.queue_mode and self.queue_serial and clean_serial(self.queue_serial):
            text = (
                "Queue slot %d uses serial %s. Progress is saved for this "
                "physical device only."
                % (self.queue_index + 1, clean_serial(self.queue_serial))
            )
            color = OK
        elif self.queue_mode and self.queue_serial:
            text = (
                "Queue slot %d reports serial %s, but it is not a trusted USB "
                "serial. Its progress is kept for this run only."
                % (self.queue_index + 1, self.queue_serial)
            )
            color = WARN
        elif self.queue_mode:
            text = (
                "Queue slot %d has no trusted USB serial. Its progress is kept "
                "for this run only and cannot resume later."
                % (self.queue_index + 1)
            )
            color = WARN
        else:
            choices = self._sync_device_choice()
            selected = self._selected_connection()
            if selected is not None and not selected["trusted"]:
                text = (
                    "Selected serial %s (%s). Every command uses -s to target it, "
                    "but this generic value cannot key a saved journal; progress "
                    "is kept for this run only."
                    % (selected["serial"], selected["mode"])
                )
                color = WARN
            elif selected is not None:
                text = (
                    "Selected serial %s over USB. Every command uses -s to target "
                    "this device only. Progress is saved for it."
                    % selected["serial"]
                )
                color = OK
            elif self._device_choice_missing:
                text = (
                    "The selected device is no longer connected. Reconnect that "
                    "exact device, or pick another one in the Connected device list "
                    "before starting."
                )
                color = BAD
            elif len(choices) > 1:
                text = (
                    "%d matching devices are connected (%s). Pick the exact one in "
                    "the Connected device list. Rebirth will not guess which device "
                    "receives the commands."
                    % (len(choices), ", ".join(item["serial"] for item in choices))
                )
                color = BAD
            else:
                raw = self._raw_serials()
                if raw:
                    text = (
                        "The connected device reports a serial that cannot be used "
                        "as a command target (%s). Reconnect it or pick another "
                        "device." % ", ".join(raw)
                    )
                    color = WARN
                else:
                    text = (
                        "No matching USB device is connected yet. For a device "
                        "in BootROM or preloader, continue when its step asks; "
                        "otherwise connect it in Fire OS, TWRP or fastboot."
                    )
                    color = WARN
        try:
            if not label.winfo_exists():
                return
            label.configure(text=text, fg=color)
        except tk.TclError:
            pass

    def show_ready(self) -> None:
        if self._refuse_while_busy():
            return
        if self.device is None:
            self.show_welcome()
            return
        if self.option is None:
            self.show_target()
            return
        self.screen = "ready"
        self._set_stage(2)
        self.slots = file_slots(self.device, self.option)
        kicker = (
            "Queue device %d of %d" % (self.queue_index + 1, len(self.device_queue))
            if self.queue_mode
            else "Step 3 of 4"
        )
        body, left, right = self._page(
            kicker,
            "Ready check",
            "Rebirth checks the PC, the firmware and the files before it touches the device.",
        )

        self._subhead(body, "This device", "pick the exact device; progress is tied to its serial")
        panel = self._panel(body)
        self.device_choice_box = None
        self.device_choice_var = None
        self.device_choice_note = None
        if not self.queue_mode:
            tk.Label(
                panel,
                text="Connected device",
                bg=PANEL,
                fg=MUTED,
                font=self.f_tag,
            ).pack(anchor="w", pady=(0, 4))
            self.device_choice_var = tk.StringVar(master=self.root, value="")
            self.device_choice_box = ttk.Combobox(
                panel,
                textvariable=self.device_choice_var,
                state="readonly",
                width=64,
                style="Rebirth.TCombobox",
                takefocus=True,
            )
            self.device_choice_box.pack(fill="x", pady=(0, 5))
            self.device_choice_box.bind("<<ComboboxSelected>>", self._on_device_choice)
            # On macOS a read-only ttk combobox can change its value with the
            # arrow keys without firing <<ComboboxSelected>> until focus leaves.
            # Return and KP_Enter also commit the current choice explicitly, so
            # keyboard selection updates the note, identity line and Start button.
            self.device_choice_box.bind("<Return>", self._on_device_choice)
            self.device_choice_box.bind("<KP_Enter>", self._on_device_choice)
            Tooltip(
                self.device_choice_box,
                "Pick the exact USB-connected device for this run. Tab to this "
                "list, use the arrow keys to choose, then press Enter. Wireless "
                "devices are not listed. Every command is pinned to the selected "
                "device with -s.",
            )
            self.device_choice_note = tk.Label(
                panel,
                text="",
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
                justify="left",
                wraplength=640,
            )
            self.device_choice_note.pack(anchor="w", pady=(0, 8))
            self._fit_wrap(self.device_choice_note, panel)
            self._update_device_choice_ui()
        self.identity_label = tk.Label(
            panel,
            text="",
            bg=PANEL,
            fg=MUTED,
            font=self.f_body,
            justify="left",
            wraplength=640,
        )
        self.identity_label.pack(anchor="w")
        self._fit_wrap(self.identity_label, panel)
        self._update_identity()
        for note in self.state.notes:
            note_label = tk.Label(
                panel,
                text=note,
                bg=PANEL,
                fg=WARN,
                font=self.f_small,
                justify="left",
                wraplength=640,
            )
            note_label.pack(anchor="w", pady=(8, 0))
            self._fit_wrap(note_label, panel)

        self._subhead(body, "This computer", "everything here is read-only")
        self.checks = preflight.requirements_for(self.device.codename, self.option.id)
        panel = self._panel(body)
        for check in self.checks:
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill="x", pady=3)
            good = check.ok
            status = self._chip(
                row,
                "  OK  " if good else "  MISSING  ",
                OK if good else WARN,
                OK_BG if good else WARN_BG,
            )
            status.configure(width=9)
            status.pack(side="left", anchor="n")
            column = tk.Frame(row, bg=PANEL)
            tk.Label(column, text=check.name, bg=PANEL, fg=TEXT, font=self.f_bold).pack(
                anchor="w"
            )
            detail = check.version if good else (check.install or check.version)
            detail_label = tk.Label(
                column,
                text=(detail or "")[:120],
                bg=PANEL,
                fg=MUTED if good else WARN_TEXT,
                font=self.f_mono if not good else self.f_small,
                justify="left",
                wraplength=600,
            )
            detail_label.pack(anchor="w")
            self._fit_wrap(detail_label, column, reserve=6)
            if not good and check.key == "drivers" and os.name == "nt":
                install = self._small_button(row, "Install drivers", self._install_drivers)
                install.pack(side="right", anchor="n")
            elif not good and check.key in INSTALLABLE_TOOLS:
                command = preflight.install_tool_command(check.key)
                if command:
                    install = self._small_button(
                        row,
                        "Install",
                        lambda key=check.key: self._install_tool(key),
                    )
                    install.pack(side="right", anchor="n")
                    Tooltip(
                        install,
                        "Install %s with %s: %s"
                        % (
                            check.name,
                            preflight.install_tool_name(check.key),
                            " ".join(command),
                        ),
                    )
            column.pack(side="left", fill="x", expand=True, padx=(10, 0))

        if self.device.codename in ("checkers", "crown", "cronos"):
            self._subhead(body, "Firmware", "the one check that can refuse the whole run")
            panel = self._panel(body)
            if self.device.codename == "checkers":
                firmware_intro = (
                    "Build 8848 (Fire OS 6575.1) has the bootloader patch and cannot be "
                    "unlocked with fastbrick. Every other known checkers build can."
                )
            else:
                firmware_intro = self.device.firmware_note
            intro = tk.Label(
                panel,
                text=firmware_intro,
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
                wraplength=640,
                justify="left",
            )
            intro.pack(anchor="w", pady=(0, 8))
            self._fit_wrap(intro, panel)
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill="x")
            tk.Label(
                row, text="Fire OS build", bg=PANEL, fg=TEXT, font=self.f_bold
            ).pack(side="left")
            self.build_var = tk.StringVar(value=self.build_text)
            entry = tk.Entry(
                row,
                textvariable=self.build_var,
                bg=PANEL_2,
                fg=TEXT,
                insertbackground=TEXT,
                relief="flat",
                highlightthickness=1,
                highlightbackground=BORDER,
                highlightcolor=ACCENT,
                font=self.f_mono_big,
                width=10,
            )
            entry.pack(side="left", padx=10)
            tk.Label(
                row,
                text="Settings > Device Options > About > Device Software Version",
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
            ).pack(side="left")
            self.firmware_label = tk.Label(
                panel,
                text="Reading the build over adb...",
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
                wraplength=640,
                justify="left",
            )
            self.firmware_label.pack(anchor="w", pady=(8, 0))
            self._fit_wrap(self.firmware_label, panel)
            self.build_var.trace_add("write", self._build_changed)
            self._read_build_async()

        if self.slots:
            self._subhead(
                body, "Files", "Rebirth downloads and checks each file before use"
            )
            panel = self._panel(body)
            for slot in self.slots:
                found = slot_path(slot, self.workdir, self.files)
                row = tk.Frame(panel, bg=PANEL)
                row.pack(fill="x", pady=5)
                if found:
                    chip_text, chip_fg, chip_bg = "  READY  ", OK, OK_BG
                elif slot.auto:
                    chip_text, chip_fg, chip_bg = "  AUTO DOWNLOAD  ", LINK, INFO_BG
                else:
                    chip_text, chip_fg, chip_bg = "  NEEDED  ", WARN, WARN_BG
                chip = self._chip(row, chip_text, chip_fg, chip_bg)
                chip.configure(width=15 if slot.auto and not found else 9)
                chip.pack(side="left", anchor="n")
                column = tk.Frame(row, bg=PANEL)
                tk.Label(
                    column, text=slot.label, bg=PANEL, fg=TEXT, font=self.f_bold
                ).pack(anchor="w")
                hint_label = tk.Label(
                    column,
                    text=os.path.basename(found) if found else slot.hint,
                    bg=PANEL,
                    fg=MUTED,
                    font=self.f_mono if found else self.f_small,
                    wraplength=560,
                    justify="left",
                )
                hint_label.pack(anchor="w")
                self._fit_wrap(hint_label, column)
                if slot.auto and not found:
                    fetch = self._small_button(
                        row,
                        "Download now",
                        lambda item=slot: self._download_slot(item),
                        "primary",
                    )
                    fetch.pack(side="right", anchor="n")
                choose = self._small_button(
                    row,
                    "Use another file" if found else "Use a local file",
                    lambda item=slot: self._pick_file(item),
                )
                choose.pack(side="right", anchor="n", padx=(0, 6))
                column.pack(side="left", fill="x", expand=True, padx=(10, 0))
            auto_note = tk.Label(
                panel,
                text=(
                    "AUTO DOWNLOAD means Rebirth downloads the file, checks it and "
                    "keeps it in the workspace. Press Download now to fetch it here, "
                    "or let the step fetch it when it runs."
                ),
                bg=PANEL,
                fg=MUTED,
                font=self.f_body,
                justify="left",
            )
            auto_note.pack(anchor="w", pady=(8, 0))
            self._fit_wrap(auto_note, panel, reserve=4)
            self.fetch_label = tk.Label(
                panel,
                text="",
                bg=PANEL,
                fg=LINK,
                font=self.f_body,
                justify="left",
                wraplength=640,
            )
            self.fetch_label.pack(anchor="w", pady=(4, 0))
            self._fit_wrap(self.fetch_label, panel, reserve=4)

        self._subhead(body, "Administration", "needed for driver setup, not for reading")
        panel = self._panel(body)
        row = tk.Frame(panel, bg=PANEL)
        row.pack(fill="x")
        elevated = preflight.is_admin()
        self._chip(
            row,
            "  ELEVATED  " if elevated else "  STANDARD  ",
            OK if elevated else WARN,
            OK_BG if elevated else WARN_BG,
        ).pack(side="left")
        if not elevated and os.name == "nt":
            restart = self._small_button(row, "Restart elevated", self._restart_admin)
            restart.pack(side="right")
        admin_note = tk.Label(
            row,
            text=(
                "Rebirth is running as Administrator."
                if elevated
                else ("USB steps that need root ask for your password in Terminal." if sys.platform == "darwin" else ("Driver installs and firebreak's Windows setup want Administrator." if os.name == "nt" else "USB steps that need root ask for your password with sudo."))
            ),
            bg=PANEL,
            fg=MUTED if elevated else WARN_TEXT,
            font=self.f_small,
            wraplength=480,
            justify="left",
        )
        admin_note.pack(side="left", fill="x", expand=True, padx=10)
        self._fit_wrap(admin_note, row, reserve=210)

        completed = len(self._journal().done(self.option.id))
        if completed:
            self._subhead(body, "Resume", "%d steps already completed" % completed)
            panel = self._panel(body)
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill="x")
            reset = self._small_button(row, "Start over", self._reset_target)
            reset.pack(side="right")
            resume_note = tk.Label(
                row,
                text=(
                    "Rebirth will continue after the last completed step. Starting over "
                    "forgets this target's progress, not the device."
                ),
                bg=PANEL,
                fg=MUTED,
                font=self.f_small,
                wraplength=480,
                justify="left",
            )
            resume_note.pack(side="left", fill="x", expand=True)
            self._fit_wrap(resume_note, row, reserve=110)

        back = self._button(
            left,
            "Queue" if self.queue_mode else "Back",
            self.show_queue if self.queue_mode else self.show_target,
            "ghost",
        )
        back.pack(side="left")
        recheck = self._button(left, "Recheck", self._recheck, "ghost")
        recheck.pack(side="left", padx=(8, 0))
        workspace = self._button(left, "Open folder", self._open_workspace, "subtle")
        workspace.pack(side="left", padx=(8, 0))

        self.primary = self._button(
            right,
            "Start",
            self._begin,
            "primary",
            tip="Start this plan. It runs everything that needs no action from you, "
            "and stops only when the device needs you.",
        )
        self.primary.pack(side="right")
        self._refresh_begin()
        self._update_rail()

    def _firmware_verdict(self):
        digits = re.sub(r"\D", "", self.build_var.get() if hasattr(self, "build_var") else "")
        if not digits:
            return (
                "unknown",
                "No build entered. If you know it, type it above; the steps will also ask "
                "before anything is written.",
            )
        if self.device is None:
            # Never borrow another model's firmware rules when no device is set.
            return (
                "unknown",
                "Choose a device to check its firmware against that model's notes.",
            )
        return firmware_verdict(self.device, int(digits))

    def _build_changed(self, *_args) -> None:
        if hasattr(self, "build_var"):
            self.build_text = self.build_var.get()
        if self.screen != "ready" or self.firmware_label is None:
            return
        level, message = self._firmware_verdict()
        colors = {"ok": OK, "warn": WARN, "blocked": BAD, "unknown": MUTED}
        try:
            self.firmware_label.configure(text=message, fg=colors.get(level, MUTED))
        except tk.TclError:
            return
        self._refresh_begin()

    def _refresh_begin(self) -> None:
        if self.primary is None:
            return
        missing = [
            check
            for check in getattr(self, "checks", [])
            if not check.ok and check.key in preflight.HARD_REQUIREMENTS
        ]
        choosing = False
        if not self.queue_mode and self.device is not None:
            choices = self._sync_device_choice()
            choosing = len(choices) > 1 and not self.selected_serial
        ambiguous = (
            False
            if self.queue_mode
            else (choosing or self._device_choice_missing)
        )
        blocked = False
        if self.device is not None and self.device.codename in (
            "checkers",
            "crown",
            "cronos",
        ):
            blocked = self._firmware_verdict()[0] == "blocked"
        enabled = not missing and not blocked and not ambiguous
        label = "Start device" if self.queue_mode else "Start"
        if ambiguous:
            label = "Choose the device" if choosing else "Reconnect the device"
        elif blocked:
            label = "Build 8848 - blocked"
        elif missing:
            label = "Install the missing tools"
        self._set_primary(label, self._begin, enabled)

    def _read_build_async(self) -> None:
        serial = self._selected_serial()
        choices = self._connection_choices()
        if not serial and len(choices) > 1:
            # Several matching devices are connected and none is picked yet.
            # Do not read a build from an arbitrary one.
            self.queue.put(("build", None))
            return

        def work():
            try:
                value = checkers_method.read_build(serial)
            except Exception:
                value = None
            self.queue.put(("build", value))

        threading.Thread(target=work, daemon=True).start()

    def _install_drivers(self) -> None:
        if os.name != "nt":
            return
        if not messagebox.askyesno(
            "Install the Windows drivers",
            "Rebirth runs one PowerShell script: Android platform-tools, the "
            "bootloader and MediaTek drivers, the UsbDk filter driver and the "
            "libusb DLL.\n\nWindows will ask for Administrator. This changes "
            "drivers on this PC; it does not touch the device.",
            parent=self.root,
        ):
            return
        try:
            command = drivers.command()
        except OSError as error:
            messagebox.showerror(
                "Rebirth", "Could not write the driver script:\n%s" % error, parent=self.root
            )
            return
        try:
            process = subprocess.Popen(
                command,
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        except OSError as error:
            messagebox.showerror(
                "Rebirth", "Could not start PowerShell:\n%s" % error, parent=self.root
            )
            return
        threading.Thread(target=self._await_install, args=(process,), daemon=True).start()
        messagebox.showinfo(
            "Rebirth",
            "A console window is installing the drivers. This screen rechecks "
            "itself when it finishes.",
            parent=self.root,
        )

    def _install_tool(self, key: str) -> None:
        """Run the host package manager for adb, fastboot or uv.

        Windows opens winget in its own console window. macOS runs Homebrew in
        the background because the package manager prints to this process.
        """
        command = preflight.install_tool_command(key)
        if not command:
            return
        manager = preflight.install_tool_name(key)
        if os.name == "nt":
            try:
                process = subprocess.Popen(
                    command,
                    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                )
            except OSError as error:
                messagebox.showerror("Rebirth", "Could not start winget:\n%s" % error)
                return
        else:
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError as error:
                messagebox.showerror(
                    "Rebirth", "Could not start %s:\n%s" % (manager, error)
                )
                return
        threading.Thread(
            target=self._await_install, args=(process,), daemon=True
        ).start()
        messagebox.showinfo(
            "Rebirth",
            "%s is installing %s. This screen rechecks itself as soon as that "
            "finishes." % (manager, key),
        )

    def _await_install(self, process) -> None:
        try:
            code = process.wait()
        except Exception:
            code = -1
        # Re-probe here, not in the Tk handler: the driver check starts PowerShell
        # and can take a few seconds, which would freeze the window.
        try:
            drivers.status(refresh=True)
        except Exception:
            pass
        self.queue.put(("installed", code))

    def _restart_admin(self) -> None:
        if os.name != "nt":
            return
        if not messagebox.askyesno(
            "Restart as Administrator",
            "Windows will ask for permission. Rebirth will reopen at the ready check.",
        ):
            return
        frozen = bool(getattr(sys, "frozen", False))
        params = "" if frozen else "-m rebirth.gui"
        if self.device is not None:
            params += ' --device "%s"' % self.device.codename
        if self.option is not None:
            params += ' --option "%s"' % self.option.id
        params += ' --assets "%s"' % self.assets
        try:
            import ctypes

            if frozen:
                cwd = os.path.dirname(os.path.abspath(sys.executable))
            else:
                cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            result = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, params.strip(), cwd, 1
            )
        except Exception as error:
            messagebox.showerror("Rebirth", "Could not restart elevated:\n%s" % error)
            return
        if result <= 32:
            messagebox.showwarning(
                "Rebirth", "The elevated start was cancelled, so this window stays open."
            )
            return
        self._on_close()

    def _recheck(self) -> None:
        """Re-read the PC and rescan USB, then redraw the ready check."""
        self._scan()
        self.show_ready()

    def _reset_target(self, confirm: bool = True) -> None:
        """Forget this target's completed steps and return to the ready check.

        The ready screen asks first because Start over there can be pressed by
        mistake. The done screen's Start over passes confirm=False: the person
        already pressed a button that says Start over and expects it to work.
        """
        if self.device is None or self.option is None:
            return
        if self.busy:
            messagebox.showinfo(
                "Rebirth",
                "A step is running. Wait for it to finish, then press Start over again.",
                parent=self.root,
            )
            return
        if confirm and not messagebox.askyesno(
            "Start over",
            "Forget every completed step for:\n\n%s\n\nA later run begins at step 1. "
            "Nothing on the device is changed." % self.option.name,
            parent=self.root,
            default="no",
        ):
            return
        self._pause_auto("")
        self._cancel_job("_advance_job")
        # close_log() handles its own OSError; the next Begin opens the log again.
        ui.close_log()
        try:
            self._journal().clear(self.option.id)
        except JournalError as error:
            messagebox.showerror("Rebirth", error.message, parent=self.root)
            return
        self.session = None
        self.show_ready()

    def _open_steps_from_done(self) -> None:
        """Reopen the step screen after the done screen, keeping the journal.

        Every step may be marked done, which is why the app went straight to
        "Target reached". The person can still need to rerun one step (GApps,
        for example). Show the first pending step if there is one, otherwise
        the last step, and let the Go to step drop-down choose any other. The
        chosen step is already done, so its Run again button starts it.
        """
        if self.busy or self.session is None:
            return
        if not self.session.steps:
            return
        self._pause_auto("")
        pending = self.session.first_pending()
        if pending >= len(self.session.steps):
            self.index = len(self.session.steps) - 1
        else:
            self.index = pending
        self.finished_recorded = False
        self.show_steps()

    def _begin(self) -> None:
        if self.device is None or self.option is None:
            return
        if self.queue_mode:
            serial = self.queue_serial.strip()
            wanted = clean_serial(serial)
            if wanted:
                try:
                    current = detect.tool_serials(self.device.codename)
                except Exception:
                    current = []
                clean_current = {clean_serial(value) for value in current}
                if len(current) != 1 or wanted not in clean_current:
                    messagebox.showwarning(
                        "The device changed",
                        "Queue slot %d was checked with serial %s, but that exact "
                        "device is not the only one connected now.\n\nReconnect it, "
                        "or go back to the queue and swap this slot."
                        % (self.queue_index + 1, wanted),
                        parent=self.root,
                    )
                    return
        else:
            # A fresh check before any write: the exact device picked in the
            # drop-down must still be present. Never fall back to another one
            # just because it is the only device left.
            try:
                targets = detect.tool_targets(self.device.codename)
            except Exception:
                targets = []
            picked = self.selected_serial
            match = None
            if picked:
                match = next(
                    (
                        item
                        for item in targets
                        if serials_match(item.serial, picked)
                    ),
                    None,
                )
            if picked and match is None:
                self._device_choice_missing = True
                self.selected_serial = ""
                self._update_device_choice_ui()
                self._update_identity()
                self._refresh_begin()
                messagebox.showwarning(
                    "Selected device not found",
                    "Rebirth can no longer see the device you picked (%s) on "
                    "adb or fastboot.\n\nReconnect that exact device, or pick "
                    "another one in the Connected device list. Nothing was started."
                    % picked,
                    parent=self.root,
                )
                return
            if picked:
                serial = serial_token(match.serial)
                if not clean_serial(serial):
                    if ":" in serial:
                        messagebox.showwarning(
                            "Wi-Fi ADB device selected",
                            "This run targets %s over Wi-Fi ADB.\n\nEvery command "
                            "uses -s %s, so only that network endpoint receives "
                            "it. A network address can change owner, so progress "
                            "will not be saved for resume." % (serial, serial),
                            parent=self.root,
                        )
                    else:
                        messagebox.showwarning(
                            "Generic serial selected",
                            "The selected device reports the generic serial %s.\n\n"
                            "Every command uses -s %s to stay on this device, but "
                            "progress will not be saved; another identical device "
                            "cannot inherit it." % (serial, serial),
                            parent=self.root,
                        )
            else:
                fresh = [
                    serial_token(item.serial)
                    for item in targets
                    if serial_token(item.serial)
                ]
                if fresh:
                    self.selected_serial = ""
                    self._update_device_choice_ui()
                    self._update_identity()
                    self._refresh_begin()
                    messagebox.showwarning(
                        "Choose the device",
                        "Rebirth now sees a matching device on adb or fastboot. "
                        "Pick the exact device in the Connected device list "
                        "before starting.\n\nNothing was started.",
                        parent=self.root,
                    )
                    return
                serial = ""
                messagebox.showwarning(
                    "No adb or fastboot serial read",
                    "Rebirth could not read an adb or fastboot serial just now.\n\n"
                    "This run can continue, but its progress will not be saved; "
                    "another identical device cannot inherit it. Reconnect the device "
                    "in Fire OS, fastboot or TWRP to enable resume.",
                    parent=self.root,
                )
        extra = dict(self.files)
        # A resumed run starts at the first pending step, so an earlier
        # download step never runs again. Point ctx.extra at files already in
        # the workspace or Downloads so later steps can find them.
        for slot in self.slots:
            if slot.key not in extra:
                found = slot_path(slot, self.workdir, extra)
                if found:
                    extra[slot.key] = found
        if self.device.codename == "checkers" and hasattr(self, "build_var"):
            digits = re.sub(r"\D", "", self.build_var.get())
            if digits:
                extra["build"] = digits
        self.session = Session(
            self.device,
            self.option,
            assets=self.assets,
            state=self.state,
            serial=serial,
            extra=extra,
        )
        self.cancel_event.clear()
        self.session.ctx.cancel = self.cancel_event.is_set
        self.finished_recorded = False
        try:
            ui.open_log(os.path.join(self.assets, "logs", self.device.codename + ".log"))
        except OSError:
            pass
        try:
            jump_note = self._fastboot_jump(self.session)
            rewind_note = rewind_stale_fastbrick(self.session)
        except Stop as error:
            messagebox.showerror("Rebirth", error.message, parent=self.root)
            return
        self.index = self.session.first_pending()
        self.show_steps()
        if rewind_note:
            self._log_line(rewind_note, "warn")
            if self.status_label is not None:
                self.status_label.configure(
                    text="Stock fastboot detected: moved back to fastbrick.", fg=WARN
                )
        elif jump_note:
            self._log_line(jump_note, "ok")
            if self.status_label is not None:
                self.status_label.configure(
                    text="Device is in fastboot: earlier steps skipped.", fg=OK
                )
        # One click starts the whole plan. Safe steps, downloads and console
        # scripts run by themselves; the run stops only at a real device
        # action (a button hold, a recovery menu, a gate that needs the mode).
        if self.session is not None and self.index < len(self.session.steps):
            self._resume_auto = False
            self.auto_run = True
            self._update_auto_buttons()
            self._cancel_job("_auto_job")
            self._auto_job = self.root.after(250, self._auto_step)

    # ------------------------------------------------------------------ files
    def _pick_file(self, slot: FileSlot) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title=slot.label,
            filetypes=[(slot.filter_name, slot.filter_pattern), ("All files", "*.*")],
        )
        if not path:
            return
        if slot.copy_name:
            try:
                os.makedirs(self.workdir, exist_ok=True)
                destination = os.path.join(self.workdir, slot.copy_name)
                if os.path.abspath(path) != os.path.abspath(destination):
                    shutil.copy2(path, destination)
            except OSError as error:
                messagebox.showerror(
                    "Rebirth", "Could not copy that file into the workspace:\n%s" % error
                )
                return
            self.files[slot.key] = destination
        else:
            self.files[slot.key] = path
        if self.session is not None:
            self.session.ctx.extra[slot.key] = self.files[slot.key]
        if self.screen == "ready":
            self.show_ready()
        else:
            self._log_line("Added %s:\n%s" % (slot.label, self.files[slot.key]), "ok")

    def _download_slot(self, slot: FileSlot) -> None:
        """Fetch one AUTO file from the Ready screen, without running its step."""
        if self.fetching or self.device is None or self.option is None:
            return
        self.fetching = True
        if self.fetch_label is not None:
            self.fetch_label.configure(
                text="Downloading %s..." % slot.label, fg=LINK
            )

        def work():
            try:
                path = fetch_slot(
                    slot,
                    self.device,
                    self.option,
                    self.workdir,
                    emit=lambda line: self.queue.put(("fetch_log", line)),
                )
                self.queue.put(("fetch_done", slot.key, path or "", ""))
            except Stop as error:
                self.queue.put(("fetch_done", slot.key, "", error.message + "\n" + error.hint))
            except Exception as error:  # noqa: BLE001 - surfaced in a dialog
                self.queue.put(
                    ("fetch_done", slot.key, "", "Unexpected error: %s" % error)
                )

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ screen 4
    def show_steps(self) -> None:
        if self._refuse_while_busy():
            return
        if self.session is None:
            self.show_ready()
            return
        if self.index >= len(self.session.steps):
            self.show_done()
            return
        self.screen = "steps"
        self._set_stage(3)
        self._clear()
        outer = tk.Frame(self.content, bg=BG)
        outer.pack(fill="both", expand=True)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(1, weight=1)

        head = tk.Frame(outer, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=44, pady=(28, 0))
        top = tk.Frame(head, bg=BG)
        top.pack(fill="x")
        self.step_pill = tk.Label(
            top,
            text="STEP 1 / 1",
            bg=PANEL_2,
            fg=ACCENT,
            font=self.f_small_bold,
            padx=9,
            pady=4,
        )
        self.step_pill.pack(side="left")
        self.step_title = tk.Label(
            top, text="", bg=BG, fg=TEXT, font=self.f_h2,
            justify="left", anchor="w", wraplength=300,
        )
        self.step_title.pack(side="left", fill="x", expand=True, padx=12)
        self._fit_wrap(self.step_title, top, reserve=230, floor=130)
        self.step_chip = tk.Label(
            top, text="", bg=PANEL_2, fg=MUTED, font=self.f_small_bold, padx=9, pady=4
        )
        self.step_chip.pack(side="right")
        self.spinner = tk.Canvas(
            top, width=22, height=22, bg=BG, highlightthickness=0, bd=0
        )
        self.spinner.pack(side="right", padx=(0, 10))
        self.spinner.create_oval(3, 3, 19, 19, outline=PANEL_2, width=2)
        self._spin_arc = self.spinner.create_arc(
            3, 3, 19, 19, start=0, extent=90, style="arc", outline=ACCENT, width=2
        )
        self.spinner.itemconfigure(self._spin_arc, state="hidden")
        self.progress = ttk.Progressbar(
            head, style="Rebirth.Horizontal.TProgressbar", maximum=1.0
        )
        self.progress.pack(fill="x", pady=(14, 4))
        meta_row = tk.Frame(head, bg=BG)
        meta_row.pack(fill="x")
        self.step_meta = tk.Label(
            meta_row, text="", bg=BG, fg=MUTED, font=self.f_small,
            justify="left", anchor="w", wraplength=420,
        )
        self.step_meta.pack(side="left", fill="x", expand=True)
        self._fit_wrap(self.step_meta, meta_row, reserve=4)
        # Drop-down that jumps to any step. It gets its own row below the
        # device name so the two never fight for one line on a small window.
        # Choosing a later step silently marks the steps before it done, the
        # same as pressing Skip step on each one.
        jump_row = tk.Frame(head, bg=BG)
        jump_row.pack(fill="x", pady=(6, 0))
        jump_wrap = tk.Frame(jump_row, bg=BG)
        jump_wrap.pack(side="right")
        tk.Label(
            jump_wrap,
            text="Go to step",
            bg=BG,
            fg=MUTED,
            font=self.f_small,
        ).pack(side="left", padx=(0, 6))
        self.jump_var = tk.StringVar(master=self.root, value="")
        self.jump_box = ttk.Combobox(
            jump_wrap,
            textvariable=self.jump_var,
            state="readonly",
            width=46,
            style="Rebirth.TCombobox",
        )
        self.jump_box.pack(side="left")
        self.jump_box.bind("<<ComboboxSelected>>", self._jump_to_step)
        Tooltip(
            self.jump_box,
            "Jump to any step. Steps before it are marked done without asking.",
        )

        body_wrap = tk.Frame(
            outer, bg=PANEL, highlightthickness=1, highlightbackground=BORDER
        )
        body_wrap.grid(row=1, column=0, sticky="nsew", padx=44, pady=(12, 0))
        self.body = tk.Text(
            body_wrap,
            height=10,
            wrap="word",
            bg=PANEL,
            fg=TEXT,
            bd=0,
            highlightthickness=0,
            padx=26,
            pady=20,
            insertbackground=TEXT,
            cursor="arrow",
            font=self.f_body,
            spacing1=1,
            spacing2=4,
            spacing3=7,
            state="disabled",
        )
        body_scroll = ttk.Scrollbar(body_wrap, orient="vertical", command=self.body.yview)
        self.body.configure(yscrollcommand=body_scroll.set)
        self.body.pack(side="left", fill="both", expand=True)
        body_scroll.pack(side="right", fill="y")
        self.body.tag_configure(
            "h", foreground=ACCENT, font=self.f_tag, spacing1=16, spacing3=4
        )
        self.body.tag_configure("p", foreground=TEXT, font=self.f_body)
        self.body.tag_configure("muted", foreground=MUTED, font=self.f_body)
        self.body.tag_configure("ok", foreground=OK, font=self.f_body)
        self.body.tag_configure("risk", foreground=BAD, font=self.f_body)
        self.body.tag_configure(
            "mono", foreground=MUTED, font=self.f_mono, lmargin1=18, lmargin2=18
        )
        self.body.tag_configure("source", foreground=SUBTLE, font=self.f_small)

        self.complete_box = tk.Frame(
            outer, bg=OK_BOX, highlightthickness=1, highlightbackground=OK_BORDER
        )
        complete_inner = tk.Frame(self.complete_box, bg=OK_BOX)
        complete_inner.pack(fill="x", padx=14, pady=9)
        tk.Label(
            complete_inner,
            text="\u25cf",
            bg=OK_BOX,
            fg=OK,
            font=self.f_medium_bold,
        ).pack(side="left", anchor="n")
        complete_text = tk.Frame(complete_inner, bg=OK_BOX)
        complete_text.pack(side="left", fill="x", expand=True, padx=(9, 0))
        self.complete_title = tk.Label(
            complete_text,
            text="STEP COMPLETE",
            bg=OK_BOX,
            fg=OK,
            font=self.f_h2,
            anchor="w",
        )
        self.complete_title.pack(fill="x")
        self.complete_note = tk.Label(
            complete_text,
            text="",
            bg=OK_BOX,
            fg=OK_TEXT,
            font=self.f_medium,
            anchor="w",
            justify="left",
            wraplength=620,
        )
        self.complete_note.pack(fill="x")
        self._fit_wrap(self.complete_note, complete_text, reserve=4)

        self.complete_box.grid(row=2, column=0, sticky="ew", padx=44, pady=(10, 0))
        self.complete_box.grid_remove()

        self.attention_box = tk.Frame(
            outer, bg=WARN_BOX, highlightthickness=1, highlightbackground=WARN_BORDER
        )
        attention_inner = tk.Frame(self.attention_box, bg=WARN_BOX)
        attention_inner.pack(fill="x", padx=14, pady=9)
        tk.Label(
            attention_inner,
            text="\u25cf",
            bg=WARN_BOX,
            fg=WARN,
            font=self.f_medium_bold,
        ).pack(side="left", anchor="n")
        attention_text = tk.Frame(attention_inner, bg=WARN_BOX)
        attention_text.pack(side="left", fill="x", expand=True, padx=(9, 0))
        self.attention_title = tk.Label(
            attention_text,
            text="YOUR TURN",
            bg=WARN_BOX,
            fg=WARN,
            font=self.f_h2,
            anchor="w",
        )
        self.attention_title.pack(fill="x")
        self.attention_note = tk.Label(
            attention_text,
            text="",
            bg=WARN_BOX,
            fg=WARN_TEXT,
            font=self.f_medium,
            anchor="w",
            justify="left",
            wraplength=620,
        )
        self.attention_note.pack(fill="x")
        self._fit_wrap(self.attention_note, attention_text, reserve=4)
        self.attention_box.grid(row=2, column=0, sticky="ew", padx=44, pady=(10, 0))
        self.attention_box.grid_remove()

        self.error_box = tk.Frame(
            outer, bg=BAD_BOX, highlightthickness=1, highlightbackground=BAD_BORDER
        )
        self.error_title = tk.Label(
            self.error_box,
            text="",
            bg=BAD_BOX,
            fg=BAD_TEXT,
            font=self.f_bold,
            anchor="w",
            justify="left",
            wraplength=640,
        )
        self.error_title.pack(fill="x", padx=16, pady=(12, 2))
        self._fit_wrap(self.error_title, self.error_box, reserve=32)
        self.error_hint = tk.Label(
            self.error_box,
            text="",
            bg=BAD_BOX,
            fg=BAD_HINT,
            font=self.f_small,
            anchor="w",
            justify="left",
            wraplength=640,
        )
        self.error_hint.pack(fill="x", padx=16)
        self._fit_wrap(self.error_hint, self.error_box, reserve=32)
        self.error_actions = tk.Frame(self.error_box, bg=BAD_BOX)
        self.error_actions.pack(fill="x", padx=12, pady=(6, 10))

        self.error_box.grid(row=3, column=0, sticky="ew", padx=44, pady=(10, 0))
        self.error_box.grid_remove()

        log_box = tk.Frame(outer, bg=BG)
        log_box.grid(row=4, column=0, sticky="ew", padx=44, pady=(10, 0))
        log_head = tk.Frame(log_box, bg=BG)
        log_head.pack(fill="x")
        tk.Label(log_head, text="OUTPUT", bg=BG, fg=SUBTLE, font=self.f_tag).pack(
            side="left"
        )
        tk.Label(
            log_head,
            text="streams here and into the log file",
            bg=BG,
            fg=DIM,
            font=self.f_small,
        ).pack(side="left", padx=8)
        self.log = tk.Text(
            log_box,
            height=6,
            wrap="word",
            bg=LOG_BG,
            fg=LOG_TEXT,
            bd=0,
            highlightthickness=1,
            highlightbackground=LOG_BORDER,
            padx=14,
            pady=10,
            font=self.f_mono,
            state="disabled",
        )
        log_scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=log_scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")
        self.log.tag_configure("cmd", foreground=ACCENT)
        self.log.tag_configure("ok", foreground=OK)
        self.log.tag_configure("warn", foreground=WARN)
        self.log.tag_configure("bad", foreground=BAD)
        self.log.tag_configure("out", foreground=LOG_TEXT)
        self.log.tag_configure("hint", foreground=DISABLED)

        divider = tk.Frame(outer, bg=BORDER, height=1)
        divider.grid(row=5, column=0, sticky="ew", padx=44, pady=(10, 0))
        footer = tk.Frame(outer, bg=BG)
        footer.grid(row=6, column=0, sticky="ew", padx=44, pady=(12, 18))
        # Two footer rows keep every control inside a narrow window. The tools
        # row holds the optional actions; the actions row holds Back, the
        # status line and the one primary button.
        tools_row = tk.Frame(footer, bg=BG)
        tools_row.pack(fill="x", pady=(0, 8))
        actions_row = tk.Frame(footer, bg=BG)
        actions_row.pack(fill="x")
        # Pack the primary button first so long labels or the extra Run again
        # button can never push Next or Run step off the right edge.
        self.primary = self._button(
            actions_row,
            "Run step",
            self._on_primary,
            "primary",
            tip="Start this step. While a download runs it cancels instead.",
        )
        self.primary.pack(side="right")
        self.back_btn = self._button(
            actions_row,
            "Back",
            self._go_back,
            "ghost",
            tip="Go to the previous step without running anything.",
        )
        self.back_btn.pack(side="left")
        self.plan_btn = self._button(
            tools_row,
            "View plan",
            self._show_plan,
            "subtle",
            tip="Read every step of this target in one window.",
        )
        self.plan_btn.pack(side="left")
        self.restart_btn = self._button(
            tools_row,
            "Start over",
            self._reset_target,
            "ghost",
            tip=(
                "Stop this target, forget its completed steps and go back to the "
                "ready check, so the run begins again at step 1."
            ),
        )
        self.restart_btn.pack(side="left", padx=(8, 0))
        self.rerun_btn = self._button(
            actions_row,
            "Run again",
            self._rerun,
            "ghost",
            tip="Run this step again, for example after fixing the cause.",
        )
        self.skip_btn = self._button(
            tools_row,
            "Skip step",
            self._skip_step,
            "subtle",
            tip=(
                "Mark this step as done without running it, for when the "
                "device is already past it."
            ),
        )
        self.skip_btn.pack(side="left", padx=(8, 0))
        self.auto_check = ttk.Checkbutton(
            tools_row,
            text="Auto-advance",
            variable=self.auto_var,
            command=self._toggle_auto_advance,
            style="RebirthBar.TCheckbutton",
            cursor="hand2",
            takefocus=True,
        )
        self.auto_check.pack(side="left", padx=(12, 0))
        Tooltip(
            self.auto_check,
            "Move to the next step by itself when this one finishes.",
        )
        self.runall_btn = self._small_button(
            tools_row,
            "Run all",
            self._toggle_auto_run,
            "subtle",
            tip="Run the remaining steps without a click at each one.",
        )
        self.runall_btn.pack(side="left", padx=(8, 0))
        self.status_label = tk.Label(
            actions_row, text="", bg=BG, fg=MUTED, font=self.f_body
        )
        self.status_label.pack(side="left", padx=14)

        self._render_step()

    def _insert_block(self, title, text, tag="p"):
        if not text:
            return
        self.body.insert("end", title.upper() + "\n", ("h",))
        self.body.insert("end", text.strip() + "\n", (tag,))

    def _render_step(self) -> None:
        if self.session is None:
            return
        if self.index >= len(self.session.steps):
            self.show_done()
            return
        self._spinner_stop()
        self._hide_attention()
        self._cancel_job("_advance_job")
        self.probe_token += 1
        token = self.probe_token
        step = self.session.steps[self.index]
        self.launched_step = None
        done = self.session.is_done(step)

        self.step_pill.configure(
            text="STEP %d / %d" % (self.index + 1, len(self.session.steps))
        )
        self.step_title.configure(text=step.title)
        self.step_meta.configure(
            text="%s  \u00b7  %s" % (self.device.name, self.option.name)
        )
        self.progress.configure(value=float(self.index + 1) / len(self.session.steps))
        if done:
            self.step_chip.configure(text="  COMPLETED  ", bg=OK_BG, fg=OK)
        elif step.optional:
            self.step_chip.configure(text="  OPTIONAL  ", bg=PANEL_2, fg=MUTED)
        else:
            self.step_chip.configure(text="  TO DO  ", bg=PANEL_2, fg=MUTED)

        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        self._insert_block("What this does", step.what)
        self._insert_block("Why", step.why)
        self._insert_block("Do", step.do)
        if step.diagram:
            self.body.insert("end", step.diagram.strip("\n") + "\n", ("mono",))
        if step.note:
            self._insert_block("Note", step.note, "muted")
        self._insert_block("Success looks like", step.expect, "ok")
        self._insert_block("Risk", step.risk, "risk")
        if step.source:
            self.body.insert("end", "SOURCE\n" + step.source + "\n", ("source",))
        self.body.configure(state="disabled")
        self.body.yview_moveto(0)

        self._hide_error()
        self._clear_log()
        self.complete_box.grid_remove()
        self.back_btn.configure(state="normal" if self.index > 0 else "disabled")
        if getattr(self, "restart_btn", None) is not None:
            self.restart_btn.configure(state="normal")
        self.rerun_btn.pack_forget()
        if self.skip_btn is not None:
            # Keep Skip usable even on a completed step: backwards navigation
            # must never trap the person on an earlier page.
            self.skip_btn.configure(state="normal")
        self._sync_jump_box()
        if self.jump_box is not None:
            self.jump_box.configure(state="readonly")
        self.status_label.configure(text="", fg=MUTED, font=self.f_body)
        if done:
            self.rerun_btn.pack(
                side="left", padx=(8, 0), before=self.status_label
            )
            self._mark_complete("Already completed - Next skips it.", "ALREADY COMPLETE")
        elif self._step_needs_run(step):
            self._set_primary("Run step", self._on_primary, True)
        else:
            self._set_primary("Next", self._on_primary, True)
        self._update_auto_buttons()
        if not done:
            # The Show may already be where this step would put it. Ask it off
            # the Tk thread: adb and fastboot can take seconds to answer.
            self._probe_step(step, token)

    def _cancel_download(self) -> None:
        if not self.busy:
            return
        self.cancel_event.set()
        self._set_primary("Cancelling...", None, False)
        if self.status_label is not None:
            self.status_label.configure(
                text="Stopping the transfer; the partial file is kept.", fg=WARN
            )

    def _go_home(self) -> None:
        """Return to the welcome screen, keeping all progress.

        A running step owns the widgets and the device, so refuse while busy
        instead of tearing the page down under it. The per-device journals and
        the build queue stay on disk; only the current on-screen run is left
        behind.
        """
        if self.screen == "welcome":
            return
        if self.busy:
            messagebox.showinfo(
                "Rebirth",
                "A step is running. Wait for it to finish, then press Home again.",
                parent=self.root,
            )
            return
        self._pause_auto("")
        self._cancel_job("_advance_job")
        ui.close_log()
        self.queue_mode = False
        self.queue_transition = False
        self.session = None
        self.show_welcome()

    def _go_back(self) -> None:
        if self.busy or self.index == 0:
            return
        if self.auto_run:
            self._pause_auto("Paused. Nothing later will start by itself.")
        self.index -= 1
        self._render_step()

    def _rerun(self) -> None:
        """Run a step the journal says is finished again (a repair hatch)."""
        if self.busy or self.session is None:
            return
        if self.auto_run:
            self._pause_auto("Paused for the rerun.")
        step = self.session.steps[self.index]
        try:
            self.session.mark_pending(step)
        except Stop as error:
            messagebox.showerror("Rebirth", error.message, parent=self.root)
            return
        self._start_step(step)

    def _sync_jump_box(self) -> None:
        """Fill the step picker and show the current step in it."""
        if self.jump_box is None or self.jump_var is None or self.session is None:
            return
        try:
            values = [
                "%d. %s" % (number, step.title)
                for number, step in enumerate(self.session.steps, 1)
            ]
            self.jump_box.configure(values=values)
            if 0 <= self.index < len(values):
                self.jump_var.set(values[self.index])
        except tk.TclError:
            pass

    def _jump_to_step(self, _event=None) -> None:
        """Go to the step chosen in the drop-down, without any pop-up.

        Jumping forward records every step in between as done in the journal,
        because the person is telling the app to skip them. Jumping backward
        only moves the page and keeps the journal unchanged. The chosen step
        itself stays runnable, or already done if the journal says so. Nothing
        is sent to the device.
        """
        if self.jump_box is None or self.session is None:
            return
        target = self.jump_box.current()
        if target < 0 or target >= len(self.session.steps):
            self._sync_jump_box()
            return
        if self.busy:
            self._sync_jump_box()
            return
        if target == self.index:
            return
        self._hide_error()
        self._hide_attention()
        self._cancel_job("_advance_job")
        self.probe_token += 1
        if self.auto_run:
            self._pause_auto("Paused. Jumped to step %d." % (target + 1))
        if target > self.index:
            try:
                for step in self.session.steps[self.index:target]:
                    if not self.session.is_done(step):
                        self.session.mark_done(step)
            except Stop as error:
                self._show_error(error.message, error.hint)
                return
        self.index = target
        self._render_step()
        if self.status_label is not None:
            self.status_label.configure(
                text="Jumped to step %d. Earlier steps are marked done."
                % (target + 1),
                fg=MUTED,
            )

    def _skip_step(self) -> None:
        """Mark the current step done at once, without running it or asking.

        Some steps only exist to move the tablet into a later mode. When the
        app is started again while the tablet is already in that mode (in
        fastboot after the unlock, say), the old gate cannot pass and there is
        no other way past it. Skipping changes nothing on the device; it only
        records the step as done in this device's journal and moves on. There
        is no confirmation dialog: the button itself is the decision.
        """
        if self.busy or self.session is None or self.index >= len(self.session.steps):
            return
        step = self.session.steps[self.index]
        if self.session.is_done(step):
            self._advance()
            return
        if self.auto_run:
            self._pause_auto("Paused for the skipped step.")
        try:
            self.session.mark_done(step)
        except Stop as error:
            self._show_error(error.message, error.hint)
            return
        self._advance()

    def _fastboot_jump(self, session) -> str:
        """Jump past steps the tablet has already completed in fastboot.

        A trona tablet only has a usable fastboot after amonet-trona's unlock,
        so seeing it in fastboot means the adb-based steps (USB debugging,
        build check, GhostLock, temporary root, unlock) and the downloads are
        already behind it. After the app is started again those steps would
        otherwise fail on their gates one by one. Mark them done and land on
        the step that works in fastboot now: flashing LineageOS recovery.

        For the unlock-only target, the unlock step itself is marked done and
        the run stops at the TWRP check, which needs TWRP rather than fastboot.
        """
        if self.device is None:
            return ""
        codename = self.device.codename
        if codename == "biscuit":
            # postmarketOS installs from TWRP. A Dot already in amonet v2's
            # TWRP has passed the unlock step, so do not send it back to Fire
            # OS first. The same properties firebreak reads prove amonet v2;
            # amonet v1's TWRP is refused by the unlock gate instead.
            if (
                session.option.id != "postmarketos"
                or not session.ctx.journal.identified
            ):
                return ""
            from .methods import biscuit

            try:
                ready = biscuit.twrp_amonet_v2(session.ctx)
            except Exception:  # noqa: BLE001 - keep the run usable if adb stalls
                ready = False
            if not ready:
                return ""
            ids = [step.id for step in session.steps]
            if "pmos-unlock" not in ids:
                return ""
            target = (
                ids.index("pmos-prereq")
                if "pmos-prereq" in ids
                else ids.index("pmos-unlock") + 1
            )
            for step in session.steps[:target]:
                if not session.is_done(step):
                    session.mark_done(step)
            return (
                "Device is in TWRP on amonet v2, so the unlock already "
                "happened. Rebirth marked the earlier steps complete and "
                "continues at the TWRP check."
            )
        from .methods import fire_unlock

        fire_unlock_device = codename in fire_unlock.PROFILES
        if codename != "trona" and not fire_unlock_device:
            return ""
        if not session.ctx.journal.identified:
            # Without the serial there is no trusted journal to update. The
            # Skip step button still lets the person move past a blocked step.
            return ""
        try:
            in_fastboot = bool(detect.fastboot_serials(codename))
        except Exception:  # noqa: BLE001 - a USB probe must not stop the run
            in_fastboot = False
        option_id = session.option.id
        ids = [step.id for step in session.steps]
        if fire_unlock_device and not in_fastboot:
            # A TWRP recovery means the unlock already ran too. Mark the adb
            # and exploit steps done and land on the TWRP step, which passes
            # its gate immediately and moves to the backup.
            try:
                in_twrp = any(
                    item.kind == "adb" and item.mode == "TWRP recovery (adb)"
                    for item in detect.adb_devices()
                )
            except Exception:  # noqa: BLE001
                in_twrp = False
            if in_twrp and "twrp" in ids:
                target = ids.index("twrp")
                for step in session.steps[:target]:
                    if not session.is_done(step):
                        session.mark_done(step)
                return (
                    "Device is in TWRP, so the unlock already happened. Rebirth "
                    "marked the earlier steps complete and continues at the "
                    "TWRP check."
                )
        if not in_fastboot:
            return ""
        if option_id == "lineageos" and "flash-recovery" in ids:
            # Seeing fastboot means adb-only steps (unlock and downloads) are
            # already behind this run. Start at flashing LineageOS recovery.
            target = ids.index("flash-recovery")
            for step in session.steps[:target]:
                if not session.is_done(step):
                    session.mark_done(step)
            target_step = session.steps[target]
            if session.is_done(target_step):
                # The tablet is in fastboot, so a recovery flashed earlier is
                # not running now. Make the flash step runnable again.
                session.mark_pending(target_step)
            session.ctx.extra["fastboot"] = detect.find_tool("fastboot") or "fastboot"
            return (
                "Device is in fastboot. Steps that need adb (unlock and files) "
                "were already done, so Rebirth marked them complete and "
                "starts at step %d: %s." % (target + 1, target_step.title)
            )
        if fire_unlock_device:
            # These plans unlock from normal Fire OS. Seeing fastboot means the
            # unlock already ran, so mark the adb-only steps done and stop at
            # the TWRP check instead of failing through each gate again.
            if "unlock" in ids:
                target = ids.index("unlock")
                for step in session.steps[: target + 1]:
                    if not session.is_done(step):
                        session.mark_done(step)
                next_step = session.steps[target + 1] if target + 1 < len(session.steps) else None
                return (
                    "Device is in fastboot, so the unlock already happened. "
                    "Rebirth marked the earlier steps complete%s."
                    % (
                        " and starts at: " + next_step.title
                        if next_step is not None
                        else ""
                    )
                )
            return ""
        if option_id == "root" and "root-magisk" in ids:
            target = ids.index("root-magisk")
            for step in session.steps[:target]:
                if not session.is_done(step):
                    session.mark_done(step)
            target_step = session.steps[target]
            if session.is_done(target_step):
                session.mark_pending(target_step)
            session.ctx.extra["fastboot"] = detect.find_tool("fastboot") or "fastboot"
            return (
                "Device is in fastboot. Rebirth marked the file step complete "
                "and starts at step %d: %s." % (target + 1, target_step.title)
            )
        if option_id == "unlock" and "unlock" in ids:
            target = ids.index("unlock")
            for step in session.steps[: target + 1]:
                if not session.is_done(step):
                    session.mark_done(step)
            return (
                "Device is in fastboot, so the unlock already happened. The "
                "earlier steps were marked complete. Reboot to TWRP to finish "
                "the last check."
            )
        return ""

    def _step_needs_run(self, step) -> bool:
        return step_needs_run(step)

    def _on_primary(self) -> None:
        if self.busy or self.session is None:
            return
        if self.index >= len(self.session.steps):
            self.show_done()
            return
        step = self.session.steps[self.index]
        self._hide_attention()
        if self.session.is_done(step):
            self._advance()
            return
        if self.launched_step == step.id:
            # The console was started and is still open. Next moves on to the
            # step that verifies it; it does not run the launcher again.
            self.launched_step = None
            if self._resume_auto:
                self._resume_auto = False
                self.auto_run = True
                self._update_auto_buttons()
            self._advance()
            return
        if not self._step_needs_run(step):
            try:
                self.session.mark_done(step)
            except Stop as error:
                self._show_error(error.message, error.hint)
                return
            if self._resume_auto:
                self._resume_auto = False
                self.auto_run = True
                self._update_auto_buttons()
            self._advance()
            return
        self._start_step(step)

    def _probe_step(self, step, token: int) -> None:
        """Ask the device in the background whether this step is already done."""
        if step.already is None or self.session is None:
            return
        session = self.session

        def work():
            note = session.probe(step)
            if note:
                self.queue.put(("step_already", token, note))

        threading.Thread(target=work, daemon=True).start()

    def _step_already(self, token: int, note: str) -> None:
        """A probe came back: mark the step done without redrawing the page."""
        if token != self.probe_token or self.busy or self.screen != "steps":
            return
        if self.session is None or self.index >= len(self.session.steps):
            return
        step = self.session.steps[self.index]
        try:
            self.session.mark_done(step)
        except Stop as error:
            self._show_error(error.message, error.hint)
            return
        self._spinner_stop()
        self.rerun_btn.pack(side="left", padx=(8, 0), before=self.status_label)
        self._mark_complete("Already done: %s" % note, "ALREADY DONE")
        if self.auto_run:
            self._schedule_advance(600)

    def _start_step(self, step) -> None:
        self.probe_token += 1
        self._cancel_job("_advance_job")
        self.busy = True
        self.cancel_event.clear()
        # In automatic mode the person already chose the whole plan, so step
        # confirmations are answered by that choice. Gates and method prompts
        # still ask through the normal dialog.
        self._set_confirm_steps(bool(self.auto_run or self._resume_auto))
        self._hide_error()
        self._hide_attention()
        self.complete_box.grid_remove()
        self.status_label.configure(font=self.f_body)
        if self.back_btn is not None:
            self.back_btn.configure(state="disabled")
        if self.skip_btn is not None:
            self.skip_btn.configure(state="disabled")
        if getattr(self, "restart_btn", None) is not None:
            self.restart_btn.configure(state="disabled")
        if self.jump_box is not None:
            self.jump_box.configure(state="disabled")
        if self.step_chip is not None:
            self.step_chip.configure(text="  RUNNING  ", bg=WARN_BG, fg=WARN)
        self._set_primary("Working...", None, False)
        self._busy_label = "Working. Watch this window, and any console it opens."
        self.status_label.configure(text=self._busy_label, fg=MUTED)
        self._spinner_start(self._busy_label)
        if step.id in DOWNLOAD_STEPS:
            self._set_primary("Cancel download", self._cancel_download, True)
        self._update_auto_buttons()
        self._log_line("Starting: " + step.title, "cmd")
        threading.Thread(target=self._work_step, args=(step,), daemon=True).start()

    def _work_step(self, step) -> None:
        session = self.session
        if session is None:
            return
        warnings = []

        def emit(line) -> None:
            text = str(line)
            if text.strip().startswith("[!]"):
                warnings.append(text.strip())
            self._thread_emit(text)

        try:
            advance = session.run_step(step, emit)
            if step.detached and not session.is_done(step):
                self.queue.put(("step_started", step.id))
            else:
                self.queue.put(("step_done", advance, "\n".join(warnings)))
        except downloads.Cancelled as error:
            self.queue.put(("download_cancelled", error.message, error.hint))
        except Stop as error:
            self.queue.put(
                ("step_failed", error.message, error.hint, getattr(error, "offer", ""))
            )
        except Exception as error:  # noqa: BLE001 - surfaced to the user, not swallowed
            self.queue.put(
                (
                    "step_failed",
                    "Unexpected error: %s" % error,
                    traceback.format_exc(),
                )
            )

    def _advance(self) -> None:
        if self.session is None:
            return
        self._cancel_job("_advance_job")
        self.index += 1
        if self.index >= len(self.session.steps):
            self.show_done()
        else:
            self._render_step()
            if self.auto_run:
                self._cancel_job("_auto_job")
                self._auto_job = self.root.after(350, self._auto_step)

    # ------------------------------------------------------- unattended running
    def _cancel_job(self, name: str) -> None:
        job = getattr(self, name, None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except (tk.TclError, ValueError):
                pass
            setattr(self, name, None)

    def _schedule_advance(self, delay: int) -> None:
        """Move on after a successful step, unless the page changed first."""
        self._cancel_job("_advance_job")
        token = self.probe_token

        def go():
            self._advance_job = None
            try:
                if (
                    self.screen == "steps"
                    and not self.busy
                    and token == self.probe_token
                ):
                    self._advance()
            except tk.TclError:
                pass

        self._advance_job = self.root.after(delay, go)

    def _set_confirm_steps(self, value: bool) -> None:
        """Tell the session whether Step.confirm needs a dialog.

        Automatic mode answers only step confirmations. Gates and method
        prompts keep asking, because they protect real decisions: the Fire OS
        build, driver installation, admin rights and tool installs.
        """
        if self.session is not None:
            self.session.ctx.confirm_steps = value

    def _update_auto_buttons(self) -> None:
        if self.runall_btn is not None:
            try:
                self.runall_btn.configure(
                    text="Pause all" if self.auto_run else "Run all"
                )
            except tk.TclError:
                pass

    def _toggle_auto_advance(self) -> None:
        wanted = bool(self.auto_var.get())
        previous = self.auto_advance
        self.settings["auto_advance"] = wanted
        if not self._save_settings():
            # The save failed: keep the old behaviour and untick the box.
            self.settings["auto_advance"] = bool(previous)
            try:
                self.auto_var.set(bool(previous))
            except tk.TclError:
                pass
            return
        self.auto_advance = wanted

    def _toggle_auto_run(self) -> None:
        if self.auto_run:
            self._pause_auto("Paused. The current step keeps running; Run all continues later.")
            return
        if self.session is None or self.screen != "steps":
            return
        self._resume_auto = False
        self.auto_run = True
        self._hide_attention()
        self._update_auto_buttons()
        if not self.busy:
            self._auto_step()

    def _pause_auto(self, note: str = "") -> None:
        self.auto_run = False
        self._resume_auto = False
        self._set_confirm_steps(False)
        self._cancel_job("_auto_job")
        self._update_auto_buttons()
        if note and self.status_label is not None:
            try:
                self.status_label.configure(text=note, fg=MUTED)
            except tk.TclError:
                pass

    def _auto_step(self) -> None:
        """Run the next step that needs no human, or stop and say why."""
        self._auto_job = None
        if (
            not self.auto_run
            or self.busy
            or self.screen != "steps"
            or self.session is None
        ):
            return
        if self.index >= len(self.session.steps):
            self.show_done()
            return
        step = self.session.steps[self.index]
        action = auto_action(step, self.session.is_done(step))
        if action == "advance":
            self._schedule_advance(200)
        elif action == "read":
            try:
                self.session.mark_done(step)
            except Stop as error:
                self._show_error(error.message, error.hint)
                return
            self._schedule_advance(200)
        elif action == "manual":
            self._needs_you(
                "This step needs something done on the device itself. Do it, "
                "then press the button below to continue automatically."
            )
        else:
            self._start_step(step)

    def _needs_you(self, note: str, title: str = "YOUR TURN") -> None:
        # An automatic run that stopped only because a person is needed gets
        # to carry on by itself once that person has done the thing.
        self._resume_auto = bool(self.auto_run)
        self.auto_run = False
        self._set_confirm_steps(False)
        self._cancel_job("_auto_job")
        self._update_auto_buttons()
        self._spinner_stop()
        if self.attention_box is not None:
            try:
                self.attention_title.configure(text=title)
                self.attention_note.configure(text=note)
                self.attention_box.grid()
            except tk.TclError:
                pass
        if self.complete_box is not None:
            try:
                self.complete_box.grid_remove()
            except tk.TclError:
                pass
        step = None
        if self.session is not None and self.index < len(self.session.steps):
            step = self.session.steps[self.index]
        label = "Run step" if step is None or self._step_needs_run(step) else "Next"
        self._set_primary(label, self._on_primary, True)
        if self.status_label is not None:
            self.status_label.configure(text=note, fg=WARN)
        self._notify_user()

    def _hide_attention(self) -> None:
        if self.attention_box is not None:
            try:
                self.attention_box.grid_remove()
            except tk.TclError:
                pass

    def _notify_user(self) -> None:
        """A bell and a taskbar flash: the run needs a person."""
        try:
            self.root.bell()
        except tk.TclError:
            pass
        if os.name != "nt":
            return
        try:
            import ctypes
            from ctypes import wintypes

            class FLASHWINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT),
                    ("hwnd", wintypes.HWND),
                    ("dwFlags", wintypes.DWORD),
                    ("uCount", wintypes.UINT),
                    ("dwTimeout", wintypes.DWORD),
                ]

            hwnd = ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2)
            info = FLASHWINFO(
                ctypes.sizeof(FLASHWINFO), hwnd, 0x0000000E, 3, 0
            )
            ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        except Exception:
            pass

    # ---------------------------------------------------------------- spinner
    def _spinner_start(self, label: str = "Working") -> None:
        self._busy_since = time.monotonic()
        self._busy_label = label
        if self.spinner is not None and self._spin_arc is not None:
            try:
                self.spinner.itemconfigure(self._spin_arc, state="normal")
            except tk.TclError:
                pass
        self._cancel_job("_spin_job")
        self._spin_tick()

    def _spin_tick(self) -> None:
        self._spin_job = None
        if not self.busy:
            return
        try:
            if self.spinner is None or not self.spinner.winfo_exists():
                return
            calm = bool(self.settings.get("reduce_motion", False))
            if not calm:
                self._spin_angle = (self._spin_angle - 18) % 360
                if self._spin_arc is not None:
                    self.spinner.itemconfigure(self._spin_arc, start=self._spin_angle)
            elapsed = int(time.monotonic() - self._busy_since)
            if self.status_label is not None and elapsed >= 1:
                self.status_label.configure(
                    text="%s  %ds" % (self._busy_label, elapsed), fg=MUTED
                )
            self._spin_job = self.root.after(450 if calm else 80, self._spin_tick)
        except tk.TclError:
            return

    def _spinner_stop(self) -> None:
        self._cancel_job("_spin_job")
        if self.spinner is not None and self._spin_arc is not None:
            try:
                self.spinner.itemconfigure(self._spin_arc, state="hidden")
            except tk.TclError:
                pass

    def _finish_launch(self, step_id: str) -> None:
        """A detached console opened: pause here until the next step verifies it."""
        self._spinner_stop()
        self.launched_step = step_id
        if self.auto_run or self._resume_auto:
            self._resume_auto = True
            self.auto_run = False
            self._update_auto_buttons()
        self._mark_complete(
            "The console is open. Finish the exploit there and wait for its root "
            "prompt, then press Next. This step stays open until the next step "
            "confirms root, so a failed exploit can be run again.",
            "CONSOLE OPENED",
        )
        if self.step_chip is not None:
            self.step_chip.configure(text="  IN PROGRESS  ", bg=WARN_BG, fg=WARN)

    def _finish_step(self, advance: bool = True, warning: str = "") -> None:
        self._spinner_stop()
        if warning:
            self.auto_run = False
            self._resume_auto = False
            self._set_confirm_steps(False)
            self._update_auto_buttons()
            self._mark_complete(
                "The step reported a warning. Read the output above, then press Next.",
                "CHECK THE OUTPUT",
            )
            self._needs_you(
                "The step finished with a warning. Read the output, check the device, "
                "then press Next or Run again.",
                title="CHECK THE OUTPUT",
            )
            return
        if self._resume_auto:
            self._resume_auto = False
            self.auto_run = True
            self._update_auto_buttons()
        self._mark_complete(
            "Step complete. Moving on..."
            if (self.auto_advance or self.auto_run)
            else "Step complete. Press Next when you are ready.",
            "STEP COMPLETE",
        )
        if self.auto_advance or self.auto_run:
            self._schedule_advance(700)

    def _mark_complete(self, note: str, title: str = "STEP COMPLETE") -> None:
        self._spinner_stop()
        self._hide_attention()
        self.busy = False
        if self.skip_btn is not None:
            self.skip_btn.configure(state="normal")
        # The back button was disabled when the step started. A finished step
        # with auto-advance off (or a rerun of an old step) must give it back.
        if self.back_btn is not None:
            self.back_btn.configure(state="normal" if self.index > 0 else "disabled")
        if getattr(self, "restart_btn", None) is not None:
            self.restart_btn.configure(state="normal")
        if self.jump_box is not None:
            self.jump_box.configure(state="readonly")
        if self.complete_box is not None:
            self.complete_title.configure(text=title)
            self.complete_note.configure(text=note)
            self.complete_box.grid()
        if self.step_chip is not None:
            self.step_chip.configure(text="  COMPLETED  ", bg=OK_BG, fg=OK)
        if self.status_label is not None:
            # The complete box already shows the full note. Keep the footer
            # label empty so it cannot be clipped between the buttons.
            self.status_label.configure(text="", fg=OK, font=self.f_body)
        self._set_primary("Next", self._on_primary, True)
        if self.primary is not None:
            self.primary.configure(style="Rebirth.Complete.TButton")

    def _show_error(self, message: str, hint: str, offer: str = "") -> None:
        """Show a stopped step with its hint and any target it offers.

        `offer` is a firmware option id a step can suggest from this failure.
        The firebreak unlock offers the erased Fire OS 6 + TWRP target when
        the default target cannot mount the active system slot. The button
        asks once more because that target erases the device.
        """
        self._spinner_stop()
        # Remember that automatic mode was on. When the person fixes the cause
        # (puts the device in the right mode, connects the cable) and presses
        # Retry, the run carries on by itself after that step succeeds.
        self._resume_auto = bool(self.auto_run or self._resume_auto)
        self.auto_run = False
        self._set_confirm_steps(False)
        self._update_auto_buttons()
        self.busy = False
        if self.queue_mode:
            self._queue_mark_failed(message)
        if self.skip_btn is not None:
            self.skip_btn.configure(state="normal")
        # A failed step must not leave Back greyed out: the person needs it to
        # return to the previous step and fix the cause.
        if self.back_btn is not None:
            self.back_btn.configure(state="normal" if self.index > 0 else "disabled")
        if getattr(self, "restart_btn", None) is not None:
            self.restart_btn.configure(state="normal")
        if self.jump_box is not None:
            self.jump_box.configure(state="readonly")
        self.error_title.configure(text=message)
        self.error_hint.configure(text=hint or "")
        for child in self.error_actions.winfo_children():
            child.destroy()
        offered = None
        if offer and not self.queue_mode and self.device is not None:
            candidate = self.device.option(offer)
            if candidate is not None and (
                self.option is None or candidate.id != self.option.id
            ):
                offered = candidate
                switch = self._small_button(
                    self.error_actions,
                    "Use %s" % offered.name,
                    lambda item=offered: self._switch_target_from_error(item),
                    tip=(
                        "Switch to the \"%s\" target and open its ready check. "
                        "That target erases the %s." % (offered.name, self.device.name)
                    ),
                )
                switch.pack(side="left", padx=(6, 0))
        step = self.session.steps[self.index] if self.session else None
        keys = STEP_SLOTS.get(getattr(step, "id", ""), ())
        slots = [slot for slot in self.slots if slot.key in keys]
        for slot in slots:
            button = self._small_button(
                self.error_actions,
                "Use local " + slot.label,
                lambda item=slot: self._pick_file(item),
            )
            button.pack(side="left", padx=(6, 0))
        if self.queue_mode:
            last = self.queue_index + 1 >= len(self.device_queue)
            skip = self._small_button(
                self.error_actions,
                "Finish queue" if last else "Skip to next device",
                self._queue_skip_failed,
            )
            skip.pack(side="left", padx=(6, 0))
        back_to_ready = self._small_button(
            self.error_actions, "Ready check", self._back_to_ready
        )
        back_to_ready.pack(side="right", padx=(0, 6))
        open_folder = self._small_button(
            self.error_actions, "Open workspace folder", self._open_workspace, "subtle"
        )
        open_folder.pack(side="right", padx=(0, 6))
        self.complete_box.grid_remove()
        self.error_box.grid()
        self._set_primary("Retry", self._on_primary, True)
        self._notify_user()
        self.status_label.configure(text="Stopped - nothing later ran.", fg=BAD, font=self.f_bold)
        if self.step_chip is not None:
            self.step_chip.configure(text="  STOPPED  ", bg=BAD_BG, fg=BAD_TEXT)

    def _step_failed(self, message: str, hint: str, offer: str = "") -> None:
        """Use a failed TWRP gate to move to the step that is really needed.

        In stock fastboot the unlock has not run. Instead of showing an error
        that tells the person to go back, clear the stale fastbrick mark and
        move the page to fastbrick now.
        """
        if (
            self.session is not None
            and self.device is not None
            and self.device.codename == "checkers"
            and 0 <= self.index < len(self.session.steps)
            and self.session.steps[self.index].id == "twrp-verify"
            and "stock fastboot" in (message or "").lower()
        ):
            try:
                note = rewind_stale_fastbrick(self.session)
            except Stop:
                note = ""
            if note:
                self._spinner_stop()
                self._hide_error()
                self._hide_attention()
                self.busy = False
                self.auto_run = False
                self._resume_auto = False
                self._set_confirm_steps(False)
                self._update_auto_buttons()
                self.index = self.session.first_pending()
                self._render_step()
                if self.status_label is not None:
                    self.status_label.configure(
                        text="Stock fastboot: moved back to fastbrick.",
                        fg=WARN,
                        font=self.f_body,
                    )
                self._log_line(note, "warn")
                return
        self._show_error(message, hint, offer)

    def _hide_error(self) -> None:
        try:
            self.error_box.grid_remove()
        except (tk.TclError, AttributeError):
            pass

    def _switch_target_from_error(self, option) -> None:
        """Accept the target a failed step offered, after one more question.

        The firebreak unlock offers the erased Fire OS 6 + TWRP target when
        TWRP cannot mount the active system slot. That target erases the
        device, so ask before leaving the failed step. The ready check for the
        new target opens next; the completed steps of the old target stay in
        its own journal.
        """
        if self.busy or self.device is None or option is None:
            return
        reason = option.detail or option.tagline or option.name
        if not messagebox.askyesno(
            "Switch target",
            "Switch to \"%s\"?\n\n%s\n\nThis erases the %s's setup and data. "
            "The ready check for the new target opens next."
            % (option.name, reason, self.device.name),
            parent=self.root,
            icon="warning",
            default="no",
        ):
            return
        self._pause_auto("")
        self._cancel_job("_advance_job")
        self._cancel_job("_auto_job")
        ui.close_log()
        self.option = option
        self.session = None
        self.index = 0
        self.launched_step = None
        self._hide_error()
        self.show_ready()

    def _back_to_ready(self) -> None:
        """Leave the step run without forgetting the journal, and recheck."""
        if self.busy:
            return
        try:
            ui.close_log()
        except Exception:
            pass
        self.session = None
        self.show_ready()

    # ------------------------------------------------------------------ output
    def _thread_emit(self, text: str) -> None:
        self.queue.put(("log", text))

    def _clear_log(self) -> None:
        if self.log is None:
            return
        try:
            self.log.configure(state="normal")
            self.log.delete("1.0", "end")
            self.log.insert(
                "end", "This step has not run yet. Its output appears here.\n", ("hint",)
            )
            self.log.configure(state="disabled")
            self.log_empty = True
        except tk.TclError:
            pass

    def _log_line(self, text: str, tag: Optional[str] = None) -> None:
        if self.log is None:
            return
        try:
            if not self.log.winfo_exists():
                return
            self.log.configure(state="normal")
            if self.log_empty:
                self.log.delete("1.0", "end")
                self.log_empty = False
            if tag is None:
                stripped = text.strip()
                if stripped.startswith("$ "):
                    tag = "cmd"
                elif stripped.startswith("[ok]"):
                    tag = "ok"
                elif stripped.startswith("[!]"):
                    tag = "warn"
                elif stripped.startswith("[RISK]"):
                    tag = "bad"
                else:
                    tag = "out"
            self.log.insert("end", text.rstrip() + "\n", (tag,))
            self.log.see("end")
            lines = int(self.log.index("end-1c").split(".")[0])
            if lines > 1200:
                self.log.delete("1.0", "400.0")
            self.log.configure(state="disabled")
        except tk.TclError:
            return

    # ------------------------------------------------------------------ done
    def show_done(self) -> None:
        if self._refuse_while_busy():
            return
        if self.screen == "done":
            return
        if self.queue_mode:
            if self.queue_transition:
                return
            self.queue_transition = True
            try:
                self._spinner_stop()
                self.auto_run = False
                self._set_confirm_steps(False)
                self._update_auto_buttons()
                self._hide_attention()
                self._queue_record_current(True, "Target reached.")
                self._queue_advance()
            finally:
                self.queue_transition = False
            return
        self._spinner_stop()
        self.auto_run = False
        self._set_confirm_steps(False)
        self._update_auto_buttons()
        self._hide_attention()
        self.screen = "done"
        self._notify_user()
        self._set_stage(4)
        if self.session is not None and not self.finished_recorded:
            try:
                self.session.record("done")
            except Stop as error:
                self._log_line("[!] " + error.message, "warn")
            self.finished_recorded = True
        title = "Unlocked."
        if self.option is not None and self.option.id in ("stock", "restore-stock"):
            title = "Back on stock."

        body, left, right = self._page(
            "Target reached",
            title,
            "Every step finished. The log below is the record of what ran.",
        )

        info = self._panel(body)
        rows = [
            ("Device", self.device.name if self.device else "-"),
            ("Target", self.option.name if self.option else "-"),
            ("Steps", "%d" % (len(self.session.steps) if self.session else 0)),
            (
                "Log",
                os.path.join(
                    self.assets, "logs", (self.device.codename if self.device else "rebirth") + ".log"
                ),
            ),
        ]
        for label, value in rows:
            row = tk.Frame(info, bg=PANEL)
            row.pack(fill="x", pady=3)
            tk.Label(
                row, text=label.upper(), bg=PANEL, fg=SUBTLE, font=self.f_tag, width=7, anchor="w"
            ).pack(side="left")
            value_label = tk.Label(
                row,
                text=value,
                bg=PANEL,
                fg=TEXT if label != "Log" else MUTED,
                font=self.f_body if label != "Log" else self.f_mono,
                wraplength=460,
                justify="left",
                anchor="w",
            )
            value_label.pack(side="left", fill="x", expand=True)
            self._fit_wrap(value_label, row, reserve=64, floor=140)

        self._subhead(body, "What now")
        notes = NEXT_STEPS.get(
            (self.device.codename if self.device else "", self.option.id if self.option else ""),
            [],
        )
        for note in notes:
            bullet = tk.Frame(body, bg=BG)
            bullet.pack(fill="x", pady=3)
            tk.Label(bullet, text="\u2022", bg=BG, fg=ACCENT, font=self.f_bold).pack(
                side="left", anchor="n"
            )
            bullet_text = tk.Label(
                bullet,
                text=note,
                bg=BG,
                fg=MUTED,
                font=self.f_body,
                wraplength=460,
                justify="left",
                anchor="w",
            )
            bullet_text.pack(side="left", fill="x", expand=True, padx=(8, 0))
            self._fit_wrap(bullet_text, bullet, reserve=24, floor=140)
        if self.device is not None:
            for note in self.device.notes:
                bullet = tk.Frame(body, bg=BG)
                bullet.pack(fill="x", pady=3)
                tk.Label(bullet, text="\u2022", bg=BG, fg=DIM, font=self.f_bold).pack(
                    side="left", anchor="n"
                )
                bullet_note = tk.Label(
                    bullet,
                    text=note,
                    bg=BG,
                    fg=SUBTLE,
                    font=self.f_small,
                    wraplength=460,
                    justify="left",
                    anchor="w",
                )
                bullet_note.pack(side="left", fill="x", expand=True, padx=(8, 0))
                self._fit_wrap(bullet_note, bullet, reserve=24, floor=140)
        # A postmarketOS Dot gets its address from DHCP, so show the Wi-Fi
        # helper right here on the finished screen as well as on the welcome
        # screen. The button finds the Dot and opens the IP and URL dialog.
        if (
            self.device is not None
            and self.device.codename == "biscuit"
            and self.option is not None
            and self.option.id in ("postmarketos", "postmarketos-reinstall")
        ):
            self._small_button(
                body,
                "Find my Dot on Wi-Fi",
                self._find_dot,
                "ghost",
                tip=(
                    "Search your Wi-Fi network for the Dot's settings page "
                    "on port 8080 and show its IP address and URL."
                ),
            ).pack(anchor="w", pady=(10, 0))

        log_button = self._button(
            left, "View log", self._open_log, "ghost", tip="Open the run log file."
        )
        log_button.pack(side="left")
        folder = self._button(
            left,
            "Open folder",
            self._open_workspace,
            "subtle",
            tip="Open the workspace folder in Explorer.",
        )
        folder.pack(side="left", padx=(8, 0))
        diagnostics_button = self._button(
            left,
            "Save diagnostics",
            self._save_diagnostics,
            "subtle",
            tip="Zip the logs and the device journal for a bug report.",
        )
        diagnostics_button.pack(side="left", padx=(8, 0))
        steps_again = self._button(
            right,
            "Go to steps",
            self._open_steps_from_done,
            "primary",
            tip=(
                "Open the step screen again. Use Go to step to pick any step, "
                "then Run again to repeat it."
            ),
        )
        steps_again.pack(side="right")
        again = self._button(
            right,
            "Start over",
            lambda: self._reset_target(False),
            "ghost",
            tip=(
                "Forget completed steps for this target and go back to the "
                "ready check, so step 1 can run again."
            ),
        )
        again.pack(side="right", padx=(0, 8))
        self._update_rail()
        try:
            ui.close_log()
        except Exception:
            pass

    def _save_diagnostics(self) -> None:
        if self.diagnostics_busy:
            return
        self.diagnostics_busy = True
        if self.diagnostics_link is not None:
            try:
                self.diagnostics_link.configure(text="Building diagnostics...", fg=ACCENT)
            except tk.TclError:
                pass

        def work():
            try:
                bundle = diagnostics.create_bundle(
                    assets=self.assets,
                    state_path=self.state.path if self.state is not None else None,
                )
            except Exception as error:  # noqa: BLE001 - shown in a dialog
                self.queue.put(("diagnostics", None, str(error)))
            else:
                self.queue.put(("diagnostics", bundle, ""))

        threading.Thread(target=work, daemon=True).start()

    def _find_dot(self) -> None:
        """Search the local Wi-Fi network for a postmarketOS Echo Dot.

        The scan takes a few seconds, so it runs in a background thread and
        sends the result through the normal UI queue. While it runs the
        button label changes, and a second click does nothing.
        """
        if self.finddot_busy:
            return
        self.finddot_busy = True
        link = self.finddot_link
        if link is not None:
            try:
                link.configure(text="Searching Wi-Fi...")
            except tk.TclError:
                link = None
                self.finddot_link = None

        def work():
            try:
                found = finddot.find_dots()
            except Exception as error:  # noqa: BLE001 - shown in a dialog
                self.queue.put(("finddot", None, str(error)))
            else:
                self.queue.put(("finddot", found, ""))

        threading.Thread(target=work, daemon=True).start()

    def _find_dot_ready(self, found, error) -> None:
        """Show the found Echo Dot address, or explain what to check."""
        self.finddot_busy = False
        link = self.finddot_link
        if link is not None:
            try:
                link.configure(text="Find my Dot on Wi-Fi")
            except tk.TclError:
                self.finddot_link = None
        if error:
            messagebox.showerror(
                "Rebirth",
                "Could not search the local network:\n\n%s" % error,
                parent=self.root,
            )
            return
        found = list(found or [])

        window = tk.Toplevel(self.root)
        window.title("Rebirth - find my Dot on Wi-Fi")
        window.configure(bg=BG)
        self._place_dialog(window, 640, 460 if found else 360)
        window.transient(self.root)

        tk.Label(
            window, text="FIND MY DOT ON WI-FI", bg=BG, fg=ACCENT, font=self.f_tag
        ).pack(anchor="w", padx=24, pady=(22, 2))
        if found:
            count = "%d Echo Dot%s found" % (
                len(found),
                "" if len(found) == 1 else "s",
            )
        else:
            count = "No Echo Dot found"
        tk.Label(
            window,
            text=count,
            bg=BG,
            fg=TEXT,
            font=self.f_h2,
            justify="left",
            wraplength=592,
        ).pack(anchor="w", padx=24)
        blurb = (
            "Open the settings URL in your browser. Use plain HTTP, not HTTPS."
            if found
            else (
                "Rebirth scanned this computer's Wi-Fi network for the Dot's "
                "settings page on port 8080. Check that the Dot finished setup "
                "and joined the same Wi-Fi as this computer, then scan again."
            )
        )
        tk.Label(
            window,
            text=blurb,
            bg=BG,
            fg=MUTED,
            font=self.f_small,
            justify="left",
            wraplength=592,
        ).pack(anchor="w", padx=24, pady=(4, 10))

        footer = tk.Frame(window, bg=BG)
        footer.pack(side="bottom", fill="x", padx=24, pady=(8, 20))
        self._button(
            footer,
            "Close",
            window.destroy,
            "ghost",
            tip="Close this window. The Dot keeps running.",
        ).pack(side="right")
        self._button(
            footer,
            "Scan again",
            lambda: (window.destroy(), self._find_dot()),
            "ghost",
            tip="Search the local network again for the Dot settings page.",
        ).pack(side="right", padx=(0, 8))

        if not found:
            return
        body = tk.Frame(window, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        for entry in found:
            card = tk.Frame(
                body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER
            )
            card.pack(fill="x", pady=(0, 8))
            inner = tk.Frame(card, bg=PANEL)
            inner.pack(fill="x", padx=16, pady=12)
            rows = (
                ("IP ADDRESS", entry.get("ip", "")),
                ("SETTINGS URL", entry.get("url", "")),
            )
            for label, value in rows:
                row = tk.Frame(inner, bg=PANEL)
                row.pack(fill="x", pady=2)
                tk.Label(
                    row,
                    text=label,
                    bg=PANEL,
                    fg=SUBTLE,
                    font=self.f_tag,
                    width=12,
                    anchor="w",
                ).pack(side="left")
                is_url = label == "SETTINGS URL"
                value_label = tk.Label(
                    row,
                    text=value,
                    bg=PANEL,
                    fg=LINK if is_url else TEXT,
                    font=self.f_body,
                    justify="left",
                    anchor="w",
                    cursor="hand2" if is_url else "",
                    wraplength=400,
                )
                value_label.pack(side="left", fill="x", expand=True)
                if is_url:
                    # The URL is plain HTTP on the local network; the click
                    # handler opens it in the system browser and the tooltip
                    # says what the page is for.
                    value_label.bind(
                        "<Button-1>",
                        lambda event, url=value: webbrowser.open(url),
                    )
                    Tooltip(
                        value_label,
                        "Open the Dot's postmarketOS settings page in your browser.",
                    )
            url = entry.get("url", "")
            if url:
                self._small_button(
                    inner,
                    "Open settings page",
                    lambda target=url: webbrowser.open(target),
                    "primary",
                    tip=(
                        "Open %s in your browser. Use plain HTTP, not HTTPS."
                        % url
                    ),
                ).pack(anchor="w", pady=(10, 0))

    def _show_recovery(self) -> None:
        """Open the read-only recovery report, scanning in the background."""
        if self.recovery_busy:
            return
        self.recovery_busy = True
        if self.recovery_link is not None:
            try:
                self.recovery_link.configure(text="Reading USB and journal...", fg=ACCENT)
            except tk.TclError:
                pass

        def work():
            try:
                report = recovery.build_report(
                    state_path=self.state.path if self.state is not None else None
                )
            except Exception as error:  # noqa: BLE001 - shown in a dialog
                self.queue.put(("recovery", None, str(error)))
            else:
                self.queue.put(("recovery", report, ""))

        threading.Thread(target=work, daemon=True).start()

    def _recovery_ready(self, report, error) -> None:
        self.recovery_busy = False
        if self.recovery_link is not None:
            try:
                self.recovery_link.configure(text="Recovery guide", fg=MUTED)
            except tk.TclError:
                pass
        if report is None or error:
            messagebox.showerror(
                "Rebirth",
                "Could not build the recovery guide:\n\n%s" % (error or "unknown error"),
                parent=self.root,
            )
            return
        text = self._text_dialog(
            "Rebirth - recovery guide",
            "RECOVERY GUIDE",
            "Read-only: nothing on the device or in the journal was changed.",
            "Rebirth read USB, adb and fastboot, then the last saved journal step. "
            "Use the numbered instructions at the bottom.",
            820,
            700,
        )
        text.tag_configure("head", foreground=TEXT, font=self.f_medium_bold, spacing1=10)
        text.tag_configure("plain", foreground=MUTED, font=self.f_small)
        text.tag_configure("warn", foreground=WARN, font=self.f_small_bold)
        for line in recovery.report_lines(report):
            if line in ("WHAT REBIRTH SEES", "LAST SAVED RUN", "WHAT TO DO NOW"):
                text.insert("end", line + "\n", ("head",))
            elif line.startswith("READ-ONLY:"):
                text.insert("end", line + "\n", ("warn",))
            else:
                text.insert("end", line + "\n", ("plain",))
        text.configure(state="disabled")

    def _diagnostics_ready(self, bundle, error) -> None:
        self.diagnostics_busy = False
        if self.diagnostics_link is not None:
            try:
                self.diagnostics_link.configure(text="Diagnostics bundle", fg=MUTED)
            except tk.TclError:
                pass
        if bundle is None or error:
            messagebox.showerror(
                "Rebirth",
                "Could not build the diagnostics bundle:\n\n%s" % (error or "unknown error"),
                parent=self.root,
            )
            return
        messagebox.showinfo(
            "Diagnostics bundle",
            "Saved to:\n\n%s\n\n%s\n\nThe folder will open now. Review the ZIP "
            "before attaching it anywhere: the logs contain device serials and "
            "your user name." % (bundle.path, diagnostics.human_size(bundle.size)),
            parent=self.root,
        )
        self._open_path(os.path.dirname(bundle.path))

    def _open_log(self) -> None:
        if self.device is None:
            return
        path = os.path.join(self.assets, "logs", self.device.codename + ".log")
        if os.path.isfile(path):
            self._open_path(path)
        else:
            messagebox.showinfo("Rebirth", "No log file exists yet for this device.")

    def _start_over(self) -> None:
        if self._refuse_while_busy():
            return
        if self.session is not None:
            try:
                ui.close_log()
            except Exception:
                pass
        self.session = None
        self.device = None
        self.option = None
        self.files = {}
        self.build_text = ""
        self.index = 0
        self.device_queue = DeviceQueue()
        self.queue_mode = False
        self.queue_index = 0
        self.queue_serial = ""
        self.queue_transition = False
        self.show_welcome()

    def _set_window_icon(self) -> None:
        """Give the window the phoenix icon, on the taskbar and in the title bar.

        ``iconphoto`` works everywhere; Windows also takes the multi-size .ico
        through ``iconbitmap``, which is what Explorer and the taskbar use. A
        missing or unreadable asset leaves Tk's default icon in place.
        """
        try:
            png = asset_path("icon.png")
            ico = asset_path("icon.ico")
            if os.path.exists(png):
                # Tk drops images that have no Python reference left.
                self.icon_image = tk.PhotoImage(file=png)
                self.root.iconphoto(True, self.icon_image)
            if os.name == "nt" and os.path.exists(ico):
                self.root.iconbitmap(default=ico)
        except (tk.TclError, OSError):
            pass

    # ------------------------------------------------------------------ dialogs
    def _text_dialog(self, title, kicker, heading, blurb, width, height):
        window = tk.Toplevel(self.root)
        window.title(title)
        window.configure(bg=BG)
        self._place_dialog(window, width, height)
        window.transient(self.root)
        tk.Label(
            window, text=kicker, bg=BG, fg=ACCENT, font=self.f_tag
        ).pack(anchor="w", padx=24, pady=(22, 2))
        if heading:
            tk.Label(
                window,
                text=heading,
                bg=BG,
                fg=TEXT,
                font=self.f_h2,
                justify="left",
                wraplength=width - 48,
            ).pack(anchor="w", padx=24)
        if blurb:
            tk.Label(
                window,
                text=blurb,
                bg=BG,
                fg=MUTED if heading else TEXT,
                font=self.f_small if heading else self.f_body,
                wraplength=width - 48,
                justify="left",
            ).pack(anchor="w", padx=24, pady=(4, 10))
        dialog_footer = tk.Frame(window, bg=BG)
        dialog_footer.pack(side="bottom", fill="x", padx=24, pady=(8, 20))
        self._button(dialog_footer, "Close", window.destroy, "ghost").pack(side="right")
        text = tk.Text(
            window,
            wrap="word",
            bg=PANEL,
            fg=TEXT,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=18,
            pady=14,
            font=self.f_body,
            spacing3=8,
        )
        scroll = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True, padx=(24, 0), pady=(0, 20))
        scroll.pack(side="right", fill="y", padx=(0, 18), pady=(0, 20))
        return text

    def _show_plan(self) -> None:
        if self.session is None:
            return
        text = self._text_dialog(
            "Rebirth - the whole plan",
            "THE WHOLE PLAN",
            "%s  -  %s" % (self.device.name, self.option.name),
            "Read-only. Use Next in the main window to move through it.",
            760,
            640,
        )
        text.tag_configure("done", foreground=OK)
        text.tag_configure("next", foreground=ACCENT)
        text.tag_configure("pending", foreground=MUTED)
        text.tag_configure("head", font=self.f_bold)
        for number, step in enumerate(self.session.steps, 1):
            if self.session.is_done(step):
                mark, tag = "DONE", "done"
            elif number - 1 == self.index:
                mark, tag = "NEXT", "next"
            else:
                mark, tag = "    ", "pending"
            text.insert("end", "%s  %d. %s\n" % (mark, number, step.title), (tag, "head"))
            if step.what:
                text.insert("end", "      " + step.what + "\n", ("pending",))
        text.configure(state="disabled")

    def _show_sources(self) -> None:
        text = self._text_dialog(
            "Rebirth - sources and credits",
            "SOURCES & CREDITS",
            "",
            "Rebirth orchestrates other people's exploits. It does not contain or "
            "repackage their code.",
            760,
            600,
        )
        Tooltip(
            text,
            "Click a name to open the link in your browser. Click an address "
            "to copy the whole address at once.",
        )
        text.tag_configure("head", foreground=TEXT, font=self.f_medium_bold, spacing1=10)
        text.tag_configure("plain", foreground=MUTED, font=self.f_small)
        link = 0

        # An xdaforums address is wider than this panel, and word wrap then
        # breaks it in the middle of a path segment and leaves one stray
        # character on a line of its own. Measure the real font once and split
        # each address at "/" boundaries, so every line is a whole piece of it.
        text.update_idletasks()
        panel_width = text.winfo_width()
        if panel_width <= 1:  # not mapped yet: use the width 760 - chrome
            panel_width = 700
        url_budget = max(240, panel_width - 44)
        url_font = tkfont.Font(font=self.f_small)
        # The whole address for each printed block, keyed by the tag that marks
        # that block. The lines on screen have breaks that are not part of the
        # address, so a copy must come from here and never from the screen text.
        full_urls: Dict[str, str] = {}

        def url_lines(url: str) -> List[str]:
            """Split one URL into lines that fit the panel, at "/" or "-".

            The last "/" that still fits wins, so an address usually breaks
            after its host (``https://xdaforums.com/t/``) and keeps the path in
            one piece. Only a path that is too long on its own is cut, and then
            at a "-" where it reads as a break, never in the middle of a word.
            """
            pieces: List[str] = []
            rest = url
            while url_font.measure(rest) > url_budget and len(rest) > 1:
                # Longest prefix that still fits the panel.
                low, high = 1, len(rest) - 1
                while low < high:
                    middle = (low + high + 1) // 2
                    if url_font.measure(rest[:middle]) <= url_budget:
                        low = middle
                    else:
                        high = middle - 1
                cut = rest.rfind("/", 0, low + 1)
                if cut < 8:  # no usable slash: try a dash before a hard cut
                    cut = rest.rfind("-", 0, low + 1)
                if cut < 8:
                    cut = low - 1  # one unbroken token: cut where it fits
                pieces.append(rest[: cut + 1])
                rest = rest[cut + 1 :]
            if rest:
                pieces.append(rest)
            return pieces

        def _muted(tag_name: str) -> None:
            """Put an address block back to its usual colour."""
            try:
                text.tag_configure(tag_name, foreground=MUTED)
            except tk.TclError:  # the dialog was closed before the timer ran
                pass

        def copy_url(url: str, tag_name: str) -> None:
            """Copy a whole address, then flash its block green to confirm.

            The clipboard gets the stored address, not the wrapped lines, so a
            paste gives a URL that still works.
            """
            try:
                text.clipboard_clear()
                text.clipboard_append(url)
            except tk.TclError:
                return
            try:
                text.tag_configure(tag_name, foreground=OK)
                text.after(1200, lambda: _muted(tag_name))
            except tk.TclError:
                pass

        def on_copy(event=None):
            """Copy a selection; a selection inside one address stays whole."""
            try:
                first = text.index("sel.first")
                last = text.index("sel.last")
            except tk.TclError:
                return None
            for tag_name, url in full_urls.items():
                span = text.tag_ranges(tag_name)
                # A tag can cover more than one run; check each run in turn.
                for index in range(0, len(span) - 1, 2):
                    start, end = str(span[index]), str(span[index + 1])
                    if text.compare(first, ">=", start) and text.compare(last, "<=", end):
                        text.clipboard_clear()
                        text.clipboard_append(url)
                        return "break"
            return None

        def add_link(label: str, url: str) -> None:
            """A clickable label in this dialog, with the URL printed under it.

            The address wraps at "/" so it reads well, but those breaks are for
            the eye only: clicking an address copies the whole URL, and a
            selection inside it copies the whole URL too.
            """
            nonlocal link
            link += 1
            tag = "link%d" % link
            block = "address%d" % link
            full_urls[block] = url
            text.tag_configure(tag, foreground=LINK, underline=True, font=self.f_small)
            text.tag_configure(block, foreground=MUTED, font=self.f_small)
            text.insert("end", "  " + label + "\n", (tag,))
            for piece in url_lines(url):
                text.insert("end", "  " + piece + "\n", ("plain", block))
            text.tag_bind(
                tag, "<Button-1>", lambda event, target=url: webbrowser.open(target)
            )
            text.tag_bind(tag, "<Enter>", lambda event: text.configure(cursor="hand2"))
            text.tag_bind(tag, "<Leave>", lambda event: text.configure(cursor=""))
            text.tag_bind(
                block,
                "<Button-1>",
                lambda event, target=url, name=block: copy_url(target, name),
            )
            text.tag_bind(block, "<Enter>", lambda event: text.configure(cursor="hand2"))
            text.tag_bind(block, "<Leave>", lambda event: text.configure(cursor=""))

        text.insert("end", "About\n", ("head",))
        text.insert(
            "end",
            "Rebirth %s - MIT licensed. The tools it drives keep their own "
            "licences, listed below.\n" % __version__,
            ("plain",),
        )
        # The plain-language disclaimer. The README has the full text; this is
        # the copy a user of the packaged .exe actually sees, so it names the
        # one thing that matters most: the exploits are not the author's work.
        text.insert("end", "What this is, and what you accept\n", ("head",))
        text.insert(
            "end",
            "Rebirth puts other people's open-source tools in one app. The "
            "exploits, jailbreaks and recovery tools are their authors' work, "
            "not the Rebirth author's, and they keep their own licences.\n"
            "Rebirth comes as is, with no warranty. Use it at your own risk: "
            "the author accepts no liability for a bricked or damaged device, "
            "lost data, a voided warranty or any other loss. Read \"Who made "
            "this, and what you accept by using it\" in README.md.\n",
            ("plain",),
        )
        for device in all_devices():
            text.insert("end", device.name + "\n", ("head",))
            for label, url in device.sources:
                add_link(label, url)
        text.insert("end", "Support Rebirth\n", ("head",))
        add_link("Buy Me a Coffee", "https://buymeacoffee.com/einnovoeg")
        text.insert(
            "end",
            "\nRebirth is not affiliated with or endorsed by Amazon. Amazon, Echo, Echo "
            "Dot, Echo Show, Kindle, Fire, Fire TV and Alexa are trademarks of "
            "Amazon.com, Inc. or its affiliates.\n",
            ("plain",),
        )
        # Copy with the keyboard too, so a selection that spans an address
        # still lands on the clipboard as one usable URL.
        text.bind("<<Copy>>", on_copy)
        text.bind("<Control-c>", on_copy)
        text.configure(state="disabled")

    # ------------------------------------------------------------------ async I/O
    def _auto_scan(self) -> None:
        """Poll USB on every screen so the mode bar stays current.

        The scan runs in a worker thread, so it does not block the window.
        It pauses while a step is using adb or fastboot, then updates the mode
        bar as soon as the command finishes.
        """
        try:
            if self.root.winfo_exists():
                if (
                    self.settings.get("auto_scan", True)
                    and not self.scanning
                    and not self.closing
                    and not self.busy
                ):
                    # Run in the background without redrawing the page first.
                    # The result handler redraws only when the USB data changes.
                    self._scan(silent=True)
        except tk.TclError:
            return
        try:
            if self.root.winfo_exists():
                self.root.after(4000, self._auto_scan)
        except tk.TclError:
            pass

    def _scan(self, silent: bool = False) -> None:
        """Scan USB in a worker thread.

        A manual scan updates the status line at once. A silent background
        poll leaves every widget alone until the result differs from the
        current USB state, so the welcome list does not blink every 4 seconds.
        """
        self.scanning = True
        if not silent:
            self._refresh_scan_label()

        def work():
            try:
                found = detect.detect()
            except Exception:
                found = []
            names = set()
            serials: Dict[str, List[str]] = {}
            infos: List[dict] = []
            for item in found:
                # Only USB-attached Amazon devices belong in the connected lists.
                if getattr(item, "wireless", False) or not detect.is_amazon_detected(item):
                    continue
                device = item.device
                codename = device.codename if device is not None else ""
                if codename:
                    names.add(codename)
                if device is not None and item.kind in ("adb", "fastboot"):
                    text = (item.serial or "").strip()
                    if text:
                        bucket = serials.setdefault(codename, [])
                        if text.upper() not in {value.upper() for value in bucket}:
                            bucket.append(text)
                infos.append({
                    "codename": codename,
                    "device": codename,
                    "name": device.name if device is not None else (item.name or item.label()),
                    "kind": item.kind,
                    "mode": item.mode or item.kind,
                    "serial": item.serial,
                    "model": item.model,
                    "build": item.build,
                    "fire_os": item.fire_os,
                    "vid_pid": item.vid_pid,
                    "detail": item.detail,
                    "state": item.state,
                    "recovery_name": item.recovery_name,
                    "wireless": bool(getattr(item, "wireless", False)),
                })
            self.queue.put(("detected", names, serials, infos, silent))

        threading.Thread(target=work, daemon=True).start()

    def _pump(self) -> None:
        try:
            while True:
                message = self.queue.get_nowait()
                try:
                    self._handle(message)
                except tk.TclError:
                    pass
                except Exception:
                    self._crash(traceback.format_exc())
        except queue.Empty:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(60, self._pump)
        except tk.TclError:
            pass

    def _handle(self, message) -> None:
        kind = message[0]
        if kind == "log":
            self._log_line(message[1])
        elif kind == "detected":
            self.scanning = False
            names = message[1]
            serials = message[2] if len(message) > 2 else {}
            infos = message[3] if len(message) > 3 else []
            silent = bool(message[4]) if len(message) > 4 else False
            new_usb = names != self.detected or infos != self.detected_items
            changed = new_usb or serials != self.serials
            self.detected = names
            self.serials = serials
            self.detected_items = infos
            if changed or not silent:
                self._update_detection_ui()
            if new_usb and self.screen == "welcome":
                self._scroll_welcome_top()
            if self.screen == "ready" and (changed or not silent):
                self._update_device_choice_ui()
                self._update_identity()
                self._refresh_begin()
        elif kind == "build":
            if self.screen == "ready" and message[1] is not None:
                if not self.build_var.get().strip():
                    self.build_var.set(str(message[1]))
            elif (
                self.screen == "ready"
                and self.firmware_label is not None
                and not self.build_var.get().strip()
            ):
                self.firmware_label.configure(
                    text=(
                        "Could not read the build over adb. Find it under Settings > "
                        "Device Options > About, or type it above."
                    ),
                    fg=MUTED,
                )
        elif kind == "installed":
            if self.screen == "ready":
                self.show_ready()
        elif kind == "fetch_log":
            if self.screen == "ready" and self.fetch_label is not None:
                line = str(message[1]).strip()
                if line:
                    self.fetch_label.configure(text=line, fg=MUTED)
        elif kind == "fetch_done":
            self.fetching = False
            _key, path, problem = message[1], message[2], message[3]
            if problem:
                if self.fetch_label is not None:
                    self.fetch_label.configure(text="", fg=MUTED)
                messagebox.showerror("Download failed", problem, parent=self.root)
            else:
                name = os.path.basename(path) if path else "the file"
                if self.screen == "ready":
                    self.show_ready()
                    if self.fetch_label is not None:
                        self.fetch_label.configure(
                            text="Downloaded %s. The step will verify it again." % name,
                            fg=OK,
                        )
        elif kind == "step_started":
            self._finish_launch(message[1])
        elif kind == "step_done":
            self._finish_step(
                bool(message[1]) if len(message) > 1 else True,
                message[2] if len(message) > 2 else "",
            )
        elif kind == "step_already":
            _, token, note = message
            self._step_already(token, note)
        elif kind == "step_failed":
            self._step_failed(
                message[1], message[2], message[3] if len(message) > 3 else ""
            )
        elif kind == "diagnostics":
            self._diagnostics_ready(message[1], message[2])
        elif kind == "recovery":
            self._recovery_ready(message[1], message[2])
        elif kind == "finddot":
            self._find_dot_ready(message[1], message[2])
        elif kind == "download_cancelled":
            self._spinner_stop()
            self.auto_run = False
            self._set_confirm_steps(False)
            self._update_auto_buttons()
            self.busy = False
            self._log_line(
                "Cancelled. The partial download is kept and resumes next time.", "warn"
            )
            self._render_step()
            if self.status_label is not None:
                self.status_label.configure(
                    text="Cancelled. The partial file resumes next time.", fg=MUTED
                )
            if self.step_chip is not None:
                self.step_chip.configure(text="  CANCELLED  ", bg=WARN_BG, fg=WARN)
        elif kind == "ask":
            _, prompt, default, box, event = message
            self._handle_ask(prompt, default, box, event)
        elif kind == "confirm":
            _, prompt, default, box, event = message
            self._handle_confirm(prompt, default, box, event)

    def _handle_ask(self, prompt, default, box, event) -> None:
        value = simpledialog.askstring(
            "Rebirth needs one answer",
            prompt,
            initialvalue=default or "",
            parent=self.root,
        )
        if value is None:
            value = default or ""
        elif not value.strip() and default is not None:
            value = default
        box["value"] = value.strip() if isinstance(value, str) else value
        event.set()

    def _handle_confirm(self, prompt, default, box, event) -> None:
        answer = messagebox.askyesno(
            "Rebirth",
            prompt,
            parent=self.root,
            icon="warning" if not default else "question",
            default="yes" if default else "no",
        )
        box["value"] = bool(answer)
        event.set()

    def _crash(self, text: str) -> None:
        """Write an unexpected error to logs/gui.log."""
        _write_crash_log(self.assets, text)

    def _tk_error(self, exc_type, exc_value, tb) -> None:
        """Log a Tk callback error and show it instead of failing silently."""
        text = "".join(traceback.format_exception(exc_type, exc_value, tb))
        path = _write_crash_log(self.assets, "Tk callback error:\n" + text)
        detail = (str(exc_value) or exc_type.__name__).strip().splitlines()
        try:
            messagebox.showerror(
                "Rebirth hit an error",
                "Something went wrong in the app window. It was saved to:\n%s"
                "\n\nThe app is still open. Restart it before you run more steps."
                "\n\n%s" % (path, detail[-1][:300] if detail else exc_type.__name__),
                parent=self.root,
            )
        except Exception:
            pass

    def _queue_prompt(self, kind, prompt, default):
        if self.closing:
            return default
        event = threading.Event()
        box = {}
        self.pending_asks.append((event, box, default))
        self.queue.put((kind, prompt, default, box, event))
        event.wait()
        return box.get("value", default)

    def _ask(self, prompt, default=None):
        return self._queue_prompt("ask", prompt, default or "")

    def _confirm(self, prompt, default=False):
        return bool(self._queue_prompt("confirm", prompt, bool(default)))

    def _on_close(self) -> None:
        if self.busy and not self.closing and self.settings.get("confirm_close", True):
            if not messagebox.askyesno(
                "Rebirth",
                "A step is still running. Closing this window will not stop a console step "
                "that is already open, and interrupting a boot-chain write can brick the "
                "device.\n\nClose anyway?",
                parent=self.root,
                icon="warning",
                default="no",
            ):
                return
        self.closing = True
        self._cancel_job("_advance_job")
        self._cancel_job("_auto_job")
        self._cancel_job("_spin_job")
        self.cancel_event.set()
        for event, box, default in list(self.pending_asks):
            box["value"] = default
            event.set()
        self.pending_asks = []
        try:
            ui.close_log()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        try:
            self.root.mainloop()
        finally:
            ui.set_output(None)
            ui.set_prompts(None, None)


# --------------------------------------------------------------------------- launch
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rebirth-gui",
        description="Rebirth desktop app: a guided Amazon device unlock tool.",
    )
    parser.add_argument(
        "--device", default=None, help="device codename; see `rebirth list`"
    )
    parser.add_argument("--option", default=None, help="firmware option id")
    parser.add_argument("--assets", default=None, help="override the asset folder")
    args = parser.parse_args(argv)
    _write_crash_log(
        args.assets or default_assets(),
        "Started Rebirth %s  (%s)" % (__version__, sys.executable),
    )

    # Keep unexpected errors from background threads and the interpreter in a
    # file. Windowed builds have no terminal, and PyInstaller's own crash dialog
    # hides where the error came from.
    def log_error(prefix: str, exc_type, exc_value, tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, tb))
        _write_crash_log(args.assets or default_assets(), prefix + "\n" + text)

    threading.excepthook = lambda hook_args: log_error(
        "Background thread error:",
        hook_args.exc_type,
        hook_args.exc_value,
        hook_args.exc_traceback,
    )

    def sys_error(exc_type, exc_value, tb) -> None:
        log_error("Unhandled error:", exc_type, exc_value, tb)
        try:
            messagebox.showerror(
                "Rebirth hit an error",
                "The app stopped because of an unexpected error. The details were "
                "saved in the logs folder (gui.log).",
            )
        except Exception:
            pass

    sys.excepthook = sys_error

    if tk is None:
        if sys.stderr is not None:
            print(
                "Rebirth's desktop app needs tkinter, which this Python does not include.\n"
                "Install Python from python.org (tkinter is part of it), or use the "
                "terminal app: %s"
                % ("py -3 -m rebirth" if os.name == "nt" else "python3 -m rebirth"),
                file=sys.stderr,
            )
        return 1

    device = resolve(args.device) if args.device else None
    option = device.option(args.option) if device and args.option else None

    try:
        app = RebirthApp(device=device, option=option, assets=args.assets)
    except tk.TclError as error:
        if sys.stderr is not None:
            print(
                "Could not open a window: %s\nOn Linux, install python3-tk and run "
                "with a graphical session." % error,
                file=sys.stderr,
            )
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
