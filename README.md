# Rebirth

**Unlock Amazon devices from one app: Echo speakers and displays, Kindle
e-readers, and Fire tablets and Fire TV.**

Echoes use their public amonet/firebreak routes over micro-USB. Kindles use the
software jailbreaks - SpiderCat, Véra, WinterBreak2, Nosebleed, Sanctuary,
WinterBreak, SpringBreak and AdBreak - routed by firmware, with no bootloader
work. Fire tablets and Fire TV get the no-root plan: Google Play with
certification, a real install/update test, debloat and OTA blocking over adb.
Some Fire routes need a case opening or a pin short; the app says so in their
steps.

```
  +--------------------------------------------------------------+
  |  REBIRTH                                                     |
  |  Echo Show 5 (1st gen)  -  checkers  -  amonet-checkers      |
  |  Echo Show 8 (1st gen)  -  crown     -  amonet-crown         |
  |  Echo Show 5 (2nd gen)  -  cronos    -  amonet-cronos        |
  |  Echo Dot  (2nd gen)    -  biscuit   -  firebreak            |
  |  Echo      (2nd gen)    -  radar     -  firebreak            |
  |  Echo Dot  (3rd gen)    -  donut     -  firebreak            |
  |  Kindle e-readers       -  kindle    -  Jailbreak (routed)    |
  |  Fire HD 10 (11th gen)  -  trona     -  amonet-trona         |
  |  Fire HD 8 (10th gen)   -  onyx      -  amonet-onyx          |
  |  Fire HD 8 (12th gen)   -  raspite   -  amonet-raspite       |
  |  Fire 7 (5/7/9 gen)     -  ford/austin/mustang - Linux guide  |
  |  Fire tablets           -  firetablet -  ADB tune-up          |
  |  Fire TV Stick 4K gen2  -  karat     -  amonet-karat         |
  |  Fire TV Stick Lite/3   -  sheldon   -  GhostLock + Linux    |
  |  Fire TV Stick 4K gen1  -  mantis    -  GhostLock + Linux    |
  |  Fire TV Stick gen 2    -  tank      -  Linux amonet         |
  |  Fire TV / Stick        -  firetv     -  ADB debloat          |
  +--------------------------------------------------------------+
```

Rebirth detects which supported Amazon device is connected, checks the firmware
that decides whether the unlock is still possible, lets you choose what to
install, and then walks the
whole chain one step at a time: what it is doing, why, what to do with your hands,
the exact command, what success looks like, and what the risk is. If a run stops,
`rebirth recover` reads USB, adb, fastboot and the last saved journal step and
prints the next action without changing the device.

Rebirth also starts from the mode the device is already in. When an Amazon
device answers in TWRP, ADB sideload, stock recovery, stock fastboot or amonet's
hacked fastboot, the app and the CLI label that mode and mark the steps the mode
proves are already done. A Dot in TWRP goes straight to the postmarketOS or
Magisk step you pick, and a Show in stock fastboot skips only the button
gestures. A normal Fire OS boot still starts at step 1. The mode rules cover
every catalogue device and every target, not only the Echo Dot 2.

It is a front end for other people's exploits. It contains no exploit code of its
own and repackages nothing. The exploits, jailbreaks and recovery tools are the
work of their own authors; this app only puts them in one place and runs them.
See [Credits](#credits). Before you start, read
[Who made this, and what you accept by using it](#who-made-this-and-what-you-accept-by-using-it):
**the author of this app wrote none of the exploits, and accepts no liability for
any damage that this app, or the tools it runs, may cause.**

---

## What it supports

| Device | Codename | Model | Way in | Unlock | Status |
|---|---|---|---|---|---|
| Echo Show 5 (1st Generation), 2019 | `checkers` | H23K37 | micro-USB, back port | amonet-checkers v2.0.x via `fastbrick`; LineageOS 18.1 or Fire OS with Magisk root | Supported, Windows-native |
| Echo Show 8 (1st Generation), 2019 | `crown` | C7H6N3 | micro-USB, back port | amonet-crown v2.0.2 via `fastbrick`; LineageOS 18.1 or Fire OS with Magisk root | Supported, Windows-native; downloads automatic |
| Echo Show 5 (2nd Generation), 2021 | `cronos` | C76N8S | micro-USB, back port | amonet-cronos v2.0.2 via `fastbrick`; LineageOS 18.1 or Fire OS with Magisk root | Supported, Windows-native; downloads automatic |
| Echo Dot (2nd Generation), 2016 | `biscuit` | RS03QR | micro-USB, back port | amonet via `firebreak`; Magisk root option | Supported, Windows-tested upstream |
| Echo (2nd Generation), 2017 | `radar` | XC56PY | micro-USB, back port | amonet-radar v1.0.1 via `firebreak`; Magisk root option | Supported |
| Echo Dot (3rd Generation), 2018 | `donut` | D9N29T | micro-USB, back port | kamakiri-donut via `firebreak`; Magisk root option | Supported |
| Kindle e-readers | `kindle` | many | USB drive | One of eight software jailbreaks, routed by firmware | Supported, 5.6.1.1 to 5.20.3 with per-method gaps |
| Fire tablets, Fire OS 6/7/8 | `firetablet` | other Fire 7 / HD 8 / HD 10 | USB adb | Google Play + certification + debloat, no root | Supported, reversible; Fire OS 6 is a legacy Play path |
| Fire HD 8 / HD 8 Plus (10th gen), 2020 | `onyx` | KFONWI | USB-C, adb | mali_jit_jm (CVE-2023-6241) temp root + amonet-onyx `unlock.bat`; TWRP; Magisk root; LineageOS 24.0 | Windows unlock and LineageOS target; not yet verified on hardware |
| Fire HD 8 / HD 8 Plus (12th gen), 2022/2024 | `raspite` | KFRAWI / KFRAPWI / KFRASWI | USB-C, adb | GhostLock + amonet-raspite `unlock.bat`; TWRP; Magisk root | New in this build; Windows flow, not yet verified on hardware; 8.3.3.8 RS8338/3358 and newer are patched |
| Fire HD 10 / HD 10 Plus (11th gen), 2021 | `trona` | KFTRWI / KFTRPWI | USB-C, adb | GhostLock + amonet-trona `unlock.bat`; rooted LineageOS 24.0 optional | Supported; Windows unlock and LineageOS 24.0 + MindTheGapps verified on hardware; Magisk root included |
| Fire 7 (5th / 7th / 9th gen), 2015-2019 | `ford`, `austin`, `mustang` | KFFOWI / KFAUWI / KFMUWI | USB, adb | amonet BootROM unlock in WSL or Linux, TWRP, LineageOS 14.1/16.0/18.1 | Guided; WSL 2 + usbipd-win automatic, some builds need case opening and pin short |
| Fire TV Stick 4K / 4K Max / 4K Plus (2nd gen), 2023 | `karat` | AFTKRT / AFTKM / AFTMA08C15 | USB, adb | GhostLock + amonet-karat `unlock.bat`; TWRP; Magisk root | Supported; Windows; 8.1.8.6 and newer are patched |
| Fire TV Stick Lite / 3rd gen, 2020 | `sheldon` | AFTSS / AFTSSS | USB, adb | GhostLock prep and kamakiri BootROM unlock in WSL, TWRP, LineageOS 20 | Guided; BootROM runs in WSL 2 with usbipd-win, or from FireISO |
| Fire TV Stick 4K (1st gen), 2018 | `mantis` | AFTMM | USB, adb | GhostLock downgrade and kamakiri BootROM unlock in WSL, TWRP, LineageOS 14.1 | Guided; BootROM runs in WSL 2, or from FireISO; needs case opening |
| Fire TV Stick (2nd gen), 2016 | `tank` | AFTT | USB, adb | amonet-tank BootROM unlock in WSL or Linux, TWRP, LineageOS 14.1 | Guided; BootROM runs in WSL 2, or from FireISO; needs case opening |
| Fire TV Stick / Fire TV | `firetv` | other models | adb over Wi-Fi | Debloat + OTA blocking, no root | Supported, reversible |

On the Dot 2, Fire OS is not the only target: postmarketOS and EchoMuse/emOS are
installed from the same wizard, and both can be undone. The 11th-gen HD 10, the
10th/12th-gen HD 8 and the 2nd-gen 4K Sticks have Windows unlock plans with
TWRP and Magisk root. The Fire 7 models and the older Fire TV Sticks have guided
plans: Rebirth checks the device, runs the Windows GhostLock steps where they
exist, then runs the BootROM scripts in WSL 2 and usbipd-win on Windows (or
falls back to a FireISO Linux live USB), followed by LineageOS.

### What this is not

* **Not the original Echo Show (2017, MW46WB, `knight`).** That device has no
  known unlock. If you have the 7-inch first-generation Show, this tool cannot
  help. The Echo *Show 5* is a different machine.
* **Not a Kindle bootloader unlock.** Kindles use one of eight software
  jailbreaks (SpiderCat, Véra, WinterBreak2, Nosebleed, Sanctuary, WinterBreak,
  SpringBreak, AdBreak); the bootloader stays locked. That is the only public
  route, and which method fits is decided by the exact firmware version. Older
  Kindles (4th gen, Touch/K5, early Paperwhite, Voyage, early Oasis) need the
  legacy packages on kindlemodding.org and are not automated here. 2026 models
  (Kindle 2026, Paperwhite 2026, Scribe 3, Scribe Colorsoft) enforce dm-verity,
  so a jailbreak cannot persist on them.
* **Not every Fire tablet or Fire TV unlock is automated on Windows.** These
  have Windows plans: Fire HD 10 11th gen (`trona`), Fire HD 8 10th/12th gen
  (`onyx`, `raspite`) and the Fire TV Stick 4K 2nd gen family (`karat`,
  `mantra`, `mantra_plus`). These need a Linux live USB for the BootROM stage and
  are guided plans: `sheldon` (Stick Lite / 3rd gen), `mantis` (4K 1st gen),
  `tank` (Stick 2nd gen), and the micro-USB Fire 7 models (`ford`, `austin`,
  `mustang`). The remaining Fire tablets and Fire TV models get the no-root
  plan.
* **Brick risk.** The Show 5 and Echo unlocks rewrite the boot chain. If one
  is interrupted, the device can brick. Read the warnings.
* **Not affiliated with Amazon.** Unlocking voids warranties and removes Amazon
  services from the device if you install LineageOS.

---

## Who made this, and what you accept by using it

**Rebirth mostly puts other people's open-source work in one place.** The
unlocks, jailbreaks, exploits, recovery images and debloat lists are not mine. I
did not write them and I did not reverse engineer anything. I wrote the parts
that find the device, explain each step and run the tools that other people
published. Every upstream author is named under [Credits](#credits), and each
project keeps its own copyright and its own licence.

If an exploit itself does not work, or its author stops supporting it, that is
not something I can fix. Ask on the upstream thread. I am only the person who
joined these projects into one app.

### No warranty

Rebirth comes with **no warranty at all**. It is provided "as is". I do not
promise that it works for your device and firmware, that its instructions are
correct or current, that it will not damage your device, or that you will get
the result you want. Firmware changes, and a step can stop working without
warning.

### You use it at your own risk. I accept no liability.

**To the fullest extent that the law allows, I accept no liability for any loss
or damage that comes from using Rebirth, or from the tools that it runs.** That
includes, without limit:

* a device that stops working, is bricked, or cannot be recovered;
* lost or corrupted data, including backups that Rebirth makes;
* a voided warranty, a banned or limited Amazon account, or a lost service;
* lost time, lost income, or the cost of a replacement device;
* damage caused by an exploit, a script, a firmware file, a download, or a
  third-party tool that Rebirth fetches or that you supply.

This applies whether the claim is based on contract, tort (including
negligence), strict liability or any other legal theory, and it applies to
direct, indirect, incidental, special and consequential damage.

**Damage to the device is a real possible result.** Unlocking rewrites the boot
chain. If a write is interrupted, the device can stop booting, and some routes
need Linux to recover. Read [Safety](#safety) and
[What does not work yet](#what-does-not-work-yet--known-gaps) first. If you
cannot accept the risk of losing the device, do not run Rebirth on it.

### What this section does not change

* It does not remove a right that your local law does not let anyone exclude,
  for example some consumer rights.
* It does not change the licence of any upstream project. Those licences apply
  to those projects, and some of them have their own warranty and liability
  terms.
* It is not legal advice. If you plan to unlock devices for other people, to
  sell unlocked devices, or to run this as a service, get your own advice.

By downloading, building or running Rebirth, you agree to the terms above.

---

## Install

Rebirth runs from source on Windows, Linux and macOS. Windows is the platform
it is tested on most; see [Known gaps](#what-does-not-work-yet--known-gaps).

**From source.** Needs Python 3.8 or newer with tkinter (the python.org Windows
installer includes it):

```bat
cd Rebirth
py -3 -m pip install -e .
py -3 -m rebirth          :: terminal menu
py -3 -m rebirth gui      :: desktop app
```

On Linux and macOS use `python3` in place of `py -3`. If you do not want to
install the package, that is fine too: `py -3 -m rebirth` runs from the
checkout with no install step, because there are no third-party runtime
dependencies.

**Packaged.** `Rebirth.exe` and `RebirthCLI.exe` are attached to the Releases
page, or run `build-exe.cmd` to produce them in `dist\`. They need no Python.
adb, fastboot and the USB driver are still separate; `rebirth doctor` names
what is missing.

**macOS build.** `Rebirth-macOS.zip` and `RebirthCLI-macOS.zip` are attached to
the Releases page (universal2: Intel and Apple Silicon), and the macOS job in
`.github/workflows/build.yml` rebuilds them. Run `./build-macos.sh` on a Mac to
build locally. See [docs/MACOS.md](docs/MACOS.md) for setup and the remaining
macOS gaps. The desktop app, CLI, Terminal.app launch, `caffeinate` and USB
detection were tested on an Apple Silicon Mac with macOS 27. An Echo Dot 2 was
seen on USB in fastboot mode and matched to the catalogue; no flash step was
run on it. Fire and Kindle hardware is still untested on macOS. The build is
ad-hoc signed only.

**First run.** Connect the device, then start with `rebirth doctor`, follow
with `rebirth detect`, and run the target with `rebirth unlock <device>`. The
desktop app does the same in four screens.

---

## Requirements and dependencies

Rebirth itself has no third-party Python packages; `requirements.txt` says the
same. Everything below is a Python build tool or an external program.

| Need | Version | Why | How to get it |
|---|---|---|---|
| Python | 3.8+ with tkinter | Runs Rebirth and the desktop app | python.org (the Windows installer includes tkinter) |
| adb, fastboot | current Android platform-tools | Every device path talks over USB or Wi-Fi adb | `winget install Google.PlatformTools`, `brew install --cask android-platform-tools`, or `rebirth doctor drivers --install` |
| Windows USB driver | Amazon/Google adb driver | Windows needs a driver bound to adb and fastboot interfaces | `rebirth doctor drivers --install` (asks for Administrator) |
| uv | current | Echo routes that run `firebreak` (Echo Dot 2, Echo 2, Echo Dot 3 and legacy Echo models) | `winget install astral-sh.uv`; Rebirth offers this when it is missing |
| WSL 2 + Ubuntu | current | Runs the Linux BootROM scripts from Windows for the Fire 7, older Fire TV Sticks and legacy tablets | `wsl --install -d Ubuntu` in an Administrator terminal; restart if Windows asks |
| usbipd-win | 4 or newer | Shares the USB device with WSL during the BootROM stage | `winget install usbipd-win` (Rebirth binds the device once as Administrator) |
| PyInstaller | 6.22.3, pinned | Builds the Windows `.exe` files and the macOS app | `build-exe.cmd` or `build-macos.sh` creates `.venv` and installs the pinned version |

Windows is the tested platform. Linux and macOS usually need no driver
package, and the code covers them, but they get less testing than Windows.

---

## Standalone Windows build (no Python)

The release folder contains two self-contained executables:

| File | What it is |
|---|---|
| `Rebirth.exe` | The desktop wizard. Double-click it; no console window, no Python install. |
| `RebirthCLI.exe` | The terminal version, with the same commands as `py -3 -m rebirth`. |

`adb`, `fastboot` and the Echo's USB driver are still separate tools. The ready
check detects them and installs what is missing (`rebirth doctor drivers
--install`, or the button in the app); only Python and tkinter are bundled inside
the executables.

### macOS build

Download `Rebirth-macOS.zip` (the desktop app) or `RebirthCLI-macOS.zip` (the
terminal version) from the Releases page, or run `./build-macos.sh` on a Mac.
Both files are universal2 builds for Intel and Apple Silicon Macs. The app has
an ad-hoc signature only. On first open, right-click the app and choose
**Open**, or clear the quarantine flag:
`xattr -dr com.apple.quarantine ~/Applications/Rebirth.app`. Interactive scripts
open in Terminal.app and `caffeinate` keeps the Mac awake during flash steps.
The desktop wizard, CLI, Terminal.app launch, `caffeinate`, USB detection,
larger macOS text and buttons, and Echo Dot 2 USB recognition were tested on an
Apple Silicon Mac with macOS 27. Real Echo flashing, Fire and Kindle hardware
have not been tested on macOS yet.
Missing adb, fastboot or uv gets an **Install** button on the ready check that
uses Homebrew when it is installed, and the Echo plans offer Homebrew for uv.
Data lives in
`~/Library/Application Support/Rebirth`. See [docs/MACOS.md](docs/MACOS.md).

---

## Downloads and checks

Every file a run needs is fetched into the workspace and checked before it is
used. You do not open a forum, pick a mirror or move a file. Rebirth downloads
XDA attachments itself (with pinned Internet Archive copies when XDA blocks a
script), selects the right stock OTA or ROM release, and checks every download.
Stock OTAs come from FTVDB's public JSON database and are verified against its
MD5. A local copy is still accepted when its name, hash and layout are right.

| File | Where Rebirth gets it | Check |
|---|---|---|
| `amonet-checkers` ZIP | XDA attachment, else the Internet Archive copy | SHA-256 pinned to the published value |
| `amonet-crown`, `amonet-cronos` ZIP | XDA attachment, else the pinned Internet Archive copy | SHA-256 pinned; file name must name the board, and fastbrick must be inside |
| `amonet-trona` ZIP | XDA attachment, else the Internet Archive copy | SHA-256 pinned to the archived attachment; `unlock.bat` must be inside |
| GhostLock `ghostlock-trona` ZIP | XDA attachment, else the Internet Archive copy | SHA-256 pinned to the archived attachment; `root.bat`/`root.sh` must be inside |
| `boot-root.zip` | same | SHA-256 pinned |
| LineageOS 18.1 for checkers | `amazon-oss/releases`, newest `checkers` build | GitHub release asset |
| MindTheGapps 11 ARM | `MindTheGapps/11.0.0-arm` releases | GitHub release asset |
| postmarketOS zips + `SHA256SUMS` | `liamtw22/pmaports-biscuit` releases | checked against `SHA256SUMS` |
| Fire OS OTA | FTVDB public JSON database: newest live record for the device, saved as `.zip` for TWRP or `.bin` for biscuit | MD5 from FTVDB and the ZIP signature |
| Legacy guide ROMs (sheldon, mantis, tank, ariel, aston, memphis, thebes, giza, douglas, mustang) | `amazon-oss/releases` or `sonseh/fire7-mustang-lineage`, newest matching asset; sheldon also fetches `sheldon-tz-*.zip` first | GitHub release asset and ZIP signature |
| Guide ROMs for ford, austin, suez, thor, apollo | Project Google Drive downloads pinned in `rebirth/methods/fire_guide.py` | ZIP signature; the saved name matches the model |
| Kindle Shadow | `KindleModding/Shadow` latest `shadow.zip` | ZIP signature; unpacked and launched from the workspace |
| Véra books | `kindlemodding.org/vera/books/fontcal.azw3` and the model/firmware book | Selected with the model code and firmware; copied to `documents/` |
| WinterBreak release | `KindleModding/WinterBreak` releases | GitHub release asset, then checked for the app inside |
| WinterBreak2, Nosebleed, SpringBreak, AdBreak releases | GitHub releases / kindlemodding.org | fetched by the branch that needs them; SpringBreak and AdBreak stay in the workspace |
| GhostLock `ghostlock-karat` ZIP | XDA attachment, else the pinned Internet Archive copy | SHA-256 pinned; file name must say ghostlock and karat, and `bin/preload` must be inside |
| amonet-karat ZIP | XDA attachment, else the pinned Internet Archive copy | SHA-256 pinned; file name must say amonet and karat, and `unlock.bat` must be inside |
| Fire HD 8 family and guided-Stick unlock/GhostLock ZIPs | XDA attachment, else the pinned Internet Archive copy where available | SHA-256 pinned and contents checked |
| Magisk | `topjohnwu/Magisk` releases | GitHub release asset; SHA-256 pinned to v31.1; pushed to TWRP as `/tmp/magisk.zip` on the Echoes or `/sdcard/Download/magisk.zip` on karat, or used to patch boot.img on trona |
| SpiderCat book | `kindlemodding.org/spidercat/spidercat.azw3` | copied into the Kindle's `documents` folder |
| Fire-Tools bundle (Google APKs) | `mrhaydendp/Fire-Tools` releases | GitHub release asset; the Google APKs are installed from it, not repackaged |
| Fire OS 6 Google pair | Google Account Manager 7.1.2 and Services Framework 7.1.2 from APKMirror | SHA-256 pinned to the exact tested releases; local file or Fire Toolbox copy accepted if it matches |

XDA answers scripts with 403, so many XDA-only files normally come from the
Internet Archive snapshot. Their hashes are pinned in the code, which means a
substituted or truncated download is refused rather than flashed. If a download
ever fails, the error prints every URL it tried; check the connection and run
the step again. Rebirth resumes partial files.

Transfers resume. A dropped connection keeps the `.part` file and the next
attempt asks the server for the rest with a Range request, so a 1.8 GB LineageOS
download does not start over. Progress is printed in bytes (five-percent steps),
the free space is checked before a large file begins, and a download step shows
**Cancel download** instead of **Run step** -- cancelling keeps the partial file,
so running the step again resumes it later.

To rebuild both files from source, run `build-exe.cmd`. It creates a local
`.venv`, installs the pinned PyInstaller there, and writes the executables to
`dist\`.

---

## Quick start (Windows, from source)

When running from source you need Python 3.8+ (python.org builds include tkinter)
and Android platform-tools. `rebirth doctor` tells you what is missing.

**Double-click `Rebirth.cmd`.** It opens the desktop app, not a terminal. The
wizard is four screens:

1. **Pick the device.** Every supported model is shown; the one Windows can see
   is marked `On USB`.
2. **Choose the target.** Rooted Fire OS, LineageOS, TWRP-only or restore stock
   for the Show 5; Fire OS 6, Fire OS 5, factory-reset or stock for the Dot 2;
   unlock + TWRP + Magisk root for trona, onyx, raspite and karat (Fire OS),
   plus a LineageOS-root-only target for onyx and trona; Linux-guided
   unlock plans for sheldon, mantis, tank, ford, austin and mustang; and Google
   Play/certification/debloat/restore for Fire tablets and Fire TV.
3. **Ready check.** Tools, the Show's firmware build, the ZIPs you need, and
   whether Rebirth is elevated. Missing pieces get an install button or a file
   picker.
4. **Run.** Press **Start** once. Automatic mode runs every step that needs
   no action from you: downloads, checks, Magisk flashes, console scripts and
   confirmed writes all go by themselves. It stops with a banner and a taskbar
   flash only when the device needs you: put it in fastboot or TWRP, hold a
   button, accept a prompt, or answer a question in the console window.
   **Pause all** stops automatic mode; **Auto-advance** still moves past a
   finished step. A spinner and elapsed seconds show that a long step is still
   working, and completed steps are remembered.

Every screen has a **Home** button in the left sidebar. It goes back to the
first screen and keeps your completed steps and any queued devices. It does
nothing while a step is running; wait for the step to finish, then press it.

The desktop app keeps a **mode bar** above every page. Its top line shows the
current mode of the connected device and, for a device without a screen such as
an Echo Dot, the ring light that goes with that mode. The panel below lists the
buttons or ring gestures for every mode of the selected device (fastboot,
recovery, bootrom and normal boot). The USB scan pauses while a step is running,
then the mode line refreshes when the step finishes. adb and fastboot commands
are pinned to the selected serial, so another connected device cannot answer or
receive a ZIP by mistake.

The Ready check has a **Connected device** drop-down. It lists every matching
Amazon device attached over USB, with the transport, serial and current mode.
Wireless ADB endpoints and non-Amazon Android phones are not listed. If two
matching devices are connected, Start stays disabled until you pick the exact
one. Tab to the drop-down, use the arrow keys to choose, and press Enter to
confirm; its hover hint repeats this. Rebirth checks that same device again
before Start; if it is gone, the run stops instead of switching to another.
Commands are pinned to the selected USB serial with `-s`.

The step screen also has a **Skip step** button. It marks the current step as
done without running it, with no confirmation pop-up. It changes nothing on
the device, so use it only when the device is already past that step. Next to
the step number is a **Go to step** drop-down: pick any step to jump to it.
Jumping forward marks the steps in between as done without asking; jumping
back only moves the page and keeps the journal unchanged. If every step is
already marked done, the summary screen's **Go to steps** button reopens the
step screen, and **Start over** clears this target's progress and returns to
the ready check.

The desktop app also detects a Fire HD 10 (11th gen) that is already in
fastboot when you start the LineageOS or unlock target again. It marks the
adb-only steps as complete and starts at the next fastboot step, so you do not
repeat the unlock. See the Fire HD 10 section below.

The same thing in a terminal is `RebirthCLI.cmd` or `py -3 -m rebirth`.

Useful single commands:

```bat
py -3 -m rebirth detect
py -3 -m rebirth recover
py -3 -m rebirth doctor
py -3 -m rebirth doctor drivers
py -3 -m rebirth card checkers
py -3 -m rebirth guide checkers
py -3 -m rebirth unlock checkers
py -3 -m rebirth unlock biscuit
py -3 -m rebirth gui
```

`guide` is a dry run: it prints every step and command without touching the
device. `unlock` is the real thing and asks for confirmation first. When more
than one matching device is connected, `unlock` lists them and stops; pass
`--serial <serial>` (for example `--serial 192.168.1.20:5555`) to pick one.

### Queue several devices

A queue runs several model-and-target plans in one session. Rebirth prints the
whole list first, then pauses before every device so the cable can be moved:

```bat
py -3 -m rebirth queue firetablet:debloat firetablet:debloat
py -3 -m rebirth queue firetablet:debloat firetv:debloat biscuit:fireos6
py -3 -m rebirth queue
```

With no plans, `queue` asks for each model and target interactively. Each
`DEVICE:TARGET` item is one cable swap. A failed or skipped device does not stop
the rest of the queue; the final table shows PASS, FAIL, SKIPPED or NOT RUN for
every slot.

At each swap Rebirth reads the newly connected serial and uses the ordinary
serial-keyed journal, so two identical tablets cannot inherit each other's
completed steps. The same serial cannot be used for two queue slots. If a
device exposes no trusted USB serial (for example a Kindle or adb over Wi-Fi),
Rebirth asks before continuing and keeps that device's journal for the run only.

`-y` skips the per-step pauses and the initial confirmation, but **never** skips
the cable-swap pause: a human still has to move the cable. The queue pauses even
when the first device is already connected.

The desktop app has the same feature: choose **Queue several** on the first
screen, add model-and-target pairs, then use **Start queue**. The pass/fail
summary has the same buttons for diagnostics and the workspace folder.

### Echo Show 5 (1st gen)

1. **Do not update it.** Build `6575.1 / 8848` closes the fastboot door.
   Check *Settings > Device Options > About > Device Software Version* first.
   Rebirth reads it over adb when it can and refuses on 8848.
2. Keep it off Wi-Fi until the unlock is done.
3. `py -3 -m rebirth unlock checkers`
4. Choose a target:
   * **Rooted Fire OS** - keep Amazon's software, add root adb.
   * **LineageOS 18.1 + MindTheGapps + Magisk 31.1 root** - replace Fire OS
     with Android 11 and root it with Magisk from TWRP. Before the wipe,
     Rebirth makes a TWRP backup of the Fire OS boot and system partitions on
     the PC, verifies every file, and keeps the restore plan next to it
     (`rebirth restore-point`).
   * **Root LineageOS 18.1 only (Magisk 31.1)** - already on LineageOS 18.1?
     Boot TWRP and let Rebirth flash Magisk and install the app. Data is kept.
   * **TWRP only** - unlock and stop.
   * **Restore stock** - flash an Amazon OTA back.
5. Follow the three-key gesture when Rebirth asks:
   hold **MUTE + VOL- + VOL+**, plug power in, wait for `=> FASTBOOT mode...`,
   then connect micro-USB. `py -3 -m rebirth modes checkers` prints every mode
   and the keys for each one.
6. Type `YES` in the `fastbrick` window. Do not unplug anything for five minutes.

There is no developer mode on this device: Fire OS exposes no USB debugging and
no adb. Fastboot is the way in, and it is reached with the three keys above.
Everything the run needs is downloaded by Rebirth; nothing has to be saved from a
browser.

### Echo Show 8 (1st gen) and Echo Show 5 (2nd gen)

1. **Read the build before anything else.** Build `8848` is patched on both. On
   cronos, `8851` has that patch reverted, so update to it and unlock at once; on
   crown, `8851` was still patched when the thread was last updated. Rebirth
   refuses 8848 on both, and 8851 on crown.
2. `py -3 -m rebirth unlock crown` (or `cronos`).
3. Rebirth downloads `amonet-crown-v2.0.2.zip` or `amonet-cronos-v2.0.2.zip`
   itself, checks the SHA-256 and the board name, and runs the vendor's
   `fastbrick` unchanged. No browser step is needed.
4. Use the same three keys: hold **MUTE + VOL- + VOL+**, apply power, wait for
   `=> FASTBOOT mode...`, let go, then connect micro-USB.
5. Targets: LineageOS 18.1 + MindTheGapps, TWRP only, or restore stock. The
   LineageOS target has you take a TWRP backup before the wipe; unlike the Show 5
   (1st gen) it does not make that restore point for you.

### Fire HD 10 / HD 10 Plus (11th gen, 2021)

1. **Do not update it.** Build 4494 (Fire OS 7.3.3.1) patches GhostLock, the
   temporary root the unlock needs. Rebirth refuses that build. Read it as the
   Build number in Settings > Device Options > About Fire Tablet (for example
   PS7331.4463N); Rebirth also reads it over adb.
2. On the tablet: Settings > Device Options > About Fire Tablet, tap Serial
   Number 7 times. Then Settings > Device Options > Developer Options: turn on
   Developer options and USB debugging. Connect a USB-A to USB-C data cable,
   accept 'Allow USB debugging?' (tick Always allow), then take the tablet off
   Wi-Fi and charge it above 50%.
3. `py -3 -m rebirth unlock trona`. Add `--option lineageos` for the optional
   LineageOS 24.0 target, `--option root` to root an already installed
   LineageOS 24.0, or `--option unlock` for TWRP only. The plan checks USB
   debugging and the Fire OS build first.
4. Rebirth downloads `ghostlock-trona-v1.0.1.zip` and `amonet-trona-v1.2.0.zip`
   itself: the XDA attachment first, then the Internet Archive copy of that
   attachment with its SHA-256 pinned. A copy already in the workspace or
   Downloads is used first, and existing XDA attachment names
   (`ghostlock-trona-v1-0-1-zip.<number>`) are accepted too.
5. The plan extracts GhostLock and runs `root.bat` for the temporary root
   shell in its own console window. `root.bat` stops at the root prompt
   `trona:/ #`; Rebirth does not wait for that window to close, so leave it
   open at the prompt. The next step checks that root answers (`su -c id` or
   the port 9999 bind shell), then runs `unlock.bat`. Leave the tablet locked
   on the lock screen between the two; unlocking it or rebooting drops the
   root shell.
6. `unlock.bat` writes TWRP and the unlocked fastboot. Afterwards **VOLUME UP**
   is TWRP and **VOLUME DOWN** is hacked fastboot.
7. **LineageOS 24.0** (`--option lineageos`) flashes a patched copy of
   `recovery.img` from the same release, then sideloads the ROM and MindTheGapps
   17 arm64. The patch turns off recovery's broken ADB authorization and adds
   the ADB public key of the PC that flashes it. Each PC patches its own copy,
   so sideload works on any PC. On the tablet, choose **Apply update > Apply from
   ADB** before each sideload step; on trona, `adb reboot sideload` only restarts
   the main menu. At the MindTheGapps signature warning, press **Volume Down**
   once to select **Yes**, then press **Power** (Error 21 means **No** was
   selected). It is a beta: touch may not work on some panel revisions, and the
   tablet does not charge in recovery, so start above 50%.
8. **Root with Magisk 31.1:** power the tablet off, hold **VOLUME DOWN**, and
   connect USB to reach hacked fastboot. Rebirth extracts `boot.img` from the
   LineageOS ZIP, patches it with Magisk v31.1, writes `PREINITDEVICE` from the
   boot image fstab, and applies the trona `skip_initramfs` fix. It flashes the
   boot partition and reboots into LineageOS. Then enable **Developer options >
   USB debugging** in LineageOS and run the **Install the Magisk app** step. Do
   **not** press the Magisk app's **Install** button on this tablet: the app's
   patcher does not apply the trona fix and leaves LineageOS unable to start.
   If LineageOS does not start after rooting, enter fastboot again and either
   run the root step again in Rebirth or flash the stock `boot.img` from the
   LineageOS ZIP to undo root.
   **Already on LineageOS 24.0?** Pick **Root LineageOS 24.0 only (Magisk
   31.1)**. That target has only three steps: get the LineageOS ZIP (for
   `boot.img`) and Magisk, enter hacked fastboot, then run the root flash and
   install the Magisk app. It does not flash recovery, wipe data, or reinstall
   the ROM and GApps. Use the same LineageOS ZIP build that is installed.
9. **Restarting in fastboot:** if you start the desktop app again while the
   tablet shows the hacked fastboot screen, Rebirth sees it over fastboot and
   skips the adb steps that are already done. On the LineageOS target it starts
   at **flash-recovery**; on the unlock-only target it marks the unlock as done
   and stops at the TWRP check. If you need to move past a different step, use
   **Skip step** button or the **Go to step** drop-down in the desktop app (see
   [Quick start](#quick-start-windows-from-source)).    A missing Windows driver for the unlocked fastboot interface (`1949:05e0`
   on trona, `1949:0580` on onyx) is reported with the fix, not left as a
   timeout. `rebirth doctor drivers --install` or the **fire-drivers** step
   installs that WinUSB driver along with the other driver pieces.

The no-root targets (`google-play`, `debloat`, `restore`) are still there and
work before or after the unlock.

### Fire HD 8 (10th and 12th gen)

Both USB-C Fire HD 8 generations have a Windows unlock plan with TWRP and
Magisk root.

* **10th gen, 2020 (`onyx`, KFONWI):** `py -3 -m rebirth install onyx`
  offers **Unlock + LineageOS 24.0 + MindTheGapps 17 arm64 + Magisk 31.1 root**,
  **Root LineageOS 24.0 only (Magisk 31.1)** and **Unlock + TWRP + Magisk root
  (keep Fire OS)**. The root-only target is for a tablet that already runs
  LineageOS 24.0. It fetches the LineageOS ZIP and Magisk v31.1, flashes the
  patched boot image in hacked fastboot and installs the Magisk app without
  checking for Fire OS. The LineageOS target handles Fire OS 7 (up to 7.3.3.1,
  PS7331/4494). On PS7331/4460 it first downloads the official 4494 update
  from FTVDB, checks its MD5 and SHA-256, copies it to the tablet and installs
  it from the local System Updates screen with Wi-Fi off. It then downloads
  `mali_jit_jm.zip` and `amonet-onyx-v1.0.1.zip`, runs the unlock, downloads
  the newest onyx LineageOS 24.0 build,
  `recovery.img` and MindTheGapps, flashes LineageOS recovery, formats data
  and sideloads the ROM and GApps. It then roots LineageOS with Magisk v31.1 by
  patching `boot.img` from the ROM ZIP, flashing `boot` in fastboot and
  installing the Magisk app over adb. LineageOS 24.0 is unofficial. The unlock
  target is for Fire OS only: it keeps Fire OS and flashes Magisk v31.1 from
  TWRP. If you pick it while LineageOS is installed, Rebirth says so and points
  you to the root-only target.
* **12th gen, 2022-2024 (`raspite`, KFRAWI / KFRAPWI / KFRASWI):**
  `py -3 -m rebirth unlock raspite` downloads `ghostlock-raspite-v1.0.0.zip`
  and `amonet-raspite-v1.1.0.zip` itself. GhostLock gives the temporary root,
  `unlock.bat` installs TWRP, then Magisk is flashed. Fire OS 8.3.3.8 has two builds:
RS8338/3339 is rootable and RS8338/3358 patches GhostLock; anything newer is
refused by the firmware gate. LineageOS 24.0 is official for raspite (downloads
at download.lineageos.org/devices/raspite); flash the latest amonet-raspite in
TWRP first.
* **Both:** never write LK, preloader or TZ; there is no working BROM recovery
on these tablets. Restore stock Fire OS only through TWRP (Amazon `.bin`
renamed to `.zip`). The plan blocks OTA updates once root is verified.

These two Windows flows are new and have not yet been tried on hardware.

### Fire 7 and older Fire TV Sticks (BootROM in WSL or Linux)

These models have public unlocks whose BootROM stage runs amonet/kamakiri's
`bootrom-step.sh`. On Windows, Rebirth runs the scripts automatically in WSL 2
when WSL 2 and usbipd-win are installed. It copies the package into WSL, shares
the USB device with usbipd-win, runs `bootrom-step.sh` and `fastboot-step.sh`,
and detaches the device when TWRP starts. If WSL 2 or usbipd-win is missing, a
FireISO Linux live USB is the fallback. The hardware entry step (button hold or
pin short) is still yours to do.

* **Fire TV Stick Lite / 3rd gen (`sheldon`, AFTSS / AFTSSS):** Windows runs
GhostLock `root.bat` and `downgrade.bat` from `ghostlock-sheldon-v1.2.0.zip`
when Fire OS is 7.2.7.3 or newer. On Linux, run `sudo ./bootrom-step.sh` and
`./fastboot-step.sh` from kamakiri-sheldon. In TWRP install
`sheldon-tz-PS7669.zip` first, then LineageOS 20 (amazon-oss/releases).
GhostLock supports Fire OS 7.2.3.4 to 7.7.1.7.
* **Fire TV Stick 4K 1st gen (`mantis`, AFTMM):** GhostLock
`ghostlock-mantis-v1.0.0.zip` on Windows for the preloader downgrade, then
kamakiri-mantis on Linux (case open, CLK/DAT0 pin short). LineageOS 14.1 only.
Sticks with VM190 or higher in the serial have BootROM disabled.
* **Fire TV Stick 2nd gen (`tank`, AFTT):** amonet-tank with a CLK pin short,
run in WSL or from Linux. LineageOS 14.1; Netflix and Dolby do not work. Sticks
made December 2019 or later cannot be unlocked.
* **Fire 7 5th gen (`ford`, KFFOWI) and 7th gen (`austin`, KFAUWI):** Linux
only amonet-ford / amonet-austin. Old preloaders use the left volume button;
newer ones need a pin short. LineageOS 14.1 (or 12.1).
* **Fire 7 9th gen (`mustang`, KFMUWI):** amonet-mustang, run in WSL or from
Linux. Fire OS 6.3.1.2 (build 0002517050244) and older can use mtk-su first;
newer builds need a hardware pin short. LineageOS 14.1, 16.0 or 18.1 (18.1
microphone broken).
* All of these drop Widevine to L3 on the Sticks (SD Netflix/Prime) and have
1 GB RAM. Unbricking needs a manual Linux or WSL run.

### Fire TV Stick 4K (2nd gen family)

The 2023 Fire TV Stick 4K, 2023 4K Max and 2025 4K Plus share the karat
platform and one unlock. The 1st gen 4K Max (`kara`) does not; the 1st gen 4K
(`mantis`) and the 2nd gen Stick (`tank`) have their own Linux-guided entries.

1. **Do not update it.** Fire OS 8.1.8.6 (RS8186/3977) patches GhostLock, the
   temporary root the unlock needs. Supported builds are 8.1.6.9, 8.1.7.4,
   8.1.8.0 and 8.1.8.5. Keep the Stick off Wi-Fi until the unlock is done.
2. Turn on Settings > My Fire TV > Developer Options > ADB debugging, connect a
   micro-USB data cable, and accept the prompt with the remote.
3. `py -3 -m rebirth unlock karat`.
4. Rebirth downloads `ghostlock-karat-v1.0.4.zip` and `amonet-karat-v1.4.0.zip`
   from XDA (or the pinned Internet Archive copy) and checks their SHA-256,
   names and contents.
5. The plan runs GhostLock (temporary root) in its own console window. It
   stops at the root prompt `root@karat:/ #`; Rebirth does not wait for that
   window to close, so leave it open there. The next step verifies `su -c id`,
   then runs `unlock.bat` (which reboots into TWRP), pulls `boot`, `system` and `vendor`
   to the PC as a restore point, flashes Magisk from TWRP, reboots, and
   verifies the persistent root.
6. If Magisk leaves the Stick in a boot loop, boot TWRP and run
   `rebirth restore-point --restore`; it writes the images back from Windows.

Do not reboot between GhostLock and `unlock.bat`: the temporary shell does not
survive it. If the unlock fails mid-write, unbricking needs a manual Linux or
WSL run (amonet's `bootrom-step.sh`); Rebirth has no automatic unbrick target.

### Device wiki, search and live plug-in detection

The first screen is a searchable list of supported devices:

* **Search box**: type a device name, model number (for example `KFONWI`), codename, year, SoC or feature. Each row shows a badge: METHOD AVAILABLE, GUIDED (LINUX/MANUAL), LEGACY / LIMITED or NO PUBLIC METHOD. The panel above the list shows the selected model's image, display/RAM specs, method, available options, firmware notes and a source link. Nothing needs to be plugged in to search.
* **Keyboard and hover hints**: Tab moves from the search box to Clear, then through the device rows and footer buttons. Up and Down move through the visible rows and update the detail panel, Home and End jump to the first or last match, and Enter or Space selects the focused row. Up from the first row returns to the search box. Every row has a hover hint, and the focused row gets a thicker orange outline in every theme. The Queue **Add a device** dialog also starts with focus on the device list: use Up and Down to pick a model, Tab to the target list, and Enter to add it.
* **Autodetect panel**: while the app is open it rescans USB every few seconds. When a device is found it appears at the top with its image, name, model/year/codename, serial/build, specs, **boot mode** (Fire OS normal, Recovery/TWRP, ADB unauthorized/offline, Fastboot, MediaTek BootROM, preloader or MTP storage) and the options available for it. Each option has a **Use** button that jumps straight to the ready check, so no scrolling through the device list is needed. Unknown USB devices and MTP Kindles also show their mode and what to do next, and an unnamed BootROM, preloader or fastboot device points to the full device list so you can pick any model.
* **Boot-mode shortcut**: if a Fire tablet or Stick is already in fastboot after its unlock, the step runner marks the adb-only steps done and continues at TWRP instead of replaying them. The detected mode is also printed in `rebirth detect`.
* **Find my Dot on Wi-Fi**: searches the local network for a postmarketOS Echo Dot's settings page on port 8080 and shows its IP address and URL with an Open button. The page is plain HTTP, not HTTPS.
* **CLI**: `rebirth search kfonwi` prints the wiki cards for matching devices.

### Models added in the late-2026 research pass

**Windows unlock plans (temporary root + amonet `unlock.bat` + TWRP + Magisk 31.1 + OTA block):**

| Codename | Device | Model | Route |
|---|---|---|---|
| `quartz` | Fire 7 (12th gen, 2022) | KFQUWI | GhostLock + amonet-quartz v1.0.0 |
| `maverick` | Fire HD 10 (9th gen, 2019) | KFMAWI | SnuSnuRoot / CVE-2024-31317 temp root + amonet-maverick v1.1.0 |
| `sunstone` | Fire Max 11 (2023, 13th gen) | KFSNWI | GhostLock + amonet-sunstone v1.1.0 |
| `tungsten` | Fire HD 10 (13th gen, 2023) | KFTUWI | GhostLock + amonet-tungsten v1.1.0 (some units have the secure-boot eFuse set and cannot unlock) |
| `kara` | Fire TV Stick 4K Max (1st gen, 2021) | AFTKA / K2R2TE | GhostLock + amonet-kara v1.1.0 (unbrick needs Linux) |

Fire OS 8.3.3.8 split rule applies to quartz, sunstone and tungsten: RS8338/3339 is rootable, RS8338/3358 and newer are refused. Older Fire tablets with amonet BootROM plans (WSL or Linux): `ariel` (Fire HD 6 2014), `aston` (Fire HD 7 2014), `memphis` (Fire HD 8 2015), `thebes` (Fire HD 10 2015), `giza` (Fire HD 8 2016), `douglas` (Fire HD 8 2017), `suez` (Fire HD 10 2017, custom step-1.sh flow), `karnak` (Fire HD 8 2018).

**Echo and Fire TV routes (guided plans with model/firmware checks):** `rook` Echo Spot 1st gen (Windows firebreak `unlock fireos5`), `athena` Echo Show 8 2nd gen (saiyaku serial pads), `cupcake` Echo Input (kamakiri), `brownie` Echo Dot 4, `cannoli` Echo Dot 5, `laser` Echo 4 (community soldered-pad/firebreak fork routes), `bueller` Fire TV 1st gen (cuber, old firmware), `sloane` Fire TV 2nd gen (amonet), `needle` Fire TV 3rd gen and `stark` Fire TV Cube 1st gen (firefu up to 6.2.5.8), `raven` Fire TV Cube 2nd gen (amonet up to PS7292, GhostLock temp root on newer), `gazelle` Fire TV Cube 3rd gen (gazelle_unlock up to PS7717), `thor`/`apollo` Fire HDX 7 / 8.9 2013 (legacy aboot unlock on old firmware).

**Kindle:** added the **Shadow** jailbreak option (5.19.4 to 5.19.6 on MTP Kindles). Rebirth downloads the Shadow release, unpacks it and launches the Shadow tool for this PC. Legacy Kindle methods (KindleBreak, WatchThis, LanguageBreak, 5.6.5/factory image, KUAL/MRPI) stay manual-only and are documented. 2026 Kindles (KT7, PW7, CS2), Scribe 3 and Scribe Colorsoft enforce dm-verity and remain unsupported.

**No public method or legacy-only (visible in the wiki with a clear badge):** Fire HDX 8.9 4th gen `saturn` (root only on old firmware), Fire TV Stick 1st gen `montoya`, Fire HD 7 2013 `soho`, Fire TV Stick 4K Select `callie` and Stick HD 2 `calypso` (Vega OS), Echo Dot 3 refresh `crumpet`, Echo Dot 4/5 with Clock `ganache`/`cheesecake`, Echo Pop `churro`, Echo Flex `croissant`, Echo Studio `octave`, Echo Show 5 3rd gen `hypnos`, Show 8 3rd gen `rhodes` and 4th gen `madeleine`, Show 10 3rd gen `theia`, Show 15 `hoya`, Show 1st/2nd gen `knight`/`bishop`, Echo Spot 2nd gen `baklava`, Echo Plus 1st/2nd gen `sonar`/`lidar`, Echo Dot Max `macaroon`.

### Kindle e-readers

Kindle firmware decides the method, not the model name, so start with the real
version: Settings > Device Options > Device Info, or `system/version.txt` on the
mounted drive (`Kindle 5.18.2 (443455 025)`).

1. Plug the Kindle into the PC with a data cable and unlock it so the drive
   mounts.
2. `py -3 -m rebirth unlock kindle`. With the drive mounted, this reads the
   version and routes to the method the wizard would pick: SpiderCat, Véra,
   WinterBreak2, Nosebleed, Sanctuary, WinterBreak, SpringBreak or AdBreak.
3. Follow the plan. Rebirth downloads and unpacks the release where there is
   one, copies it to the right folder (for Véra it asks for the model code and
   copies both books), and for Shadow it downloads the release and launches the
   tool for this PC. Then it walks the browser, Store, book or Settings step
   that runs the exploit. None of it touches the bootloader.

If the drive cannot mount, the first step explains how to read the version; run
the command again once it mounts. To override the route, pick a method:

```
py -3 -m rebirth unlock kindle --option spidercat
py -3 -m rebirth unlock kindle --option winterbreak2
py -3 -m rebirth unlock kindle --option adbreak
```

An explicit `--option` is refused when the mounted firmware is outside that
method's range, and the error names the method that does cover it.

### Echo Dot (2nd gen)

1. Keep it off Wi-Fi until the unlock is done.
2. `py -3 -m rebirth unlock biscuit`
3. If `uv` is missing, Rebirth offers to install it (`winget install astral-sh.uv`).
4. Plug in micro-USB and the power adapter.
5. Pick a target: rooted Fire OS 6 (default), rooted Fire OS 5.5.5.4 + TWRP,
   factory-reset, postmarketOS, EchoMuse/emOS, Fire OS back over postmarketOS, or
   return to stock.

`firebreak` does the device work itself and keeps a resume journal, so re-running
the same command continues a stopped run.

If firebreak stops with `did not mount slot a's system`, the default target
cannot read the installed Fire OS. Running it again stops at the same point.
Rebirth shows the recovery steps and offers **Fire OS 6 + TWRP, erased**
(`--option factory-reset`): the desktop app adds a **Use Fire OS 6 + TWRP,
erased** button, and the CLI asks whether to switch. That target erases the
Echo and installs Fire OS 6 and TWRP without reading the broken slot. The
same offer works for Echo 2 (`radar`) and Echo Dot 3 (`donut`).

### Running something other than Fire OS on the Dot

Two real replacements are supported, and neither sends you off to assemble a
build:

* **postmarketOS** (`--option postmarketos`) - Linux on the Dot: a voice
  satellite, a Music Assistant speaker, a Bluetooth speaker, the ring and the
  buttons, with a settings page at `http://<name>.local:8080`. The desktop app
  has a **Find my Dot on Wi-Fi** button on the device picker and on the finished
  screen: it scans the local network for port 8080, finds the Dot's settings
  page and shows its IP address and URL. Both postmarketOS plans also end with
  a network-check step after the reboot and phone setup: it waits for the Dot
  on port 8080, prints the IP address and the `http://<ip>:8080/` URL to open,
  and prints `http://192.168.4.1/` when the computer is on the Dot's own
  `biscuit-XXXX` hotspot. It needs an Echo
  unlocked with **amonet v2** and running Fire OS 6; the plan's first step runs
  firebreak's default `unlock` (amonet v2, TWRP, root adb) when the Dot is not
  unlocked yet. A Dot already in TWRP on amonet v2 skips the unlock step and
  installs straight from recovery. A Dot with no Fire OS setup (never
  provisioned) has nothing to copy for Fire OS 6, so Rebirth runs
  `unlock fireos6 --factory-reset` instead: it erases the empty Dot and
  installs Fire OS 6 8888 with TWRP 3.7.0. Then the plan shows how to enter
  TWRP: unplug, hold **VOLUME UP**, plug
  the micro-USB cable back in. Rebirth downloads
  the backup and install zips from the port's release, checks them against its
  `SHA256SUMS`, makes the backup, marks it copied, installs and verifies the
  installer's own report.
* **EchoMuse / emOS** (`--option echomuse`) - Amazon's software replaced, the
  stock boot image kept in the second slot. Installed from EchoMuse's browser
  wizard (Chrome or Edge, WebUSB), so it needs Home Assistant OS; Rebirth gets the
  Dot into TWRP, checks the unlock first, and tells you which button gets you back
  in.

Both require amonet v2's unlock and TWRP. The postmarketOS plan unlocks the Dot
for you if it is still locked; EchoMuse expects an unlocked Dot, so run `rebirth
unlock biscuit` first if you have not. `--option postmarketos-stock` puts the
stock layout back, then Fire OS 6 on both slots; it needs the `biscuit-backup`
folder from the original install, so keep that folder.

LINUX options are marked `[Linux]` in the target picker. Fire OS targets keep
their `[Fire OS]` label.

---

## Commands

| Command | What it does |
|---|---|
| `rebirth` | Interactive menu: detect, choose, run |
| `rebirth detect` | Show every supported Amazon USB device, its mode and the next command |
| `rebirth recover` | Read USB/adb/fastboot and the last journal step, then print recovery steps without changing anything |
| `rebirth list` | Supported devices and methods |
| `rebirth card <device>` | Full device dossier and firmware options |
| `rebirth guide <device>` | Print the complete plan, change nothing |
| `rebirth unlock <device>` | Run it |
| `rebirth queue` | Set up several devices in one run, with a cable-swap pause and one journal per device |
| `rebirth modes <device>` | Every boot mode, the keys for each, and the USB id |
| `rebirth doctor` | Host check: Python, adb, fastboot, uv, drivers, workspace |
| `rebirth doctor drivers` | Which Windows driver pieces are present |
| `rebirth doctor drivers --install` | Install the missing pieces (asks for Administrator) |
| `rebirth diagnostics` | One ZIP for support: logs, doctor output, USB inventory, journal |
| `rebirth restore-point` | List the restore points kept on this PC (Show 5 and Fire TV Stick 4K); `--verify` checks one and `--restore` writes it back |
| `rebirth gui` | Open the click-through desktop app |
| `rebirth sources` | Upstream projects, threads and credits |

Flags:

```
--option <id>       pick a firmware target non-interactively
-y, --yes           do not pause between steps (still confirms the risky ones)
--dry-run           print commands, execute nothing
--restart           ignore saved steps for this target on this run
--rom PATH          use this LineageOS ZIP instead of downloading it
--gapps PATH        use this MindTheGapps ZIP instead of downloading it
--pmos PATH         use this postmarketOS install ZIP (biscuit)
--pmos-backup PATH  use this amazon-biscuit-backup.zip (biscuit)
--pmos-stock PATH   use this amazon-biscuit-stock-restore.zip (biscuit)
--fireos PATH       use this Fire OS 6 update .bin (biscuit)
--no-color          plain output
--assets PATH       move the asset folder
```

Firmware option ids: `rooted-stock`, `lineageos`, `twrp-only`, `restore-stock`
(checkers); `lineageos`, `twrp-only`, `restore-stock` (crown and cronos);
`lineageos`, `root`, `unlock`, `google-play`, `debloat`, `restore` (trona); `unlock`
(karat);
`auto`, `spidercat`, `vera`, `winterbreak2`, `nosebleed`, `sanctuary`,
`winterbreak`, `springbreak`, `adbreak` (kindle);
`fireos6`, `fireos5`, `factory-reset`, `postmarketos`, `echomuse`,
`postmarketos-stock`, `stock` (biscuit); `google-play`, `debloat`, `restore`
(firetablet); `debloat`, `restore` (firetv).

---

## How it works

**Detection.** Three sources are merged: `adb devices`, `fastboot devices`, and
raw USB enumeration (`Get-PnpDevice` on Windows, sysfs on Linux,
`system_profiler` on macOS). The raw pass is the only thing that can see a
MediaTek bootrom (`0e8d:0003`) or preloader, which have no adb interface. The
connected-device lists keep only USB-attached Amazon devices. Wireless adb
entries and non-Amazon Android phones are ignored.

**Show 5.** `fastbrick.bat` drives amonet-checkers: bootrom payload, preloader
patch, LK patch, TWRP. Rebirth downloads the vendor ZIP itself, checks it against
the published SHA-256, verifies it extracts to `fastbrick`, puts the device in
fastboot, runs the vendor script unchanged, then flashes boot-root or LineageOS
through TWRP. `boot-root.zip`, LineageOS and MindTheGapps are downloaded and
checked the same way. On the LineageOS target it also makes a TWRP backup of
Fire OS `boot` and `system`, pulls it to the PC, verifies every file and writes
`manifest.json`/`RESTORE.md` before the wipe; `rebirth restore-point --restore`
pushes it back.

**Dot 2.** Rebirth runs `uvx --managed-python firebreak@latest unlock ...`,
explains the ring colours, and verifies `adb shell id -u` afterwards. firebreak
reads the Dot's bootloader and selects the route itself.

**Fire tablets and Fire TV.** Rebirth talks to the device over adb. On a tablet
it installs Google Play from the Fire-Tools APK set (Framework 9 on Fire OS 7,
10 on Fire OS 8). Fire OS 6 is Android 7.1, so it also gets the legacy Account
Manager 7.1.2 and Framework 7.1.2, downloaded from their pinned APKMirror
releases or reused from a local Fire Toolbox copy. It then registers the GSF ID
with Google, opens a real Play listing, and checks that an app can actually be
installed or updated; the certification status is reported even when it has not
cleared yet. After that it disables a conservative list of Amazon telemetry and
ad packages and blocks the OTA client. On Fire TV it connects over Wi-Fi and
does the same debloat/update blocking. The one Fire TV with a bootloader route,
the 2nd gen 4K family (`karat`), has its own entry and does not use this path. Every change is `pm disable-user` for
user 0, never an uninstall, and the Restore target re-enables them. The debloat
is transactional: before the first change it writes a snapshot of the enabled
packages, launcher and update packages to
`assets/firetablet/devices/<serial>/debloat-snapshot.json` (or `firetv`), applies
the changes in small batches, and presses HOME after each batch. A serial is used
when one is readable; otherwise the files stay in the model workspace. If the
launcher or home screen stops responding, it re-enables every package it changed
in that transaction and reopens the update step in the journal. This is not root and does not touch the
bootloader.

**Resume.** Completed steps are recorded per physical Echo, keyed by its
codename and USB serial, and per target in
`%LOCALAPPDATA%\Rebirth\state.json`. A second identical Echo therefore has a
separate journal and cannot inherit destructive steps. If no trusted serial is
readable (for example in the MediaTek bootrom), progress is kept for that run
only and is never written to a shared key. A stopped run picks up at the next
step. `--restart` ignores that target's saved steps for this run.

The journal keeps `state.json` and `state.json.bak` with a generation number. A
corrupt or unreadable copy is moved aside (`state.json.corrupt-*`) and the newest
readable copy is used; a save that cannot be written stops the run instead of
pretending a step was remembered. Progress saved by older Rebirth versions was
keyed by codename only: it is preserved under `legacy` in the journal but is not
used to skip steps, because it cannot say which Echo completed them.

**Logs.** Every run is written to
`%LOCALAPPDATA%\Rebirth\assets\logs\<codename>.log`.

**Asking for help.** `rebirth diagnostics` writes one ZIP (default: Downloads)
with those logs, the `doctor` output (including driver detail), the USB
inventory, the resume journal and version details. In the desktop app, click **Diagnostics
bundle** in the sidebar - or **Save diagnostics** on the finished screen. **Recovery
guide** in the sidebar opens the same read-only advice as `rebirth recover`. Read
the archive before posting it: it contains device serials and your user name.
Use `--out PATH` to choose where the ZIP goes.

For a desktop visual problem, say the operating system and version, theme,
window size, which screen and what you clicked, and attach a screenshot. Cover
device serials and your user name before posting a screenshot. The two visual
defects from the 22 December desktop check are fixed. The installed packaged
macOS app (v1.0.0) was rechecked on 24 December 2026 in dark and light themes:
the Connected device arrow box and the Current mode header with four devices
looked correct. Recheck the packaged app again after each rebuild.

---

## Safety

* Keep the Echo's own power adapter connected during any write.
* On Windows, Rebirth keeps the PC awake for console and flash steps and
  releases that request as soon as the command ends. It warns first if the PC
  is on battery: plug in the power adapter, because Windows can still hibernate
  at critical battery.
* Prefer a USB 3 port. firebreak's notes record Echo Dots dropping off USB 2
  ports during TWRP writes.
* Never unplug during `fastbrick` after its 10-second grace period.
* Do not let the Echo reach Amazon's servers before the unlock.
* USB access is root access. Keep `~/.android/adbkey` private.
* Rebirth refuses to start the Show 5 path on build 8848.
* The LineageOS plan makes a verified boot+system restore point on the PC before
  it wipes anything. Keep that folder: it is the fastest way back to Fire OS.

Read [docs/METHODS.md](docs/METHODS.md) for the technical chain and
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) when something stalls.

---

## Security and privacy

* Rebirth has no telemetry. It does not send device data, logs or usage back to
  the author.
* Rebirth does not bundle exploit code, firmware or account keys. It downloads
  upstream files at run time and checks their SHA-256, MD5 or content first.
* adb and fastboot commands are pinned to the detected serial where the plan
  knows it, so another connected device cannot answer or receive a ZIP by
  mistake.
* USB debugging and adb give full control of the device. Keep `~/.android/adbkey`
  private, and turn USB debugging off when you are done.
* Do not share a diagnostics bundle without reading it first. It contains
  device serials and your local user name.
* The repository publishes no real name, email address, local path or device
  serial. The public GitHub account name is part of the repository URL and the
  macOS bundle identifier. The only support link is the optional Buy Me a
  Coffee link near the end of this file.

---

## What does not work yet / known gaps

Rebirth states where it has and has not been tried. Read this before you trust
a plan with a device you care about.

* **No hardware in the test suite.** The automated tests use a fake adb and
  synthetic ZIPs. They check the plan, the gates and the parsers. They cannot
  prove that a given device and firmware accept the writes. The trona
  LineageOS 24.0 path has been run on a real Fire HD 10 (11th gen) and Windows
  PC: unlock, patched recovery, ROM and MindTheGapps sideload, first boot, and
  the Magisk 31.1 root step (LineageOS boots, `magiskd` runs and the pre-init
  device is on `/metadata`). Shell superuser approval inside the Magisk app was
  not exercised by Rebirth. Other device plans still need hardware tests.
* **The Fire TV Stick 4K restore point is new and untested on a Stick.** The
  `karat-backup` step pulls `boot`, `system` and `vendor` and writes them back
  with `dd`. The boot image route comes from the post-unlock thread, which
  documents it. The `system` and `vendor` pulls, and the restore itself, have
  not been run on hardware yet.
* **New Fire unlocks are not yet tried on hardware.** The `onyx` and `raspite`
  plans, the Windows GhostLock prep for `sheldon` and `mantis`, the new WSL
  BootROM runner and every Linux-guided plan are built from their XDA threads
  and have not been run on a real device here. Check the thread for your exact
  build first.
* **The WSL BootROM path needs setup and may not replace FireISO.** Windows needs
  WSL 2 (Ubuntu or Debian) and usbipd-win. Bind the USB device once as
  Administrator (`usbipd bind --busid <id>`), or run Rebirth as Administrator.
  The default WSL kernel does not have the FireISO patch. If the handshake fails
  or the device is not found, use a FireISO Linux live USB; the exact fallback
  steps are in the step note. Models without a standard `bootrom-step.sh`
  package (suez, athena, brownie, cannoli, laser, bueller, needle, stark, raven,
  gazelle, thor, apollo) still show their source-thread steps.
* **XDA attachments can block automatic downloads.** The crown, cronos, trona,
  karat and Fire HD 8 family assist ZIPs and GhostLock are XDA attachments.
  Rebirth tries XDA, then a pinned Internet Archive copy where one exists, and
  checks the contents. If both sources fail, check the connection and run the
  step again; a valid local copy is also accepted.
* **Two desktop visual defects were found and fixed; keep checking them.**
  A 22 December desktop check found two visual defects: after a device was
  selected from the Connected device drop-down in the macOS dark theme, the
  arrow box at the right edge turned white instead of staying dark; and with
  several devices connected, the Current mode header wrapped to three to five
  lines. Both are fixed. The drop-down maps every ttk state to the theme panel
  colour. The Current mode header stays on one line, ends with an ellipsis to
  fit the window, and shows the complete list on hover. The fixes were
  rechecked in the source app and with Tk widget and style-map tests in dark
  and light themes on Windows. The installed packaged macOS app (v1.0.0) was
  rechecked on 24 December 2026 on an Apple Silicon Mac with macOS 27 in dark
  and light themes, using synthetic USB devices from a fake adb, fastboot and
  system_profiler harness: after a selection the drop-down field and arrow box
  stayed dark in dark theme and light in light theme; with four devices the
  Current mode header stayed on one line with an ellipsis and its hover hint
  listed all four devices. Recheck the packaged Mac app again after each
  rebuild. Report any other visual defect with the operating system, version,
  theme, window size and a screenshot (cover serials and your user name). The
  Intel build slice, real Echo, Fire and Kindle hardware on macOS, and Linux
  desktops are still untested. See [docs/MACOS.md](docs/MACOS.md).
* **The desktop app is checked on Windows and one Mac.** The released macOS
  app and CLI, Terminal.app launch, `caffeinate` and USB detection were tested
  on one Apple Silicon Mac with macOS 27. The Intel build slice, real Echo, Fire
  and Kindle hardware on macOS, and Linux desktops are still untested. See
  [docs/MACOS.md](docs/MACOS.md).
* **No code signing.** The executables and macOS app have no publisher
  signature, so Windows SmartScreen, some antivirus products and macOS
  Gatekeeper warn on first run. The macOS app has an ad-hoc signature only.
  Build them yourself if that matters to you.
* **Unbricking is not automated.** A failed trona or karat write needs amonet's
  `bootrom-step.sh` and `fastboot-step.sh`. The WSL runner can run a standard
  BootROM package, but Rebirth has no automatic unbrick target for those models.
  A FireISO Linux live USB with the thread's files is still the documented path.
* **Kindle routes depend on the exact firmware.** The ranges have gaps. A
  Kindle outside a method's range is refused. Older Kindles (4th gen, Touch/K5,
  early Paperwhite, Voyage, early Oasis) need legacy packages that Rebirth does
  not automate. 2026 Kindles, Paperwhite 2026, Scribe 3 and Scribe Colorsoft
  enforce dm-verity, so no persistent jailbreak works on them.
* **The Fire TV no-root path needs adb over Wi-Fi.** Stock OTA downloads use
  FTVDB's public JSON database and are checked against its MD5; if FTVDB has no
  live record for a device, the error says so instead of sending you to a web
  page.
* **The Show 8 and Show 5 (2nd gen) LineageOS target does not make a restore
  point for you.** The Show 5 (1st gen) target does.
* **Build checks do not cover every screen.** `.github/workflows/build.yml`
  builds the Windows and macOS artifacts on pushes and pull requests. The
  macOS job checks both CPU architectures and runs `RebirthCLI --version`. The
  test suite stays local and is not uploaded to GitHub. On 24 December 2026
  the full local suite passed all 510 tests on Windows after the USB-only
  device filtering and picker updates. The desktop GUI and the device steps
  still need testing by hand.

---

## Contributing: help make this better

Issues are the most useful thing you can send. If a step fails, attach the ZIP
from `rebirth diagnostics` (read it first: it contains device serials and your
user name), and say the model, the Fire OS build, the exact step, and what the
screen showed. The recovery guide (`rebirth recover`) prints the next action
without touching the device, so include that output too.

Visual bug reports and Mac testers are very welcome. On a Mac, open the
Connected device drop-down in dark theme, select a device, move the pointer
away and check that the arrow box stays dark. Connect several USB Amazon
devices (or use a test harness) and check that the Current mode header stays
on one line and shows the full list on hover. Send the macOS version, theme,
window size and a screenshot, with device serials and your user name covered.

Pull requests are welcome for the gaps above, the two visual checks, new
firmware build tables, new `--option` routes, models Rebirth does not know yet,
and wording fixes in the step text. Please keep the house rules:

* no bundled exploit code and no repackaged Amazon firmware;
* every download checked by hash or by content before it is used;
* credit kept for every upstream author, under that project's licence.

If Rebirth saved you time, you can buy me a coffee:
<https://buymeacoffee.com/einnovoeg>.

---

## Documentation

| File | Contents |
|---|---|
| [docs/DEVICES.md](docs/DEVICES.md) | Device dossiers, build tables, option matrix |
| [docs/METHODS.md](docs/METHODS.md) | BROM, preloader, LK, amonet, firebreak, TEE |
| [docs/MACOS.md](docs/MACOS.md) | macOS setup, build steps, what is wired and remaining gaps |
| [docs/WINDOWS.md](docs/WINDOWS.md) | Drivers, the full setup block, USB and admin notes |
| [docs/TP30.md](docs/TP30.md) | The advanced bootrom-short route for a Show on 8848 |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Symptom, cause, fix |
| [docs/RESTORE-POINTS.md](docs/RESTORE-POINTS.md) | The Show 5 pre-flash backup, its verification and the restore plan |
| [docs/SOURCES.md](docs/SOURCES.md) | Every upstream project and thread |
| [CHANGELOG.md](CHANGELOG.md) | Full change history for release 1.0 |

---

## Credits

The exploits are not mine. They are:

* **R0rt1z2** - amonet (MediaTek BROM/preloader/LK exploit), the Echo Show,
  Echo Dot 2 and Echo 2 unlock threads on XDA, mali_jit_jm (CVE-2023-6241)
  for onyx, GhostLock (CVE-2026-43499), and the TWRP device trees.
* **bboe** - `firebreak`, the Windows-tested automation for the Echo Dot 2,
  Echo 2 and Echo Dot 3, built on R0rt1z2's work.
* **bengris32** - the unofficial LineageOS 18.1 builds for the Echo Shows.
* **xyz, k4y0z** - the original amonet and its Echo Dot port.
* **topjohnwu** - Magisk, used for the permissive `su` policy.
* **Gamer92000 / echo-dot-assist** - device pages that pin exact firmware,
  teardown notes and the "way in" for each model.
* **KindleModding** - the Kindle side of Amazon device modding, for anyone who
  wants to extend this.
* **Datastream33** - Fire Toolbox, the upstream all-in-one for Fire tablets.
* **mrhaydendp** - Fire-Tools, whose release supplies the pinned Google APKs.
* **APKMirror** - the two Fire OS 6 legacy Google APKs, pinned by SHA-256.
* **notmarek** - LanguageBreak, the legacy Kindle route.
* **26zl / jannikloehr** - tv-tweak and debloatfiretv, the Fire TV package lists.
* **Pro-me3us** - stock Fire OS images for the Fire TV Sticks.
* **bkerler** - mtkclient, the generic MediaTek BROM tooling that the amonet
  work builds on.
* **bengris32, R0rt1z2, amazon-oss** - the unofficial LineageOS builds,
  including LineageOS 24.0 for trona and onyx.
* **Team Win Recovery Project** - TWRP, the recovery every unlock path installs.
* **KindleModding and the Shadow authors** - the Kindle jailbreaks and the
  Shadow USB/MTP tool.
* **wjdob** - the WinUSB fastboot driver approach for the Fire HD 10.
* **HuskerMinion, jxlarrea, adenta, derekseaman** - device notes, teardown facts
  and setup guides used for the device pages.
* **Other upstream authors** - the authors of SnuSnuRoot, firefu,
  gazelle_unlock, saiyaku, Pinna and the firebreak community forks. Their
  threads and repositories are linked in [docs/SOURCES.md](docs/SOURCES.md).

### Upstream projects and their licences

Rebirth bundles none of these. It downloads them at run time where a source is
known, or accepts a valid local copy. Each one keeps its own licence, and each
author keeps the credit. Where this table says "see upstream", the project
publishes its own terms and Rebirth does not restate them.

| Upstream | Author(s) | Licence |
|---|---|---|
| amonet (checkers, crown, cronos, biscuit, trona, karat) | R0rt1z2, on xyz's and k4y0z's original work | mixed: `brom-payload` GPL-2.0, `pl-payload` and `modules` MIT, `idmetool` BSD-3-Clause or GPL-2.0+ (see docs/SOURCES.md) |
| firebreak | bboe | BSD-2-Clause |
| GhostLock (trona and karat temporary root) | R0rt1z2 and contributors | see upstream |
| mali_jit_jm (CVE-2023-6241-JM) | R0rt1z2 | see upstream |
| SnuSnuRoot and CVE-2024-31317 temp root | authors in the maverick thread | see upstream |
| firefu, gazelle_unlock, saiyaku | authors in the linked XDA threads | see upstream |
| TWRP | Team Win Recovery Project | GPL-2.0 for the recovery; device trees as published |
| Magisk | topjohnwu | GPL-3.0 |
| LineageOS 18.1 and 24.0 builds | bengris32, R0rt1z2, amazon-oss | Apache-2.0 for LineageOS; each build as published |
| MindTheGapps | MindTheGapps maintainers | see upstream |
| Kindle jailbreaks: SpiderCat, Véra, WinterBreak2, Nosebleed, Sanctuary, WinterBreak, SpringBreak, AdBreak, Shadow, jb.sh | KindleModding and their authors | see upstream |
| LanguageBreak | notmarek | see upstream |
| Fire-Tools | mrhaydendp | see upstream |
| Fire Toolbox | Datastream33 | see upstream |
| tv-tweak | 26zl | see upstream |
| debloatfiretv | jannikloehr | see upstream |
| echo-dot-assist, techo5, echo-dot-codex, lineageos-echo-kiosk-satellite | Gamer92000, HuskerMinion, adenta, jxlarrea | documentation; see upstream |
| firebreak community fork docs | Gamer92000 | see upstream |
| Pinna device docs | Pinna contributors | see upstream |
| WinUSB fastboot build | wjdob | see upstream |
| FireISO | amonet-kamakiri contributors | see upstream |
| EchoMuse / emOS | wilbowes | see upstream |
| pmaports-biscuit | liamtw22 | see upstream |
| firestick_firmware | Pro-me3us | see upstream |
| FTVDB | FTVDB | firmware archive; the firmware itself remains Amazon's |
| mtkclient | bkerler | see upstream |
| Google APKs (Account Manager, Services Framework) | Google, mirrored by APKMirror | Google's terms; not redistributed here |

If you use this, support the people who did the reverse engineering:
<https://github.com/sponsors/R0rt1z2> and <https://ko-fi.com/r0rt1z2>.

Amazon, Echo, Echo Dot, Echo Show, Kindle, Fire, Fire TV and Alexa are
trademarks of Amazon.com, Inc. or its affiliates.
Rebirth is not affiliated with, endorsed by, or supported by Amazon.

## License

Rebirth's own code, documentation and artwork are MIT: see [LICENSE](LICENSE).
The MIT licence has its own warranty disclaimer and limitation of liability.
[Who made this, and what you accept by using it](#who-made-this-and-what-you-accept-by-using-it)
says the same in plain words, and says why the exploits are not mine.
Rebirth downloads and runs other people's tools; it bundles none of them.
Upstream tools and firmware keep their own licences. The credit table above
records the licence where it is known, and points to the upstream project
where it is not. If a project asks for a specific attribution or notice, credit
it here and in [docs/SOURCES.md](docs/SOURCES.md) before redistributing its
work.
