"""Kindle e-readers - software jailbreaks, routed by firmware.

None of these methods unlock a bootloader. Each installs homebrew and
scriptlets, blocks updates and leaves Amazon's firmware in place. Which method
works is decided by the exact firmware version more than by the model name, and
the public methods overlap:

  SpiderCat     5.16.3 - 5.19.5       a book, sideloaded or downloaded
  Vera          5.17.1 - 5.20.3       browser, then font settings
  WinterBreak2  5.6.1.1 - 5.16.3      wb2.zip, then the Experimental Browser
                (5.16.5 is accepted too)
  Nosebleed     5.16.4 - 5.18.6       two files, then a webpage
                (PW6 and KT6 stop at 5.17.1.0.4)
  Sanctuary     5.16.4 - 5.18.3       browser, then Settings > Help
                (5.16.5 is excluded)
  WinterBreak   5.6.1.1 - 5.18.0.2    the Kindle Store (Mesquito); registered
  SpringBreak   5.18.1 - 5.19.2.0.1   a PC binary and the Store; registered
                (KT4 and PW4 stop at 5.18.1.1.1)
  AdBreak       5.18.1 - 5.18.5.0.1   patched .assets; registered and ad-enabled
                (PW4 and KT4 only 5.18.1)

The order above is kindlemodding.org's wizard order: when several methods fit,
the wizard recommends the first one in its jailbreaks.json, so Rebirth does the
same and its advice matches the wizard's.

Everything before the browser, Store or book step is ordinary file work, which
is what Rebirth automates: fetch the release, unpack it, find the mounted Kindle
and copy the files to the right place. The exploit itself always runs on the
Kindle.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import string
import sys
import tarfile
import zipfile
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .. import downloads, ui
from .packages import restore_zip_modes
from ..catalog import Device, FirmwareOption
from ..runner import Context, Step, Stop
from ..shellquote import quote

WIZARD = "https://kindlemodding.org/jailbreak-wizard.html"
OVERVIEW = "https://kindlemodding.org/jailbreaking/"
NEXT = "https://kindlemodding.org/jailbreaking/whats-next"

WINTERBREAK = "https://github.com/KindleModding/WinterBreak"
WINTERBREAK_PAGE = WINTERBREAK + "/releases"
WINTERBREAK_GUIDE = "https://kindlemodding.org/jailbreaking/WinterBreak/"


@dataclass(frozen=True)
class Rule:
    """One firmware range, optionally only for some models."""

    low: str
    high: str
    models: Tuple[str, ...] = ("all",)
    accepted: Tuple[str, ...] = ()
    denied: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Jailbreak:
    id: str
    name: str
    page: str
    registration: bool = False
    ads: bool = False
    computer: bool = False
    models: Tuple[str, ...] = ()
    rules: Tuple[Rule, ...] = ()
    repo: str = ""
    asset: str = ""
    direct: str = ""
    archive: str = ""          # "zip" | "tar.gz" | "book" | ""
    destination: str = "root"  # "root" | "documents" | "workspace"
    risk: str = ""
    note: str = ""

    @property
    def magic(self) -> str:
        if self.archive == "zip":
            return "PK"
        return ""

    @property
    def covers(self) -> str:
        parts = []
        for rule in self.rules:
            span = "%s to %s" % (rule.low, rule.high)
            if rule.accepted:
                span += " (and %s)" % ", ".join(rule.accepted)
            if rule.denied:
                span += " (except %s)" % ", ".join(rule.denied)
            if rule.models != ("all",):
                span += " on %s" % ", ".join(rule.models)
            parts.append(span)
        return "; ".join(parts)

    @property
    def requirements(self) -> str:
        needs = []
        if self.registration:
            needs.append("a Kindle that can register with Amazon")
        if self.ads:
            needs.append("advertisements showing on the lock screen")
        if self.computer:
            needs.append("a PC and a USB cable")
        return ", ".join(needs) if needs else "no registration and no PC"


JAILBREAKS: Tuple[Jailbreak, ...] = (
    Jailbreak(
        id="spidercat",
        name="SpiderCat",
        page="https://kindlemodding.org/jailbreaking/SpiderCat",
        models=("PW4", "KT4", "KOA3", "PW5", "KT5", "KT6", "PW6", "CS", "KS", "KS2"),
        rules=(Rule("5.16.3", "5.19.5"),),
        direct="https://kindlemodding.org/spidercat/spidercat.azw3",
        asset="spidercat.azw3",
        archive="book",
        destination="documents",
        risk=(
            "Low. The book is inert until it is opened, and the jailbreak only "
            "runs when you open it with Wi-Fi on."
        ),
        note="The book can be sideloaded over USB or downloaded in the Kindle browser.",
    ),
    Jailbreak(
        id="vera",
        name="Véra",
        page="https://kindlemodding.org/jailbreaking/Vera",
        models=("PW5", "KT5", "KT6", "PW6", "CS", "KS", "KS2"),
        rules=(Rule("5.17.1", "5.20.3"),),
        risk=(
            "Low. Rebirth downloads both books and copies them to the Kindle; "
            "they only act when opened with the font settings the guide asks for."
        ),
        note="No files are copied over USB; both books are downloaded on the Kindle.",
    ),
    Jailbreak(
        id="winterbreak2",
        name="WinterBreak2",
        page="https://kindlemodding.org/jailbreaking/WinterBreak2/",
        computer=True,
        models=("PW", "PW2", "KV", "KT2", "PW3", "KOA", "KT3", "KOA2",
                "PW4", "KT4", "KOA3", "PW5", "KT5", "KS"),
        rules=(Rule("5.6.1.1", "5.16.3", accepted=("5.16.5",)),),
        repo="KindleModding/Winterbreak2",
        asset="wb2.zip",
        archive="zip",
        risk=(
            "Low. The copied folder is inert; the exploit runs when the page's "
            "Jailbreak button is pressed."
        ),
        note="Needs Wi-Fi after the files are copied.",
    ),
    Jailbreak(
        id="nosebleed",
        name="Nosebleed",
        page="https://kindlemodding.org/jailbreaking/Nosebleed/",
        computer=True,
        models=("KT5", "PW5", "KOA3", "PW6", "KT6"),
        rules=(
            Rule("5.16.4", "5.18.6", models=("KT5", "PW5", "KOA3")),
            Rule("5.16.4", "5.17.1.0.4", models=("PW6", "KT6")),
        ),
        direct="https://kindlemodding.org/jailbreaking/Nosebleed/nosebleed.zip",
        asset="nosebleed.zip",
        archive="zip",
        risk="Low. The two files are inert until the webpage's button is pressed.",
        note="Needs Wi-Fi when the page is opened.",
    ),
    Jailbreak(
        id="sanctuary",
        name="Sanctuary",
        page="https://kindlemodding.org/jailbreaking/Sanctuary",
        models=("PW4", "KT4", "KOA3", "PW5", "KT5", "KS", "KT6", "PW6", "KS2", "CS"),
        rules=(Rule("5.16.4", "5.18.3", denied=("5.16.5",)),),
        risk=(
            "Low, but it is a browser exploit: the page is plain HTTP and the "
            "Kindle must stay online until the last step."
        ),
        note="Nothing is copied over USB. The page scans ports for up to 20 minutes.",
    ),
    Jailbreak(
        id="winterbreak",
        name="WinterBreak",
        page=WINTERBREAK_GUIDE,
        registration=True,
        computer=True,
        models=("PW", "PW2", "KV", "KT2", "PW3", "KOA", "KT3", "KOA2",
                "PW4", "KT4", "KOA3", "PW5", "KT5", "KS", "KT6", "PW6",
                "KS2", "CS"),
        rules=(Rule("5.6.1.1", "5.18.0.2"),),
        repo="KindleModding/WinterBreak",
        asset="WinterBreak.tar.gz",
        archive="tar.gz",
        risk=(
            "Low, but not zero: a Kindle bricked during beta testing is why the "
            "release notes read the way they do. Do not unplug it while the "
            "jailbreak is running, and keep a copy of your books."
        ),
        note="The only method here that needs the Kindle registered with Amazon.",
    ),
    Jailbreak(
        id="springbreak",
        name="SpringBreak",
        page="https://kindlemodding.org/jailbreaking/SpringBreak",
        registration=True,
        computer=True,
        models=("KT5", "PW5", "KT4", "PW4"),
        rules=(
            Rule("5.18.1", "5.19.2.0.1", models=("KT5", "PW5")),
            Rule("5.18.1", "5.18.1.1.1", models=("KT4", "PW4")),
        ),
        repo="KindleModding/SpringBreak",
        asset="springbreak.zip",
        archive="zip",
        destination="workspace",
        risk=(
            "Medium. The binary fills the Kindle with thousands of nested "
            "folders, and those fillers must be cleaned up or boot takes 15 "
            "minutes or more."
        ),
        note=(
            "Filler files already on the Kindle can make the fill fail: unlike "
            "the other methods, do not fill the storage first."
        ),
    ),
    Jailbreak(
        id="adbreak",
        name="AdBreak",
        page="https://kindlemodding.org/jailbreaking/AdBreak/",
        registration=True,
        ads=True,
        computer=True,
        models=("PW4", "KT4", "KOA3", "PW5", "KT5", "KS", "KT6", "PW6"),
        rules=(
            Rule("5.18.1", "5.18.5.0.1", models=("KOA3", "PW5", "KT5", "KS", "KT6", "PW6")),
            Rule("5.18.1", "5.18.1", models=("PW4", "KT4")),
        ),
        repo="KindleModding/AdBreak",
        asset="adbreak.zip",
        archive="zip",
        destination="workspace",
        risk=(
            "Medium. Rebirth replaces the Kindle's `system/.assets` folder with "
            "the patched copy and keeps the original in the workspace."
        ),
        note="This is the only method that needs ads on the lock screen.",
    ),
    Jailbreak(
        id="shadow",
        name="Shadow",
        page="https://kindlemodding.org/jailbreaking/Shadow",
        computer=True,
        models=("KS", "KS2", "CS", "PW6", "KT6"),
        rules=(Rule("5.19.4", "5.19.6"),),
        repo="KindleModding/Shadow",
        asset="shadow.zip",
        archive="zip",
        destination="workspace",
        risk=(
            "Low to medium. Shadow uses a USB/MTP bug chain; keep the Kindle "
            "connected until the downloaded Shadow tool finishes."
        ),
        note="Released October 2026 by Ava; no registration and no storage fill.",
    ),
)

BY_ID = {jb.id: jb for jb in JAILBREAKS}

_VERSION = re.compile(r"\b(\d{1,2}(?:\.\d{1,2}){1,5})\b")


# ----------------------------------------------------------------------- firmware

def parse_firmware(text: str) -> Optional[str]:
    """The dotted version out of `Kindle 5.18.2 (443455 025)` or plain input."""
    if not text:
        return None
    match = _VERSION.search(text)
    return match.group(1) if match else None


def version_key(version: str) -> Tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())


def compare(left: str, right: str) -> int:
    """1, 0 or -1, treating missing trailing parts as zero (5.18 == 5.18.0)."""
    a, b = version_key(left), version_key(right)
    for index in range(max(len(a), len(b))):
        first = a[index] if index < len(a) else 0
        second = b[index] if index < len(b) else 0
        if first != second:
            return (first > second) - (first < second)
    return 0


def _rule_applies(rule: Rule, firmware: str) -> bool:
    if firmware in rule.denied:
        return False
    if firmware in rule.accepted:
        return True
    return compare(firmware, rule.low) >= 0 and compare(firmware, rule.high) <= 0


def supports(jb: Jailbreak, firmware: str, model: str = "") -> bool:
    """True when this method covers that firmware, for that model if given."""
    if model and model not in jb.models:
        return False
    for rule in jb.rules:
        if rule.models != ("all",) and (not model or model not in rule.models):
            continue
        if _rule_applies(rule, firmware):
            return True
    return False


def candidates(firmware: str, model: str = "") -> List[Jailbreak]:
    """Every method that fits, in the wizard's order."""
    return [jb for jb in JAILBREAKS if supports(jb, firmware, model)]


def route(firmware: str, model: str = "") -> Optional[Jailbreak]:
    """The wizard's first match, or None when none of the eight fits."""
    for jb in JAILBREAKS:
        if supports(jb, firmware, model):
            return jb
    return None


def read_firmware(volume: str) -> Optional[str]:
    """Read the real firmware from `system/version.txt` on the mounted Kindle."""
    path = os.path.join(volume, "system", "version.txt")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return parse_firmware(handle.read())
    except OSError:
        return None


def mounted_firmware() -> Optional[str]:
    volume = find_kindle()
    return read_firmware(volume) if volume else None


# ------------------------------------------------------------------------ files

def _safe_extract(archive: tarfile.TarFile, destination: str) -> None:
    """Unpack a tarball, refusing paths that escape `destination`.

    A symlink or hard link member could point outside the folder even when its
    own name looks safe, so only regular files and directories are accepted.
    Python 3.12+ has the `data` filter, but the project still supports 3.8.
    """
    root = os.path.abspath(destination)
    for member in archive.getmembers():
        if not (member.isfile() or member.isdir()):
            raise Stop(
                "The archive contains a link or special file: %s" % member.name
            )
        target = os.path.abspath(os.path.join(destination, member.name))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The archive contains an unsafe path: %s" % member.name)
    archive.extractall(destination)


def _safe_unzip(archive: zipfile.ZipFile, destination: str) -> None:
    root = os.path.abspath(destination)
    for member in archive.infolist():
        target = os.path.abspath(os.path.join(destination, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise Stop("The archive contains an unsafe path: %s" % member.filename)
    archive.extractall(destination)
    restore_zip_modes(archive, destination)


def _mount_candidates() -> List[str]:
    candidates: List[str] = []
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            candidates.append("%s:\\" % letter)
    elif os.uname().sysname == "Darwin":
        candidates.extend(glob.glob("/Volumes/*"))
    else:
        user = os.environ.get("USER", "")
        for base in ("/media", "/run/media", "/mnt"):
            candidates.extend(glob.glob(os.path.join(base, "*")))
            if user:
                candidates.extend(glob.glob(os.path.join(base, user, "*")))
    return candidates


def find_kindle() -> Optional[str]:
    """The mounted Kindle volume: a root with documents/ and system/."""
    for candidate in _mount_candidates():
        try:
            if not os.path.isdir(candidate):
                continue
            has_documents = os.path.isdir(os.path.join(candidate, "documents"))
            has_system = os.path.isdir(os.path.join(candidate, "system"))
            if has_documents and has_system:
                return candidate
        except OSError:
            continue
    return None


def _remove_pending_updates(volume: str) -> List[str]:
    removed: List[str] = []
    for name in sorted(os.listdir(volume)):
        lower = name.lower()
        candidate = os.path.join(volume, name)
        if not os.path.isfile(candidate):
            continue
        if lower == "update.bin.tmp.partial" or (
            lower.startswith("update") and lower.endswith(".bin")
        ):
            try:
                os.remove(candidate)
                removed.append(name)
            except OSError:
                pass
    return removed


def _copy_tree(source: str, destination: str) -> None:
    for name in os.listdir(source):
        src = os.path.join(source, name)
        dst = os.path.join(destination, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)


def ensure_winterbreak(ctx: Context) -> None:
    """Download and unpack the release once, into the device workspace."""
    destination = ctx.path("winterbreak")
    marker = os.path.join(destination, "apps", "tech.hackerdude.winterbreak", "index.html")
    if os.path.isfile(marker):
        ui.ok("WinterBreak is already unpacked.")
        return
    archive_path = ctx.path("WinterBreak.tar.gz")
    if not os.path.isfile(archive_path):
        found = sorted(glob.glob(os.path.join(ctx.workdir, "WinterBreak*.tar.gz")))
        if found:
            archive_path = found[0]
    if not os.path.isfile(archive_path):
        source = downloads.github_source(
            "KindleModding/WinterBreak", "WinterBreak.tar.gz", "", "WinterBreak"
        )
        if source is None:
            raise Stop(
                "The WinterBreak release could not be downloaded.",
                "Check the internet connection, then run this step again. "
                "Rebirth downloads the archive itself.",
            )
        archive_path = downloads.download(
            downloads.Asset(
                filename="WinterBreak.tar.gz",
                label="WinterBreak",
                sources=[source],
                magic="",  # a gzip stream, not a ZIP
            ),
            ctx.path("WinterBreak.tar.gz"),
            cancel=ctx.cancel,
        )

    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            _safe_extract(archive, destination)
    except (tarfile.TarError, OSError) as error:
        raise Stop(
            "Could not unpack WinterBreak.tar.gz: %s" % error,
            "Delete %s and run this step again." % archive_path,
        )
    if not os.path.isfile(marker):
        raise Stop(
            "The archive does not contain the WinterBreak app.",
            "Delete %s and run this step again so the checked release is fetched."
            % archive_path,
        )
    ui.ok("WinterBreak is unpacked and ready to copy.")


def copy_to_kindle(ctx: Context) -> None:
    """Find the mounted Kindle and copy the unpacked WinterBreak onto its root."""
    ensure_winterbreak(ctx)
    volume = find_kindle()
    if volume is None:
        raise Stop(
            "The Kindle is not mounted as a drive.",
            "Plug the Kindle into this computer with a data cable, unlock it, and "
            "wait for a drive with `documents` and `system` folders to appear. "
            "Then run this step again.",
        )
    source = ctx.path("winterbreak")
    try:
        _copy_tree(source, volume)
    except OSError as error:
        raise Stop(
            "Could not copy WinterBreak to the Kindle: %s" % error,
            "Check that the Kindle is unlocked and still mounted, then run this "
            "step again.",
        )
    removed = _remove_pending_updates(volume)
    ui.ok("Copied WinterBreak to %s" % volume)
    if removed:
        ui.ok("Removed pending update files: %s" % ", ".join(removed))
    ctx.extra["kindle_volume"] = volume


def fetch_release(ctx: Context, jb: Jailbreak) -> str:
    """Download the method's own release, or reuse a copy already in the workspace."""
    archive = ctx.path(jb.asset)
    if not os.path.isfile(archive):
        for candidate in sorted(glob.glob(os.path.join(ctx.workdir, "*"))):
            name = os.path.basename(candidate).lower()
            if os.path.isfile(candidate) and name == jb.asset.lower():
                archive = candidate
                break
    if os.path.isfile(archive):
        return archive
    sources = []
    if jb.repo:
        source = downloads.github_source(jb.repo, jb.asset, "", jb.name)
        if source is not None:
            sources.append(source)
        sources.append(
            downloads.Source(
                "https://github.com/%s/releases/latest/download/%s" % (jb.repo, jb.asset),
                "%s latest release" % jb.name,
            )
        )
    if jb.direct:
        sources.append(downloads.Source(jb.direct, "%s download" % jb.name))
    if not sources:
        raise Stop(
            "%s has no download link in this build." % jb.name,
            "Check for a Rebirth update, then run this step again.",
        )
    return downloads.download(
        downloads.Asset(
            filename=jb.asset,
            label=jb.name,
            sources=sources,
            magic=jb.magic,
        ),
        archive,
        cancel=ctx.cancel,
    )


def unpack_release(ctx: Context, jb: Jailbreak) -> str:
    """Fetch and extract the release; returns the folder the files are in."""
    destination = ctx.path(jb.id)
    if jb.archive == "book":
        fetch_release(ctx, jb)
        return destination
    if jb.archive == "":
        raise Stop("%s is not installed from a file." % jb.name, "Open %s." % jb.page)
    if os.path.isdir(destination) and os.listdir(destination):
        ui.ok("%s is already unpacked." % jb.name)
        return destination
    archive = fetch_release(ctx, jb)
    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    os.makedirs(destination, exist_ok=True)
    try:
        if jb.archive == "zip":
            with zipfile.ZipFile(archive) as opened:
                _safe_unzip(opened, destination)
        else:
            with tarfile.open(archive, "r:gz") as opened:
                _safe_extract(opened, destination)
    except (OSError, tarfile.TarError, zipfile.BadZipFile) as error:
        raise Stop(
            "Could not unpack %s: %s" % (jb.asset, error),
            "Delete %s and run this step again." % archive,
        )
    if not os.listdir(destination):
        raise Stop(
            "The %s archive was empty." % jb.name,
            "Delete it and run this step again so Rebirth downloads it fresh.",
        )
    ui.ok("%s is unpacked and ready to copy." % jb.name)
    return destination


def copy_release(ctx: Context, jb: Jailbreak) -> None:
    """Copy the release to the Kindle root, or to documents/ for a book."""
    volume = find_kindle()
    if volume is None:
        raise Stop(
            "The Kindle is not mounted as a drive.",
            "Plug the Kindle into this computer with a data cable, unlock it, and "
            "wait for a drive with `documents` and `system` folders to appear. "
            "Then run this step again.",
        )
    if jb.archive == "book":
        book = fetch_release(ctx, jb)
        target = os.path.join(volume, "documents", os.path.basename(book))
        try:
            shutil.copy2(book, target)
        except OSError as error:
            raise Stop(
                "Could not copy %s to the Kindle: %s" % (os.path.basename(book), error),
                "Check that the Kindle is unlocked and still mounted, then run this "
                "step again.",
            )
        ui.ok("Copied %s to %s" % (os.path.basename(book), os.path.dirname(target)))
        ctx.extra["kindle_volume"] = volume
        return
    source = unpack_release(ctx, jb)
    try:
        _copy_tree(source, volume)
    except OSError as error:
        raise Stop(
            "Could not copy %s to the Kindle: %s" % (jb.name, error),
            "Check that the Kindle is unlocked and still mounted, then run this "
            "step again.",
        )
    removed = _remove_pending_updates(volume)
    ui.ok("Copied %s to %s" % (jb.name, volume))
    if removed:
        ui.ok("Removed pending update files: %s" % ", ".join(removed))
    ctx.extra["kindle_volume"] = volume


# ------------------------------------------------------------------------ steps

def _check_step(jb: Jailbreak, firmware: str = "") -> Step:
    found = "The mounted Kindle reports %s. " % firmware if firmware else ""
    supported = [item for item in candidates(firmware)] if firmware else []
    ordered = (
        ", ".join("%s (%s)" % (item.name, item.covers) for item in supported)
        if supported
        else "none of the eight fits this firmware"
    )
    return Step(
        id="kindle-check",
        title="Check the model and firmware for %s" % jb.name,
        what=(
            "%s covers firmware %s. %sWhich method fits is decided by the exact "
            "firmware version first, then the model."
            % (jb.name, jb.covers, found)
        ),
        why=(
            "The methods overlap and their ranges are not obvious, so copying "
            "files for the wrong one wastes a step and can leave the Kindle in "
            "a state the right method will not accept. On the device: Settings "
            "> Device Options > Device Info."
        ),
        do=(
            "Read the firmware version and the model. The methods that fit this "
            "firmware, in the order the wizard recommends them: %s. This plan is "
            "for %s; if your model is not %s, stop and use the wizard: %s"
            % (
                ordered,
                jb.name,
                ", ".join(jb.models),
                WIZARD,
            )
        ),
        expect="%s covers your model and firmware. It needs %s." % (jb.name, jb.requirements),
        risk="None yet. This step only reads.",
        source=jb.page,
        manual=True,
        gate=(lambda ctx: _gate_firmware(jb, firmware)) if firmware else None,
        note=(
            "A Kindle can download an update while it sits on Wi-Fi. Do not leave "
            "it connected longer than the jailbreak needs."
        ),
    )


def _gate_firmware(jb: Jailbreak, firmware: str) -> Optional[str]:
    """Refuse an explicit target that does not cover the mounted firmware."""
    if supports(jb, firmware):
        return None
    better = route(firmware)
    hint = ""
    if better is not None:
        hint = " %s covers it; run `rebirth unlock kindle --option %s`." % (
            better.name,
            better.id,
        )
    return "%s does not cover firmware %s.%s" % (jb.name, firmware, hint)


def _files_step(jb: Jailbreak) -> Step:
    return Step(
        id="kindle-files",
        title="Get %s and unpack it" % jb.name,
        what="Download %s from its release and extract it in the workspace." % jb.asset,
        why=(
            "The release is the only thing that is copied to the Kindle. Rebirth "
            "fetches it from the project's own release, unpacks it and checks that "
            "the archive is not empty before the next step relies on it."
        ),
        do="Nothing. A copy already in the workspace is used instead of downloading again.",
        expect="%s unpacked in the workspace." % jb.asset,
        risk="None. Nothing is written to the Kindle yet.",
        source=jb.page,
        prepare=lambda ctx: unpack_release(ctx, jb),
    )


def _book_files_step(jb: Jailbreak) -> Step:
    return Step(
        id="kindle-files",
        title="Download the %s book" % jb.name,
        what="Fetch %s from the project's release." % jb.asset,
        why=(
            "The book is the exploit's carrier. Rebirth downloads the same file "
            "the guide links, then the next step copies it into the Kindle's "
            "documents folder."
        ),
        do="Nothing. A copy already in the workspace is used instead of downloading again.",
        expect="%s in the workspace." % jb.asset,
        risk="None. Nothing is written to the Kindle yet.",
        source=jb.page,
        prepare=lambda ctx: fetch_release(ctx, jb),
    )


def _winterbreak_files_step() -> Step:
    return Step(
        id="kindle-files",
        title="Get WinterBreak and unpack it",
        what="Download the newest WinterBreak.tar.gz from its GitHub release and extract it.",
        why=(
            "The release is the only thing that is copied to the Kindle. Rebirth "
            "fetches it from the project's own release page, unpacks it into the "
            "workspace and checks that the WinterBreak app is inside before the "
            "next step relies on it."
        ),
        do="Nothing. A copy already in the workspace is used instead of downloading again.",
        expect="WinterBreak.tar.gz unpacked, with `apps` and `.active_content_sandbox` inside.",
        risk="None. Nothing is written to the Kindle yet.",
        source=WINTERBREAK_PAGE,
        prepare=ensure_winterbreak,
    )


def _copy_step(jb: Jailbreak) -> Step:
    where = "documents folder" if jb.destination == "documents" else "root"
    return Step(
        id="kindle-copy",
        title="Copy %s to the Kindle's %s" % (jb.name, where),
        what="Plug the Kindle in and copy the release to the %s of its storage." % where,
        why=(
            "The files have to be in the right place before the browser, book or "
            "page is opened: a missing folder is the usual reason a jailbreak "
            "button does nothing."
        ),
        do="Plug the Kindle into this computer and wait for its drive to appear.",
        expect="The release is on the Kindle and any pending update .bin is gone.",
        risk="Low. The Kindle's books are not touched; only pending update files are removed.",
        source=jb.page,
        manual=True,
        prepare=lambda ctx: copy_release(ctx, jb),
    )


def _verify_step(jb: Jailbreak) -> Step:
    return Step(
        id="kindle-verify",
        title="Confirm the jailbreak and clean up",
        what="Check that the Kindle is running normally, then remove leftover update files.",
        why=(
            "A finished %s install blocks OTA updates itself. Any update .bin "
            "that was already in the storage root is separate and should go, or "
            "the Kindle may try to install it later." % jb.name
        ),
        do=(
            "Leave the Kindle alone until the home screen is back. Then plug it in "
            "again and delete any `update*.bin` or `update.bin.tmp.partial` from its "
            "root. Keep the Kindle off Wi-Fi until you have read What's Next: %s"
            % NEXT
        ),
        expect="The Kindle boots normally, homebrew can be installed, and updates stay blocked.",
        risk="None after the restart.",
        source=jb.page,
        manual=True,
        note=(
            "A jailbreak is not an unlock: Amazon's firmware is still there and "
            "the bootloader is still locked. That is expected for a Kindle."
        ),
    )


def _detect_step() -> Step:
    return Step(
        id="kindle-detect",
        title="Let Rebirth read the Kindle's firmware",
        what=(
            "Rebirth routes by firmware, and it reads the real version from "
            "`system/version.txt` on the mounted Kindle. The drive is not there yet."
        ),
        why=(
            "Settings > Device Info can be misread and an old release note is not "
            "the running firmware; `system/version.txt` is. With that number "
            "Rebirth picks the method the wizard would pick, so nothing is copied "
            "for a method that does not fit."
        ),
        do=(
            "Plug the Kindle into this computer with a data cable, unlock it and "
            "wait for its drive to appear. Then run the same command again. If the "
            "drive cannot mount, read the version in Settings > Device Info and "
            "pick the method yourself: %s"
            % ", ".join(
                "%s (%s)" % (jb.name, jb.covers) for jb in JAILBREAKS
            )
        ),
        expect="The Kindle mounts, and the rerun chooses one method and continues.",
        risk="None. Nothing is written.",
        source=WIZARD,
        manual=True,
        prepare=_report_route,
    )


def _no_method_step(firmware: str) -> Step:
    return Step(
        id="kindle-check",
        title="No listed jailbreak covers firmware %s" % firmware,
        what=(
            "The eight methods in this build cover 5.6.1.1 to 5.20.3, with gaps "
            "for older models and for the newest firmware."
        ),
        why=(
            "Running a method outside its range can fail halfway or leave the "
            "Kindle needing a factory reset, so Rebirth stops instead of guessing."
        ),
        do="Open the wizard with the serial number and firmware: %s" % WIZARD,
        expect="A method from the wizard's list, even if it is not one of the eight here.",
        risk="None. Nothing was written.",
        source=WIZARD,
        manual=True,
        prepare=lambda ctx: _stop_no_method(firmware),
    )


def _report_route(ctx: Context) -> None:
    firmware = mounted_firmware()
    if not firmware:
        raise Stop(
            "The Kindle is still not mounted, so its firmware cannot be read.",
            "Connect it, unlock it and wait for the drive, then run the same command "
            "again. Or read the version in Settings > Device Info and choose the "
            "method with `--option`.",
        )
    jb = route(firmware)
    if jb is None:
        raise Stop(
            "No method in this build covers firmware %s." % firmware,
            "Use the wizard: %s" % WIZARD,
        )
    others = [item for item in candidates(firmware) if item.id != jb.id]
    detail = ""
    if others:
        detail = " Also available: %s." % ", ".join(item.name for item in others)
    raise Stop(
        "Firmware %s routes to %s." % (firmware, jb.name),
        "Run the same command again now that the Kindle is mounted, or choose "
        "`--option %s` by hand.%s" % (jb.id, detail),
    )


def _stop_no_method(firmware: str) -> None:
    raise Stop(
        "No jailbreak in this build covers firmware %s." % firmware,
        "Use the wizard with the serial number and firmware: %s" % WIZARD,
    )


# -------------------------------------------------------------------- branches

def _spidercat_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        _book_files_step(jb),
        _copy_step(jb),
        Step(
            id="kindle-book",
            title="Open the SpiderCat book from the library",
            what="The book is the exploit. Opening it runs the jailbreak.",
            why=(
                "The book's page is a web view, and its script needs Wi-Fi while "
                "it runs. The first seconds are blank on purpose; text only starts "
                "after the page has loaded."
            ),
            do=(
                "Eject the Kindle, turn Wi-Fi on, then open SpiderCat from your "
                "library. Wait through the blank page: text flows from the top "
                "when it starts. Ignore any application-error popups."
            ),
            expect='"Restarting Kindle" appears and the Kindle reboots on its own.',
            risk=(
                "Do not hold the power button while the text is running. If nothing "
                "happens after a minute, check Wi-Fi and open the book again."
            ),
            source=jb.page,
            manual=True,
            note=(
                "If the last line reads `abort:no-firm`, the model or firmware is "
                "not actually in range; recheck both before trying again."
            ),
        ),
        _verify_step(jb),
    ]


# Véra's page serves two .azw3 books. The device book name is
# `<model>-<firmware>-jb.azw3` (lower-case), and this table is the model and
# firmware list from https://kindlemodding.org/vera.
VERA_MODELS = {
    "KT5": (
        "5.19.2.0.1", "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5",
        "5.18.4.0.1", "5.18.4", "5.18.3", "5.18.2", "5.18.1",
        "5.17.1.0.3", "5.17.1",
    ),
    "KT6": (
        "5.20.3", "5.20.2.0.1", "5.20.2", "5.20.1.0.2", "5.20.1",
        "5.19.6", "5.19.5", "5.19.4.0.1", "5.19.3.0.2", "5.19.3.0.1",
        "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1",
        "5.18.4", "5.18.3", "5.18.1.5", "5.18.1", "5.17.1.0.4",
        "5.17.1.0.2",
    ),
    "PW5": (
        "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1",
        "5.18.4", "5.18.3", "5.18.2", "5.18.1", "5.17.1.0.3",
        "5.17.1",
    ),
    "PW6": (
        "5.20.3", "5.20.2.0.1", "5.20.2", "5.20.1.0.2", "5.20.1",
        "5.19.6", "5.19.5", "5.19.4.0.1", "5.19.4", "5.19.3.0.1",
        "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1",
        "5.18.4", "5.18.3", "5.18.2", "5.18.1", "5.17.1.0.4",
        "5.17.1.0.2",
    ),
    "CS": (
        "5.20.3", "5.20.2.0.1", "5.20.2", "5.20.1.0.2", "5.20.1",
        "5.19.6", "5.19.5", "5.19.4.0.1", "5.19.4", "5.19.3.0.1",
        "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1",
        "5.18.4", "5.18.3", "5.18.2", "5.18.1",
    ),
    "KS": (
        "5.20.3", "5.20.2.0.1", "5.20.2", "5.20.1.0.2", "5.20.1",
        "5.19.6", "5.19.5", "5.19.4.0.1", "5.19.4", "5.19.3.0.1",
        "5.19.2", "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1",
        "5.18.4", "5.18.3", "5.18.2", "5.18.1", "5.17.3", "5.17.2",
        "5.17.1.0.1",
    ),
    "KS2": (
        "5.20.3", "5.20.2.0.1", "5.20.2", "5.20.1.0.2", "5.20.1",
        "5.19.6", "5.19.5", "5.19.4.0.1", "5.19.3.0.1", "5.19.2",
        "5.18.6", "5.18.5.0.1", "5.18.5", "5.18.4.0.1", "5.18.4",
        "5.18.3", "5.18.2", "5.18.1", "5.17.3",
    ),
}


def _version_key(version: str) -> Tuple[int, ...]:
    return tuple(int(part) if part.isdigit() else 0 for part in version.split("."))


def _vera_book_firmware(model: str, firmware: str) -> str:
    """Exact Véra firmware, or the numerically nearest listed fallback."""
    options = VERA_MODELS[model]
    if firmware in options:
        return firmware
    if not firmware:
        return options[0]
    target = _version_key(firmware)
    width = max(len(target), max(len(_version_key(item)) for item in options))
    padded = target + (0,) * (width - len(target))

    def distance(value: str) -> int:
        key = _version_key(value) + (0,) * (width - len(_version_key(value)))
        return sum(
            abs(a - b) * (10 ** (2 * (width - 1 - index)))
            for index, (a, b) in enumerate(zip(padded, key))
        )

    return min(options, key=distance)


def prepare_vera_books(ctx: Context, jb: Jailbreak, firmware: str) -> str:
    """Download both Véra books and copy them into the Kindle's documents."""
    volume = find_kindle()
    if volume is None:
        raise Stop(
            "The Kindle is not mounted as a drive.",
            "Plug the Kindle into this computer with a data cable, unlock it, and "
            "wait for a drive with `documents` and `system` folders to appear. "
            "Then run this step again.",
        )
    firmware = firmware or read_firmware(volume) or ""
    if not firmware:
        answer = ui.ask(
            "Kindle firmware from Settings > Device Options > Device Info "
            "(for example 5.19.2)"
        )
        firmware = parse_firmware(answer) or (answer or "").strip()
    model = (ctx.extra.get("kindle_model") or "").strip().upper()
    if model not in VERA_MODELS:
        answer = ui.ask(
            "Kindle model code (%s). Settings > Device Options > Device Info "
            "shows the model." % ", ".join(VERA_MODELS),
            "",
        )
        model = (answer or "").strip().upper().split()[0] if (answer or "").strip() else ""
    if model not in VERA_MODELS:
        raise Stop(
            "%r is not a Véra model code." % model,
            "Use one of: %s." % ", ".join(VERA_MODELS),
        )
    ctx.extra["kindle_model"] = model
    chosen = _vera_book_firmware(model, firmware)
    if firmware and chosen != firmware:
        ui.warning(
            "Firmware %s has no Véra book; using the nearest listed book "
            "(%s - %s). It is the documented fallback, but not guaranteed."
            % (firmware, model, chosen)
        )
    font_name = "fontcal.azw3"
    book_name = "%s-%s-jb.azw3" % (model, chosen)
    books = []
    for name in (font_name, book_name):
        url = "https://kindlemodding.org/vera/books/" + name.lower()
        destination = ctx.path(name.lower())
        downloads.download(
            downloads.Asset(
                filename=name.lower(),
                label=name.lower(),
                sources=[downloads.Source(url, "Véra download")],
                magic="",  # .azw3 is not a ZIP
            ),
            destination,
            cancel=ctx.cancel,
        )
        books.append(destination)
    documents = os.path.join(volume, "documents")
    if not os.path.isdir(documents):
        raise Stop(
            "The Kindle has no documents folder.",
            "Unlock the Kindle and plug it in again, then run this step again.",
        )
    for book in books:
        try:
            shutil.copy2(book, os.path.join(documents, os.path.basename(book)))
        except OSError as error:
            raise Stop(
                "Could not copy %s to the Kindle: %s"
                % (os.path.basename(book), error),
                "Check that the Kindle is unlocked and still mounted, then run "
                "this step again.",
            )
    ui.ok("Copied %s and %s to %s" % (font_name, book_name, documents))
    ctx.extra["kindle_volume"] = volume
    return documents


def _vera_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        Step(
            id="kindle-books",
            title="Copy both Véra books to the Kindle",
            what=(
                "Download fontcal.azw3 and the model-specific Véra book " + "and copy both to documents/."
            ),
            why=(
                "Both are needed: the font book carries the payload the Véra book "
                "triggers. Rebirth selects the book for the Kindle's model and "
                "firmware so no browser download is needed."
            ),
            do=(
                "Nothing. If Rebirth asks for the model, enter the code shown in "
                "Settings > Device Options > Device Info (for example PW5). The "
                "rest is downloaded and copied to the Kindle automatically."
            ),
            expect="Both .azw3 books are in the Kindle's documents folder.",
            risk="None. The books are inert until opened.",
            source=jb.page,
            prepare=lambda ctx: prepare_vera_books(ctx, jb, firmware),
        ),
        Step(
            id="kindle-fonts",
            title="Set the font calibration values",
            what="Open Font Calibration and set the values the exploit expects.",
            why=(
                "The payload depends on exact layout values; other settings mean "
                "the trigger never reaches the vulnerable code."
            ),
            do=(
                "Open Font Calibration, tap the top of the page, tap Aa. Font > "
                "Bookerly, Bold 0, Size maximum. Layout (or Spacing) > medium "
                "spacing, or 2 in the spacing slider. Close the book."
            ),
            expect="Bookerly, bold 0, maximum size and medium line spacing are set.",
            risk="None. These are ordinary reading settings.",
            source=jb.page,
            manual=True,
        ),
        Step(
            id="kindle-book",
            title="Open the Véra book",
            what="Opening the Véra book starts the exploit.",
            why=(
                "The book renders text through the same engine the font settings "
                "calibrated, which is what lets the payload run."
            ),
            do=(
                "Open the Véra book from the library and wait. Text should flow "
                "from the top left and then RESTARTING GUI appears. Ignore "
                "application-error popups."
            ),
            expect="The Kindle's interface restarts, and the two books can then be deleted.",
            risk=(
                "If it hangs, hold the power button and reboot; that is documented "
                "as safe at this point."
            ),
            source=jb.page,
            manual=True,
        ),
        _verify_step(jb),
    ]


def _winterbreak2_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        _files_step(jb),
        Step(
            id="kindle-prepare",
            title="Restart the Kindle and turn Wi-Fi on",
            what="Give the Kindle a clean boot, then connect it to Wi-Fi.",
            why=(
                "The page is loaded by the Experimental Browser, so this method "
                "needs the network, unlike WinterBreak's Store cache."
            ),
            do=(
                "Eject the Kindle, restart it (Settings > Device Options > Restart), "
                "then connect it to Wi-Fi."
            ),
            expect="The Kindle has restarted and is on Wi-Fi.",
            risk="None.",
            source=jb.page,
            manual=True,
        ),
        _copy_step(jb),
        Step(
            id="kindle-browser",
            title="Open the WinterBreak2 page and press Jailbreak",
            what="Load https://penguins184.xyz/wb2 in the Experimental Browser.",
            why=(
                "The copied `winterbreak2` folder is what the page detects. The "
                "Jailbreak button starts the exploit and a dialog reports progress."
            ),
            do=(
                "Open the Experimental Browser (Menu > Experimental Browser, or "
                "Settings > Device Options > Advanced), go to "
                "https://penguins184.xyz/wb2 and press Jailbreak."
            ),
            expect="A dialog appears and the jailbreak runs to completion.",
            risk="Do not close the browser or power off while the dialog is working.",
            source=jb.page,
            manual=True,
            note=(
                "If the button does nothing, the `winterbreak2` folder is missing "
                "from the Kindle root; copy it again and reboot."
            ),
        ),
        _verify_step(jb),
    ]


def _nosebleed_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        _files_step(jb),
        _copy_step(jb),
        Step(
            id="kindle-browser",
            title="Open the Nosebleed page and press the button",
            what="Load https://kindlemodding.org/nosb in the Kindle browser.",
            why=(
                "The two copied files are picked up by the page; the button on "
                "Jeff Bezos' forehead starts the exploit."
            ),
            do=(
                "Eject the Kindle, turn Wi-Fi on, open the browser (top right menu) "
                "and go to https://kindlemodding.org/nosb. Press the L on the "
                "forehead. Ignore application-error popups."
            ),
            expect="The exploit runs and the jailbreak completes.",
            risk="Do not power off or close the browser while it runs.",
            source=jb.page,
            manual=True,
        ),
        _verify_step(jb),
    ]


def _sanctuary_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        Step(
            id="kindle-prepare",
            title="Restart the Kindle and open the Web Browser",
            what="A clean boot, Wi-Fi on, then the built-in Web Browser.",
            why=(
                "Sanctuary is delivered entirely through the browser; the Store "
                "cache is not involved, so Wi-Fi must stay on until the Help step."
            ),
            do=(
                "Restart the Kindle and connect it to Wi-Fi. Open the browser with "
                "three dots > Web Browser."
            ),
            expect="The browser is open and online.",
            risk="None.",
            source=jb.page,
            manual=True,
        ),
        Step(
            id="kindle-scroll",
            title="Check the scroll bar, then open the scanning page",
            what=(
                "First load http://sanctuary.skyvincent.com/scroll and compare the "
                "scroll bar, then http://sanctuary.skyvincent.com/."
            ),
            why=(
                "The scroll bar tells the page which rendering path the firmware "
                "uses; the wrong one means this firmware is not supported and "
                "needs a manual update first. The second page scans ports and can "
                "take up to twenty minutes without any interaction."
            ),
            do=(
                "Use http, not https. On the scroll page, if the bar looks like the "
                "right-hand example in the guide, stop: update the firmware first. "
                "Otherwise go to the main page and wait for an ID to appear."
            ),
            expect="An ID appears on the main page.",
            risk="None. The page only reads.",
            source=jb.page,
            manual=True,
        ),
        Step(
            id="kindle-connect",
            title="Type the ID and press Connect",
            what="Enter the ID shown on the page and connect.",
            why=(
                "The page downloads the payload files to the Kindle; the ID is how "
                "it addresses this session."
            ),
            do=(
                "Type the upper ID exactly and press Connect. Wait for Downloads "
                "Done and for the appreg.db, appreg.db.bak and privesc.sh "
                "notifications. Close the browser with the X, but leave Wi-Fi on."
            ),
            expect="Downloads Done appears and the files are on the Kindle.",
            risk="Do not disable Wi-Fi yet; the Help step still needs it.",
            source=jb.page,
            manual=True,
        ),
        Step(
            id="kindle-help",
            title="Trigger the jailbreak from Settings > Help",
            what="Open Settings > Help > Getting Started.",
            why=(
                "The downloaded files replace the Help content; opening Getting "
                "Started runs the privilege escalation."
            ),
            do=(
                "Three dots > Settings > Help > Getting Started. Text appears when "
                "it works. Application errors are expected and can be ignored."
            ),
            expect="The jailbreak text runs and the Kindle is jailbroken.",
            risk="None after the text finishes.",
            source=jb.page,
            manual=True,
        ),
        _verify_step(jb),
    ]


def _winterbreak_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    """The original WinterBreak flow, kept as its own branch."""
    return [
        Step(
            id="kindle-check",
            title="Check the Kindle's model and firmware first",
            what=(
                "WinterBreak covers firmware 5.6.1.1 to 5.18.0.2. On newer "
                "firmware the wizard recommends a different method."
                + (" The mounted Kindle reports %s." % firmware if firmware else "")
            ),
            why=(
                "WinterBreak depends on the exact firmware, not just the model "
                "name. Copying the files for firmware it does not cover wastes a "
                "step, and a newer Kindle needs SpiderCat, Véra, Sanctuary or "
                "SpringBreak instead. The wizard at kindlemodding.org picks from "
                "the serial number and firmware."
            ),
            do=(
                "On the Kindle: Settings > Device Info. Read the firmware version "
                "and the model. If the firmware is above 5.18.0.2, stop and run "
                "`rebirth unlock kindle` with the auto target, or use the wizard: %s"
                % WIZARD
            ),
            expect="Firmware 5.6.1.1 to 5.18.0.2, a registered Kindle, and no important unsynced books.",
            risk="None yet. This step only reads.",
            source=jb.page,
            manual=True,
            note=(
                "A Kindle can download an update while it sits on Wi-Fi. Do not "
                "leave it connected longer than the jailbreak needs."
            ),
        ),
        _winterbreak_files_step(),
        Step(
            id="kindle-prepare",
            title="Turn Airplane Mode on and reboot the Kindle",
            what="Give the Kindle a clean boot with no network before its files are replaced.",
            why=(
                "WinterBreak runs from the Kindle Store cache. A pending OTA or a "
                "store page left open from before the reboot can change what the "
                "Store serves and stop the exploit."
            ),
            do=(
                "On the Kindle: turn Airplane Mode on, then restart it (Settings > "
                "Device Options > Restart, or hold the power button). Leave it asleep "
                "after it boots."
            ),
            expect="Airplane Mode is on and the Kindle has just restarted.",
            risk="None.",
            source=jb.page,
            manual=True,
        ),
        Step(
            id="kindle-copy",
            title="Copy WinterBreak to the Kindle",
            what="Plug the Kindle in and copy the unpacked release to the root of its storage.",
            why=(
                "Every file has to be at the Kindle's root, including the hidden "
                "`.active_content_sandbox` folder: that folder is what makes the "
                "Store load the exploit instead of the normal page. Copying by hand "
                "is where the hidden folder usually gets missed."
            ),
            do="Plug the Kindle into this computer and wait for its drive to appear.",
            expect="The Kindle shows `apps`, `mesquito` and `.active_content_sandbox` at its root.",
            risk="Low. The Kindle's books are not touched; only pending update files are removed.",
            source=jb.page,
            manual=True,
            prepare=copy_to_kindle,
        ),
        Step(
            id="kindle-run",
            title="Run WinterBreak from the Kindle Store",
            what="Open the Store, let it go online when asked, and tap the WinterBreak icon.",
            why=(
                "Mesquito is the Store's app platform. The copied files make it show "
                "WinterBreak as an app; tapping it runs the exploit, which installs "
                "the jailbreak and blocks updates."
            ),
            do=(
                "Eject or safely remove the Kindle, then open the Kindle Store from the "
                "home screen (the cart icon). When it asks to turn off Airplane Mode, "
                "choose Yes. Tap the WinterBreak icon and wait about thirty seconds."
            ),
            expect="Text scrolls on the screen and the Kindle restarts its interface.",
            risk=(
                "Do not unplug the Kindle or hold the power button while it runs. If no "
                "text appears, re-read the guide and try again."
            ),
            source=jb.page,
            manual=True,
        ),
        _verify_step(jb),
    ]


def _springbreak_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        _files_step(jb),
        Step(
            id="kindle-prepare",
            title="Airplane Mode on, restart, then plug the Kindle in",
            what="The binary runs on the PC and fills the mounted Kindle.",
            why=(
                "SpringBreak fills the free space with nested folders so the Store "
                "has to serve the exploit page. It only works on a Kindle the "
                "binary can see as a drive, and only while the screen shows the "
                "plain USB-drive page."
            ),
            do=(
                "Turn Aeroplane Mode on and restart the Kindle. Connect it over USB "
                "and make sure the screen shows no Disconnect button; if it does, "
                "this model or firmware is not supported. On Linux, open and close "
                "the drive once so it mounts."
            ),
            expect="The Kindle shows the plain USB-drive screen and is mounted.",
            risk="None yet.",
            source=jb.page,
            manual=True,
            note=(
                "Do not fill the Kindle with prevent-update files first: unlike the "
                "other methods, leftover filler can make the fill fail."
            ),
        ),
        Step(
            id="kindle-run",
            title="Run the SpringBreak binary and choose the Kindle",
            what="Start springbreak and type the number that matches the mounted Kindle.",
            why=(
                "The binary writes the filler, which is what makes the Store load "
                "the exploit instead of the normal page."
            ),
            do=(
                "The step opens the binary in a console. Choose the Kindle from the "
                "list and let it fill; on Windows this takes considerably longer "
                "than on Linux."
            ),
            expect="The binary reports that the Kindle was filled.",
            risk="Do not unplug the Kindle while it is being filled.",
            source=jb.page,
            console=True,
            command=_springbreak_command,
        ),
        Step(
            id="kindle-store",
            title="Open the Kindle Store and let SpringBreak load",
            what="Unplug the Kindle, open the Store and turn off Aeroplane Mode when asked.",
            why=(
                "The Store is the delivery path; it needs Wi-Fi just long enough to "
                "serve the page."
            ),
            do=(
                "Unplug the Kindle and press the Store icon. Say yes when it offers "
                "to turn off Aeroplane Mode. You can turn Wi-Fi off again as soon as "
                "SpringBreak has loaded."
            ),
            expect="Text appears and the jailbreak completes.",
            risk="Do not power off while the jailbreak text is running.",
            source=jb.page,
            manual=True,
            note=(
                "An 'Application Error' when opening the store is common; unplug "
                "and replug the Kindle once or twice and try again."
            ),
        ),
        Step(
            id="kindle-cleanup",
            title="Run the binary again to clean up the filler",
            what="Reconnect the Kindle and run SpringBreak's cleanup.",
            why=(
                "The filler folders stay on the Kindle and make every later boot "
                "take fifteen minutes or more."
            ),
            do=(
                "Once the home screen and system UI are back, plug the Kindle in "
                "and run the binary again; selecting the Kindle removes the filler."
            ),
            expect="The filler is gone and the free space is back.",
            risk="None. Only SpringBreak's own filler folders are removed.",
            source=jb.page,
            console=True,
            command=_springbreak_command,
        ),
        _verify_step(jb),
    ]


def _springbreak_command(ctx: Context):
    folder = ctx.path("springbreak")
    name = "springbreak.exe" if os.name == "nt" else (
        "springbreak-darwin" if sys.platform == "darwin" else "springbreak-linux"
    )
    path = _find_file(folder, name)
    if not path:
        raise Stop(
            "The SpringBreak binary is not in the unpacked release.",
            "Delete %s and run the files step again." % folder,
        )
    if os.name != "nt":
        try:
            os.chmod(path, 0o755)
        except OSError:
            pass
    return [path]


def _find_file(root: str, name: str) -> str:
    for base, _dirs, files in os.walk(root):
        if name in files:
            return os.path.join(base, name)
    return ""


def _adbreak_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    return [
        _check_step(jb, firmware),
        Step(
            id="kindle-ads",
            title="Let the Kindle download its ads",
            what="AdBreak enters through the lock-screen advertisement, so there has to be one.",
            why=(
                "The exploit runs in the ad viewer. Without a downloaded ad there "
                "is nothing to tap, and enabling ads afterwards needs an account "
                "change, not just a setting."
            ),
            do=(
                "Leave the Kindle connected to Wi-Fi until an advertisement appears "
                "on the lock screen. If none arrive after a while, a factory reset "
                "can help; then open the top-right menu and choose View all ads."
            ),
            expect="An ad is shown on the lock screen and View all ads lists several.",
            risk="None. AdBreak does not disable ads.",
            source=jb.page,
            manual=True,
            note="The ads are the delivery path, not something the jailbreak removes.",
        ),
        _files_step(jb),
        Step(
            id="kindle-assets-out",
            title="Copy the Kindle's .assets folder to the PC",
            what="Take `system/.assets` off the Kindle and keep the original safe.",
            why=(
                "The patched ad page has to go back in exactly that folder, and the "
                "original is the only way back if the patch goes wrong."
            ),
            do=(
                "Turn Aeroplane Mode on. Plug the Kindle in, open its `system` folder "
                "and copy `.assets` into this workspace when asked."
            ),
            expect="`.assets` is copied to the workspace and still on the Kindle.",
            risk="Low. The Kindle copy is not changed by this step.",
            source=jb.page,
            manual=True,
            prepare=_stage_assets,
        ),
        Step(
            id="kindle-patch",
            title="Unpack AdBreak into the copied .assets",
            what="Extract the release into the copied folder and replace every details.html.",
            why=(
                "The ad viewer loads `details.html` from each ad folder; replacing "
                "those files with AdBreak's page is what makes the next ad click "
                "run the exploit."
            ),
            do="Nothing. Rebirth extracts the release and rewrites the copied folder.",
            expect="`jb.sh`, `patchedUks.sqsh` and the replaced details.html files are in the copy.",
            risk="None. Only the copy in the workspace is changed.",
            source=jb.page,
            prepare=_patch_assets,
        ),
        Step(
            id="kindle-assets-back",
            title="Put the patched .assets back on the Kindle",
            what="Replace `system/.assets` on the Kindle with the patched copy.",
            why=(
                "The Kindle has to load the patched page, so the folder has to be "
                "the one on the device, not a copy on the PC."
            ),
            do="Nothing beyond keeping the Kindle connected. The original stays in the workspace.",
            expect="`system/.assets` contains jb.sh and patchedUks.sqsh.",
            risk=(
                "Medium: the folder is replaced. The original copy is kept in the "
                "workspace, and restoring it is just copying it back."
            ),
            source=jb.page,
            confirm="Replace the Kindle's system/.assets folder with the patched copy?",
            prepare=_apply_assets,
        ),
        Step(
            id="kindle-run",
            title="Open an ad and finish the jailbreak",
            what="Tap an ad on the Kindle and close the Bang dialog.",
            why=(
                "The ad viewer is where the replaced page is loaded; Close on the "
                "Bang dialog is what runs the jailbreak script."
            ),
            do=(
                "Eject the Kindle, open View all ads and tap an ad. Click through "
                "the popups until Bang appears, then press Close."
            ),
            expect="The jailbreak script runs. Application errors can be ignored.",
            risk="Do not unplug the Kindle while the script runs.",
            source=jb.page,
            manual=True,
        ),
        _verify_step(jb),
    ]


def _assets_source(ctx: Context) -> str:
    volume = find_kindle()
    if volume is None:
        raise Stop(
            "The Kindle is not mounted as a drive.",
            "Plug it in, unlock it and wait for the drive, then run this step again.",
        )
    source = os.path.join(volume, "system", ".assets")
    if not os.path.isdir(source):
        raise Stop(
            "The Kindle has no `system/.assets` folder.",
            "This Kindle has no ads to exploit. Use a different method or the wizard: %s"
            % WIZARD,
        )
    return source


def _stage_assets(ctx: Context) -> None:
    source = _assets_source(ctx)
    destination = ctx.path("adbreak-assets")
    if os.path.isdir(destination):
        shutil.rmtree(destination, ignore_errors=True)
    try:
        shutil.copytree(source, destination)
    except OSError as error:
        raise Stop(
            "Could not copy the Kindle's .assets folder: %s" % error,
            "Close anything using the drive and run this step again.",
        )
    ui.ok("Copied the Kindle's .assets folder into the workspace.")


def _patch_assets(ctx: Context) -> None:
    destination = ctx.path("adbreak-assets")
    if not os.path.isdir(destination):
        raise Stop(
            "The .assets copy is missing.",
            "Run the previous step again with the Kindle connected.",
        )
    release = unpack_release(ctx, BY_ID["adbreak"])
    page = _find_file(release, "adbreak.html")
    if not page:
        raise Stop(
            "The AdBreak release does not contain adbreak.html.",
            "Delete the release in %s and run this step again." % release,
        )
    try:
        _copy_tree(os.path.dirname(page), destination)
        replaced = 0
        for base, _dirs, files in os.walk(destination):
            if "details.html" in files:
                shutil.copy2(page, os.path.join(base, "details.html"))
                replaced += 1
    except OSError as error:
        raise Stop(
            "Could not patch the .assets copy: %s" % error,
            "Delete %s and run this step again." % destination,
        )
    if not replaced:
        raise Stop(
            "No details.html files were found in the .assets copy.",
            "The ads may not have downloaded yet; run the ads step again first.",
        )
    ui.ok("Patched %d ad pages in the .assets copy." % replaced)


def _apply_assets(ctx: Context) -> None:
    staged = ctx.path("adbreak-assets")
    if not os.path.isdir(staged):
        raise Stop(
            "The patched .assets copy is missing.",
            "Run the patch step again before replacing the Kindle's folder.",
        )
    volume = find_kindle()
    if volume is None:
        raise Stop(
            "The Kindle is not mounted as a drive.",
            "Plug it in, unlock it and wait for the drive, then run this step again.",
        )
    target = os.path.join(volume, "system", ".assets")
    backup = ctx.path("adbreak-assets-original")
    try:
        if os.path.isdir(target) and not os.path.isdir(backup):
            shutil.copytree(target, backup)
        if os.path.isdir(target):
            shutil.rmtree(target)
        shutil.copytree(staged, target)
    except OSError as error:
        raise Stop(
            "Could not replace the Kindle's .assets folder: %s" % error,
            "The original is in %s. Copy it back over `system/.assets` and try again."
            % backup,
        )
    ui.ok("Replaced the Kindle's .assets folder; the original is in %s." % backup)


def _shadow_tool(ctx: Context) -> str:
    """Find the downloaded Shadow executable for this PC, or stop."""
    root = ctx.path("shadow")
    if os.name == "nt":
        name = "shadow-windows.exe"
    elif sys.platform == "darwin":
        name = "shadow-darwin"
    else:
        name = "shadow-linux"
    direct = os.path.join(root, name)
    if os.path.isfile(direct):
        return direct
    for base, _dirs, files in os.walk(root):
        if name in files:
            return os.path.join(base, name)
    raise Stop(
        "The Shadow release does not contain %s." % name,
        "Delete %s and run the download step again." % ctx.path("shadow.zip"),
    )


def _shadow_command(ctx: Context) -> str:
    """Run the official Shadow tool from its unpacked release folder."""
    tool = _shadow_tool(ctx)
    folder = os.path.dirname(tool)
    name = os.path.basename(tool)
    if os.name == "nt":
        # The Windows executable requests Administrator rights itself; Windows
        # shows the UAC prompt. cmd /d keeps AutoRun out of the command.
        return "cd /d %s && %s" % (quote(folder), quote(name))
    try:
        os.chmod(tool, 0o755)
    except OSError:
        pass
    # Linux and macOS need root for USB access, so run the tool under sudo.
    return "cd %s && sudo %s" % (quote(folder), quote("./" + name))


def _shadow_steps(jb: Jailbreak, firmware: str) -> List[Step]:
    """Shadow is downloaded from its release and run from this PC."""
    return [
        _check_step(jb, firmware),
        _files_step(jb),
        Step(
            id="kindle-shadow",
            title="Run the Shadow jailbreak (USB/MTP)",
            what=(
                "Run the downloaded Shadow tool on this PC while the Kindle is "
                "connected by USB."
            ),
            why=(
                "Shadow is a USB/MTP bug chain released in October 2026. It "
                "covers firmware 5.19.4 to 5.19.6 on the Scribe, Scribe 2024, "
                "Colorsoft, Paperwhite 6 and Kindle 12th gen. Rebirth downloads "
                "the official release and runs its tool unchanged."
            ),
            do=(
                "Keep the Kindle connected and unlocked. Press Run step and "
                "follow the steps in the Shadow console. On Windows, approve the "
                "Administrator prompt if one appears. When it finishes, continue "
                "to the post-jailbreak hotfix/KUAL guide at %s." % NEXT
            ),
            expect="Shadow reports success and the Kindle still boots normally.",
            risk=jb.risk,
            source=jb.page,
            confirm="Run Shadow now? Keep the Kindle connected.",
            prepare=lambda ctx: unpack_release(ctx, jb),
            command=_shadow_command,
            console=True,
            note=(
                "Mounted firmware: %s. Supported range: %s."
                % (firmware or "not read", jb.covers)
            ),
        ),
        _verify_step(jb),
    ]


# --------------------------------------------------------------------- dispatch

def _plan(jb: Jailbreak, firmware: str) -> List[Step]:
    if jb.id == "spidercat":
        return _spidercat_steps(jb, firmware)
    if jb.id == "vera":
        return _vera_steps(jb, firmware)
    if jb.id == "winterbreak2":
        return _winterbreak2_steps(jb, firmware)
    if jb.id == "nosebleed":
        return _nosebleed_steps(jb, firmware)
    if jb.id == "sanctuary":
        return _sanctuary_steps(jb, firmware)
    if jb.id == "winterbreak":
        return _winterbreak_steps(jb, firmware)
    if jb.id == "springbreak":
        return _springbreak_steps(jb, firmware)
    if jb.id == "adbreak":
        return _adbreak_steps(jb, firmware)
    if jb.id == "shadow":
        return _shadow_steps(jb, firmware)
    raise ValueError("No Kindle plan for %s" % jb.id)


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    if option.id == "auto":
        firmware = mounted_firmware()
        if not firmware:
            return [_detect_step()]
        jb = route(firmware)
        if jb is None:
            return [_no_method_step(firmware)]
        return _plan(jb, firmware)
    jb = BY_ID.get(option.id)
    if jb is None:
        raise ValueError("No Kindle method for option %s" % option.id)
    return _plan(jb, mounted_firmware() or "")
