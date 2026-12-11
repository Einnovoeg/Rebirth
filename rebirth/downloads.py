"""Fetching the files a run needs, without sending anyone to a forum.

Every artifact is a list of sources tried in order. A source with a pinned
SHA-256 is verified before it is used, so a truncated or substituted download is
refused instead of flashed.

Transfers resume. A failure keeps the partial `.part` file, and the next attempt
asks the server for the rest with a Range request instead of starting over. That
matters most for the 1.8 GB LineageOS image: one dropped connection no longer
costs the whole download. Progress is reported in bytes, the free space is
checked before a large file starts, and a cancel keeps the partial so the step
can be run again later.

Two of the Show 5 files are published only as XDA attachments, and XDA answers
scripts with 403. Those have archived copies in the Internet Archive, pinned to
the hash the upstream projects publish, so the app can still fetch them itself.
The direct XDA link stays first: if XDA ever allows it, that is the freshest copy.
"""

from __future__ import annotations

import fnmatch
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from urllib.parse import urljoin
import webbrowser
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from . import ui
from .runner import Stop

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Rebirth/0.1"
CHUNK = 256 * 1024
ATTEMPTS = 3               # per source, each one resuming where the last stopped
BACKOFF = 2.0              # seconds; multiplied by the attempt number
LARGE_FILE = 128 * 1024 * 1024
SPACE_MARGIN = 32 * 1024 * 1024

_HEADERS = {"User-Agent": USER_AGENT, "Accept": "*/*"}


class Cancelled(Stop):
    """The user stopped the transfer. The partial file is deliberately kept."""

    def __init__(self, label: str, path: str):
        super().__init__(
            "%s download cancelled." % label,
            "The partial file is kept:\n  %s\nRun this step again to resume from "
            "there." % path,
        )


@dataclass
class Source:
    url: str
    label: str
    sha256: str = ""


@dataclass
class Asset:
    filename: str
    label: str
    sources: List[Source] = field(default_factory=list)
    page: str = ""
    magic: str = "PK"          # file signature; "" skips the check (plain text)


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _size(path: str) -> int:
    return os.path.getsize(path) if os.path.isfile(path) else 0


def _size_text(count: int) -> str:
    if count >= 1024 ** 3:
        return "%.2f GB" % (count / 1024.0 ** 3)
    if count >= 1024 ** 2:
        return "%.1f MB" % (count / 1024.0 ** 2)
    return "%.0f KB" % max(1.0, count / 1024.0)


def _discard(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _check_space(directory: str, needed: int) -> None:
    """Refuse to start a transfer that cannot fit, before it wastes time."""
    if needed <= 0:
        return
    try:
        free = shutil.disk_usage(directory).free
    except OSError:
        return
    budget = needed + (SPACE_MARGIN if needed >= LARGE_FILE else 0)
    if free < budget:
        raise Stop(
            "Not enough free space for this download.",
            "It needs %s free in %s, and only %s is left.\nFree some space, or "
            "point REBIRTH_HOME at another drive, then run this step again."
            % (_size_text(budget), directory, _size_text(free)),
        )


def _range_total(header) -> int:
    """Total size from a `bytes 100-999/1234` header, or 0."""
    try:
        return int(str(header).rsplit("/", 1)[1])
    except (IndexError, ValueError):
        return 0


def _probe_size(url: str) -> int:
    """Content-Length without downloading, for curl's disk check and progress."""
    try:
        request = urllib.request.Request(url, headers=_HEADERS, method="HEAD")
        with urllib.request.urlopen(request, timeout=20) as response:
            return int(response.headers.get("Content-Length") or 0)
    except (OSError, ValueError):
        pass
    # Same TLS split as the transfer path: let curl answer when Python cannot.
    curl = shutil.which("curl")
    if not curl:
        return 0
    try:
        completed = subprocess.run(
            [curl, "-fsSI", "--max-time", "20", url],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return 0
    if completed.returncode != 0:
        return 0
    for line in completed.stdout.decode("utf-8", "replace").splitlines():
        if line.lower().startswith("content-length:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                return 0
    return 0


def _progress_printer(say: Callable[[str], None]) -> Callable[[int, int], None]:
    """Byte progress that does not flood the log: 5% steps, or every 2s."""
    bucket = [-1]
    last = [0.0]

    def report(received: int, total: int) -> None:
        if total <= 0:
            now = time.monotonic()
            if received and now - last[0] < 2.0:
                return
            last[0] = now
            say("  %s downloaded" % _size_text(received))
            return
        percent = min(100, received * 100 // total)
        step = percent // 5
        if step == bucket[0] and received < total:
            return
        bucket[0] = step
        say("  %s of %s  (%d%%)" % (_size_text(received), _size_text(total), percent))

    return report


def _stream_urllib(
    url: str,
    part: str,
    say: Callable[[str], None],
    cancel: Optional[Callable[[], bool]],
    progress: Optional[Callable[[int, int], None]],
    label: str,
) -> tuple:
    existing = _size(part)
    headers = dict(_HEADERS)
    if existing:
        headers["Range"] = "bytes=%d-" % existing
    request = urllib.request.Request(url, headers=headers)

    with urllib.request.urlopen(request, timeout=60) as response:
        status = getattr(response, "status", 0) or 200
        resuming = existing > 0 and status == 206
        if existing and not resuming:
            say("  this server ignored the resume request; starting it over")
        start = existing if resuming else 0
        if resuming:
            total = _range_total(response.headers.get("Content-Range"))
        else:
            total = int(response.headers.get("Content-Length") or 0)
        if total and start >= total:
            return start, total
        _check_space(os.path.dirname(part) or ".", max(0, total - start))

        received = start
        with open(part, "ab" if resuming else "wb") as handle:
            while True:
                if cancel is not None and cancel():
                    raise Cancelled(label, part)
                try:
                    chunk = response.read(CHUNK)
                except http.client.IncompleteRead as error:
                    # Keep what arrived before the connection dropped, so the
                    # next attempt's Range starts from the real end of the file.
                    if error.partial:
                        handle.write(error.partial)
                        received += len(error.partial)
                        if progress is not None:
                            progress(received, total)
                    raise
                if not chunk:
                    break
                handle.write(chunk)
                received += len(chunk)
                if progress is not None:
                    progress(received, total)
        return received, total


def _stream_curl(
    url: str,
    part: str,
    say: Callable[[str], None],
    cancel: Optional[Callable[[], bool]],
    progress: Optional[Callable[[int, int], None]],
    label: str,
    resume: bool = True,
) -> tuple:
    """Fallback transport.

    curl.exe ships with Windows and uses the system trust store, which accepts
    chains that Python's bundled OpenSSL rejects (archive.org's is one). It also
    survives proxies that break urllib. `-C -` continues a partial file.
    """
    curl = shutil.which("curl")
    if not curl:
        raise OSError("curl is not available")
    existing = _size(part) if resume else 0
    total = _probe_size(url)
    _check_space(os.path.dirname(part) or ".", max(0, total - existing) if total else 0)

    arguments = [
        curl,
        "-fSL",
        "-sS",
        "--retry",
        "3",
        "--connect-timeout",
        "30",
        "--speed-limit",
        "1024",
        "--speed-time",
        "120",
        "-o",
        part,
    ]
    if existing:
        arguments += ["-C", "-"]
    arguments.append(url)

    process = subprocess.Popen(
        arguments,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    while process.poll() is None:
        if cancel is not None and cancel():
            process.terminate()
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()
            raise Cancelled(label, part)
        if progress is not None:
            progress(_size(part), total)
        time.sleep(0.5)

    code = process.returncode
    detail = ""
    if process.stderr is not None:
        detail = process.stderr.read().decode("utf-8", "replace").strip()
    if code == 0:
        received = _size(part)
        if progress is not None:
            progress(received, total or received)
        return received, total or received
    if code == 33 and existing:
        say("  this server does not support resuming; downloading it again")
        _discard(part)
        return _stream_curl(url, part, say, cancel, progress, label, resume=False)
    raise OSError(detail or ("curl exited with code %d" % code))


def _fetch(
    url: str,
    part: str,
    say: Callable[[str], None],
    cancel: Optional[Callable[[], bool]],
    progress: Optional[Callable[[int, int], None]],
    label: str,
) -> tuple:
    try:
        return _stream_urllib(url, part, say, cancel, progress, label)
    except (OSError, ValueError, http.client.HTTPException) as error:
        say("  Python could not fetch it (%s); trying curl" % error)
        return _stream_curl(url, part, say, cancel, progress, label)


def _attempt_source(
    source: Source,
    asset: Asset,
    part: str,
    say: Callable[[str], None],
    cancel: Optional[Callable[[], bool]],
    progress: Optional[Callable[[int, int], None]],
    problems: List[str],
) -> bool:
    """Fill `part` from one source, resuming after failures. True when complete."""
    for attempt in range(1, ATTEMPTS + 1):
        before = _size(part)
        try:
            received, total = _fetch(source.url, part, say, cancel, progress, asset.label)
        except (OSError, ValueError, http.client.HTTPException) as error:
            problems.append("%s: %s" % (source.label, error))
            say("  that source did not work: %s" % error)
            if attempt < ATTEMPTS and _size(part) > before:
                say("  keeping %s; resuming" % _size_text(_size(part)))
                time.sleep(BACKOFF * attempt)
                continue
            return False
        if received <= 0:
            problems.append("%s: empty response" % source.label)
            return False
        if total and received < total:
            problems.append(
                "%s: stopped at %s of %s"
                % (source.label, _size_text(received), _size_text(total))
            )
            say("  stopped at %s of %s" % (_size_text(received), _size_text(total)))
            if attempt < ATTEMPTS:
                time.sleep(BACKOFF * attempt)
                continue
            return False
        return True
    return False


def download(
    asset: Asset,
    destination: str,
    emit: Optional[Callable[[str], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
    progress: Optional[Callable[[int, int], None]] = None,
) -> str:
    """Download `asset` to `destination`, resuming and verifying as it goes."""
    say = emit or ui.info
    os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
    part = destination + ".part"
    problems: List[str] = []
    report = progress or _progress_printer(say)

    for source in asset.sources:
        say("Downloading %s from %s" % (asset.label, source.label))
        if _size(part):
            say("  resuming at %s" % _size_text(_size(part)))
        try:
            finished = _attempt_source(source, asset, part, say, cancel, report, problems)
        except KeyboardInterrupt:
            raise Cancelled(asset.label, part)
        if not finished:
            continue

        try:
            with open(part, "rb") as handle:
                magic = handle.read(len(asset.magic))
        except OSError as error:
            problems.append("%s: %s" % (source.label, error))
            _discard(part)
            continue

        if magic != asset.magic.encode("ascii"):
            problems.append(
                "%s: the response is not the file (a login or error page)" % source.label
            )
            say("  the server answered with something that is not a ZIP")
            _discard(part)
            continue

        if source.sha256:
            actual = sha256(part)
            if actual != source.sha256:
                problems.append("%s: SHA-256 mismatch" % source.label)
                say("  checksum mismatch: got %s" % actual)
                _discard(part)
                continue
            ui.ok("SHA-256 matches the published value.")

        try:
            os.replace(part, destination)
        except OSError as error:
            _discard(part)
            raise Stop(
                "Could not save %s: %s" % (asset.label, error),
                "Free some space in the workspace, or set REBIRTH_HOME to another "
                "folder, then try again.",
            )
        ui.ok("%s saved to %s" % (asset.label, destination))
        return destination

    hint = "Rebirth tried:\n" + "\n".join(
        "  %s - %s" % (source.label, source.url) for source in asset.sources
    )
    if problems:
        hint += "\n\nWhat went wrong:\n" + "\n".join("  " + item for item in problems)
    if _size(part):
        hint += (
            "\n\nThe partial download is kept:\n  %s\nRun this step again to "
            "resume from it." % part
        )
    if asset.page:
        hint += "\n\nYou can also open the page and download it by hand:\n  " + asset.page
    raise Stop("%s could not be downloaded." % asset.label, hint)


def apkmirror_source(page: str, label: str, sha256_value: str = "") -> Source:
    """Resolve an APKMirror download page to its signed file URL.

    APKMirror answers scripted page requests, but the download itself is a
    two-step redirect: the variant page carries a short-lived key, and the
    download page carries the final `download.php` link. Resolving here keeps
    the ordinary downloader (resume, magic check, pinned SHA-256) unchanged.
    """

    def read(url: str) -> str:
        try:
            request = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8", "replace")
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise Stop(
                "Could not open the APKMirror page for %s: %s" % (label, error),
                "Open the page and download the APK by hand, then pick it when "
                "Rebirth asks for the file:\n  %s" % page,
            )

    page = urljoin("https://www.apkmirror.com/", page)
    first = read(page)
    match = re.search(r'href="([^"]*download/\?key=[^"]+)"', first)
    if not match:
        raise Stop(
            "APKMirror did not offer a download link for %s." % label,
            "The page layout may have changed. Open it and download by hand:\n  %s"
            % page,
        )
    download_page = urljoin(page, html.unescape(match.group(1)))
    second = read(download_page)
    match = re.search(
        r'href="([^"]*download\.php\?id=\d+[^"]*)"', second
    )
    if not match:
        raise Stop(
            "APKMirror did not finish the download link for %s." % label,
            "Open it in a browser and download by hand:\n  %s" % page,
        )
    return Source(
        url=urljoin("https://www.apkmirror.com/", html.unescape(match.group(1))),
        label=label,
        sha256=sha256_value,
    )


def github_source(
    repo: str,
    pattern: str,
    tag_prefix: str = "",
    label: str = "",
) -> Optional[Source]:
    """Newest release asset whose name matches `pattern`."""
    url = "https://api.github.com/repos/%s/releases?per_page=60" % repo
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            releases = json.load(response)
    except (OSError, ValueError):
        return None
    if not isinstance(releases, list):
        return None
    for release in releases:
        tag = str(release.get("tag_name") or "")
        if tag_prefix and not tag.startswith(tag_prefix):
            continue
        for asset in release.get("assets") or []:
            name = str(asset.get("name") or "")
            if fnmatch.fnmatch(name, pattern):
                return Source(
                    str(asset.get("browser_download_url")),
                    "%s %s" % (label or repo, tag),
                )
    return None


def open_page(url: str) -> bool:
    """Open a download page in the user's browser. One click, no searching."""
    if not url:
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False
