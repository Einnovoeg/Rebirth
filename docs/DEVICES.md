# Device dossiers

The Echo dossiers cover four machines, all MediaTek MT8163, all with a
data-capable micro-USB port and no need to open the case. The Fire dossiers
below cover the Windows-unlock tablets and Sticks, and the Linux-assisted
models.

---

## Echo Show 5 (1st Generation) - `checkers`

| | |
|---|---|
| Model | H23K37 |
| Product | AEOCH |
| Released | 2019 |
| SoC | MediaTek MT8163, quad Cortex-A53 |
| RAM / storage | 1 GB / 8 GB (Fire OS 6) |
| Display | 5.5" 960x480 touch |
| Ports | micro-USB (data), power barrel, 3.5 mm |
| Boot chain | BROM -> preloader -> LK -> Fire OS |
| Unlock | amonet-checkers v2.0.2 |
| Recovery | TWRP 3.7.0_9-0 |
| Way in | three-key gesture, then micro-USB |

### Why the three-key gesture exists

This model has no adb in Fire OS, and Amazon does not expose a fastboot shell.
There is also no developer mode, no USB debugging switch and no setting that
enables adb: those guides are for other devices. The unlock starts from the stock
bootloader, which is only reachable with **MUTE + VOL- + VOL+** held while power
is applied. That is the entire physical procedure: no opening, no pads, no
soldering.

### Boot modes

| Mode | How to reach it | USB id |
|---|---|---|
| Fire OS | no key | none (no adb interface) |
| Fastboot (stock) | unplug power, hold **MUTE + VOL- + VOL+**, apply power, hold until `=> FASTBOOT mode...`, let go, then connect micro-USB | `0bb4:0c01` |
| TWRP | after the unlock: **VOLUME UP** while applying power | adb, recovery |
| Hacked fastboot | after the unlock: **VOLUME DOWN** while applying power | `0bb4:0c01` |
| Pwned USBDL | after the unlock: **MUTE + VOL-** with micro-USB connected, then power | `0e8d:0003` |

`rebirth modes checkers` prints this at any time.

### Firmware matters more than anything else

The exploit is patched in build **8848** (Fire OS 6575.1). Amazon then reverted
that patch in **8851**, so a Show on 8851 can be unlocked again. A Show on 8848
cannot use `fastbrick` at all; the only remaining route is the TP30 bootrom short
(see [TP30.md](TP30.md)), and only on units that still expose BROM.

Known checkers builds:

```
2264  6086  6190  6200  6206  6208  6225  6436  6451  6558  6567
7575  7577  7595  7630  7632  7636  8146  8149  8150  8151
8848  <- patched, refuse
8851  <- reverted patch, works
```

Rules:

1. Read the build before connecting to Wi-Fi.
2. `8848` -> stop. Do not update to it, do not try `fastbrick` "just in case".
3. Anything else in the list above -> `fastbrick` is the route.
4. Newer than 8851 -> unverified. Rebirth warns and lets you decide.

### Firmware options

| id | Result | What changes | Keep? |
|---|---|---|---|
| `rooted-stock` | Root adb on your current Fire OS + `boot-root.img` | boot partition, adb flags | Amazon software stays, OTA can undo it |
| `lineageos` | LineageOS 18.1 (Android 11) + MindTheGapps 11 ARM + Magisk 31.1 root | system, data, boot | Alexa and Amazon services gone |
| `root` | Root an existing LineageOS 18.1 with Magisk 31.1 from TWRP | boot only | LineageOS and data kept |
| `twrp-only` | Unlock + TWRP, Fire OS untouched | LK, recovery | Nothing else |
| `restore-stock` | Amazon OTA through TWRP | system (and whatever the OTA carries) | Back to Amazon, locked state varies |

`rooted-stock` also lets you:

```sh
adb shell settings put global disable_bouncer 1   # install normal APKs
adb remount
adb shell mv /system/priv-app/com.amazon.paladin/com.amazon.paladin.apk \
             /system/priv-app/com.amazon.paladin/com.amazon.paladin.bak
adb reboot                                        # custom launcher takes over
```

Undo that launcher change by moving the `.bak` back.

### Verifying the result

```sh
adb devices                      # device or recovery
adb shell getprop ro.twrp.version    # 3.7.0_9-0 when in TWRP
adb shell id -u                  # 0 for root
adb shell getprop ro.build.version.number   # Fire OS build
adb shell getprop ro.lineage.version        # LineageOS build, if installed
```

Boot keys after the unlock:

```
VOLUME UP   + power -> TWRP
VOLUME DOWN + power -> fastboot
MUTE + VOL- + power -> insecure preloader USBDL (amonet v2+)
power               -> normal boot
```

### Undo

* Rooted stock: flash an Amazon OTA in TWRP.
* LineageOS: flash an Amazon OTA in TWRP (this wipes data).
* Locked again: flashing a stock OTA does not relock the bootloader. Amazon has no
  public relock path for this model; treat the unlock as permanent.

---

## Echo Show 8 (1st Generation) - `crown`

| | |
|---|---|
| Model | C7H6N3 |
| Product | AEOCW |
| Released | 2019 |
| SoC | MediaTek MT8163, quad Cortex-A53 |
| Display | 8" 1280x800 touch |
| Ports | micro-USB (data), power barrel |
| Boot chain | BROM -> preloader -> LK -> Fire OS |
| Unlock | amonet-crown v2.0.2 |
| Way in | three-key gesture, then micro-USB |

### What differs from the Show 5

The chain is identical to `checkers`: stock fastboot, amonet's bootrom payload, a
patched preloader and LK, then TWRP. The payloads are not: `amonet-crown` carries
crown's own preloader, LK and TWRP, and its own LineageOS build. Every Show
package extracts to a `fastbrick` script next to a `bin` folder, so they look
alike; using the wrong one leaves the Show in a boot loop. Rebirth refuses a ZIP
whose name is not crown's.

### Firmware

Build **8848** (Fire OS 6575.1, NS65751/8848) shipped the bootloader patch. On
this board the patched LK and TEE are also in **8851**, so both are refused: the
two releases share `lk_build_desc fbacd25-20260415` and TEE version 2. **8151 and
older** is the documented range.

```
6074  6208  6436  8146  8149  8150  8151   <- documented, works
8848  8851                                  <- patched, refused
```

crown ships 23 OTAs between 6074 and 8851; a build that is not in the list above
is treated as unverified (a warning, not a refusal).

### Firmware options

| id | Result | Erases? |
|---|---|---|
| `lineageos` | LineageOS 18.1 (Android 11) + MindTheGapps 11 ARM + Magisk 31.1 root | yes |
| `root` | Root an existing LineageOS 18.1 with Magisk 31.1 from TWRP | no (boot only) |
| `twrp-only` | Unlock + TWRP, Fire OS untouched | no |
| `restore-stock` | Amazon OTA through TWRP | system (and whatever the OTA carries) |

### Downloads are automatic

Rebirth downloads `amonet-crown-v2.0.2.zip` from the XDA attachment, or from the
pinned Internet Archive copy when XDA blocks scripts. It checks the SHA-256,
checks that the file name names the board, checks that `fastbrick` is inside,
extracts it and runs the vendor's script unchanged. The LineageOS, MindTheGapps
and stock OTA files are also downloaded automatically; the OTA comes from
FTVDB's JSON database and is checked against its MD5.

The `lineageos` plan does **not** make the automatic restore point that the Show
5 (1st gen) plan makes. It stops at a manual TWRP backup of boot and system
before the wipe; keep that folder.

---

## Echo Show 5 (2nd Generation) - `cronos`

| | |
|---|---|
| Model | C76N8S |
| Product | AEOCN |
| Released | 2021 |
| SoC | MediaTek MT8163, quad Cortex-A53 |
| Display | 5.5" 1024x600 touch |
| Audio | 2 microphones, camera with a shutter |
| Ports | micro-USB (data), power barrel |
| Boot chain | BROM -> preloader -> LK -> Fire OS |
| Unlock | amonet-cronos v2.0.2 |
| Way in | three-key gesture, then micro-USB |

### checkers or crown?

The model numbers look alike and the software is closer to `checkers` than to
`crown`: cronos runs the same Fire OS 6574.1 / 8149 release the checkers notes
pin (NS65741/8149) and its kernel config differs from checkers in 20 lines and
from crown in 74. None of that makes the files interchangeable. Use
`amonet-cronos`, the cronos LineageOS build and a cronos OTA, all of which name
the board.

There is no action button on this model: mute is its own button, with separate
volume keys. The gesture is all three at once, as on the other Shows.

### Firmware

Build **8848** (Fire OS 6575.1, NS65751/8848) is the patched release and is
refused. Amazon reverted that patch in **8851**, and a cronos on 8851 has been
unlocked with amonet-cronos v2.0.2, so a Show on 8848 should update to 8851 and
unlock immediately.

```
5411  6208  6225  6426  6436  6451  6567  7577  7595  7632  7636
8146  8149  8150  8151  8851   <- 8149 is the pinned build; 8150/8151 unverified
8848                          <- patched, refused
```

### Firmware options

| id | Result | Erases? |
|---|---|---|
| `lineageos` | LineageOS 18.1 (Android 11) + MindTheGapps 11 ARM + Magisk 31.1 root | yes |
| `root` | Root an existing LineageOS 18.1 with Magisk 31.1 from TWRP | no (boot only) |
| `twrp-only` | Unlock + TWRP, Fire OS untouched | no |
| `restore-stock` | Amazon OTA through TWRP | system (and whatever the OTA carries) |

As on crown, Rebirth downloads `amonet-cronos-v2.0.2.zip` itself, checks its
SHA-256 and contents, and extracts it. The LineageOS ZIP comes from
`amazon-oss/releases`, and the stock OTA comes from FTVDB with an MD5 check. The
`lineageos` plan asks for a manual TWRP backup before the wipe instead of making
a restore point.

### Undo

Flashing a stock cronos OTA in TWRP returns Fire OS. It does not relock the
bootloader; treat the unlock as permanent.

---

## Echo Dot (2nd Generation) - `biscuit`

| | |
|---|---|
| Model | RS03QR |
| Product | AEOBC |
| Released | 2016 |
| SoC | MediaTek MT8163, quad Cortex-A53 @ 1.5 GHz |
| RAM / storage | 512 MB / 4 GB |
| Audio | 4 mics, TLV320AIC3101 array, TLV320AIC32x4 DAC, 3.5 mm out |
| Ports | micro-USB (data), power barrel |
| Boot chain | BROM -> preloader -> LK -> Fire OS |
| Unlock | amonet, driven by firebreak |
| Way in | micro-USB, nothing else |

### Why this one is easy

The micro-USB port is wired to the SoC's USB controller, and amonet's bootrom
payload is reachable straight through it. There is no button gesture, no UART,
no test pad, and no case clip to break. `firebreak` identifies the bootloader and
picks the route itself; you do not need to know the build in advance.

### Firmware and routes

firebreak knows these states:

* **Stock Fire OS 6** -> amonet v2.0.1 route, root adb on build 8349.
* **Stock Fire OS 5** (5.4.2.7 through 5.5.5.4) -> the Fire OS 6 target first
  installs Amazon's bridge build 4315, then moves to 8349.
* **Already unlocked** -> moves straight to the target.
* **Fire OS 5.5.5.4 + TWRP** -> the `fireos5` target: amonet v1.1.0, TWRP
  3.7.0_9-bboe2.

Known builds:

```
Fire OS 5: 1969 1973 2582 2966 4310 4313 4315 4405 4655 4781
           4929 5041 5531 6009 6086 6176 8146 8149
Fire OS 6: 8338 8344 8349 8888
```

No build is blocked for this device. The Dot 2 is the only Echo where firebreak
declares a Fire OS 5 chain at all.

### Boot modes

No screen, so the ring is the display. Which button reaches TWRP depends on the
amonet version firebreak installed.

| Mode | How to reach it | Ring |
|---|---|---|
| Fire OS | no key, just power | lights when ready |
| TWRP | unplug, hold **VOLUME UP**, plug back in | white |
| TWRP (amonet v1) | unplug, hold **MUTE**, plug back in. Used when you unlocked with `unlock fireos5` | white |
| Bootrom | unplug, hold **MUTE**, plug back in. The last resort when TWRP will not start | off |
| Fastboot | the exploit, or `adb reboot bootloader` | green (stock) or rainbow (amonet) |

`rebirth modes biscuit` prints this, and `rebirth detect` says which mode the Dot
is in right now.

### Firmware options

| id | Result | Erases? |
|---|---|---|
| `fireos6` | Root adb on Fire OS 6 8349, setup preserved | no |
| `magisk` | Unlock, then flash Magisk 31.1 from TWRP for persistent `su` | no |
| `fireos5` | Rooted 5.5.5.4, amonet v1.1.0, TWRP 3.7.0_9-bboe2 | yes |
| `factory-reset` | Fire OS 6 8349 + TWRP, clean | yes |
| `postmarketos` | postmarketOS on Linux: voice satellite, Music Assistant, Bluetooth speaker, ring, buttons | yes |
| `echomuse` | emOS: EchoMuse's Linux userspace, stock boot image kept in slot B | no (boot partition only) |
| `postmarketos-stock` | Stock layout back, then Fire OS 6 on both slots | yes |
| `stock` | Amazon Fire OS, locked | yes |

#### postmarketOS

A community port (`liamtw22/pmaports-biscuit`) with a mainline-based 7.0-rc6
kernel. It needs **amonet v2** (firebreak's default `unlock`), TWRP, **Fire OS 6
on both slots**, and the backup zip from the same release. A locked Dot has no
TWRP and no adb; the postmarketOS plan starts by unlocking it. A Dot that is
already in TWRP on amonet v2 skips the unlock step and continues the install
from recovery, without a reboot to Fire OS: Rebirth proves the chain from
`ro.boot.lk_build_desc` and `ro.twrp.version`, the properties firebreak reads,
so amonet v1's TWRP is refused instead of mistaken for v2. A Dot with no
Fire OS setup (never provisioned) has nothing to copy for Fire OS 6, so the
plan runs `unlock fireos6 --factory-reset` for it: Fire OS 6 8888 with TWRP
3.7.0, erased. After that,
unplug the Dot, hold **VOLUME UP** and plug the micro-USB cable back in: the ring
turns white and `adb devices` shows `recovery`. The install merges the Fire OS system, cache and
userdata partitions, writes the system, and stores this Dot's own firmware,
speaker curve, sounds and ring animations in a settings partition. Known issues
are upstream's: Bluetooth audio starves 2.4 GHz Wi-Fi, the clock starts at 2010
after power loss, and the return to Fire OS has not been tested end to end by the
project. Rebirth downloads and checksum-verifies every zip.

#### EchoMuse / emOS

Replaces the boot partition with a small Linux userspace built from the Dot's own
kernel; the original image goes to the second slot and is downloaded to your
computer first. The install itself is EchoMuse's browser wizard (Chrome or Edge,
WebUSB) running from Home Assistant OS, so Rebirth prepares the Dot, checks the
unlock and explains the recovery buttons rather than driving the wizard.

#### Going back

`postmarketos-stock` restores the stock partition table and this Dot's own
persist, boot and misc partitions, then Fire OS 6 is flashed twice, once per
slot. amonet and TWRP stay installed, so the Dot stays unlocked. It needs the
`biscuit-backup` folder from the original install.

After `fireos6`:

```sh
adb shell id -u        # 0
adb connect <dot-ip>:5555   # only from the computer whose adbkey unlocked it
```

Keep `~/.android/adbkey`. Any other computer sees `unauthorized`.

### Important hardware facts

* Mute latch: `/sys/devices/soc/10010000.keypad/amz_privacy/state`
  (world-readable). **Do not read the other files in that directory**: reading
  `power_button_state` crashes the kernel on this SoC and the watchdog reboots
  the Dot.
* Bluetooth is MediaTek WMT over `/dev/stpbt`, H4. It comes up when opened.
* The speaker DAC is at i2c `2-0018`; its HP driver gain is a 0-35 scale
  (-6 to +29 dB).
* There is no `ip` binary in Fire OS; toybox `ifconfig` is there.

### Undo

```sh
uvx --managed-python firebreak@latest stock
```

This erases the Dot and locks it again. `firebreak backup DIR` before unlocking
is a good habit; it needs TWRP, so it is a post-unlock step.

---

## Fire HD 10 / HD 10 Plus (11th Generation) - `trona`

| | |
|---|---|
| Model | KFTRWI (3 GB) / KFTRPWI (4 GB) |
| Released | 2021 |
| SoC | MediaTek MT8183, octa-core Cortex-A73/A53, Mali-G72 |
| Display | 10.1" 1920x1200 |
| Ports | USB-C (data + power), microSD |
| Boot chain | BROM -> preloader -> LK -> Fire OS 7 |
| Unlock | GhostLock temporary root (`root.bat`), then amonet-trona v1.2.0 (`unlock.bat`) |
| Recovery | TWRP after the unlock; LineageOS recovery replaces it for 24.0 |
| Way in | USB-C and adb, nothing opened |

### The unlock is two stages

1. **GhostLock** gives a root shell over adb. It lasts until the tablet reboots
   or the screen is unlocked, and it installs nothing that survives.
2. **`unlock.bat`** (Windows; `unlock.sh` elsewhere) takes that shell, talks to
   the MediaTek bootloader and writes the exploit: patched LK, unlocked
   fastboot, TWRP. The unlock is persistent.

Rebirth runs both vendor scripts unchanged. The plan checks USB debugging and
the build first, extracts `ghostlock-trona-v1.0.1.zip` and runs its `root.bat`
in its own console window without waiting for it to close (`root.bat` stops at
the interactive `trona:/ #` prompt and then a `pause`), then checks the
temporary root shell (`adb shell su -c id` must print uid=0;
`adb shell id -u` and the port 9999 bind shell are also checked) before it runs
`unlock.bat`. After GhostLock, the tablet must stay locked on the lock screen;
unlocking it or rebooting drops the shell. Rebirth downloads both ZIPs itself:
the XDA attachment first, then the Internet Archive copy of the same
attachment with its SHA-256 pinned. A copy already in the workspace or
Downloads is used first, and existing XDA attachment names like
`ghostlock-trona-v1-0-1-zip.6404099` are accepted.

### Firmware

Build **4494** (Fire OS 7.3.3.1, PS7331/4494) patches GhostLock. There is no
temporary root on it, so there is no unlock, and Rebirth refuses the build.
Build **4463** (7.3.2.x) is the one the amonet-trona notes show.

```
4463   7.3.2.x   <- documented, GhostLock works
4494   7.3.3.1   <- GhostLock patched, refused
```

A build that is not listed is only a warning: anything older than 4494 should
still take the temporary root, but confirm on the thread first. Fire OS reports
the build as `PS7331.4463N`, so Rebirth parses the trailing number.

### Targets

| id | Result | Erases? |
|---|---|---|
| `lineageos` | LineageOS 24.0 (Android 17, beta) + MindTheGapps 17 arm64 + Magisk 31.1 root | yes |
| `root` | Root an existing LineageOS 24.0 with Magisk 31.1; boot partition only | no |
| `unlock` | Unlock + TWRP, Fire OS and data kept | no |
| `google-play` | Google Play + certification + debloat | no |
| `debloat` | Debloat + OTA blocking | no |
| `restore` | Re-enable the packages | no |

### LineageOS 24.0 install path

LineageOS 24.0 for trona installs through **LineageOS recovery**, not TWRP:

1. Confirm amonet is v1.2.0 or newer (it fixes TWRP being replaced by the stock
   recovery). Update it by flashing the ZIP in TWRP.
2. `fastboot flash recovery recovery.img`, then `fastboot reboot recovery`.
   Rebirth patches a copy of `recovery.img` first so recovery ADB accepts the
   PC for sideload (the v0.1 image sets `ro.adb.secure=1` with a broken
   `/adb_keys` link).
3. In recovery: Factory reset > Format data / factory reset. 24.0 forces
   encryption, so data cannot be inherited; coming from 18.1 needs the wipe too.
4. Apply update > Apply from ADB, then `adb sideload lineage-24.0-*-trona.zip`.
5. Sideload MindTheGapps 17 **arm64**. Recovery reports a signature failure.
   Press **Volume Down** once to select **Yes**, then press **Power**. That is
   expected.
6. Reboot and wait. First boot is slow.
7. Root with **Magisk v31.1**: power off, hold **VOLUME DOWN**, connect USB to
   reach hacked fastboot, then run **Root LineageOS 24.0 with Magisk 31.1**.
   Rebirth extracts `boot.img` from the LineageOS ZIP, patches it with Magisk
   and the skip_initramfs fix (`skip_initramfs` -> `skip_initramfz` inside
   `magiskinit`, which the amonet LK for both trona and onyx needs), flashes
   `boot`, and reboots. If LineageOS does not start, flash the original
   `boot.img` from the LineageOS ZIP in fastboot to undo root.
8. In LineageOS enable **Developer options > USB debugging**, then run **Install
   the Magisk app** so Rebirth installs `Magisk-v31.1.apk`.

Steps 1-6 have been run on a real Fire HD 10 (11th gen) and Windows PC: unlock,
patched recovery, ROM and MindTheGapps sideload, and first boot. The Magisk root
step uses the XDA-verified trona fix.

### Root only path

If the tablet is already unlocked and running LineageOS 24.0, pick the `root`
target. It skips the unlock, recovery flash, data wipe and ROM/GApps sideload.
It has three steps:

1. **Get the LineageOS ZIP and Magisk 31.1.** Rebirth uses the LineageOS ZIP in
the workspace or Downloads, or downloads the newest one, and fetches
`Magisk-v31.1.apk`. Use the same `lineage-24.0-*-trona.zip` build that is
installed so the stock `boot.img` matches.
2. **Root LineageOS 24.0 with Magisk 31.1.** Power off, hold **VOLUME DOWN**,
connect USB, and run the step. It patches `boot.img` and flashes only the boot
partition, then reboots.
3. **Install the Magisk app.** Enable **Developer options > USB debugging** in
LineageOS, connect USB, and run the step to install `Magisk-v31.1.apk`.

Known issues from the thread: many trona panel revisions exist, so touch may not
work on some units; **the tablet does not charge in recovery or fastboot**; and
the ROM is a beta.

### Windows notes

* Kindle Fire drivers for adb.
* The hacked fastboot interface may not bind with the standard driver. The ROM
  thread links a WinUSB fastboot build
  (<https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot>).
* LineageOS recovery does not see a USB-C-to-USB-C cable on some setups; use a
  USB-A to USB-C cable.

### Undo

Flash any Fire OS 7 update for trona in TWRP (rename `.bin` to `.zip`). That
replaces the system, not the boot chain: the bootloader stays unlocked. If a
flash leaves the tablet unable to boot, connect micro-USB first and then power,
and run `unbrick-step.bat` from the amonet-trona folder.

---

## Kindle e-readers - `kindle`

| | |
|---|---|
| Models | Paperwhite 1-6, Kindle 4-12, Voyage, Oasis 1-3, Colorsoft, Scribe, Scribe 2 |
| Firmware | 5.6.1.1 to 5.20.3, with per-method and per-model gaps |
| Transport | micro-USB or USB-C; the Kindle mounts as a drive, no adb and no fastboot |
| Unlock | None: these are software jailbreaks, the bootloader stays locked |
| Detection | `system/version.txt` on the mounted drive, e.g. `Kindle 5.18.2 (443455 025)` |

### Routing

Which jailbreak fits is decided by the exact firmware first, then the model. The
methods overlap, and kindlemodding.org's wizard returns the first match in its
`jailbreaks.json`; Rebirth uses the same order, so its advice matches the
wizard's:

| Method | Firmware | Models | Needs |
|---|---|---|---|
| SpiderCat | 5.16.3 - 5.19.5 | PW4, KT4, KOA3, PW5, KT5, KT6, PW6, CS, KS, KS2 | Wi-Fi; book sideloaded by Rebirth |
| Véra | 5.17.1 - 5.20.3 | PW5, KT5, KT6, PW6, CS, KS, KS2 | Model code asked once; Rebirth downloads both books and copies them to `documents/` |
| WinterBreak2 | 5.6.1.1 - 5.16.3, plus 5.16.5 | PW1-5, KV, KT2-5, KOA1-3, KS | PC; Wi-Fi |
| Nosebleed | 5.16.4 - 5.18.6 (PW6, KT6: 5.17.1.0.4) | KT5, PW5, KOA3, PW6, KT6 | PC; Wi-Fi |
| Sanctuary | 5.16.4 - 5.18.3, except 5.16.5 | PW4, KT4, KOA3, PW5, KT5, KS, KT6, PW6, KS2, CS | Wi-Fi; port scan can take 20 minutes |
| WinterBreak | 5.6.1.1 - 5.18.0.2 | every supported model | PC; registered Kindle |
| SpringBreak | 5.18.1 - 5.19.2.0.1 (PW4, KT4: 5.18.1.1.1) | KT5, PW5, KT4, PW4 | PC; registered Kindle |
| AdBreak | 5.18.1 - 5.18.5.0.1 (PW4, KT4: 5.18.1) | KOA3, PW5, KT5, KS, KT6, PW6, PW4, KT4 | PC; registered, ad-enabled Kindle |

### The auto target

`auto` is the default. It reads `system/version.txt` from the mounted drive and
builds the chosen method's plan, so the user never has to know the ranges. If
the drive is not mounted when the plan is built, the plan is a single step that
asks for the drive; the rerun routes.

An explicit `--option` still forks the plan, but its first step refuses when the
mounted firmware is outside that method's range and names the method that does
cover it. Nothing is copied before that gate.

### What Rebirth does, per method

* **Files:** WinterBreak2, Nosebleed, WinterBreak and SpiderCat are downloaded
  and copied to the root (or `documents` for the book).
* **SpringBreak and AdBreak:** the release stays in the workspace; SpringBreak's
  binary is run from there, and AdBreak patches a copy of `system/.assets` and
  copies it back after keeping the original.
* **Sanctuary:** nothing is copied; the browser steps are guided.
* **Véra:** Rebirth downloads both `.azw3` books from kindlemodding.org/vera
  (the model code is asked once), picks the book for the mounted firmware and
  copies both to `documents/`.

### Known limits

* No method disables ads except where the jailbreak itself does; AdBreak does
  not, and needs ads to work.
* SpringBreak's fillers must be cleaned up or later boots take 15 minutes.
* A Kindle can download an OTA while it is online. Wall it off as soon as the
  jailbreak says so.
* Old firmware below 5.6.1.1 and firmware above 5.20.3 are not covered by these
  eight; the wizard lists legacy methods.

---

## Fire TV Stick 4K (2nd gen family) - `karat`

| | |
|---|---|
| Models | 4K Max 2nd gen (AFTKRT, 16 GB), 4K 2nd gen (AFTKM, 8 GB), 4K Plus (AFTMA08C15) |
| Released | 2023 (4K Plus: 2025) |
| SoC | MediaTek MT8696T (Max) / MT8696D (4K, Plus) |
| Transport | micro-USB, adb over the cable; no fastboot until the unlock |
| Unlock | GhostLock temporary root, then amonet-karat v1.4.0 `unlock.bat` |
| Recovery | TWRP 3.7.1_12-0, installed by the unlock |
| Root | Magisk, flashed from TWRP |

Product strings: `karat` (4K Max), `mantra` (4K), `mantra_plus` (4K Plus). All
three run the same exploit and TWRP build. The 1st gen 4K Max is `kara` and the
1st gen 4K is `mantis`; those are different boards and are not covered.

### The two stages

1. **GhostLock** (CVE-2026-43499, an IonStack kernel bug) pushes a preload and
   leaves a root shell over adb. It also disables the OTA packages while it
   runs. The shell, and the `su` it installs, last until the next reboot.
2. **`unlock.bat`** takes that shell, writes kaeru into LK, rewrites the IDME
   data, unlocks the bootloader and replaces the stock recovery with TWRP. This
   part persists.

Magisk is what makes root persistent: the unlock alone gives an unlocked boot
chain and a custom recovery, not a rooted Fire OS.

### Firmware

| Build | Result |
|---|---|
| 8.1.6.9 (RS8169.3556) | supported |
| 8.1.7.4 (RS8174.3641 / 3648) | supported |
| 8.1.8.0 (RS8180.3729 / 3739) | supported |
| 8.1.8.5 (RS8185.3879 / 3898) | supported |
| 8.1.8.6 (RS8186/3977) and newer | patched: no temporary root, no unlock |

GhostLock matches exact kernel profiles, so a build the thread has not listed
may still refuse with no `Target: matched` line. Do not "update and hope": the
current update is the patched build.

### Flow

1. `karat-connect` checks product/model over adb.
2. `karat-firmware` refuses 8.1.8.6+ and anything below 8.1.6.9.
3. `karat-ghostlock` runs `root.bat` from the GhostLock ZIP in its own console
   window and does not wait for it to close; the window stops at
   `root@karat:/ #`.
4. `karat-temp-root` requires `su -c id` to print uid=0.
5. `karat-package` extracts `amonet-karat-v1.4.0.zip` and checks `unlock.bat`.
6. `karat-unlock` runs `unlock.bat`, which ends in `Unlock OK` and reboots to
   TWRP.
7. `karat-twrp` requires adb to report the stick as `recovery`.
8. `karat-backup` pulls `boot`, `system` and `vendor` to the workspace and
   records a SHA-256 for each, so a Magisk boot loop can be undone from Windows.
9. `karat-magisk` pushes Magisk as `/sdcard/Download/magisk.zip` and runs
   `twrp install /sdcard/Download/magisk.zip`; `karat-reboot` leaves TWRP.
10. `karat-verify` requires `su -c id` to print uid=0 after the boot.
11. `karat-ota` disables the update packages with `pm disable-user`, the same
    list the Fire TV debloat target uses. An update writes a new boot image and
    takes Magisk's root with it, and 8.1.8.6 would close GhostLock for good.
    A package the shell user cannot disable is retried through root, and the
    step reads `pm list packages -d` back to know what really changed.
    Fire OS refuses both OTA packages to the shell user, so the step runs them
    as root, clears the updater's data, and checks the state again after the
    next reboot.

### Known issues

* The Stick has no touchscreen: TWRP is driven by an OTG mouse and keyboard, or
  by `twrp install` / `twrp reboot` over adb.
* Unbricking needs a manual Linux or WSL run (`bootrom-step.sh`, then
  `fastboot-step.sh`); Rebirth has no automatic unbrick target for karat.
* Magisk may ask for approval on the TV before `su` works.
* Stock firmware goes on through TWRP as a `.bin` renamed to `.zip`; after a
  downgrade the TZ image has to be flashed too (the thread has the commands).
* The output of a successful `unlock.bat` is `r0rt1z2 was here :)`, `uid = 0,
  euid = 0`, the model line, `Unlock OK`, then `Rebooting to TWRP...`.

---

## Fire HD 8 (10th gen) - `onyx`

| | |
|---|---|
| Model | KFONWI (Fire HD 8 and HD 8 Plus) |
| Released | 2020 |
| SoC | MediaTek MT8168 |
| Unlock | mali_jit_jm (CVE-2023-6241) temp root + amonet-onyx `unlock.bat` |
| Recovery | TWRP (in amonet-onyx) |
| LineageOS | 24.0 (unofficial, amazon-oss/releases); 18.1 alternative |

Fire OS 7 is confirmed up to 7.3.3.1 (PS7331/4463N and PS7331/4494). The older
PS7331/4460 build reports 7.3.3.1 but its kernel is not in `mali_jit_jm`. On
that build Rebirth adds a local update step: it downloads the official 4494
full update from FTVDB's Amazon link, checks its MD5 and SHA-256, pushes it to
internal storage with adb and taps UPDATE in Settings > System Updates while
Wi-Fi stays off, so Fire OS cannot fetch a newer patched build. Rebirth then
downloads the `mali_jit_jm` temporary root, checks its SHA-256, runs it and
runs `unlock.bat` to install TWRP.

Three targets are available:

* **Root LineageOS 24.0 only (Magisk 31.1):** for an unlocked onyx that already
  runs LineageOS 24.0. It fetches the `lineage-24.0-*-onyx.zip` build and
  Magisk v31.1, patches `boot.img` from the ZIP, flashes `boot` in hacked
  fastboot and installs the Magisk app over adb. It never checks for Fire OS,
  does not wipe data and does not reinstall recovery, the ROM or GApps.
* **Unlock + LineageOS 24.0 (Android 17) + MindTheGapps 17 arm64 + Magisk 31.1
  root:** unlock, then fetch the newest onyx build from `amazon-oss/releases`,
`recovery.img`, MindTheGapps and Magisk v31.1. Rebirth flashes LineageOS
recovery in fastboot, formats data and sideloads the ROM and GApps. It then
patches `boot.img` from the ROM ZIP with Magisk v31.1. The amonet-onyx
bootloader adds `skip_initramfs` to the kernel command line at normal boot
like trona's does, so the patch includes the `skip_initramfs` ->
`skip_initramfz` rename inside `magiskinit`. It then flashes `boot` in hacked
fastboot and installs the Magisk app over adb. If LineageOS does not start, flash the original `boot.img` from the
LineageOS ZIP in fastboot to undo root.
* **Unlock + TWRP + Magisk root (keep Fire OS):** Fire OS only. Magisk v31.1
  is flashed from TWRP and verified with `su -c id`, then OTA packages are
  blocked. If the tablet already runs LineageOS, Rebirth stops at the firmware
  check and tells you to choose the root-only target instead.

Rebirth never writes LK, preloader or TZ: onyx has no working BROM recovery.
Restore stock only by flashing Amazon's `.bin` renamed to `.zip` in TWRP.

## Fire HD 8 (12th gen) - `raspite`

| | |
|---|---|
| Models | KFRAWI / KFRAPWI / KFRASWI |
| Released | 2022-2024 |
| SoC | MediaTek MT8169 |
| Unlock | GhostLock + amonet-raspite `unlock.bat` |
| Recovery | TWRP (in amonet-raspite) |
| LineageOS | 24.0 official (download.lineageos.org/devices/raspite); 20 unofficial |

Fire OS 8 up to 8.3.3.8 RS8338/3339 is rootable. The other 8.3.3.8 build,
RS8338/3358, patches GhostLock, as does anything newer. The Windows plan runs
GhostLock `root.bat`, verifies the temp root, runs `unlock.bat`, flashes Magisk
from TWRP and blocks OTA packages. Never write LK, preloader or TZ.

## Fire 7 and older Fire TV Sticks (BootROM in WSL or Linux)

These entries share `rebirth/methods/fire_guide.py`. Rebirth checks the model and
Fire OS build over adb, downloads and runs GhostLock's Windows scripts for
`sheldon` and `mantis`, then runs the packaged BootROM scripts in WSL 2 with
usbipd-win on Windows. Rebirth also downloads the unlock package and any
available ROM (plus sheldon's tz ZIP) so the BootROM stage and TWRP install need
no browser. If WSL 2 or usbipd-win is missing, the step shows the FireISO Linux
live USB fallback.

| Device | Codename | Models | BootROM entry | LineageOS |
|---|---|---|---|---|
| Fire TV Stick Lite / 3rd gen | `sheldon` | AFTSS / AFTSSS | GhostLock downgrade (Windows) + kamakiri, no opening | 20 (amazon-oss/releases) |
| Fire TV Stick 4K 1st gen | `mantis` | AFTMM | GhostLock downgrade (Windows) + kamakiri, case open + pin short | 14.1 |
| Fire TV Stick 2nd gen | `tank` | AFTT | amonet-tank, case open + CLK short; Dec 2019+ fused | 14.1 |
| Fire 7 5th gen | `ford` | KFFOWI | amonet-ford; volume button on old preloader, else pin short | 14.1 / 12.1 |
| Fire 7 7th gen | `austin` | KFAUWI | amonet-austin; pin short | 14.1 / 12.1 |
| Fire 7 9th gen | `mustang` | KFMUWI | amonet-mustang; mtk-su on 6.3.1.2 and older, else pin short | 24.0 (GitHub) / 14.1 / 16.0 |

On Windows these need WSL 2 and usbipd-win for the automatic BootROM stage. A
Linux live USB with FireISO is the fallback because the default WSL kernel does
not have the FireISO patch. The hardware entry step (button or pin short) is
still manual. Unbricking needs Linux or WSL. Unlocking the Sticks drops Widevine
to L3.

---

## Not supported, and why

| Device | Codename | Reason |
|---|---|---|
| Echo Show (1st gen, 2017) | `knight` | No public unlock. Fire OS 5, different boot chain. |
| Kindle 2026 / Paperwhite 2026 / Scribe 3 / Scribe Colorsoft | `KT7`, `PW7`, `KS3`, `KSC` | dm-verity enforces the system partition, so a jailbreak cannot persist. |
| Legacy Kindles (4th gen and older, Touch/K5, early Paperwhite, Voyage, early Oasis) | `K4`, `K5`, `PW`, ... | Legacy packages exist on kindlemodding.org/MobileRead but Rebirth does not automate them. |
| Echo Show 2nd gen | `bishop` | No public unlock. |
| Echo Dot 3rd gen (2018) | `donut` | Unlock exists (kamakiri-donut) but needs the case opened and wires on TM3/TM4/TM5. |
| Echo Dot 3rd gen 2019-20 | `crumpet` | Dot 3 unlock does not work. |
| Echo Dot with clock | `doebrite` | No unlock. |
| Echo Dot 4th/5th gen | `brownie`, `cannoli` | Work in progress upstream; not supported here. |
| Echo Flex / Pop / Studio | `croissant`, `churro`, `octave` | No public unlock. |
| Echo Show 8 2nd gen | `athena` | Has a public amonet route, but it is not shipped here yet. |

postmarketOS does exist for the Show 5 (`amazon-checkers`), but it is archived
upstream: it is out of `pmbootstrap`, the kernel package has to be built by hand,
and 3D acceleration and Bluetooth are listed as broken. Rebirth does not offer it
as a target, because it cannot be installed from Windows by a normal user. Build
it from a Linux machine if you want it; the wiki page is
<https://wiki.postmarketos.org/wiki/Amazon_Echo_Show_5_(amazon-checkers)>.

If you want to extend Rebirth, add one `Device` to `rebirth/catalog.py` and one
module under `rebirth/methods/`. The runner, firmware gate, state journal and
detection are generic.


## Late-2026 device wiki additions

The searchable wiki contains 68 entries in total. New entries added after the
late-2026 research pass:

* **Windows unlock (`unlock` option, same two-stage shape as onyx/raspite):**
  quartz (Fire 7 2022), maverick (Fire HD 10 2019), sunstone (Fire Max 11
  2023), tungsten (Fire HD 10 2023), kara (Fire TV Stick 4K Max 1st gen).
  quartz/sunstone/tungsten use GhostLock; maverick uses SnuSnuRoot, which
  Rebirth downloads, verifies and runs. All have Play/debloat/restore where
  applicable and Magisk 31.1 root. Fire OS 8.3.3.8 RS8338/3358 and newer are
  refused on the Fire OS 8 models; tungsten can also fail on a set secure-boot
  eFuse.
* **Legacy Fire tablets (BootROM):** ariel, aston, memphis, thebes, giza,
  douglas, karnak run their packaged amonet scripts in WSL 2 with usbipd-win on
  Windows, or from Linux. suez has its own `step-1.sh` flow and still shows the
  source-thread Linux steps. amonet was never patched on these boards.
* **Echo / Fire TV guided routes:** rook (Echo Spot 1st gen, Windows firebreak
  `unlock fireos5`), athena (Show 8 2nd gen), cupcake (Echo Input), brownie
  (Dot 4), cannoli (Dot 5), laser (Echo 4), bueller (Fire TV 1), sloane (Fire
  TV 2), needle (Fire TV 3), stark (Cube 1), raven (Cube 2), gazelle (Cube 3),
  thor/apollo (HDX 2013). Firmware ceilings are enforced where the thread
  documents one (bueller 51.1.0.2, needle/stark 6.2.5.8, gazelle PS7717).
* **Kindle:** Shadow added for firmware 5.19.4 to 5.19.6. Rebirth downloads
  `shadow.zip`, unpacks it and launches the Shadow tool for this PC. Legacy
  Kindle methods remain manual-only.
* **Limited / no public method (wiki entries only, `info` step):** saturn,
  montoya, soho, callie, calypso, crumpet, churro, ganache, cheesecake,
  croissant, octave, hypnos, rhodes, theia, hoya, baklava, knight, bishop,
  sonar, lidar, madeleine, macaroon.

### Search, specs and boot modes

Each entry carries display and memory specifications where known, a category
image (tablet, Fire TV, Echo speaker, Echo display, Kindle), its method badge
(`method`, `guide`, `limited`, `none`), options and source links. The desktop
welcome screen searches all of this live and shows the selected device's
specification panel. `rebirth search <words>` does the same in the terminal.

Detection now reports a boot mode as well as a USB ID: Fire OS normal,
Recovery/TWRP, ADB sideload, unauthorized, offline, Fastboot, MediaTek
BootROM, preloader, MTP storage or driver error. The desktop app rescans USB
in the background and shows the detected device's image, mode, serial/build,
specs and option buttons at the top of the welcome screen.
