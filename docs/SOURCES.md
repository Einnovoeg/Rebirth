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
| Magisk | `magiskpolicy` used by boot-root; Magisk v31.1 boot image patch for trona and onyx LineageOS 24.0 root | <https://github.com/topjohnwu/Magisk> |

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

Rebirth downloads both amonet ZIPs itself: it tries the XDA attachment first,
then the pinned Internet Archive copy, checks the SHA-256 and contents, extracts
the ZIP and runs the vendor script. The LineageOS builds come from
`amazon-oss/releases` like the checkers one, and the stock OTA comes from FTVDB
with an MD5 check.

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
| WinUSB fastboot build | Windows driver approach (WinUSB plus Android's interface GUID) for the unlocked fastboot interface; Rebirth uses one package for `1949:05e0` and `1949:0580` | <https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot> |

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
| Véra | Two .azw3 books plus font calibration, 5.17.1-5.20.3; Rebirth downloads both and copies them to `documents/` | <https://kindlemodding.org/jailbreaking/Vera> |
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
| topjohnwu/Magisk | Persistent root: flashed from TWRP (Echo devices and karat) or patched into the boot image (trona and onyx LineageOS 24.0, v31.1) | <https://github.com/topjohnwu/Magisk/releases> |
| onyx unlock thread | Fire HD 8 / HD 8 Plus 10th gen: amonet-onyx, TWRP, unbrick | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-10th-gen-2020-onyx.4808149/> |
| onyx temp root (mali_jit_jm) | CVE-2023-6241 temporary root for onyx | <https://xdaforums.com/t/temp-root-fire-fire-hd-8-hd-8-plus-10th-gen-onyx.4808148/> |
| LineageOS 24.0 for onyx | ROM thread and amazon-oss/releases builds | <https://xdaforums.com/t/rom-17-official-lineageos-24-0-for-amazon-fire-hd-8-10th-gen-2020-onyx.4811493/> |
| R0rt1z2/CVE-2023-6241-JM | onyx temporary root source | <https://github.com/R0rt1z2/CVE-2023-6241-JM> |
| raspite unlock thread | Fire HD 8 / HD 8 Plus 12th gen: amonet-raspite | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-8-hd-8-plus-12th-gen-2022-2024-raspite.4808518/> |
| raspite temp root (GhostLock) | CVE-2026-43499 port for raspite | <https://xdaforums.com/t/temp-root-amazon-fire-hd-8-hd-8-plus-12th-gen-raspite.4808516/> |
| LineageOS 24.0 for raspite | Official device downloads and install wiki | <https://download.lineageos.org/devices/raspite> |
| sheldon unlock thread | Fire TV Stick Lite / 3rd gen: kamakiri-sheldon | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-3-and-fire-tv-stick-lite-sheldon-p.4410297/> |
| sheldon GhostLock thread | Temp root and preloader downgrade for sheldon/sheldonp | <https://xdaforums.com/t/temp-root-downgrade-fire-tv-stick-lite-3rd-gen-sheldon-sheldonp.4800976/> |
| sheldon LineageOS 20 | ROM thread and amazon-oss/releases | <https://github.com/amazon-oss/releases/releases/tag/lineage-20-sheldon-v0.5> |
| mantis unlock thread | Fire TV Stick 4K 1st gen: kamakiri-mantis | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-mantis.3978459/> |
| mantis GhostLock thread | Temp root and preloader downgrade for mantis | <https://xdaforums.com/t/temp-root-downgrade-fire-tv-stick-4k-1st-gen-mantis.4808520/> |
| mantis LineageOS 14.1 | ROM thread | <https://xdaforums.com/t/rom-unofficial-7-1-2-lineageos-14-1-for-amazon-fire-tv-stick-4k-mantis.4705783> |
| tank unlock thread | Fire TV Stick 2nd gen: amonet-tank | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-2nd-gen-tank.3907002/> |
| tank LineageOS 14.1 | ROM thread; builds in amazon-oss/releases | <https://github.com/amazon-oss/releases/releases/tag/lineage-14.1-tank-v0.2> |
| ford/austin unlock thread | Fire 7 5th/7th gen: amonet-ford, amonet-austin | <https://xdaforums.com/t/unlock-root-twrp-unbrick-downgrade-fire-7-ford-and-austin.3899860> |
| ford/austin LineageOS 14.1 | ROM thread | <https://xdaforums.com/t/rom-unlocked-ford-austin-lineage-14-1-21-jun-2023.3962457> |
| mustang unlock thread | Fire 7 9th gen: amonet-mustang, mtk-su and unbrick | <https://xdaforums.com/t/fire-7-2019-mustang-unbrick-downgrade-unlock-root.3944365> |
| mustang LineageOS 24.0 | Unofficial ROM thread and GitHub releases (`sonseh/fire7-mustang-lineage`) | <https://xdaforums.com/t/rom-17-unofficial-lineageos-24-0-for-amazon-fire-7-2019-mustang.4812152> |
| quartz unlock thread | Fire 7 12th gen 2022: amonet-quartz | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-7-12th-gen-2022-quartz.4810061> |
| quartz temp root | GhostLock temp root for quartz | <https://xdaforums.com/t/temp-root-amazon-fire-7-12th-gen-quartz.4810054> |
| maverick unlock thread | Fire HD 10 9th gen 2019: amonet-maverick | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-9th-gen-2019-maverick.4811708/> |
| maverick temp root | SnuSnuRoot (CVE-2019-2181) and CVE-2024-31317 threads | <https://xdaforums.com/t/temp-root-amazon-fire-hd-10-9th-gen-maverick.4811436/> |
| maverick LineageOS 24 beta | amazon-oss/releases | <https://github.com/amazon-oss/releases/releases/tag/lineage-24-maverick-v0.1> |
| sunstone unlock thread | Fire Max 11 2023: amonet-sunstone | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-max-11-2023-sunstone.4800303> |
| tungsten unlock thread | Fire HD 10 13th gen 2023: amonet-tungsten | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-fire-hd-10-13th-gen-2023-tungsten.4809028> |
| tungsten temp root | GhostLock thread for tungsten | <https://xdaforums.com/t/temp-root-amazon-fire-hd-10-13th-gen-2023-tungsten.4809027> |
| tungsten eFuse report | Unit with secure-boot eFuse set cannot unlock | <https://github.com/ericsandine/fire-hd10-tungsten-root> |
| kara unlock thread | Fire TV Stick 4K Max 1st gen: amonet-kara | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-tv-stick-4k-max-1st-gen-kara.4810185/> |
| kara temp root | GhostLock temp root for kara | <https://xdaforums.com/t/temp-root-fire-tv-stick-4k-max-1st-gen-kara.4801361/> |
| GhostLock source | R0rt1z2 GhostLock, CVE-2026-43499 | <https://github.com/R0rt1z2/GhostLock> |
| ariel/aston unlock thread | Fire HD 7 / HD 6 2014: amonet-ariel | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd7-hd6-ariel.4679761/> |
| memphis/thebes unlock thread | Fire HD 8 / HD 10 2015: amonet-thempis | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-10-2015-thebes-and-memphis.4680312> |
| giza unlock thread | Fire HD 8 2016: amonet-giza | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2016-giza.4303443> |
| douglas unlock thread | Fire HD 8 2017: amonet-douglas | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2017-douglas.3962846/> |
| suez unlock thread | Fire HD 10 2017: amonet-suez | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-10-2017-suez.3913639> |
| karnak unlock thread | Fire HD 8 2018: amonet-karnak | <https://xdaforums.com/t/unlock-root-twrp-unbrick-fire-hd-8-2018-karnak-amonet-3.3963496> |
| rook unlock thread | Echo Spot 2017: amonet-rook | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-spot-2017-rook.4754878/> |
| athena unlock thread | Echo Show 8 2nd gen: saiyaku-athena | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-show-8-2nd-gen-2021-athena.4804958/> |
| athena device notes | Pad map and model notes | <https://github.com/Gamer92000/echo-dot-assist/blob/main/devices/athena/README.md> |
| cupcake unlock thread | Echo Input 2018: kamakiri-cupcake | <https://xdaforums.com/t/unlock-root-twrp-unbrick-amazon-echo-input-2018-cupcake.4797603/> |
| brownie/laser firebreak fork | Community bl2/USB-loader routes for Dot 4 and Echo 4 | <https://github.com/Gamer92000/firebreak/blob/main/docs/devices.md> |
| cannoli firebreak route | Echo Dot 5 community route and Pinna docs | <https://getpinna.dev/docs/devices> |
| bueller unlock thread | Fire TV 1st gen: cuber (CVE-2014-0973) | <https://xdaforums.com/t/firetv-1-bueller-full-bootloader-unlock.3031867> |
| sloane unlock thread | Fire TV 2nd gen: amonet-sloane | <https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2-sloane.4222331/> |
| needle/stark firefu thread | Fire TV 3rd gen and Cube 1st gen: firefu | <https://xdaforums.com/t/root-rooting-the-firetv-cube-and-pendant-with-firefu.3861272/> |
| raven unlock thread | Fire TV Cube 2nd gen: amonet-raven | <https://xdaforums.com/t/unlock-root-twrp-unbrick-firetv-2nd-gen-cube-raven-ps7242.4445971/> |
| raven/gazelle GhostLock thread | Temp root for raven and gazelle | <https://xdaforums.com/t/temp-root-firetv-3rd-gen-cube-gazelle-ps7715-2nd-gen-cube-raven-ps7713.4799743/> |
| gazelle unlock thread | Fire TV Cube 3rd gen: gazelle_unlock v1.2 | <https://xdaforums.com/t/unlock-magisk-twrp-firetv-3nd-gen-cube-gazelle-ps7717.4800530/> |
| thor/apollo unlock thread | Fire HDX 7 / 8.9 2013: aboot unlock | <https://xdaforums.com/t/thor-apollo-unlocking-bootloader-with-any-firmware.3463982> |
| Shadow Kindle jailbreak | USB/MTP bug chain for 5.19.4-5.19.6; Rebirth downloads and launches its release | <https://github.com/KindleModding/Shadow> |
| Kindle legacy index | KindleBreak, WatchThis, LanguageBreak, 5.6.5, KUAL/MRPI | <https://kindlemodding.org/jailbreaking/Legacy/> |
| bitbyte codename wiki | Amazon device codenames and model table | <https://bitbyte.miraheze.org/wiki/Amazon_device_codenames> |
| GhostLock patch notice | Fire OS 8.3.3.8 RS8338/3358 patches GhostLock on quartz, raspite, sunstone | <https://www.reddit.com/r/AmazonFire/comments/1y0gjbz/important_notice_regarding_bootloader_unlocking/> |
| amonet-kamakiri/fireiso | Linux live USB with the patched kernel for BootROM work | <https://github.com/amonet-kamakiri/fireiso/releases> |
| KindleModding models table | Legacy and 2026 Kindle support status (dm-verity) | <https://kindlemodding.org/kindle-hacking/models-table.html> |

---

## Where Rebirth gets its files

Rebirth downloads rather than repackages. The sources, in the order it tries
them:

| File | Sources | Integrity |
|---|---|---|
| amonet-checkers | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/checkers.py` |
| amonet-crown, amonet-cronos | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/show_amonet.py`; file name must name the board, and `fastbrick` must be inside |
| amonet-trona | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/amonet_trona.py`, and `unlock.bat` must be inside |
| amonet-onyx, amonet-raspite and the other Fire HD 8 family unlock ZIPs | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/fire_unlock.py`; file name must name the board, and `unlock.bat` must be inside |
| GhostLock ZIPs for raspite, quartz, maverick, sunstone, tungsten, kara and guided Sticks | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned; file name must name the board, and `root.bat`/`downgrade.bat` must be inside |
| GhostLock trona | XDA attachment; Internet Archive snapshot of the same attachment | SHA-256 pinned in `rebirth/methods/amonet_trona.py`, and `root.bat`/`root.sh` must be inside |
| LineageOS 24.0 for trona + `recovery.img` | `amazon-oss/releases`, tag `lineage-24-trona-*` | GitHub release assets (the image is not ZIP-checked) |
| MindTheGapps 17 arm64 | `MindTheGapps/17.0.0-arm64` releases | GitHub release asset |
| boot-root.zip | XDA attachment; Internet Archive snapshot | SHA-256 pinned |
| LineageOS 18.1 for checkers | `amazon-oss/releases` via the GitHub API | GitHub release asset, newest `lineage-18.1-checkers-*` tag |
| MindTheGapps 11 ARM | `MindTheGapps/11.0.0-arm` releases | GitHub release asset |
| postmarketOS zips, SHA256SUMS | `liamtw22/pmaports-biscuit` releases | checked against the release's SHA256SUMS |
| Fire OS OTA (checkers, crown, cronos, biscuit) | FTVDB public JSON database, newest live matching record | MD5 from FTVDB and ZIP signature; saved as `.zip` for TWRP or `.bin` for biscuit |
| Legacy guide ROMs | `amazon-oss/releases` (paginated API), `sonseh/fire7-mustang-lineage`, or pinned Google Drive links | GitHub release asset or ZIP signature; sheldon also fetches `sheldon-tz-PS7669.zip` and installs it first |
| Kindle Shadow | `KindleModding/Shadow` latest release | ZIP signature; `shadow-windows.exe`, `shadow-linux` or `shadow-darwin` is unpacked and run from the workspace |
| Véra books | `kindlemodding.org/vera/books/fontcal.azw3` and `<model>-<firmware>-jb.azw3` | model code and mounted firmware choose the book; both are copied to `documents/` |
| Fire-Tools.zip | `mrhaydendp/Fire-Tools` releases | GitHub release asset; APKs are extracted and installed as shipped |
| Google Account Manager 7.1.2 | APKMirror release page | SHA-256 `3324ee2f...` pinned |
| Google Services Framework 7.1.2 | APKMirror release page | SHA-256 `235888bc...` pinned |

XDA returns 403 to anything that is not a browser, which is why the archive
snapshot exists as a second source. The pinned hashes were checked against the
downloaded archives, and each archive was opened to confirm its contents before
pinning. A file that does not match is discarded, never flashed.

Internet Archive snapshots used include:

* amonet: `web.archive.org/web/20261003180130id_/https://xdaforums.com/attachments/amonet-checkers-v2-0-1-zip.6373840/`
* boot-root: `web.archive.org/web/20251029150719id_/https://xdaforums.com/attachments/boot-root-zip.6280867/`
* amonet-ford v1.4.1: `web.archive.org/web/20240703173940id_/https://xdaforums.com/attachments/amonet-ford-v1-4-1-zip.4732194/`
* amonet-austin v1.4.1: `web.archive.org/web/20250628162533id_/https://xdaforums.com/attachments/amonet-austin-v1-4-1-zip.4732195/`

Kindle and Fire are implemented too. The Kindle path is software-only over
USB/MTP and depends on the firmware version the same way the Show 5 does.
Legacy Kindles (4th gen and older, Touch/K5, early Paperwhite, Voyage, early
Oasis) use packages that Rebirth does not automate, and 2026 Kindles, Scribe 3
and Scribe Colorsoft enforce dm-verity, so no persistent jailbreak exists there.

On the Fire side, trona, onyx, raspite and the 2nd gen 4K Stick family (karat)
have Windows unlock plans. The sheldon, mantis, tank, ford, austin, mustang and
legacy Fire tablet plans run their packaged BootROM scripts in WSL 2 with
usbipd-win on Windows, or from Linux: Windows GhostLock prep runs where the
package exists, and Rebirth downloads the unlock package and the available ROM
(plus sheldon's tz ZIP) automatically. Models without a standard package (suez,
athena and the community firebreak/saiyaku routes) still show their source
steps. Fire OS 6 uses the legacy Android 7.1
Google pair (Account Manager and Framework 7.1.2) because Fire-Tools only ships
the 9/10 frameworks; both are pinned to APKMirror bytes. Google registration
and Play Protect status are checked by the plan, not assumed.

---

## Trademarks

Amazon, Echo, Echo Dot, Echo Show, Kindle, Fire, Fire TV, Alexa and Fire OS are
trademarks of Amazon.com, Inc. or its affiliates. Rebirth is not affiliated
with, endorsed by, or supported by
Amazon. Firmware and device software remain Amazon's; nothing of it is included
here.
