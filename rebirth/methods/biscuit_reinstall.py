"""Patch pmos-amazon-biscuit so it can reinstall over an existing install.

The upstream zip refuses to run on the merged postmarketOS layout and asks for
a biscuit-backup folder before it writes anything. On a Dot that already runs
postmarketOS, the settings store (persist, label biscuit-opt) already holds the
firmware, sounds and ring animations from the first install. The patched
installer reuses them, keeps the merged partition table, clears userdata and
writes the postmarketOS image and boot image again. No backup is read or made.
"""

from __future__ import annotations

REINSTALL_ZIP_NAME = "pmos-amazon-biscuit-reinstall.zip"

# Each pair is a section of upstream's update-binary and its replacement. Every
# original section must be present, so a changed upstream script stops with a
# clear error instead of producing a zip with half a patch.
_PATCHES = [
    (
        """read_layout
case "$KIND" in
\tv2_stock_geometry) ;;
\tv2_merged_geometry) abort "postmarketOS is already installed here. To go back to Fire OS use amazon-biscuit-stock-restore." ;;
\t*) abort "The partition table is '$KIND', not the stock amonet v2 layout. Nothing was changed." ;;
esac
""",
        """read_layout
case "$KIND" in
\tv2_stock_geometry) ;;
\tv2_merged_geometry) ;;
\t*) abort "The partition table is '$KIND', not the stock amonet v2 layout. Nothing was changed." ;;
esac
""",
    ),
    (
        """# --- the backup: present, intact, this Echo's, and copied off ------------------
mount_storage
BACKUP=$(find_backup) || abort "No backup found. Flash amazon-biscuit-backup first."
ui_print "Checking the backup in $BACKUP ..."
verify_backup "$BACKUP"
[ -f "$BACKUP/COPIED" ] || abort "Copy the backup to your computer first (adb pull /sdcard/biscuit-backup), then: adb shell touch $BACKUP/COPIED"
for f in WIFI_RAM_CODE mediatek/ROMv2_lm_patch_1_0_hdr.bin mediatek/ROMv2_lm_patch_1_1_hdr.bin i2s_to_spi_v34.bin; do
\t[ -f "$BACKUP/assets/firmware/$f" ] || abort "The backup has no firmware/$f: postmarketOS would have no Wi-Fi or microphones."
done
LED=0
backup_has_led "$BACKUP" && LED=1
""",
        """# --- this Echo's files: from the backup on a stock Dot, or from the settings ---
# --- store when postmarketOS is already installed and is being reinstalled ---
STAGE=$WORK/stage
STAGED=0
LED=0
if [ "$KIND" = v2_merged_geometry ]; then
\tui_print "postmarketOS is already installed here. Reinstalling it in place."
\tPERSIST=$(by_name persist) || abort "No persist partition."
\tmkdir -p $WORK/old-persist
\trun "Could not mount the settings store" mount -t ext4 -o ro $PERSIST $WORK/old-persist
\tmkdir -p $STAGE
\tif ! cp -r $WORK/old-persist/persist/biscuit/assets $STAGE/ ||
\t   ! cp -r $WORK/old-persist/persist/earcon $STAGE/; then
\t\tumount $WORK/old-persist
\t\tabort "The settings store has no firmware or sounds from the earlier install."
\tfi
\t[ -d $WORK/old-persist/persist/biscuit/led ] &&
\t\tcp -r $WORK/old-persist/persist/biscuit/led $STAGE/ 2>>$LOG
\tumount $WORK/old-persist
\trm -f $STAGE/assets/SOURCES
\tfor f in WIFI_RAM_CODE mediatek/ROMv2_lm_patch_1_0_hdr.bin mediatek/ROMv2_lm_patch_1_1_hdr.bin i2s_to_spi_v34.bin; do
\t\t[ -f "$STAGE/assets/firmware/$f" ] || abort "The settings store has no firmware/$f: postmarketOS would have no Wi-Fi or microphones."
\tdone
\tSTAGED=1
else
\tmount_storage
\tBACKUP=$(find_backup) || abort "No backup found. Flash amazon-biscuit-backup first."
\tui_print "Checking the backup in $BACKUP ..."
\tverify_backup "$BACKUP"
\t[ -f "$BACKUP/COPIED" ] || abort "Copy the backup to your computer first (adb pull /sdcard/biscuit-backup), then: adb shell touch $BACKUP/COPIED"
\tfor f in WIFI_RAM_CODE mediatek/ROMv2_lm_patch_1_0_hdr.bin mediatek/ROMv2_lm_patch_1_1_hdr.bin i2s_to_spi_v34.bin; do
\t\t[ -f "$BACKUP/assets/firmware/$f" ] || abort "The backup has no firmware/$f: postmarketOS would have no Wi-Fi or microphones."
\tdone
\tbackup_has_led "$BACKUP" && LED=1
fi
""",
    ),
    (
        """# --- this Echo's files into RAM: installing erases the storage they are on -------
ui_print "Copying this Echo's firmware and sounds into memory ..."
STAGE=$WORK/stage
mkdir -p $STAGE
cp -r "$BACKUP/assets" $STAGE/ && cp -r "$BACKUP/earcon" $STAGE/ || abort "Could not copy the backup's files."
# The ring's animations, when the backup has them (backup_has_led stopped
# above if it has none and Fire OS here still does).
dirs='assets|earcon'
if [ $LED = 1 ]; then
\tcp -r "$BACKUP/led" $STAGE/ || abort "Could not copy the backup's files."
\tdirs='assets|earcon|led'
fi
rm -f $STAGE/assets/SOURCES
( cd "$BACKUP" && grep -E " \\./($dirs)/" SHA256SUMS | grep -v SOURCES ) > $WORK/stage.sums
( cd $STAGE && sed 's# \\./# ./#' $WORK/stage.sums | $BB sha256sum -c >> $LOG 2>&1 ) || abort "The copy in memory does not match the backup."
""",
        """# --- this Echo's files into RAM: installing erases the storage they are on -------
if [ $STAGED = 0 ]; then
\tui_print "Copying this Echo's firmware and sounds into memory ..."
\tmkdir -p $STAGE
\tcp -r "$BACKUP/assets" $STAGE/ && cp -r "$BACKUP/earcon" $STAGE/ || abort "Could not copy the backup's files."
\t# The ring's animations, when the backup has them (backup_has_led stopped
\t# above if it has none and Fire OS here still does).
\tdirs='assets|earcon'
\tif [ $LED = 1 ]; then
\t\tcp -r "$BACKUP/led" $STAGE/ || abort "Could not copy the backup's files."
\t\tdirs='assets|earcon|led'
\tfi
\trm -f $STAGE/assets/SOURCES
\t( cd "$BACKUP" && grep -E " \\./($dirs)/" SHA256SUMS | grep -v SOURCES ) > $WORK/stage.sums
\t( cd $STAGE && sed 's# \\./# ./#' $WORK/stage.sums | $BB sha256sum -c >> $LOG 2>&1 ) || abort "The copy in memory does not match the backup."
else
\tui_print "Using the firmware and sounds already in the settings store."
fi
""",
    ),
    (
        """ui_print "Writing the partition table ..."
run "Could not compute the new partition table" $BT gpt-merge $DISK $WORK/gpt-head.bin $WORK/gpt-tail.bin
# Backup table first: while only it is new, the primary still describes a
# consistent (stock) disk.
write_range $WORK/gpt-tail.bin $((TOTAL - 33))
write_range $WORK/gpt-head.bin 0
sync
read_layout
[ "$KIND" = v2_merged_geometry ] || abort "The partition table reads back as '$KIND'."
$BB blockdev --rereadpt $DISK >> $LOG 2>&1
""",
        """if [ "$KIND" = v2_stock_geometry ]; then
\tui_print "Writing the partition table ..."
\trun "Could not compute the new partition table" $BT gpt-merge $DISK $WORK/gpt-head.bin $WORK/gpt-tail.bin
\t# Backup table first: while only it is new, the primary still describes a
\t# consistent (stock) disk.
\twrite_range $WORK/gpt-tail.bin $((TOTAL - 33))
\twrite_range $WORK/gpt-head.bin 0
\tsync
\tread_layout
\t[ "$KIND" = v2_merged_geometry ] || abort "The partition table reads back as '$KIND'."
\t$BB blockdev --rereadpt $DISK >> $LOG 2>&1
else
\tui_print "Keeping the merged postmarketOS partition table."
fi
""",
    ),
]


def patch_update_binary(text: str) -> str:
    """Return upstream's update-binary with the in-place reinstall patch."""
    for index, (old, new) in enumerate(_PATCHES, 1):
        if old not in text:
            raise ValueError("unsupported pmos-amazon-biscuit update-binary (part %d)" % index)
        text = text.replace(old, new, 1)
    return text
