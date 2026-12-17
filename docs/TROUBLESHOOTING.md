# Troubleshooting

Find the symptom, then the cause. Almost every failure on these devices is one
of: firmware too new, cable, driver, or a step that was interrupted.

---

## Before you ask for help

Rebirth can put everything a helper needs into one ZIP, so you attach one file
instead of pasting console output:

* **Desktop app:** click **Diagnostics bundle** at the bottom of the sidebar
  (available on every screen), or **Save diagnostics** on the finished screen.
* **Terminal:** `rebirth diagnostics`. Add `--out PATH` to choose a different
  file or folder; the default is Downloads.

The archive contains `versions.txt`, `doctor.txt` (host check and Windows driver
pieces), `usb.txt`, `devices.txt`, `state.json` and every Rebirth log. Nothing is uploaded by
Rebirth. Unzip or open it before posting: logs and USB paths include device
serial numbers and your user name. The README inside the ZIP says the same.

---

## A run stopped: the recovery guide

Run `rebirth recover` in a terminal, or click **Recovery guide** in the desktop
sidebar. It reads, in one pass:

* what Windows/Linux/macOS sees on USB, including bootrom and preloader modes;
* `adb devices` and the device properties;
* `fastboot devices` and the product string;
* the resume journal, including the last completed step and the next step for
  that serial.

It then prints numbered recovery steps. It never reboots, flashes, downloads,
changes a package or saves the journal. A damaged journal is reported in place,
not moved or repaired; the normal plan loader repairs it the next time you start
a target. If a target is already complete, the guide says so instead of telling
you to run it again.

---

## Resume journal

### Progress did not resume after an upgrade

Old Rebirth versions recorded completed steps by codename only. That cannot say
which of two identical Echoes completed a destructive step, so the old entries
are preserved under `legacy` in the journal but are not used. The plan runs those
steps again after you confirm them. This is deliberate.

### "More than one matching Echo" / "Unplug the extra Echo"

Journals are keyed by the physical serial. Rebirth will not guess which of two
identical devices owns the saved progress; unplug all but one and reopen the
ready check. With one connected, the ready screen shows the serial it is using.

### No serial, or progress kept for this run only

Serial numbers come from adb or fastboot. A device that has not reached either
mode (a bare MediaTek bootrom, or a Kindle picked by hand) gets an in-memory
journal only. The run can continue, but nothing is written under a shared key, so
another identical device cannot inherit it. Connect the device in Fire OS,
fastboot or TWRP and start the plan again to get a resumable journal.

### The journal was unreadable, or could not be saved

Rebirth keeps `state.json` and `state.json.bak` with a generation number. A
corrupt main file is moved to `state.json.corrupt-<timestamp>` and the newer
readable copy is used; the ready screen names the recovery. If both copies are
unreadable they are kept aside and the affected steps run again.

If a save fails (full disk, permissions), Rebirth stops and says the step may
have finished but could not be remembered. Do not unplug the Echo during a write;
free space or fix permissions, then run the step again. Rebirth never silently
continues with a step it failed to save.

---

## A queue run

### The queue is waiting at a cable-swap prompt

That is the pause, not a failure. Unplug the previous device, connect the model
named on the screen, wait for it to enumerate, then press Enter (terminal) or
**Device is connected** (desktop). In the terminal, `s` skips that slot and `q`
stops the queue and prints the summary. A skipped or failed device does not stop
the devices after it.

### "That device is already in the queue"

Rebirth reads the serial at every swap and refuses to let one physical device
own two queue slots, because both would then share one journal. Unplug it and
connect the next device. This is also what protects two identical tablets from
inheriting each other's progress.

### "No saved journal for this device"

Some devices expose no trusted USB serial: a Kindle mounted as a drive, or a
Fire TV reached over network adb. Rebirth can still run that slot, but asks first
because its journal will last for the run only. Reconnect in a mode that reports
a serial if you need resume after a stopped run.

### The queue finished with failures

The final table names every slot. A failed slot stopped on its own error, and its
completed steps remain in its serial-keyed journal. Fix that device, put it back
on the cable, and run its single plan with `rebirth unlock ...`; the queue does
not need to be rebuilt. Use **Save diagnostics** on the summary screen for one
ZIP covering the logs and journal.

---


## Downloads

### "X could not be downloaded"

Rebirth prints every URL it tried and what each one said, then stops. Common
causes:

* **No network, or a proxy that blocks GitHub.** The LineageOS, MindTheGapps and
  postmarketOS files come from the GitHub API and GitHub releases.
* **XDA answered 403.** That is normal: XDA only serves browsers. Rebirth falls
  back to the Internet Archive snapshot of the same attachment, which is why the
  step normally still succeeds.
* **A SHA-256 mismatch.** The file was truncated or substituted, so it was
deleted. Run the step again; if it repeats, download it from the release page the
  error names and pick it in the app.
* **A full disk.** The workspace needs about 3 GB for the Show 5 LineageOS route
  and 250 MB for postmarketOS.

### The download stopped, or I cancelled it

Run the step again. Rebirth keeps the partial `.part` file and asks the server
for the rest with a Range request, so it continues where it stopped instead of
starting from zero. The log prints the byte count and percentage as it goes.
If the server does not support resuming, the step says so and starts that source
over once.

A partial file is only thrown away when the finished file fails its SHA-256
check, because a corrupt or substituted download cannot be resumed. If the
download refuses to start, check the free space named in the error: large files
(such as the 1.8 GB LineageOS image) need room for the file plus a little
headroom in the workspace.

### It says a file is needed, but I do not have it

The file list on the ready-check screen shows **AUTO** for anything Rebirth
fetches itself during the step. **NEEDED** only appears for things it cannot get
for you, such as the Amazon OTA. Every entry with a page has an **Open page**
button, and files picked by hand are used as-is.

---

## Detection

### `rebirth detect` shows nothing

1. Is the Echo powered from its **own adapter**, not just USB? Both models need it.
2. Is the cable a **data** cable? Charge-only cables enumerate nothing.
3. Try a different port, preferably USB 3, directly on the PC.
4. Windows: Device Manager -> View -> Show hidden devices. Look for an unknown
   device or one with a warning triangle.
5. `adb devices` and `fastboot devices` by hand. If those are empty too, it is
   not a Rebirth problem.

### `DRIVER-ERROR` in the list

Windows sees the hardware but cannot start it.

* Replug the Echo.
* If it persists, the driver for that mode is missing. `rebirth doctor drivers`.
* `0bb4:0c01` in an error state is usually a stale fastboot session. Replug,
  then re-enter fastboot.

### `adb devices` says `unauthorized`

The Echo is waiting for you to accept the RSA prompt on its screen. On a Dot 2
with no screen, this happens after an unlock done from another computer. Run the
unlock from this computer, or remove and re-add the device.

### Two devices listed

Disconnect the other Android device. Rebirth's commands address the only device;
with two present, adb refuses to guess.

---

## Fire TV Stick 4K (2nd gen, karat)

### The firmware step refuses 8.1.8.6

That build patches GhostLock, so there is no temporary root and no unlock. Do
not downgrade blindly either: the plan only covers 8.1.6.9 to 8.1.8.5. Check
the temp-root thread for any newer supported build.

### `adb devices` is empty, or unauthorized

Settings > My Fire TV > Developer Options > ADB debugging, a micro-USB data
cable (the power cable is not one), and Accept on the TV prompt. On Windows the
Kindle Fire drivers are usually what is missing.

### GhostLock never prints `Target: matched`

That build is not in the exploit's profile list. Stop and check the thread; the
script's other output is not a partial success.

### `su` was there, then disappeared

The temporary root does not survive a reboot. Run GhostLock again and go
straight to `unlock.bat`.

### The last step (`karat-ota`) cannot block the updates

Fire OS 7 and 8 answer the shell user with "Cannot disable a protected
package" for the two OTA packages. The step runs them as root, so Shell needs
root in Magisk: open Superuser and tap Grant Superuser. If the step still ends
with "refused every update package", keep the Stick off Wi-Fi and block
Amazon's update servers at the router. An update takes Magisk's root and closes
GhostLock, so there is no unlock to fall back on.

### `su` works, then stops after a while

Fire OS updated itself. The OTA writes a new boot image, so Magisk's patch is
gone, and that same update closes GhostLock, so the temporary root cannot be
run again. Run the last step, `karat-ota`, and check `pm list packages -d`. If
the stick refuses the packages, block Amazon's update servers at the router.
Restoring root needs TWRP and Magisk again; getting the unlock back does not.

### The unlock reboots to Fire OS instead of TWRP

Run `boot-recovery.bat` from the amonet-karat folder with the Stick connected,
or `adb reboot recovery` from Fire OS, then continue with the TWRP steps.

### TWRP does not respond to the remote

A Stick has no touchscreen. Use an OTG mouse and keyboard, or the `twrp`
command over adb: `adb shell twrp install /tmp/magisk.zip`, `adb shell twrp
reboot`.

### `su -c id` still says uid=2000 after Magisk

Give Shell root in Magisk: open Superuser and tap Grant Superuser. Magisk 30.7
and older asks with a prompt on the TV instead. If it still fails, reboot to
TWRP and flash Magisk again; the boot image was not patched.

### Magisk leaves the Stick in a boot loop

The `karat-backup` step saved the stock `boot`, `system` and `vendor` images
before Magisk ran. Boot TWRP and write them back:

    rebirth restore-point --restore

Without a name the newest complete point is used. Add `karat-preflash-<stamp>`
to choose one, or `--no-reboot` to stay in TWRP. Do not pull the power while
the images are written. If the command is unavailable, `RESTORE.md` next to the
images has the `adb push` and `dd` commands.

### The Stick will not boot at all

Unbricking needs Linux: amonet's `bootrom-step.sh`, then `fastboot-step.sh`.
Windows cannot do that part, and writing LK, TEE or preloader by hand makes it
worse.

---

## Kindle e-readers

### The plan stops at "Let Rebirth read the Kindle's firmware"

The Kindle was not mounted when the plan was built. Plug it in with a data
cable, unlock it and wait for the drive to appear, then run the same command
again. If it will not mount, read the version in Settings > Device Options >
Device Info and pick the method with `--option`.

### "No listed jailbreak covers firmware X"

These eight methods cover 5.6.1.1 to 5.20.3 with gaps. Below 5.6.1.1 the legacy
methods apply; above 5.20.3 there is no public method yet. Check the wizard with
the serial number and firmware: <https://kindlemodding.org/jailbreak-wizard.html>

### The explicit target refuses the mounted firmware

That is the gate working: the method does not cover the version the Kindle
reports, so copying its files could not work. The error names the method that
does cover it, and the auto target picks it for you.

### `system/version.txt` does not match Settings

The file is the running firmware. `system/release_notes/` can be a stale note
from an old update and is not a version source.

### Sanctuary never shows an ID

The port scan can take twenty minutes. If the scroll page's bar did not match
the supported image, the firmware has to be updated manually first. If no ID
appears at all, the method does not fit that model.

### SpringBreak's fill failed, or boot became very slow

Delete leftover filler folders and rerun the fill; do not pre-fill the storage
with prevent-update files, unlike the other methods. After a successful run, run
the binary again to clean the filler, or every boot takes fifteen minutes or
more.

### AdBreak says the Kindle has no `system/.assets`

That Kindle has no ads to exploit, so AdBreak cannot run on it. Use SpiderCat,
Véra or the wizard's next method instead.

---

## Echo Show 5

### I cannot find developer options or USB debugging

There are none on this device. Fire OS on the Show 5 exposes no adb at all, so no
setting makes it appear. The route into the bootloader is the three-key gesture.
`rebirth modes checkers` prints every mode and the keys for it.

### `fastbrick` waits forever after the gesture

* The screen must read `=> FASTBOOT mode...` before you plug in USB.
* The bootloader driver is missing. Install the Kindle Fire driver or the
  Android Bootloader Interface (`rebirth doctor drivers`).
* Try a different USB port and a different cable.
* If `fastboot devices` works in a terminal but the step says it cannot see the
  Show, compare the paths in the error. Rebirth checks the `fastboot.exe`
  bundled with fastbrick first and the one on PATH second; the terminal may be
  using a third copy. Rebirth waits 20 seconds before it gives up, so plugging
  the cable in or finishing the gesture after clicking Retry is fine.

### Rebirth sits on `Working...` at fastbrick, or offers to run it again

If the Show was unlocked earlier, `fastbrick` prints *Your bootloader is already
unlocked* and waits for a key in its own console window. That window can be
behind the app: press a key in it or close it, and Rebirth carries on as soon as
it exits.

Rebirth checks the Show before it offers this step. Amonet's patched bootloader
reports `kaeru-version` in `fastboot getvar all`, and TWRP reports
`ro.twrp.version`; either one marks the unlock as done, so fastbrick is never
run twice. That is deliberate: fastbrick refuses an unlocked Show, and the
exploit must not be re-sent.

### The PC warns about its battery, or sleeps during a flash

Rebirth asks Windows to stay awake and keep the display on while a console or
flash step runs, and releases that request as soon as the command ends. If it
warns that the PC is on battery, plug the power adapter in before continuing.
Windows can still hibernate at critical battery; the keep-awake request cannot
override that. If the PC sleeps anyway, check the power plan, then set sleep to
Never for the rest of the run.

### The unlock is done but the next step wants TWRP

Hacked fastboot is not recovery. Unplug the power, hold **VOLUME UP**, plug the
power back in, and let go when the TWRP screen appears. Then run the step again.

### The gesture does nothing

Order matters:

1. Unplug power.
2. Hold **MUTE + VOL- + VOL+**.
3. Plug power in, still holding.
4. Hold until the screen changes.

If it boots Fire OS, you released too early or missed a key.

### `fastbrick` fails right after the send

That is the 8848 wall. The send completes and the unlock is refused. Confirm the
build in *Settings > Device Options > About*. If it is 8848, `fastbrick` cannot
help; see [TP30.md](TP30.md).

On the **Show 8 (1st gen)** and **Show 5 (2nd gen)** the same wall is build 8848.
On cronos, 8851 has the patch reverted, so update to 8851 and unlock at once. On
crown, 8851 was still patched when the thread was last updated, so 8151 and older
is the range to stay on.

A related failure is `restricted on locked hw`, which means the exploit did not
start, so the payload never ran. Same conclusion: check the build.

### The Show shows no light

It may be sitting in the bootrom, which has no LED. Try `fastbrick` again, or use
the TP30 route. Do not assume it is dead: BROM is reachable on units that expose
it, even with no bootable flash.

### TWRP boots but adb does not see it

* Replug USB while TWRP is on screen.
* Install the adb driver (Kindle Fire driver).
* `adb kill-server`, then `adb devices`.

### LineageOS boot loops

* Did you wipe data and cache before flashing? Fire OS's encrypted data cannot be
  inherited.
* Did you flash the **ARM** GApps (32-bit), not ARM64?
* Re-flash the ROM, then GApps, in that order, without rebooting between them.

### Play Store missing after LineageOS

MindTheGapps must be flashed after the ROM, before the first boot. If you already
booted, wipe data and flash both again.

### The LineageOS restore point

> This section is about the Show 5 (1st gen) plan. The Show 8 (1st gen) and
> Show 5 (2nd gen) plans do not make an automatic restore point: they stop at a
> manual TWRP backup of boot and system, and `rebirth restore-point` does not
> manage those backups.

The LineageOS plan makes a verified TWRP backup of Fire OS `boot` and `system`
on the PC before it wipes anything. `rebirth restore-point` lists the points,
`--verify` checks one, and `--restore` puts Fire OS back. The full plan is in
[RESTORE-POINTS.md](RESTORE-POINTS.md).

* **"There is no restore point on this PC yet"** - the step was skipped, or
  `REBIRTH_HOME`/`--assets` points at another workspace. The folder is
  `<assets>\checkers\restore-points\`.
* **"This restore point belongs to a different Show"** - backups are
  device-specific by serial. Connect the Show the point was made on.
* **TWRP says "Unable to locate backup"** - the push did not land. Re-run the
  restore command; it pushes and verifies before restoring.
* **A SHA-256 mismatch** - the PC copy is damaged. Do not use it; flash an
  Amazon OTA for `checkers` in TWRP instead.
* **The restore stopped halfway** - TWRP is still installed. Hold **VOLUME UP**
  while applying power to get back into it, then restore again.

---

## Fire HD 10 (11th gen, trona)

### The connection step says adb cannot see the tablet

1. On the tablet: **Settings > Device Options > About Fire Tablet**, tap
   **Serial Number** seven times.
2. Go back to **Settings > Device Options > Developer Options** and turn on
   **Developer options** and **USB debugging**.
3. Use a USB-A to USB-C **data** cable, then tap **Allow** on the tablet's
   **Allow USB debugging?** prompt and tick **Always allow from this computer**.

On Windows, install the Kindle Fire driver if the tablet still does not appear
(`rebirth doctor drivers --install`, or Amazon's guide
<https://developer.amazon.com/docs/fire-tablets/connecting-adb-to-device.html>).

### The GhostLock step cannot download the ZIP

Rebirth downloads `ghostlock-trona-v1.0.1.zip` itself: it tries the XDA
attachment first, then the Internet Archive copy of that attachment with its
SHA-256 pinned. XDA blocks scripts with a browser challenge, so the archive
copy is the one that normally works. If both fail (no network, or the archive
is down), download the ZIP from the temporary-root thread and save it in the
workspace or Downloads. A browser-kept XDA name such as
`ghostlock-trona-v1-0-1-zip.6404099` is accepted. Windows Defender may flag the
ZIP: allow that file only, then run the step again.

### The plan refuses the firmware build

Build 4494 (Fire OS 7.3.3.1) patches GhostLock. There is no temporary root on
it, so `unlock.bat` has nothing to run against. Use the debloat target to block
updates and leave the tablet alone.

### The GhostLock console stays at the root prompt

That is expected, on trona (`trona:/ #`) and on karat (`root@karat:/ #`).
GhostLock's `root.bat` ends in an interactive root shell and then waits at
`pause`, so Rebirth opens it in its own console window and does not wait for it
to close. Leave that window open at the prompt; do not type `exit` there. Go
back to Rebirth and run 'Confirm the temporary root shell'.

### `su -c id` or `id -u` does not print uid 0

GhostLock did not take, or the screen was unlocked or the tablet rebooted after
it did. Run the GhostLock step (`root.bat`) again: the exploit is unstable and
may need a few tries. Check by hand with `adb shell su -c id`; if `su` is
missing, the exploit also leaves a root bind shell, `adb shell -t "nc 127.0.0.1
9999"`. The root only lives until the next reboot or screen unlock, so leave
the tablet locked on the lock screen until `unlock.bat` finishes. If the script
prints `profile rejected`, that build is not in GhostLock's table yet.

### The amonet step cannot download the ZIP

Rebirth downloads `amonet-trona-v1.2.0.zip` itself: it tries the XDA attachment
first, then the Internet Archive copy of that attachment with its SHA-256
pinned. If both fail (no network, or the archive is down), download the ZIP
from the unlock thread and save it in the workspace or Downloads. A
browser-kept name such as `amonet-trona-v1-2-0-zip.6408899` is accepted.
Rebirth checks that `unlock.bat` is inside before it runs anything.

### `fastboot devices` lists nothing

After the unlock, hold **VOLUME DOWN only** while connecting power, then plug
USB in. On Windows the hacked fastboot interface may need the WinUSB driver
linked in the LineageOS thread:
<https://github.com/wjdob/firehd11g-unlock-public/tree/main/stage3-recovery/host/winusb-fastboot>

### LineageOS recovery does not see the tablet

Use a USB-A to USB-C cable. LineageOS recovery does not recognise a
USB-C-to-USB-C cable on some setups.

### The tablet will not boot after a flash

Connect the micro-USB cable first, then the power supply, and run
`unbrick-step.bat` from the amonet-trona folder. Never write LK, preloader or
TZ by hand.

### Touch does not work in LineageOS 24.0

There are many trona panel revisions; this is upstream's known issue. Report it
with logs on the ROM thread.

### It does not charge in recovery

Recovery and fastboot do not charge this tablet. Start above 50%, and do not
leave it sitting in recovery or the bootloader.

---

## Echo Dot 2

### `uv` not found after installing it

Open a new terminal. winget changes the user PATH, and the current shell does not
see it. Or run:

```bat
py -3 -m pip install --user firebreak
```

and Rebirth will fall back to `python -m firebreak`.

### firebreak waits at the bootrom

* MediaTek VCOM driver missing (`0e8d:0003` is an unknown device).
* UsbDk not installed (Windows libusb cannot open the device without it).
* Another program holds the COM port (close PuTTY, Arduino IDE, etc.).
* Try a USB 3 port.

### The ring stays solid blue

Cable or port. Try another cable, then another port. Then check the drivers.

### Which button gets the Dot into TWRP?

It depends on the amonet version:

* firebreak's default `unlock` (amonet v2): unplug, hold **VOLUME UP**, plug back in.
* `unlock fireos5` (amonet v1): unplug, hold **MUTE**, plug back in.

If TWRP will not start at all, hold **MUTE** while plugging in for amonet's
bootrom mode; `rebirth detect` shows `0e8d:0003` when it is there.

A locked Dot has no TWRP and no adb, so no button reaches recovery. Unlock it
first with the Rooted Fire OS 6 target (`rebirth unlock biscuit --option
fireos6`), which installs amonet v2 and its TWRP.

### postmarketOS says TWRP is not answering adb

postmarketOS installs from TWRP and needs **amonet v2** and **Fire OS 6**.
The postmarketOS plan starts with an unlock step for this: run it, then put
the Dot in TWRP with **VOLUME UP** while plugging the micro-USB cable back in
(the ring turns white). If you unlocked with `unlock fireos5` (amonet v1),
MUTE is the TWRP button instead, but that chain is not supported by the port;
run the default unlock to move to amonet v2.

The unlock step skips itself when the Dot boots Fire OS 6 with root adb. If
the Dot is in TWRP, reboot it to Fire OS before running that step: TWRP alone
cannot show whether the chain is amonet v2 or the unsupported v1.

### The firebreak window closes right after `yes`

Firebreak's default `unlock` keeps the Dot's Fire OS setup by copying it for
Fire OS 6 on Fire OS 5.5.5.4. A Dot that was never set up has nothing to copy,
so firebreak stops with "that copy is missing or incomplete" and writes
nothing. Rebirth detects this (`device_provisioned=0`) and runs
`unlock fireos6 --factory-reset` instead, which erases the empty Dot and
installs Fire OS 6 8888 with TWRP 3.7.0. If you run firebreak by hand, add
`--factory-reset` for such a Dot.

### postmarketOS install refused

Also see **postmarketOS says TWRP is not answering adb** above.

* `missing firmware`: Fire OS 6 is not on the slot the backup reads. Flash Fire OS
  6 twice, once per slot, then start again.
* `backup not copied`: the COPIED marker is missing. Re-run the backup and the
  copy steps; the install refuses to erase the only backup on purpose.
* The install reports success but `/tmp/biscuit-install.txt` does not end with
  `postmarketOS is installed.`: it did not finish. Do not reboot; run
  `amazon-biscuit-stock-restore.zip`, then start again.

### emOS boots to a red ring or an orbiting segment

Use the wizard's **Restore escrowed boot image**, which needs the
`echomuse-stock-boot-*.img` file it downloaded to your computer. Solid amber means
it is restoring itself: do not unplug it.

### The Dot disappears during a TWRP write

Known on USB 2 ports. Move to USB 3 and re-run; firebreak resumes rather than
starting over.

### `adb shell id -u` is not 0

* Fire OS may still be booting. Wait a minute.
* The unlock may not have reached the final step. Re-run the same target.
* If it was rooted before by an older firebreak, follow firebreak's
  troubleshooting note for an Echo rooted by an older version.

### Root lost after an update

An OTA rewrites `boot`. Keep the Dot offline, or re-run the unlock. This is why
the tool tells you not to let it update first.

---

## Fire tablets and Fire TV

### Play installs, but it says the tablet is not certified

Run the **Register the tablet with Google** step again. It reads the Google
Services Framework ID, opens Google's registration page, and force-stops Play so
the registration is picked up. Certification can take up to 24 hours; a working
install is not undone by an uncertified status. Recheck Play Store > profile >
Settings > About later.

### Fire OS 6 asks for Account Manager or Framework 7.1.2

Fire OS 6 is Android 7.1. Fire-Tools only carries Framework 9 and 10, so Rebirth
fetches the legacy pair from APKMirror and checks the pinned SHA-256. If APKMirror
is blocked, put both files in the workspace, in Downloads, or in Fire Toolbox's
`Google Services` folder and run the step again; Rebirth accepts a local copy
after the hash check. The install order is Account Manager, Framework 7.1.2, Play
Services, then Play Store. Fire OS 5 cannot run current Play Services: use the
Debloat target instead.

### The Play install/update health check fails

* **The app never appears:** sign in to Play, check Wi-Fi and free storage, and
  confirm Play Services is not disabled in Settings > Apps.
* **"Device is not certified":** finish the registration step, wait, and retry;
  the health check still passes if the install worked, and only warns.
* **Play asks to update itself first:** let it finish, then open the calculator
  listing again.
* **An incompatible Play Services install is refused:** nothing was uninstalled.
  Reboot and retry; if it repeats, use Fire Toolbox for that tablet and report
  the adb error.

### The debloat stopped and changed its mind

The debloat is a transaction. Before disabling anything it records the enabled
packages, the HOME launcher and the update-package state in
`%LOCALAPPDATA%\Rebirth\assets\<codename>\devices\<serial>\debloat-transaction.json`
when a serial is readable, otherwise directly under `<codename>`. Each physical
Fire device gets its own transaction, so a queue can safely include two of the
same model. Rebirth then works in small batches and presses HOME after each one.

If adb goes away or the home screen does not come back, Rebirth re-enables every
package it changed, writes the result to `debloat-snapshot.json`, and puts the
update step back in the journal so the next run applies it again. If the automatic
rollback cannot reach the tablet, the transaction stays unfinished. Reconnect the
tablet, unlock it, and run the **Restore Amazon apps** target; Rebirth will also
retry the unfinished rollback before starting a fresh debloat.

---

## Both

### It stopped halfway. Now what?

Re-run the same command. Completed steps are remembered per physical device
(serial) and target. Use `--restart` only when you want to redo steps that are
recorded as done for this run.

Read the log:

```
%LOCALAPPDATA%\Rebirth\assets\logs\<codename>.log
```

### Can I undo it?

* **Dot 2:** `uvx --managed-python firebreak@latest stock` erases it and locks it.
* **Dot 2 with postmarketOS:** `rebirth unlock biscuit --option postmarketos-stock`,
  which needs the `biscuit-backup` folder from the original install.
* **Dot 2 with emOS:** the EchoMuse wizard's restore, or TWRP plus the escrowed
  boot image.
* **Show 5 rooted stock:** flash an Amazon OTA in TWRP.
* **Show 5 LineageOS:** boot TWRP and run `rebirth restore-point --restore`
  (the verified pre-flash boot+system backup), or flash an Amazon OTA in TWRP,
  which also wipes data.
* **Bootloader:** there is no public relock for the Show 5. Treat the unlock as
  permanent.

### Is my device bricked?

If Windows still sees `0e8d:0003` when you power it on, it is not bricked: the
bootrom is alive. That is the door. For the Show 5 that means TP30; for the Dot 2
it means re-running firebreak.

If nothing appears on USB and the device shows no light, check the power adapter
and cable first, then try the bootrom route for your model.

### Where do I ask for help?

* Show 5: the XDA thread linked in `rebirth card checkers`.
* Dot 2: `bboe/firebreak` issues and the 0x7E Labs Discord linked from its README.

Include `rebirth detect` output and the log. Do not paste your adb private key.
