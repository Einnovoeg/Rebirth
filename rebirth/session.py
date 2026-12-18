"""Session engine for the desktop app.

The terminal Runner and the desktop wizard consume the same Step list. This
module runs those steps one at a time under GUI control: it performs gates,
prepares, confirmations and commands, streams command output through an `emit`
callback, and raises Stop with a readable message when a step cannot continue.

Keeping this independent of Tk means the whole wizard can be tested headless.
"""

from __future__ import annotations

import glob
import os
import subprocess
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import downloads
from .catalog import Device, FirmwareOption
from .keepawake import keep_awake as keep_awake_guard
from .methods import build_steps
from .methods.checkers import (
    AMONET_PATTERN,
    FIRMWARE_PAGE,
    GAPPS_PAGE,
    LINEAGE_PAGE,
    XDA_THREAD,
)
from .methods.show_amonet import profile_for
from .runner import (
    Context,
    Step,
    Stop,
    already_done,
    command_failure,
    console_command_line,
    prepare_step,
    pretty_command,
)
from . import ui
from .state import JournalError, State, data_dir
from .winfocus import console_title, focus_console

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)


def default_assets() -> str:
    return os.path.join(data_dir(), "assets")


def run_command(
    command,
    cwd: Optional[str],
    console: bool,
    emit: Callable[[str], None],
    title: str = "Step",
    keep_awake: bool = False,
    detached: bool = False,
) -> int:
    """Run a step command, streaming its output, and return the exit code.

    console=True gives the child a real console window. fastbrick.bat and
    firebreak both ask questions and wait for a human, so their output has to go
    somewhere a person can type into. That window is named after the step and
    brought forward, because CREATE_NEW_CONSOLE alone can open it behind the
    wizard and make a waiting run look frozen.

    detached=True (GhostLock on trona) opens that window but does not wait for
    it. Its script ends in an interactive root shell (`trona:/ #`) and then a
    `pause`, so waiting would leave the app stuck until the person exits the
    shell and presses a key. The window stays open for the person to use, and
    the next step checks the root over adb.

    keep_awake holds Windows' sleep block for the life of the child. It is on
    for console steps and destructive flashes; the guard releases it in finally,
    so a failed or cancelled step cannot leave the request stuck.
    """
    emit("$ " + pretty_command(command))
    with keep_awake_guard(keep_awake, emit):
        return _run_command(command, cwd, console, emit, title, detached)


def _run_command(
    command,
    cwd: Optional[str],
    console: bool,
    emit: Callable[[str], None],
    title: str,
    detached: bool = False,
) -> int:
    if console:
        try:
            if os.name == "nt":
                # Never shell=True here: it sets SW_HIDE and the new console
                # window opens invisible while unlock.bat waits at its prompt.
                child = subprocess.Popen(
                    console_command_line(command),
                    cwd=cwd,
                    creationflags=CREATE_NEW_CONSOLE,
                )
            else:
                child = subprocess.Popen(
                    command,
                    cwd=cwd,
                    shell=isinstance(command, str),
                )
        except OSError as error:
            raise Stop(
                "Could not start the step: %s" % error,
                "Install the tool it needs, then try this step again.",
            )
        if focus_console(child.pid, title):
            opened = 'A console window named "%s" has opened' % console_title(title)
            where = "Follow it there"
        else:
            opened = "A console window has opened for this step"
            where = "If it is behind this window, check the taskbar, then follow it"
        if detached:
            # The child keeps its own console and stays open for the person.
            # Do not wait: GhostLock stops at the interactive `trona:/ #`
            # prompt and then at `pause`; the next step (temp-root) checks adb
            # for uid 0 instead.
            emit(
                "%s and stays open for you. %s; this window does not wait "
                "for it to close." % (opened, where)
            )
            return 0
        emit(
            "%s. %s; this window carries on as soon as that one closes."
            % (opened, where)
        )
        return child.wait()

    try:
        child = subprocess.Popen(
            command,
            cwd=cwd,
            shell=isinstance(command, str),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=CREATE_NO_WINDOW,
        )
    except OSError as error:
        raise Stop(
            "Could not start the step: %s" % error,
            "Install the tool it needs, then try this step again.",
        )
    if child.stdout is not None:
        for line in child.stdout:
            line = line.rstrip("\r\n")
            if line:
                emit(line)
    return child.wait()


class Session:
    """One device + target, with its steps and completion journal."""

    def __init__(
        self,
        device: Device,
        option: FirmwareOption,
        assets: Optional[str] = None,
        state: Optional[State] = None,
        serial: Optional[str] = None,
        extra: Optional[Dict[str, str]] = None,
    ):
        self.device = device
        self.option = option
        self.state = state or State()
        self.ctx = Context(
            device=device,
            option=option,
            state=self.state,
            assets=assets or default_assets(),
            serial=serial or "",
        )
        if extra:
            self.ctx.extra.update({key: value for key, value in extra.items() if value})
        self.steps = build_steps(device, option, self.ctx)
        self.done = self.ctx.journal.done(option.id)

    # ------------------------------------------------------------------ journal
    @property
    def workdir(self) -> str:
        return self.ctx.workdir

    def is_done(self, step: Step) -> bool:
        return step.id in self.done

    def mark_done(self, step: Step) -> None:
        self.done.add(step.id)
        try:
            self.ctx.journal.mark(self.option.id, step.id)
        except JournalError as error:
            self.done.discard(step.id)
            raise Stop(error.message, error.hint)
        warning = self.state.take_warning()
        if warning:
            self.ctx.emit("[!] " + warning)

    def mark_pending(self, step: Step) -> None:
        """Clear one journal entry so the step can run again."""
        try:
            self.ctx.journal.unmark(self.option.id, step.id)
        except JournalError as error:
            raise Stop(error.message, error.hint)
        self.done.discard(step.id)

    def first_pending(self) -> int:
        for index, step in enumerate(self.steps):
            if step.id not in self.done:
                return index
        return len(self.steps)

    def record(self, outcome: str) -> None:
        try:
            self.ctx.journal.record_run(self.option.id, outcome)
        except JournalError as error:
            raise Stop(error.message, error.hint)
        warning = self.state.take_warning()
        if warning:
            self.ctx.emit("[!] " + warning)

    @property
    def identified(self) -> bool:
        return self.ctx.journal.identified

    def probe(self, step: Step) -> Optional[str]:
        """Read-only: does the device already show this step's outcome?

        Safe to call from a worker thread: it journals nothing and prints nothing.
        The desktop app probes in the background so drawing a step never blocks.
        """
        if self.is_done(step):
            return None
        return already_done(self.ctx, step)

    # ------------------------------------------------------------------ steps
    def run_step(self, step: Step, emit: Callable[[str], None]) -> bool:
        """Run one step and journal it. True means the app may advance itself."""
        # A prepare-only step (the TWRP restore point, a download) can run for
        # minutes. Give it the same sink as the command it would otherwise run.
        self.ctx.emit = emit
        note = already_done(self.ctx, step)
        if note:
            emit("[ok] Already done: %s. Nothing was run." % note)
            self.mark_done(step)
            return True
        command = prepare_step(self.ctx, step)
        if command is None:
            self.mark_done(step)
            return True
        code = run_command(
            command,
            self.workdir,
            step.console,
            emit,
            title=step.title,
            keep_awake=step.needs_keep_awake,
            detached=step.detached,
        )
        warning = command_failure(step, code)
        if warning:
            emit("[!] " + warning)
        self.mark_done(step)
        return False


# --------------------------------------------------------------------------- files
# What the user may have to supply locally, per target. The desktop app offers a
# file picker for each of these so nothing has to be copied by hand.

@dataclass(frozen=True)
class FileSlot:
    key: str
    label: str
    hint: str
    pattern: str
    copy_name: str = ""       # chosen file is copied into the workspace under this name
    filter_name: str = "ZIP archive"
    filter_pattern: str = "*.zip"
    page: str = ""            # "Open page" target, and the fallback when a download fails
    auto: bool = False        # Rebirth downloads it in the step that needs it


def _magisk_slot() -> FileSlot:
    """The one file a Magisk root target needs: the pinned v31.1 APK."""
    from .methods import magisk as magisk_method

    return FileSlot(
        key="magisk",
        label="Magisk v31.1 APK",
        hint="Magisk-v31.1.apk from the official GitHub release; it roots the device.",
        pattern=magisk_method.MAGISK_PATTERN,
        filter_name="Android package",
        filter_pattern="*.apk",
        page=magisk_method.MAGISK_PAGE,
        auto=True,
    )


def file_slots(device: Device, option: FirmwareOption) -> List[FileSlot]:
    if device.codename == "biscuit":
        return _biscuit_slots(option)
    if device.codename in ("radar", "donut"):
        return [_magisk_slot()] if option.id == "magisk" else []
    if device.codename in ("crown", "cronos"):
        return _show_slots(device, option)
    if device.codename == "trona":
        return _trona_slots(option)
    if device.codename != "checkers":
        return []
    if option.id == "root":
        # Root-only on LineageOS needs Magisk and nothing else.
        return [_magisk_slot()]
    slots = [
        FileSlot(
            key="amonet",
            label="amonet-checkers ZIP",
            hint="The exploit package. Rebirth downloads it and checks its SHA-256.",
            pattern=AMONET_PATTERN,
            page=XDA_THREAD,
            auto=True,
        )
    ]
    if option.id == "rooted-stock":
        slots.append(
            FileSlot(
                key="bootroot",
                label="boot-root.zip",
                hint="The rooted boot image. Rebirth downloads it and checks its SHA-256.",
                pattern="boot-root*.zip",
                page=XDA_THREAD,
                auto=True,
            )
        )
    elif option.id == "lineageos":
        slots.append(
            FileSlot(
                key="rom",
                label="LineageOS 18.1 for checkers",
                hint="Newest checkers build, fetched from amazon-oss/releases.",
                pattern="lineage-*-checkers*.zip",
                page=LINEAGE_PAGE,
                auto=True,
            )
        )
        slots.append(
            FileSlot(
                key="gapps",
                label="MindTheGapps 11 (ARM)",
                hint="MindTheGapps-11.0.0-arm-*.zip, the ARM package, not ARM64.",
                pattern="MindTheGapps-11*.zip",
                page=GAPPS_PAGE,
                auto=True,
            )
        )
        slots.append(_magisk_slot())
    elif option.id == "restore-stock":
        slots.append(
            FileSlot(
                key="stock",
                label="Stock checkers OTA",
                hint="update-kindle-checkers-*.bin renamed to .zip, from FTVDB.",
                pattern="update-kindle-checkers-*.zip",
                page=FIRMWARE_PAGE,
            )
        )
    return slots


def _trona_slots(option: FirmwareOption) -> List[FileSlot]:
    """The 11th gen HD 10: the amonet ZIP is local, the rest is fetched."""
    if option.id not in ("unlock", "lineageos", "root"):
        return []
    from .methods import amonet_trona as trona_method

    rom_slot = FileSlot(
        key="rom",
        label="LineageOS 24.0 for trona",
        hint=(
            "Use the same lineage-24-trona build that is installed. Fetched "
            "from amazon-oss/releases when missing."
        ),
        pattern=trona_method.ROM_PATTERN,
        page=trona_method.LINEAGE_PAGE,
        auto=True,
    )
    magisk_slot = FileSlot(
        key="magisk",
        label="Magisk v31.1 APK",
        hint="Magisk-v31.1.apk from the official GitHub release; it roots LineageOS 24.0.",
        pattern=trona_method.MAGISK_PATTERN,
        filter_name="Android package",
        filter_pattern="*.apk",
        page=trona_method.MAGISK_PAGE,
        auto=True,
    )
    if option.id == "root":
        return [rom_slot, magisk_slot]

    slots = [
        FileSlot(
            key="ghostlock",
            label="GhostLock trona ZIP",
            hint=(
                "ghostlock-trona-v1.0.1.zip from the temporary-root thread. Save "
                "it here or in Downloads; Rebirth checks and extracts it."
            ),
            pattern=trona_method.GHOSTLOCK_PATTERN,
            page=trona_method.TEMP_ROOT_PAGE,
        ),
        FileSlot(
            key="amonet",
            label="amonet-trona ZIP",
            hint=(
                "amonet-trona-v1.2.0.zip from the unlock thread. Save it here or in "
                "Downloads; Rebirth checks and extracts it."
            ),
            pattern=trona_method.AMONET_PATTERN,
            page=trona_method.UNLOCK_PAGE,
        ),
    ]
    if option.id != "lineageos":
        return slots
    slots.extend([
        rom_slot,
        FileSlot(
            key="recovery",
            label="recovery.img",
            hint="LineageOS recovery for trona, from the same release as the ROM.",
            pattern=trona_method.RECOVERY_PATTERN,
            filter_name="Disk image",
            filter_pattern="*.img",
            page=trona_method.LINEAGE_PAGE,
            auto=True,
        ),
        FileSlot(
            key="gapps",
            label="MindTheGapps 17 (arm64)",
            hint="MindTheGapps-17.0.0-arm64-*.zip, the arm64 package for Android 17.",
            pattern=trona_method.GAPPS_PATTERN,
            page=trona_method.GAPPS_PAGE,
            auto=True,
        ),
        magisk_slot,
    ])
    return slots


def _show_slots(device: Device, option: FirmwareOption) -> List[FileSlot]:
    """crown and cronos: the amonet ZIP is local, the rest is fetched."""
    if option.id == "root":
        # Root-only on an existing LineageOS install needs only Magisk.
        return [_magisk_slot()]
    profile = profile_for(device.codename)
    slots = [
        FileSlot(
            key="amonet",
            label="%s ZIP" % profile.amonet,
            hint=(
                "The exploit package, from the XDA thread. Save the ZIP here or in "
                "Downloads; Rebirth checks, extracts and runs it."
            ),
            pattern=profile.amonet_pattern,
            page=profile.amonet_page,
        )
    ]
    if option.id == "lineageos":
        slots.append(
            FileSlot(
                key="rom",
                label=profile.lineage_label,
                hint="Newest %s build, fetched from amazon-oss/releases."
                % profile.codename,
                pattern=profile.lineage_pattern,
                page=LINEAGE_PAGE,
                auto=True,
            )
        )
        slots.append(
            FileSlot(
                key="gapps",
                label="MindTheGapps 11 (ARM)",
                hint="MindTheGapps-11.0.0-arm-*.zip, the ARM package, not ARM64.",
                pattern="MindTheGapps-11*.zip",
                page=GAPPS_PAGE,
                auto=True,
            )
        )
        slots.append(_magisk_slot())
    elif option.id == "restore-stock":
        slots.append(
            FileSlot(
                key="stock",
                label="Stock %s OTA" % profile.codename,
                hint="update-kindle-%s-*.bin renamed to .zip, from FTVDB."
                % profile.codename,
                pattern=profile.ota_pattern,
                page=profile.firmware_page,
            )
        )
    return slots


PMOS_PAGE = "https://github.com/liamtw22/pmaports-biscuit/releases"


def _biscuit_slots(option: FirmwareOption) -> List[FileSlot]:
    """Third-party OS files. Plain Fire OS targets need none."""
    if option.id == "magisk":
        return [_magisk_slot()]
    if option.id == "postmarketos":
        return [
            FileSlot(
                key="pmos_backup",
                label="amazon-biscuit-backup.zip",
                hint="Backup zip from the same postmarketOS release as the install zip.",
                pattern="amazon-biscuit-backup.zip",
                page=PMOS_PAGE,
                auto=True,
            ),
            FileSlot(
                key="pmos",
                label="pmos-amazon-biscuit ZIP",
                hint="pmos-amazon-biscuit-vX.Y.zip from the port's releases.",
                pattern="pmos-amazon-biscuit-*.zip",
                page=PMOS_PAGE,
                auto=True,
            ),
            FileSlot(
                key="fireos",
                label="Fire OS 6 update (.bin)",
                hint="update-kindle-biscuit*.bin, only if it is not already on both slots.",
                pattern="update-kindle-biscuit*.bin",
                filter_name="Fire OS update",
                filter_pattern="*.bin",
                page=FIRMWARE_PAGE,
            ),
        ]
    if option.id == "postmarketos-stock":
        return [
            FileSlot(
                key="pmos_stock",
                label="amazon-biscuit-stock-restore.zip",
                hint="From the same release as the postmarketOS install zip.",
                pattern="amazon-biscuit-stock-restore.zip",
                page=PMOS_PAGE,
                auto=True,
            ),
            FileSlot(
                key="fireos",
                label="Fire OS 6 update (.bin)",
                hint="update-kindle-biscuit*.bin, flashed to both slots afterwards.",
                pattern="update-kindle-biscuit*.bin",
                filter_name="Fire OS update",
                filter_pattern="*.bin",
                page=FIRMWARE_PAGE,
            ),
        ]
    return []


def slot_path(slot: FileSlot, workdir: str, chosen: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Where this slot's file is right now, or None."""
    chosen = chosen or {}
    if slot.copy_name:
        candidate = os.path.join(workdir, slot.copy_name)
        return candidate if os.path.isfile(candidate) else None
    picked = chosen.get(slot.key)
    if picked and os.path.isfile(picked):
        return picked
    for root in (workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        matches = sorted(glob.glob(os.path.join(root, slot.pattern)))
        if matches:
            return matches[0]
    return None


def _github_asset(
    repo: str, pattern: str, tag_prefix: str, label: str, page: str
) -> Optional[downloads.Asset]:
    """Wrap a GitHub release asset in the downloader's Asset type."""
    source = downloads.github_source(repo, pattern, tag_prefix, label)
    if source is None:
        return None
    return downloads.Asset(
        filename=os.path.basename(source.url),
        label=label,
        sources=[source],
        page=page,
    )


def fetch_slot(
    slot: FileSlot,
    device: Device,
    option: FirmwareOption,
    workdir: str,
    emit=None,
    cancel=None,
) -> Optional[str]:
    """Download one AUTO file now, for the Ready screen's Download button.

    This is the same file the step would fetch later, from the same release and
    with the same checks, so clicking it early changes nothing but the wait.
    """
    if not slot.auto:
        return None
    from .methods import biscuit as biscuit_method, checkers as checkers_method
    from .methods import magisk as magisk_method

    asset: Optional[downloads.Asset] = None
    if slot.key == "magisk":
        asset = magisk_method.MAGISK_ASSET
    elif device.codename == "checkers":
        if slot.key == "amonet":
            asset = checkers_method.AMONET_ASSET
        elif slot.key == "bootroot":
            asset = checkers_method.BOOTROOT_ASSET
        elif slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                "lineage-*-checkers.zip",
                "lineage-18.1-checkers-",
                "LineageOS 18.1 for checkers",
                LINEAGE_PAGE,
            )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/11.0.0-arm",
                "MindTheGapps-11.0.0-arm-*.zip",
                "",
                "MindTheGapps 11 (ARM)",
                GAPPS_PAGE,
            )
    elif device.codename in ("crown", "cronos"):
        profile = profile_for(device.codename)
        if slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                profile.lineage_asset,
                profile.lineage_tag,
                profile.lineage_label,
                LINEAGE_PAGE,
            )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/11.0.0-arm",
                "MindTheGapps-11.0.0-arm-*.zip",
                "",
                "MindTheGapps 11 (ARM)",
                GAPPS_PAGE,
            )
    elif device.codename == "trona":
        from .methods import amonet_trona as trona_method

        if slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                trona_method.ROM_ASSET,
                trona_method.ROM_TAG,
                "LineageOS 24.0 for trona",
                trona_method.LINEAGE_PAGE,
            )
        elif slot.key == "recovery":
            source = downloads.github_source(
                "amazon-oss/releases",
                trona_method.RECOVERY_ASSET,
                trona_method.ROM_TAG,
                "LineageOS recovery for trona",
            )
            if source is not None:
                asset = downloads.Asset(
                    filename=os.path.basename(source.url),
                    label="LineageOS recovery for trona",
                    sources=[source],
                    page=trona_method.LINEAGE_PAGE,
                    magic="",
                )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/17.0.0-arm64",
                trona_method.GAPPS_PATTERN,
                "",
                "MindTheGapps 17 (arm64)",
                trona_method.GAPPS_PAGE,
            )
        elif slot.key == "magisk":
            asset = trona_method.MAGISK_ASSET
    elif device.codename == "biscuit":
        if slot.key == "pmos_backup":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "amazon-biscuit-backup.zip",
                "v",
                "amazon-biscuit-backup",
                PMOS_PAGE,
            )
        elif slot.key == "pmos":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "pmos-amazon-biscuit-*.zip",
                "v",
                "pmos-amazon-biscuit",
                PMOS_PAGE,
            )
        elif slot.key == "pmos_stock":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "amazon-biscuit-stock-restore.zip",
                "v",
                "amazon-biscuit-stock-restore",
                PMOS_PAGE,
            )

    if asset is None:
        raise Stop(
            "Rebirth could not work out where to download %s." % slot.label,
            "Open %s and pick the file by hand." % (slot.page or "the project page"),
        )
    os.makedirs(workdir, exist_ok=True)
    return downloads.download(
        asset,
        os.path.join(workdir, asset.filename),
        emit=emit or ui.info,
        cancel=cancel,
    )
