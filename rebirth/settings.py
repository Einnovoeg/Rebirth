"""User preferences for the desktop app.

Settings live in ``settings.json`` next to the journal. Every value is checked
on load and on save, so a damaged or hand-edited file falls back to the
default for that key instead of breaking the window. No device serial or
other personal data is stored here.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Dict

from .state import data_dir

THEMES = {
    "dark": "Dark",
    "light": "Light",
    "midnight": "Midnight blue",
    "graphite": "Graphite",
    "contrast": "High contrast",
}

DEFAULTS: Dict[str, object] = {
    "theme": "dark",
    "auto_scan": True,
    "auto_advance": True,
    "reduce_motion": False,
    "hover_tips": True,
    "confirm_close": True,
    "remember_target": True,
}

_BOOL_KEYS = {
    "auto_scan",
    "auto_advance",
    "reduce_motion",
    "hover_tips",
    "confirm_close",
    "remember_target",
}


def settings_path() -> str:
    return os.path.join(data_dir(), "settings.json")


def normalize(values) -> Dict[str, object]:
    """Return a complete, valid copy of `values`."""
    result = dict(DEFAULTS)
    if not isinstance(values, dict):
        return result
    for key in _BOOL_KEYS:
        if isinstance(values.get(key), bool):
            result[key] = values[key]
    theme = values.get("theme")
    if isinstance(theme, str) and theme in THEMES:
        result["theme"] = theme
    return result


def load(path: str = "") -> Dict[str, object]:
    """Read settings; a missing or corrupt file gives the defaults."""
    target = path or settings_path()
    try:
        with open(target, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return normalize(raw)


def save(values: Dict[str, object], path: str = "") -> Dict[str, object]:
    """Write settings safely and return the normalized values."""
    clean = normalize(values)
    target = path or settings_path()
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(clean, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, target)
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
    return clean
