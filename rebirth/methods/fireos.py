"""Fire tablets and Fire TV - the no-root tune-up.

Current Fire OS has no public bootloader unlock for tablets, and no universal
root for Fire TV. What is possible over the cable is what Fire Toolbox and
Fire-Tools do: install Google Play on a tablet, register it with Google, prove
an install/update works, disable telemetry and ads, block the OTA packages, and
keep everything reversible. Fire OS 6 needs the legacy Android 7.1 Google pair;
Fire OS 7/8 use the frameworks in Fire-Tools.

This module only orchestrates adb. It downloads the Fire-Tools release to get
the Google APK set from upstream instead of repackaging it, and it never
uninstalls an Amazon package: `pm disable-user` is undone by the Restore target.
The debloat is transactional. It snapshots enabled packages, the HOME launcher
and the OTA package state to the workspace before its first write, checks HOME
after every small batch, and re-enables everything it changed if the device
stops responding.

Nothing here is a bootloader unlock. The 2nd generation Fire TV Stick 4K family
(karat/mantra/mantra_plus) has its own entry and module, amonet_karat; this
module is the no-root path for every other Fire tablet and Fire TV.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import time
import zipfile
from typing import Any, Dict, List, Optional, Set, Tuple

from .. import detect, downloads, ui
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from ..state import clean_serial

FIRETOOLBOX = "https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v45-0.3889604"
FIRETOOLS = "https://github.com/mrhaydendp/Fire-Tools"
FIRETOOLS_PAGE = FIRETOOLS + "/releases"
FTV_UNLOCK = "https://ftvdb.com/blog/2026-08-20-fire-tv-stick-4k-bootloader-unlock-twrp"
PLAY_GUIDE = "https://liliputing.com/hack-your-amazon-fire-tablet-with-fire-toolbox-v10"
TV_TWEAK = "https://github.com/26zl/tv-tweak"
DEBLOAT_TV_PAGE = "https://github.com/jannikloehr/debloatfiretv"

# Fire OS 6 is Android 7.1 and needs the legacy Google account/framework pair.
# Fire-Tools only ships Framework 9 and 10, so these two files are fetched from
# their APKMirror release pages and pinned to the bytes tested here.
CERTIFY_PAGE = "https://www.google.com/android/uncertified/"
CERTIFY_HELP = "https://support.google.com/googleplay/answer/7165974"
ACCOUNT_PAGE = (
    "https://www.apkmirror.com/apk/google-inc/google-account-manager/"
    "google-account-manager-7-1-2-release/"
    "google-account-manager-7-1-2-android-apk-download/"
)
FRAMEWORK_7_PAGE = (
    "https://www.apkmirror.com/apk/google-inc/google-services-framework/"
    "google-services-framework-7-1-2-release/"
    "google-services-framework-7-1-2-android-apk-download/"
)
ACCOUNT_SHA = "3324ee2f67d23848ae3d9086f20ada10f2cb0dbb6d202067b918cc4fb4d167be"
FRAMEWORK_7_SHA = "235888bc720c90da208168376553cb0e22304d1c8c7e90e144f2aaf436874428"
PLAY_HEALTH_PACKAGE = "com.google.android.calculator"
PLAY_HEALTH_NAME = "Google Calculator"

# Debloat is applied in small batches. After every batch Rebirth presses HOME
# and checks that the saved launcher is still enabled and foreground. A failure
# rolls the whole transaction back instead of leaving a partially quiet tablet.
DEBLOAT_BATCH_SIZE = 3
DEBLOAT_TRANSACTION = "debloat-transaction.json"
DEBLOAT_SNAPSHOT = "debloat-snapshot.json"
HOME_ACTIVITY = "android.intent.action.MAIN"
HOME_CATEGORY = "android.intent.category.HOME"

# Packages that carry Fire OS updates. Fire OS 7 and 8 protect the first two:
# the shell user gets "Cannot disable a protected package", and only root calls
# go through. The forced updater usually answers to the shell user.
OTA_TABLET = (
    "com.amazon.device.software.ota",
    "com.amazon.device.software.ota.override",
    "com.amazon.kindle.otter.oobe.forced.ota",
    "com.amazon.settings.systemupdates",
)
OTA_TV = (
    "com.amazon.device.software.ota",
    "com.amazon.device.software.ota.override",
    "com.amazon.tv.forcedotaupdater.v2",
    "com.amazon.tv.easyupgrade",
    "com.amazon.settings.systemupdates",
)

# Every Fire TV catalogue codename, including the Stick models whose unlock
# needs Linux. They use the TV package lists and TV instructions; the Fire
# tablets use the tablet ones.
TV_CODENAMES = frozenset({"firetv", "karat", "sheldon", "mantis", "tank"})

# Conservative lists: telemetry, ad IDs, promos. Home, Settings, the Appstore,
# account/login, HDMI inputs and the OTA packages are deliberately not here.
DEBLOAT_TABLET = (
    "com.amazon.client.metrics",
    "com.amazon.client.metrics.api",
    "com.amazon.device.metrics",
    "com.amazon.wirelessmetrics.service",
    "com.amazon.hybridadidservice",
    "com.amazon.advertisingidsettings",
    "com.amazon.minerva.client.api",
    "com.amazon.dp.logger",
    "com.amazon.firespotlight",
    "com.amazon.kindle.kso",
    "com.amazon.device.sale.service",
)
DEBLOAT_TV = (
    "com.amazon.tv.acr",
    "com.amazon.tv.fw.metrics",
    "com.amazon.wirelessmetrics.service",
    "com.amazon.perfcollection",
    "com.amazon.perfc",
    "com.amazon.dp.logger",
    "com.amazon.hybridadidservice",
    "com.amazon.advertisingidsettings",
    "com.amazon.media.recommendations",
    "com.amazon.tv.notificationcenter",
    "com.amazon.shoptv.client",
    "com.amazon.shoptv.firetv.client",
    "com.amazon.ftvads.deeplinking",
)


# --------------------------------------------------------------------------- adb
def _adb() -> str:
    return detect.find_tool("adb") or "adb"


def _run(args: List[str], timeout: int = 30):
    return detect.run([_adb()] + list(args), timeout=timeout)


def _devices() -> List[str]:
    code, out, _err = _run(["devices"], timeout=15)
    found: List[str] = []
    for line in (out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ("device", "recovery"):
            found.append(parts[0])
    return found


def _serial(ctx: Context) -> str:
    serials = _devices()
    if ctx.serial and ctx.serial in serials:
        return ctx.serial
    return serials[0] if serials else ""


def _shell(ctx: Context, *args: str, timeout: int = 30):
    serial = _serial(ctx)
    base = ["-s", serial] if serial else []
    return _run(base + ["shell"] + list(args), timeout=timeout)


def _props(ctx: Context) -> Dict[str, str]:
    code, out, _err = _shell(ctx, "getprop", timeout=20)
    props: Dict[str, str] = {}
    if code != 0:
        return props
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("[") and "]: [" in line and line.endswith("]"):
            name, value = line[1:-1].split("]: [", 1)
            props[name] = value
    return props


def _fire_os_major(props: Dict[str, str]) -> int:
    name = props.get("ro.build.version.name", "")
    digits = "".join(
        char for char in name.split("Fire OS", 1)[-1][:3] if char.isdigit()
    )
    if digits:
        return int(digits[0])
    release = props.get("ro.build.version.release", "")
    try:
        android = int(str(release).split(".", 1)[0])
    except ValueError:
        return 0
    if android >= 11:
        return 8
    if android >= 9:
        return 7
    if android >= 7:
        return 6
    return 5


def _is_tv(props: Dict[str, str]) -> bool:
    text = " ".join(
        props.get(name, "")
        for name in ("ro.build.characteristics", "ro.product.model", "ro.product.device")
    ).lower()
    return "tv" in text


def _installed(ctx: Context) -> Set[str]:
    code, out, _err = _shell(ctx, "pm", "list", "packages", timeout=30)
    packages: Set[str] = set()
    if code != 0:
        return packages
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("package:"):
            packages.add(line.split(":", 1)[1].strip())
    return packages


def _disabled(ctx: Context) -> Set[str]:
    code, out, _err = _shell(ctx, "pm", "list", "packages", "-d", timeout=30)
    packages: Set[str] = set()
    if code != 0:
        return packages
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("package:"):
            packages.add(line.split(":", 1)[1].strip())
    return packages


def _set_package(ctx: Context, package: str, enabled: bool) -> bool:
    verb = "enable" if enabled else "disable-user"
    code, out, err = _shell(ctx, "pm", verb, "--user", "0", package, timeout=30)
    text = ((out or "") + (err or "")).lower()
    if enabled:
        return code == 0 and "enabled" in text
    return code == 0 and "disabled" in text and "cannot disable" not in text


def _ota_packages(device: Device) -> tuple:
    return OTA_TV if device.codename in TV_CODENAMES else OTA_TABLET


def _debloat_packages(device: Device) -> tuple:
    return DEBLOAT_TV if device.codename in TV_CODENAMES else DEBLOAT_TABLET


def _device_workspace(ctx: Context) -> str:
    """Keep transaction files apart when identical models share a workspace."""
    serial = clean_serial(ctx.serial)
    return ctx.path("devices", serial) if serial else ctx.workdir


def _transaction_path(ctx: Context) -> str:
    path = os.path.join(_device_workspace(ctx), DEBLOAT_TRANSACTION)
    legacy = ctx.path(DEBLOAT_TRANSACTION)
    if path != legacy and not os.path.exists(path) and os.path.exists(legacy):
        # A transaction opened by a version before the per-serial layout must
        # still be rolled back rather than silently forgotten.
        return legacy
    return path


def _snapshot_path(ctx: Context) -> str:
    return os.path.join(_device_workspace(ctx), DEBLOAT_SNAPSHOT)


def _read_transaction(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_json(path: str, payload: Dict[str, Any]) -> None:
    """Write a JSON record atomically enough that a crash cannot truncate it."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass


def _save_transaction(ctx: Context, transaction: Dict[str, Any]) -> None:
    try:
        _write_json(_transaction_path(ctx), transaction)
    except (OSError, TypeError, ValueError) as error:
        raise Stop(
            "Could not save the debloat snapshot: %s" % error,
            "Rebirth will re-enable anything it already changed. Fix the "
            "workspace permissions or free space, then run this step again.",
        )


def _home_launcher(ctx: Context) -> str:
    """Resolve the activity Fire OS uses for HOME, e.g. package/.Launcher."""
    queries = (
        (
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "--user",
            "0",
            "-a",
            HOME_ACTIVITY,
            "-c",
            HOME_CATEGORY,
        ),
        (
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "-a",
            HOME_ACTIVITY,
            "-c",
            HOME_CATEGORY,
        ),
    )
    for query in queries:
        code, out, _err = _shell(ctx, *query, timeout=20)
        if code != 0:
            continue
        for line in (out or "").splitlines():
            match = re.search(r"([A-Za-z][A-Za-z0-9_.]*)/([A-Za-z0-9_.$]+)", line)
            if not match:
                continue
            package, activity = match.groups()
            if activity.startswith("."):
                activity = package + activity
            return "%s/%s" % (package, activity)
    return ""


def _launcher_package(activity: str) -> str:
    return (activity or "").split("/", 1)[0].strip()


def _foreground_package(ctx: Context) -> str:
    """Read the resumed/focused package, without relying on a screenshot."""
    commands = (
        ("dumpsys", "activity", "activities"),
        ("dumpsys", "window", "windows"),
    )
    markers = ("mResumedActivity", "topResumedActivity", "mFocusedActivity", "mCurrentFocus")
    for command in commands:
        code, out, _err = _shell(ctx, *command, timeout=20)
        if code != 0:
            continue
        for line in (out or "").splitlines():
            if not any(marker in line for marker in markers):
                continue
            match = re.search(r"([A-Za-z][A-Za-z0-9_.]*)/[A-Za-z0-9_.$]+", line)
            if match:
                return match.group(1)
    return ""


def _verify_home(ctx: Context, launcher: str) -> Tuple[bool, str]:
    """Press HOME and prove the saved launcher is enabled and in front."""
    package = _launcher_package(launcher)
    if package:
        if package in _disabled(ctx):
            return False, "the launcher package %s is disabled" % package
    code, _out, _err = _shell(ctx, "input", "keyevent", "KEYCODE_HOME", timeout=10)
    if code != 0:
        return False, "the HOME key event failed"
    if not package:
        time.sleep(0.4)
        foreground = _foreground_package(ctx)
        if foreground:
            return True, "HOME opened %s (the launcher activity was not resolved)" % foreground
        return False, "HOME was accepted, but no foreground activity could be read"
    foreground = ""
    for attempt in range(3):
        foreground = _foreground_package(ctx)
        if foreground == package:
            break
        if attempt < 2:
            time.sleep(0.4)
    if foreground == package:
        return True, "%s is still the foreground launcher" % package
    if foreground:
        return False, "HOME opened %s instead of %s" % (foreground, package)
    current = _home_launcher(ctx)
    if current and _launcher_package(current) == package:
        return True, "%s is still the resolved launcher" % package
    return False, "the foreground activity could not be read after HOME"


def _snapshot_debloat(ctx: Context) -> Dict[str, Any]:
    """Capture enabled packages, launcher and OTA state before any write."""
    installed = _installed(ctx)
    disabled = _disabled(ctx)
    enabled = installed - disabled
    launcher = _home_launcher(ctx)
    launcher_package = _launcher_package(launcher)
    ota = {
        package: {
            "installed": package in installed,
            "enabled": package in installed and package not in disabled,
        }
        for package in _ota_packages(ctx.device)
    }
    serial = str(ctx.serial or _serial(ctx) or "")
    return {
        "version": 1,
        "status": "open",
        "device": ctx.device.codename,
        "serial": serial,
        "plan": ctx.option.id,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "launcher": {
            "activity": launcher,
            "package": launcher_package,
            "enabled": bool(launcher_package and launcher_package in enabled),
        },
        "enabled": sorted(enabled),
        "ota": ota,
        "changed": {},
    }


def _same_transaction(transaction: Dict[str, Any], ctx: Context) -> bool:
    if str(transaction.get("device") or "") != ctx.device.codename:
        return False
    saved = str(transaction.get("serial") or "")
    current = str(ctx.serial or _serial(ctx) or "")
    return not saved or not current or saved == current


def _begin_transaction(ctx: Context) -> Dict[str, Any]:
    """Load this run's snapshot or take a fresh one before the first change."""
    path = _transaction_path(ctx)
    existing = _read_transaction(path)
    if existing is not None:
        status = str(existing.get("status") or "")
        if status == "open" and ctx.extra.get("debloat_transaction") == path:
            if _same_transaction(existing, ctx):
                return existing
        if status in ("open", "rollback_incomplete"):
            if not _same_transaction(existing, ctx):
                raise Stop(
                    "An unfinished debloat transaction belongs to a different Fire device.",
                    "Reconnect that device, or remove %s after checking that it "
                    "is not needed." % path,
                )
            ui.warning(
                "A previous debloat did not finish. Re-enabling its packages before "
                "taking a fresh snapshot."
            )
            restored, failed = _rollback_transaction(
                ctx, existing, "a previous debloat run did not finish"
            )
            if failed:
                raise Stop(
                    "The previous debloat could not be rolled back: %s." % ", ".join(failed),
                    "Reconnect the device and run the Restore target, or use the "
                    "snapshot at %s." % _snapshot_path(ctx),
                )
            ui.ok("Previous debloat rolled back (%d packages)." % len(restored))
        elif status in ("committed", "rolled_back"):
            try:
                os.remove(path)
            except OSError:
                pass
        else:
            try:
                os.remove(path)
            except OSError:
                pass

    transaction = _snapshot_debloat(ctx)
    _save_transaction(ctx, transaction)
    ctx.extra["debloat_transaction"] = path
    ui.ok(
        "Snapshot saved: %d enabled packages, launcher %s, %d update packages."
        % (
            len(transaction["enabled"]),
            transaction["launcher"]["package"] or "not resolved",
            len(transaction["ota"]),
        )
    )
    return transaction


def _forget_ota_step(ctx: Context, transaction: Dict[str, Any]) -> None:
    """Do not let a rolled-back step stay marked complete in the journal."""
    changed = transaction.get("changed")
    if not isinstance(changed, dict):
        return
    if not any(package in changed for package in _ota_packages(ctx.device)):
        return
    option = str(transaction.get("plan") or ctx.option.id)
    try:
        ctx.journal.unmark(option, "fire-ota")
    except Exception as error:  # noqa: BLE001 - a journal warning must not mask rollback
        ui.warning("Could not reopen the update step in the journal: %s" % error)


def _rollback_transaction(
    ctx: Context, transaction: Dict[str, Any], reason: str
) -> Tuple[List[str], List[str]]:
    """Re-enable every package this transaction had started to disable."""
    changed = transaction.get("changed")
    if not isinstance(changed, dict):
        changed = {}
    restored: List[str] = []
    failed: List[str] = []
    for package in sorted(changed):
        if not changed[package]:
            continue
        try:
            if _set_package(ctx, package, True):
                restored.append(package)
            else:
                failed.append(package)
        except Exception:  # noqa: BLE001 - rollback must try every package
            failed.append(package)

    launcher = transaction.get("launcher")
    if changed and isinstance(launcher, dict):
        package = str(launcher.get("package") or "")
        if package and package not in changed and launcher.get("enabled"):
            try:
                if _set_package(ctx, package, True):
                    restored.append(package)
                else:
                    failed.append(package)
            except Exception:  # noqa: BLE001
                failed.append(package)

    _forget_ota_step(ctx, transaction)
    transaction["status"] = "rolled_back" if not failed else "rollback_incomplete"
    transaction["rollback_reason"] = reason
    transaction["restored"] = restored
    transaction["failed"] = failed
    transaction["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        _write_json(_snapshot_path(ctx), transaction)
    except (OSError, TypeError, ValueError) as error:
        ui.warning("Could not save the rollback snapshot: %s" % error)

    if failed:
        try:
            _write_json(_transaction_path(ctx), transaction)
        except (OSError, TypeError, ValueError) as error:
            ui.warning("Could not update the unfinished transaction: %s" % error)
    else:
        try:
            os.remove(_transaction_path(ctx))
        except OSError:
            pass
        ctx.extra.pop("debloat_transaction", None)
    return restored, failed


def _abort_transaction(
    ctx: Context, transaction: Dict[str, Any], error: BaseException
) -> None:
    """Roll back, then turn the failure into an actionable Stop."""
    if isinstance(error, Stop):
        detail = error.message
        hint = error.hint
    else:
        detail = str(error) or error.__class__.__name__
        hint = ""
    try:
        restored, failed = _rollback_transaction(ctx, transaction, detail)
    except Exception as rollback_error:  # noqa: BLE001 - report rollback failure
        raise Stop(
            "Debloat stopped: %s. The automatic rollback also failed: %s"
            % (detail, rollback_error),
            "Reconnect the Fire device and run the Restore target. The snapshot "
            "is at %s." % _snapshot_path(ctx),
        )
    if failed:
        raise Stop(
            "Debloat stopped: %s. Rebirth could not re-enable: %s."
            % (detail, ", ".join(failed)),
            "Reconnect the device, keep it unlocked, and run the Restore target. "
            "The snapshot is at %s." % _snapshot_path(ctx),
        )
    if restored:
        message = (
            "Debloat stopped: %s. Rebirth re-enabled the %d package%s it had "
            "changed." % (detail, len(restored), "" if len(restored) == 1 else "s")
        )
    else:
        message = "Debloat stopped: %s. No package changes had been made." % detail
    raise Stop(
        message,
        hint or "Fix the device, then run the step again. The snapshot is at %s." % _snapshot_path(ctx),
    )


def _apply_batches(ctx: Context, transaction: Dict[str, Any], packages: Tuple[str, ...], label: str) -> Tuple[int, int]:
    """Disable packages in batches; check HOME after every completed batch."""
    enabled_value = transaction.get("enabled")
    enabled = set(enabled_value) if isinstance(enabled_value, list) else set()
    changed = transaction.get("changed")
    if not isinstance(changed, dict):
        changed = {}
        transaction["changed"] = changed
    attempted = 0
    disabled = 0
    batches = [packages[index : index + DEBLOAT_BATCH_SIZE] for index in range(0, len(packages), DEBLOAT_BATCH_SIZE)]
    for number, batch in enumerate(batches, 1):
        active = [package for package in batch if package in enabled and package not in changed]
        if not active:
            continue
        ui.info("%s batch %d: %s" % (label, number, ", ".join(active)))
        for package in active:
            attempted += 1
            # Record the intent before the write: if adb dies mid-command we
            # still know to re-enable it during rollback.
            changed[package] = True
            _save_transaction(ctx, transaction)
            if _set_package(ctx, package, False):
                disabled += 1
                ui.ok("Disabled %s." % package)
            else:
                ui.warning("%s could not be disabled." % package)
        ok, detail = _verify_home(ctx, str((transaction.get("launcher") or {}).get("activity") or ""))
        if not ok:
            raise Stop(
                "The home screen did not come back after the %s batch: %s" % (label, detail),
                "Rebirth is re-enabling the packages it changed before it stops.",
            )
        ui.ok("Home screen still responds after %s batch %d." % (label, number))
    return attempted, disabled


def _check_home_before(ctx: Context, transaction: Dict[str, Any], label: str) -> None:
    ok, detail = _verify_home(ctx, str((transaction.get("launcher") or {}).get("activity") or ""))
    if not ok:
        raise Stop(
            "The home screen is not reachable before %s: %s" % (label, detail),
            "No package has been changed yet. Fix the launcher, then run this step again.",
        )


def _commit_transaction(ctx: Context, transaction: Dict[str, Any]) -> None:
    transaction["status"] = "committed"
    transaction["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        _write_json(_transaction_path(ctx), transaction)
    except (OSError, TypeError, ValueError) as error:
        raise Stop(
            "Could not mark the debloat transaction committed: %s" % error,
            "Rebirth is re-enabling the packages it changed rather than leaving "
            "an unrecorded transaction behind.",
        )
    try:
        _write_json(_snapshot_path(ctx), transaction)
    except (OSError, TypeError, ValueError) as error:
        ui.warning("Could not write the committed debloat snapshot: %s" % error)
    try:
        os.remove(_transaction_path(ctx))
    except OSError:
        pass
    ctx.extra.pop("debloat_transaction", None)
    ui.ok("Debloat committed. Snapshot: %s" % _snapshot_path(ctx))


# --------------------------------------------------------------------------- gates
def gate_fire(ctx: Context) -> Optional[str]:
    if not detect.find_tool("adb"):
        raise Stop(
            "adb is not installed, so nothing can talk to this device.",
            "Install Android platform-tools (winget install Google.PlatformTools), "
            "then run this step again.",
        )
    if not _serial(ctx):
        # A device in fastboot cannot answer adb. Say so instead of telling the
        # person to turn on USB debugging on a screen that is a bootloader.
        try:
            in_fastboot = bool(detect.fastboot_serials(ctx.device.codename))
        except Exception:  # noqa: BLE001 - the normal message still works
            in_fastboot = False
        if in_fastboot:
            raise Stop(
                "%s is in fastboot, not Fire OS." % ctx.device.name,
                "This plan needs Fire OS booted with ADB debugging on. Reboot "
                "the device to Fire OS, or choose an unlock or LineageOS target "
                "that starts from fastboot.",
            )
        raise Stop(
            "No Fire device answers adb.",
            "On the device: Settings > Device Options > Developer Options > USB "
            "debugging (on a Fire TV it is Settings > My Fire TV > Developer "
            "Options > ADB debugging). Accept the computer's RSA prompt, then run "
            "this step again.",
        )
    state = ""
    try:
        adb = detect.find_tool("adb") or "adb"
        code, out, _err = detect.run(
            [adb, "-s", _serial(ctx), "get-state"], timeout=8
        )
        if code == 0:
            state = (out or "").strip()
    except Exception:  # noqa: BLE001 - keep the normal path if adb stalls
        state = ""
    if state == "recovery":
        raise Stop(
            "%s is in recovery, not Fire OS." % ctx.device.name,
            "This plan needs Fire OS booted with ADB debugging on. In TWRP "
            "choose Reboot > System, or choose an unlock or LineageOS target "
            "that starts from recovery.",
        )
    props = _props(ctx)
    if "amazon" not in props.get("ro.product.manufacturer", "").lower():
        raise Stop(
            "The device on adb does not identify itself as an Amazon Fire device.",
            "It reports manufacturer %r. Unplug it and connect the Fire device, or "
            "pick a different device in Rebirth." % props.get("ro.product.manufacturer", ""),
        )
    wants_tv = ctx.device.codename in TV_CODENAMES
    if _is_tv(props) != wants_tv:
        if wants_tv:
            message = "That is a Fire tablet, not a Fire TV."
            hint = "Go back and pick Fire tablet, or connect the Fire TV."
        else:
            message = "That is a Fire TV, not a Fire tablet."
            hint = "Go back and pick Fire TV, or connect the tablet."
        raise Stop(message, hint)
    major = _fire_os_major(props)
    if ctx.option.id == "google-play" and major and major < 6:
        raise Stop(
            "Google Play needs Android 7, and this is Fire OS %d (Android 5.1)."
            % major,
            "Current Google Play Services does not support Android 5.1. The "
            "Debloat target still works on this tablet; pick that instead.",
        )
    if ctx.option.id == "google-play" and major == 6:
        ui.warning(
            "Fire OS 6 is Android 7.1: this plan adds the legacy Google Account "
            "Manager 7.1.2 and Services Framework 7.1.2. Google no longer "
            "guarantees that stack, so the Play health check at the end matters."
        )
    ui.ok(
        "%s, %s, %s"
        % (
            props.get("ro.product.model", "Fire device"),
            props.get("ro.product.device", "unknown"),
            props.get("ro.build.version.name", "Fire OS unknown"),
        )
    )
    return None


def gate_adb(ctx: Context) -> Optional[str]:
    if _serial(ctx):
        ui.ok("adb sees the Fire device.")
        return None
    return (
        "adb cannot see the device yet.\n"
        "Enable ADB debugging, accept the RSA prompt on the screen, and check the "
        "cable (some charge-only cables never enumerate). Then run this step again."
    )


def prepare_connect(ctx: Context) -> None:
    """Find the Fire TV on the network when it is not on USB."""
    if _serial(ctx):
        ui.ok("adb sees the device.")
        return
    if ctx.device.codename not in TV_CODENAMES:
        raise Stop(
            "The tablet is not answering adb.",
            "Use a data cable, unlock the tablet, and accept the RSA prompt. Then "
            "run this step again.",
        )
    address = ui.ask(
        "Fire TV address from Settings > My Fire TV > About > Network "
        "(for example 192.168.1.50)",
        "",
    )
    address = (address or "").strip()
    if not address:
        raise Stop(
            "No address was given.",
            "Find it under Settings > My Fire TV > About > Network, then run this "
            "step again. USB ADB works too on sticks that expose it.",
        )
    if ":" not in address:
        address += ":5555"
    code, out, err = _run(["connect", address], timeout=25)
    text = ((out or "") + (err or "")).lower()
    if "connected" not in text:
        raise Stop(
            "Could not connect to %s." % address,
            "On the Fire TV, turn on Settings > My Fire TV > Developer Options > "
            "ADB debugging and keep the device awake. Confirm the IP is current, "
            "then try again. Output:\n%s" % ((out or err or "").strip()[:400]),
        )
    if not _serial(ctx):
        raise Stop(
            "The connection was reported but no device answers.",
            "Check the TV screen for an authorization prompt, accept it, and run "
            "this step again.",
        )
    ui.ok("Connected to %s." % address)


# --------------------------------------------------------------------------- Google helpers
def _gsf_value(text: str) -> str:
    """Pull the value out of a `content query` row or sqlite output."""
    for line in (text or "").splitlines():
        match = re.search(r"(?:^|\s)value=([^\s]+)", line)
        if not match:
            match = re.search(r"^\s*(?:\d+\|)?\s*([0-9a-fA-F]{6,})\s*$", line)
        if match:
            value = match.group(1).strip().strip('"')
            if value and value.lower() not in ("null", "0"):
                return value
    return ""


def _gsf_row_value(text: str) -> str:
    """Find the android_id row when the whole name,value table is returned."""
    for line in (text or "").splitlines():
        if "android_id" not in line:
            continue
        match = re.search(r"value=([^,\s]+)", line)
        if match:
            value = match.group(1).strip().strip('"')
            if value and value.lower() not in ("null", "0"):
                return value
    return ""


def _gsf_id(ctx: Context) -> str:
    """Read the Google Services Framework ID, without root when possible."""
    for uri in (
        "content://com.google.android.gsf.gservices",
        "content://com.google.android.gms.gservices",
    ):
        code, out, _err = _shell(
            ctx,
            "content",
            "query",
            "--uri",
            uri,
            "--where",
            '"name=\'android_id\'"',
            "--projection",
            "value",
            timeout=25,
        )
        if code == 0:
            value = _gsf_value(out or "")
            if value:
                return value
        # Some builds reject the quoted WHERE but return the full table.
        code, out, _err = _shell(
            ctx,
            "content",
            "query",
            "--uri",
            uri,
            "--projection",
            "name,value",
            timeout=25,
        )
        if code == 0:
            value = _gsf_row_value(out or "")
            if value:
                return value

    # Fire OS is a user build, so sqlite usually fails. It costs nothing to try,
    # and older builds sometimes expose the database to the shell user.
    for path in (
        "/data/data/com.google.android.gsf/databases/gservices.db",
        "/data/data/com.google.android.gms/databases/gservices.db",
        "/data/user/0/com.google.android.gsf/databases/gservices.db",
        "/data/user/0/com.google.android.gms/databases/gservices.db",
    ):
        command = (
            'sqlite3 %s "select value from main where name=\'android_id\';"' % path
        )
        code, out, _err = _shell(ctx, command, timeout=25)
        if code == 0:
            value = _gsf_value(out or "")
            if value:
                return value
    return ""


def _launch_play(ctx: Context, package: str = "") -> bool:
    if package:
        code, _out, _err = _shell(
            ctx,
            "am",
            "start",
            "-a",
            "android.intent.action.VIEW",
            "-d",
            "market://details?id=%s" % package,
            timeout=25,
        )
        if code == 0:
            return True
    code, _out, _err = _shell(
        ctx,
        "monkey",
        "-p",
        "com.android.vending",
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
        timeout=25,
    )
    return code == 0


def _version_name(ctx: Context, package: str) -> str:
    code, out, _err = _shell(ctx, "dumpsys", "package", package, timeout=30)
    if code != 0:
        return ""
    match = re.search(r"versionName=([^\s]+)", out or "")
    return match.group(1) if match else ""


def _fireos6_local(ctx: Context, patterns: Tuple[str, ...]) -> str:
    roots = [
        ctx.workdir,
        os.path.join(os.path.expanduser("~"), "Downloads"),
    ]
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        roots.extend(
            sorted(
                glob.glob(
                    os.path.join(local, "Datastream", "*", "bin", "Google Services")
                )
            )
        )
    for root in roots:
        for pattern in patterns:
            for path in sorted(glob.glob(os.path.join(root, pattern))):
                if os.path.isfile(path):
                    return path
    return ""


def _copy_verified(
    source: str, destination: str, digest: str, label: str
) -> str:
    actual = downloads.sha256(source)
    if actual != digest:
        raise Stop(
            "%s is not the version this plan was tested with." % label,
            "Expected SHA-256 %s, got %s. Delete that file and run this "
            "step again so Rebirth downloads the tested release." % (digest, actual),
        )
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    if os.path.abspath(source) != os.path.abspath(destination):
        shutil.copy2(source, destination)
    return destination


def _fireos6_apk(
    ctx: Context,
    page: str,
    label: str,
    filename: str,
    digest: str,
    patterns: Tuple[str, ...],
) -> str:
    destination = ctx.path("firetools", filename)
    if os.path.isfile(destination):
        if downloads.sha256(destination) == digest:
            ui.ok("Using the already downloaded %s." % filename)
            return destination
        ui.warning("%s does not match the pinned version; downloading it again." % filename)
    found = _fireos6_local(ctx, patterns)
    if found:
        if downloads.sha256(found) == digest:
            ui.ok("Using local %s: %s" % (label, found))
            return _copy_verified(found, destination, digest, label)
        ui.warning(
            "Local %s does not match the pinned release; ignoring it." % found
        )

    try:
        source = downloads.apkmirror_source(page, label, digest)
        asset = downloads.Asset(
            filename=filename,
            label=label,
            sources=[source],
            magic="PK",
        )
        return downloads.download(asset, destination, cancel=ctx.cancel)
    except downloads.Cancelled:
        raise
    except Stop as error:
        raise Stop(
            "Fire OS 6 needs %s, and it could not be downloaded." % label,
            "%s\nCheck the internet connection, then run this step again. "
            "Expected SHA-256: %s" % (error.hint or error.message, digest),
        )


def _play_apk_order(
    major: int,
    framework: str,
    services: str,
    store: str,
    account: str = "",
    framework7: str = "",
) -> List[Tuple[str, str]]:
    if major == 6:
        return [
            (account, "Google Account Manager 7.1.2"),
            (framework7, "Google Services Framework 7.1.2"),
            (services, "Google Play Services"),
            (store, "Google Play Store"),
        ]
    return [
        (framework, "Google Services Framework"),
        (services, "Google Play Services"),
        (store, "Google Play Store"),
    ]


# --------------------------------------------------------------------------- changes
def prepare_ota(ctx: Context) -> None:
    """Start the debloat transaction and apply the update-package batch."""
    transaction = _begin_transaction(ctx)
    try:
        _check_home_before(ctx, transaction, "the update-package batch")
        attempted, disabled = _apply_batches(
            ctx, transaction, _ota_packages(ctx.device), "update"
        )
        if attempted and not disabled:
            ui.warning(
                "Fire OS refused every update package on this build. That is expected "
                "on some Fire TV models: the OTA client is protected. Block updates at "
                "the router instead. The rest of this plan still runs."
            )
        if disabled:
            ui.ok(
                "%d update package%s disabled. The change survives a reboot; Restore "
                "Amazon apps turns them back on." % (disabled, "" if disabled == 1 else "s")
            )
    except BaseException as error:
        _abort_transaction(ctx, transaction, error)


def prepare_debloat(ctx: Context) -> None:
    """Apply update and telemetry batches, then commit or roll back the lot."""
    transaction = _begin_transaction(ctx)
    try:
        _check_home_before(ctx, transaction, "the telemetry batches")
        # If the separate update step was skipped (for example after a rollback
        # reopened it), include those packages in this same transaction. When
        # prepare_ota already did it, the changed map makes this a no-op.
        ota_attempted, ota_disabled = _apply_batches(
            ctx, transaction, _ota_packages(ctx.device), "update"
        )
        if ota_attempted and not ota_disabled:
            ui.warning(
                "Fire OS refused every update package on this build; block "
                "updates at the router instead. The telemetry debloat can continue."
            )
        attempted, disabled = _apply_batches(
            ctx, transaction, _debloat_packages(ctx.device), "debloat"
        )
        if attempted and not disabled:
            raise Stop(
                "None of the telemetry packages could be disabled.",
                "Fire OS may have changed the package names, or the device may be "
                "running a build that protects them. Nothing was uninstalled. Run "
                "`adb shell pm list packages` and compare it with the list in "
                "docs or the Fire-Tools Debloat.txt.",
            )
        _commit_transaction(ctx, transaction)
        if disabled:
            ui.ok(
                "%d package%s disabled. Home, Settings, the Appstore and account login "
                "were left alone." % (disabled, "" if disabled == 1 else "s")
            )
        else:
            ui.info("No telemetry package needed a change on this build.")
    except BaseException as error:
        _abort_transaction(ctx, transaction, error)


def prepare_restore(ctx: Context) -> None:
    installed = _installed(ctx)
    enabled = 0
    for package in _ota_packages(ctx.device) + _debloat_packages(ctx.device):
        if package not in installed:
            continue
        if _set_package(ctx, package, True):
            enabled += 1
            ui.ok("Enabled %s." % package)
        else:
            ui.warning("%s was not disabled, or would not enable." % package)
    ui.ok("%d package%s back on." % (enabled, "" if enabled == 1 else "s"))


# --------------------------------------------------------------------------- files
def _firetools_archive(ctx: Context) -> str:
    for root in (ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")):
        found = sorted(glob.glob(os.path.join(root, "Fire-Tools*.zip")))
        if found:
            ui.ok("Using %s" % os.path.basename(found[0]))
            return found[0]
    source = downloads.github_source(
        "mrhaydendp/Fire-Tools", "Fire-Tools.zip", "", "Fire-Tools"
    )
    if source is None:
        raise Stop(
            "The Fire-Tools release could not be downloaded.",
            "Check the internet connection, then run this step again. Rebirth "
            "downloads the bundle itself.",
        )
    asset = downloads.Asset(
        filename="Fire-Tools.zip",
        label="Fire-Tools (Google APK bundle)",
        sources=[source],
        magic="PK",
    )
    return downloads.download(
        asset, ctx.path("Fire-Tools.zip"), cancel=ctx.cancel
    )


def _extract_gapps(archive_path: str, destination: str) -> List[str]:
    os.makedirs(destination, exist_ok=True)
    written: List[str] = []
    try:
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                name = member.filename.replace("\\", "/")
                if member.is_dir() or "/Gapps/" not in name:
                    continue
                base = os.path.basename(name)
                if not base.lower().endswith((".apk", ".apkm")):
                    continue
                target = os.path.join(destination, base)
                with archive.open(member) as source, open(target, "wb") as handle:
                    shutil.copyfileobj(source, handle)
                written.append(target)
    except (zipfile.BadZipFile, OSError) as error:
        raise Stop(
            "Could not open the Fire-Tools bundle: %s" % error,
            "Delete %s and run this step again so it is downloaded fresh."
            % archive_path,
        )
    if not written:
        raise Stop(
            "The Fire-Tools bundle does not contain its Google APKs.",
            "The release layout changed. Delete %s and run this step again so "
            "Rebirth downloads Fire-Tools.zip fresh." % archive_path,
        )
    return written


def _install_apk(ctx: Context, path: str, label: str) -> None:
    ui.info("Installing %s..." % label)
    if path.lower().endswith(".apkm"):
        split_dir = ctx.path("gapps-split", os.path.basename(path))
        if os.path.isdir(split_dir):
            shutil.rmtree(split_dir, ignore_errors=True)
        os.makedirs(split_dir, exist_ok=True)
        try:
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if member.is_dir() or not member.filename.lower().endswith(".apk"):
                        continue
                    target = os.path.join(split_dir, os.path.basename(member.filename))
                    with archive.open(member) as source, open(target, "wb") as handle:
                        shutil.copyfileobj(source, handle)
        except (zipfile.BadZipFile, OSError) as error:
            raise Stop(
                "Could not unpack %s: %s" % (os.path.basename(path), error),
                "Delete the Fire-Tools.zip and run this step again.",
            )
        apks = sorted(
            glob.glob(os.path.join(split_dir, "*.apk")),
            key=lambda item: (
                not os.path.basename(item).lower().startswith("base."),
                os.path.basename(item).lower(),
            ),
        )
        command = ["install-multiple", "-r", "-g"] + apks
    else:
        command = ["install", "-r", "-g", path]

    code, out, err = _run(command, timeout=900)
    text = ((out or "") + (err or "")).strip()
    if code != 0 or "success" not in text.lower():
        detail = text[-600:] if text else "adb returned no output."
        raise Stop(
            "%s did not install." % label,
            "Nothing was uninstalled. Reboot the tablet, make sure it is unlocked "
            "and still authorized, then run this step again. If it reports an "
            "incompatible version, use Fire Toolbox for that tablet.\n\n%s" % detail,
        )
    ui.ok("%s installed." % label)


def prepare_play(ctx: Context) -> None:
    """Install Google Play from Fire-Tools, plus the Fire OS 6 legacy pair."""
    props = _props(ctx)
    major = _fire_os_major(props)
    if major and major < 6:
        raise Stop(
            "Google Play needs Android 7, and this is Fire OS %d." % major,
            "Use the Debloat target for this tablet; current Google Play "
            "Services does not support Android 5.1.",
        )
    archive_path = _firetools_archive(ctx)
    destination = ctx.path("firetools")
    _extract_gapps(archive_path, destination)

    frameworks = sorted(
        glob.glob(os.path.join(destination, "Google Services Framework *.apk"))
    )
    services = sorted(
        glob.glob(os.path.join(destination, "Google Play Services*.apkm"))
    )
    store = sorted(glob.glob(os.path.join(destination, "Google Play Store*.apkm")))
    if not frameworks or not services or not store:
        raise Stop(
            "The Google APK set in Fire-Tools is incomplete.",
            "Delete %s and run this step again." % archive_path,
        )

    account = ""
    framework7 = ""
    if major == 6:
        account = _fireos6_apk(
            ctx,
            ACCOUNT_PAGE,
            "Google Account Manager 7.1.2",
            "Google Account Manager 7.1.2.apk",
            ACCOUNT_SHA,
            ("Google Account Manager*7.1.2*.apk", "Google Account Manager*.apk"),
        )
        framework7 = _fireos6_apk(
            ctx,
            FRAMEWORK_7_PAGE,
            "Google Services Framework 7.1.2",
            "Google Services Framework 7.1.2.apk",
            FRAMEWORK_7_SHA,
            (
                "Google Services Framework*7.1.2*.apk",
                "Google Services Framework*7*.apk",
                "Google Services Framework*.apk",
            ),
        )
        ui.info("Fire OS 6: using the legacy Android 7.1 Google account and framework.")

    framework = ""
    if major != 6:
        preferred = " 10-" if (major or 8) >= 8 else " 9-"
        framework = next(
            (item for item in frameworks if preferred in os.path.basename(item)),
            frameworks[0],
        )
        ui.info(
            "%s: using %s."
            % (props.get("ro.build.version.name", "Fire OS unknown"), os.path.basename(framework))
        )

    for path, label in _play_apk_order(
        major, framework, services[0], store[0], account, framework7
    ):
        _install_apk(ctx, path, label)
    ui.ok(
        "Google Play is installed. The next step registers the device and then "
        "tests an actual install from the Store."
    )


def prepare_certify(ctx: Context) -> None:
    """Show the GSF ID, open Google's registration page, and reset Play."""
    installed = _installed(ctx)
    if "com.google.android.gsf" not in installed:
        raise Stop(
            "Google Services Framework is missing, so there is no ID to register.",
            "Run the Google Play install step first.",
        )

    # Play Services creates the GSF ID on its first check-in. Opening the Store
    # for a few seconds is the least invasive way to make sure it exists.
    _launch_play(ctx)
    time.sleep(4)
    gsf_id = _gsf_id(ctx)
    if not gsf_id:
        gsf_id = ui.ask(
            "Could not read the GSF ID. Paste the Google Services Framework ID "
            "shown by a Device ID app, or leave blank to stop.",
            "",
        ).strip()
    if not gsf_id:
        raise Stop(
            "Google's registration page needs the GSF ID, and Rebirth could not "
            "read it on this build.",
            "Open Play Store once, sign in, and install a Device ID app from "
            "Fire Toolbox or APKMirror; the GSF value is the long ID, not the "
            "Android ID. Then run this step again and paste it. The registration "
            "page is %s" % CERTIFY_PAGE,
        )

    ui.ok("Google Services Framework ID: %s" % gsf_id)
    ui.info(
        "Open %s, sign in with the same Google account you will use on the "
        "tablet, paste this ID, complete the captcha, and press Register."
        % CERTIFY_PAGE
    )
    opened = downloads.open_page(CERTIFY_PAGE)
    if not opened:
        ui.info("Open this page in a browser yourself: %s" % CERTIFY_PAGE)
    if not ui.confirm(
        "Did Google accept the ID and show the device as registered?", False
    ):
        raise Stop(
            "Certification was not confirmed, so the Play health check was not run.",
            "Register the ID at %s, then run this step again. Registration can "
            "take up to 24 hours to reach Play." % CERTIFY_PAGE,
        )

    ctx.extra["gsf_id"] = gsf_id
    for package in (
        "com.android.vending",
        "com.google.android.gms",
        "com.google.android.gsf",
    ):
        _shell(ctx, "am", "force-stop", package, timeout=20)
    ui.ok(
        "Play Store, Play Services and Services Framework force-stopped so they "
        "pick up the registration. Reboot the tablet if Play still reports the "
        "old status."
    )


def prepare_health(ctx: Context) -> None:
    """Prove Play can install/update an app and report certification honestly."""
    installed = _installed(ctx)
    required = ("com.google.android.gsf", "com.google.android.gms", "com.android.vending")
    missing = [name for name in required if name not in installed]
    if missing:
        raise Stop(
            "These Google packages are missing: %s." % ", ".join(missing),
            "Run the Google Play install step again.",
        )

    _launch_play(ctx, PLAY_HEALTH_PACKAGE)
    ui.info(
        "Play Store is open on %s. Sign in if asked, then install it, or press "
        "Update if it is already installed. Open My apps (or Manage apps & "
        "device) once to confirm the update check also works." % PLAY_HEALTH_NAME
    )
    if not ui.confirm(
        "Did Play Store finish installing or updating %s?" % PLAY_HEALTH_NAME, False
    ):
        raise Stop(
            "The Play install/update test did not finish.",
            "Check Wi-Fi, storage, the Google account, and whether Play says the "
            "device is not certified. Fix that, then run this step again. Nothing "
            "in this step changes the tablet on its own.",
        )

    installed = _installed(ctx)
    if PLAY_HEALTH_PACKAGE not in installed:
        raise Stop(
            "%s is still not installed, so Play did not complete the test." % PLAY_HEALTH_NAME,
            "Open Play Store, finish the install, and run this step again. If it "
            "fails with a certification or compatibility error, the Fire OS "
            "Google stack is not healthy on this build.",
        )

    version = _version_name(ctx, PLAY_HEALTH_PACKAGE)
    ui.ok(
        "%s%s is installed."
        % (PLAY_HEALTH_NAME, " " + version if version else "")
    )
    code, _out, _err = _shell(
        ctx,
        "monkey",
        "-p",
        PLAY_HEALTH_PACKAGE,
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
        timeout=25,
    )
    if code == 0:
        ui.ok("The installed app launched, so the Google stack is usable.")
    else:
        ui.warning("The app installed but did not launch; it may need a first-run screen.")

    certified = ui.confirm(
        "In Play Store > profile > Settings > About, does Play Protect "
        "certification say the device is certified?",
        False,
    )
    if certified:
        ui.ok("Play reports the tablet as Play Protect certified.")
    else:
        ui.warning(
            "Play still reports the tablet as uncertified. The install worked, "
            "but some apps and updates may be unavailable. Registration can take "
            "up to 24 hours; recheck Play Store > Settings > About later."
        )
    ctx.extra["play_health"] = "%s%s" % (
        PLAY_HEALTH_NAME,
        " " + version if version else "",
    )


def prepare_verify(ctx: Context) -> None:
    installed = _installed(ctx)
    if ctx.option.id == "google-play":
        wanted = ["com.google.android.gsf", "com.google.android.gms", "com.android.vending"]
        if _fire_os_major(_props(ctx)) == 6:
            wanted.append("com.google.android.gsf.login")
        missing = [name for name in wanted if name not in installed]
        if missing:
            raise Stop(
                "These Google packages are missing: %s." % ", ".join(missing),
                "Run the Google Play step again. If it keeps failing, use Fire "
                "Toolbox for this tablet and report the adb error.",
            )
        ui.ok("Google Services Framework, Play Services and Play Store are installed.")
    disabled = _disabled(ctx)
    ours = [
        package
        for package in _ota_packages(ctx.device) + _debloat_packages(ctx.device)
        if package in installed and package in disabled
    ]
    if ours:
        ui.ok("%d packages are disabled and reversible with Restore." % len(ours))
    else:
        ui.info("No packages from this plan are currently disabled.")


# --------------------------------------------------------------------------- steps
def _check_step(device: Device) -> Step:
    return Step(
        id="fire-check",
        title="Confirm the model and Fire OS version",
        what="Read the model, build and Fire OS version over adb before changing anything.",
        why=(
            "Package names and the Google APK set differ between Fire OS 6, 7 and "
            "8. Reading the device first is what stops a plan built for one "
            "generation from disabling a package the other generation needs."
        ),
        do="Nothing. Rebirth reads the properties over adb.",
        expect="An Amazon model, a Fire OS version, and the right device family.",
        risk="None. This step only reads.",
        source=FIRETOOLBOX,
        gate=gate_fire,
    )


def _debug_step(device: Device) -> Step:
    if device.codename in TV_CODENAMES:
        do = (
            "On the Fire TV: Settings > My Fire TV > About. Press OK on Device "
            "name seven times to unlock Developer Options. Go back, open Developer "
            "Options, turn on ADB debugging, and note the IP under About > Network."
        )
        expect = "ADB debugging is on and the TV is awake."
    else:
        do = (
            "On the tablet: Settings > Device Options > About. Tap Serial Number "
            "seven times to unlock Developer Options. Go back, open Developer "
            "Options, turn on USB debugging. Plug the cable in and choose Allow on "
            "the RSA prompt."
        )
        expect = "USB debugging is on, the tablet is unlocked, and the PC is authorized."
    return Step(
        id="fire-debug",
        title="Turn on ADB debugging",
        what="Enable Developer Options and the debugging bridge on the device.",
        why=(
            "Everything in this plan is a documented adb command. Without the "
            "debugging switch there is no channel to the device, and no amount of "
            "software on the PC can create one."
        ),
        do=do,
        expect=expect,
        risk="ADB access is powerful. Keep the tablet's RSA prompt set to ask, and do not leave debugging on in a shared house.",
        source=FIRETOOLBOX,
        manual=True,
    )


def _connect_step(device: Device) -> Step:
    if device.codename in TV_CODENAMES:
        return Step(
            id="fire-connect",
            title="Connect to the Fire TV",
            what="Reach the TV over the network (or USB) so adb can see it.",
            why=(
                "A Fire TV Stick usually has no data USB port, so adb goes over "
                "Wi-Fi on port 5555. The address changes with DHCP, which is why "
                "Rebirth asks for the one the TV shows rather than guessing."
            ),
            do="Type the IP from Settings > My Fire TV > About > Network.",
            expect="`adb devices` lists the TV.",
            risk="ADB over Wi-Fi is unencrypted on the local network; turn debugging back off when you are done.",
            source=TV_TWEAK,
            prepare=prepare_connect,
        )
    return Step(
        id="fire-connect",
        title="Confirm adb sees the tablet",
        what="Check the cable, authorization and driver before changing a package.",
        why=(
            "A charge-only cable or a declined RSA prompt is the usual reason a "
            "Fire plan stops halfway. Checking here keeps a package change from "
            "failing for a reason that has nothing to do with it."
        ),
        do="Plug the tablet in, unlock it, and accept the Allow prompt.",
        expect="`adb devices` lists the tablet as `device`, not `unauthorized`.",
        risk="None.",
        source=FIRETOOLBOX,
        gate=gate_adb,
    )


def _ota_step(device: Device) -> Step:
    return Step(
        id="fire-ota",
        title="Block Fire OS updates",
        what="Disable the update packages that can replace the build underneath these changes.",
        why=(
            "An OTA can put back a package this plan disabled, change the Google "
            "APK versions, or close the ADB behavior a tool relies on. Fire OS "
            "protects the OTA client on some Fire TV builds; the step says so "
            "instead of pretending it worked."
        ),
        do=(
            "Nothing. Rebirth snapshots the tablet's enabled packages, launcher and "
            "update state first, then disables the update packages it can and names "
            "the ones it cannot. It checks HOME after this batch."
        ),
        expect=(
            "The OTA packages report disabled and the home screen still responds, "
            "or a clear note that the router has to block updates instead."
        ),
        risk=(
            "A blocked update also means security fixes stop. Turn them back on "
            "with Restore Amazon apps. If HOME stops responding, Rebirth rolls "
            "this batch back automatically."
        ),
        source=TV_TWEAK,
        prepare=prepare_ota,
    )


def _debloat_step(device: Device) -> Step:
    return Step(
        id="fire-debloat",
        title="Disable telemetry and ads",
        what="Disable a short, conservative list of Amazon metrics, ad-ID and promo packages.",
        why=(
            "These are the packages the community lists agree on: they phone home, "
            "serve ads or promotions, and nothing you watch or tap depends on "
            "them. The home screen, Settings, Appstore, account login and HDMI "
            "inputs are deliberately untouched."
        ),
        do=(
            "Nothing. Rebirth applies the packages in batches of three. After each "
            "batch it presses HOME and checks that the saved launcher is still "
            "enabled and in front. Keep the tablet awake and unlocked."
        ),
        expect=(
            "Each package reports disabled and the home screen still responds. If "
            "it does not, Rebirth re-enables every package from this transaction."
        ),
        risk=(
            "Low. Restore Amazon apps re-enables every package this plan touched. "
            "A lost home screen triggers the same automatic re-enable before the "
            "step stops."
        ),
        source=DEBLOAT_TV_PAGE,
        prepare=prepare_debloat,
    )


def _play_step() -> Step:
    return Step(
        id="fire-play",
        title="Install Google Play",
        what="Fetch Fire-Tools' pinned Google APK bundle and install Play Services, Play Store and the matching Services Framework.",
        why=(
            "Fire OS does not ship Google's services. Fire OS 7 uses Framework 9 "
            "and Fire OS 8 uses Framework 10. Fire OS 6 is Android 7.1 and needs "
            "the legacy Account Manager 7.1.2 and Framework 7.1.2 as well; "
            "Fire-Tools does not carry those two, so Rebirth fetches them from "
            "their pinned APKMirror releases. Play Services is installed before "
            "the Store in every case."
        ),
        do=(
            "Nothing. Fire-Tools is about 115 MB; Fire OS 6 adds two small APKs. "
            "The install takes a few minutes."
        ),
        expect="Play Store, Play Services, Services Framework and, on Fire OS 6, Account Manager are listed by `pm list packages`.",
        risk=(
            "Low. If an incompatible Play Services is already installed the "
            "install is refused; nothing is uninstalled. The Fire OS 6 stack is "
            "legacy and Google may stop supporting it."
        ),
        source=FIRETOOLS_PAGE,
        prepare=prepare_play,
    )


def _certify_step() -> Step:
    return Step(
        id="fire-certify",
        title="Register the tablet with Google",
        what=(
            "Read the Google Services Framework ID, open Google's device "
            "registration page, and reset Play so it picks up the registration."
        ),
        why=(
            "A sideloaded Play Store is not Play Protect certified. Google's "
            "official no-root path is to register the GSF ID; without it the "
            "Store can open but refuse installs or updates. Fire OS 6, 7 and 8 "
            "use the same registration, even though the APK set differs."
        ),
        do=(
            "Open the page Rebirth shows, sign in with the Google account you "
            "will use on the tablet, paste the GSF ID, complete the captcha, and "
            "press Register. Then confirm in Rebirth."
        ),
        expect=(
            "Google says the device is registered. Play Store > profile > "
            "Settings > About shows the certification; it can take up to 24 hours."
        ),
        risk=(
            "You sign in to Google in your browser. No account password is given "
            "to Rebirth, and nothing on the tablet is changed except Play's "
            "processes being force-stopped."
        ),
        source=CERTIFY_HELP,
        manual=True,
        prepare=prepare_certify,
    )


def _health_step() -> Step:
    return Step(
        id="fire-health",
        title="Install and update from Play",
        what=(
            "Open a real Play Store listing, install or update Google "
            "Calculator, launch it, and check the certification status."
        ),
        why=(
            "Three package names in `pm list packages` do not prove the Store "
            "works. One actual install/update exercises the account, network, "
            "Play Services, Store and certification path together."
        ),
        do=(
            "Sign in if Play asks, install or update Google Calculator, open "
            "My apps (or Manage apps & device) once, then answer Rebirth's two "
            "questions."
        ),
        expect=(
            "Calculator is installed and launches. If Play still says the tablet "
            "is uncertified, Rebirth warns but keeps the working install."
        ),
        risk=(
            "Installs one small Google app. Nothing Amazon is removed, and the "
            "app can be uninstalled like any other."
        ),
        source=CERTIFY_HELP,
        manual=True,
        prepare=prepare_health,
    )


def _restore_step(device: Device) -> Step:
    return Step(
        id="fire-restore",
        title="Turn Amazon's packages back on",
        what="Re-enable every OTA and telemetry package this plan disables.",
        why=(
            "Reversible is the point of a no-root plan. This is the undo, and it "
            "works after a reboot because the packages were disabled, not "
            "uninstalled."
        ),
        do="Nothing.",
        expect="The packages report enabled and the device behaves as it did before.",
        risk="Updates and telemetry start again.",
        source=TV_TWEAK,
        prepare=prepare_restore,
    )


def _verify_step(device: Device) -> Step:
    return Step(
        id="fire-verify",
        title="Check the result",
        what="Read the package list back and confirm the intended packages are in the intended state.",
        why=(
            "A command that printed Success is not proof that the device kept the "
            "change. Reading `pm list packages` back is. On the Google Play target "
            "it also checks that every required Google package is present, "
            "including Account Manager on Fire OS 6."
        ),
        do="Nothing.",
        expect="Every package this plan changed is in the expected state.",
        risk="None.",
        source=FIRETOOLBOX,
        prepare=prepare_verify,
    )


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    sequence = [
        _debug_step(device),
        _connect_step(device),
        _check_step(device),
    ]
    if option.id == "restore":
        sequence.extend([_restore_step(device), _verify_step(device)])
        return sequence
    sequence.extend([_ota_step(device), _debloat_step(device)])
    if option.id == "google-play":
        sequence.extend([_play_step(), _certify_step(), _health_step()])
    sequence.append(_verify_step(device))
    return sequence
