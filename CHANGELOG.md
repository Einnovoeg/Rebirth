# Changelog

All notable changes to Rebirth are listed here. The project follows
[Semantic Versioning](https://semver.org/) and stays at **1.0.0** for the first
public release.

## 1.0.0 - 23 December 2026

Rebirth 1.0 includes the unlock and restore toolkit for Amazon devices, a
Tkinter desktop app, a matching command-line app, and builds for Windows and
macOS.

### Highlights

- **Persistent device mode bar in the desktop app.** Every screen shows the
  current USB mode of the connected device in real time and, for an Echo Dot,
  the matching ring light. A panel below it always shows the buttons or ring
  gestures for every mode of the selected device: normal boot, recovery, TWRP,
  fastboot, bootrom or preloader. The USB scan pauses while a step is running,
  then refreshes the mode line when the step finishes.
- **Mode guide for every catalogue device.** Echo devices, Fire tablets, Fire
  TV, Kindle and older or generic catalogue entries all get button, light or
  screen instructions. A Kindle explains that it has no bootloader mode to
  reach. Echo Dot ring codes are shown next to each mode: white for TWRP,
  off for bootrom, solid green for stock fastboot and rotating rainbow for
  amonet's hacked fastboot.
- **Fire HD 8 10th gen (`onyx`) LineageOS 24.0 and Magisk root.** The
  LineageOS target unlocks the tablet, flashes LineageOS recovery, sideloads
  LineageOS 24.0 and MindTheGapps 17 arm64, then patches `boot.img` from the
  ROM ZIP with Magisk v31.1, flashes it in hacked fastboot and installs the
  Magisk app over adb. The patch includes the `skip_initramfs` to
  `skip_initramfz` rename that amonet's LK needs.
- **Root LineageOS 24.0 only target for `onyx`.** For a tablet that already
  runs LineageOS 24.0, this target has only `root-files`, `root-magisk` and
  `magisk-app`. It never asks for or checks Fire OS, TWRP or the unlock
  package. The Fire OS target stops with a clear message when it finds
  LineageOS and points to this root-only target.
- **Connected device drop-down for USB Amazon devices.** The Ready check
  lists every matching device attached over USB, showing the transport, serial
  and current mode. Wireless adb endpoints and non-Amazon Android devices are
  not listed. If more than one matching device is connected, Start stays
  disabled until you pick the exact one. The pick is checked again before
  Start; if that device is gone, Rebirth stops instead of switching to another.
  All adb and fastboot write commands are pinned with `-s <serial>`. The CLI
  accepts `--serial` for the same choice.

### Devices and plans

- **Echo Show 5 (1st gen, `checkers`):** unlock, TWRP, rooted stock and
  LineageOS 18.1 with Magisk 31.1 root support. The verified restore point and
  restore command are included.
- **Echo Show 8 (1st gen, `crown`) and Echo Show 5 (2nd gen, `cronos`):**
  GhostLock and amonet unlock, TWRP, LineageOS 18.1 with MindTheGapps 11 ARM,
  Magisk 31.1 root, root-only target and stock restore.
- **Echo Dot 2 (`biscuit`), Echo 2 (`radar`), Echo Dot 3 (`donut`):**
  `firebreak` paths, rooted Fire OS, postmarketOS for Dot 2, EchoMuse, stock
  restore, Magisk root where supported and per-device mode instructions.
- **Kindle e-readers:** eight software jailbreaks routed by exact firmware
  range, from 5.6.1.1 to 5.20.3. 2026 models with dm-verity are refused.
- **Fire tablets and Fire TV:** Google Play with certification, install and
  update test, debloat and restore over adb; OTA blocking where root exists.
- **Fire HD 10 / HD 10 Plus 11th gen (`trona`):** GhostLock and amonet-trona
  unlock, LineageOS 24.0 with MindTheGapps 17 arm64, Magisk 31.1 root,
  root-only target, patched recovery ADB for each PC and sideload guidance.
- **Fire HD 8 10th gen (`onyx`):** mali_jit_jm temporary root, amonet-onyx
  unlock, TWRP, Fire OS update handling for PS7331/4460, LineageOS 24.0 with
  MindTheGapps 17 arm64, Magisk 31.1 root and the root-only target.
- **Fire HD 8 12th gen (`raspite`):** GhostLock and amonet-raspite unlock,
  TWRP, Magisk and OTA blocking.
- **Fire TV Stick 4K 2nd gen family (`karat`, `mantra`, `mantra_plus`):**
  GhostLock, amonet-karat unlock, TWRP, restore point, Magisk and OTA blocking.
- **Guided Linux / WSL paths:** sheldon, mantis, tank, ford, austin, mustang
  and legacy Fire entries use the Windows GhostLock prep where available and
  BootROM scripts in WSL 2 with usbipd-win or a FireISO Linux live USB.
- **Diagnostics and recovery:** `doctor`, `detect`, `recover`, `restore-point`
  and a diagnostics bundle that records device and USB state.

### Added and improved

- **Start any plan from the mode the device is already in.** Rebirth reads the
  live USB mode before the first step of every target on every Amazon device,
  not only the Echo Dot 2. TWRP recovery, ADB sideload, stock recovery, stock
  fastboot and amonet's hacked fastboot each get their own detection label.
  Fastboot is split with the bootloader's `kaeru-version` getvar and the
  unlocked-only `1949:05e0` / `1949:0580` interfaces. A device in TWRP,
  sideload or hacked fastboot has the pre-unlock steps and the unlock step
  marked done, then lands on the first usable step for the chosen target: a
  Dot in TWRP starts postmarketOS at its TWRP check, Magisk at the flash, and
  the Fire OS targets at their root check; an onyx or trona tablet in hacked
  fastboot starts LineageOS at `flash-recovery`; a Show in hacked fastboot
  starts `rooted-stock` at the boot image or flags step; a Show in stock
  fastboot skips only the button gestures and keeps the build and package
  checks before `fastbrick`. BootROM, preloader, stock recovery and normal
  Fire OS boot still start at step 1. The desktop app and the CLI apply the
  same rule and print the detected mode and landing step; the CLI `--restart`
  keeps the old start at step 1.
- **Clear stop when a Fire OS plan is run from the wrong mode.** A Fire OS
  debloat or Google Play plan now says the device is in fastboot or recovery
  and points to an unlock or LineageOS target, instead of asking for USB
  debugging on a bootloader or TWRP screen. The stock recovery label is now
  **Stock recovery (adb)**, not just **Recovery (adb)**.
- **Post-install network check for postmarketOS.** Both postmarketOS plans now
  end with a **Find the Dot on Wi-Fi and open its page** step after the reboot
  and phone setup. It waits up to three minutes for the Dot to answer on port
  8080, then prints its IP address and the exact settings URL to open. If this
  computer joined the Dot's own `biscuit-XXXX` hotspot, it prints the setup
  page at `http://192.168.4.1/` instead. If the Dot is not found, the step
  stops with the hotspot instructions and can be run again.
- **Find my Dot on Wi-Fi helper.** The desktop app has a **Find my Dot on
  Wi-Fi** button on the device picker and on the finished postmarketOS screen.
  It scans this computer's local network for the Dot's settings page on port
  8080, recognises it by the `biscuit-settings` server name, and shows the IP
  address and the `http://<ip>:8080/` URL with an **Open settings page**
  button. It uses only the Python standard library and sends one read-only
  HTTP GET per open port.
- One-click automatic running with Pause all, Auto-advance, spinner, elapsed
  time and taskbar attention only when the device needs a person.
- Desktop wizard with searchable device wiki, device images, option cards,
  Home, Skip step, Go to step, Back, Go to steps and Start over.
- Fastboot detection that skips finished adb-only steps when the tablet starts
  in fastboot.
- Tooltips on every desktop control.
- macOS preparation: `build-macos.sh`, `rebirth/macterminal.py`,
  `caffeinate` keep-awake, `system_profiler` USB detection, Homebrew doctor
  hints and a macOS GitHub Actions build job. The macOS app and CLI were later
  tested on an Apple Silicon Mac with macOS 27: desktop wizard, Terminal.app
  step launch, `caffeinate` and USB detection. Real Echo, Fire or Kindle
  hardware is still untested on macOS.
- **macOS universal2 build.** The GitHub Actions macOS job uses the
  python.org universal2 Python, so `Rebirth.app` and `RebirthCLI` run on both
  Intel and Apple Silicon Macs. The app bundle carries version 1.0.0, a bundle
  identifier, a minimum macOS version and an ad-hoc signature. The job checks
  both CPU architectures, the app version and `RebirthCLI --version`. The
  release includes `Rebirth-macOS.zip` and `RebirthCLI-macOS.zip`.
- Queue mode for several devices in one run with serial-keyed journals.
- README, device dossiers, method notes, troubleshooting, Windows notes,
  restore-point notes, source credits and this changelog.

### Fixed

- The Current mode bar and device list no longer show a phantom Echo Show 5.
  A Dot in TWRP sideload also exposes a USB interface named only "Echo"
  (`18D1:4EE2`) with the Dot's serial. The detector matched the bare word
  "Echo" to the first Echo in the catalogue. A USB product string now maps to
  a device only on an exact alias, device name or model, and a USB interface
  whose serial already answered adb or fastboot is not listed again. An
  Android phone on USB is still ignored.
- **Reinstall postmarketOS** now continues when the Dot is already in TWRP's
  sideload mode. A stopped run left the Dot in sideload, and the next attempt
  ran `adb shell twrp sideload`, which fails with `error: closed` on a device
  already in sideload, so the app stopped at the install step with "Command
  exited with code 1". The reinstall check accepts recovery or sideload, and
  the install command streams the zip with `adb sideload` directly when the
  Dot is already waiting in sideload.
- When firebreak's unlock stops with `did not mount slot a's system`, Rebirth
  no longer says only "Command exited with code 1" and "run it again". The
  firebreak unlock step now diagnoses that failure (from the captured output
  when available, otherwise with the same read-only slot and mount check
  firebreak makes in TWRP) and shows the recovery steps: keep the Echo in
  TWRP, use the erased target, and know that it erases the Echo. It offers
  the existing **Fire OS 6 + TWRP, erased** target (`factory-reset`): the
  desktop app adds a **Use Fire OS 6 + TWRP, erased** button on the error
  screen, and the CLI asks whether to switch to it. The same target failed on
  the default unlock for Echo Dot 2, Echo Dot 3 and Echo 2. Other targets and
  failures keep the normal error.
- TWRP steps now fail on TWRP output instead of trusting the adb exit code.
  `adb shell twrp install`, `twrp backup`, `twrp restore` and `adb sideload`
  can exit 0 after TWRP or the zip updater printed an error such as
  `Updater process ended with ERROR: 7`, `Error installing zip file`,
  `Backup Failed`, `createTarFork() process ended with ERROR` or
  `Error applying update`. Rebirth captures the output of these commands in
  both the CLI and the desktop app, shows the error line, and stops the step
  before it is saved as completed, so a failed flash or backup is retried
  instead of skipped. TWRP restore points and restores use the same check.
  The GApps signature warning is not treated as an error.
- Shared text and commands across the app now cover every supported Amazon
  device instead of one model: `rebirth detect` shows the next command for
  any recognised device and lists every codename on an unknown name, the CLI
  banner and menu, interactive prompts, journal and runner messages, restore
  point labels, firmware notes and the trademark lines are device-neutral, and
  the GUI no longer falls back to Echo Show 5 firmware rules when no device is
  selected. The CLI `--device` help names no single model.
- The desktop app's Current mode bar and welcome note no longer name the Echo
  Dot 2 when USB detection finds nothing. They look for any supported Amazon
  device and say so when none is found. A BootROM, preloader or fastboot
  device without a model now points to the full device list instead of an
  Echo Dot 2-only button.
- The postmarketOS setup steps explain that the `biscuit-XXXX` hotspot and its
  setup page close once the Dot joins Wi-Fi. The settings page is
  `http://<name>.local:8080` (or the Dot's IP with `:8080`) on the normal
  network, over plain HTTP; port 80 is not used.
- Echo Dot 2 has a **Reinstall postmarketOS** target for a Dot that already
  has postmarketOS but does not boot. It reinstalls in place with no backup
  folder and no stock-layout restore: it keeps the Dot's firmware and sounds
  from its settings store, streams a patched install zip with `adb sideload`,
  and skips Fire OS and a new backup.
- The Echo Dot 2 postmarketOS plan always unlocks with `unlock fireos6
  --factory-reset`. postmarketOS erases Fire OS anyway, and this avoids the
  default unlock failing when the old system slot does not mount.
- macOS ready check and Echo Dot 2 setup find tools in the user install
  folders (`~/.local/bin` and `~/.cargo/bin`) as well as PATH. A packaged app
  starts with a small PATH, so it no longer reports an installed uv as missing.
- macOS ready check and Echo Dot 2 setup no longer depend on winget. Missing
  adb, fastboot or uv now get an Install button that runs Homebrew when it is
  available, and the Echo Dot 2 and Echo (2nd gen) plans offer Homebrew for uv
  instead of refusing when winget is absent. Install hints, the firebreak
  command error and the missing-tkinter message now name `python3` on macOS.
- **postmarketOS can be installed straight from TWRP.** A Dot already in
  TWRP on amonet v2 no longer has to reboot to Fire OS so the unlock step can
  skip itself. Rebirth reads `ro.boot.lk_build_desc` and `ro.twrp.version`,
  the same recovery properties firebreak uses, to prove amonet v2 and then
  starts the install from the TWRP check. TWRP on amonet v1.1.0 or an unknown
  chain is refused with the reason and the next step, and the desktop app
  jumps straight to the TWRP check when the Dot is in amonet v2 recovery.
- The full local test suite passed all 505 tests on Windows on 24 December
  2026 after the USB-only device filtering and picker updates. The suite stays
  local and is not uploaded. After the postmarketOS TWRP entry tests were
  added, the full local suite passed all 510 tests.
- Both desktop visual defects from the 22 December check were fixed and
  rechecked in the installed packaged macOS app (v1.0.0) on macOS 27 in dark
  and light themes: after a device is selected, the Connected device drop-down
  keeps its themed arrow box (dark in dark theme, light in light theme), and
  with four USB devices connected the Current mode header stays on one line
  with an ellipsis and the full list on hover. README known gaps, the help
  sections and AGENTS.md record the two defects, the checks and the Mac rebuild
  steps.
- The device picker works with the keyboard and shows a hover hint on every
  row in every theme. Tab reaches the rows, Up and Down move through the
  visible results, Home and End jump to the ends, Enter or Space selects, and
  Up from the first row returns to the search box. The focused row has a
  thicker orange outline, and a background USB scan keeps keyboard focus on
  the same device. The search box and footer buttons on that screen also have
  hover hints. The Connected device drop-down and the Queue add dialog take
  keyboard focus, show a hint, accept arrow keys and confirm or add with
  Enter.
- The Current mode header stays on one line when several USB devices are
  connected. It shows a short count and up to three entries, shortens with an
  ellipsis to fit the window, and shows the complete list on hover on Windows
  and macOS.
- Connected-device detection now keeps only USB-attached Amazon devices.
  `adb devices -l` entries without a `usb:` token, including IP addresses and
  mDNS names used by wireless debugging, are marked wireless and excluded. A
  non-Amazon Android phone such as a Pixel is no longer listed as a Rebirth
  device, and a wireless phone is no longer shown as connected over USB.
- macOS text, buttons and clickable rows are larger and easier to read. Target
  option cards have a stronger outline, more spacing and a clear Select button.
  The focused dark-theme device drop-down keeps its dark arrow box after a
  selection instead of turning white.
- macOS desktop controls use ttk `clam` styles, so buttons, theme buttons and
  checkboxes keep the dark or light palette and stay readable instead of
  turning into native grey Aqua controls. The selected theme is visible, the
  device search bar stays pinned above the list, and a new USB device scrolls
  back to the detected card.
- Echo Dot 2 detection on macOS recognizes a fastboot device by its USB product
  name even when `fastboot` does not answer, and skips the blocking fastboot
  query for USB-only entries. The generic `postmarketOS` serial is treated as
  a placeholder. Selecting a detected device now updates the sidebar.
- macOS 27 USB detection reads `SPUSBHostDataType` (with `USBDeviceKey*`
  fields) and keeps `SPUSBDataType` as the fallback for older releases. Without
  this, USB device detection saw no USB devices on macOS 27.
- macOS hover tooltips use the app's chosen font instead of Windows-only
  Segoe UI.
- Extracted exploit ZIPs keep their Unix execute permissions on macOS and
  Linux, so bundled scripts and tools inside an archive can run.
- macOS keeps its data folder in `~/Library/Application Support/Rebirth` and
  uses macOS fonts (SF Pro Text or Helvetica Neue, Menlo) in the desktop app.
  The ready-check note on macOS talks about Terminal and passwords, not Windows
  drivers.
- Trona LineageOS boot loop: Magisk gets `PREINITDEVICE=metadata` from the boot
  image fstab, and the trona `skip_initramfs` rename is applied inside
  `magiskinit`.
- Trona LineageOS recovery sideload: each PC patches a local recovery copy to
  turn off broken recovery ADB authorization and add its own ADB public key.
- GApps signature prompt instructions tell you to press Volume Down once for
  Yes, then Power. Power on No causes Error 21.
- Wrong-device operations when several devices are connected: the desktop
  app offers an explicit Connected device drop-down, requires a pick when
  multiple matching devices are present, rechecks that exact device before
  Start, and passes `-s <serial>` on adb and fastboot write commands. Network
  ADB serials now stay pinned instead of being dropped from command arguments.
  Checkers, Show 8/5 and Trona TWRP and fastboot writes are pinned too.
- Onyx Fire OS target reports LineageOS clearly instead of failing with a
  generic Fire OS version error.
- Desktop controls: Back works after a finished or failed step; Skip step needs
  no confirmation; Go to step works in both directions; comboboxes follow the
  dark theme; long links copy as one clean URL.
- Duplicate macOS packaging note removed from the README.

### Security and privacy

- No real name, email address, local path or device serial is published. The
  public GitHub account name appears in repository links and the macOS bundle
  identifier. The only support link is the optional
  <https://buymeacoffee.com/einnovoeg> link.
- No telemetry, credentials, PC keys or device serials are stored in the
  repository. ADB keys used for recovery patching are generated and kept on
  the PC that flashes the device.
- Upstream files are checked by SHA-256, MD5 or ZIP content before use.
- Rebirth bundles no exploit code or Amazon firmware. Every upstream author is
  credited in the README and `docs/SOURCES.md`.
- Rebirth's own code, documentation and artwork use the MIT License. Upstream
  tools keep their own licenses.
- Test files and local notes stay out of the repository.
- The Windows installer helper calls winget with an argument list instead of a
  shell string.

### Known gaps and how to help

See [README.md](README.md#what-does-not-work-yet--known-gaps) for the complete
list. The main gaps are:

- The macOS app, CLI, Terminal.app launch, `caffeinate`, USB detection and
  Echo Dot 2 USB recognition were tested on one Apple Silicon Mac with macOS
  27. Real Echo flashing, Fire or Kindle hardware and the Intel slice are still
  untested on macOS.
- The onyx and raspite unlock plans, the onyx LineageOS and root steps, the
  Echo Magisk root targets and the Karat restore point still need real-hardware
  verification.
- The Windows executables are unsigned. The macOS app has an ad-hoc signature
  only and is not notarized.
- Some upstream downloads depend on XDA attachments and their archive mirrors.
- Unbricking remains a manual Linux or FireISO task.

Please help fix these gaps. Open an issue or pull request with the model,
firmware build, exact step and output. Read the diagnostics bundle first
because it contains device serials and your local user name.
