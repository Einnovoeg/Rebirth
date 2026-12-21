"""Helpers for exploit ZIPs from release URLs or local copies.

Rebirth downloads the archive when a release URL is known, then checks it is a
real ZIP, unpacks it safely (no path escapes, size cap), and verifies a marker
file that only the expected package contains. This module keeps that logic in
one place so every Fire unlock plan uses the same checks.
"""

from __future__ import annotations

import os
import shutil
import zipfile
from dataclasses import dataclass
from typing import List, Optional, Tuple
from urllib.parse import urlparse

from .. import downloads, ui
from ..runner import Context, Stop
from ..shellquote import device_name, quote

MAX_UNPACKED = 512 * 1024 * 1024


def safe_unzip(
    archive: zipfile.ZipFile, destination: str, limit: Optional[int] = None
) -> None:
    """Extract every member under `destination`, refusing escapes and zip bombs."""
    cap = MAX_UNPACKED if limit is None else limit
    root = os.path.abspath(destination)
    total = 0
    for member in archive.infolist():
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The archive contains an unsafe path: %s" % member.filename)
        total += member.file_size
        if total > cap:
            raise Stop(
                "The archive unpacks to more than %d MB." % (MAX_UNPACKED // 1048576),
                "That is not one of the packages this plan expects. Delete it and "
                "run this step again so Rebirth downloads the right archive.",
            )
    archive.extractall(destination)
    restore_zip_modes(archive, destination)


def restore_zip_modes(archive: zipfile.ZipFile, destination: str) -> None:
    """Restore the Unix mode bits that zipfile.extractall does not apply.

    Windows ignores execute bits, but macOS and Linux do not: a script or a
    bundled tool unpacked from a ZIP can lose +x and then fail with
    "Permission denied". Only plain files inside `destination` are changed.
    """
    root = os.path.abspath(destination)
    for member in archive.infolist():
        mode = (member.external_attr >> 16) & 0o777
        if not mode or member.is_dir():
            continue
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target == root or not target.startswith(root + os.sep):
            continue
        if not os.path.isfile(target):
            continue
        try:
            os.chmod(target, mode)
        except OSError:
            pass


def find_file(root: str, name: str) -> str:
    """Return the full path of `name` anywhere under `root`, or an empty string."""
    for base, _dirs, files in os.walk(root):
        if name in files:
            return os.path.join(base, name)
    return ""


def is_zip(path: str) -> bool:
    """True when the file starts with a ZIP header, whatever its name."""
    try:
        with open(path, "rb") as handle:
            return handle.read(4) == b"PK\x03\x04"
    except OSError:
        return False


def local_archive(ctx: Context, needles: Tuple[str, ...]) -> str:
    """Find the user's ZIP by name, with or without a .zip suffix.

    XDA attachment downloads keep the attachment URL as the file name, for
    example ``ghostlock-karat-v1-0-4-zip.6386789``: no .zip suffix, hyphens
    instead of dots, a number after a final dot. A name match is not enough, so
    every candidate must also start with a ZIP header; the archive contents are
    checked again after unpacking.
    """
    roots = [ctx.workdir, os.path.join(os.path.expanduser("~"), "Downloads")]
    found: List[Tuple[int, str]] = []
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            lower = name.lower()
            if not all(needle in lower for needle in needles):
                continue
            path = os.path.join(root, name)
            if not os.path.isfile(path) or not is_zip(path):
                continue
            # A real .zip name wins over an extension-less attachment.
            found.append((0 if lower.endswith(".zip") else 1, path))
    if not found:
        return ""
    found.sort()
    return found[0][1]


def _download_package(ctx: Context, package: Package) -> str:
    """Fetch a Package archive from its release URL, then verify the bytes."""
    name = package.filename or (package.folder + ".zip")
    destination = ctx.path(name)
    if os.path.isfile(destination) and is_zip(destination):
        return destination
    sources = []
    for url in package.urls:
        host = urlparse(url).hostname or "release host"
        sources.append(downloads.Source(url, host, package.sha256))
    asset = downloads.Asset(
        filename=name,
        label=package.label,
        sources=sources,
    )
    return downloads.download(asset, destination)


@dataclass(frozen=True)
class Package:
    """One exploit ZIP: how to find it, where to unpack it, how to check it."""

    label: str
    folder: str
    needles: Tuple[str, ...]
    marker: str
    # Automatic download metadata. When `urls` is set, prepare_package fetches
    # the archive itself, so the user never opens a browser or copies a file.
    filename: str = ""
    urls: Tuple[str, ...] = ()
    sha256: str = ""


def prepare_package(
    ctx: Context, package: Package, limit: Optional[int] = None
) -> str:
    """Reuse an unpacked folder, or unpack the user's archive and check it."""
    destination = ctx.path(package.folder)
    if find_file(destination, os.path.basename(package.marker)):
        ui.ok("%s is already unpacked." % package.label)
        return destination
    archive = local_archive(ctx, package.needles)
    if not archive and package.urls:
        archive = _download_package(ctx, package)
    if not archive:
        raise Stop(
            "The %s ZIP could not be found in the workspace or Downloads."
            % package.label,
            "Run this step again. Check the internet connection first: "
            "Rebirth downloads the file itself when a Release URL is known.",
        )
    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        with zipfile.ZipFile(archive) as opened:
            safe_unzip(opened, destination, limit)
    except (OSError, zipfile.BadZipFile) as error:
        raise Stop(
            "Could not unpack %s: %s" % (os.path.basename(archive), error),
            "Delete that file and run this step again so Rebirth downloads it "
            "fresh.",
        )
    if not find_file(destination, os.path.basename(package.marker)):
        raise Stop(
            "The %s archive does not contain %s." % (package.label, package.marker),
            "That is not the release this plan expects. Delete it and run this "
            "step again so Rebirth downloads the current package.",
        )
    ui.ok("%s is unpacked." % package.label)
    return destination


def script_command(folder: str, names: Tuple[str, ...]) -> str:
    """Build the shell string that runs the first script found in `folder`."""
    script = ""
    for name in names:
        script = find_file(folder, name)
        if script:
            break
    if not script:
        raise Stop(
            "The package does not contain %s." % " or ".join(names),
            "Delete the unpacked folder and run the package step again so the "
            "ZIP is checked and extracted clean.",
        )
    directory = os.path.dirname(script)
    name = device_name(script, "script")
    if os.name == "nt":
        return 'cd /d %s && %s' % (quote(directory), name)
    try:
        os.chmod(script, 0o755)
    except OSError:
        pass
    return 'cd %s && ./%s' % (quote(directory), name)
