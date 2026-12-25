"""Every boot mode either Echo can be in, and how to reach it.

The most common dead end is not a missing tool: it is the device sitting in the
wrong mode, or the user looking for a developer setting that does not exist.
This module is the single source for that knowledge. `rebirth modes <device>`
prints it, both plans embed it as a step, and the docs quote it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .catalog import Device


@dataclass(frozen=True)
class BootMode:
    id: str
    name: str
    stage: str
    keys: str
    screen: str
    usb: str
    used_for: str
    note: str = ""


CHECKERS_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot)",
        stage="before the unlock",
        keys="Nothing: plug the power adapter in.",
        screen="The Fire OS home screen.",
        usb="1949:* for a moment at boot; no adb interface.",
        used_for=(
            "Reading the build number by hand: Settings > Device Options > "
            "About > Device Software Version."
        ),
        note=(
            "Fire OS on this model has no Developer Options, no USB debugging "
            "and no adb. No setting turns one on. Guides that begin with "
            "'enable USB debugging' are for a different device."
        ),
    ),
    BootMode(
        id="fastboot",
        name="Fastboot (stock bootloader)",
        stage="before the unlock - the only way in",
        keys=(
            "Unplug power. Hold MUTE + VOL- + VOL+ together, all three. Plug "
            "the power adapter back in and keep holding."
        ),
        screen="=> FASTBOOT mode... appears on the screen.",
        usb="0bb4:0c01",
        used_for="fastbrick: the bootrom handshake, the LK patch and TWRP.",
        note=(
            "Let go only after that text appears, then connect micro-USB. The "
            "keys are the microphone-off button plus both volume keys; the "
            "power button is not part of it."
        ),
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Unplug power, hold VOLUME UP only, plug power in, release when the screen changes.",
        screen="The TWRP recovery screen.",
        usb="adb in recovery",
        used_for="Flashing boot-root, LineageOS, MindTheGapps or an Amazon OTA.",
    ),
    BootMode(
        id="hacked-fastboot",
        name="Hacked fastboot (kaeru)",
        stage="after the unlock",
        keys="Unplug power, hold VOLUME DOWN only, plug power in, release when the screen changes.",
        screen="The bootloader screen, now with kaeru in place.",
        usb="0bb4:0c01",
        used_for="`fastboot oem flags 61`, `fastboot flash boot boot-root.img`, `fastboot flash boot`.",
    ),
    BootMode(
        id="usbdl",
        name="Pwned USBDL (preloader)",
        stage="after the unlock - recovery only",
        keys="Hold MUTE + VOLUME DOWN, then apply power with micro-USB already connected.",
        screen="Nothing; the screen stays dark.",
        usb="0e8d:0003 or 0e8d:2000",
        used_for=(
            "The last-resort door if a later flash goes wrong: amonet's insecure "
            "preloader, reachable with mtkclient."
        ),
        note=(
            "Do not write LK, TEE1 or the preloader from here. amonet lives in "
            "those, and losing them loses the unlock."
        ),
    ),
)

# crown and cronos reach their bootloaders the same way the Show 5 does: the
# microphone-mute button plus both volume keys, held while power goes in.
SHOW_FASTBOOT_MODES: Tuple[BootMode, ...] = CHECKERS_MODES

KINDLE_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Kindle (mass storage)",
        stage="jailbreak",
        keys="Plug the micro-USB or USB-C cable in. There is no button gesture.",
        screen="The Kindle shows the USB drive prompt or mounts as a drive.",
        usb="1949:* storage only; no adb, fastboot or recovery",
        used_for="Copying the jailbreak files to the mounted Kindle drive.",
        note=(
            "A Kindle has no bootloader mode to reach. The jailbreak runs from "
            "the Kindle Store after its files are copied to the drive."
        ),
    ),
)


BISCUIT_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot)",
        stage="before and after the unlock",
        keys="Nothing: plug the power adapter in.",
        screen="No screen. The ring lights when it is ready.",
        usb="1949:0007 once root adb is installed",
        used_for="Daily use, `adb shell id -u`, and `adb reboot bootloader`.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Unplug, hold VOLUME UP, plug the micro-USB cable back in, release when the ring changes.",
        screen="No screen. The ring goes white.",
        usb="adb in recovery",
        used_for="Flashing Fire OS 6 to both slots, the postmarketOS zips, and backups.",
        note=(
            "That is amonet v2, which firebreak's default `unlock` installs. If "
            "you unlocked with `unlock fireos5` (amonet v1), hold MUTE instead. "
            "`rebirth detect` tells you which mode you actually got."
        ),
    ),
    BootMode(
        id="bootrom",
        name="Bootrom / amonet USB download",
        stage="after the unlock - recovery only",
        keys="Unplug, hold MUTE, plug the micro-USB cable back in, keep holding.",
        screen="No screen, and the ring stays off.",
        usb="0e8d:0003",
        used_for=(
            "The way back when TWRP will not start at all, and the mode firebreak "
            "uses during the unlock itself."
        ),
        note=(
            "On amonet v1 the same gesture is the one that reaches TWRP, so try "
            "it and read `rebirth detect` rather than guessing."
        ),
    ),
    BootMode(
        id="fastboot",
        name="Fastboot",
        stage="during and after the unlock",
        keys="The exploit brings it up itself, or `adb reboot bootloader` from a rooted Fire OS.",
        screen="No screen. The ring is solid green for the stock bootloader, a rotating rainbow for amonet's hacked fastboot.",
        usb="0bb4:0c01",
        used_for="The fastboot writes in the unlock chain, and `fastboot continue` to leave it.",
    ),
)

ECHO_AMONET_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot)",
        stage="before and after the unlock",
        keys="Nothing: plug the power adapter in.",
        screen="No screen. The light ring shows it is ready.",
        usb="1949:* once root adb is installed",
        used_for="Daily use and `adb shell id -u`.",
    ),
    BootMode(
        id="bootrom",
        name="Bootrom (the unlock starts here)",
        stage="before the unlock",
        keys=(
            "Unplug the cable. Hold the action button (the microphone-mute "
            "button) and keep holding while the micro-USB cable goes in."
        ),
        screen="No screen. The ring may stay dark or pulse once.",
        usb="0e8d:0003",
        used_for="The bootrom handshake firebreak performs.",
        note=(
            "On a Dot 2 the same hold is MUTE. firebreak prints the exact moment "
            "to press and release, so follow its prompt rather than guessing."
        ),
    ),
    BootMode(
        id="fastboot",
        name="Fastboot",
        stage="during and after the unlock",
        keys="The exploit brings it up itself, or `adb reboot bootloader` from a rooted Fire OS.",
        screen="No screen. A green ring is the stock bootloader; a rotating rainbow is amonet's.",
        usb="0bb4:0c01",
        used_for="The fastboot writes in the chain, and `fastboot continue` to leave it.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Unplug, hold VOLUME UP, plug the micro-USB cable back in, release when the ring changes.",
        screen="No screen. The ring goes white.",
        usb="adb in recovery",
        used_for="Flashing zips, backups and postmarketOS-style installs.",
    ),
)

TRONA_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot)",
        stage="before the unlock",
        keys="Nothing special: boot the tablet and turn USB debugging on.",
        screen="The Fire OS home screen.",
        usb="adb once USB debugging is on",
        used_for="The temporary root (GhostLock), and the whole no-root plan.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Power off, hold VOLUME UP only, then connect the power cable. Or `adb reboot recovery` from a booted system.",
        screen="The TWRP recovery screen.",
        usb="adb in recovery",
        used_for="Flashing the latest amonet ZIP, stock firmware, Magisk and backups.",
        note=(
            "The unlock remaps the volume keys. VOLUME UP is the recovery key "
            "afterwards, not before."
        ),
    ),
    BootMode(
        id="fastboot",
        name="Hacked fastboot",
        stage="after the unlock",
        keys="Power off, hold VOLUME DOWN only, then connect the power cable.",
        screen="The bootloader screen.",
        usb="0bb4:0c01",
        used_for="`fastboot flash recovery recovery.img` before LineageOS 24.0.",
        note=(
            "On Windows the standard driver may not bind the hacked fastboot "
            "interface; the LineageOS thread links a WinUSB fastboot build."
        ),
    ),
    BootMode(
        id="preloader",
        name="Preloader (unbrick)",
        stage="recovery only",
        keys="Connect the micro-USB cable first, then the power supply.",
        screen="Nothing; the screen stays dark.",
        usb="0e8d:2000 or 0e8d:0003",
        used_for=(
            "unbrick-step.bat, the way back when a flash leaves the tablet "
            "unable to boot."
        ),
        note="Do not write LK, preloader or TZ by hand; that is permanent.",
    ),
)

KARAT_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot)",
        stage="before the unlock",
        keys="Nothing: plug the micro-USB cable into the PC.",
        screen="The Fire TV home screen.",
        usb="1949:* with ADB debugging on",
        used_for="GhostLock (temporary root), and the whole plan before the unlock.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="The unlock reboots into TWRP; later, `adb reboot recovery` or `boot-recovery.bat` from the amonet folder.",
        screen="The TWRP screen on the TV.",
        usb="adb in recovery",
        used_for="Flashing Magisk, stock firmware and the post-OTA package.",
        note=(
            "The Stick has no touchscreen: use an OTG mouse and keyboard, or "
            "TWRP's own commands (`twrp install /sdcard/Download/magisk.zip`, "
            "`twrp reboot`)."
        ),
    ),
    BootMode(
        id="fastboot",
        name="Unlocked fastboot (kaeru)",
        stage="after the unlock",
        keys="`adb reboot bootloader`, or choose it in the five-second boot menu when a Y-cable/OTG is connected.",
        screen="The bootloader screen on the TV.",
        usb="fastboot over the same micro-USB cable",
        used_for="`fastboot oem kaeru-version`, `fastboot flash recovery`, partition dumps.",
        note="Not available before the unlock: stock Fire OS has no fastboot interface.",
    ),
    BootMode(
        id="bootrom",
        name="BootROM (unbrick)",
        stage="recovery only",
        keys="Linux only: start bootrom-step.sh, then connect the Stick.",
        screen="Nothing; the TV shows no signal.",
        usb="0e8d:0003 (MediaTek BootROM)",
        used_for="amonet's bootrom-step.sh and fastboot-step.sh after a bad write.",
        note=(
            "Rebirth is Windows-native and cannot unbrick this stick; the amonet "
            "scripts need Linux. Do not write LK, TEE or preloader by hand."
        ),
    ),
)

FIRE_TABLET_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot, ADB debugging on)",
        stage="before and after the unlock",
        keys="Nothing special: turn on Developer Options and USB debugging.",
        screen="The Fire OS home screen.",
        usb="adb: 1949:0007 or a generic adb device",
        used_for="Firmware check, temporary root, and the Windows unlock scripts.",
    ),
    BootMode(
        id="recovery",
        name="Stock recovery",
        stage="before the unlock",
        keys="Power off, hold VOLUME UP and POWER, then choose Recovery.",
        screen="Android recovery text menu.",
        usb="adb in recovery or sideload",
        used_for="A factory reset; not part of the unlock.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Power off, hold VOLUME UP while connecting USB, or `adb reboot recovery` when rooted.",
        screen="The TWRP recovery screen.",
        usb="adb in recovery",
        used_for="Magisk, backups, stock firmware and custom ROMs.",
    ),
    BootMode(
        id="fastboot",
        name="Hacked fastboot",
        stage="after the unlock",
        keys="Power off, hold VOLUME DOWN while connecting USB.",
        screen="The bootloader screen.",
        usb="0bb4:0c01",
        used_for="Flashing recovery or boot images after the unlock.",
    ),
    BootMode(
        id="bootrom",
        name="MediaTek BootROM / preloader",
        stage="recovery / Linux stage only",
        keys="Linux only: run bootrom-step.sh, then connect USB as the thread shows.",
        screen="Nothing; the screen stays dark.",
        usb="0e8d:0003 or 0e8d:2000",
        used_for="amonet bootrom-step.sh and unbricking. Rebirth can run it in WSL when WSL 2 and usbipd-win are installed.",
    ),
)

TV_MODES: Tuple[BootMode, ...] = (
    BootMode(
        id="normal",
        name="Fire OS (normal boot, ADB debugging on)",
        stage="before and after the unlock",
        keys="Nothing special: enable ADB debugging in Developer Options.",
        screen="The Fire TV home screen.",
        usb="adb over USB or Wi-Fi (port 5555)",
        used_for="Firmware check, temporary root, and debloat.",
    ),
    BootMode(
        id="twrp",
        name="TWRP recovery",
        stage="after the unlock",
        keys="Usually `adb reboot recovery`; some models use a boot menu or OTG keyboard.",
        screen="The TWRP screen on the TV.",
        usb="adb in recovery",
        used_for="Magisk, stock firmware and custom ROMs.",
    ),
    BootMode(
        id="fastboot",
        name="Fastboot / bootloader",
        stage="after the unlock on most models",
        keys="`adb reboot bootloader`, or the model's boot menu.",
        screen="The bootloader or a blank TV screen.",
        usb="0bb4:0c01 or 18d1:*",
        used_for="Flashing recovery or boot; checking the unlocked state.",
    ),
    BootMode(
        id="bootrom",
        name="MediaTek BootROM / ADNL",
        stage="recovery / Linux stage only",
        keys="Linux only: run the thread's bootrom-step.sh or ADNL tool, then connect USB.",
        screen="Nothing; the TV shows no signal.",
        usb="0e8d:0003",
        used_for="amonet/kamakiri bootrom-step.sh and unbricking.",
    ),
)

_MODES = {
    "checkers": CHECKERS_MODES,
    "crown": SHOW_FASTBOOT_MODES,
    "cronos": SHOW_FASTBOOT_MODES,
    "biscuit": BISCUIT_MODES,
    "radar": ECHO_AMONET_MODES,
    "donut": ECHO_AMONET_MODES,
    "rook": ECHO_AMONET_MODES,
    "kindle": KINDLE_MODES,
    "trona": TRONA_MODES,
    "karat": KARAT_MODES,
}

for _codename in (
    "onyx", "raspite", "quartz", "maverick", "sunstone", "tungsten",
    "ariel", "aston", "memphis", "thebes", "giza", "douglas", "suez",
    "karnak", "thor", "apollo",
):
    _MODES[_codename] = FIRE_TABLET_MODES
for _codename in (
    "sheldon", "mantis", "tank", "kara", "bueller", "sloane", "needle",
    "stark", "raven", "gazelle", "montoya", "callie", "calypso",
):
    _MODES[_codename] = TV_MODES
for _codename in (
    "athena", "cupcake", "brownie", "cannoli", "laser", "crumpet", "churro",
    "ganache", "cheesecake", "croissant", "octave", "hypnos", "rhodes",
    "theia", "hoya", "baklava", "knight", "bishop", "sonar", "lidar",
    "madeleine", "macaroon",
):
    _MODES[_codename] = ECHO_AMONET_MODES


def modes_for(device: Device) -> Tuple[BootMode, ...]:
    found = _MODES.get(device.codename)
    if found is not None:
        return found
    # Older and generic catalogue entries share a family guide, so every
    # device still shows buttons in the desktop mode panel.
    category = device.category
    if category == "fire-tablet":
        return FIRE_TABLET_MODES
    if category == "fire-tv":
        return TV_MODES
    if category == "kindle":
        return KINDLE_MODES
    return ()


def guide(device: Device) -> List[Tuple[str, str, str]]:
    """Rows for the persistent desktop mode panel: name, keys, look."""
    return [
        (mode.name, mode.keys.replace("`", ""), mode.screen)
        for mode in modes_for(device)
    ]


def match_mode(
    device: Device,
    kind: str,
    state: str = "",
    recovery_name: str = "",
    fastboot_kind: str = "",
) -> Optional[BootMode]:
    """Return the BootMode row for a live detection result, or None."""
    wanted: Tuple[str, ...] = ()
    if kind == "adb":
        if state == "device":
            wanted = ("normal",)
        elif state == "recovery":
            wanted = (
                ("twrp",)
                if recovery_name == "twrp"
                else ("recovery", "twrp")
            )
        elif state == "sideload":
            wanted = ("twrp", "recovery")
    elif kind == "fastboot":
        if fastboot_kind == "hacked":
            wanted = ("hacked-fastboot", "fastboot")
        elif fastboot_kind == "stock":
            wanted = ("fastboot", "hacked-fastboot")
        else:
            wanted = ("fastboot", "hacked-fastboot")
    elif kind == "bootrom":
        wanted = ("bootrom", "usbdl", "preloader")
    elif kind == "preloader":
        wanted = ("preloader", "usbdl", "bootrom")
    elif kind == "mtp":
        wanted = ("normal",)
    if not wanted:
        return None
    for mode in modes_for(device):
        if mode.id in wanted:
            return mode
    return None


def table(device: Device) -> List[List[str]]:
    """Rows for ui.table: stage, mode, keys, what it looks like, USB ID."""
    rows = []
    for mode in modes_for(device):
        rows.append([mode.stage, mode.name, mode.keys, mode.screen, mode.usb])
    return rows


def card(device: Device) -> str:
    """A compact fixed-width block for a step diagram or a terminal."""
    if device.codename == "karat":
        return """
   Fire TV Stick 4K (2nd gen family) - the modes

   BEFORE THE UNLOCK
     normal boot      nothing special. ADB debugging on, micro-USB to the PC.
     temporary root   GhostLock over adb; gone after a reboot
     unlock           unlock.bat on the PC writes kaeru + TWRP

   AFTER THE UNLOCK
     adb reboot recovery   ->  TWRP (or boot-recovery.bat)
     adb reboot bootloader ->  unlocked fastboot (kaeru)
     Y-cable at boot       ->  five-second boot menu: recovery or OS

   TWRP has no touch on a Stick: OTG mouse, or `twrp install` / `twrp reboot`.
   Unbricking needs a manual Linux or WSL run (bootrom-step.sh); it is not part of this build.
"""
    if device.codename == "trona":
        return """
   Fire HD 10 / HD 10 Plus (11th gen) - the modes

   BEFORE THE UNLOCK
     normal boot        nothing special. USB debugging on for adb.
     temporary root     GhostLock over adb; leave the screen locked
     unlock             unlock.bat on the PC does the rest

   AFTER THE UNLOCK
     VOLUME UP   + power       ->  TWRP recovery
     VOLUME DOWN + power       ->  hacked fastboot
     adb reboot recovery       ->  TWRP from a booted system
     micro-USB, then power     ->  preloader (unbrick-step.bat)
"""
    if device.codename in ("crown", "cronos"):
        return """
   %s - the modes, and what puts it in each one

   BEFORE THE UNLOCK
     Fire OS has no developer options, no USB debugging, no adb.
     Nothing in Settings turns one on.

     fastboot      unplug power
                   hold MUTE + VOL- + VOL+  (all three, keep holding)
                   plug power in, still holding
                   screen says:  => FASTBOOT mode...
                   let go, then connect micro-USB

   AFTER THE UNLOCK
     VOLUME UP   + power  ->  TWRP recovery
     VOLUME DOWN + power  ->  hacked fastboot
     MUTE + VOL- + power  ->  pwned USBDL (preloader, recovery only)
     no key               ->  normal boot
""" % device.name
    if device.codename not in ("checkers", "biscuit"):
        return """
   %s - there is no screen, so the ring is the display

     normal boot     nothing, just power
     TWRP            unplug, hold VOLUME UP, plug the cable back in
     bootrom         hold the action button while the cable goes in
     fastboot        green ring = stock, rainbow = amonet's hacked one

   firebreak prints the button and the moment to press; follow its prompt.
   `rebirth detect` says which mode the device is in right now.
""" % device.name
    if device.codename == "checkers":
        return r"""
   Echo Show 5 - the modes, and what puts it in each one

   BEFORE THE UNLOCK
     Fire OS has no developer options, no USB debugging, no adb.
     Nothing in Settings turns one on.

     fastboot      unplug power
                   hold MUTE + VOL- + VOL+  (all three, keep holding)
                   plug power in, still holding
                   screen says:  => FASTBOOT mode...
                   let go, then connect micro-USB

   AFTER THE UNLOCK
     VOLUME UP   + power  ->  TWRP recovery
     VOLUME DOWN + power  ->  hacked fastboot
     MUTE + VOL- + power  ->  pwned USBDL (preloader, recovery only)
     no key               ->  normal boot
"""
    return r"""
   Echo Dot 2 - there is no screen, so the ring is the display

     BEFORE THE UNLOCK
     a locked Dot has no TWRP, no root adb and no USB adb interface
     unlock it with firebreak `unlock` (amonet v2 + TWRP, Fire OS 6)

     AFTER THE UNLOCK
     normal boot     nothing, just power
     TWRP            unplug, hold VOLUME UP, plug the cable back in (white ring)
     bootrom         unplug, hold MUTE, plug the cable back in (ring off)
     fastboot        green ring = stock, rainbow = amonet's hacked one

   amonet v2 (firebreak `unlock`)         -> VOLUME UP reaches TWRP
   amonet v1 (firebreak `unlock fireos5`) -> MUTE reaches TWRP

   `rebirth detect` says which mode the Dot is in right now.
"""


def summary(device: Device) -> str:
    """One sentence naming the mode this device needs for its unlock."""
    if device.codename == "karat":
        return (
            "The Stick stays in Fire OS for the unlock: GhostLock gives a "
            "temporary root shell over adb, then unlock.bat writes kaeru and "
            "TWRP. Afterwards `adb reboot recovery` reaches TWRP."
        )
    if device.codename == "trona":
        return (
            "The tablet stays in Android for the unlock: GhostLock gives a "
            "temporary root shell, then unlock.bat writes the exploit. Afterwards "
            "VOLUME UP is TWRP and VOLUME DOWN is hacked fastboot."
        )
    if device.codename in ("crown", "cronos"):
        return (
            "The %s must be in fastboot: MUTE + VOL- + VOL+, held while power "
            "is applied, until the screen says '=> FASTBOOT mode...'." % device.name
        )
    if device.codename == "checkers":
        return (
            "The Show must be in fastboot: MUTE + VOL- + VOL+, held while power "
            "is applied, until the screen says '=> FASTBOOT mode...'."
        )
    if device.codename == "kindle":
        return (
            "A Kindle has no bootloader mode to reach: the jailbreak runs from "
            "the Kindle Store after its files are copied to the mounted drive."
        )
    return (
        "The %s needs no gesture before firebreak starts: it moves the device "
        "through bootrom, fastboot and TWRP itself. VOLUME UP gets you back "
        "into TWRP by hand." % device.name
    )
