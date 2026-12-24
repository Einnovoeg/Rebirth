# macOS

Rebirth stays at version **1.0.0**. Windows is still the main tested platform.
The released macOS app and CLI were tested on one Apple Silicon Mac with
macOS 27: desktop wizard screens, search, hover tooltips, selection, target and
ready screens, Terminal.app launch with exit status, `caffeinate` hold and
release, USB detection, and the desktop controls in dark and light themes. An
Echo Dot 2 was seen on USB in fastboot mode and matched to the catalogue; no
flash step was run on it. This page lists what is wired for macOS now and what
still needs testing.

## Run from source

Install Python with Tk and the external tools:

```sh
brew install python@3.13 python-tk@3.13
brew install --cask android-platform-tools
brew install libusb uv
```

Then run from the checkout:

```sh
python3.13 -m pip install -e .
python3.13 -m rebirth doctor
python3.13 -m rebirth gui
python3.13 -m rebirth
```

`python3 -m rebirth` also works without installing the package.

The Rebirth data folder on macOS is `~/Library/Application Support/Rebirth`
(or the folder named by `REBIRTH_HOME`).

## Build the macOS app

PyInstaller cannot build a macOS app from Windows. Build on a Mac, or use the
macOS job in `.github/workflows/build.yml` (GitHub Actions `macos-latest`).

The release files `Rebirth-macOS.zip` and `RebirthCLI-macOS.zip` are universal2
binaries: they run on both Intel and Apple Silicon Macs.

For a universal2 build, use the python.org macOS installer. Its Python includes
Tk and both CPU architectures. Homebrew Python builds for one CPU only.

```sh
curl -fsSLO https://www.python.org/ftp/python/3.13.14/python-3.13.14-macos11.pkg
sudo installer -pkg python-3.13.14-macos11.pkg -target /
PYTHON=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 ./build-macos.sh
```

The script creates `.venv`, installs the pinned PyInstaller, makes
`build/icon.icns` from `rebirth/assets/icon.png` with `sips` and `iconutil`. It
passes `--target-arch universal2` when the Python has both architectures,
writes the version and bundle details into the app's `Info.plist`, and signs the
app again with an ad-hoc signature. It writes:

* `dist/Rebirth.app` - the desktop wizard
* `dist/RebirthCLI` - the terminal version
* `dist/Rebirth-macOS.zip` and `dist/RebirthCLI-macOS.zip` - the same files
  packed for upload and release

The GitHub Actions macOS job installs the same universal2 Python, builds, checks
that both binaries hold the `x86_64` and `arm64` code, checks the app version in
`Info.plist`, and runs `RebirthCLI --version`.

The builds have an ad-hoc signature only. They are not signed with an Apple
Developer ID and not notarized. Gatekeeper asks for approval the first time you
open the app. If the download carries a quarantine flag, right-click the app and
choose **Open**, or run:

```sh
xattr -dr com.apple.quarantine ~/Applications/Rebirth.app
```

## What is wired for macOS

* USB detection uses `system_profiler` and checks Homebrew tool folders.
  macOS 27 reports USB devices under `SPUSBHostDataType`; Rebirth reads that
  type first and falls back to `SPUSBDataType` on older releases.
* `rebirth doctor` shows Homebrew install commands for missing tools. On the
  ready check, a missing adb, fastboot or uv gets an **Install** button that
  runs Homebrew when it is found. The Echo Dot 2 and Echo (2nd gen) setup steps
  offer Homebrew for uv, and the fallback hints use `python3` rather than
  `winget` or `py -3`.
* Interactive steps (`fastbrick.sh`, `unlock.sh` and similar) open in
  Terminal.app from the desktop app, and the app waits for the script status.
  A closed Terminal window records a non-zero status. The wait also has a
  two-hour timeout and a cancel check, so a missing status file cannot hang
  the app forever.
* Flash and console steps keep the Mac awake with `caffeinate` while they run.
* `fastbrick.sh` is run through `sh`, so a ZIP that lost its execute bit still
  starts. All ZIP extraction also restores the Unix mode bits from the archive,
  so scripts and tools inside an exploit ZIP keep their execute permission.
* The desktop app uses macOS fonts (SF Pro Text or Helvetica Neue, and Menlo)
  when they are available. Text, buttons and clickable cards use a larger
  macOS size, and target cards have a clear outline and Select button.
* Connected-device lists show only Amazon devices attached by USB. Wireless
  adb entries and non-Amazon Android phones are ignored.
* Device picker rows are focusable with Tab. Up and Down move through the
  visible rows, Enter or Space selects one, and every row has a hover hint. The
  Connected device drop-down and the Queue add dialog lists also take keyboard
  focus, accept the arrow keys, and confirm or add with Enter.
* The two visual defects from the 22 December desktop check are fixed. They
  were rechecked in the installed packaged app (v1.0.0) on macOS 27 in dark and
  light themes, with two and four synthetic USB devices from a fake adb,
  fastboot and system_profiler harness: after a selection the Connected device
  drop-down field and arrow box stay in the theme palette (dark in dark theme,
  light in light theme), and the Current mode header stays on one line with
  four devices (the full list is in the hover hint). Recheck the packaged app
  again after each rebuild.
* Buttons and checkboxes use ttk `clam` styles, so macOS keeps the theme
  palette instead of drawing native grey Aqua controls. The search bar stays
  pinned above the device list, a USB change scrolls back to the detected
  card, and selecting a detected device updates the sidebar.
* A USB product string that names a catalogue device is matched even when
  `fastboot` does not answer. For example, a postmarketOS Echo Dot 2 reports
  `18D1:D001` and `Amazon Echo Dot (2nd gen)` in `system_profiler`. Its
  generic `postmarketOS` serial is not saved as a device key.
* Crash logs and settings live in `~/Library/Application Support/Rebirth`.
* The pre-flight check skips the Windows USB driver block.

## Known gaps on macOS

* An Echo Dot 2 was seen on USB on macOS in fastboot mode (`18D1:D001`, product
  name `Amazon Echo Dot (2nd gen)`, serial `postmarketOS`), and it matched the
  catalogue. No unlock or flash step has run on macOS yet. Fire and Kindle
  hardware has not been tested on macOS. Treat the first device runs as tests.
* Only the Apple Silicon slice of the universal2 build was run. The Intel slice
  has not been run on an Intel Mac.
* Windows `.bat` and `.ps1` scripts (GhostLock, Fire tablet unlock helpers and
  the WSL 2 BootROM path) do not run on macOS. The plans that depend on WSL
  stay Windows-only; Linux scripts and libusb need their upstream Mac support.
* The desktop layout, fonts and tooltips were checked on one Apple Silicon Mac
  at 1320x920 and at full screen width with OCR and a Tk selftest. Other window
  sizes, Retina high-DPI settings, Intel Macs and Linux desktops are not checked
  by a person yet.
* The workflow builds artifacts only; the local test suite is not uploaded to
  the repository. The full local suite passed all 510 tests on Windows on
  24 December 2026 after the USB-only device filtering and picker updates.
* Builds are ad-hoc signed only and not notarized.
