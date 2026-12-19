# Show 5 restore points

The LineageOS target replaces Fire OS's `system` and `boot` partitions and wipes
user data. Before that happens, Rebirth makes a TWRP backup of those two
partitions, copies it to the PC, verifies every file, and stores the restore plan
next to the data. That folder is the restore point.

The step runs after TWRP is confirmed and before the ROM is pushed, the wipe, or
the flash:

```
twrp-verify  ->  preflash-backup  ->  rom-files  ->  rom-push
             ->  rom-wipe  ->  rom-install  ->  gapps-install  ->  rom-reboot
```

Nothing about the Show is wiped in the backup step. If it cannot finish, the
LineageOS plan stops there.

## What is in a point

A TWRP backup folder with, typically:

| File | What it is |
|---|---|
| `boot.emmc.win` | Fire OS's kernel and ramdisk |
| `boot.emmc.info` | TWRP's metadata for that partition |
| `system.ext4.win000`, `...win001` | Fire OS's system partition, split by TWRP |
| `system.ext4.info` | TWRP's metadata for the system partition |
| `manifest.json` | The verified file list: name, size, SHA-256, partition |
| `RESTORE.md` | This point's own restore plan, written for the exact folder |

Names follow TWRP's conventions for the filesystem it found; the manifest is
authoritative.

### Where it is kept

```
%LOCALAPPDATA%\Rebirth\assets\checkers\restore-points\<name>\
```

`REBIRTH_HOME` or `--assets` moves the workspace, and the points move with it.
A boot + system backup is typically 1-2 GB. The folder on the PC is the restore
point; copy it somewhere safe if the PC is not backed up.

To force a fresh backup later, delete the local point **and** any copy under
`/sdcard/TWRP/BACKUPS/<serial>/` on the Show. Otherwise the step reuses an
existing verified point, or finishes a complete backup it finds on the device.

### Why data is not included

The LineageOS plan wipes user data. Backing it up would preserve the Fire OS
setup, but an 8 GB Show cannot hold a second copy of its own data next to the
system backup. The partitions that make Fire OS boot again are `boot` and
`system`, and those are the ones in the point. Restoring it brings Fire OS back
with empty user data.

## How Rebirth verifies it

1. It runs TWRP's own command: `twrp backup SB <name>`.
2. It lists the folder on the Show and requires a non-empty `boot` and `system`
   file. A missing partition stops the plan before anything is wiped.
3. It pulls the folder to the PC over adb.
4. It compares every file's size with the size the Show reported. A short or
   changed transfer is retried once.
5. It hashes every file with SHA-256 and records it in `manifest.json`. When the
   TWRP build has `sha256sum`, the Show's own hashes must agree as well.
6. It writes `manifest.json` and `RESTORE.md`, then checks the written manifest,
   file sizes and partitions against the hashes from step 5 without reading the
   whole backup a second time.

This is a PC-side verification, not just "adb pull said OK". If the PC copy does
not match, the step stops and says where the intact device copy is.

After a successful verification, Rebirth asks whether to delete the backup copy
on the Show. The question shows how much space that frees and where the verified
PC copy is kept. The PC copy is the restore point, so the device copy is not
needed; deleting it frees about 1-2 GB on the Show. If you keep the device copy
and the Show does not have room for the ROM and GApps (about 1.5 GB), the step
stops before anything is wiped.

If a point for this Show is already verified, the step reuses it. When its copy
is still on the Show, Rebirth asks whether to delete that copy and free the
space. If an interrupted run left a complete `lineage-preflash*` backup on the
Show, the next run pulls and verifies that instead of making a second backup.

## Listing and checking points

```bat
rebirth restore-point
rebirth restore-point --verify
rebirth restore-point --verify lineage-preflash-20261207-143000
```

`--verify` re-reads every file and compares it with `manifest.json`. It reports
the mismatches and exits non-zero if the point is damaged. Use it after moving
the folder to another disk, or before a restore you care about.

The packaged build uses the same arguments:

```bat
"RebirthCLI.exe" restore-point
"RebirthCLI.exe" restore-point --restore
```

## The restore plan

### Before you start

* The Show must be in TWRP, with the TWRP screen on.
* Connect the micro-USB cable to the Show's back port.
* Keep the Show's own power adapter connected.
* `adb devices` must list the Show in recovery.
* The point must be for this Show: Rebirth compares the serial recorded in
  `manifest.json` with the connected device and refuses a mismatch.

### One command

```bat
rebirth restore-point --restore
```

Without a name, the newest complete point is used. To choose one:

```bat
rebirth restore-point --restore lineage-preflash-20261207-143000
```

`-y` skips the confirmation. `--no-reboot` leaves the Show in TWRP after the
restore instead of rebooting it.

The command:

1. re-hashes the PC copy and refuses a damaged point;
2. checks the serial and that the Show is really in TWRP;
3. pushes each backup file back to
   `/sdcard/TWRP/BACKUPS/<serial>/<name>/`;
4. lists the files on the Show and compares their sizes with the manifest;
5. runs `twrp restore <name> SB`;
6. reboots into Fire OS.

TWRP restores `system` and `boot`. The recovery partition is not touched, so
TWRP is still there afterwards.

### By hand

If the command cannot run, the same restore from a terminal with TWRP up:

```bat
cd <the folder that contains the point>
adb shell mkdir -p /sdcard/TWRP/BACKUPS/<serial>
adb push "<name>" /sdcard/TWRP/BACKUPS/<serial>/
adb shell twrp restore <name> SB
adb reboot
```

Or use the TWRP screen: **Restore**, pick the backup, tick **Boot** and
**System**, swipe to restore, then **Reboot > System**.

> TWRP's command line puts the backup folder **before** the partition letters:
> `restore <name> SB`. Its OpenRecoveryScript parser splits at the last space,
> so the folder must come first. The TWRP FAQ shows the reverse order; the
> source is what TWRP runs. The backup side really is `backup SB <name>`.

### After the restore

Fire OS boots with empty user data: the Google/Amazon setup screens appear
again. That is expected. Confirm the device is back on Fire OS with:

```bat
adb shell getprop ro.product.device      # checkers
adb shell getprop ro.build.version.number
```

The LineageOS install is gone; run the LineageOS target again if you want it
back. The restore point is still on the PC and can be used again.

## If something fails

| Symptom | What it means | What to do |
|---|---|---|
| `There is no restore point on this PC yet` | The step has not run, or `--assets`/`REBIRTH_HOME` points at a different workspace | Check the folder printed by `rebirth restore-point`; run the LineageOS plan again if the point is missing |
| `This restore point is not intact` | A file is missing, truncated or changed since it was verified | Do not restore it. Recover a copy you kept, or flash an Amazon OTA for `checkers` in TWRP |
| `This restore point belongs to a different Show` | The manifest serial does not match the connected device | Backups are device-specific; connect the original Show |
| `TWRP did not accept the restore command` | The files pushed, but the CLI restore did not start | The backup is already on the Show; open TWRP > Restore and use the screen, or run `adb shell twrp restore <name> SB` yourself |
| `Unable to locate backup` | The push or the folder name did not land where TWRP looks | Re-run the restore command; it pushes and verifies before restoring |
| The Show boots LineageOS again | TWRP was not the recovery that ran, or the wrong device answered | Power off, hold **VOLUME UP**, apply power, wait for TWRP, and retry |
| The Show will not boot at all | The restore itself was interrupted | TWRP is still installed: hold **VOLUME UP** while applying power and restore again |

A restore point is not a full nandroid: it does not contain `data`, internal
storage, or a copy of the recovery. It is the Fire OS operating system, ready to
boot and be set up again.

## Making a point by hand

If the step's automatic backup cannot run, TWRP's Backup screen can make the
same partitions:

1. TWRP > **Backup**.
2. Tick **Boot** and **System** only.
3. Name it `lineage-preflash-manual` (any name containing `lineage-preflash`).
4. Swipe to back up.
5. Run the `preflash-backup` step again (in the app: **Run again**). Rebirth
   finds that folder, pulls it, verifies it, and writes the manifest.

A backup with a name that does not contain `lineage-preflash` is left alone:
Rebirth will not adopt a backup it cannot identify as belonging to this plan.

---

# Fire TV Stick 4K (karat) restore points

The Stick plan makes a different kind of point, in
`%LOCALAPPDATA%\Rebirth\assets\karat\restore-points\<name>\`:

| File | What it is |
|---|---|
| `boot.img` | The kernel and ramdisk, the partition Magisk patches |
| `system.img` | The Fire OS system partition |
| `vendor.img` | The Fire OS vendor partition |
| `manifest.json` | Partition names, block devices, sizes and SHA-256s |
| `RESTORE.md` | This point's own restore plan |

The step, `karat-backup`, runs between `karat-twrp` and `karat-magisk`, so the
images are on the PC before Magisk writes a new boot image. TWRP's `backup`
command cannot select vendor on this Stick: its letters cover system, data,
cache, recovery, boot, and-sec and sd-ext, and this build mounts system at
`/system_root`. Rebirth therefore reads the three partitions through their
block devices, which is the route the post-unlock guide uses for boot.

Each image is hashed on the PC and, when TWRP has `sha256sum`, on the Stick
too. A point belongs to one serial.

## Restoring a Stick point

1. Boot the Stick into TWRP: run `boot-recovery.bat` from the amonet-karat
   folder, or `adb reboot recovery` from a booted Fire OS. Connect the cable.
2. Run:

   ```bat
   rebirth restore-point --restore karat-preflash-20261211-101500
   ```

Without a name, the newest complete point is used. `--no-reboot` leaves the
Stick in TWRP. The command:

1. re-hashes the PC copy and refuses a damaged point;
2. checks the serial and that the Stick is really in TWRP;
3. pushes each image to `/sdcard/rebirth-restore/` and checks it there;
4. writes it back with `dd` to the partition named in the manifest;
5. reboots into Fire OS.

The restore only writes `boot`, `system` and `vendor`, and to their known block
devices: a device path edited into `manifest.json` is ignored. Restoring does
not relock the bootloader and does not remove TWRP.

`RESTORE.md` next to the images holds the same `adb push` and `dd` commands for
a manual restore from Windows.

## If a Stick restore fails

| Symptom | What it means | What to do |
|---|---|---|
| `This restore point on the PC is not intact` | An image is missing, short or changed | Do not write it. Recover a copy you kept, or flash a stock Fire OS build for karat in TWRP |
| `This restore point belongs to a different Stick` | The serial in the manifest is not the connected Stick | Images are device-specific; connect the original Stick |
| `Writing the boot image to ... failed` | `dd` did not finish | The image is still at `/sdcard/rebirth-restore/`; boot TWRP and run the `dd` command from `RESTORE.md` |
