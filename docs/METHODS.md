# How the unlock actually works

This is the technical layer, in the order the hardware runs it. Read it once and
the step list stops looking like magic.

---

## 1. The boot chain

Both supported Echos are MediaTek MT8163 devices running Android under Fire OS.

```
  power on
     |
     v
  BROM  (boot ROM, in the SoC, immutable)
     |   reads the preloader from eMMC
     v
  Preloader  (first-stage bootloader, on eMMC)
     |   loads and verifies LK
     v
  LK  ("little kernel", second-stage bootloader)
     |   loads boot.img, verifies with dm-verity / AVB
     v
  Linux kernel -> Android / Fire OS
```

Two extra pieces sit beside that chain:

* **TEE** (TrustZone) - the secure world. It holds rollback counters and keys.
* **Anti-rollback fuses** - one-way counters for preloader, TEE and LK. Flashing
  an older component than the fuse allows fails, even with an unlocked
  bootloader. This is why "just downgrade it" is not advice.

### BROM USB Download mode

The BROM contains a USB download mode used at the factory. It is reachable before
any flash is read, sometimes by a USB handshake, sometimes only by strapping a
test point to ground during power-up. In that mode the BROM accepts a small
payload into SRAM and jumps to it.

That is the whole basis of amonet: if you can reach BROM, you can run code with
the BROM's own privileges, before any signature check exists.

### What amonet does

1. **BROM payload** - runs in SRAM, brings up eMMC, reads and writes the boot
   areas, and exposes a small command channel to the PC.
2. **Preloader payload** - patches the on-disk preloader so it no longer refuses
   an unsigned LK, and gives the host a way back in.
3. **LK patch ("kaeru")** - unlocks the bootloader state, disables the signature
   gate, and leaves fastboot able to write partitions.
4. **TWRP** - written to the recovery partition. From here everything is normal
   Android recovery work.

The chain is deliberately ordered. If it stops halfway, the BROM is still
reachable, which is what makes a "brick" recoverable on these devices.

### The brick window

`fastbrick` prints a 10-second grace period. Before it, the run is safe to stop.
After it, the tool is writing the preloader/LK/TEE area. Interrupting that window
can leave the device unable to start, and depending on what was already written,
BROM may be the only way back.

This is why the tool says "do not unplug" in three different places.

---

## 2. Echo Show 5, Show 8 and Show 5 (2nd gen): `fastbrick`

All three Shows walk this chain. Only the payload changes: `amonet-crown` and
`amonet-cronos` ship their own `fastbrick/<codename>/` profile, preloader, LK and
TWRP, and the three packages extract to the same file names. Rebirth keeps one
profile per board (`rebirth/methods/show_amonet.py`) and refuses a ZIP whose
name is not the board's.

`amonet-checkers-v2.0.2.zip` contains:

```
fastbrick.bat / fastbrick.ps1 / fastbrick.sh    host driver
bootrom-step.sh                                 Linux BROM entry
fastboot-step.sh                                Linux fastboot entry
brom-payload/                                   SRAM payload (C, GPLv2)
pl-payload/                                     preloader payload
fastbrick/<codename>/                           per-device images and profile
fastboot, modules/, idmetool                    bundled tools
```

On Windows, `fastbrick.bat` calls the PowerShell driver. It talks to the
bootloader over USB, sends the payload, waits for the patched preloader, writes
the new LK and TWRP, and reboots.

The stock fastboot is reached with the three-key gesture. That is not a
convenience: Fire OS on this model has no adb, so the bootloader is the first
execution context a user can reach.

### Starting from the mode the device is in

`rebirth/entry.py` chooses the first step of any plan from the live USB mode.
It reads TWRP recovery, ADB sideload, stock recovery, stock fastboot and
amonet's hacked fastboot (the `kaeru-version` getvar or an unlocked-only USB
interface), then skips only the steps that mode proves are already done:

* TWRP or sideload means the unlock is installed. The plan lands on its first
  recovery step (for example `pmos-prereq` on a Dot, `flash-recovery` on a
  tablet, or `twrp-verify` on a Show). On the Dot's postmarketOS target the
  skip still requires the amonet v2 TWRP probe; an unproven chain stops at the
  unlock gate.
* Hacked fastboot also means the unlock is installed. A LineageOS target on a
  tablet lands on `flash-recovery`, an unlock target on `twrp`, and a Show
  `rooted-stock` target on `bootroot` or `fastboot-flags`.
* Stock fastboot does not prove an unlock. A Show skips only the button and
  mode steps, then keeps the build check, drivers, amonet package and
  `fastbrick`.
* A normal Fire OS boot, stock recovery, BootROM or preloader changes nothing.

Both the desktop app and the CLI apply the same rule before the first step and
print the detected mode and the landing step. `--restart` in the CLI keeps the
old start at step 1, and the app's step list still lets you jump or skip by
hand.

After the unlock the keys change (Volume Up = TWRP, Volume Down = fastboot), and
amonet v2 adds a fourth mode: **MUTE + VOL- at power-on exposes an insecure
preloader USBDL port**, which is the recovery door if a later flash goes wrong.

### Root, without replacing the OS

`boot-root.img` is a boot image that:

* runs `adbd` as root,
* installs a permissive `su` SELinux domain,
* leaves the rest of Fire OS alone.

`fastboot oem flags 61` turns adb back on in the bootloader; `fastboot flash boot
boot-root.img` writes it. From there:

```sh
adb shell id -u     # 0
```

This is a real root shell, not Magisk. It is also why an OTA can take it away:
Amazon rewrites `boot` on update.

### LineageOS

LineageOS 18.1 for checkers is an unofficial device tree. The install path is:

1. TWRP from the unlock.
2. Make a restore point: TWRP backs up Fire OS `boot` and `system`, Rebirth
   pulls the backup to the PC and records every SHA-256. See
   [RESTORE-POINTS.md](RESTORE-POINTS.md).
3. Wipe data/cache (Fire OS's encrypted data cannot be inherited).
4. Flash the ROM ZIP.
5. Flash MindTheGapps 11 **ARM** (32-bit userspace).
6. Reboot; first boot takes several minutes.

This replaces the system and boot partitions. Amazon's camera stack, Alexa
client, and DRM are gone. The hardware that remains - screen, touch, Wi-Fi,
Bluetooth, speakers, mics, camera - is driven by the device tree.

---

## 3. Echo Dot 2: `firebreak`

`firebreak` is a Python program that does what a careful human would do:

1. **Probe** - enumerate USB, adb and fastboot; read the bootloader's build
   string and unlock status.
2. **Identify** - map the bootloader to a known route (`biscuit` has several,
   from Fire OS 5 through Fire OS 6 8888).
3. **Move** - send the matching amonet payload, then drive fastboot and TWRP to
   the requested target.
4. **Verify** - boot the target and check that `su -c id` answers 0.
5. **Resume** - keep a journal keyed to the device serial so a stopped run
   continues instead of restarting at the bootrom, without letting a second
   identical Dot inherit its progress.

On Windows it reaches BROM through **UsbDk**, a filter driver that detours
kernel driver ownership so libusb can open `0e8d:0003`. Without UsbDk, Windows
libusb cannot open a device that the MediaTek serial driver holds.

Targets:

| target | ends in |
|---|---|
| `unlock` / `unlock fireos6` | root adb on Fire OS 6 8349, setup preserved |
| `unlock fireos6 --factory-reset` | Fire OS 6 8349 + TWRP, erased |
| `unlock fireos5` | rooted 5.5.5.4, amonet v1.1.0, TWRP 3.7.0_9-bboe2 |
| `stock [BUILD]` | Amazon Fire OS, locked, erased |

The Fire OS 5 target is unique to biscuit: firebreak declares its LK, its TWRP,
and the hash of that TWRP, so it can tell whether the chain is the one it wrote.

If `unlock` stops with `did not mount slot a's system`, TWRP could not mount the
active system slot, so firebreak could not read the installed Fire OS. It
writes nothing and leaves the Echo in TWRP. Run the erased target
(`unlock fireos6 --factory-reset`, shown as **Fire OS 6 + TWRP, erased**) to
write Fire OS 6 and TWRP without reading that slot. Rebirth shows these
recovery steps after a failed unlock and offers that target in the desktop app
and the CLI.

### Ring colours

```
solid blue        waiting for you, or the gesture did not take
solid green       stock bootloader fastboot
rotating rainbow  amonet's hacked fastboot
white             TWRP
off               bootrom, or no power
```

A ring stuck on blue is almost always cable or port. Try a USB 3 port before
changing anything else.

---

## 4. Replacing Fire OS on the Dot

The Dot's bootloader is unlocked once, and after that the boot partition belongs
to whoever flashes it. Two projects make that useful, and Rebirth drives both.

### postmarketOS

`liamtw22/pmaports-biscuit` is a community port with a mainline-based 7.0-rc6
kernel. It keeps Android out of the picture entirely: the Dot boots a small Linux
userspace that provides a Home Assistant satellite, a Music Assistant endpoint, a
Bluetooth speaker, the ring (including its animations), the four buttons and a
settings page on port 8080.

The route, as the `postmarketos` target implements it:

0. The Dot must be unlocked with **amonet v2** and running **Fire OS 6**, because
   the install runs from TWRP. A locked Dot has no TWRP and no adb. The first
   step runs firebreak's default `unlock` (amonet v2.0.1, its TWRP, and Fire OS
   6 with root adb) unless the Dot already answers root adb on Fire OS 6. A Dot
   with no Fire OS setup (`device_provisioned=0`) has nothing to copy for Fire
   OS 6, so the step runs `unlock fireos6 --factory-reset` instead: Fire OS 6
   8888 with TWRP 3.7.0, erased. Then TWRP is reached with **VOLUME UP** while
   plugging in (MUTE only on amonet v1, which the port does not support).
   If the Dot is already in TWRP on amonet v2, step 0 skips itself and the
   install continues from recovery without rebooting to Fire OS first.
   Rebirth checks `ro.boot.lk_build_desc` and `ro.twrp.version` as firebreak
   does, so amonet v1's TWRP is refused, not mistaken for v2.
1. Fire OS 6 must be on **both slots**. The installer reads the firmware it keeps
   for a restore from there. Rebirth downloads the newest biscuit Fire OS 6
   update from FTVDB, checks its MD5, and flashes it once per slot.
2. The release's `amazon-biscuit-backup.zip` is unpacked to the computer, then the
   Dot's own firmware, speaker curve, sounds and ring animations are copied into
   the `biscuit-backup` folder and marked COPIED. Nothing proceeds until it is.
3. `pmos-amazon-biscuit-*.zip` is checked against the release's `SHA256SUMS`,
   pushed through `adb`, and run from TWRP. It merges system, cache and userdata
   into one partition and adds a settings partition.
4. The installer's report at `/tmp/biscuit-install.txt` must end with
   `postmarketOS is installed.` Anything else is a failure, and the undo zip is
   the way back.
5. After the reboot and phone setup, the last step searches the local network
   for the settings page on port 8080 for up to three minutes. It prints the
   Dot's IP address and the `http://<ip>:8080/` URL to open. If the computer is
   joined to the Dot's `biscuit-XXXX` hotspot, it prints the setup page
   `http://192.168.4.1/` instead. The same check ends the in-place reinstall
   plan.

Known issues are upstream's, not Rebirth's: Bluetooth audio starves 2.4 GHz Wi-Fi,
the clock resets to 2010 after a power loss without NTP, and music playback can
stutter while the CPU is busy. After the setup page's **Connect** button joins
Wi-Fi, the `biscuit-XXXX` hotspot and its page at `192.168.4.1` close, so that
page stops loading or keeps retrying. Use the settings page on the normal
network instead: `http://<name>.local:8080` (or the Dot's IP address with
`:8080`), over plain HTTP. Port 80 is not used and a browser that forces HTTPS
cannot open it. The desktop app's **Find my Dot on Wi-Fi** button scans the
local network for port 8080, recognises the settings page by its
`biscuit-settings` server name and shows the Dot's IP address and URL.
The optional voice assistant (port 6053) and Bluetooth proxy
(port 6054) stay closed until they are installed or switched on in settings.

### EchoMuse / emOS

EchoMuse replaces the boot partition with a small Linux userspace built from the
Dot's own kernel, and keeps the original boot image in the second slot. The
install is a browser wizard (Chrome or Edge, WebUSB) running against Home
Assistant OS, so it cannot be driven from a terminal. Rebirth does the parts that
are device work:

1. Check the unlock, the cable and the mode, and get the Dot into TWRP.
2. Explain the escrow file: the wizard downloads `echomuse-stock-boot-*.img` to
   the computer, and that file is the only ten-second way back.
3. Print the recovery buttons, which differ between amonet v1 and v2.

The wizard's own failure modes have colour: solid amber means it is restoring
itself, red means the restore image is needed, an orbiting segment means it is
still applying.

### Undo

`postmarketos-stock` restores the stock partition table and this Dot's own
persist, boot and misc partitions, then flashes Fire OS 6 twice, once per slot.
amonet and TWRP stay installed, so the Dot stays unlocked. The `biscuit-backup`
folder is required and is why Rebirth refuses to continue without the COPIED
marker.

---

## 5. Trust, security and what you are actually giving up

An unlocked bootloader means **physical USB access is root access**. That is the
point, and it is also the risk.

* `adb` over USB is root. Anyone with your `~/.android/adbkey` can control the
  Dot. firebreak lets in only the key that ran the unlock.
* `adb` over Wi-Fi on 5555 is off unless you enable it. Do not leave it on.
* A permissive `su` SELinux domain weakens the sandbox. On a device whose only
  job is a Home Assistant satellite, that is a reasonable trade; on a device
  holding accounts, think about it.
* An unlocked Show will not receive Amazon's locked-down updates the same way.
  A stock OTA flashed in TWRP keeps the bootloader unlocked.

### What can still fail

* **Anti-rollback**: a component older than the fuse counter is refused. The
  exploit does not bypass this; it works with the installed chain.
* **Patched builds**: 8848 on checkers closes the fastboot door. No amount of
  re-running changes that.
* **Hardware revision**: some later units fuse off BROM USB download. The only
  way to know is to try `check_brom`, which is read-only.

---

## 6. Fire HD 10 (11th gen): GhostLock, then `unlock.bat`

trona is the one Fire tablet with a public bootloader unlock, and it is not a
bootrom handshake like the Echoes:

1. **GhostLock** is a kernel bug. Its exploit gives a root shell over adb, with
   no flash and nothing persistent: reboot or unlock the screen and it is gone.
2. **`unlock.bat`** (Windows) or `unlock.sh` uses that shell to talk to the
   MediaTek bootloader, writes a patched LK, an unlocked fastboot and TWRP. That
   part is persistent.

The split matters: the root shell has to exist *and* the tablet has to stay
untouched between the two steps. Rebirth downloads both ZIPs itself (the XDA
attachment first, else the Internet Archive copy with its SHA-256 pinned) and
runs both vendor scripts unchanged:
`root.bat` from `ghostlock-trona-v1.0.1.zip` in its own console window, which
stops at `trona:/ #` and stays open; Rebirth does not wait for it to close.
It then checks the root shell
(`adb shell su -c id` gives uid=0; `adb shell id -u` and the port 9999 bind
shell are also checked) and refuses to run `unlock.bat` without root. Before
that, the plan checks that USB debugging is on (Settings > Device Options >
About Fire Tablet, tap Serial Number 7 times, then Developer Options) and that
the Fire OS build is not 4494.

LineageOS 24.0 replaces TWRP's job with LineageOS recovery:
`fastboot flash recovery recovery.img`, then the ROM and GApps are `adb
sideload`ed into LineageOS recovery. 24.0 forces encryption, so data is
formatted first. On some panel revisions touch does not work; that is upstream's
known issue, not something the installer can change.

---

## 7. Fire HD 8 (10th gen): onyx

The Fire HD 8 10th gen (onyx) also uses a Windows unlock flow: mali_jit_jm gives
a temporary root shell, then amonet-onyx's `unlock.bat` installs TWRP and hacked
fastboot.

For onyx, the LineageOS 24.0 target runs the same unlock steps, then follows
the onyx install thread: update amonet-onyx in TWRP, fetch the newest
`lineage-24-onyx` ROM, recovery image and MindTheGapps 17 arm64 from
`amazon-oss/releases` and `MindTheGapps/17.0.0-arm64`, boot hacked fastboot,
flash LineageOS recovery, format data, sideload the ROM and GApps, and reboot.
It then roots LineageOS with Magisk v31.1: Rebirth patches `boot.img` from the
ROM ZIP, flashes `boot` in hacked fastboot and installs the Magisk app over adb.

There is also an onyx `root` target for a tablet that already runs LineageOS
24.0. It fetches the LineageOS ZIP and Magisk v31.1, then runs the same two
root steps. It never checks for Fire OS, TWRP or the unlock package. The Fire OS
`unlock` target stops with a message pointing to this root target if it finds
LineageOS on the tablet instead of Fire OS.

---

## 8. Kindle e-readers: routing by firmware

Kindle jailbreaks are software: the bootloader stays locked and the exploit runs
inside the reader. Which one works depends on the exact firmware first and the
model second, and the public methods overlap, so there is no single "the" Kindle
method.

Rebirth routes the way kindlemodding.org's wizard does. The wizard filters its
`jailbreaks.json` by model, firmware range, registration and ads, then
recommends the first match in array order. Rebirth encodes the same eight
methods, ranges, outliers and order:

```
SpiderCat     5.16.3 - 5.19.5
Vera          5.17.1 - 5.20.3
WinterBreak2  5.6.1.1 - 5.16.3 (+ 5.16.5)
Nosebleed     5.16.4 - 5.18.6 (PW6/KT6 stop at 5.17.1.0.4)
Sanctuary     5.16.4 - 5.18.3 (not 5.16.5)
WinterBreak   5.6.1.1 - 5.18.0.2   (registered)
SpringBreak   5.18.1 - 5.19.2.0.1  (registered)
AdBreak       5.18.1 - 5.18.5.0.1  (registered, ads)
```

The auto target reads `system/version.txt` from the mounted Kindle, which is the
running firmware rather than a stale release note, and builds that method's plan.
An explicit target is gated: if the mounted firmware is outside its range, the
first step stops and names the method that does cover it, before anything is
copied.

Delivery differs per method but the shape is the same: get the release, put it
where the exploit expects it, then let the Kindle's own browser, Store, book or
Settings page run it. Rebirth automates the file work; it never runs the
exploit. For Véra it downloads both books, picks the book for the mounted
firmware after the model code is confirmed, and copies them to `documents/`.
For Shadow it downloads the release and launches the Shadow tool for this PC.
SpringBreak's PC binary and AdBreak's `.assets` patch are the two host-side
exceptions, and both keep a copy of what they change.

---

## 9. Fire TV Stick 4K (2nd gen): GhostLock, then `unlock.bat`

The 2023 4K family is the second Amazon device with a Windows-native bootloader
route, and it is built the same way as trona:

1. **GhostLock** is the kernel exploit. Its preload leaves a root shell over
   adb and, while it runs, disables the OTA packages. It is gone after a reboot.
2. **`unlock.bat`** uses that shell to write kaeru into LK, rewrite the IDME
   data and replace the stock recovery with TWRP. The unlocked boot chain is
   persistent.

Magisk, flashed from TWRP, is a third step in the plan: the unlock alone gives
an unlocked boot chain and a recovery, not root in Fire OS. The plan verifies
both halves, `su -c id` before the unlock and after the reboot.

Rebirth runs `root.bat` in its own console window and does not wait for it to
close: the script ends in the interactive `root@karat:/ #` prompt and then a
`pause`. The temp-root step checks the shell over adb instead.

Before Magisk, `karat-backup` pulls `boot`, `system` and `vendor` to the PC as
raw images and records a SHA-256 for each. Magisk patches the boot image, and a
patch that does not boot cannot be undone from Fire OS: an update would also
close GhostLock, so there is no second unlock. TWRP's command line cannot
select vendor here (its letters are system, data, cache, recovery, boot,
and-sec and sd-ext, and this build mounts system at `/system_root`), so the
images come from the partitions' block devices instead. Restoring writes the
same bytes back with `dd`, the route the post-unlock thread uses for boot, and
works from Windows.

It then blocks the updates, because they undo the work. An OTA writes a new boot
image, and Magisk's root lives in the boot image it patched, so `su` stops
working. The same OTA would be 8.1.8.6 or newer, which closes GhostLock: the
temporary root cannot be had again, so the stick could not be unlocked a second
time. `karat-ota` disables the update packages with `pm disable-user`, which is
exactly what the Fire TV debloat target does; a stick that refuses them keeps
the router as the fallback.

The post-unlock thread for this family runs the same commands as root,
`adb shell su -c 'pm disable-user --user 0 ...'`, because Fire OS 7 and 8
answer the shell user with "Cannot disable a protected package" for the two OTA
packages. `karat-ota` therefore always goes through `su`, as one quoted string:
`su -c` needs the whole command as a single argument. It reads
`pm list packages -d` back instead of parsing the reply, and it clears the
updater's data, because an update it already downloaded can still install at
the next boot.

Two details are easy to miss. The temporary shell is lost on reboot, so the
GhostLock and unlock steps must run in one sitting with the cable connected. And
Fire OS 8.1.8.6 patches GhostLock, so the firmware gate is not cosmetic: a stick
on that build cannot be unlocked at all, and the plan refuses before copying
anything.

The BootROM stage runs in WSL 2 with usbipd-win on Windows where the model has a
standard `bootrom-step.sh` package, or natively on Linux. A FireISO Linux live
USB remains the fallback because the default WSL kernel lacks the FireISO patch.
Unbricking still needs a manual Linux or WSL run; Rebirth does not automate it.

---

## 10. Why this tool delegates

Rebirth does not embed amonet or firebreak. It:

* identifies the device,
* refuses impossible firmware,
* downloads the published ZIP or release itself (XDA attachment first, then a
  pinned Internet Archive copy, FTVDB record or project release, with checksum
  and layout checks),
* runs the vendor's own script,
* explains each state and verifies the result.

That keeps the exploit code with the people who maintain it, and means a new
release from R0rt1z2 or bboe can be picked up without Rebirth shipping a fork.
