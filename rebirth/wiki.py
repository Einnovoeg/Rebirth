"""Searchable specification wiki helpers.

The desktop app and the CLI share these small pure functions so a search
behaves the same everywhere. They do no I/O and never import tkinter, which
keeps them easy to test and lets the terminal use them on any platform.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence

from .catalog import Device, all_devices, normalise


SUPPORT_LABELS: Dict[str, str] = {
    "method": "METHOD AVAILABLE",
    "guide": "GUIDED (LINUX/MANUAL)",
    "limited": "LEGACY / LIMITED",
    "none": "NO PUBLIC METHOD",
}

SUPPORT_COLORS: Dict[str, str] = {
    "method": "ok",
    "guide": "warn",
    "limited": "warn",
    "none": "bad",
}


def search_devices(
    query: str,
    devices: Optional[Iterable[Device]] = None,
    detected: Optional[Sequence[str]] = None,
) -> List[Device]:
    """Match every word in the query against a device's search text.

    A device matches when each normalised word appears somewhere in its name,
    model, codename, year, specs, method, options or notes. Detected devices
    are kept first so a plugged-in model never hides below the fold.
    """
    pool = list(devices) if devices is not None else all_devices()
    words = [word for word in normalise(query or "").split() if word]
    matched = [
        device
        for device in pool
        if all(word in device.search_text() for word in words)
    ]
    phrase = " ".join(words)

    def score(device: Device) -> tuple:
        """Name and model hits rank above notes/method mentions."""
        name = normalise(device.name)
        model = normalise(device.model)
        ids = normalise(device.codename + " " + device.product)
        if phrase and (phrase in name or phrase in model):
            rank = 0
        elif phrase and phrase in ids:
            rank = 1
        elif all(word in normalise(device.name + " " + device.model) for word in words):
            rank = 1
        else:
            rank = 2
        return (rank, 0 if device.codename in (detected or ()) else 1)

    return sorted(matched, key=score)


def entry_for(device: Device) -> dict:
    """Text fields the wiki detail panel shows for one device."""
    badge = SUPPORT_LABELS.get(device.support, SUPPORT_LABELS["none"])
    return {
        "name": device.name,
        "codename": device.codename,
        "meta": "%s  \u00b7  %d  \u00b7  %s"
        % (device.model, device.year, device.codename),
        "badge": badge,
        "badge_kind": SUPPORT_COLORS.get(device.support, "warn"),
        "specs": device.specs or device.soc,
        "method": device.unlock_short,
        "options": [option.name for option in device.options],
        "detail": device.unlock,
        "firmware": device.firmware_note,
        "notes": " ".join(device.notes[:2]),
        "source_name": device.sources[0][0] if device.sources else "",
        "source_url": device.sources[0][1] if device.sources else "",
        "image": device.image_file,
        "support": device.support,
        "has_method": device.has_method,
    }


def detected_for(item: object, devices: Optional[Iterable[Device]] = None) -> dict:
    """Turn a `detect.Detected` (or GUI info dict) into display fields.

    The function accepts either because the GUI sends plain dicts through its
    message queue while the CLI has the live object.
    """
    if isinstance(item, dict):
        codename = item.get("codename") or item.get("device") or ""
        name = item.get("name") or "USB device"
        kind = item.get("kind") or ""
        mode = item.get("mode") or kind or "unknown"
        serial = item.get("serial") or ""
        build = item.get("build") or ""
        fire_os = item.get("fire_os") or ""
        vid_pid = item.get("vid_pid") or ""
    else:
        device_obj = getattr(item, "device", None)
        codename = device_obj.codename if device_obj is not None else ""
        name = getattr(item, "name", "") or (device_obj.name if device_obj else "USB device")
        kind = getattr(item, "kind", "")
        mode = getattr(item, "mode", "") or kind or "unknown"
        serial = getattr(item, "serial", "") or ""
        build = getattr(item, "build", "") or ""
        fire_os = getattr(item, "fire_os", "") or ""
        vid_pid = getattr(item, "vid_pid", "") or ""
    pool = devices if devices is not None else all_devices()
    device: Optional[Device] = None
    for candidate in pool:
        if candidate.codename == codename:
            device = candidate
            break
    bits = []
    if serial:
        bits.append("serial " + str(serial))
    if build:
        bits.append("build " + str(build))
    if fire_os:
        bits.append(str(fire_os))
    if vid_pid:
        bits.append("USB " + str(vid_pid))
    if device is not None:
        options = [(option.id, option.name) for option in device.options]
        hint = ""
        if kind == "mtp" and device.codename == "kindle":
            hint = (
                "MTP storage device on USB. The Kindle jailbreak plan reads "
                "the firmware from the mounted drive."
            )
    else:
        options = []
        if kind == "mtp":
            hint = (
                "MTP storage device on USB. If this is a Kindle, select "
                "Kindle e-reader in the wiki: the plan reads its firmware "
                "from the mounted drive."
            )
        else:
            hint = (
                "No Amazon catalogue entry matches this USB device. Pick your "
                "device from the list below to see its specs and options."
            )
    return {
        "codename": codename,
        "device": device,
        "title": device.name if device is not None else name,
        "meta": (
            "%s  \u00b7  %d  \u00b7  %s"
            % (device.model, device.year, device.codename)
            if device is not None
            else ""
        ),
        "kind": kind,
        "mode": mode,
        "bits": bits,
        "specs": (device.specs or device.soc) if device is not None else "",
        "badge": SUPPORT_LABELS.get(device.support, "") if device is not None else "",
        "badge_kind": SUPPORT_COLORS.get(device.support, "warn") if device is not None else "warn",
        "options": options,
        "hint": hint,
        "image": device.image_file if device is not None else "",
    }


def text_card(device: Device) -> str:
    """Plain-text wiki card for the terminal."""
    entry = entry_for(device)
    lines = [
        "%s  [%s]" % (entry["name"], entry["badge"]),
        "  Model      %s" % device.model,
        "  Codename   %s (%d)" % (device.codename, device.year),
        "  Specs      %s" % entry["specs"],
        "  Method     %s" % entry["method"],
        "  Options    %s" % "; ".join(entry["options"]),
        "  Firmware   %s" % entry["firmware"],
        "  Detail     %s" % entry["detail"],
    ]
    if device.notes:
        lines.append("  Notes      %s" % " ".join(device.notes))
    if entry["source_url"]:
        lines.append("  Source     %s - %s" % (entry["source_name"], entry["source_url"]))
    return "\n".join(lines)
