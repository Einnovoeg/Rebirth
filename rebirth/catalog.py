"""The Rebirth device catalogue.

Everything the rest of the app shows comes from here, so adding a model means
adding one Device entry and one method module. The Echo family runs through
firebreak or fastbrick; the Kindles use a software jailbreak that needs no boot
loader work at all.

Data is taken from:
  * R0rt1z2's XDA threads and the amonet mt8163-echo-show branch
  * bboe/firebreak's README and docs/devices.md
  * Gamer92000/echo-dot-assist device pages (firmware pins, teardown notes)
  * kindlemodding.org and KindleModding/WinterBreak
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FirmwareOption:
    id: str
    name: str
    tagline: str
    detail: str
    risk: str = ""
    needs: Tuple[str, ...] = ()
    # What the device ends up running. Used in the pickers so a Linux target is
    # not listed as if it were another Android build.
    family: str = "Fire OS"


@dataclass(frozen=True)
class Device:
    codename: str
    name: str
    model: str
    year: int
    soc: str
    transport: str
    unlock: str
    unlock_short: str
    firmware_note: str
    blocked_builds: Tuple[int, ...]
    known_builds: Tuple[int, ...]
    options: Tuple[FirmwareOption, ...]
    sources: Tuple[Tuple[str, str], ...]
    notes: Tuple[str, ...]
    difficulty: str
    time_estimate: str
    product: str = ""
    # A sentence the firmware gate uses when the build is refused. `{build}` is
    # replaced with the number the device reported. Only the boards whose
    # bootloader patch is tied to a build carry one.
    blocked_note: str = ""
    # Extra facts for the searchable specification wiki. Empty means unknown
    # or not applicable (for example, a Fire TV stick has no screen).
    display: str = ""
    memory: str = ""
    # File name under rebirth/assets/devices. Empty picks the category image.
    image: str = ""
    # method: Windows/software route, guide: WSL/Linux or device route, limited: only
    # old firmware or partial root, none: no public method known.
    support: str = "method"

    @property
    def option_ids(self) -> List[str]:
        return [option.id for option in self.options]

    @property
    def category(self) -> str:
        """Broad product family, used for images and wiki filters."""
        name = self.name.lower()
        if name.startswith("kindle"):
            return "kindle"
        if name.startswith("fire tv"):
            return "fire-tv"
        if name.startswith("fire "):
            return "fire-tablet"
        if "echo show" in name or "echo spot" in name or "echo hub" in name:
            return "echo-show"
        if name.startswith("echo"):
            return "echo-speaker"
        return "fire-tablet"

    @property
    def image_file(self) -> str:
        return self.image or (self.category + ".png")

    @property
    def specs(self) -> str:
        """One line of hardware facts for the wiki and the detected panel."""
        parts = []
        if self.display:
            parts.append(self.display)
        if self.memory:
            parts.append(self.memory)
        if self.soc:
            parts.append(self.soc)
        return "; ".join(parts)

    @property
    def has_method(self) -> bool:
        return any(option.id not in ("info", "debloat", "restore") for option in self.options)

    def search_text(self) -> str:
        """Lower-case text the wiki search box matches against."""
        bits = [
            self.codename,
            self.name,
            self.model,
            str(self.year),
            self.soc,
            self.display,
            self.memory,
            self.unlock_short,
            self.unlock,
            self.firmware_note,
            self.product,
            self.difficulty,
            self.support,
            " ".join(self.notes),
            " ".join(option.name for option in self.options),
        ]
        return normalise(" ".join(bits))

    def option(self, option_id: str) -> Optional[FirmwareOption]:
        for option in self.options:
            if option.id == option_id:
                return option
        return None


CHECKERS_BUILDS = (2264, 6086, 6190, 6200, 6206, 6208, 6225, 6436, 6451,
                   6558, 6567, 7575, 7577, 7595, 7630, 7632, 7636, 8146,
                   8149, 8150, 8151, 8848, 8851)

BISCUIT_BUILDS = (1969, 1973, 2582, 2966, 4310, 4313, 4315, 4405, 4655, 4781,
                  4929, 5041, 5531, 6009, 6086, 6176, 8146, 8149, 8338,
                  8344, 8349, 8888)

RADAR_BUILDS = (4305, 4315, 4929, 4936, 6199, 6208, 6220, 6302, 6425, 6436,
                6813, 8149, 8338, 8344, 8349)

DONUT_BUILDS = (1895, 2582, 2966, 4521, 6176, 7577, 8344, 8349, 8888)

# crown ships 23 OTAs between 6074 and 8851; these are the ones the sources
# name. A build that is not here is unverified, not refused.
CROWN_BUILDS = (6074, 6208, 6436, 8146, 8149, 8150, 8151, 8848, 8851)

# cronos: every OTA ftvdb lists, 5411 through 8851.
CRONOS_BUILDS = (5411, 6208, 6225, 6426, 6436, 6451, 6567, 7577, 7595, 7632,
                 7636, 8146, 8149, 8150, 8151, 8848, 8851)

# trona: the build the amonet-trona notes show. 4494 is the one that patches
# GhostLock, so it is refused rather than merely unverified.
TRONA_BUILDS = (4463,)


CHECKERS = Device(
    codename="checkers",
    name="Echo Show 5 (1st Generation)",
    model="H23K37",
    product="AEOCH",
    year=2019,
    soc="MediaTek MT8163 (quad Cortex-A53)",
    transport=(
        "micro-USB port on the back. No opening, no soldering, no test pads for "
        "the normal route."
    ),
    unlock=(
        "amonet-checkers v2.0.x: MediaTek BROM/preloader chain that rewrites LK "
        "and installs TWRP 3.7.0_9-0. Windows runs it through fastbrick.bat. "
        "Rebirth downloads and hash-checks the ZIP itself."
    ),
    unlock_short="amonet-checkers / fastbrick",
    firmware_note=(
        "Fire OS 6. fastbrick works on builds up to 6575.1 / 8851. Build 8848 "
        "(also 6575.1) carries the patch that closes the fastboot door. Amazon "
        "shipped the fix, reverted it, then shipped it again: read the build "
        "before you touch anything."
    ),
    blocked_builds=(8848,),
    known_builds=CHECKERS_BUILDS,
    options=(
        FirmwareOption(
            id="rooted-stock",
            name="Rooted Fire OS (keep Amazon's software)",
            tagline="Root adb on the build you already run, plus a way past the launcher.",
            detail=(
                "Flashes boot-root.img, which enables root adb and a permissive su "
                "domain. Then `settings put global disable_bouncer 1` lets you "
                "install normal APKs, and the Amazon launcher can be disabled so a "
                "custom one takes over. Nothing else about Fire OS changes."
            ),
            risk=(
                "Stays on Amazon's firmware and can be undone by an OTA. Keep the "
                "Show off Wi-Fi unless you have blocked updates."
            ),
            needs=("boot-root.zip",),
        ),
        FirmwareOption(
            id="lineageos",
            name="LineageOS 18.1 (Android 11) + MindTheGapps + Magisk 31.1 root",
            tagline="Replace Fire OS with a plain Android tablet build, Play Store and Magisk root.",
            detail=(
                "Installs bengris32's unofficial LineageOS 18.1 for checkers from "
                "TWRP, then MindTheGapps 11 ARM, then flashes Magisk v31.1 from "
                "TWRP so LineageOS starts with persistent root. You get a normal "
                "Android home screen, Play Store, and anything that runs on Android "
                "11: Home Assistant, Fully Kiosk, Wallpanel, a browser. The screen, "
                "touch, speakers, microphones and camera are driven by the device "
                "tree. Before the wipe, Rebirth makes a TWRP backup of the Fire OS "
                "boot and system partitions on the PC and verifies every file, so "
                "`rebirth restore-point` can put Fire OS back."
            ),
            risk=(
                "Erases the Show and removes Alexa, Amazon services and the stock "
                "camera app. Amazon-side features never come back on this install."
            ),
            needs=(
                "lineage-18.1-*-checkers.zip",
                "MindTheGapps-11*.zip",
                "Magisk-v31.1.apk",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="root",
            name="Root LineageOS 18.1 only (Magisk 31.1)",
            tagline="Already on LineageOS 18.1? Flash Magisk from TWRP and keep your data.",
            detail=(
                "For an unlocked Echo Show 5 that already runs LineageOS 18.1. "
                "Rebirth pushes the official Magisk v31.1 APK to TWRP, flashes it "
                "to patch the boot image, reboots, installs the Magisk app over adb "
                "and checks `su -c id`. It does not wipe data or reinstall the ROM."
            ),
            risk=(
                "Low. Only the boot image is patched. If LineageOS does not start, "
                "flash Magisk's uninstall ZIP or restore the TWRP boot backup."
            ),
            needs=(
                "Magisk-v31.1.apk",
                "TWRP (power off, hold VOLUME UP while applying power)",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="twrp-only",
            name="TWRP only (keep Fire OS)",
            tagline="Unlock, install TWRP, change nothing else.",
            detail=(
                "Leaves Fire OS in place. TWRP gives you full partition backups, a "
                "shell, and the door to flash something else later."
            ),
            risk="None beyond the unlock itself.",
        ),
        FirmwareOption(
            id="restore-stock",
            name="Restore stock Fire OS",
            tagline="Flash an Amazon OTA back through TWRP.",
            detail=(
                "Amazon OTA packages are ZIP files; rename .bin to .zip and install "
                "it in TWRP. This is the supported way back to stock and keeps the "
                "critical partitions untouched."
            ),
            risk="Only flash OTAs that match checkers. Do not fastboot-write partitions.",
            needs=("update-kindle-checkers-*.bin (newest live FTVDB record)",),
        ),
    ),
    sources=(
        ("Unlock thread (checkers)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-1st-gen-2019-checkers.4762900/"),
        ("amonet source", "https://github.com/R0rt1z2/amonet/tree/mt8163-echo-show"),
        ("LineageOS 18.1 thread", "https://xdaforums.com/t/rom-unofficial-11-checkers-lineageos-18-1-for-the-amazon-echo-show-5-2019.4763475/"),
        ("TWRP device tree", "https://github.com/R0rt1z2/twrp_device_amazon_echo-mt8163"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.checkers.android.os/"),
    ),
    notes=(
        "The Echo Show (1st Generation, 2017, model MW46WB, codename knight) is a "
        "different device and has no known unlock. This tool is for the Show 5.",
        "Build 8848 is the one that closes the door. If the Show is on it, the "
        "fastbrick route is gone; the TP30 bootrom route may still work on units "
        "that expose BROM, and that route is Linux-only in the official docs.",
        "Once unlocked, hold Volume Up while applying power for TWRP, Volume Down "
        "for fastboot.",
    ),
    difficulty="moderate",
    time_estimate="30-60 minutes the first time",
)


CROWN = Device(
    codename="crown",
    name="Echo Show 8 (1st Generation)",
    model="C7H6N3",
    product="AEOCW",
    year=2019,
    soc="MediaTek MT8163 (quad Cortex-A53)",
    transport=(
        "micro-USB service port on the back, beside the power jack. It carries "
        "data. No opening, no soldering, no test pads."
    ),
    unlock=(
        "amonet-crown v2.0.2: the same BROM/preloader/LK chain as the Show 5, "
        "with crown's own payloads and TWRP. Windows runs it through fastbrick. "
        "Rebirth downloads the XDA attachment (or its pinned Internet Archive "
        "copy), checks its SHA-256 and checks the package is crown's before it "
        "starts."
    ),
    unlock_short="amonet-crown / fastbrick",
    firmware_note=(
        "Fire OS 6: 6.5.7.0 (build 6074) through 6575.1 (8851). Build 8848 "
        "shipped the bootloader patch, and on this board 8851 still carries the "
        "patched LK and TEE, so both are refused. 8151 and older is the range the "
        "amonet-crown thread documents. Read the build before the Show ever sees "
        "Wi-Fi."
    ),
    blocked_builds=(8848, 8851),
    known_builds=CROWN_BUILDS,
    blocked_note=(
        "Build {build} is one of the patched 6575.1 releases (NS65751/8848 and "
        "8851). Their LK and TEE are the patched ones, and Amazon had not reverted "
        "that patch on crown when the amonet thread was last updated. fastbrick "
        "cannot open this bootloader, and there is no public route from here. Do "
        "not update further, and do not run fastbrick 'just in case'."
    ),
    options=(
        FirmwareOption(
            id="lineageos",
            name="LineageOS 18.1 (Android 11) + MindTheGapps + Magisk 31.1 root",
            tagline="Replace Fire OS with a plain Android tablet build, Play Store and Magisk root.",
            detail=(
                "Installs R0rt1z2's unofficial LineageOS 18.1 for crown from TWRP, "
                "then MindTheGapps 11 ARM, then flashes Magisk v31.1 from TWRP so "
                "LineageOS starts with persistent root. You get a normal Android "
                "home screen, Play Store, and anything that runs on Android 11: "
                "Home Assistant, Fully Kiosk, Wallpanel, a browser. The 8-inch "
                "panel, touch, speakers, microphones and camera are driven by the "
                "device tree. Rebirth fetches the newest crown build from "
                "amazon-oss/releases. It does not make the automatic restore point "
                "that the Show 5 (1st gen) plan makes, so the plan first has you "
                "take a TWRP backup yourself."
            ),
            risk=(
                "Erases the Show and removes Alexa, Amazon services and the stock "
                "camera app. Amazon-side features never come back on this install."
            ),
            needs=(
                "lineage-18.1-*-crown.zip",
                "MindTheGapps-11*.zip",
                "Magisk-v31.1.apk",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="root",
            name="Root LineageOS 18.1 only (Magisk 31.1)",
            tagline="Already on LineageOS 18.1? Flash Magisk from TWRP and keep your data.",
            detail=(
                "For an unlocked Echo Show 8 that already runs LineageOS 18.1. "
                "Rebirth pushes the official Magisk v31.1 APK to TWRP, flashes it "
                "to patch the boot image, reboots, installs the Magisk app over adb "
                "and checks `su -c id`. It does not wipe data or reinstall the ROM."
            ),
            risk=(
                "Low. Only the boot image is patched. If LineageOS does not start, "
                "flash Magisk's uninstall ZIP or restore the TWRP boot backup."
            ),
            needs=(
                "Magisk-v31.1.apk",
                "TWRP (power off, hold VOLUME UP while applying power)",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="twrp-only",
            name="TWRP only (keep Fire OS)",
            tagline="Unlock, install TWRP, change nothing else.",
            detail=(
                "Leaves Fire OS in place. TWRP gives you full partition backups, a "
                "shell, and the door to flash something else later."
            ),
            risk="None beyond the unlock itself.",
        ),
        FirmwareOption(
            id="restore-stock",
            name="Restore stock Fire OS",
            tagline="Flash an Amazon OTA back through TWRP.",
            detail=(
                "Amazon OTA packages are ZIP files; rename .bin to .zip and install "
                "it in TWRP. This is the supported way back to stock and keeps the "
                "critical partitions untouched."
            ),
            risk="Only flash OTAs that name crown. Do not fastboot-write partitions.",
            needs=("update-kindle-crown-*.bin (newest live FTVDB record)",),
        ),
    ),
    sources=(
        ("Unlock thread (crown)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-1st-gen-2019-crown.4766687/"),
        ("amonet crown branch", "https://github.com/R0rt1z2/amonet/tree/mt8163-crown"),
        ("LineageOS 18.1 thread", "https://xdaforums.com/t/rom-unofficial-11-crown-lineageos-18-1-for-the-amazon-echo-show-8-2019.4766709/"),
        ("TECHO5 (Linux, same board)", "https://github.com/HuskerMinion/techo5"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.crown.android.os/"),
    ),
    notes=(
        "This is the 2019 Show 8, model C7H6N3. The 2021 Show 8 (2nd gen, "
        "athena, A8H3N2) is a different board with its own package and is not "
        "supported here.",
        "Build 8848 is where the patch landed. On crown, 8851 was still patched "
        "when the thread was last updated, unlike the Show 5. If the Show is on "
        "either, stop: there is no public unlock.",
        "After the unlock: VOLUME UP for TWRP, VOLUME DOWN for hacked fastboot, "
        "MUTE + VOL- for the preloader.",
        "The amonet-crown ZIP, the LineageOS ZIP and the TWRP inside the package "
        "belong to this board only. The checkers and cronos files look identical "
        "inside and leave the Show in a boot loop.",
    ),
    difficulty="moderate",
    time_estimate="30-60 minutes the first time",
)


CRONOS = Device(
    codename="cronos",
    name="Echo Show 5 (2nd Generation)",
    model="C76N8S",
    product="AEOCN",
    year=2021,
    soc="MediaTek MT8163 (quad Cortex-A53)",
    transport=(
        "micro-USB service port on the back, beside the power jack. It carries "
        "data. No opening, no soldering, no test pads."
    ),
    unlock=(
        "amonet-cronos v2.0.2: the BROM/preloader/LK chain with cronos' own "
        "payloads and TWRP, driven by fastbrick on Windows. Rebirth downloads the "
        "XDA attachment (or its pinned Internet Archive copy), checks its SHA-256 "
        "and checks the package is cronos' before it starts."
    ),
    unlock_short="amonet-cronos / fastbrick",
    firmware_note=(
        "Fire OS 6: build 5411 through 6575.1 (8851). Build 8848 is the patched "
        "release and is refused. Amazon reverted that patch in 8851, so a Show on "
        "8848 should update to 8851 and unlock straight away, before it is patched "
        "again. 8149 is the build the device notes pin; the newer 8150 and 8151 "
        "are unverified."
    ),
    blocked_builds=(8848,),
    known_builds=CRONOS_BUILDS,
    blocked_note=(
        "Build {build} is the patched 6575.1 release (NS65751/8848). Its LK and "
        "TEE are the patched ones and fastbrick is refused. Amazon reverted that "
        "patch in 8851: update the Show to 8851 and unlock it before it is patched "
        "again."
    ),
    options=(
        FirmwareOption(
            id="lineageos",
            name="LineageOS 18.1 (Android 11) + MindTheGapps + Magisk 31.1 root",
            tagline="Replace Fire OS with a plain Android tablet build, Play Store and Magisk root.",
            detail=(
                "Installs R0rt1z2's unofficial LineageOS 18.1 for cronos from TWRP, "
                "then MindTheGapps 11 ARM, then flashes Magisk v31.1 from TWRP so "
                "LineageOS starts with persistent root. You get a normal Android "
                "home screen, Play Store, and anything that runs on Android 11: "
                "Home Assistant, Fully Kiosk, Wallpanel, a browser. The 5.5-inch "
                "1024x600 panel, touch, speakers, microphones and camera are driven "
                "by the device tree. Rebirth fetches the newest cronos build from "
                "amazon-oss/releases. It does not make the automatic restore point "
                "that the Show 5 (1st gen) plan makes, so the plan first has you "
                "take a TWRP backup yourself."
            ),
            risk=(
                "Erases the Show and removes Alexa, Amazon services and the stock "
                "camera app. Amazon-side features never come back on this install."
            ),
            needs=(
                "lineage-18.1-*-cronos.zip",
                "MindTheGapps-11*.zip",
                "Magisk-v31.1.apk",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="root",
            name="Root LineageOS 18.1 only (Magisk 31.1)",
            tagline="Already on LineageOS 18.1? Flash Magisk from TWRP and keep your data.",
            detail=(
                "For an unlocked Echo Show 5 (2nd gen) that already runs LineageOS "
                "18.1. Rebirth pushes the official Magisk v31.1 APK to TWRP, "
                "flashes it to patch the boot image, reboots, installs the Magisk "
                "app over adb and checks `su -c id`. It does not wipe data or "
                "reinstall the ROM."
            ),
            risk=(
                "Low. Only the boot image is patched. If LineageOS does not start, "
                "flash Magisk's uninstall ZIP or restore the TWRP boot backup."
            ),
            needs=(
                "Magisk-v31.1.apk",
                "TWRP (power off, hold VOLUME UP while applying power)",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="twrp-only",
            name="TWRP only (keep Fire OS)",
            tagline="Unlock, install TWRP, change nothing else.",
            detail=(
                "Leaves Fire OS in place. TWRP gives you full partition backups, a "
                "shell, and the door to flash something else later."
            ),
            risk="None beyond the unlock itself.",
        ),
        FirmwareOption(
            id="restore-stock",
            name="Restore stock Fire OS",
            tagline="Flash an Amazon OTA back through TWRP.",
            detail=(
                "Amazon OTA packages are ZIP files; rename .bin to .zip and install "
                "it in TWRP. This is the supported way back to stock and keeps the "
                "critical partitions untouched."
            ),
            risk="Only flash OTAs that name cronos. Do not fastboot-write partitions.",
            needs=("update-kindle-cronos-*.bin (newest live FTVDB record)",),
        ),
    ),
    sources=(
        ("Unlock thread (cronos)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-2nd-gen-2021-cronos.4772596/"),
        ("amonet cronos branch", "https://github.com/R0rt1z2/amonet/tree/mt8163-cronos"),
        ("LineageOS 18.1 thread", "https://xdaforums.com/t/rom-unofficial-11-cronos-lineageos-18-1-for-the-amazon-echo-show-5-2021.4772598/"),
        ("Device notes (cronos)", "https://github.com/Gamer92000/echo-dot-assist/blob/main/docs/re-cronos.md"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.cronos.android.os/"),
    ),
    notes=(
        "This is the 2021 Show 5, model C76N8S. The 2019 Show 5 (checkers, "
        "H23K37) is a different board: the two amonet packages and the two "
        "LineageOS builds are not interchangeable.",
        "Build 8848 is patched and 8851 has the patch reverted. If the Show is on "
        "8848, update it to 8851 first, then unlock immediately.",
        "There is no action button on this model: mute is its own button, with "
        "separate volume keys. The unlock gesture is all three at once.",
        "After the unlock: VOLUME UP for TWRP, VOLUME DOWN for hacked fastboot, "
        "MUTE + VOL- for the preloader.",
    ),
    difficulty="moderate",
    time_estimate="30-60 minutes the first time",
)


BISCUIT = Device(
    codename="biscuit",
    name="Echo Dot (2nd Generation)",
    model="RS03QR",
    product="AEOBC",
    year=2016,
    soc="MediaTek MT8163 (quad Cortex-A53, 512 MB RAM)",
    transport=(
        "micro-USB port on the back. It carries data. No opening, no soldering, "
        "no button gesture needed."
    ),
    unlock=(
        "firebreak drives amonet over USB: it reads the Dot's bootloader, picks the "
        "right route, and writes root adb or TWRP. Windows is supported and tested."
    ),
    unlock_short="firebreak (amonet)",
    firmware_note=(
        "Any Fire OS build. firebreak identifies the bootloader itself and chooses "
        "the route, so there is no build to avoid up front. It still makes sense to "
        "keep the Dot offline until it is unlocked."
    ),
    blocked_builds=(),
    known_builds=BISCUIT_BUILDS,
    options=(
        FirmwareOption(
            id="fireos6",
            name="Rooted Fire OS 6 (default)",
            tagline="Root adb on Fire OS 6 build 8349. Keeps your Dot's setup.",
            detail=(
                "The default firebreak target. It installs boot-root.zip's root adb "
                "on Fire OS 6 8349, going through Amazon's bridge build 4315 if the "
                "Dot is on Fire OS 5.5.5.4. The Dot keeps its existing setup. After "
                "this, `adb shell id -u` returns 0 over USB, and over Wi-Fi on 5555 "
                "for the computer that ran the unlock."
            ),
            risk=(
                "Root adb is root. Anyone with your adb key can control the Dot. "
                "Keep ~/.android/adbkey safe."
            ),
        ),
        FirmwareOption(
            id="magisk",
            name="Magisk root (persistent su)",
            tagline="Unlock if needed, then flash Magisk from TWRP for root that survives reboots.",
            detail=(
                "Runs the default firebreak unlock to get amonet and TWRP, then "
                "flashes the official Magisk v31.1 APK from TWRP, reboots, installs "
                "the Magisk app and checks `su -c id`. Use this for regular "
                "Magisk root, modules and Superuser control on Fire OS 6."
            ),
            risk=(
                "Low beyond the unlock. Only the boot image is patched. If the Dot "
                "does not start, reflash Fire OS 6 in TWRP or flash Magisk's "
                "uninstall ZIP."
            ),
            needs=(
                "an unlocked Dot (firebreak default unlock, done for you if needed)",
                "Magisk-v31.1.apk",
            ),
        ),
        FirmwareOption(
            id="fireos5",
            name="Rooted Fire OS 5.5.5.4 + TWRP",
            tagline="Older Fire OS on amonet v1.1.0 with TWRP 3.7.0_9-bboe2.",
            detail=(
                "Installs rooted Fire OS 5.5.5.4 on amonet v1.1.0 with TWRP "
                "3.7.0_9-bboe2. This is the only device firebreak gives a Fire OS 5 "
                "chain: its LK, its TWRP, and the unlock that writes it."
            ),
            risk=(
                "Erases the Dot's setup. Fire OS 5 is old; some Alexa features "
                "behave differently."
            ),
        ),
        FirmwareOption(
            id="factory-reset",
            name="Fire OS 6 + TWRP, erased",
            tagline="Unlock with a clean slate and TWRP available.",
            detail=(
                "`unlock fireos6 --factory-reset`: Fire OS 6 8349 with TWRP, Dot "
                "erased. Useful when the existing setup is in the way or you want a "
                "recovery from the start."
            ),
            risk="Erases the Dot.",
        ),
        FirmwareOption(
            id="postmarketos",
            name="postmarketOS (Linux, no Android)",
            tagline="Replace Fire OS with real Linux and turn the Dot into a Home Assistant satellite.",
            detail=(
                "liamtw22's postmarketOS port for the Dot 2: a mainline-based "
                "Linux kernel, a voice assistant with an on-device wake word, a "
                "Music Assistant speaker, a Bluetooth speaker, the light ring, the "
                "buttons and a settings page at http://<name>.local:8080. No "
                "Amazon account and no Android userspace. The plan starts by "
                "erasing the Dot with firebreak's `unlock fireos6 --factory-reset` "
                "(amonet v2, TWRP and Fire OS 6), which upstream requires; then "
                "put it in TWRP with VOLUME UP. A Dot already in TWRP on amonet v2 "
                "skips the unlock step and continues the install from recovery. The "
                "install takes the Wi-Fi, Bluetooth and "
                "microphone firmware, the speaker correction curve, the sounds "
                "and the ring animations from your own Dot during the backup "
                "step, so none of it is redistributed."
            ),
            risk=(
                "Experimental, and it repartitions the Dot. The backup made in "
                "the first step is the only way back to Fire OS: copy it off the "
                "device and keep it. The upstream project says a full return to "
                "Fire OS has not been tested end to end."
            ),
            needs=(
                "an unlocked Dot on amonet v2 (firebreak unlock; erased) ",
                "TWRP reaching adb (hold VOLUME UP while plugging in)",
                "amazon-biscuit-backup.zip",
                "pmos-amazon-biscuit-*.zip",
                "SHA256SUMS from the same release",
                "Fire OS 6 on both slots",
            ),
            family="Linux",
        ),
        FirmwareOption(
            id="postmarketos-reinstall",
            name="Reinstall postmarketOS (existing backup)",
            tagline="Already on postmarketOS and it stopped booting: restore the stock layout, then install postmarketOS again.",
            detail=(
                "Upstream's clean reinstall path. It uses the biscuit-backup folder "
                "from the earlier install, restores the stock partition layout with "
                "amazon-biscuit-stock-restore.zip, then streams the postmarketOS zip "
                "with adb sideload. It does not flash Fire OS and does not take a new "
                "backup. Settings on the Dot are erased; the backup on the computer "
                "stays."
            ),
            risk=(
                "Erases postmarketOS and everything on it. It needs the original "
                "biscuit-backup folder; without it the stock-restore zip cannot run."
            ),
            needs=(
                "a Dot in TWRP on amonet v2 (hold VOLUME UP while plugging in)",
                "the biscuit-backup folder from the earlier install",
                "amazon-biscuit-stock-restore.zip",
                "pmos-amazon-biscuit-*.zip",
                "SHA256SUMS from the same release",
            ),
            family="Linux",
        ),
        FirmwareOption(
            id="echomuse",
            name="EchoMuse / emOS (Linux, keeps the stock boot image)",
            tagline="Amazon's software gone, the Dot as a Home Assistant voice satellite.",
            detail=(
                "EchoMuse's emOS is a small Linux userspace built from the Dot's "
                "own kernel: wake word on the device, Home Assistant Assist, the "
                "LED ring and the buttons. It is installed from a browser wizard "
                "(Chrome or Edge, over WebUSB) that writes the boot partition, "
                "keeps the original in the second slot and downloads it to your "
                "computer first, so a bad boot is undone in about ten seconds."
            ),
            risk=(
                "The wizard replaces the boot partition. Keep the escrowed boot "
                "image it downloads; that file plus TWRP is your way back. "
                "Upstream reports bricked Dots when steps are interrupted."
            ),
            needs=(
                "Home Assistant OS (apps need the OS image)",
                "Chrome or Edge on the computer",
                "an unlocked Dot",
            ),
            family="Linux",
        ),
        FirmwareOption(
            id="postmarketos-stock",
            name="Fire OS back over postmarketOS",
            tagline="Undo postmarketOS: stock layout first, then Fire OS 6 twice.",
            detail=(
                "`amazon-biscuit-stock-restore.zip` puts back the stock partition "
                "table and this Dot's own persist, boot and misc partitions, then "
                "clears the space postmarketOS used. Fire OS 6 then goes on through "
                "TWRP, twice, once per slot. amonet and TWRP stay installed, so the "
                "Dot stays unlocked."
            ),
            risk=(
                "Erases postmarketOS and everything on it. It needs the backup "
                "folder from the original install; without it, stop and ask in "
                "the project's issues first."
            ),
            needs=(
                "amazon-biscuit-stock-restore.zip",
                "the biscuit-backup folder",
                "a Fire OS 6 update .bin",
            ),
        ),
        FirmwareOption(
            id="stock",
            name="Return to stock",
            tagline="Amazon's Fire OS, locked again.",
            detail=(
                "`firebreak stock [BUILD]` writes Amazon's build (8349 by default) "
                "and erases the Dot. Use it to undo the unlock or hand the Dot on."
            ),
            risk="Erases the Dot and locks the bootloader again.",
        ),
    ),
    sources=(
        ("Unlock thread (biscuit)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-dot-2nd-gen-2016-biscuit.4761416/"),
        ("firebreak (Windows-tested automation)", "https://github.com/bboe/firebreak"),
        ("amonet biscuit branch", "https://github.com/R0rt1z2/amonet/tree/mt8163-biscuit"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.biscuit.android.os/"),
    ),
    notes=(
        "Do not confuse it with the Echo Dot (3rd Generation): that one has no USB "
        "port and needs the case opened and wires soldered to TM3/TM4/TM5.",
        "firebreak keeps a resume journal. If a run stops, run it again and it "
        "continues where it left off.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


RADAR = Device(
    codename="radar",
    name="Echo (2nd Generation)",
    model="XC56PY",
    product="AEORD",
    year=2017,
    soc="MediaTek MT8163 (quad Cortex-A53)",
    transport=(
        "micro-USB service port on the back. It carries data; no opening and no "
        "soldering are needed for the normal route."
    ),
    unlock=(
        "firebreak drives amonet-radar v1.0.1 over USB. It reads the bootloader "
        "itself, picks the matching chain and roots the Fire OS already installed, "
        "or returns the Echo to stock."
    ),
    unlock_short="firebreak (amonet-radar)",
    firmware_note=(
        "Fire OS 6. firebreak supports every radar build from 4305 through 8349, "
        "including the 8149 release. Keep the Echo off Wi-Fi until it is unlocked, "
        "because Amazon can still patch the route."
    ),
    blocked_builds=(),
    known_builds=RADAR_BUILDS,
    options=(
        FirmwareOption(
            id="fireos6",
            name="Rooted Fire OS 6 (default)",
            tagline="Root adb on the Fire OS 6 build already installed, keeping the setup.",
            detail=(
                "firebreak's default target installs amonet-radar v1.0.1 and "
                "boot-root.zip, so `adb shell id -u` returns 0 and TWRP is available. "
                "The Echo's Wi-Fi, Alexa account and settings are left alone."
            ),
            risk=(
                "Root adb is root. Anyone with your adb key can control the Echo. "
                "Keep ~/.android/adbkey safe."
            ),
        ),
        FirmwareOption(
            id="magisk",
            name="Magisk root (persistent su)",
            tagline="Unlock if needed, then flash Magisk from TWRP for root that survives reboots.",
            detail=(
                "Runs the default firebreak unlock to get amonet and TWRP, then "
                "flashes the official Magisk v31.1 APK from TWRP, reboots, installs "
                "the Magisk app and checks `su -c id`. Use this for regular "
                "Magisk root, modules and Superuser control on Fire OS 6."
            ),
            risk=(
                "Low beyond the unlock. Only the boot image is patched. If the Echo "
                "does not start, reflash Fire OS 6 in TWRP or flash Magisk's "
                "uninstall ZIP."
            ),
            needs=(
                "an unlocked Echo (firebreak default unlock, done for you if needed)",
                "Magisk-v31.1.apk",
            ),
        ),
        FirmwareOption(
            id="factory-reset",
            name="Fire OS 6 + TWRP, erased",
            tagline="A clean Fire OS 6 install under the unlock.",
            detail=(
                "`unlock fireos6 --factory-reset`: the Echo is erased and set up "
                "again on Fire OS 6 with root adb and TWRP. Useful when the existing "
                "setup is in the way."
            ),
            risk="Erases the Echo.",
        ),
        FirmwareOption(
            id="stock",
            name="Return to stock",
            tagline="Amazon's Fire OS, locked again.",
            detail=(
                "`firebreak stock` writes a stock Fire OS 6 build and erases the "
                "Echo. Use it to undo the unlock or hand the device on."
            ),
            risk="Erases the Echo and locks the bootloader again.",
        ),
    ),
    sources=(
        ("Unlock thread (radar)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-2nd-gen-2017-radar.4801290/"),
        ("firebreak (Windows-tested automation)", "https://github.com/bboe/firebreak"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.radar.android.os/"),
    ),
    notes=(
        "An Echo (2nd Generation) is not an Echo Show. The screen-less model in this "
        "catalogue is the tall 2017 speaker with the light ring.",
        "firebreak uses the micro-USB port; the power adapter stays connected during "
        "the run.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


DONUT = Device(
    codename="donut",
    name="Echo Dot (3rd Generation)",
    model="D9N29T",
    year=2018,
    soc="MediaTek MT8516 (quad Cortex-A35)",
    transport=(
        "micro-USB service port on the back, beside the power jack. No opening and "
        "no soldering; the unlock starts from the bootrom, not fastboot."
    ),
    unlock=(
        "firebreak carries kamakiri-donut v1.0.0: hold the action button while the "
        "USB cable goes in, and firebreak takes the Dot through its bootrom to "
        "rooted Fire OS 6 and TWRP."
    ),
    unlock_short="firebreak (kamakiri-donut)",
    firmware_note=(
        "Fire OS 6. firebreak has run the whole route on 8349 and reads every "
        "donut build from 1895 up. Keep the Dot off Wi-Fi until it is unlocked."
    ),
    blocked_builds=(),
    known_builds=DONUT_BUILDS,
    options=(
        FirmwareOption(
            id="fireos6",
            name="Rooted Fire OS 6 (default)",
            tagline="Root adb and TWRP on the Dot 3, keeping the current setup.",
            detail=(
                "`firebreak unlock fireos6` unlocks the bootrom, writes "
                "kamakiri-donut and installs TWRP plus root adb on the Fire OS 6 "
                "build that is already there. The Dot keeps its Wi-Fi and account."
            ),
            risk=(
                "Root adb is root. Keep ~/.android/adbkey safe."
            ),
        ),
        FirmwareOption(
            id="magisk",
            name="Magisk root (persistent su)",
            tagline="Unlock if needed, then flash Magisk from TWRP for root that survives reboots.",
            detail=(
                "Runs the default firebreak unlock to get kamakiri-donut and TWRP, "
                "then flashes the official Magisk v31.1 APK from TWRP, reboots, "
                "installs the Magisk app and checks `su -c id`. Use this for regular "
                "Magisk root, modules and Superuser control on Fire OS 6."
            ),
            risk=(
                "Low beyond the unlock. Only the boot image is patched. If the Dot "
                "does not start, reflash Fire OS 6 in TWRP or flash Magisk's "
                "uninstall ZIP."
            ),
            needs=(
                "an unlocked Dot (firebreak default unlock, done for you if needed)",
                "Magisk-v31.1.apk",
            ),
        ),
        FirmwareOption(
            id="factory-reset",
            name="Fire OS 6 + TWRP, erased",
            tagline="Unlock and start from a clean Fire OS 6 install.",
            detail="`unlock fireos6 --factory-reset`, with the Dot erased first.",
            risk="Erases the Dot.",
        ),
        FirmwareOption(
            id="stock",
            name="Return to stock",
            tagline="Amazon's Fire OS, locked again.",
            detail="`firebreak stock` returns the Dot to a stock build and erases it.",
            risk="Erases the Dot and locks the bootloader again.",
        ),
    ),
    sources=(
        ("Unlock thread (donut)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-dot-3rd-gen-2018-donut.4801400/"),
        ("firebreak (Windows-tested automation)", "https://github.com/bboe/firebreak"),
        ("Firmware archive", "https://ftvdb.com/echo/firmware/com.amazon.donut.android.os/"),
    ),
    notes=(
        "The Echo Dot (3rd Generation) Refresh, model C78MP8 and codename crumpet, "
        "reports the same bootrom code as a donut. firebreak starts the donut route "
        "on one and then stops; this plan is for the 2018 D9N29T only.",
        "The action button is the one used to mute the microphones. Hold it before "
        "the USB cable goes in, and keep holding until firebreak says to let go.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


KINDLE = Device(
    codename="kindle",
    name="Kindle e-reader",
    model="Paperwhite / Oasis / basic Kindle",
    year=2019,
    soc="NXP i.MX (model-dependent)",
    transport=(
        "micro-USB or USB-C. It mounts as a normal drive; there is no adb, no "
        "fastboot and no developer setting to enable."
    ),
    unlock=(
        "A software jailbreak chosen by firmware, not by model name: SpiderCat, "
        "Véra, WinterBreak2, Nosebleed, Sanctuary, WinterBreak, SpringBreak or "
        "AdBreak. Rebirth reads the real version from system/version.txt on the "
        "mounted Kindle, picks the method the wizard would pick, and does its "
        "file work. None of them touches the bootloader."
    ),
    unlock_short="Software jailbreak (routed by firmware)",
    firmware_note=(
        "Read the exact firmware in Settings > Device Options > Device Info, or "
        "from system/version.txt on the mounted drive. The methods cover 5.6.1.1 "
        "to 5.20.3 with per-method and per-model gaps: SpiderCat 5.16.3-5.19.5, "
        "Véra 5.17.1-5.20.3, WinterBreak2 and WinterBreak 5.6.1.1-5.16.3 and "
        "5.18.0.2, Nosebleed and Sanctuary 5.16.4-5.18.6, SpringBreak 5.18.1-"
        "5.19.2.0.1 and AdBreak 5.18.1-5.18.5.0.1. The auto target routes for "
        "you. Older Kindles (4th gen, Touch/K5, early Paperwhite, Voyage, early "
        "Oasis) use legacy jailbreaks documented on kindlemodding.org and are "
        "not automated here. 2026 models (Kindle 2026, Paperwhite 2026, Scribe "
        "3, Scribe Colorsoft) are not supported: dm-verity stops a persistent "
        "jailbreak."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="auto",
            name="Auto: route by firmware",
            tagline="Read the Kindle's version and pick the method the wizard picks.",
            detail=(
                "Rebirth reads system/version.txt on the mounted Kindle and chooses "
                "between SpiderCat, Véra, WinterBreak2, Nosebleed, Sanctuary, "
                "WinterBreak, SpringBreak and AdBreak in the order "
                "kindlemodding.org's wizard recommends them. It then runs that "
                "method's plan. If the drive is not mounted yet, the first step "
                "asks for it and the rerun routes."
            ),
            risk=(
                "The same as the method it picks. Nothing is written before the "
                "plan names the method and its firmware range."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="spidercat",
            name="SpiderCat jailbreak",
            tagline="A sideloaded book; no registration and no PC left running.",
            detail=(
                "SpiderCat carries the exploit in a book. Rebirth downloads "
                "spidercat.azw3, copies it into the Kindle's documents folder and "
                "you open it with Wi-Fi on. Covers firmware 5.16.3 to 5.19.5 on "
                "Paperwhite 4 and newer, the Oasis 3, Colorsoft, Scribe and the "
                "11th/12th gen Kindles."
            ),
            risk="Low. The book is inert until opened, and the jailbreak runs on the Kindle.",
            family="Kindle",
        ),
        FirmwareOption(
            id="vera",
            name="Véra jailbreak",
            tagline="Browser-delivered books plus a font-calibration setting.",
            detail=(
                "Véra uses two books from kindlemodding.org/vera, one for font "
                "calibration. Rebirth downloads both, picks the right book for the "
                "Kindle's model and firmware, and copies them to documents/. "
                "Covers 5.17.1 to 5.20.3 on Paperwhite 5 and newer, Colorsoft, "
                "Scribe and the 11th/12th gen Kindles."
            ),
            risk=(
                "Low. Rebirth picks the model's book automatically after you "
                "confirm the model code; the books only act when opened with the "
                "documented font settings."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="winterbreak2",
            name="WinterBreak2 jailbreak",
            tagline="A zip on the root and one page in the Experimental Browser.",
            detail=(
                "WinterBreak2 copies a folder to the Kindle root, then its page at "
                "penguins184.xyz/wb2 runs the exploit. Covers 5.6.1.1 to 5.16.3, "
                "plus 5.16.5, on the older Paperwhite, Voyage, Oasis and basic "
                "Kindles. No Amazon registration."
            ),
            risk="Low. The copied folder is inert until the page's Jailbreak button is pressed.",
            family="Kindle",
        ),
        FirmwareOption(
            id="nosebleed",
            name="Nosebleed jailbreak",
            tagline="Two files on the root, then a button on a webpage.",
            detail=(
                "Nosebleed copies two files from nosebleed.zip to the Kindle root, "
                "then kindlemodding.org/nosb runs the exploit. Covers 5.16.4 to "
                "5.18.6 on Paperwhite 5, the Oasis 3 and the 11th gen Kindle; "
                "Paperwhite 6 and Kindle 12th gen stop at 5.17.1.0.4."
            ),
            risk="Low. The files do nothing until the page is opened with Wi-Fi on.",
            family="Kindle",
        ),
        FirmwareOption(
            id="sanctuary",
            name="Sanctuary jailbreak",
            tagline="Browser, port scan, then Settings > Help.",
            detail=(
                "Sanctuary needs no files: the browser page scans ports, downloads "
                "its payload and Settings > Help > Getting Started runs it. Covers "
                "5.16.4 to 5.18.3, except 5.16.5, on Paperwhite 4 and newer, the "
                "Oasis 3, Colorsoft and Scribe."
            ),
            risk=(
                "Low, but the page is plain HTTP and the Kindle must stay online "
                "until the Help step has run."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="winterbreak",
            name="WinterBreak jailbreak",
            tagline="The Kindle Store installs it; needs a registered Kindle.",
            detail=(
                "WinterBreak uses Mesquito, the Kindle Store's own app platform. "
                "Rebirth fetches the release, copies its files to the Kindle's root "
                "and walks the Store step. Covers 5.6.1.1 to 5.18.0.2 on every "
                "supported model, and is the only method here that needs Amazon "
                "registration."
            ),
            risk=(
                "Low, but not zero: a Kindle bricked during beta testing is why the "
                "release notes read the way they do. Do not unplug it while the "
                "jailbreak is running, and keep a copy of your books."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="springbreak",
            name="SpringBreak jailbreak",
            tagline="A PC binary fills the Kindle, then the Store delivers it.",
            detail=(
                "SpringBreak runs a binary that fills the Kindle with nested "
                "folders so the Store has to serve the exploit, then cleans the "
                "filler afterwards. Covers 5.18.1 to 5.19.2.0.1 on Paperwhite 5 "
                "and 11th gen Kindle, and 5.18.1 to 5.18.1.1.1 on Paperwhite 4 and "
                "Kindle 10th gen. Needs a registered Kindle."
            ),
            risk=(
                "Medium. The filler must be cleaned up or later boots take fifteen "
                "minutes or more; do not pre-fill the storage with prevent-update "
                "files."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="adbreak",
            name="AdBreak jailbreak",
            tagline="Patched ad pages; needs registration and ads.",
            detail=(
                "AdBreak replaces the Kindle's system/.assets folder with a "
                "patched copy so tapping an ad runs the exploit. Covers 5.18.1 to "
                "5.18.5.0.1 on most models, and 5.18.1 only on Paperwhite 4 and "
                "Kindle 10th gen. Needs a registered, ad-enabled Kindle."
            ),
            risk=(
                "Medium. The .assets folder is replaced; Rebirth keeps the original "
                "copy in the workspace and the ads are not disabled."
            ),
            family="Kindle",
        ),
        FirmwareOption(
            id="shadow",
            name="Shadow jailbreak",
            tagline="USB/MTP bug chain for the latest MTP Kindles; no registration and no storage fill.",
            detail=(
                "Shadow uses a USB/MTP bug chain released by Ava in October 2026. "
                "It covers firmware 5.19.4 to 5.19.6 on the Scribe, Scribe 2024, "
                "Colorsoft, Paperwhite 6 and Kindle 12th gen. Rebirth downloads "
                "the official release, checks the mounted firmware and launches "
                "the Shadow tool for this PC."
            ),
            risk=(
                "Low to medium. Rebirth downloads and runs the Shadow tool; keep "
                "the Kindle connected until it finishes. On Windows, approve the "
                "Administrator prompt if it appears."
            ),
            needs=("a PC and a USB cable"),
            family="Kindle",
        ),
    ),
    sources=(
        ("Jailbreaking wizard", "https://kindlemodding.org/jailbreak-wizard.html"),
        ("Kindle jailbreak overview", "https://kindlemodding.org/jailbreaking/"),
        ("WinterBreak guide", "https://kindlemodding.org/jailbreaking/WinterBreak/"),
        ("WinterBreak releases", "https://github.com/KindleModding/WinterBreak/releases"),
        ("WinterBreak2 guide", "https://kindlemodding.org/jailbreaking/WinterBreak2/"),
        ("Nosebleed guide", "https://kindlemodding.org/jailbreaking/Nosebleed/"),
        ("Sanctuary guide", "https://kindlemodding.org/jailbreaking/Sanctuary"),
        ("SpiderCat guide", "https://kindlemodding.org/jailbreaking/SpiderCat"),
        ("Vera guide", "https://kindlemodding.org/jailbreaking/Vera"),
        ("SpringBreak guide", "https://kindlemodding.org/jailbreaking/SpringBreak"),
        ("AdBreak guide", "https://kindlemodding.org/jailbreaking/AdBreak/"),
        ("Methods table (jailbreaks.json)", "https://github.com/KindleModding/kindlemodding.github.io/blob/main/static/jailbreaks.json"),
        ("Shadow guide", "https://kindlemodding.org/jailbreaking/Shadow"),
        ("Shadow source", "https://github.com/KindleModding/Shadow"),
        ("Legacy methods index", "https://kindlemodding.org/jailbreaking/Legacy/"),
    ),
    notes=(
        "This is a jailbreak, not a bootloader unlock: it installs homebrew and "
        "scriptlets, and leaves Amazon's firmware in place. That is the only "
        "public route for current Kindles.",
        "The methods overlap and their ranges differ by model. The auto target "
        "reads system/version.txt from the mounted drive and applies the wizard's "
        "order: SpiderCat, Véra, WinterBreak2, Nosebleed, Sanctuary, WinterBreak, "
        "SpringBreak, AdBreak.",
        "An explicit --option is refused when the mounted firmware is outside that "
        "method's range, instead of copying files that cannot work.",
        "Legacy models (Kindle 4/5, Touch, early Paperwhite, Voyage, early "
        "Oasis) have firmware-specific packages on kindlemodding.org and "
        "MobileRead (KindleBreak, WatchThis, LanguageBreak, 5.6.5 jailbreak, "
        "KUAL/MRPI). They are manual-only and this plan does not download them. "
        "Shadow covers 5.19.4 to 5.19.6 on MTP Kindles. 2026 models (KT7, PW7, "
        "CS2) and Scribe 3 / Scribe Colorsoft enforce dm-verity, so a jailbreak "
        "cannot persist.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


FIRETABLET = Device(
    codename="firetablet",
    name="Fire tablet",
    model="Fire 7 / Fire HD 8 / Fire HD 10",
    year=2024,
    soc="MediaTek (model-dependent)",
    transport=(
        "USB-C or micro-USB. ADB over the cable after Developer Options and USB "
        "debugging are switched on; no opening and no test pads."
    ),
    unlock=(
        "No public bootloader unlock on most Fire OS 6, 7 or 8 tablets. Rebirth "
        "does the no-root work instead: Google Play, certification, a "
        "conservative debloat, and OTA blocking, all reversible with the Restore "
        "target. The 2021 HD 10 / HD 10 Plus is the exception and has its own "
        "entry, trona."
    ),
    unlock_short="ADB tune-up (no root)",
    firmware_note=(
        "Fire OS 6, 7 or 8. Fire OS 6 is Android 7.1 and needs the legacy "
        "Account Manager 7.1.2 and Framework 7.1.2; Fire OS 7 uses Framework 9 "
        "and Fire OS 8 uses Framework 10. The debloat and update targets work "
        "on all three. There is no root or custom ROM for current Fire tablets, "
        "so nothing here touches the bootloader."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="google-play",
            name="Google Play + certification + debloat",
            tagline="Add the Play Store, register it with Google, test an install, then quiet the telemetry and ads.",
            detail=(
                "Installs Google Services Framework, Play Services and the Play "
                "Store from the pinned APK set in the Fire-Tools release, matching "
                "Framework 9 or 10 to the Fire OS generation. Fire OS 6 gets the "
                "legacy Account Manager 7.1.2 and Framework 7.1.2 as well. Then "
                "registers the GSF ID with Google, tests a real install/update "
                "from Play, disables the Amazon metrics, ad-ID and promo "
                "packages, and blocks the OTA client. Amazon's home screen, "
                "Settings, Appstore and account login stay in place."
            ),
            risk=(
                "Low but not zero. Play Services versions age, Fire OS 6 uses a "
                "legacy Google stack, and a Fire OS update can break it. Nothing "
                "is uninstalled, and Restore Amazon apps undoes the package "
                "changes."
            ),
            needs=(
                "Fire OS 6, 7 or 8",
                "USB debugging",
                "about 115 MB for the APK bundle, plus two small APKs on Fire OS 6",
            ),
        ),
        FirmwareOption(
            id="debloat",
            name="Debloat + block updates",
            tagline="A quieter tablet without touching Google or the bootloader.",
            detail=(
                "Disables a short list of Amazon telemetry, advertising-ID and "
                "promotion packages, plus the update client. This is the same "
                "non-root approach Fire Toolbox uses, limited to packages the "
                "community lists agree are safe. Before changing anything it "
                "snapshots the enabled packages, launcher and OTA state; each "
                "batch is checked against HOME, and a failure re-enables the "
                "packages it changed. No APK is installed."
            ),
            risk="Low. Every change is a user-0 disable, reversible with Restore Amazon apps.",
            needs=("USB debugging",),
        ),
        FirmwareOption(
            id="restore",
            name="Restore Amazon apps",
            tagline="Turn every package this plan disabled back on.",
            detail=(
                "Re-enables the OTA and telemetry packages. This is the undo for "
                "both other targets and works after a reboot, because nothing was "
                "uninstalled."
            ),
            risk="Updates and telemetry start again.",
            needs=("USB debugging",),
        ),
    ),
    sources=(
        ("Fire Toolbox (upstream all-in-one)", "https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v45-0.3889604"),
        ("Fire-Tools (open-source APK bundle)", "https://github.com/mrhaydendp/Fire-Tools"),
        ("Google Play on Fire tablets", "https://liliputing.com/hack-your-amazon-fire-tablet-with-fire-toolbox-v10"),
        ("Play Protect certification", "https://support.google.com/googleplay/answer/7165974"),
    ),
    notes=(
        "This is not root and not a custom ROM: Fire OS stays, with its bootloader "
        "locked. That is the only public route on most current tablets.",
        "The 2021 Fire HD 10 / HD 10 Plus (11th gen, KFTRWI / KFTRPWI) is a "
        "separate entry, trona, and the 2020/2022/2024 HD 8 models are onyx and "
        "raspite; the Fire 7 models are ford, austin and mustang. Pick those "
        "for their own unlock plans; this generic plan is for every other Fire "
        "tablet.",
        "Fire OS 6 is the legacy Play path: it uses Android 7.1 Google packages "
        "that Google may stop supporting. The health check tells you whether "
        "Play actually installed and updated an app; if it fails, choose Debloat "
        "instead.",
        "Google registration can take up to 24 hours to clear. An uncertified "
        "status after a working install is a warning, not a failed install.",
        "Fire OS 8 launcher replacement needs an accessibility service "
        "(Launcher Hijack); this plan does not install one.",
        "If the Play install is refused, Fire Toolbox is the upstream tool to "
        "compare against, and its APK set is what Rebirth downloads.",
    ),
    difficulty="easy",
    time_estimate="15-30 minutes",
)


TRONA = Device(
    codename="trona",
    name="Fire HD 10 / HD 10 Plus (11th Generation)",
    model="KFTRWI / KFTRPWI",
    year=2021,
    soc="MediaTek MT8183 (octa-core Cortex-A73/A53, Mali-G72)",
    transport=(
        "USB-C port on the bottom edge. It carries data once USB debugging is "
        "on; no opening and no soldering. Use a USB-A to USB-C cable: LineageOS "
        "recovery does not see a USB-C-to-USB-C cable on some setups."
    ),
    unlock=(
        "Two stages, both run on Windows. GhostLock's root.bat gives a temporary "
        "root shell over adb, then amonet-trona's unlock.bat writes the exploit: "
        "an unlocked bootloader, hacked fastboot and TWRP. The unlock is "
        "persistent; the root shell is gone as soon as the tablet reboots or the "
        "screen is unlocked."
    ),
    unlock_short="GhostLock + amonet-trona",
    firmware_note=(
        "Fire OS 7. Build 4463 (7.3.2.x) is the one the amonet-trona notes show. "
        "Build 4494 (Fire OS 7.3.3.1, PS7331/4494) patches GhostLock, so the "
        "temporary root and with it the unlock are gone from that build. Do not "
        "let the tablet update before it is unlocked."
    ),
    blocked_builds=(4494,),
    known_builds=TRONA_BUILDS,
    blocked_note=(
        "Build {build} is Fire OS 7.3.3.1 (PS7331/4494), which patches GhostLock, "
        "the kernel bug the temporary root needs. Without that root shell "
        "unlock.bat cannot run, and there is no other public unlock for this "
        "tablet. Do not update to it; if the tablet is already there, block OTA "
        "updates and leave it alone."
    ),
    options=(
        FirmwareOption(
            id="lineageos",
            name="LineageOS 24.0 (Android 17, beta) + MindTheGapps 17 arm64 + Magisk 31.1 root",
            tagline="Replace Fire OS with rooted LineageOS 24.0, the optional target on top of the unlock.",
            detail=(
                "Installs bengris32's unofficial LineageOS 24.0 for trona "
                "(published as a beta) through LineageOS recovery: fastboot writes "
                "recovery.img, then the ROM and MindTheGapps 17 arm64 are sideloaded. "
                "Rebirth also extracts boot.img from the ROM ZIP, patches it with "
                "Magisk v31.1 plus the trona skip_initramfs fix, flashes it in "
                "fastboot, and installs the Magisk app. You get Android 17 with "
                "root, a normal launcher, Play Store and the 10.1-inch 1920x1200 "
                "panel. Upstream's known issues: touch may not work on some trona "
                "panel revisions, the tablet does not charge in recovery, and "
                "coming from 18.1 needs a data wipe because 24.0 forces "
                "encryption."
            ),
            risk=(
                "Erases the tablet and removes Fire OS, Alexa and Amazon's apps. "
                "It is a beta: expect bugs. Encryption is forced, so keep the ROM "
                "ZIP and a backup of anything you care about. Root flashes a "
                "patched boot image; reflash the original boot.img if it does not "
                "start."
            ),
            needs=(
                "lineage-24.0-*-trona.zip",
                "recovery.img",
                "MindTheGapps-17.0.0-arm64-*.zip",
                "Magisk-v31.1.apk",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="root",
            name="Root LineageOS 24.0 only (Magisk 31.1)",
            tagline="Already on LineageOS 24.0? Patch boot.img with Magisk 31.1 and keep your data.",
            detail=(
                "For an unlocked trona that already runs LineageOS 24.0. Rebirth "
                "takes the stock boot.img from the LineageOS ZIP, patches it with "
                "Magisk v31.1 and the trona skip_initramfs fix, flashes it in "
                "fastboot, and installs the Magisk app over adb. It does not flash "
                "recovery, erase data, or sideload the ROM or GApps. Use the same "
                "lineage-24.0-*-trona.zip build that is installed so boot.img "
                "matches your LineageOS build."
            ),
            risk=(
                "Medium. Only the boot partition is written, but a mismatched "
                "boot.img or an interrupted flash can stop LineageOS from starting. "
                "Reflash the original boot.img from the LineageOS ZIP in fastboot "
                "to undo root. The tablet must already be unlocked."
            ),
            needs=(
                "lineage-24.0-*-trona.zip (same build as installed LineageOS)",
                "Magisk-v31.1.apk",
                "hacked fastboot (power off, hold VOLUME DOWN, connect USB)",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="unlock",
            name="Unlock + TWRP only (keep Fire OS)",
            tagline="Bootloader unlocked, TWRP installed, Fire OS and your data kept.",
            detail=(
                "The plan turns on USB debugging, checks the build, runs "
                "GhostLock's root.bat for the temporary root shell, checks the "
                "shell, then runs amonet-trona's unlock.bat: a patched LK, an "
                "unlocked fastboot and TWRP in the recovery partition. Fire OS "
                "stays as it is. Afterwards VOLUME UP is TWRP, VOLUME DOWN is "
                "hacked fastboot, and `adb reboot recovery` works from a booted "
                "system. Reflash amonet-trona-v1.2.0.zip in TWRP to update the "
                "exploit later."
            ),
            risk=(
                "The unlock writes boot-chain partitions. A wrong or interrupted "
                "write can brick the tablet; the package's unbrick-step.bat is the "
                "way back while the preloader is still alive."
            ),
            needs=(
                "ghostlock-trona-v1.0.1.zip",
                "amonet-trona-v1.2.0.zip",
                "USB debugging on and the RSA prompt accepted",
            ),
        ),
        FirmwareOption(
            id="google-play",
            name="Google Play + certification + debloat",
            tagline="Add the Play Store, register it with Google, test an install, then quiet the telemetry and ads.",
            detail=(
                "Installs Google Services Framework, Play Services and the Play "
                "Store from the pinned Fire-Tools set, using Framework 9 on Fire "
                "OS 7, then registers the GSF ID with Google, tests a real "
                "install/update from Play, disables the Amazon metrics, ad-ID and "
                "promo packages, and blocks the OTA client. This is the no-root "
                "path and works before or after the unlock."
            ),
            risk=(
                "Low but not zero. Play Services versions age, and a Fire OS "
                "update can break the stack. Nothing is uninstalled, and Restore "
                "Amazon apps undoes the package changes."
            ),
            needs=(
                "Fire OS 7",
                "USB debugging",
                "about 115 MB for the APK bundle",
            ),
        ),
        FirmwareOption(
            id="debloat",
            name="Debloat + block updates",
            tagline="A quieter tablet without touching Google or the bootloader.",
            detail=(
                "Disables a short list of Amazon telemetry, advertising-ID and "
                "promotion packages, plus the update client. Before changing "
                "anything it snapshots the enabled packages, launcher and OTA "
                "state; each batch is checked against HOME, and a failure "
                "re-enables the packages it changed. This is the same work the "
                "generic Fire tablet plan does, and it is the right first move if "
                "the tablet is on build 4494."
            ),
            risk="Low. Every change is a user-0 disable, reversible with Restore Amazon apps.",
            needs=("USB debugging",),
        ),
        FirmwareOption(
            id="restore",
            name="Restore Amazon apps",
            tagline="Turn every package this plan disabled back on.",
            detail=(
                "Re-enables the OTA and telemetry packages. This is the undo for "
                "the other no-root targets and works after a reboot, because "
                "nothing was uninstalled."
            ),
            risk="Updates and telemetry start again.",
            needs=("USB debugging",),
        ),
    ),
    sources=(
        ("Unlock thread (trona)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4805805/"),
        ("Temporary root (GhostLock)", "https://xdaforums.com/t/temp-root-fire-fire-hd-10-fire-hd-10-plus-11th-gen-trona-trona_plus.4805804/"),
        ("LineageOS 24.0 thread", "https://xdaforums.com/t/rom-17-unofficial-lineageos-24-0-for-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4808519/"),
        ("LineageOS 24.0 release", "https://github.com/amazon-oss/releases/releases/tag/lineage-24-trona-v0.1"),
        ("MindTheGapps 17 arm64", "https://github.com/MindTheGapps/17.0.0-arm64/releases"),
        ("TWRP device tree", "https://github.com/R0rt1z2/twrp_device_amazon_mt8183-common"),
    ),
    notes=(
        "11th generation (2021) only: KFTRWI with 3 GB and KFTRPWI with 4 GB, on "
        "MediaTek MT8183. Earlier and later HD 10s are different boards; the "
        "generic Fire tablet entry is the closest thing for them.",
        "Build 4494 (Fire OS 7.3.3.1) patches GhostLock. If the tablet is on it, "
        "there is no temporary root and no unlock; the debloat target can at "
        "least block the OTA client so it does not get worse.",
        "After the temporary root, do not touch the tablet: leave it locked on "
        "the lock screen. Unlocking the screen drops the root shell and the "
        "unlock cannot start.",
        "The tablet does not charge in recovery or in fastboot. Start above 50% "
        "and do not leave it sitting in recovery.",
        "Never write LK, preloader or TZ by hand. Stock firmware goes on through "
        "TWRP, as a .bin renamed to .zip.",
        "Many trona panel revisions exist, so touch may not work under "
        "LineageOS 24.0 on some units. That is upstream's known issue, not "
        "something this plan can fix.",
        "On Windows the hacked fastboot interface may not bind with the standard "
        "driver; the ROM thread links a WinUSB fastboot build for that case.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


KARAT = Device(
    codename="karat",
    name="Fire TV Stick 4K (2nd gen family)",
    model="AFTKRT / AFTKM / AFTMA08C15",
    year=2023,
    soc="MediaTek MT8696D / MT8696T",
    transport=(
        "micro-USB. ADB over the cable after Settings > My Fire TV > Developer "
        "Options > ADB debugging. There is no fastboot on stock Fire OS; after "
        "the unlock, kaeru provides an unlocked fastboot interface over the "
        "same cable."
    ),
    unlock=(
        "Two stages. GhostLock (CVE-2026-43499) gives a temporary root shell "
        "over adb; amonet-karat's unlock.bat then writes kaeru into LK, unlocks "
        "the bootloader and installs TWRP. Magisk, flashed from TWRP, makes the "
        "root persistent. The temporary shell does not survive a reboot; the "
        "unlock does."
    ),
    unlock_short="GhostLock + amonet-karat",
    firmware_note=(
        "Fire OS 8. GhostLock supports 8.1.6.9, 8.1.7.4, 8.1.8.0 and 8.1.8.5; "
        "8.1.8.6 (RS8186/3977) patches it, so a stick that has updated cannot be "
        "unlocked. Read the version in Settings > My Fire TV > About > Fire TV."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="unlock",
            name="Unlock + TWRP + Magisk root",
            tagline="GhostLock, unlock.bat, TWRP, then verify a rooted shell.",
            detail=(
                "Gets the temporary root shell with GhostLock, runs amonet-karat's "
                "unlock.bat to write kaeru and TWRP, installs Magisk from TWRP, "
                "verifies the persistent root with `su -c id`, then blocks Fire OS "
                "updates so they cannot undo it. The unlock does not wipe user "
                "data, but the boot chain is rewritten."
            ),
            risk=(
                "High. A failed bootloader write can brick the stick, and "
                "unbricking needs Linux. Keep the cable connected, do not update "
                "to 8.1.8.6, and read the thread before starting."
            ),
            needs=(
                "ADB debugging",
                "Kindle Fire drivers on Windows",
                "ghostlock-karat ZIP and amonet-karat ZIP from XDA",
            ),
            family="Fire OS",
        ),
    ),
    sources=(
        ("Unlock thread (karat)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-2nd-gen-series-karat-mantra.4798951/"),
        ("Temporary root (GhostLock)", "https://xdaforums.com/t/temp-root-fire-tv-stick-4k-2nd-gen-series-karat-mantra.4798627/"),
        ("amonet, mt8696-karat branch", "https://github.com/R0rt1z2/amonet/tree/mt8696-karat"),
        ("TWRP device tree", "https://github.com/R0rt1z2/twrp_device_amazon_karat"),
        ("Stock firmware", "https://github.com/Pro-me3us/firestick_firmware"),
        ("Magisk", "https://github.com/topjohnwu/Magisk/releases"),
    ),
    notes=(
        "2nd generation only: karat is the Fire TV Stick 4K Max (2nd gen, "
        "AFTKRT, 16 GB, MT8696T); mantra is the Fire TV Stick 4K (2nd gen, "
        "AFTKM, 8 GB, MT8696D); mantra_plus is the Fire TV Stick 4K Plus "
        "(AFTMA08C15, 2025). The 1st gen 4K Max is kara and the 1st gen 4K is "
        "mantis; neither is covered.",
        "Fire OS 8.1.8.6 (RS8186/3977) patches GhostLock. A stick on that build, "
        "or anything newer, cannot take the temporary root, so there is no "
        "unlock for it.",
        "The temporary root is gone after a reboot. Plan the unlock in one "
        "sitting: GhostLock, then unlock.bat, without unplugging or restarting.",
        "TWRP has no touchscreen on a stick: use an OTG mouse and keyboard, or "
        "the `twrp` command over adb (`twrp install`, `twrp reboot`).",
        "Unbricking needs a Linux or WSL host (bootrom-step.sh, then fastboot-step.sh); "
        "Rebirth is Windows-native and cannot do that part.",
    ),
    difficulty="advanced",
    time_estimate="30-60 minutes",
)


FIRETV = Device(
    codename="firetv",
    name="Fire TV Stick / Fire TV",
    model="Fire TV Stick, Stick 4K, Fire TV",
    year=2024,
    soc="MediaTek / Amlogic (model-dependent)",
    transport=(
        "ADB over Wi-Fi on port 5555, or USB on sticks that expose data. Turn on "
        "Settings > My Fire TV > Developer Options > ADB debugging first."
    ),
    unlock=(
        "No universal root on current Fire OS. Rebirth does the reversible no-root "
        "work: debloat and update blocking. The 2nd generation Fire TV Stick 4K "
        "family is the exception and has its own entry, karat."
    ),
    unlock_short="ADB debloat (no root)",
    firmware_note=(
        "Fire OS 6, 7 or 8. The package names below are the ones the community "
        "lists agree on. On builds that protect the OTA client, the step says so "
        "and points at router-level blocking instead."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="debloat",
            name="Debloat + block updates",
            tagline="Remove telemetry, ads and the forced updater; keep Home and streaming.",
            detail=(
                "Connects over ADB, disables a conservative list of Fire TV "
                "telemetry, ACR, ad-ID, recommendation and shopping packages, and "
                "the forced OTA updater where Fire OS allows it. The Amazon home "
                "screen, Settings, Appstore, account login, HDMI inputs and DRM "
                "playback are left alone."
            ),
            risk=(
                "Low. Every package is disabled for user 0, not uninstalled; "
                "Restore Amazon apps brings them back. Fire OS updates may be "
                "protected and refuse to disable."
            ),
            needs=("ADB debugging", "the TV's IP address, unless USB ADB works"),
        ),
        FirmwareOption(
            id="restore",
            name="Restore Amazon apps",
            tagline="Undo the debloat and let updates through again.",
            detail=(
                "Re-enables the packages the debloat target disabled. This is the "
                "same restore path Fire Toolbox and tv-tweak use."
            ),
            risk="Ads, telemetry and updates start again.",
            needs=("ADB debugging",),
        ),
    ),
    sources=(
        ("tv-tweak (ADB debloat)", "https://github.com/26zl/tv-tweak"),
        ("debloatfiretv (package research)", "https://github.com/jannikloehr/debloatfiretv"),
        ("Fire TV 4K bootloader unlock", "https://ftvdb.com/blog/2026-08-20-fire-tv-stick-4k-bootloader-unlock-twrp"),
        ("Fire Toolbox (upstream all-in-one)", "https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v45-0.3889604"),
    ),
    notes=(
        "No root: the bootloader stays locked and Fire OS stays installed. That is "
        "the current state of the art for most Fire TV models.",
        "A custom launcher on Fire OS 8 needs an accessibility service, and the "
        "home screen is protected. This plan does not replace it.",
        "The 2nd gen 4K family (karat/mantra/mantra_plus) has a Windows unlock "
        "entry. sheldon (Stick Lite / 3rd gen), mantis (4K 1st gen) and tank "
        "(Stick 2nd gen) have their own guided Linux entries; this generic plan "
        "is for every other Fire TV.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


# ---------------------------------------------------------------------------
# Shared no-root targets for the newer Fire entries. The wording matches the
# generic Fire tablet and Fire TV plans so every device offers the same
# reversible adb work alongside its own unlock.

def _play_option() -> FirmwareOption:
    return FirmwareOption(
        id="google-play",
        name="Google Play + certification + debloat",
        tagline="Add the Play Store, register it with Google, test an install, then quiet the telemetry and ads.",
        detail=(
            "Installs Google Services Framework, Play Services and the Play "
            "Store from the pinned Fire-Tools APK set, registers the GSF ID "
            "with Google, tests a real install/update from Play, disables the "
            "Amazon metrics, ad-ID and promo packages, and blocks the OTA "
            "client. Amazon's home screen, Settings, Appstore and account stay. "
            "Fire OS 6 gets the legacy Android 7.1 Google pair."
        ),
        risk=(
            "Low but not zero. Play Services versions age and a Fire OS update "
            "can break the stack. Nothing is uninstalled, and Restore Amazon "
            "apps undoes the package changes."
        ),
        needs=("Fire OS 6, 7 or 8", "USB debugging", "about 115 MB for the APK bundle"),
    )


def _debloat_option(tv: bool = False) -> FirmwareOption:
    return FirmwareOption(
        id="debloat",
        name="Debloat + block updates",
        tagline=("Remove telemetry, ads and the forced updater; keep Home and streaming."
                 if tv else "A quieter device without touching Google or the bootloader."),
        detail=(
            "Connects over ADB, disables a conservative list of Amazon "
            "telemetry, ad-ID and promotion packages, and the updater where "
            "Fire OS allows it. The home screen, Settings, Appstore, account "
            "login and playback stay. Before changing anything it snapshots the "
            "enabled packages, launcher and OTA state, and re-enables what it "
            "changed if the device stops responding."
        ),
        risk="Low. Every change is a user-0 disable, reversible with Restore Amazon apps.",
        needs=("USB debugging",),
    )


def _restore_option(tv: bool = False) -> FirmwareOption:
    return FirmwareOption(
        id="restore",
        name="Restore Amazon apps",
        tagline="Undo the debloat and let updates through again.",
        detail=(
            "Re-enables the OTA and telemetry packages this plan disabled. This "
            "is the undo for the debloat target and works after a reboot, "
            "because nothing was uninstalled."
        ),
        risk="Ads, telemetry and updates start again.",
        needs=("USB debugging",),
    )


def _linux_option(detail: str, needs: Tuple[str, ...], risk: str) -> FirmwareOption:
    return FirmwareOption(
        id="linux-unlock",
        name="Unlock + LineageOS",
        tagline="Windows GhostLock prep where it exists, then the BootROM unlock in WSL (or Linux), TWRP and LineageOS.",
        detail=detail,
        risk=risk,
        needs=needs,
        family="Android",
    )


ONYX = Device(
    codename="onyx",
    name="Fire HD 8 / HD 8 Plus (10th Generation)",
    model="KFONWI",
    year=2020,
    soc="MediaTek MT8168 (octa-core Cortex-A53)",
    transport=(
        "USB-C port on the bottom edge. It carries data when USB debugging is "
        "on; no opening and no soldering."
    ),
    unlock=(
        "mali_jit_jm (CVE-2023-6241) gives a temporary root shell, then "
        "amonet-onyx's unlock.bat writes the exploit, unlocks fastboot and "
        "installs TWRP. Both stages run on Windows. Magisk, flashed from TWRP, "
        "makes root persistent."
    ),
    unlock_short="mali_jit_jm + amonet-onyx",
    firmware_note=(
        "Fire OS 7. The onyx thread confirms 7.3.3.1 (PS7331/4463N) and "
        "PS7331/4494; the author says the CVE-2023-6241 temporary root works "
        "on 4494. Build PS7331/4460 uses an older kernel that mali_jit_jm "
        "rejects; Rebirth updates that tablet to PS7331/4494 from the official "
        "local update file with Wi-Fi off. Anything newer is untested, so keep "
        "the tablet off Wi-Fi until it is unlocked."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="lineageos",
            name="Unlock + LineageOS 24.0 (Android 17) + MindTheGapps 17 arm64 + Magisk 31.1 root",
            tagline="Unlock, install LineageOS 24.0, Play Store and Magisk root, and replace Fire OS.",
            detail=(
                "Runs the mali_jit_jm temporary root and amonet-onyx unlock, "
                "then installs the unofficial LineageOS 24.0 for onyx from "
                "amazon-oss/releases through LineageOS recovery: fastboot writes "
                "recovery.img, then the ROM and MindTheGapps 17 arm64 are "
                "sideloaded. It formats user data because Android 17 forces "
                "encryption. You get Android 17 with a normal launcher and Play "
                "Store. Magisk v31.1 then patches boot.img from the ROM ZIP; "
                "fastboot flashes boot and Rebirth installs the Magisk app over "
                "adb. The unlock target still provides TWRP and Magisk root for "
                "Fire OS. Upstream notes that first boot can be slow and that "
                "2 GB models may feel slow with GApps."
            ),
            risk=(
                "Erases the tablet and removes Fire OS and Amazon's apps. The "
                "ROM is unofficial. Never write LK, preloader or TZ; restore "
                "stock only through TWRP."
            ),
            needs=(
                "lineage-24.0-*-onyx.zip",
                "recovery.img",
                "MindTheGapps-17.0.0-arm64-*.zip",
                "Magisk-v31.1.apk",
                "mali_jit_jm.zip and amonet-onyx-v1.0.1.zip from XDA",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="root",
            name="Root LineageOS 24.0 only (Magisk 31.1)",
            tagline="Already on LineageOS 24.0? Flash Magisk and keep your data.",
            detail=(
                "For an unlocked Fire HD 8 / HD 8 Plus (10th gen) that already "
                "runs LineageOS 24.0. Rebirth never checks for or expects Fire "
                "OS. It takes boot.img from the lineage-24.0-*-onyx.zip build, "
                "patches it with Magisk v31.1, flashes boot in hacked fastboot, "
                "reboots and installs the Magisk app over adb. It does not wipe "
                "data, reinstall the ROM or change recovery."
            ),
            risk=(
                "Low. Only the boot partition is patched. If LineageOS does not "
                "start, enter hacked fastboot and flash the original boot.img "
                "from the LineageOS ZIP to undo root."
            ),
            needs=(
                "lineage-24.0-*-onyx.zip",
                "Magisk-v31.1.apk",
                "USB debugging in LineageOS",
            ),
            family="Android",
        ),
        FirmwareOption(
            id="unlock",
            name="Unlock + TWRP + Magisk root (keep Fire OS)",
            tagline="Fire OS only: temporary root, amonet unlock.bat, TWRP, then Magisk for persistent root.",
            detail=(
                "Fire OS only. Gets the temporary root shell with mali_jit_jm, "
                "runs amonet-onyx's unlock.bat to install TWRP and hacked "
                "fastboot, then flashes Magisk v31.1 from TWRP, verifies root "
                "over adb and blocks Fire OS updates. It keeps Fire OS. If the "
                "tablet already runs LineageOS, choose Root LineageOS 24.0 only "
                "(Magisk 31.1) instead. To replace Fire OS with LineageOS, choose "
                "the LineageOS target."
            ),
            risk=(
                "High. A failed bootloader write can brick the tablet, and there "
                "is no working BROM recovery on onyx. Never write LK, preloader "
                "or TZ. Restore stock only through TWRP."
            ),
            needs=(
                "USB debugging",
                "Kindle Fire drivers on Windows",
                "mali_jit_jm.zip and amonet-onyx-v1.0.1.zip from XDA",
                "Magisk-v31.1.apk",
            ),
            family="Fire OS",
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (onyx)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-10th-gen-2020-onyx.4808149/"),
        ("Temporary root (mali_jit_jm, CVE-2023-6241)", "https://xdaforums.com/t/temp-root-fire-fire-hd-8-hd-8-plus-10th-gen-onyx.4808148/"),
        ("LineageOS 24.0 thread", "https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-10th-gen-2020-onyx.4811493/"),
        ("LineageOS 24.0 builds", "https://github.com/amazon-oss/releases/releases/tag/lineage-24-onyx-v0.2"),
        ("TWRP device tree", "https://github.com/R0rt1z2/twrp_device_amazon_onyx"),
        ("Firmware archive", "https://ftvdb.com/firetablet/firmware/com.amazon.onyx.android.os/"),
    ),
    notes=(
        "This is the 2020 10th gen, model KFONWI (Fire HD 8 and HD 8 Plus). "
        "The 12th gen (raspite) and 11th gen HD 10 (trona) use different "
        "packages; do not mix them.",
        "LineageOS 24.0 (Android 17) is unofficial. The LineageOS target "
        "flashes amonet-onyx in TWRP, then LineageOS recovery and sideloads the "
        "ROM and MindTheGapps 17 arm64. LineageOS 18.1 is an older alternative.",
        "After the unlock: VOLUME UP boots TWRP, VOLUME DOWN boots hacked "
        "fastboot, `adb reboot recovery` also reaches TWRP.",
        "Restore stock Fire OS by renaming Amazon's update-kindle-*.bin to "
        ".zip and flashing it in TWRP. Never write LK, preloader or TZ.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


RASPITE = Device(
    codename="raspite",
    name="Fire HD 8 / HD 8 Plus (12th Generation)",
    model="KFRAWI / KFRAPWI / KFRASWI",
    year=2022,
    soc="MediaTek MT8169 (octa-core Cortex-A53)",
    transport=(
        "USB-C port on the bottom edge. It carries data when USB debugging is "
        "on; no opening and no soldering."
    ),
    unlock=(
        "GhostLock (CVE-2026-43499) gives the temporary root shell, then "
        "amonet-raspite's unlock.bat writes the exploit, unlocks fastboot and "
        "installs TWRP. Both stages run on Windows. Magisk, flashed from TWRP, "
        "makes root persistent."
    ),
    unlock_short="GhostLock + amonet-raspite",
    firmware_note=(
        "Fire OS 8. Builds up to 8.3.3.8 (RS8338/3339) are rootable. The "
        "other 8.3.3.8 build, RS8338/3358, patches GhostLock, and so does "
        "anything newer. Read the build number, not just the version."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        FirmwareOption(
            id="unlock",
            name="Unlock + TWRP + Magisk root",
            tagline="GhostLock, amonet unlock.bat, TWRP, then Magisk for persistent root.",
            detail=(
                "Gets the temporary root shell with GhostLock's root.bat, runs "
                "amonet-raspite's unlock.bat to install TWRP and hacked "
                "fastboot, then flashes Magisk v31.1 from TWRP, verifies root "
                "over adb and blocks Fire OS updates. It does not install "
                "LineageOS: that is a separate install through LineageOS "
                "recovery after the unlock."
            ),
            risk=(
                "High. A failed bootloader write can brick the tablet, and there "
                "is no working BROM recovery on raspite. Never write LK, "
                "preloader or TZ. Restore stock only through TWRP."
            ),
            needs=(
                "USB debugging",
                "Kindle Fire drivers on Windows",
                "ghostlock-raspite-v1.0.0.zip and amonet-raspite-v1.1.0.zip from XDA",
                "Magisk-v31.1.apk",
            ),
            family="Fire OS",
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (raspite)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-12th-gen-2022-2024-raspite.4808518/"),
        ("Temporary root (GhostLock, CVE-2026-43499)", "https://xdaforums.com/t/temp-root-amazon-fire-hd-8-hd-8-plus-12th-gen-raspite.4808516"),
        ("LineageOS 24.0 thread", "https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-hd-8-plus-12th-gen-2022-2024-raspite.4809791"),
        ("LineageOS downloads (raspite)", "https://download.lineageos.org/devices/raspite"),
        ("LineageOS 20 (Android 13, closed thread)", "https://xdaforums.com/t/rom-13-unofficial-lineageos-20-0-for-amazon-fire-hd-8-2022-12th-gen-kfrawi-raspite.4809164"),
        ("Firmware archive", "https://ftvdb.com/firetablet/firmware/com.amazon.raspite.android.os/"),
    ),
    notes=(
        "Covers KFRAWI, KFRAPWI and KFRASWI: the 2022 and 2024 12th gen Fire HD "
        "8 and HD 8 Plus. KFRASWI (2024) is confirmed by the unlock thread.",
        "Fire OS 8.3.3.8 has two builds: RS8338/3339 is rootable and "
        "RS8338/3358 patches GhostLock. Anything newer than 3339 has no "
        "temporary root and no unlock.",
        "LineageOS 24.0 is now official for raspite, and LineageOS 20 "
        "(Android 13) builds from the closed XDA thread include KernelSU "
        "variants. Flash the latest amonet-raspite in TWRP first.",
        "After the unlock: VOLUME UP boots TWRP, VOLUME DOWN boots hacked "
        "fastboot, `adb reboot recovery` also reaches TWRP. Restore stock "
        "Fire OS by flashing Amazon's .bin renamed to .zip in TWRP.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


FORD = Device(
    codename="ford",
    name="Fire 7 (5th Generation)",
    model="KFFOWI",
    year=2015,
    soc="MediaTek MT8127 (quad-core Cortex-A7)",
    transport=(
        "micro-USB. USB debugging is on in Fire OS; the BootROM stage also needs "
        "the case opened on newer firmware."
    ),
    unlock=(
        "amonet-ford v1.4.1 via the BootROM exploit. On preloader 5.3.2 and "
        "older, hold the left volume button while plugging in; newer firmware "
        "needs a pin short to ground inside the case. Linux only."
    ),
    unlock_short="amonet-ford (Linux)",
    firmware_note=(
        "Fire OS 5. Old preloaders (Fire OS 5.3.2 and below) use the volume "
        "button; newer ones need the pin short or the Fire OS 5.0.1 downgrade "
        "on 5th gen."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "Rebirth checks the tablet over adb, then runs the BootROM unlock "
            "in WSL on Windows or from Linux, TWRP and the LineageOS 14.1/12.1 "
            "builds (downloaded automatically).",
            ("USB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "pin short or volume-button entry"),
            "High. Opening the case and shorting a pin can damage the board; a "
            "failed BootROM write needs a Linux or WSL recovery.",
        ),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (ford and austin)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-downgrade-fire-7-ford-and-austin.3899860"),
        ("LineageOS 14.1 thread", "https://xdaforums.com/t/rom-unlocked-ford-austin-lineage-14-1-21-jun-2023.3962457"),
        ("FireISO live USB", "https://github.com/amonet-kamakiri/fireiso/releases"),
    ),
    notes=(
        "5th gen 2015, KFFOWI. 1 GB RAM: LineageOS runs, but keep apps light.",
        "Only flash boot and recovery from TWRP. Restore stock with the "
        "thread's stock-recovery.sh and adb sideload.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


AUSTIN = Device(
    codename="austin",
    name="Fire 7 (7th Generation)",
    model="KFAUWI",
    year=2017,
    soc="MediaTek MT8127 (quad-core Cortex-A7)",
    transport=(
        "micro-USB. The tablet has to be opened and a motherboard pin shorted "
        "to ground for the BootROM handshake."
    ),
    unlock=(
        "The same ford/austin thread as the 5th gen: amonet-austin v1.4.1 "
        "from a Linux live USB after the pin short, then TWRP."
    ),
    unlock_short="amonet-austin (Linux)",
    firmware_note=(
        "Fire OS 5. The 7th gen needs the pin-short entry on current firmware; "
        "there is no volume-button shortcut on austin."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "Rebirth checks the tablet over adb, then runs the BootROM unlock "
            "in WSL on Windows or from Linux, TWRP and the LineageOS 14.1/12.1 "
            "builds (downloaded automatically).",
            ("USB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "case opening and pin short"),
            "High. Opening the case and shorting a pin can damage the board; a "
            "failed BootROM write needs a Linux or WSL recovery.",
        ),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (ford and austin)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-downgrade-fire-7-ford-and-austin.3899860"),
        ("LineageOS 14.1 thread", "https://xdaforums.com/t/rom-unlocked-ford-austin-lineage-14-1-21-jun-2023.3962457"),
        ("FireISO live USB", "https://github.com/amonet-kamakiri/fireiso/releases"),
    ),
    notes=(
        "7th gen 2017, KFAUWI (also sold as Fire 7 Kids Edition). 1 GB RAM.",
        "The thread has pin photos; VMs do not work for the BootROM handshake.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


MUSTANG = Device(
    codename="mustang",
    name="Fire 7 (9th Generation)",
    model="KFMUWI",
    year=2019,
    soc="MediaTek MT8163V/B (quad-core Cortex-A53)",
    transport=(
        "micro-USB. USB debugging is on in Fire OS; on newer builds the back "
        "comes off and a testpoint is shorted to enter the BootROM."
    ),
    unlock=(
        "amonet-mustang from a Linux live USB. Fire OS 6.3.1.2 (build "
        "0002517050244) and older can use mtk-su for temporary root first; "
        "newer builds need the hardware pin short."
    ),
    unlock_short="amonet-mustang (Linux)",
    firmware_note=(
        "Fire OS 6. mtk-su works only on 6.3.1.2 (build 0002517050244) and "
        "below. Do not install Fire OS 7: reports say it breaks amonet."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "Rebirth checks the tablet over adb, then runs the BootROM unlock "
            "in WSL on Windows or from Linux, TWRP and the LineageOS "
            "14.1/16.0/18.1 builds from XDA.",
            ("USB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "mtk-su (old builds) or hardware pin short"),
            "High. Opening the case and shorting a point can damage the board; "
            "a failed BootROM write needs a Linux or WSL recovery.",
        ),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock/unbrick thread (mustang)", "https://xdaforums.com/t/fire-7-2019-mustang-unbrick-downgrade-unlock-root.3944365"),
        ("TWRP thread (mustang)", "https://xdaforums.com/t/recovery-mustang-twrp-touch-recovery-fire-7-2019-9th-gen.3949114"),
        ("LineageOS 18.1 thread", "https://xdaforums.com/t/rom-11-0-unofficial-lineageos-18-1-for-amazon-fire-7-2019-mustang.4799483"),
        ("FireISO live USB", "https://github.com/amonet-kamakiri/fireiso/releases"),
    ),
    notes=(
        "9th gen 2019, KFMUWI. Do not use a VM: the thread says to boot a live USB.",
        "Some 2020+ production runs are reported as hardware-fused and may not "
        "unlock even with the pin short.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


SHELDON = Device(
    codename="sheldon",
    name="Fire TV Stick Lite / Fire TV Stick (3rd Generation)",
    model="AFTSS / AFTSSS",
    year=2020,
    soc="MediaTek MT8695D (quad-core Cortex-A53)",
    transport=(
        "micro-USB for power and ADB. No case opening is needed for this route."
    ),
    unlock=(
        "The Fire TV Stick Lite and 3rd gen (sheldon / sheldonp) share one "
        "route: GhostLock root.bat and downgrade.bat on Windows for the "
        "preloader, then kamakiri on a Linux live USB."
    ),
    unlock_short="GhostLock + kamakiri (Linux stage)",
    firmware_note=(
        "Fire OS 7. Fire OS 7.2.7.3 and newer need the GhostLock preloader "
        "downgrade first. GhostLock supports 7.2.3.4 through 7.7.1.7; older "
        "builds can run kamakiri directly."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "Windows GhostLock steps prepare the preloader, then the Linux "
            "kamakiri BootROM stage installs TWRP. LineageOS 20 (Android 13) "
            "comes from amazon-oss/releases (lineage-20-sheldon-v0.5 or newer) "
            "with sheldon-tz-PS7669.zip flashed first. /e/OS T is an alternative. "
            "LineageOS 21+ is not offered (1 GB RAM).",
            ("ADB debugging", "Kindle Fire drivers on Windows", "ghostlock-sheldon-v1.2.0.zip from XDA", "kamakiri-sheldon-1.0.zip and WSL 2 + usbipd-win (or FireISO Linux USB)"),
            "High. The preloader downgrade and BootROM stage can brick the stick; "
            "unbricking also needs Linux. Unlocking drops Widevine to L3, so "
            "Netflix/Prime play in SD.",
        ),
        _debloat_option(tv=True),
        _restore_option(tv=True),
    ),
    sources=(
        ("Unlock thread (sheldon/sheldonp)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-3-and-fire-tv-stick-lite-sheldon-p.4410297/"),
        ("Temp root + preloader downgrade (GhostLock)", "https://xdaforums.com/t/temp-root-downgrade-fire-tv-stick-lite-3rd-gen-sheldon-sheldonp.4800976/"),
        ("Step-by-step unlock guide", "https://xdaforums.com/t/guide-bootloader-unlock-lineageos-20-e-os-fire-tv-stick-sheldon-sheldonp-ghostlock-kamakiri.4804384"),
        ("LineageOS 20 thread", "https://xdaforums.com/t/rom-unofficial-13-lineageos-20-for-fire-tv-stick-lite-3rd-gen-sheldon-p.4792510"),
        ("LineageOS 20 releases", "https://github.com/amazon-oss/releases/releases/tag/lineage-20-sheldon-v0.5"),
    ),
    notes=(
        "Covers Fire TV Stick Lite (AFTSS, sheldon) and Fire TV Stick 3rd gen "
        "(AFTSSS, sheldonp); one LineageOS 20 build covers both.",
        "Windows only runs the GhostLock steps. The kamakiri BootROM stage needs "
        "a Linux live USB (FireISO). If bootrom-step stops at `Recheck rpmb`, "
        "the thread uses `rpmb-sheldon-v2.zip`.",
        "Flash sheldon-tz-PS7669.zip in TWRP first, then LineageOS 20. LineageOS "
        "20 is permissive SELinux; /e/OS T 4.1 is an alternative.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


MANTIS = Device(
    codename="mantis",
    name="Fire TV Stick 4K (1st Generation)",
    model="AFTMM",
    year=2018,
    soc="MediaTek MT8695",
    transport=(
        "micro-USB for power. The unlock needs the case opened, the heatshield "
        "unclipped on the antenna-free side, and CLK/DAT0 shorted to ground."
    ),
    unlock=(
        "kamakiri BootROM exploit (amonet-kamakiri-mantis v2.0.1) from a "
        "Linux live USB with a patched kernel. On Fire OS 6.7.1.1 and newer, "
        "Windows GhostLock downgrade.bat lowers the preloader first."
    ),
    unlock_short="GhostLock downgrade + kamakiri (Linux)",
    firmware_note=(
        "Fire OS 6. Sticks below 6.2.8.7 can run kamakiri directly; 6.7.1.1 "
        "needs the GhostLock preloader downgrade first. Serials with VM190 or "
        "higher have BootROM download mode fused off."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "Windows GhostLock steps (root.bat, downgrade.bat) lower the "
            "preloader, then the Linux kamakiri stage writes TWRP. Rebirth "
            "downloads the LineageOS 14.1 (Android 7.1.2) build for mantis; "
            "known gaps are HDR, Dolby E-AC-3 and Alexa voice search.",
            ("ADB debugging", "Kindle Fire drivers on Windows", "ghostlock-mantis-v1.0.0.zip from XDA", "kamakiri-mantis-v2.0.1.zip, case opening and WSL 2 + usbipd-win (or FireISO Linux USB)"),
            "High. Case opening and pin short can damage the stick, and a failed "
            "preloader write can brick it; unbricking needs Linux. Unlocking "
            "drops Widevine to L3.",
        ),
        _debloat_option(tv=True),
        _restore_option(tv=True),
    ),
    sources=(
        ("Unlock thread (mantis)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-mantis.3978459/"),
        ("Temp root + preloader downgrade (GhostLock)", "https://xdaforums.com/t/temp-root-downgrade-fire-tv-stick-4k-1st-gen-mantis.4808520/"),
        ("LineageOS 14.1 thread", "https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-tv-stick-4k-mantis.4705783"),
        ("FireISO live USB", "https://github.com/amonet-kamakiri/fireiso/releases"),
    ),
    notes=(
        "1st gen Fire TV Stick 4K, AFTMM (mantis). The 2nd gen 4K family "
        "(karat/mantra/mantra_plus) has its own entry.",
        "Sticks whose serial contains VM190 or higher cannot be unlocked with "
        "kamakiri at all.",
        "Only LineageOS 14.1 exists for mantis; there is no LineageOS 20 build.",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


TANK = Device(
    codename="tank",
    name="Fire TV Stick (2nd Generation)",
    model="AFTT",
    year=2016,
    soc="MediaTek MT8127D (quad-core Cortex-A7)",
    transport=(
        "micro-USB for power. The stick must be opened and CLK shorted to shield "
        "ground while plugging in."
    ),
    unlock=(
        "amonet-tank v1.2.2 runs bootrom-step.sh and fastboot-step.sh in WSL "
        "on Windows or from Linux, then TWRP."
    ),
    unlock_short="amonet-tank (WSL / Linux)",
    firmware_note=(
        "Any Fire OS 5 build. Sticks manufactured December 2019 or later have "
        "BootROM download mode disabled and cannot be unlocked."
    ),
    blocked_builds=(),
    known_builds=(),
    options=(
        _linux_option(
            "amonet-tank BootROM unlock in WSL on Windows or from Linux, then "
            "TWRP and the LineageOS 14.1 (Android 7.1.2) build from "
            "amazon-oss/releases (lineage-14.1-tank-v0.2 or newer). Netflix and "
            "Dolby do not work.",
            ("WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "case opening and CLK pin short", "amonet-tank-v1.2.2.zip from XDA"),
            "High. Opening the stick and shorting a pin can damage it; a failed "
            "BootROM write needs a Linux or WSL recovery.",
        ),
        _debloat_option(tv=True),
        _restore_option(tv=True),
    ),
    sources=(
        ("Unlock thread (tank)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-2nd-gen-tank.3907002/"),
        ("LineageOS 14.1 thread", "https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-tv-stick-2nd-gen-tank.4808133"),
        ("LineageOS 14.1 builds", "https://github.com/amazon-oss/releases/releases/tag/lineage-14.1-tank-v0.2"),
        ("FireISO live USB", "https://github.com/amonet-kamakiri/fireiso/releases"),
    ),
    notes=(
        "2nd gen Fire TV Stick, AFTT (tank), 2016. The newer 4K and 4K Max "
        "sticks have their own entries.",
        "Sticks made December 2019 or later cannot be unlocked.",
        "Only LineageOS 14.1 exists for tank (older 12.1 route also exists).",
    ),
    difficulty="advanced",
    time_estimate="60-120 minutes the first time",
)


# ---------------------------------------------------------------------------
# Newer Fire tablets and Sticks with a Windows temporary-root + amonet route.
# They share the same two-stage shape as onyx and raspite: GhostLock (or, on
# maverick, SnuSnuRoot) gives a root shell over adb, then amonet's unlock.bat
# writes the boot chain and TWRP. Magisk makes root stay.

def _windows_unlock_option(detail: str, risk: str, needs: Tuple[str, ...]) -> FirmwareOption:
    return FirmwareOption(
        id="unlock",
        name="Unlock + TWRP + Magisk root",
        tagline="Temporary root, amonet unlock.bat, TWRP, then Magisk for persistent root.",
        detail=detail,
        risk=risk,
        needs=needs,
    )


def _guide_option(
    name: str, detail: str, risk: str, needs: Tuple[str, ...], family: str = "Android"
) -> FirmwareOption:
    """A BootROM unlock route: Rebirth checks the device and runs WSL where it can."""
    return FirmwareOption(
        id="linux-unlock",
        name=name,
        tagline="Rebirth checks the device and firmware, then runs the BootROM stage in WSL (or Linux) where a package exists.",
        detail=detail,
        risk=risk,
        needs=needs,
        family=family,
    )


def _info_option(name: str, detail: str, risk: str = "None. This plan only explains the status.") -> FirmwareOption:
    return FirmwareOption(
        id="info",
        name=name,
        tagline="What this model is and why there is no automatic method.",
        detail=detail,
        risk=risk,
        needs=("The model number from Settings or the label",),
        family="Info",
    )


def _device(
    codename: str,
    name: str,
    model: str,
    year: int,
    soc: str,
    *,
    unlock: str,
    unlock_short: str,
    firmware_note: str,
    options: Tuple[FirmwareOption, ...],
    sources: Tuple[Tuple[str, str], ...],
    notes: Tuple[str, ...],
    display: str = "",
    memory: str = "",
    support: str = "guide",
    product: str = "",
    transport: str = "",
    difficulty: str = "advanced",
    time_estimate: str = "60-120 minutes the first time",
    image: str = "",
) -> Device:
    """Compact constructor for the entries added after the original catalogue."""
    return Device(
        codename=codename,
        name=name,
        model=model,
        product=product,
        year=year,
        soc=soc,
        transport=transport
        or "USB cable to the PC. ADB debugging is needed for the check and the "
        "Windows steps; the BootROM stage needs a Linux live USB.",
        unlock=unlock,
        unlock_short=unlock_short,
        firmware_note=firmware_note,
        blocked_builds=(),
        known_builds=(),
        options=options,
        sources=sources,
        notes=notes,
        difficulty=difficulty,
        time_estimate=time_estimate,
        display=display,
        memory=memory,
        image=image,
        support=support,
    )


QUARTZ = _device(
    "quartz",
    "Fire 7 (12th Generation)",
    "KFQUWI",
    2022,
    "MediaTek MT8168V/B (octa-core Cortex-A53)",
    display="7-inch 1024x600",
    memory="2 GB RAM; 16/32 GB storage",
    support="method",
    unlock=(
        "GhostLock (CVE-2026-43499) gives a temporary root shell, then "
        "amonet-quartz v1.0.0 unlock.bat writes the boot chain, fastboot and "
        "TWRP. Both stages run on Windows; Magisk makes root persistent."
    ),
    unlock_short="GhostLock + amonet-quartz",
    firmware_note=(
        "Fire OS 8. Builds up to 8.3.3.8 (RS8338/3339) are rootable. "
        "RS8338/3358 patches GhostLock, and so does anything newer. Read the "
        "build number before you start."
    ),
    options=(
        _windows_unlock_option(
            "Runs GhostLock root.bat, amonet-quartz's unlock.bat, TWRP, Magisk "
            "31.1 and the root check, then blocks Fire OS updates. LineageOS is "
            "official for quartz and is a separate install after the unlock.",
            "High. A failed bootloader write can brick the tablet. Never write "
            "LK, preloader or TZ by hand. Restore stock only through TWRP.",
            ("USB debugging", "Kindle Fire drivers on Windows", "ghostlock-quartz ZIP and amonet-quartz ZIP", "Magisk-v31.1.apk"),
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (quartz)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-7-12th-gen-2022-quartz.4810061"),
        ("Temporary root (quartz)", "https://xdaforums.com/t/temp-root-amazon-fire-7-12th-gen-quartz.4810054"),
        ("LineageOS wiki (quartz)", "https://wiki.lineageos.org/devices/quartz/"),
        ("Fire OS notice (GhostLock patch)", "https://www.reddit.com/r/AmazonFire/comments/1y0gjbz/important_notice_regarding_bootloader_unlocking/"),
    ),
    notes=(
        "12th gen 2022, KFQUWI. Use this entry for the 2022 Fire 7; the 2024 "
        "Fire HD 8 is raspite and the 9th gen Fire 7 is mustang.",
        "Fire OS 8.3.3.8 build 3358 patches GhostLock. Keep the tablet offline "
        "until the unlock is finished.",
    ),
)


MAVERICK = _device(
    "maverick",
    "Fire HD 10 (9th Generation)",
    "KFMAWI",
    2019,
    "MediaTek MT8183 (octa-core Cortex-A73/A53)",
    display="10.1-inch 1920x1200",
    memory="2/4 GB RAM; 32/64 GB storage",
    support="method",
    unlock=(
        "A temporary root shell (SnuSnuRoot CVE-2019-2181 or the "
        "CVE-2024-31317 variant from the temp-root thread), then "
        "amonet-maverick v1.1.0 unlock.bat writes fastboot and TWRP. Windows "
        "runs both stages; Magisk makes root persistent."
    ),
    unlock_short="temp root + amonet-maverick",
    firmware_note=(
        "Fire OS 7. The working temporary root depends on the exact build: "
        "mtk-su worked on 7.3.1.0 and the newer variants cover later builds. "
        "Read the build and the temp-root thread before you start."
    ),
    options=(
        _windows_unlock_option(
            "Runs the manual temporary root, amonet-maverick's unlock.bat, TWRP, "
            "Magisk 31.1, the root check and OTA blocking. A LineageOS 24 beta "
            "for maverick is published by amazon-oss/releases; flashing it is "
            "a separate manual step after the unlock.",
            "High. A failed bootloader write can brick the tablet. Never write "
            "LK, preloader or TZ. Restore stock only through TWRP.",
            ("USB debugging", "Kindle Fire drivers on Windows", "temp-root package (SnuSnuRoot or CVE-2024-31317)", "amonet-maverick-v1.1.0.zip", "Magisk-v31.1.apk"),
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (maverick)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-9th-gen-2019-maverick.4811708/"),
        ("Temporary root (SnuSnuRoot, CVE-2019-2181)", "https://xdaforums.com/t/temp-root-amazon-fire-hd-10-9th-gen-maverick.4811436/"),
        ("Temporary root (CVE-2024-31317)", "https://xdaforums.com/t/temp-root-fire-hd-10-9th-gen-maverick.4811706"),
        ("LineageOS 24 beta", "https://github.com/amazon-oss/releases/releases/tag/lineage-24-maverick-v0.1"),
    ),
    notes=(
        "9th gen 2019, KFMAWI. The 11th gen 2021 is trona and the 2023 model "
        "is tungsten; the packages are not interchangeable.",
        "The temporary root is lost on reboot. Do the whole unlock in one "
        "sitting and keep the tablet off Wi-Fi.",
    ),
)


SUNSTONE = _device(
    "sunstone",
    "Fire Max 11 (13th Generation)",
    "KFSNWI",
    2023,
    "MediaTek MT8188J (octa-core Cortex-A78/A55)",
    display="11-inch 2000x1200",
    memory="4 GB RAM; 64/128 GB storage",
    support="method",
    unlock=(
        "GhostLock (kernel 5.10, CVE-2026-43499) gives a temporary root "
        "shell, then amonet-sunstone v1.1.0 unlock.bat writes the boot chain, "
        "fastboot and TWRP. Windows runs both stages; Magisk keeps root."
    ),
    unlock_short="GhostLock + amonet-sunstone",
    firmware_note=(
        "Fire OS 8. Builds up to 8.3.3.8 (RS8338/3339) are rootable; "
        "RS8338/3358 patches GhostLock, and later builds do too. Keep it "
        "offline until the unlock is done."
    ),
    options=(
        _windows_unlock_option(
            "Runs GhostLock root.bat, amonet-sunstone's unlock.bat, TWRP, Magisk "
            "31.1, the root check and OTA blocking. LineageOS 24 is official "
            "for sunstone and installs separately after the unlock.",
            "High. A failed bootloader write can brick the tablet. Never write "
            "LK, preloader or TZ. Restore stock only through TWRP.",
            ("USB debugging", "Kindle Fire drivers on Windows", "ghostlock-sunstone ZIP and amonet-sunstone ZIP", "Magisk-v31.1.apk"),
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (sunstone)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-max-11-2023-sunstone.4800303"),
        ("LineageOS / amazon-oss releases", "https://github.com/amazon-oss/releases"),
        ("Fire OS notice (GhostLock patch)", "https://www.reddit.com/r/AmazonFire/comments/1y0gjbz/important_notice_regarding_bootloader_unlocking/"),
    ),
    notes=(
        "Fire Max 11 (2023), KFSNWI. Amazon calls the model 13th generation; "
        "the codename is sunstone, not cairo.",
        "Fire OS 8.3.3.8 build 3358 patches GhostLock. Do not update.",
    ),
)


TUNGSTEN = _device(
    "tungsten",
    "Fire HD 10 (13th Generation)",
    "KFTUWI",
    2023,
    "MediaTek MT8186A (octa-core Cortex-A76/A55)",
    display="10.1-inch 1920x1200",
    memory="3/4 GB RAM; 32/64 GB storage",
    support="method",
    unlock=(
        "GhostLock (CVE-2026-43499) gives a temporary root shell, then "
        "amonet-tungsten v1.1.0 unlock.bat writes fastboot and TWRP. Windows "
        "runs both stages; Magisk keeps root."
    ),
    unlock_short="GhostLock + amonet-tungsten",
    firmware_note=(
        "Fire OS 8. Builds up to 8.3.3.8 (RS8338/3339) are rootable; "
        "RS8338/3358 patches GhostLock. Some units report the secure-boot eFuse "
        "already set, and those cannot be unlocked at all."
    ),
    options=(
        _windows_unlock_option(
            "Runs GhostLock root.bat, amonet-tungsten's unlock.bat, TWRP, Magisk "
            "31.1, the root check and OTA blocking. If the eFuse is set, the "
            "unlock step refuses and says so. LineageOS builds are reported "
            "separately in the community; flashing one is a manual step.",
            "High. A failed bootloader write can brick the tablet, and a set "
            "eFuse blocks the unlock. Never write LK, preloader or TZ.",
            ("USB debugging", "Kindle Fire drivers on Windows", "ghostlock-tungsten ZIP and amonet-tungsten ZIP", "Magisk-v31.1.apk"),
        ),
        _play_option(),
        _debloat_option(),
        _restore_option(),
    ),
    sources=(
        ("Unlock thread (tungsten)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-13th-gen-2023-tungsten.4809028"),
        ("Temporary root (tungsten)", "https://xdaforums.com/t/temp-root-amazon-fire-hd-10-13th-gen-2023-tungsten.4809027"),
        ("eFuse report", "https://github.com/ericsandine/fire-hd10-tungsten-root"),
    ),
    notes=(
        "13th gen 2023, KFTUWI. This is not trona (11th gen 2021) or maverick "
        "(9th gen 2019).",
        "Some units have the secure-boot eFuse set and cannot be unlocked. "
        "Check the unlock thread before you buy or start.",
    ),
)


KARA = _device(
    "kara",
    "Fire TV Stick 4K Max (1st Generation)",
    "AFTKA / K2R2TE",
    2021,
    "MediaTek MT8696 (quad-core Cortex-A55)",
    display="TV output; the stick has no screen",
    memory="2 GB RAM; 8 GB storage",
    support="method",
    image="fire-tv.png",
    unlock=(
        "GhostLock (kernel 4.14, CVE-2026-43499) gives a temporary root "
        "shell over adb, then amonet-kara v1.1.0's unlock.bat writes kaeru "
        "into LK, unlocks fastboot and installs TWRP. Both stages run on "
        "Windows; Magisk makes root persistent."
    ),
    unlock_short="GhostLock + amonet-kara",
    transport=(
        "micro-USB for power and ADB. Enable Settings > My Fire TV > Developer "
        "Options > ADB debugging first. Unbricking needs Linux."
    ),
    firmware_note=(
        "Fire OS 7. GhostLock and amonet-kara support the builds listed in the "
        "two XDA threads; later Fire OS 7 builds and Fire OS 8 patch the route. "
        "Read the build in Settings > My Fire TV > About before you start."
    ),
    options=(
        _windows_unlock_option(
            "Runs GhostLock root.bat for the temporary shell, amonet-kara's "
            "unlock.bat for kaeru and TWRP, then Magisk, a root check and OTA "
            "blocking. TWRP has no touch on a stick: use an OTG mouse or the "
            "twrp commands over adb. Unbricking needs Linux.",
            "High. A failed LK write can brick the stick and unbricking needs "
            "Linux. Keep the cable connected and do not reboot during the run.",
            ("ADB debugging", "Kindle Fire drivers on Windows", "ghostlock-kara ZIP and amonet-kara ZIP", "Magisk-v31.1.apk"),
        ),
        _debloat_option(tv=True),
        _restore_option(tv=True),
    ),
    sources=(
        ("Unlock thread (kara)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-max-1st-gen-kara.4810185/"),
        ("Temporary root (kara)", "https://xdaforums.com/t/temp-root-fire-tv-stick-4k-max-1st-gen-kara.4801361/"),
        ("GhostLock source", "https://github.com/R0rt1z2/GhostLock"),
    ),
    notes=(
        "1st gen 4K Max (2021), AFTKA / K2R2TE. The 2nd gen 4K Max family is "
        "karat; the 1st gen 4K is mantis.",
        "The temporary root is gone after a reboot: plan the unlock in one "
        "sitting, GhostLock then unlock.bat.",
    ),
)


# ---------------------------------------------------------------------------
# Legacy Fire tablets: amonet is Linux-only. The plan checks the model and
# firmware over adb, then gives the exact Linux BootROM steps and the thread's
# ROM links. Every model here is documented as never patched by Amazon.

def _legacy_amonet(
    codename: str,
    name: str,
    model: str,
    year: int,
    soc: str,
    display: str,
    memory: str,
    page: str,
    package: str,
    extra_note: str = "",
    product: str = "",
) -> Device:
    return _device(
        codename,
        name,
        model,
        year,
        soc,
        product=product,
        display=display,
        memory=memory,
        support="guide",
        unlock=(
            "%s from a Linux live USB: bootrom-step.sh enters the BootROM "
            "(hold the right keys or short the test point the thread shows), "
            "then fastboot-step.sh installs TWRP. Rebirth checks the model over "
            "adb and guides that stage." % package
        ),
        unlock_short="%s (Linux)" % package,
        firmware_note=(
            "Amazon never patched this route on %s, so all shipped Fire OS "
            "builds are listed as supported in the thread. %s"
            % (codename, extra_note)
        ),
        options=(
            _guide_option(
                "Unlock + TWRP",
                "Rebirth checks the model over adb, then runs the BootROM "
                "unlock (%s) in WSL on Windows or from Linux, TWRP and the "
                "LineageOS/legacy ROM build when a fixed release exists." % package,
                "High. A wrong package or an interrupted BootROM write can "
                "brick the tablet; unbricking also needs Linux or WSL. Use the "
                "exact package for this model.",
                ("USB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "%s release package" % package),
            ),
            _debloat_option(),
            _restore_option(),
        ),
        sources=(("Unlock thread (%s)" % codename, page),),
        notes=(
            "%d, %s. %s" % (year, model, extra_note or "Keep the tablet offline until the unlock is done."),
            "Rebirth runs the packaged BootROM scripts in WSL on Windows when "
            "WSL 2 and usbipd-win are available, or from Linux, and gives the "
            "source-thread steps for the rest.",
        ),
    )


ARIEL = _legacy_amonet(
    "ariel", "Fire HD 6 (4th Generation)", "KFARWI", 2014,
    "MediaTek MT8135V (dual Cortex-A15 + dual Cortex-A7)",
    "6-inch 1280x800", "1 GB RAM; 8/16 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/",
    "amonet-ariel",
    "2014 4th gen. The prep thread has a Fire OS 5 downgrade route: https://xdaforums.com/t/root-twrp-downgrade-fire-hd7-hd6-ariel.4676003",
)

ASTON = _legacy_amonet(
    "aston", "Fire HD 7 (4th Generation)", "KFASWI", 2014,
    "MediaTek MT8135V (dual Cortex-A15 + dual Cortex-A7)",
    "7-inch 1280x800", "1 GB RAM; 8/16 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/",
    "amonet-ariel",
    "2014 4th gen. The same amonet-ariel package covers the Fire HD 6 and 7.",
)

MEMPHIS = _legacy_amonet(
    "memphis", "Fire HD 8 (5th Generation)", "KFMEWI", 2015,
    "MediaTek MT8135V (dual Cortex-A15 + dual Cortex-A7)",
    "8-inch 1280x800", "1 GB RAM; 8/16 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-10-2015-thebes-and-memphis.4680312",
    "amonet-thempis",
    "2015 5th gen. amonet-thempis covers memphis and thebes.",
)

THEBES = _legacy_amonet(
    "thebes", "Fire HD 10 (5th Generation)", "KFTBWI", 2015,
    "MediaTek MT8135V (dual Cortex-A15 + dual Cortex-A7)",
    "10.1-inch 1280x800", "1 GB RAM; 16/32 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-10-2015-thebes-and-memphis.4680312",
    "amonet-thempis",
    "2015 5th gen. amonet-thempis covers memphis and thebes.",
)

GIZA = _legacy_amonet(
    "giza", "Fire HD 8 (6th Generation)", "KFGIWI", 2016,
    "MediaTek MT8163V/B (quad Cortex-A53)",
    "8-inch 1280x800", "1.5 GB RAM; 8/16 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2016-giza.4303443",
    "amonet-giza",
    "2016 6th gen.",
)

DOUGLAS = _legacy_amonet(
    "douglas", "Fire HD 8 (7th Generation)", "KFDOWI", 2017,
    "MediaTek MT8163V/B (quad Cortex-A53)",
    "8-inch 1280x800", "2 GB RAM; 16/32 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2017-douglas.3962846/",
    "amonet-douglas",
    "2017 7th gen.",
)

SUEZ = _legacy_amonet(
    "suez", "Fire HD 10 (7th Generation)", "KFSUWI", 2017,
    "MediaTek MT8173M (dual Cortex-A72 + dual Cortex-A53)",
    "10.1-inch 1920x1200", "2 GB RAM; 32/64 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-10-2017-suez.3913639",
    "amonet-suez",
    "2017 7th gen.",
)

KARNAK = _legacy_amonet(
    "karnak", "Fire HD 8 (8th Generation)", "KFKAWI", 2018,
    "MediaTek MT8163V/B (quad Cortex-A53)",
    "8-inch 1280x800", "1.5 GB RAM; 16/32 GB storage",
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2018-karnak-amonet-3.3963496",
    "amonet-karnak",
    "2018 8th gen. mtk-su also gives temporary root on Fire OS 6.3.1.2; the amonet route covers all builds.",
)


# ---------------------------------------------------------------------------
# Echo and Fire TV models with a public but advanced route. They are plan-first:
# Rebirth checks model and firmware over adb and then gives the exact steps.

def _guide_device(
    codename: str,
    name: str,
    model: str,
    year: int,
    soc: str,
    image: str,
    unlock: str,
    unlock_short: str,
    firmware_note: str,
    detail: str,
    risk: str,
    needs: Tuple[str, ...],
    page: str,
    notes: Tuple[str, ...],
    display: str = "",
    memory: str = "",
    product: str = "",
    support: str = "guide",
    extra_sources: Tuple[Tuple[str, str], ...] = (),
) -> Device:
    return _device(
        codename,
        name,
        model,
        year,
        soc,
        product=product,
        display=display,
        memory=memory,
        unlock=unlock,
        unlock_short=unlock_short,
        firmware_note=firmware_note,
        options=(
            _guide_option("Unlock + TWRP", detail, risk, needs),
            _debloat_option(tv="fire tv" in name.lower()),
            _restore_option(tv="fire tv" in name.lower()),
        ),
        sources=(("Unlock thread (%s)" % codename, page),) + extra_sources,
        notes=notes,
        image=image,
        support=support,
    )


ATHENA = _guide_device(
    "athena", "Echo Show 8 (2nd Generation)", "A8H3N2 / AEOAT", 2021, "MediaTek MT8183",
    "echo-show.png",
    "saiyaku-athena v1.1.1 reads the serial port pads (TP103 TX, TP104 RX), "
    "unlocks the bootloader and installs TWRP. No soldering to the SoC is "
    "needed if the test pads can be probed.",
    "saiyaku-athena (serial pads)",
    "Fire OS 6. The saiyaku profiles cover builds 7561 to 7574. Read the "
    "build and the device notes before opening the Show.",
    "The saiyaku-athena thread has the pad map and Linux steps. Rebirth "
    "checks the model over adb, then guides the serial-port stage, unlock "
    "and TWRP, and downloads the LineageOS build for athena.",
    "High. Opening the Show and probing pads can damage it, and the BootROM "
    "stage needs Linux. Do not try this without the thread's photos.",
    ("Opening the Show and a Linux live USB", "saiyaku-athena v1.1.1 from XDA", "serial adapter or probes for TP103/TP104"),
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-2nd-gen-2021-athena.4804958/",
    ("The 2019 Show 8 is crown and has a Windows route. This entry is the 2021 2nd gen only.",),
    display="8-inch 1280x800", memory="2 GB RAM; 8 GB storage", product="athena",
    extra_sources=(("Device notes (athena)", "https://github.com/Gamer92000/echo-dot-assist/blob/main/devices/athena/README.md"),),
)

CUPCAKE = _guide_device(
    "cupcake", "Echo Input", "C1125P / AEOCK", 2018, "MediaTek MT8516", "echo-speaker.png",
    "kamakiri-cupcake v1.0.0 reaches the BootROM over micro-USB and installs "
    "TWRP. No soldering is needed on this model.",
    "kamakiri-cupcake (WSL / Linux)",
    "Fire OS 5. The kamakiri route works on the shipped builds; keep the "
    "Echo Input offline until the unlock is done.",
    "Rebirth checks the model over adb, then runs kamakiri-cupcake's "
    "bootrom-step.sh and fastboot-step.sh in WSL 2 with usbipd-win on Windows "
    "or from Linux, then TWRP.",
    "High. A failed BootROM write needs a Linux or WSL recovery; use the exact "
    "package for this model.",
    ("ADB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "kamakiri-cupcake-v1.0.0.zip from XDA"),
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-input-2018-cupcake.4797603/",
    ("Echo Input (2018), no speaker: it needs an external speaker or headphones.",),
    product="cupcake",
)

BROWNIE = _guide_device(
    "brownie", "Echo Dot (4th Generation)", "B7W64E / AEOBN", 2020, "MediaTek MT8512BAAV", "echo-speaker.png",
    "Community bl2/USB-loader unlock (Gamer92000's firebreak fork): soldered "
    "USB test pads, then ram-boot the access loader and write rooted slot B.",
    "bl2 / USB-loader (soldered pads)",
    "Fire OS 6. The community support is one confirmed unit, so treat the "
    "build and model as experimental.",
    "The firebreak fork's devices.md and MODELS.md have the pad locations and "
    "`unlock --device brownie` steps. Rebirth does not automate soldering; "
    "the plan explains the route and checks the model over adb.",
    "High. Soldering to the main board can destroy the Dot, and the route is community-supported only.",
    ("Micro-soldering tools and USB test pads", "a Linux live USB", "Gamer92000/firebreak fork"),
    "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md",
    ("Only one unit is confirmed in the community notes. The Dot 4 with Clock (ganache) is not supported.",),
    product="brownie",
    extra_sources=(("Model notes", "https://github.com/Gamer92000/echo-dot-assist/blob/main/devices/MODELS.md"),),
)

CANNOLI = _guide_device(
    "cannoli", "Echo Dot (5th Generation)", "C2N6L4 / AEOCA", 2022, "MediaTek MT8519", "echo-speaker.png",
    "bl2-cannoli v1.0.0 / firebreak community route: soldered USB pads and a "
    "U-Boot FIT check bypass (CVE-2026-46728).",
    "bl2-cannoli (soldered pads)",
    "Fire OS 6. Check the firebreak README and Pinna docs for the builds covered; the community route is new.",
    "The firebreak README and Pinna device docs give the exact `unlock --device cannoli` steps and pads. Rebirth checks the model over adb and guides them.",
    "High. Soldering and a new exploit can brick the Dot; support is community-level.",
    ("Micro-soldering tools and USB pads", "a Linux live USB", "firebreak release with cannoli support"),
    "https://github.com/bboe/firebreak",
    ("The Dot 5 with Clock (cheesecake) and Echo Pop (churro) have no public method.",),
    product="cannoli",
    extra_sources=(("Pinna device docs", "https://getpinna.dev/docs/devices"),),
)

LASER = _guide_device(
    "laser", "Echo (4th Generation)", "L4S3RE", 2020, "MediaTek MT8512", "echo-speaker.png",
    "Gamer92000's firebreak fork supports `unlock --device laser`: a "
    "RAM-booted access loader writes rooted slot B.",
    "firebreak fork (laser)",
    "Fire OS 6. Community-supported; check the fork's docs for the covered builds.",
    "Use the fork's `unlock --device laser` steps. Rebirth checks the model over adb and guides the route; it does not automate the fork.",
    "High. Experimental community route.",
    ("ADB access", "Gamer92000/firebreak fork"),
    "https://github.com/bboe/firebreak",
    ("Echo 4th gen (2020) with the spherical design. Not radar (2nd gen).",),
    product="laser",
    extra_sources=(("Fork device docs", "https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md"),),
)

BUELLER = _guide_device(
    "bueller", "Fire TV (1st Generation)", "AFTB / CL1130", 2014, "Qualcomm APQ8064T", "fire-tv.png",
    "cuber (CVE-2014-0973) bootloader unlock, then TWRP and custom ROMs via "
    "fastboot. Only firmware 51.1.0.2 and older is vulnerable.",
    "cuber (legacy, old firmware)",
    "Fire OS 3: only firmware 51.1.0.2 and earlier can use cuber. Newer firmware closes it.",
    "The XDA bueller thread has the cuber package and fastboot steps. Rebirth checks the model over adb and guides the route.",
    "High. Wrong firmware bricks the box; cuber only works on old builds.",
    ("Fire OS 51.1.0.2 or older", "a Linux or Windows PC with fastboot"),
    "https://xdaforums.com/t/firetv-1-bueller-full-bootloader-unlock.3031867",
    ("Fire TV 1st gen box (2014), not the Stick (montoya).",),
    display="TV output", memory="2 GB RAM; 8 GB storage", product="bueller",
)

SLOANE = _guide_device(
    "sloane", "Fire TV (2nd Generation)", "AFTS / DV83WY", 2015, "MediaTek MT8173C", "fire-tv.png",
    "amonet-sloane unlock and TWRP in WSL on Windows or from Linux. Amazon never patched it.",
    "amonet-sloane (WSL / Linux)",
    "Fire OS 5: all builds are listed as supported by the amonet-sloane thread.",
    "Rebirth checks the model over adb, then runs the amonet-sloane bootrom-step.sh and fastboot-step.sh in WSL 2 with usbipd-win on Windows or from Linux, then TWRP and a ROM from the thread.",
    "High. A failed BootROM write needs a Linux or WSL recovery.",
    ("ADB debugging", "WSL 2 + usbipd-win, or a Linux live USB (FireISO)", "amonet-sloane from XDA"),
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2-sloane.4222331/",
    ("Fire TV 2nd gen box (2015). Not the pendant or Cube.",),
    display="TV output", memory="2 GB RAM; 8 GB storage", product="sloane",
)

NEEDLE = _guide_device(
    "needle", "Fire TV (3rd Generation)", "AFTN / LDC9WZ", 2017, "Amlogic S905Z", "fire-tv.png",
    "firefu root and unlock, only if the firmware is Fire OS 6.2.5.8 or older.",
    "firefu (old firmware)",
    "Fire OS 6: firefu works only up to 6.2.5.8. Later builds patch it.",
    "The firefu XDA thread has the package and USB steps. Rebirth checks model and firmware over adb and guides the procedure.",
    "High. Firmware above 6.2.5.8 cannot use firefu.",
    ("Fire OS 6.2.5.8 or older", "USB-A male to male cable or ADB access"),
    "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
    ("Fire TV 3rd gen pendant (2017).",),
    display="TV output", memory="2 GB RAM; 8 GB storage", product="needle",
)

STARK = _guide_device(
    "stark", "Fire TV Cube (1st Generation)", "AFTA / EX69VW", 2018, "Amlogic S905Z", "fire-tv.png",
    "firefu root and unlock, only if the firmware is Fire OS 6.2.5.8 or older.",
    "firefu (old firmware)",
    "Fire OS 6: firefu works only up to 6.2.5.8. Later builds patch it.",
    "The firefu XDA thread has the package and USB steps. Rebirth checks model and firmware over adb and guides the procedure.",
    "High. Firmware above 6.2.5.8 cannot use firefu.",
    ("Fire OS 6.2.5.8 or older", "USB-A male to male cable or ADB access"),
    "https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/",
    ("Fire TV Cube 1st gen (2018).",),
    display="TV output", memory="2 GB RAM; 16 GB storage", product="stark",
)

RAVEN = _guide_device(
    "raven", "Fire TV Cube (2nd Generation)", "AFTR / A78V3N", 2019, "Amlogic S922X", "fire-tv.png",
    "amonet-raven unlock and TWRP up to PS7292; on newer builds GhostLock "
    "gives a temporary root shell (PS7713).",
    "amonet-raven / GhostLock",
    "Fire OS 7: amonet works up to PS7292. On PS7713 and nearby builds only the GhostLock temp-root port is listed.",
    "The raven thread gives amonet bootrom-step.sh and fastboot-step.sh; the temp-root thread gives the GhostLock steps for newer builds. Rebirth checks model and firmware over adb and guides the matching route.",
    "High. BootROM work needs Linux, and a wrong preloader write can brick the Cube.",
    ("ADB debugging", "a Linux live USB (FireISO)", "amonet-raven or the GhostLock raven package from XDA"),
    "https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2nd-gen-cube-raven-ps7242.4445971/",
    ("Fire TV Cube 2nd gen (2019).",),
    display="TV output", memory="2 GB RAM; 16 GB storage", product="raven",
    extra_sources=(("Temp root (GhostLock, raven)", "https://xdaforums.com/t/temp-root-firetv-3rd-gen-cube-gazelle-ps7715-2nd-gen-cube-raven-ps7713.4799743/"),),
)

GAZELLE = _guide_device(
    "gazelle", "Fire TV Cube (3rd Generation)", "AFTGAZL / GA5Z9L", 2022, "Amlogic POP1-G", "fire-tv.png",
    "gazelle_unlock v1.2: gazl_ghostlock gives a temporary root shell, "
    "gazl_unlock.sh writes TWRP and Magisk and enables unrestricted fastboot/ADNL.",
    "gazelle_unlock (GhostLock)",
    "Fire OS 7: supported up to PS7717. Later builds are not covered.",
    "The gazelle thread has the Windows/Linux steps: run gazl_ghostlock, then gazl_unlock.sh, then install Magisk and TWRP. Rebirth checks model and firmware over adb and guides it.",
    "High. A failed bootloader write can brick the Cube.",
    ("ADB debugging", "gazelle_unlock v1.2 from XDA", "a PC with adb and fastboot"),
    "https://xdaforums.com/t/unlock-magisk-twrp-firetv-3nd-gen-cube-gazelle-ps7717.4800530/",
    ("Fire TV Cube 3rd gen (2022), PS7717 or older.",),
    display="TV output", memory="2 GB RAM; 16 GB storage", product="gazelle",
)

THOR = _guide_device(
    "thor", "Fire HDX 7 (3rd Generation)", "KFTHWI / KFTHWA", 2013, "Qualcomm APQ8074", "fire-tablet.png",
    "Legacy Qualcomm aboot bootloader unlock on old firmware, then TWRP and "
    "custom ROMs. Root on 3.2.8 and older via towelroot; 4.x needs 4.5.2.",
    "aboot unlock (legacy)",
    "Fire OS 3/4: old firmware only. 4.x root needs build 4.5.2; newer builds close the route.",
    "The HDX unlock threads have the aboot commands and firmware limits. Rebirth checks the model over adb and guides the manual fastboot steps.",
    "High. Wrong firmware or a bad aboot write bricks the tablet.",
    ("Old Fire OS build (3.2.8 or 4.5.2 depending on root step)", "a PC with adb and fastboot"),
    "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
    ("2013 HDX 7, Qualcomm APQ8074. The 2014 HDX 8.9 (saturn) has no bootloader unlock.",),
    display="7-inch 1920x1200", memory="2 GB RAM; 16/32/64 GB storage", product="thor",
)

APOLLO = _guide_device(
    "apollo", "Fire HDX 8.9 (3rd Generation)", "KFAPWI / KFAPWA", 2013, "Qualcomm APQ8074", "fire-tablet.png",
    "Legacy Qualcomm aboot bootloader unlock on old firmware, then TWRP and "
    "custom ROMs. Root on 3.2.8 and older via towelroot; 4.x needs 4.5.2.",
    "aboot unlock (legacy)",
    "Fire OS 3/4: old firmware only. 4.x root needs build 4.5.2; newer builds close the route.",
    "The HDX unlock threads have the aboot commands and firmware limits. Rebirth checks the model over adb and guides the manual fastboot steps.",
    "High. Wrong firmware or a bad aboot write bricks the tablet.",
    ("Old Fire OS build (3.2.8 or 4.5.2 depending on root step)", "a PC with adb and fastboot"),
    "https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982",
    ("2013 HDX 8.9, Qualcomm APQ8074. The 2014 HDX 8.9 (saturn) has no bootloader unlock.",),
    display="8.9-inch 2560x1600", memory="2 GB RAM; 16/32/64 GB storage", product="apollo",
)


ROOK = _device(
    "rook",
    "Echo Spot (1st Generation)",
    "VN94DQ / AEORK",
    2017,
    "MediaTek MT8163V (quad Cortex-A53)",
    product="rook",
    display="2.5-inch round screen",
    memory="512 MB RAM; 8 GB storage",
    support="method",
    unlock=(
        "firebreak drives amonet-rook v2.0.0 over the micro-USB port. It "
        "installs TWRP and roots Fire OS 5.5.6.9, or returns the Spot to stock."
    ),
    unlock_short="firebreak (amonet-rook)",
    transport="micro-USB power/data cable on the back. No opening or soldering.",
    firmware_note=(
        "Fire OS 5. firebreak supports the Spot through its `unlock fireos5` "
        "target (5.5.6.9). Keep the Spot offline until the unlock is done."
    ),
    options=(
        FirmwareOption(
            id="fireos5",
            name="Rooted Fire OS 5.5.6.9 + TWRP (firebreak)",
            tagline="Unlock the Spot, install amonet-rook and TWRP, and root the Fire OS build.",
            detail=(
                "Runs `firebreak unlock fireos5`: amonet-rook v2.0.0, TWRP and "
                "root adb on Fire OS 5.5.6.9. The Spot keeps its setup, and "
                "`adb shell id -u` returns 0 afterwards."
            ),
            risk="Medium. Writes the boot chain; firebreak can resume a stopped run. Keep the cable and power connected.",
            needs=("micro-USB data cable", "uv or a firebreak install"),
        ),
        FirmwareOption(
            id="stock",
            name="Return to stock",
            tagline="Amazon's Fire OS, locked again.",
            detail="`firebreak stock` writes a stock build and erases the Spot. Use it to undo the unlock or hand it on.",
            risk="Erases the Spot and locks the bootloader again.",
        ),
    ),
    sources=(
        ("Unlock thread (rook)", "https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-spot-2017-rook.4754878/"),
        ("firebreak (Windows automation)", "https://github.com/bboe/firebreak"),
    ),
    notes=(
        "Echo Spot 1st gen (2017), round screen, codename rook. The 2024 Spot "
        "(baklava) has no public method.",
    ),
    difficulty="easy",
    time_estimate="15-30 minutes",
)


# ---------------------------------------------------------------------------
# Models with only a legacy/partial route or no public method. They are in the
# wiki so a search before purchase or plug-in gives a clear answer.

def _unsupported(
    codename: str,
    name: str,
    model: str,
    year: int,
    soc: str,
    image: str,
    status: str,
    detail: str,
    notes: Tuple[str, ...],
    page: str = "",
    display: str = "",
    memory: str = "",
    product: str = "",
) -> Device:
    return _device(
        codename,
        name,
        model,
        year,
        soc,
        product=product,
        display=display,
        memory=memory,
        unlock=detail,
        unlock_short="No public method" if status == "none" else "Limited legacy route only",
        firmware_note=detail,
        options=(_info_option("No public root/jailbreak" if status == "none" else "Legacy/limited route only", detail),),
        sources=(("Reference (%s)" % codename, page or "https://bitbyte.miraheze.org/wiki/Amazon_device_codenames"),),
        notes=notes,
        image=image,
        support=status,
        difficulty="not supported",
        time_estimate="n/a",
    )


SATURN = _unsupported(
    "saturn", "Fire HDX 8.9 (4th Generation)", "KFSAWI / KFSAWA", 2014, "Qualcomm MSM8084", "fire-tablet.png", "limited",
    "Root only on old firmware (4.5.3 to 5.1.1) via KingRoot 4.8. No bootloader unlock, no Safestrap and no custom ROMs exist for saturn.",
    ("The 2013 HDX 8.9 is apollo and can unlock its bootloader. This 2014 model cannot.",),
    display="8.9-inch 2560x1600", memory="2 GB RAM; 16/32/64 GB storage", product="saturn",
)

MONTOYA = _unsupported(
    "montoya", "Fire TV Stick (1st Generation)", "AFTM / W87CUN", 2014, "Broadcom BCM28155", "fire-tv.png", "limited",
    "No bootloader unlock. Only legacy root (KingRoot/dirtycow) with TWRP through 2ndinit on Fire OS 5.2.1.x and older; newer builds need hardware eMMC work.",
    ("The Fire TV 1st gen box (bueller) has a cuber unlock; the 1st gen Stick does not.",),
    display="TV output", memory="1 GB RAM; 8 GB storage", product="montoya",
)

SOHO = _unsupported(
    "soho", "Fire HD 7 (3rd Generation)", "KFSOWI", 2013, "TI OMAP4", "fire-tablet.png", "limited",
    "Legacy KitKat-era root and ROM scene only. There is no amonet port; newer builds have no reliable root.",
    ("Not to be confused with Fire HD 7 4th gen (aston), which has amonet-ariel.",),
    display="7-inch 1280x800", memory="1 GB RAM; 8/16 GB storage", product="soho",
)

CALLIE = _unsupported(
    "callie", "Fire TV Stick 4K Select", "AFTCA", 2025, "MediaTek MT8698 (Vega OS)", "fire-tv.png", "none",
    "No public method. This Stick runs Vega OS, not Android: ADB and Android exploits do not apply, and only firmware analysis exists.",
    ("Vega OS is Linux/Yocto-based. Do not follow Fire OS ADB guides for this model.",),
    display="TV output", memory="2 GB RAM; 8 GB storage", product="callie",
)

CALYPSO = _unsupported(
    "calypso", "Fire TV Stick HD (2nd Generation)", "AFTCA2", 2026, "MediaTek (Vega OS)", "fire-tv.png", "none",
    "No public method. Vega OS device: no ADB root and no Android bootloader route.",
    ("The 2024 Fire TV Stick HD is sheldon hardware; this 2026 model is Vega OS.",),
    display="TV output", product="calypso",
)

CRUMPET = _unsupported(
    "crumpet", "Echo Dot (3rd Generation) Refresh", "C78MP8", 2019, "MediaTek MT8516", "echo-speaker.png", "none",
    "No public method. Its bootrom reports like a donut, but firebreak starts the donut route and then stops; no kit unlocks crumpet.",
    ("The 2018 Dot 3 (donut, D9N29T) has a firebreak route. This refresh does not.",),
    product="crumpet",
)

CHURRO = _unsupported(
    "churro", "Echo Pop", "C2H4R9", 2023, "MediaTek MT8519AAA", "echo-speaker.png", "none",
    "No public root or unlock.",
    ("No community route is published for churro.",),
    product="churro",
)

GANACHE = _unsupported(
    "ganache", "Echo Dot (4th Generation) with Clock", "B7W644", 2020, "MediaTek MT8512", "echo-speaker.png", "none",
    "No public root or unlock. Only the plain Dot 4 (brownie) has the community soldered-pad route.",
    ("Not supported by the brownie firebreak fork.",),
    product="ganache",
)

CHEESECAKE = _unsupported(
    "cheesecake", "Echo Dot (5th Generation) with Clock", "C4E8S3", 2022, "MediaTek MT8519", "echo-speaker.png", "none",
    "No public root or unlock. Only the plain Dot 5 (cannoli) has a community route.",
    ("Not supported by the cannoli route.",),
    product="cheesecake",
)

CROISSANT = _unsupported(
    "croissant", "Echo Flex", "C77A68", 2019, "MediaTek MT8516", "echo-speaker.png", "none",
    "No public root or unlock.",
    ("No community route is published for croissant.",),
    product="croissant",
)

OCTAVE = _unsupported(
    "octave", "Echo Studio", "O2T2V3", 2019, "MediaTek MT8516", "echo-speaker.png", "none",
    "No public root or unlock for the Echo Studio (1st or 2nd gen).",
    ("The 2025 Echo Studio 2nd gen runs a different platform and also has no method.",),
    product="octave",
)

HYPOS = _unsupported(
    "hypnos", "Echo Show 5 (3rd Generation)", "H97N6S", 2023, "MediaTek MT8169BV (Vega OS)", "echo-show.png", "none",
    "No public method. Runs Vega OS, not Android; ADB unlock guides do not apply.",
    ("The 2019 and 2021 Show 5 models (checkers, cronos) have Windows unlock routes. This 2023 model does not.",),
    display="5.5-inch 960x480", product="hypnos",
)

RHODES = _unsupported(
    "rhodes", "Echo Show 8 (3rd Generation)", "R85SD6", 2023, "Amlogic POP1-R", "echo-show.png", "none",
    "No public root or unlock.",
    ("The 2019 Show 8 (crown) has a Windows route and the 2021 Show 8 (athena) has a manual serial-pad route. This 2023 model has none.",),
    display="8-inch 1280x800", product="rhodes",
)

THEIA = _unsupported(
    "theia", "Echo Show 10 (3rd Generation)", "T4E4AT", 2021, "MediaTek MT8183V / MT8512", "echo-show.png", "none",
    "No public method. Same MT8183 family as athena, but no port or unlock is published.",
    ("Do not use athena or crown packages on this model.",),
    display="10.1-inch 1280x800 rotating", memory="2 GB RAM", product="theia",
)

HOYA = _unsupported(
    "hoya", "Echo Show 15 (1st Generation)", "H6Y2A5", 2021, "Amlogic POP1-C", "echo-show.png", "none",
    "No public root or unlock.",
    ("The 2024 Show 15 2nd gen (cypress) also has no method.",),
    display="15.6-inch 1920x1080", product="hoya",
)

BAKLAVA = _unsupported(
    "baklava", "Echo Spot (2nd Generation)", "BV84J9", 2024, "MediaTek MT8519 (Vega OS)", "echo-show.png", "none",
    "No public method. Vega OS device.",
    ("The 2017 Spot (rook) has a firebreak route; this 2024 model does not.",),
    display="2.83-inch round screen", product="baklava",
)

KNIGHT = _unsupported(
    "knight", "Echo Show (1st Generation)", "MW46WB", 2017, "Intel Atom x5-Z8350", "echo-show.png", "none",
    "No known root or unlock.",
    ("The 2017 first Show is a different board from the Show 5 (checkers). It has no public unlock.",),
    display="7-inch 1024x600", product="knight",
)

BISHOP = _unsupported(
    "bishop", "Echo Show (2nd Generation)", "DW84JL", 2018, "Intel Atom x5-Z8350", "echo-show.png", "none",
    "No public root or unlock.",
    ("The 2018 Show 2nd gen has no published method.",),
    display="10.1-inch 1280x800", product="bishop",
)

SONAR = _unsupported(
    "sonar", "Echo Plus (1st Generation)", "ZE39KL", 2017, "MediaTek MT8163V", "echo-speaker.png", "none",
    "No public root or unlock.",
    ("The 2nd gen Echo Plus (lidar) also has no method.",),
    product="sonar",
)

LIDAR = _unsupported(
    "lidar", "Echo Plus (2nd Generation)", "L9D29R", 2018, "MediaTek MT8516B", "echo-speaker.png", "none",
    "No public root or unlock.",
    ("No community route is published for lidar.",),
    product="lidar",
)

MADELEINE = _unsupported(
    "madeleine", "Echo Show 8 (4th Generation)", "R2S8N3", 2024, "MediaTek (Vega OS)", "echo-show.png", "none",
    "No public method. Runs Vega OS.",
    ("The 2019 Show 8 (crown) has a Windows route. This 2024 model does not.",),
    product="madeleine",
)

MACAROON = _unsupported(
    "macaroon", "Echo Dot Max", "D3H3L6", 2025, "MediaTek (Vega OS)", "echo-speaker.png", "none",
    "No public method. Runs Vega OS.",
    ("Not related to the Dot 2 (biscuit) or Dot 3 (donut) routes.",),
    product="macaroon",
)


# Hardware facts for the original entries, filled by codename so the searchable
# wiki and the detected-device panel show specs for every device, not only the
# models added later.
_ORIGINAL_SPECS = {
    "CHECKERS": ("5.5-inch 960x480 touchscreen", "1 GB RAM; 8 GB storage"),
    "CROWN": ("8-inch 1280x800 touchscreen", "1 GB RAM; 8 GB storage"),
    "CRONOS": ("5.5-inch 960x480 touchscreen", "1 GB RAM; 8 GB storage"),
    "BISCUIT": ("No screen (light ring)", "512 MB RAM; 4 GB storage"),
    "RADAR": ("No screen (light ring)", "1 GB RAM; 4 GB storage"),
    "DONUT": ("No screen (light ring)", "512 MB RAM; 4 GB storage"),
    "KINDLE": ("6-10.2-inch E Ink (model-dependent)", "8-32 GB storage"),
    "FIRETABLET": ("7-11-inch (model-dependent)", "2-4 GB RAM; 16-64 GB storage"),
    "TRONA": ("10.1-inch 1920x1200", "3/4 GB RAM; 32/64 GB storage"),
    "ONYX": ("8-inch 1280x800", "2/3 GB RAM; 32/64 GB storage"),
    "RASPITE": ("8-inch 1280x800", "3/4 GB RAM; 32/64 GB storage"),
    "FORD": ("7-inch 1024x600", "1 GB RAM; 8/16 GB storage"),
    "AUSTIN": ("7-inch 1024x600", "1 GB RAM; 8/16 GB storage"),
    "MUSTANG": ("7-inch 1024x600", "2 GB RAM; 16/32 GB storage"),
    "KARAT": ("TV output; no screen", "2 GB RAM; 8/16 GB storage"),
    "SHELDON": ("TV output; no screen", "1 GB RAM; 8 GB storage"),
    "MANTIS": ("TV output; no screen", "1.5 GB RAM; 8 GB storage"),
    "TANK": ("TV output; no screen", "1 GB RAM; 8 GB storage"),
    "FIRETV": ("TV output; no screen", "1-4 GB RAM (model-dependent)"),
}
for _attr, (_display, _memory) in _ORIGINAL_SPECS.items():
    _existing = globals()[_attr]
    if not _existing.display and not _existing.memory:
        globals()[_attr] = replace(_existing, display=_display, memory=_memory)

DEVICES: Dict[str, Device] = {
    CHECKERS.codename: CHECKERS,
    CROWN.codename: CROWN,
    CRONOS.codename: CRONOS,
    BISCUIT.codename: BISCUIT,
    RADAR.codename: RADAR,
    DONUT.codename: DONUT,
    KINDLE.codename: KINDLE,
    FIRETABLET.codename: FIRETABLET,
    ONYX.codename: ONYX,
    RASPITE.codename: RASPITE,
    FORD.codename: FORD,
    AUSTIN.codename: AUSTIN,
    MUSTANG.codename: MUSTANG,
    TRONA.codename: TRONA,
    KARAT.codename: KARAT,
    SHELDON.codename: SHELDON,
    MANTIS.codename: MANTIS,
    TANK.codename: TANK,
    FIRETV.codename: FIRETV,
    QUARTZ.codename: QUARTZ,
    MAVERICK.codename: MAVERICK,
    SUNSTONE.codename: SUNSTONE,
    TUNGSTEN.codename: TUNGSTEN,
    KARA.codename: KARA,
    ARIEL.codename: ARIEL,
    ASTON.codename: ASTON,
    MEMPHIS.codename: MEMPHIS,
    THEBES.codename: THEBES,
    GIZA.codename: GIZA,
    DOUGLAS.codename: DOUGLAS,
    SUEZ.codename: SUEZ,
    KARNAK.codename: KARNAK,
    ROOK.codename: ROOK,
    ATHENA.codename: ATHENA,
    CUPCAKE.codename: CUPCAKE,
    BROWNIE.codename: BROWNIE,
    CANNOLI.codename: CANNOLI,
    LASER.codename: LASER,
    BUELLER.codename: BUELLER,
    SLOANE.codename: SLOANE,
    NEEDLE.codename: NEEDLE,
    STARK.codename: STARK,
    RAVEN.codename: RAVEN,
    GAZELLE.codename: GAZELLE,
    THOR.codename: THOR,
    APOLLO.codename: APOLLO,
    SATURN.codename: SATURN,
    MONTOYA.codename: MONTOYA,
    SOHO.codename: SOHO,
    CALLIE.codename: CALLIE,
    CALYPSO.codename: CALYPSO,
    CRUMPET.codename: CRUMPET,
    CHURRO.codename: CHURRO,
    GANACHE.codename: GANACHE,
    CHEESECAKE.codename: CHEESECAKE,
    CROISSANT.codename: CROISSANT,
    OCTAVE.codename: OCTAVE,
    HYPOS.codename: HYPOS,
    RHODES.codename: RHODES,
    THEIA.codename: THEIA,
    HOYA.codename: HOYA,
    BAKLAVA.codename: BAKLAVA,
    KNIGHT.codename: KNIGHT,
    BISHOP.codename: BISHOP,
    SONAR.codename: SONAR,
    LIDAR.codename: LIDAR,
    MADELEINE.codename: MADELEINE,
    MACAROON.codename: MACAROON,
}

ALIASES: Dict[str, str] = {
    "checkers": "checkers",
    "echo show 5": "checkers",
    "echo show 5 1st gen": "checkers",
    "echo show 5 1st generation": "checkers",
    "echo show 5 (1st generation)": "checkers",
    "echo show 5 gen 1": "checkers",
    "show 5": "checkers",
    "show5": "checkers",
    "h23k37": "checkers",
    "aeoch": "checkers",
    "crown": "crown",
    "echo show 8": "crown",
    "echo show 8 1st gen": "crown",
    "echo show 8 1st generation": "crown",
    "echo show 8 (1st generation)": "crown",
    "echo show 8 gen 1": "crown",
    "show 8": "crown",
    "show8": "crown",
    "c7h6n3": "crown",
    "aeocw": "crown",
    "cronos": "cronos",
    "echo show 5 2nd gen": "cronos",
    "echo show 5 2nd generation": "cronos",
    "echo show 5 (2nd generation)": "cronos",
    "echo show 5 gen 2": "cronos",
    "show 5 2nd gen": "cronos",
    "show5 gen2": "cronos",
    "c76n8s": "cronos",
    "aeocn": "cronos",
    "biscuit": "biscuit",
    "echo dot 2": "biscuit",
    "echo dot 2nd gen": "biscuit",
    "echo dot 2nd generation": "biscuit",
    "echo dot (2nd generation)": "biscuit",
    "echo dot gen 2": "biscuit",
    "dot 2": "biscuit",
    "dot2": "biscuit",
    "rs03qr": "biscuit",
    "aeobc": "biscuit",
    "radar": "radar",
    "echo 2": "radar",
    "echo 2nd gen": "radar",
    "echo 2nd generation": "radar",
    "echo (2nd generation)": "radar",
    "echo second generation": "radar",
    "xc56py": "radar",
    "aeord": "radar",
    "donut": "donut",
    "echo dot 3": "donut",
    "echo dot 3rd gen": "donut",
    "echo dot 3rd generation": "donut",
    "echo dot (3rd generation)": "donut",
    "echo dot gen 3": "donut",
    "dot 3": "donut",
    "dot3": "donut",
    "d9n29t": "donut",
    "kindle": "kindle",
    "kindle e-reader": "kindle",
    "kindle ereader": "kindle",
    "kindle paperwhite": "kindle",
    "paperwhite": "kindle",
    "kindle oasis": "kindle",
    "oasis": "kindle",
    "kindle basic": "kindle",
    "kindle 10": "kindle",
    "kindle 11": "kindle",
    "fire tablet": "firetablet",
    "firetablet": "firetablet",
    "fire 7": "firetablet",
    "fire 8": "firetablet",
    "fire hd 8": "firetablet",
    "fire hd 10": "firetablet",
    "trona": "trona",
    "fire hd 10 11th gen": "trona",
    "fire hd 10 11th generation": "trona",
    "fire hd 10 (11th generation)": "trona",
    "fire hd 10 plus": "trona",
    "fire hd 10 plus 11th gen": "trona",
    "fire hd 10 2021": "trona",
    "hd 10 2021": "trona",
    "kftrwi": "trona",
    "kftrpwi": "trona",
    "karat": "karat",
    "fire tv stick 4k max 2nd gen": "karat",
    "fire tv stick 4k max 2nd generation": "karat",
    "fire tv stick 4k max (2nd generation)": "karat",
    "4k max 2nd gen": "karat",
    "mantra": "karat",
    "mantra plus": "karat",
    "mantra_plus": "karat",
    "fire tv stick 4k 2nd gen": "karat",
    "fire tv stick 4k 2nd generation": "karat",
    "fire tv stick 4k (2nd generation)": "karat",
    "fire tv stick 4k plus": "karat",
    "4k plus": "karat",
    "aftkrt": "karat",
    "aftkm": "karat",
    "aftma08c15": "karat",
    "amazon fire": "firetablet",
    "kindle fire": "firetablet",
    "fireos tablet": "firetablet",
    "fire tv": "firetv",
    "firetv": "firetv",
    "fire tv stick": "firetv",
    "firestick": "firetv",
    "fire stick": "firetv",
    "fire tv cube": "firetv",
    "fire tv 4k": "firetv",
    "onyx": "onyx",
    "onix": "onyx",
    "fire hd 8 10th gen": "onyx",
    "fire hd 8 10th generation": "onyx",
    "fire hd 8 (10th generation)": "onyx",
    "fire hd 8 2020": "onyx",
    "fire hd 8 plus 10th gen": "onyx",
    "kfonwi": "onyx",
    "raspite": "raspite",
    "fire hd 8 12th gen": "raspite",
    "fire hd 8 12th generation": "raspite",
    "fire hd 8 (12th generation)": "raspite",
    "fire hd 8 2022": "raspite",
    "fire hd 8 2024": "raspite",
    "fire hd 8 plus 12th gen": "raspite",
    "kfrawi": "raspite",
    "kfrapwi": "raspite",
    "kfraswi": "raspite",
    "sheldon": "sheldon",
    "sheldonp": "sheldon",
    "fire tv stick lite": "sheldon",
    "fire tv stick 3rd gen": "sheldon",
    "fire tv stick 3rd generation": "sheldon",
    "fire tv stick (3rd generation)": "sheldon",
    "fire tv stick 2020": "sheldon",
    "aftss": "sheldon",
    "aftsss": "sheldon",
    "mantis": "mantis",
    "fire tv stick 4k 1st gen": "mantis",
    "fire tv stick 4k 1st generation": "mantis",
    "fire tv stick 4k (1st generation)": "mantis",
    "fire tv stick 4k 2018": "mantis",
    "aftmm": "mantis",
    "tank": "tank",
    "fire tv stick 2nd gen": "tank",
    "fire tv stick 2nd generation": "tank",
    "fire tv stick (2nd generation)": "tank",
    "fire tv stick 2016": "tank",
    "aftt": "tank",
    "ford": "ford",
    "fire 7 5th gen": "ford",
    "fire 7 5th generation": "ford",
    "fire 7 (5th generation)": "ford",
    "fire 7 2015": "ford",
    "kffowi": "ford",
    "austin": "austin",
    "fire 7 7th gen": "austin",
    "fire 7 7th generation": "austin",
    "fire 7 (7th generation)": "austin",
    "fire 7 2017": "austin",
    "kfauwi": "austin",
    "mustang": "mustang",
    "fire 7 9th gen": "mustang",
    "fire 7 9th generation": "mustang",
    "fire 7 (9th generation)": "mustang",
    "fire 7 2019": "mustang",
    "kfmuwi": "mustang",
    "quartz": "quartz",
    "fire 7 12th gen": "quartz",
    "fire 7 12th generation": "quartz",
    "fire 7 2022": "quartz",
    "kfquwi": "quartz",
    "maverick": "maverick",
    "fire hd 10 9th gen": "maverick",
    "fire hd 10 2019": "maverick",
    "kfmawi": "maverick",
    "sunstone": "sunstone",
    "fire max 11": "sunstone",
    "fire max 11 2023": "sunstone",
    "kfsnwi": "sunstone",
    "tungsten": "tungsten",
    "fire hd 10 13th gen": "tungsten",
    "fire hd 10 2023": "tungsten",
    "kftuwi": "tungsten",
    "kara": "kara",
    "fire tv stick 4k max 1st gen": "kara",
    "fire tv stick 4k max 2021": "kara",
    "aftka": "kara",
    "k2r2te": "kara",
    "ariel": "ariel",
    "fire hd 6": "ariel",
    "kfarwi": "ariel",
    "aston": "aston",
    "fire hd 7 2014": "aston",
    "kfaswi": "aston",
    "memphis": "memphis",
    "fire hd 8 2015": "memphis",
    "kfmewi": "memphis",
    "thebes": "thebes",
    "fire hd 10 2015": "thebes",
    "kftbwi": "thebes",
    "giza": "giza",
    "fire hd 8 2016": "giza",
    "kfgiwi": "giza",
    "douglas": "douglas",
    "fire hd 8 2017": "douglas",
    "kfdowi": "douglas",
    "suez": "suez",
    "fire hd 10 2017": "suez",
    "kfsuwi": "suez",
    "karnak": "karnak",
    "fire hd 8 2018": "karnak",
    "kfkawi": "karnak",
    "rook": "rook",
    "echo spot": "rook",
    "echo spot 1st gen": "rook",
    "vn94dq": "rook",
    "athena": "athena",
    "echo show 8 2nd gen": "athena",
    "echo show 8 2021": "athena",
    "a8h3n2": "athena",
    "cupcake": "cupcake",
    "echo input": "cupcake",
    "c1125p": "cupcake",
    "brownie": "brownie",
    "echo dot 4": "brownie",
    "echo dot 4th gen": "brownie",
    "b7w64e": "brownie",
    "cannoli": "cannoli",
    "echo dot 5": "cannoli",
    "echo dot 5th gen": "cannoli",
    "c2n6l4": "cannoli",
    "laser": "laser",
    "echo 4": "laser",
    "echo 4th gen": "laser",
    "l4s3re": "laser",
    "bueller": "bueller",
    "fire tv 1st gen": "bueller",
    "aftb": "bueller",
    "sloane": "sloane",
    "fire tv 2nd gen": "sloane",
    "afts": "sloane",
    "needle": "needle",
    "fire tv 3rd gen": "needle",
    "aftn": "needle",
    "stark": "stark",
    "fire tv cube": "stark",
    "fire tv cube 1st gen": "stark",
    "afta": "stark",
    "raven": "raven",
    "fire tv cube 2nd gen": "raven",
    "aftr": "raven",
    "gazelle": "gazelle",
    "fire tv cube 3rd gen": "gazelle",
    "aftgazl": "gazelle",
    "thor": "thor",
    "fire hdx 7": "thor",
    "fire hdx 8.9 2013": "thor",
    "apollo": "apollo",
    "fire hdx 8.9 3rd gen": "apollo",
    "saturn": "saturn",
    "fire hdx 8.9 4th gen": "saturn",
    "fire hdx 8.9 2014": "saturn",
    "montoya": "montoya",
    "fire tv stick 1st gen": "montoya",
    "soho": "soho",
    "fire hd 7 2013": "soho",
    "callie": "callie",
    "fire tv stick 4k select": "callie",
    "calypso": "calypso",
    "crumpet": "crumpet",
    "echo dot 3 refresh": "crumpet",
    "churro": "churro",
    "echo pop": "churro",
    "ganache": "ganache",
    "cheesecake": "cheesecake",
    "croissant": "croissant",
    "echo flex": "croissant",
    "octave": "octave",
    "echo studio": "octave",
    "hypnos": "hypnos",
    "echo show 5 3rd gen": "hypnos",
    "rhodes": "rhodes",
    "echo show 8 3rd gen": "rhodes",
    "theia": "theia",
    "echo show 10": "theia",
    "hoya": "hoya",
    "echo show 15": "hoya",
    "baklava": "baklava",
    "echo spot 2nd gen": "baklava",
    "knight": "knight",
    "echo show 1st gen": "knight",
    "bishop": "bishop",
    "echo show 2nd gen": "bishop",
    "sonar": "sonar",
    "echo plus": "sonar",
    "lidar": "lidar",
    "madeleine": "madeleine",
    "macaroon": "macaroon",
    "echo dot max": "macaroon",
}



def normalise(text: str) -> str:
    text = text.strip().lower()
    text = text.replace("(", " ").replace(")", " ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def resolve(name: str) -> Optional[Device]:
    key = normalise(name)
    if key in ALIASES:
        return DEVICES[ALIASES[key]]
    if key in DEVICES:
        return DEVICES[key]
    for alias, codename in ALIASES.items():
        if key and (key in alias or alias in key):
            return DEVICES[codename]
    for device in DEVICES.values():
        if key and (key in normalise(device.name) or normalise(device.model).lower() == key):
            return device
    return None


def device_for_product(product: Optional[str]) -> Optional[Device]:
    """Map an Android ro.product.device value onto a catalogue entry."""
    if not product:
        return None
    value = product.strip().lower()
    if value.startswith("checkers"):
        return CHECKERS
    if value.startswith("crown"):
        return CROWN
    if value.startswith("cronos"):
        return CRONOS
    if value.startswith("trona"):
        return TRONA
    if value.startswith("karat") or value.startswith("mantra"):
        return KARAT
    if value.startswith(("onyx", "onix")):
        return ONYX
    if value.startswith("raspite"):
        return RASPITE
    if value.startswith("sheldon"):
        return SHELDON
    if value.startswith("mantis"):
        return MANTIS
    if value.startswith("tank"):
        return TANK
    if value.startswith("ford"):
        return FORD
    if value.startswith("austin"):
        return AUSTIN
    if value.startswith("mustang"):
        return MUSTANG
    if value.startswith("biscuit"):
        return BISCUIT
    if value.startswith("radar"):
        return RADAR
    if value.startswith("donut"):
        return DONUT
    # The newer Fire tablets, Echoes and Fire TV models all advertise their
    # codename as ro.product.device. Match the longest codename first so a
    # variant suffix (sheldonp, mantra_plus) still lands on the right entry.
    generic = {"kindle", "firetablet", "firetv"}
    for codename in sorted(DEVICES, key=len, reverse=True):
        if codename in generic:
            continue
        if value == codename or value.startswith(codename):
            return DEVICES[codename]
    if value in ("onix",):
        return ONYX
    return None


def firmware_verdict(device: Device, build: Optional[int]) -> Tuple[str, str]:
    """Return (level, message). Level is one of ok, warn, blocked, unknown."""
    if build is None:
        return (
            "unknown",
            "Firmware build not read yet. Check Settings > Device Options > About > "
            "Device Software Version, or let Rebirth read it over adb.",
        )
    if device.codename == "trona":
        if build in device.blocked_builds:
            return (
                "blocked",
                device.blocked_note.format(build=build)
                or "Build %d patches GhostLock, so the unlock cannot run." % build,
            )
        if build in device.known_builds:
            return (
                "ok",
                "Build %d is the build the amonet-trona notes show. GhostLock "
                "still works here, so start the unlock before any OTA." % build,
            )
        return (
            "warn",
            "Build %d is not one of the trona builds this tool has seen. GhostLock "
            "is patched in 4494, so anything older should still take the temporary "
            "root, but confirm on the thread before you start." % build,
        )
    if device.codename in ("crown", "cronos"):
        if build in device.blocked_builds:
            return (
                "blocked",
                device.blocked_note.format(build=build)
                or "Build %d carries the bootloader patch. Do not run fastbrick." % build,
            )
        if build not in device.known_builds:
            return (
                "warn",
                "Build %d is not one of the %s builds this tool has pinned, so "
                "amonet is unverified on it. It may well work; the patch arrived "
                "in 8848. Read the thread before you decide."
                % (build, device.codename),
            )
        return (
            "ok",
            "Build %d is in the known %s range, so fastbrick is the route. If the "
            "send completes and it still answers 'restricted on locked hw', the "
            "bootloader door is shut on this unit."
            % (build, device.codename),
        )
    if device.codename in (
        "onyx",
        "raspite",
        "quartz",
        "maverick",
        "sunstone",
        "tungsten",
        "kara",
        "ford",
        "austin",
        "mustang",
        "sheldon",
        "mantis",
        "tank",
        "ariel",
        "aston",
        "memphis",
        "thebes",
        "giza",
        "douglas",
        "suez",
        "karnak",
        "rook",
        "athena",
        "cupcake",
        "brownie",
        "cannoli",
        "laser",
        "bueller",
        "sloane",
        "needle",
        "stark",
        "raven",
        "gazelle",
        "thor",
        "apollo",
    ):
        return (
            "warn",
            "Build %d is not checked by number for %s. The plan reads the Fire OS "
            "version over adb and refuses the builds the route no longer supports."
            % (build, device.codename),
        )
    if device.codename == "checkers":
        if build in device.blocked_builds:
            return (
                "blocked",
                "Build %d is the patched 6575.1 release. fastbrick cannot open this "
                "bootloader. Do not update further; the TP30 bootrom route is the "
                "only remaining option, and only on units that still expose BROM."
                % build,
            )
        if build not in device.known_builds:
            return (
                "warn",
                "Build %d is not in the list of builds this tool has seen, so it is "
                "unverified. fastbrick may work, or may refuse it. Try it only if "
                "you accept the risk." % build,
            )
        return (
            "ok",
            "Build %d is in the known checkers range, so fastbrick is worth trying. "
            "If the send completes and it still answers 'restricted on locked hw', "
            "this unit's bootloader door is shut and the TP30 route is the fallback."
            % build,
        )
    return (
        "ok",
        "Build %d is fine: firebreak reads the Dot's bootloader and picks the "
        "route by itself." % build,
    )


def fire_device(manufacturer: str, characteristics: str = "", model: str = "") -> Optional[Device]:
    """Pick the Fire catalogue entry from the properties adb reports.

    Fire TV reports `ro.build.characteristics=tv`; tablets report `tablet`. That
    is more reliable than a codename list that changes every generation.
    """
    if "amazon" not in (manufacturer or "").lower():
        return None
    hint = " ".join((characteristics or "", model or "")).lower()
    model_id = (model or "").strip().upper()
    # The 2021 HD 10 has a bootloader route of its own, so it is its own entry.
    if (model or "").lower().startswith("kftr"):
        return TRONA
    # The 2nd gen 4K Sticks (karat/mantra/mantra_plus) have a real unlock.
    if model_id.startswith(("AFTKRT", "AFTKM", "AFTMA")):
        return KARAT
    # 2020-2024 Fire HD 8 generations each have a Windows unlock entry.
    if model_id.startswith("KFONWI"):
        return ONYX
    if model_id.startswith(("KFRAWI", "KFRAPWI", "KFRASWI")):
        return RASPITE
    # Fire 7 models: Linux-only BootROM routes with their own entries.
    if model_id.startswith("KFFOWI"):
        return FORD
    if model_id.startswith("KFAUWI"):
        return AUSTIN
    if model_id.startswith("KFMUWI"):
        return MUSTANG
    # Fire TV Sticks with public unlocks that Rebirth only guides (Linux stage).
    if model_id.startswith("AFTSS"):
        return SHELDON
    if model_id.startswith("AFTMM"):
        return MANTIS
    if model_id.startswith("AFTT"):
        return TANK
    # 2022-2023 Fire tablets with a Windows GhostLock + amonet route.
    if model_id.startswith("KFQUWI"):
        return QUARTZ
    if model_id.startswith("KFMAWI"):
        return MAVERICK
    if model_id.startswith("KFSNWI"):
        return SUNSTONE
    if model_id.startswith("KFTUWI"):
        return TUNGSTEN
    if model_id.startswith(("AFTKA", "K2R2TE")):
        return KARA
    # Legacy amonet tablets (Linux-guided).
    if model_id.startswith(("KFARWI",)):
        return ARIEL
    if model_id.startswith(("KFASWI",)):
        return ASTON
    if model_id.startswith(("KFMEWI",)):
        return MEMPHIS
    if model_id.startswith(("KFTBWI",)):
        return THEBES
    if model_id.startswith(("KFGIWI",)):
        return GIZA
    if model_id.startswith(("KFDOWI",)):
        return DOUGLAS
    if model_id.startswith(("KFSUWI",)):
        return SUEZ
    if model_id.startswith(("KFKAWI",)):
        return KARNAK
    # Echo and Fire TV models that are not ADB-visible but still turn up by model.
    if model_id.startswith("AFTS"):
        return SLOANE
    if model_id.startswith("AFTN"):
        return NEEDLE
    if model_id.startswith("AFTA"):
        return STARK
    if model_id.startswith("AFTB"):
        return BUELLER
    if model_id.startswith("AFTR"):
        return RAVEN
    if model_id.startswith("AFTGAZL"):
        return GAZELLE
    if model_id.startswith("AFTM"):
        return MONTOYA
    if model_id.startswith("VN94DQ"):
        return ROOK
    if model_id.startswith("A8H3N2"):
        return ATHENA
    if model_id.startswith("C1125P"):
        return CUPCAKE
    if model_id.startswith("B7W64E"):
        return BROWNIE
    if model_id.startswith("C2N6L4"):
        return CANNOLI
    if model_id.startswith("L4S3RE"):
        return LASER
    if model_id.startswith("KFSAWI"):
        return SATURN
    if model_id.startswith("KFSOWI"):
        return SOHO
    return FIRETV if "tv" in hint else FIRETABLET


def all_devices() -> List[Device]:
    return [
        DEVICES["checkers"],
        DEVICES["crown"],
        DEVICES["cronos"],
        DEVICES["biscuit"],
        DEVICES["radar"],
        DEVICES["donut"],
        DEVICES["kindle"],
        DEVICES["firetablet"],
        DEVICES["onyx"],
        DEVICES["raspite"],
        DEVICES["ford"],
        DEVICES["austin"],
        DEVICES["mustang"],
        DEVICES["trona"],
        DEVICES["karat"],
        DEVICES["sheldon"],
        DEVICES["mantis"],
        DEVICES["tank"],
        DEVICES["firetv"],
    ] + [
        device
        for codename, device in DEVICES.items()
        if codename
        not in {
            "checkers", "crown", "cronos", "biscuit", "radar", "donut",
            "kindle", "firetablet", "onyx", "raspite", "ford", "austin",
            "mustang", "trona", "karat", "sheldon", "mantis", "tank",
            "firetv",
        }
    ]
