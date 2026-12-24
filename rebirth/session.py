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
import sys
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import downloads
from . import twrp as twrp_rules
from . import macterminal
from .catalog import Device, FirmwareOption
from .keepawake import keep_awake as keep_awake_guard
from .methods import build_steps
from .methods import magisk as magisk_method
from .methods.checkers import AMONET_PATTERN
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
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"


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
    output: Optional[List[str]] = None,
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

    output collects every captured output line when the caller needs to check
    it, for example to fail a TWRP step that exited 0 after printing an error.
    """
    emit("$ " + pretty_command(command))
    with keep_awake_guard(keep_awake, emit):
        return _run_command(command, cwd, console, emit, title, detached, output)


def _run_command(
    command,
    cwd: Optional[str],
    console: bool,
    emit: Callable[[str], None],
    title: str,
    detached: bool = False,
    output: Optional[List[str]] = None,
) -> int:
    if console and IS_MACOS:
        # A .app has no terminal of its own. Terminal.app runs the interactive
        # script in a visible window; the waiting step polls its exit status.
        try:
            code = macterminal.open_terminal(
                command, cwd=cwd, wait=not detached, title=title
            )
        except macterminal.TerminalWaitError as error:
            raise Stop(
                "The Terminal step did not finish: %s" % error,
                "Check the Terminal window. If it is closed or stuck, close it "
                "and run this step again.",
            )
        except OSError as error:
            raise Stop(
                "Could not open Terminal.app: %s" % error,
                "Install the step's tool, then try this step again.",
            )
        if detached:
            emit(
                "A Terminal window has opened for this step and stays open for "
                "you. Follow it there; this window does not wait for it to close."
            )
            return 0
        emit(
            'Terminal.app is running "%s". Follow it there; this window '
            "carries on as soon as that script ends." % console_title(title)
        )
        return code

    if console:
        try:
            if IS_WINDOWS:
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
                if output is not None:
                    output.append(line)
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
        """Journal one completed step and any detached steps it confirms."""
        ids = (step.id,) + step.confirms
        marked = []
        try:
            for step_id in ids:
                if step_id in self.done:
                    continue
                self.ctx.journal.mark(self.option.id, step_id)
                self.done.add(step_id)
                marked.append(step_id)
        except JournalError as error:
            for step_id in marked:
                self.done.discard(step_id)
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
        captured: List[str] = []
        code = run_command(
            command,
            self.workdir,
            step.console,
            emit,
            title=step.title,
            keep_awake=step.needs_keep_awake,
            detached=step.detached,
            output=captured,
        )
        if code != 0 and step.diagnose is not None:
            # A known failure gets its own explanation before the generic
            # "command exited" error. A broken diagnosis must never hide the
            # real failure, so any error here falls back to the generic path.
            try:
                known = step.diagnose(self.ctx, captured)
            except Exception:  # noqa: BLE001 - keep the real failure visible
                known = None
            if known is not None:
                raise known
        warning = command_failure(step, code)
        if warning:
            emit("[!] " + warning)
        if not step.detached:
            # TWRP and adb sideload often exit 0 after printing an updater
            # error. Fail here before mark_done so the step stays pending.
            problem = twrp_rules.twrp_step_failure(command, captured)
            if problem:
                raise Stop(problem, twrp_rules.TWRP_FAILURE_HINT)
        if step.detached:
            # Launching a console is not proof that the exploit worked. Keep
            # this step pending; the next step's gate confirms it and journals
            # both steps together. A failed exploit is therefore retryable.
            emit(
                "[..] Console opened. Finish the exploit there; this step stays "
                "open until the next step confirms it."
            )
            return False
        self.mark_done(step)
        return False


# --------------------------------------------------------------------------- files
# The file each target needs. Rebirth downloads automatic slots itself; the
# desktop app also accepts a local copy as a fallback.

@dataclass(frozen=True)
class FileSlot:
    key: str
    label: str
    hint: str
    pattern: str
    copy_name: str = ""       # chosen file is copied into the workspace under this name
    filter_name: str = "ZIP archive"
    filter_pattern: str = "*.zip"
    auto: bool = False        # Rebirth downloads it in the step that needs it


def _magisk_slot() -> FileSlot:
    """The one file a Magisk root target needs: the pinned v31.1 APK."""
    return FileSlot(
        key="magisk",
        label="Magisk v31.1 APK",
        hint="Magisk-v31.1.apk from the official GitHub release; it roots the device.",
        pattern=magisk_method.MAGISK_PATTERN,
        filter_name="Android package",
        filter_pattern="*.apk",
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
    from .methods import fire_guide as _fire_guide_mod
    from .methods import fire_unlock as _fire_unlock_mod

    if device.codename in _fire_unlock_mod.PROFILES:
        return _fire_unlock_slots(device, option)
    if device.codename in _fire_guide_mod.PROFILES:
        return _fire_guide_slots(device, option)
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
                auto=True,
            )
        )
        slots.append(
            FileSlot(
                key="gapps",
                label="MindTheGapps 11 (ARM)",
                hint="MindTheGapps-11.0.0-arm-*.zip, the ARM package, not ARM64.",
                pattern="MindTheGapps-11*.zip",
                auto=True,
            )
        )
        slots.append(_magisk_slot())
    elif option.id == "restore-stock":
        slots.append(
            FileSlot(
                key="stock",
                label="Stock checkers OTA",
                hint=(
                    "Newest checkers OTA from FTVDB, saved as .zip; Rebirth "
                    "downloads it and checks its MD5."
                ),
                pattern="update-kindle-checkers-*.zip",
                auto=True,
            )
        )
    return slots


def _trona_slots(option: FirmwareOption) -> List[FileSlot]:
    """The 11th gen HD 10: every file is fetched from its release."""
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
        auto=True,
    )
    magisk_slot = _magisk_slot()
    if option.id == "root":
        return [rom_slot, magisk_slot]

    slots = [
        FileSlot(
            key="ghostlock",
            label="GhostLock trona ZIP",
            hint=(
                "ghostlock-trona-v1.0.1.zip; Rebirth downloads it from the "
                "temporary-root thread and checks its SHA-256."
            ),
            pattern=trona_method.GHOSTLOCK_PATTERN,
            auto=True,
        ),
        FileSlot(
            key="amonet",
            label="amonet-trona ZIP",
            hint=(
                "amonet-trona-v1.2.0.zip; Rebirth downloads it from the unlock "
                "thread and checks its SHA-256."
            ),
            pattern=trona_method.AMONET_PATTERN,
            auto=True,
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
            auto=True,
        ),
        FileSlot(
            key="gapps",
            label="MindTheGapps 17 (arm64)",
            hint="MindTheGapps-17.0.0-arm64-*.zip, the arm64 package for Android 17.",
            pattern=trona_method.GAPPS_PATTERN,
            auto=True,
        ),
        magisk_slot,
    ])
    return slots


def _fire_unlock_slots(device: Device, option: FirmwareOption) -> List[FileSlot]:
    """Fire HD 8 family: unlock ZIPs, plus LineageOS files for onyx."""
    if option.id == "root":
        if device.codename != "onyx":
            return []
        from .methods import onyx_lineage

        return [
            FileSlot(
                key="rom",
                label="LineageOS 24.0 for onyx",
                hint=(
                    "Use the same lineage-24-onyx build that is installed. "
                    "Fetched from amazon-oss/releases when missing."
                ),
                pattern=onyx_lineage.ROM_PATTERN,
                auto=True,
            ),
            _magisk_slot(),
        ]
    if option.id not in ("unlock", "lineageos"):
        return []
    from .methods import fire_unlock

    if option.id == "lineageos" and device.codename != "onyx":
        return []
    profile = fire_unlock.profile_for(device.codename)
    slots: List[FileSlot] = []
    if profile.ghostlock_pattern and option.id == "unlock":
        slots.append(
            FileSlot(
                key="ghostlock",
                label="GhostLock %s ZIP" % device.codename,
                hint=(
                    "%s; Rebirth downloads it and checks its SHA-256."
                    % profile.ghostlock_pattern
                ),
                pattern=profile.ghostlock_pattern,
                auto=bool(profile.ghostlock_url),
            )
        )
    slots.append(
        FileSlot(
            key="amonet",
            label="amonet-%s ZIP" % device.codename,
            hint=(
                "%s; Rebirth downloads it and checks its SHA-256."
                % profile.unlock_pattern
            ),
            pattern=profile.unlock_pattern,
            auto=bool(profile.unlock_url),
        )
    )
    if option.id == "lineageos":
        from .methods import onyx_lineage

        slots.extend(
            [
                FileSlot(
                    key="rom",
                    label="LineageOS 24.0 for onyx",
                    hint=(
                        "Newest onyx build, fetched from amazon-oss/releases."
                    ),
                    pattern=onyx_lineage.ROM_PATTERN,
                    auto=True,
                ),
                FileSlot(
                    key="recovery",
                    label="onyx recovery.img",
                    hint=(
                        "LineageOS recovery for onyx, from the same release "
                        "as the ROM."
                    ),
                    pattern=onyx_lineage.RECOVERY_PATTERN,
                    filter_name="Disk image",
                    filter_pattern="*.img",
                    auto=True,
                ),
                FileSlot(
                    key="gapps",
                    label="MindTheGapps 17 (arm64)",
                    hint=(
                        "MindTheGapps-17.0.0-arm64-*.zip, the arm64 package "
                        "for Android 17."
                    ),
                    pattern=onyx_lineage.GAPPS_PATTERN,
                    auto=True,
                ),
                _magisk_slot(),
            ]
        )
        return slots
    slots.append(_magisk_slot())
    return slots


def _fire_guide_slots(device: Device, option: FirmwareOption) -> List[FileSlot]:
    """Linux-guided Sticks that have a Windows GhostLock prep package."""
    if option.id != "linux-unlock":
        return []
    from .methods import fire_guide

    profile = fire_guide.profile_for(device.codename)
    if not profile.ghostlock_pattern:
        return []
    return [
        FileSlot(
            key="ghostlock",
            label="GhostLock %s ZIP" % device.codename,
            hint=(
                "%s; Rebirth downloads it from the temporary-root thread and "
                "checks its SHA-256." % profile.ghostlock_pattern
            ),
            pattern=profile.ghostlock_pattern,
            auto=bool(profile.ghostlock_url),
        )
    ]


def _show_slots(device: Device, option: FirmwareOption) -> List[FileSlot]:
    """crown and cronos: every file is downloaded and checked."""
    if option.id == "root":
        # Root-only on an existing LineageOS install needs only Magisk.
        return [_magisk_slot()]
    profile = profile_for(device.codename)
    slots = [
        FileSlot(
            key="amonet",
            label="%s ZIP" % profile.amonet,
            hint=(
                "The exploit package; Rebirth downloads it from the XDA thread "
                "and checks its SHA-256."
            ),
            pattern=profile.amonet_pattern,
            auto=bool(profile.amonet_url),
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
                auto=True,
            )
        )
        slots.append(
            FileSlot(
                key="gapps",
                label="MindTheGapps 11 (ARM)",
                hint="MindTheGapps-11.0.0-arm-*.zip, the ARM package, not ARM64.",
                pattern="MindTheGapps-11*.zip",
                auto=True,
            )
        )
        slots.append(_magisk_slot())
    elif option.id == "restore-stock":
        slots.append(
            FileSlot(
                key="stock",
                label="Stock %s OTA" % profile.codename,
                hint=(
                    "Newest %s OTA from FTVDB, saved as .zip; Rebirth downloads "
                    "it and checks its MD5." % profile.codename
                ),
                pattern=profile.ota_pattern,
                auto=True,
            )
        )
    return slots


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
                auto=True,
            ),
            FileSlot(
                key="pmos",
                label="pmos-amazon-biscuit ZIP",
                hint="pmos-amazon-biscuit-vX.Y.zip from the port's releases.",
                pattern="pmos-amazon-biscuit-*.zip",
                auto=True,
            ),
            FileSlot(
                key="fireos",
                label="Fire OS 6 update (.bin)",
                hint=(
                    "Newest biscuit Fire OS 6 update from FTVDB; Rebirth "
                    "downloads it and checks its MD5."
                ),
                pattern="update-kindle-biscuit*.bin",
                filter_name="Fire OS update",
                filter_pattern="*.bin",
                auto=True,
            ),
        ]
    if option.id == "postmarketos-reinstall":
        return [
            FileSlot(
                key="pmos",
                label="pmos-amazon-biscuit ZIP",
                hint="pmos-amazon-biscuit-vX.Y.zip from the port's releases.",
                pattern="pmos-amazon-biscuit-*.zip",
                auto=True,
            ),
        ]
    if option.id == "postmarketos-stock":
        return [
            FileSlot(
                key="pmos_stock",
                label="amazon-biscuit-stock-restore.zip",
                hint="From the same release as the postmarketOS install zip.",
                pattern="amazon-biscuit-stock-restore.zip",
                auto=True,
            ),
            FileSlot(
                key="fireos",
                label="Fire OS 6 update (.bin)",
                hint=(
                    "Newest biscuit Fire OS 6 update from FTVDB, flashed to both "
                    "slots afterwards; Rebirth downloads it and checks its MD5."
                ),
                pattern="update-kindle-biscuit*.bin",
                filter_name="Fire OS update",
                filter_pattern="*.bin",
                auto=True,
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


def _source_asset(
    source: downloads.Source,
    label: str,
    filename: str = "",
    magic: str = "PK",
) -> downloads.Asset:
    """Build one download Asset from an already resolved source."""
    return downloads.Asset(
        filename=filename or downloads.safe_name(source.url, "download.bin"),
        label=label,
        sources=[source],
        magic=magic,
    )


def _url_asset(
    url: str,
    sha256: str,
    label: str,
    filename: str = "",
    magic: str = "PK",
) -> downloads.Asset:
    """Build an Asset for a pinned release URL (XDA attachment)."""
    return _source_asset(
        downloads.Source(url, "XDA", sha256), label, filename, magic
    )


def _github_asset(
    repo: str, pattern: str, tag_prefix: str, label: str
) -> Optional[downloads.Asset]:
    """Wrap a GitHub release asset in the downloader's Asset type."""
    source = downloads.github_source(repo, pattern, tag_prefix, label)
    return _source_asset(source, label) if source is not None else None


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
    from .methods import checkers as checkers_method

    asset: Optional[downloads.Asset] = None
    if slot.key == "magisk":
        asset = magisk_method.MAGISK_ASSET
    elif device.codename == "checkers":
        if slot.key == "amonet":
            asset = checkers_method.AMONET_ASSET
        elif slot.key == "bootroot":
            asset = checkers_method.BOOTROOT_ASSET
        elif slot.key == "stock":
            asset = checkers_method.stock_ota_asset()
        elif slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                "lineage-*-checkers.zip",
                "lineage-18.1-checkers-",
                "LineageOS 18.1 for checkers",
            )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/11.0.0-arm",
                "MindTheGapps-11.0.0-arm-*.zip",
                "",
                "MindTheGapps 11 (ARM)",
            )
    elif device.codename in ("crown", "cronos"):
        profile = profile_for(device.codename)
        if slot.key == "amonet" and profile.amonet_url:
            asset = _url_asset(
                profile.amonet_url,
                profile.amonet_sha256,
                profile.amonet,
                profile.amonet_filename or (profile.amonet + ".zip"),
            )
        elif slot.key == "stock":
            from .methods import show_amonet as show_method

            asset = show_method.stock_ota_asset(profile)
        elif slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                profile.lineage_asset,
                profile.lineage_tag,
                profile.lineage_label,
            )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/11.0.0-arm",
                "MindTheGapps-11.0.0-arm-*.zip",
                "",
                "MindTheGapps 11 (ARM)",
            )
    elif device.codename in (
        "onyx", "raspite", "quartz", "maverick", "sunstone", "tungsten", "kara",
    ):
        from .methods import fire_unlock as unlock_method

        profile = unlock_method.profile_for(device.codename)
        if slot.key == "ghostlock" and profile.ghostlock_url:
            asset = _url_asset(
                profile.ghostlock_url,
                profile.ghostlock_sha256,
                "GhostLock %s" % device.codename,
                profile.ghostlock_filename or slot.pattern.replace("*", ""),
            )
        elif slot.key == "amonet" and profile.unlock_url:
            asset = _url_asset(
                profile.unlock_url,
                profile.unlock_sha256,
                "amonet-%s" % device.codename,
                profile.unlock_filename or slot.pattern.replace("*", ""),
            )
        elif device.codename == "onyx" and slot.key in ("rom", "recovery", "gapps"):
            from .methods import onyx_lineage as onyx_method

            if slot.key == "rom":
                asset = _github_asset(
                    "amazon-oss/releases",
                    onyx_method.ROM_ASSET,
                    onyx_method.ROM_TAG,
                    "LineageOS 24.0 for onyx",
                )
            elif slot.key == "recovery":
                source = downloads.github_source(
                    "amazon-oss/releases",
                    onyx_method.RECOVERY_ASSET,
                    onyx_method.ROM_TAG,
                    "LineageOS recovery for onyx",
                )
                if source is not None:
                    asset = _source_asset(
                        source,
                        "LineageOS recovery for onyx",
                        filename=onyx_method.RECOVERY_FILENAME,
                        magic="",
                    )
            else:
                asset = _github_asset(
                    "MindTheGapps/17.0.0-arm64",
                    onyx_method.GAPPS_PATTERN,
                    "",
                    "MindTheGapps 17 (arm64)",
                )
    elif device.codename in (
        "sheldon", "mantis", "tank", "ford", "austin", "mustang", "ariel",
        "aston", "memphis", "thebes", "giza", "douglas", "suez", "karnak",
        "athena", "cupcake", "brownie", "cannoli", "laser", "bueller",
        "sloane", "needle", "stark", "raven", "gazelle", "thor", "apollo",
    ):
        from .methods import fire_guide as guide_method

        profile = guide_method.profile_for(device.codename)
        if slot.key == "ghostlock" and profile.ghostlock_url:
            asset = _url_asset(
                profile.ghostlock_url,
                profile.ghostlock_sha256,
                "GhostLock %s" % device.codename,
                profile.ghostlock_filename or slot.pattern.replace("*", ""),
            )
    elif device.codename == "trona":
        from .methods import amonet_trona as trona_method

        if slot.key == "ghostlock":
            asset = trona_method.GHOSTLOCK_ASSET
        elif slot.key == "amonet":
            asset = trona_method.AMONET_ASSET
        elif slot.key == "rom":
            asset = _github_asset(
                "amazon-oss/releases",
                trona_method.ROM_ASSET,
                trona_method.ROM_TAG,
                "LineageOS 24.0 for trona",
            )
        elif slot.key == "recovery":
            source = downloads.github_source(
                "amazon-oss/releases",
                trona_method.RECOVERY_ASSET,
                trona_method.ROM_TAG,
                "LineageOS recovery for trona",
            )
            if source is not None:
                asset = _source_asset(
                    source, "LineageOS recovery for trona", magic=""
                )
        elif slot.key == "gapps":
            asset = _github_asset(
                "MindTheGapps/17.0.0-arm64",
                trona_method.GAPPS_PATTERN,
                "",
                "MindTheGapps 17 (arm64)",
            )
    elif device.codename == "biscuit":
        from .methods import biscuit as biscuit_method

        if slot.key == "fireos":
            asset = biscuit_method.fireos_ota_asset()
        elif slot.key == "pmos_backup":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "amazon-biscuit-backup.zip",
                "v",
                "amazon-biscuit-backup",
            )
        elif slot.key == "pmos":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "pmos-amazon-biscuit-*.zip",
                "v",
                "pmos-amazon-biscuit",
            )
        elif slot.key == "pmos_stock":
            asset = _github_asset(
                "liamtw22/pmaports-biscuit",
                "amazon-biscuit-stock-restore.zip",
                "v",
                "amazon-biscuit-stock-restore",
            )

    if asset is None:
        raise Stop(
            "Rebirth could not work out where to download %s." % slot.label,
            "Check the internet connection, then press Download again.",
        )
    os.makedirs(workdir, exist_ok=True)
    return downloads.download(
        asset,
        os.path.join(workdir, asset.filename),
        emit=emit or ui.info,
        cancel=cancel,
    )
