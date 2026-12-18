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
from dataclasses import dataclass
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

    @property
    def option_ids(self) -> List[str]:
        return [option.id for option in self.options]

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
            needs=("update-kindle-checkers-*.bin",),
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
        "The ZIP is only published as a forum attachment, so you download it and "
        "Rebirth checks the package is crown's before it starts."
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
            needs=("update-kindle-crown-*.bin",),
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
        "payloads and TWRP, driven by fastbrick on Windows. The ZIP is only "
        "published as a forum attachment, so you download it and Rebirth checks "
        "the package is cronos' before it starts."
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
            needs=("update-kindle-cronos-*.bin",),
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
                "unlocking the Dot with firebreak's default target (amonet v2, "
                "TWRP and Fire OS 6), which upstream requires; then put it in "
                "TWRP with VOLUME UP. The install takes the Wi-Fi, Bluetooth and "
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
                "an unlocked Dot on amonet v2 (firebreak default unlock)",
                "TWRP reaching adb (hold VOLUME UP while plugging in)",
                "amazon-biscuit-backup.zip",
                "pmos-amazon-biscuit-*.zip",
                "SHA256SUMS from the same release",
                "Fire OS 6 on both slots",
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
        "5.19.2.0.1 and AdBreak 5.18.1-5.18.5.0.1. The auto target routes for you."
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
                "Véra is downloaded from kindlemodding.org/vera as two books, one "
                "for font calibration. Covers 5.17.1 to 5.20.3 on Paperwhite 5 and "
                "newer, Colorsoft, Scribe and the 11th/12th gen Kindles. No files "
                "are copied over USB."
            ),
            risk="Low. The books only act when opened with the documented font settings.",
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
        "separate entry, trona: it can be unlocked and can run LineageOS 24.0. "
        "Pick that one for the 11th gen; this plan is for every other Fire tablet.",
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
        "Unbricking needs Linux (bootrom-step.sh, then fastboot-step.sh); "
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
        "The 2nd gen 4K family (karat/mantra/mantra_plus) has a real unlock and "
        "its own entry; this generic plan is for every other Fire TV.",
    ),
    difficulty="easy",
    time_estimate="10-20 minutes",
)


DEVICES: Dict[str, Device] = {
    CHECKERS.codename: CHECKERS,
    CROWN.codename: CROWN,
    CRONOS.codename: CRONOS,
    BISCUIT.codename: BISCUIT,
    RADAR.codename: RADAR,
    DONUT.codename: DONUT,
    KINDLE.codename: KINDLE,
    FIRETABLET.codename: FIRETABLET,
    TRONA.codename: TRONA,
    KARAT.codename: KARAT,
    FIRETV.codename: FIRETV,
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
    if value.startswith("biscuit"):
        return BISCUIT
    if value.startswith("radar"):
        return RADAR
    if value.startswith("donut"):
        return DONUT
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
    # The 2021 HD 10 has a bootloader route of its own, so it is its own entry.
    if (model or "").lower().startswith("kftr"):
        return TRONA
    # The 2nd gen 4K Sticks (karat/mantra/mantra_plus) have a real unlock.
    if (model or "").lower().startswith(("aftkrt", "aftkm", "aftma")):
        return KARAT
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
        DEVICES["trona"],
        DEVICES["karat"],
        DEVICES["firetv"],
    ]
