# Sources, credits and licences

Rebirth is orchestration and documentation. The dangerous, clever work belongs to
other people. Support them.

---

## Echo Show 5 (1st gen) - checkers

| Project | What it is | Link |
|---|---|---|
| amonet (mt8163-echo-show) | BROM + preloader + LK exploit, TWRP packaging | <https://github.com/R0rt1z2/amonet/tree/mt8163-echo-show> |
| XDA unlock thread | The authoritative procedure, files and Q&A | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-1st-gen-2019-checkers.4762900/> |
| LineageOS 18.1 thread | Unofficial Android 11 build for checkers | <https://xdaforums.com/t/rom-unofficial-11-checkers-lineageos-18-1-for-the-amazon-echo-show-5-2019.4763475/> |
| TWRP device tree | Recovery source | <https://github.com/R0rt1z2/twrp_device_amazon_echo-mt8163> |
| FTVDB | Fire OS firmware archive | <https://ftvdb.com/echo/firmware/com.amazon.checkers.android.os/> |
| Magisk | `magiskpolicy` used by boot-root; Magisk v31.1 boot image patch for trona LineageOS 24.0 root | <https://github.com/topjohnwu/Magisk> |

Author: **R0rt1z2**. Support: <https://github.com/sponsors/R0rt1z2>,
<https://ko-fi.com/r0rt1z2>.

Licences: amonet's `brom-payload` includes Linux kernel code and is GPLv2;
`pl-payload` and `modules` are MIT; `idmetool` is BSD-3-Clause or GPLv2+.
Rebirth does not bundle any of it.

---

## Echo Show 8 (1st gen) - crown, and Echo Show 5 (2nd gen) - cronos

| Project | What it is | Link |
|---|---|---|
| amonet (mt8163-crown) | crown's BROM/preloader/LK payloads, TWRP packaging | <https://github.com/R0rt1z2/amonet/tree/mt8163-crown> |
| amonet (mt8163-cronos) | cronos' equivalent | <https://github.com/R0rt1z2/amonet/tree/mt8163-cronos> |
| XDA unlock thread (crown) | The authoritative crown procedure, files and Q&A | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-1st-gen-2019-crown.4766687/> |
| XDA unlock thread (cronos) | The authoritative cronos procedure, files and Q&A | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-5-2nd-gen-2021-cronos.4772596/> |
| LineageOS 18.1 (crown) | Unofficial Android 11 build | <https://xdaforums.com/t/rom-unofficial-11-crown-lineageos-18-1-for-the-amazon-echo-show-8-2019.4766709/> |
| LineageOS 18.1 (cronos) | Unofficial Android 11 build | <https://xdaforums.com/t/rom-unofficial-11-cronos-lineageos-18-1-for-the-amazon-echo-show-5-2021.4772598/> |
| TECHO5 | Linux install path for both boards, and the firmware/build notes | <https://github.com/HuskerMinion/techo5> |
| echo-dot-assist re-cronos | What differs from checkers, and the pinned 8149 image | <https://github.com/Gamer92000/echo-dot-assist/blob/main/docs/re-cronos.md> |
| FTVDB (crown) | Fire OS firmware archive | <https://ftvdb.com/echo/firmware/com.amazon.crown.android.os/> |
| FTVDB (cronos) | Fire OS firmware archive | <https://ftvdb.com/echo/firmware/com.amazon.cronos.android.os/> |

Same author as the checkers package (**R0rt1z2**) and the same licences. Rebirth
runs the vendor's `fastbrick` unchanged and bundles none of it.

The two amonet ZIPs are the files Rebirth does **not** download: they exist only
as XDA attachments and no SHA-256 is published for them. The plan checks the
file name names the right board, checks that `fastbrick` is inside, and extracts
it; save the ZIP in the device folder or in Downloads. The LineageOS builds come
from `amazon-oss/releases` like the checkers one.

---

## Echo Dot 2 (gen 2) - biscuit

| Project | What it is | Link |
|---|---|---|
| firebreak | Windows-tested automation: root, stock, backup, restore | <https://github.com/bboe/firebreak> |
| XDA unlock thread | The amonet procedure for biscuit | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-dot-2nd-gen-2016-biscuit.4761416/> |
| amonet (mt8163-biscuit) | The underlying exploit branch | <https://github.com/R0rt1z2/amonet/tree/mt8163-biscuit> |
| pmaports-biscuit | postmarketOS port for the Dot 2, with the installer zips | <https://github.com/liamtw22/pmaports-biscuit> |
| EchoMuse | emOS: Linux userspace, controller and provisioning wizard | <https://github.com/wilbowes/EchoMuse> |
| echo-dot-assist (checkers) | Home Assistant satellite install for the Show 5 | <https://github.com/Gamer92000/echo-dot-assist> |
| FTVDB | Fire OS firmware archive | <https://ftvdb.com/echo/firmware/com.amazon.biscuit.android.os/> |

Author of firebreak: **bboe**. It credits **xyz** (original amonet), **k4y0z**
(first Echo Dot port), **R0rt1z2** (biscuit/radar/donut unlocks, TWRP),
**AntiEngineer** (pins and UART), **topjohnwu** (Magisk), **Andy Goetz** (eMMC
short notes), and **bkerler** (mtkclient).

firebreak is BSD-2-Clause. It contains no Amazon code.

---

## Fire HD 10 / HD 10 Plus (11th gen) - trona

| Project | What it is | Link |
|---|---|---|
| amonet-trona | Bootloader unlock, TWRP payloads and `unlock.bat` | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4805805/> |
| GhostLock temporary root | The kernel exploit that gives the root shell the unlock needs | <https://xdaforums.com/t/temp-root-fire-fire-hd-10-fire-hd-10-plus-11th-gen-trona-trona_plus.4805804/> |
| LineageOS 24.0 thread | Install steps, known issues and the recoveries | <https://xdaforums.com/t/rom-17-unofficial-lineageos-24-0-for-amazon-fire-hd-10-hd-10-plus-11th-gen-2021-trona.4808519/> |
| LineageOS 24.0 release | ROM ZIP, `recovery.img` and checksums, tag `lineage-24-trona-v0.1` | <https://github.com/amazon-oss/releases/releases/tag/lineage-24-trona-v0.1> |
| MindTheGapps 17 arm64 | GApps for Android 17 on arm64 | <https://github.com/MindTheGapps/17.0.0-arm64/releases> |
| TWRP device tree | Recovery source for the MT8183 Fire tablets | <https://github.com/R0rt1z2/twrp_device_amazon_mt8183-common> |
| WinUSB fastboot build | Windows driver workaround for the hacked fastboot interface | <https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot> |

Authors: **R0rt1z2** (amonet-trona), **bengris32** and **R0rt1z2**
(LineageOS 24.0). Rebirth runs the vendor scripts and bundles none of it.

---

## Device documentation used here

| Project | What it provided | Link |
|---|---|---|
| Gamer92000/echo-dot-assist | Per-model pages, pinned firmware, "way in", teardown facts | <https://github.com/Gamer92000/echo-dot-assist> |
| adenta/echo-dot-codex | Device codex mirror | <https://github.com/adenta/echo-dot-codex> |
| HuskerMinion/techo5 | Echo Show notes and unlock summaries | <https://github.com/HuskerMinion/techo5> |
| jxlarrea/lineageos-echo-kiosk-satellite | Show 5 unlock and kiosk notes | <https://github.com/jxlarrea/lineageos-echo-kiosk-satellite> |
| derekseaman.com | End-to-end Show 5/8 guide, Windows | <https://www.derekseaman.com/2025/11/home-assistant-hacking-your-echo-show-5-and-8.html> |

---

## The wider Amazon-modding ecosystem

Not shipped in this tool, but relevant if you extend it:

| Project | Scope | Link |
|---|---|---|
| KindleModding | Kindle jailbreaks, the jailbreaking wizard and the compatibility table | <https://kindlemodding.org> |
| kindlemodding `jailbreaks.json` | The model/firmware matrix and wizard order Rebirth routes by | <https://github.com/KindleModding/kindlemodding.github.io/blob/main/static/jailbreaks.json> |
| SpiderCat | Book-delivered jailbreak, 5.16.3-5.19.5 | <https://kindlemodding.org/jailbreaking/SpiderCat> |
| Véra | Browser-delivered books plus font calibration, 5.17.1-5.20.3 | <https://kindlemodding.org/jailbreaking/Vera> |
| WinterBreak2 | `wb2.zip` plus the Experimental Browser, 5.6.1.1-5.16.3 and 5.16.5 | <https://kindlemodding.org/jailbreaking/WinterBreak2/> |
| Nosebleed | Two files plus a webpage, 5.16.4-5.18.6 | <https://kindlemodding.org/jailbreaking/Nosebleed/> |
| Sanctuary | Browser port scan plus Settings > Help, 5.16.4-5.18.3 | <https://kindlemodding.org/jailbreaking/Sanctuary> |
| SpringBreak | PC binary fills the Kindle, then the Store delivers it | <https://kindlemodding.org/jailbreaking/SpringBreak> |
| AdBreak | Patched ad pages in `system/.assets`, registered and ad-enabled Kindles | <https://kindlemodding.org/jailbreaking/AdBreak/> |
| KindleModding/jb.sh | Unified self-contained Kindle jailbreak script | <https://github.com/KindleModding/jb.sh> |
| notmarek/LanguageBreak | Kindle FW <= 5.16.2.1.1 | <https://github.com/notmarek/LanguageBreak> |
| mtkclient | Generic MediaTek BROM tooling | <https://github.com/bkerler/mtkclient> |
| Datastream33/Fire Toolbox | Windows all-in-one for Fire tablets: Play, debloat, launcher | <https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v45-0.3889604> |
| mrhaydendp/Fire-Tools | Pinned Google APK bundle used for Play on Fire OS | <https://github.com/mrhaydendp/Fire-Tools> |
| 26zl/tv-tweak | Fire TV debloat and update-blocking package lists | <https://github.com/26zl/tv-tweak> |
| jannikloehr/debloatfiretv | Fire TV package list cross-check | <https://github.com/jannikloehr/debloatfiretv> |
| amonet-karat thread | Bootloader unlock, TWRP and unbrick for the 2nd gen 4K family | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-2nd-gen-series-karat-mantra.4798951/> |
| GhostLock temp root | CVE-2026-43499 port for karat/mantra/mantra_plus | <https://xdaforums.com/t/temp-root-fire-tv-stick-4k-2nd-gen-series-karat-mantra.4798627/> |
| Post-Amonet setup | OTA blocking as root, verification and rollback on karat | <https://xdaforums.com/t/root-launcher-settings-ota-post-amonet-setup-for-fire-tv-stick-4k-2nd-gen.4800130/> |
| R0rt1z2/amonet (mt8696-karat) | The unlock payloads, preloader and fastboot steps | <https://github.com/R0rt1z2/amonet/tree/mt8696-karat> |
| R0rt1z2/twrp_device_amazon_karat | TWRP device tree for the 2nd gen 4K family | <https://github.com/R0rt1z2/twrp_device_amazon_karat> |
| Pro-me3us/firestick_firmware | Stock Fire OS images for the Sticks | <https://github.com/Pro-me3us/firestick_firmware> |
| topjohnwu/Magisk | Persistent root: flashed from TWRP (karat) or patched into the boot image (trona LineageOS 24.0, v31.1) | <https://github.com/topjohnwu/Magisk/releases> |

---

## Where Rebirth gets its files

Rebirth downloads rather than repackages. The sources, in the order it tries
them:

| File | Sources | Integrity |
|---|---|---|
| amonet-checkers | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/checkers.py` |
| amonet-crown, amonet-cronos | Not fetched: XDA attachments with no published hash | file name must name the board, and `fastbrick` must be inside |
| amonet-trona | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/amonet_trona.py`, and `unlock.bat` must be inside |
| GhostLock trona | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/amonet_trona.py`, and `root.bat`/`root.sh` must be inside |
| LineageOS 24.0 for trona + `recovery.img` | `amazon-oss/releases`, tag `lineage-24-trona-*` | GitHub release assets (the image is not ZIP-checked) |
| MindTheGapps 17 arm64 | `MindTheGapps/17.0.0-arm64` releases | GitHub release asset |
| boot-root.zip | XDA attachment; Internet Archive snapshot | SHA-256 pinned |
| LineageOS 18.1 for checkers | `amazon-oss/releases` via the GitHub API | GitHub release asset, newest `lineage-18.1-checkers-*` tag |
| MindTheGapps 11 ARM | `MindTheGapps/11.0.0-arm` releases | GitHub release asset |
| postmarketOS zips, SHA256SUMS | `liamtw22/pmaports-biscuit` releases | checked against the release's SHA256SUMS |
| Fire-Tools.zip | `mrhaydendp/Fire-Tools` releases | GitHub release asset; APKs are extracted and installed as shipped |
| Google Account Manager 7.1.2 | APKMirror release page | SHA-256 `3324ee2f...` pinned |
| Google Services Framework 7.1.2 | APKMirror release page | SHA-256 `235888bc...` pinned |

XDA returns 403 to anything that is not a browser, which is why the archive
snapshot exists as a second source. The two pinned hashes are the values the
upstream projects publish, and each archive was opened to confirm its contents
before pinning. A file that does not match is discarded, never flashed.

Internet Archive snapshots used:

* amonet: `web.archive.org/web/20261003180130id_/https://xdaforums.com/attachments/amonet-checkers-v2-0-1-zip.6373840/`
* boot-root: `web.archive.org/web/20251029150719id_/https://xdaforums.com/attachments/boot-root-zip.6280867/`

Kindle and Fire are implemented too. The Kindle path is software-only over
USB/MTP and depends on the firmware version the same way the Show 5 does. Fire
tablets and most Fire TVs use adb without root. The 2nd gen Fire TV Stick 4K
family is the exception: GhostLock and amonet-karat run on Windows, and the
only Linux-only part left is unbricking. Fire OS 6 uses the legacy Android 7.1
Google pair (Account Manager and Framework 7.1.2) because Fire-Tools only ships
the 9/10 frameworks; both are pinned to APKMirror bytes. Google registration
and Play Protect status are checked by the plan, not assumed.

---

## Trademarks

Amazon, Echo, Echo Dot, Echo Show, Alexa and Fire OS are trademarks of
Amazon.com, Inc. Rebirth is not affiliated with, endorsed by, or supported by
Amazon. Firmware and device software remain Amazon's; nothing of it is included
here.
