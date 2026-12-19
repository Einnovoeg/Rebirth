# Windows notes

Windows is the primary target for Rebirth. Both supported routes are native:

* **Echo Show 5** - `fastbrick.bat` from the amonet ZIP.
* **Echo Dot 2** - `firebreak` via `uvx --managed-python`.

No WSL, no Linux VM, no live USB is needed for either. (The TP30 recovery route
is the exception; it is Linux-only upstream.)

---

## 1. Open an Administrator terminal

Driver installation and firebreak's setup need elevation.

* Start menu -> **Windows Terminal (Admin)** or **PowerShell (Admin)**.
* `cd` to this folder.
* `py -3 -m rebirth doctor`

Rebirth prints whether it is elevated. It is not required for `detect`,
`guide`, `card` or `list`.

---

## 2. Drivers by USB mode

The Echo changes USB identity as it moves through the chain. Each identity needs
a driver. Rebirth checks which pieces are present and can install the whole set
itself:

```powershell
rebirth doctor drivers            # read-only: what is present, what is missing
rebirth doctor drivers --install  # installs the missing pieces, asks for UAC
```

The app has the same button on its ready-check screen. The install is one
PowerShell script (`%LOCALAPPDATA%\Rebirth\drivers\setup-drivers.ps1`) that runs
platform-tools through winget, the two signed driver packages through `pnputil`,
UsbDk's MSI, and extracts the libusb DLL. Each step is independent, so one dead
download does not abort the rest, and the script prints a summary at the end.
Open a new terminal afterwards: PATH changed.

The manual block is in section 3, for anyone who prefers it.

| Mode | USB ID | Driver | Used by |
|---|---|---|---|
| adb / TWRP | `1949:*`, `18d1:*` | Amazon Kindle Fire driver, or Google USB driver | reading firmware, TWRP |
| fastboot | `0bb4:0c01` | Android Bootloader Interface (Google USB driver r8, signed in the Microsoft Update Catalog) | fastbrick, firebreak |
| unlocked fastboot | `1949:05e0` (trona), `1949:0580` (onyx) | WinUSB driver with the Android interface GUID, installed by `rebirth doctor drivers --install` (the idea comes from [this WinUSB fastboot build](https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot)) | trona and onyx, after the unlock |
| MediaTek BROM | `0e8d:0003` | MediaTek VCOM (`cdc-acm.inf`, "MediaTek USB Port") | firebreak's bootrom step |
| MediaTek preloader | `0e8d:2000`, `0e8d:201c` | same VCOM driver | amonet's second stage |
| Amazon serial | `1949:2007` | same VCOM/serial stack | rare diagnostic modes |

If Device Manager shows a device with a yellow warning triangle, the driver is
the problem, not the exploit.

---

## 3. The full setup block, by hand

You do not need this section: `rebirth doctor drivers --install` does it. It is
kept because it is the upstream block from `bboe/firebreak`'s README, and because
running it by hand is the way to debug a machine where the automatic install
fails. It installs platform-tools, the fastboot driver, the MediaTek VCOM driver,
UsbDk and libusb, then puts libusb on the user PATH.

Run it in an **Administrator PowerShell**, from anywhere:

```powershell
winget install Google.PlatformTools
winget install astral-sh.uv
cd $env:TEMP
curl.exe -fo fastboot.cab https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2016/10/20940218_0ae8695c01fb84d1fdea5c9a04baf336ec5b1ba7.cab
curl.exe -fo mtk.cab https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2016/07/20896845_fdc6bb5aa9a9bac99adf85d931d6c21d1130a96e.cab
curl.exe -fLo UsbDk.msi https://github.com/daynix/UsbDk/releases/download/v1.00-22/UsbDk_1.0.22_x64.msi
curl.exe -fLo libusb.7z https://github.com/libusb/libusb/releases/download/v1.0.30/libusb-1.0.30.7z
mkdir -Force fastboot, mtk
expand -F:* fastboot.cab fastboot
expand -F:* mtk.cab mtk
pnputil /add-driver fastboot\tplink_winusb.inf /install
pnputil /add-driver mtk\cdc-acm.inf /install
$d = "$env:LOCALAPPDATA\Programs\libusb"
mkdir -Force $d
tar -xf libusb.7z -C $d VS2022/MS64/dll/libusb-1.0.dll
Remove-Item -Recurse fastboot.cab, mtk.cab, fastboot, mtk
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";$d\VS2022\MS64\dll", "User")
Start-Process msiexec -Wait -ArgumentList "/i $env:TEMP\UsbDk.msi /qn"
Remove-Item UsbDk.msi
```

Then **open a new Administrator PowerShell** so it has the new PATH, and:

```powershell
uvx --managed-python firebreak@latest unlock
```

What each piece is for:

* `pnputil /add-driver ... tplink_winusb.inf` binds `0bb4:0c01` to WinUSB with
  the Android interface GUID. Google's own driver r13 does not list that ID.
* `cdc-acm.inf` gives `0e8d:0003` a COM port instead of "unknown device".
* **UsbDk** is a filter driver. Windows libusb cannot open a device a kernel
  driver holds; UsbDk detours that ownership for the duration of the handshake.
* **libusb** is what firebreak's bootrom client uses.
* `--managed-python` makes uv use its own Python. firebreak refuses the
  Microsoft Store Python because adb and fastboot cannot see the files it keeps.

---

## 4. For the Show 5 only

`fastbrick` needs one driver: the Android Bootloader Interface for `0bb4:0c01`.
Google's driver package does not list that id, which is why the Microsoft Update
Catalog package in the setup block is the one used. `rebirth doctor drivers
--install` installs exactly that.

1. Run `py -3 -m rebirth doctor drivers --install` (or click **Install drivers**
in the app).
2. Plug the Show in and confirm `fastbrick` sees it after the three-key gesture.
3. Run `py -3 -m rebirth unlock checkers`.

If `fastbrick` cannot see the device after the gesture, the bootloader interface
is the missing driver. Section 3's block also covers `0bb4:0c01`.

### Getting the Show into the right mode

There is **no developer mode, no USB debugging and no adb** in Fire OS on this
model. Nothing in Settings turns one on. The modes are:

| Mode | How | USB |
|---|---|---|
| Fastboot (stock) | Unplug power. Hold **MUTE + VOL- + VOL+**, all three, and keep holding. Plug power in. Hold until the screen reads `=> FASTBOOT mode...`. Let go, then connect micro-USB. | `0bb4:0c01` |
| TWRP | After the unlock: hold **VOLUME UP** while applying power. | adb in recovery |
| Hacked fastboot | After the unlock: hold **VOLUME DOWN** while applying power. | `0bb4:0c01` |
| Pwned USBDL | After the unlock: hold **MUTE + VOL-**, with micro-USB already connected, then power. | `0e8d:0003` |
| Fire OS | No key. | none |

`rebirth modes checkers` prints the same table, and the unlock plan shows it as a
step.

---

## 5. USB ports and cables

* Use a **data** cable. Charge-only cables enumerate nothing.
* Prefer **USB 3** ports. firebreak's measurements record Echo Dots dropping off
  USB 2 ports during TWRP writes, on two different Dots, and one of them three
  runs in a row.
* Avoid hubs, docks and front-panel ports for the unlock.
* Rebirth asks Windows to stay awake, and keeps the display on, for console and
  flash steps. It releases the request as soon as the command ends, including
  after an error or Ctrl-C, and warns if the PC is on battery or low: plug in.
  Windows can still hibernate at critical battery, which no application request
  can override.
* For a tool run by hand outside Rebirth, disable sleep for the session:
  `powercfg /change standby-timeout-ac 0`.

---

## 6. Known Windows limits

From firebreak's own documentation:

* Windows on **ARM**, Windows 11 **25H2**, and Windows older than 11 **23H2**
  have limitations. Read its troubleshooting guide before starting.
* UsbDk's enumeration broke on Windows build **26200** in mtkclient's notes;
  firebreak's measurements were on 22631. If the bootrom is not found on a very
  new build, try another machine or a Linux live USB.
* A Dot's bootrom stays on USB for only a few seconds. If you are watching
  Device Manager, it may appear and vanish before you look. Let the tool do it.
* `adb` and `fastboot` must be on PATH for the verification steps. `doctor`
  checks that.
* `uv` installed with winget is not on the PATH of the shell that installed it.
  Open a new terminal.

---

## 7. WSL2

WSL2 does **not** see USB devices by default. You would need `usbipd-win` and
`usbipd bind/attach` for each mode change, which is more work than running
Rebirth natively. The Show 5's `fastbrick.sh` and the TP30 route are POSIX
scripts, so if you deliberately want Linux, use a live USB or a real Linux box
rather than WSL.

---

## 8. Checking a run

```powershell
adb devices -l
fastboot devices
py -3 -m rebirth detect
```

`rebirth detect` merges adb, fastboot and raw PnP inventory. A `DRIVER-ERROR`
line means Windows sees the hardware but cannot start the device: driver,
cable, or a stale fastboot session. Replug first, then install the driver.

---

## 9. Logs

```
%LOCALAPPDATA%\Rebirth\assets\logs\checkers.log
%LOCALAPPDATA%\Rebirth\assets\logs\biscuit.log
%LOCALAPPDATA%\Rebirth\state.json
%LOCALAPPDATA%\Rebirth\state.json.bak
%LOCALAPPDATA%\Rebirth\assets\checkers\
```

`state.json` is keyed by device codename and serial; `state.json.bak` is the
recovery copy. Set `REBIRTH_HOME` to move all of it.
