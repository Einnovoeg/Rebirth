# macOS

Rebirth stays at version **1.0.0** while the macOS port is prepared. Windows is
still the main tested platform. This page lists what is wired for macOS now and
what still needs a real Mac and real device tests.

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

## Build the macOS app

PyInstaller cannot build a macOS app from Windows. Build on a Mac, or use the
macOS job in `.github/workflows/build.yml` (GitHub Actions `macos-latest`).

```sh
./build-macos.sh
```

The script creates `.venv`, installs the pinned PyInstaller, makes
`build/icon.icns` from `rebirth/assets/icon.png` with `sips` and `iconutil`, and
writes:

* `dist/Rebirth.app` - the desktop wizard
* `dist/RebirthCLI` - the terminal version
* `dist/Rebirth-macOS.zip` and `dist/RebirthCLI-macOS.zip` - the same files
  packed for upload and release

The builds are unsigned, so macOS Gatekeeper asks for approval the first time
you open them.

## What is wired for macOS

* USB detection uses `system_profiler` and checks Homebrew tool folders.
* `rebirth doctor` shows Homebrew install commands for missing tools.
* Interactive steps (`fastbrick.sh`, `unlock.sh` and similar) open in
  Terminal.app from the desktop app, and the app waits for the script status.
  A closed Terminal window records a non-zero status. The wait also has a
  two-hour timeout and a cancel check, so a missing status file cannot hang
  the app forever.
* Flash and console steps keep the Mac awake with `caffeinate` while they run.
* `fastbrick.sh` is run through `sh`, so a ZIP that lost its execute bit still
  starts.
* The pre-flight check skips the Windows USB driver block.

## Known gaps on macOS

* No part of the macOS build has been tested on real Echo, Fire or Kindle
  hardware yet. Treat the first runs as tests.
* Windows `.bat` and `.ps1` scripts (GhostLock, Fire tablet unlock helpers and
  the WSL 2 BootROM path) do not run on macOS. The plans that depend on WSL
  stay Windows-only; Linux scripts and libusb need their upstream Mac support.
* The desktop layout, fonts and high-DPI screens on macOS are not checked.
* The GitHub Actions workflow was added while working from Windows. Its first
  macOS run and build still need to be checked. The workflow builds artifacts
  only; the local test suite is not uploaded to the repository.
* Builds are not signed or notarized.
