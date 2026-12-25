"""Find a postmarketOS Echo Dot (biscuit) on the local network.

After the Dot joins your Wi-Fi, its settings page listens on plain HTTP port
8080 and answers every request with a ``Server: biscuit-settings ...`` header
(the body is a small JSON error until you sign in). This module scans the /24
subnet of each local IPv4 interface for that page and returns the address so
the desktop app can show the IP and the URL to open.

It also recognises the Dot's own ``biscuit-XXXX`` setup hotspot: when this
computer is joined to it (an address in 192.168.4.0/24), the setup page is
``http://192.168.4.1/``.

It only uses the Python standard library: UDP sockets to learn the local
addresses, a short TCP connect per host, and one small HTTP GET per open port.
No external command and no third-party package is needed.
"""

from __future__ import annotations

import os
import socket
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

DOT_PORT = 8080
# The settings page sends this token in its Server header. It is specific to
# the biscuit settings service, so another web server on port 8080 (a router
# page, a NAS, a dev server) is not reported as a Dot by mistake.
SERVER_MARK = "biscuit-settings"
# Extra markers for a page whose header is hidden by a proxy or changed later.
BODY_MARKS = ("biscuit-settings", "postmarketos", "echo dot")


def _usable_ip(ip: str) -> bool:
    """True for a real local IPv4 address, not loopback or a zero address."""
    if not ip or ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
        return False
    return ip.count(".") == 3


def _default_route_ip() -> Optional[str]:
    """Local IPv4 address of the interface that carries the default route.

    A UDP socket connect sends no packet, so this is safe and instant; the
    kernel only picks the outgoing interface and fills in the source address.
    Several destinations are tried so a missing default route still lets a
    private-network address show up.
    """
    for target in (("10.255.255.255", 1), ("192.168.1.1", 9), ("8.8.8.8", 53)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(target)
            ip = sock.getsockname()[0]
            if _usable_ip(ip):
                return ip
        except OSError:
            continue
        finally:
            sock.close()
    return None


def _unix_interface_ips() -> List[str]:
    """IPv4 addresses of every interface on macOS and Linux.

    ``socket.if_nameindex`` lists the interfaces; the SIOCGIFADDR ioctl asks
    each one for its address. Both POSIX systems use the same request number
    and the same 16-byte interface name field, so one code path covers them.
    Errors (an interface without IPv4, a virtual tunnel, no permissions) are
    ignored: the default-route address is still tried.
    """
    ips: List[str] = []
    if os.name == "nt":
        return ips
    try:
        import fcntl
        import struct
    except ImportError:  # pragma: no cover - Windows and rare builds
        return ips
    try:
        interfaces = socket.if_nameindex()
    except OSError:
        return ips
    request = 0x8915  # SIOCGIFADDR
    for _index, name in interfaces:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            packed = fcntl.ioctl(
                sock.fileno(), request, struct.pack("256s", name[:15].encode("utf-8"))
            )
            ip = socket.inet_ntoa(packed[20:24])
            if _usable_ip(ip):
                ips.append(ip)
        except (OSError, ValueError):
            pass
        finally:
            sock.close()
    return ips


def local_addresses() -> List[str]:
    """Every usable IPv4 address of this computer, without duplicates.

    The order puts the default-route interface first, because that is the one
    on the same Wi-Fi as the Dot in almost every home setup. Hostname
    resolution is the last resort, for systems where the ioctl is blocked.
    """
    found: List[str] = []

    def add(ip: Optional[str]) -> None:
        if ip and _usable_ip(ip) and ip not in found:
            found.append(ip)

    add(_default_route_ip())
    for ip in _unix_interface_ips():
        add(ip)
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return found


def hotspot_url(addresses: Optional[List[str]] = None) -> Optional[str]:
    """Return the Dot's setup hotspot page when this computer is on it.

    Before the Dot joins a normal network it opens its own open Wi-Fi named
    ``biscuit-XXXX`` with the setup page at ``http://192.168.4.1/`` on port
    80. An address in 192.168.4.0/24 means this computer joined that hotspot,
    so the setup page is what to open first. The caller uses this to tell the
    person which page to open instead of looking for port 8080, which does
    not exist until the Dot joins their Wi-Fi.
    """
    local = list(addresses) if addresses is not None else local_addresses()
    for ip in local:
        if ip.startswith("192.168.4."):
            return "http://192.168.4.1/"
    return None


def _subnet_hosts(addresses: List[str]) -> List[str]:
    """All host addresses of the /24 subnet around each local address.

    Home and small-office networks almost always use a /24, so this is a
    compromise between coverage and speed. The scanning computer's own
    address is skipped because it is never the Dot.
    """
    hosts: List[str] = []
    seen = set()
    for ip in addresses:
        parts = ip.split(".")
        if len(parts) != 4:
            continue
        prefix = ".".join(parts[:3])
        for last in range(1, 255):
            host = "%s.%d" % (prefix, last)
            if host == ip or host in seen:
                continue
            seen.add(host)
            hosts.append(host)
    return hosts


def _parse_server(headers: str) -> str:
    """Return the Server header value from an HTTP response head, if present."""
    for line in headers.splitlines():
        if line.lower().startswith("server:"):
            return line.split(":", 1)[1].strip()
    return ""


def _probe(ip: str, timeout: float) -> Optional[Dict[str, str]]:
    """Check one address for the Dot settings page on port 8080.

    One TCP connection sends a plain HTTP/1.1 GET and reads the start of the
    answer. The page needs no login to send its headers: an unauthenticated
    request gets ``401 Unauthorized`` with the ``biscuit-settings`` server
    name, which is exactly the proof that this is the Dot.
    """
    try:
        sock = socket.create_connection((ip, DOT_PORT), timeout=timeout)
    except OSError:
        return None
    try:
        sock.settimeout(timeout)
        request = (
            "GET / HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "User-Agent: Rebirth\r\n"
            "Accept: */*\r\n"
            "Connection: close\r\n\r\n" % (ip, DOT_PORT)
        )
        sock.sendall(request.encode("ascii"))
        data = b""
        while len(data) < 8192:
            try:
                chunk = sock.recv(1024)
            except socket.timeout:
                break
            if not chunk:
                break
            data += chunk
    except OSError:
        return None
    finally:
        sock.close()
    if not data:
        return None
    text = data.lower()
    head, _sep, body = data.partition(b"\r\n\r\n")
    headers = head.decode("latin-1", "replace")
    server = _parse_server(headers)
    body_text = body.decode("latin-1", "replace").lower()
    is_dot = (
        SERVER_MARK in server.lower()
        or SERVER_MARK.encode("ascii") in text
        or any(mark in body_text for mark in BODY_MARKS)
    )
    if not is_dot:
        return None
    return {
        "ip": ip,
        "url": "http://%s:%d/" % (ip, DOT_PORT),
        "server": server or "settings page",
    }


def _address_key(ip: str) -> Tuple[int, ...]:
    """Numeric sort key so 192.168.1.9 comes before 192.168.1.10."""
    try:
        return tuple(int(part) for part in ip.split("."))
    except ValueError:
        return (999, 999, 999, 999)


def find_dots(
    timeout: float = 0.6,
    workers: int = 64,
    addresses: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """Scan the local subnet and return each postmarketOS Echo Dot found.

    Each result has ``ip``, ``url`` and ``server``. The list is sorted by IP.
    Scanning runs the TCP probes in a thread pool, so a /24 takes a few
    seconds even when most addresses do not answer. ``addresses`` lets a
    caller (or a test) limit the local interfaces to scan.
    """
    local = list(addresses) if addresses is not None else local_addresses()
    hosts = _subnet_hosts(local)
    if not hosts:
        return []
    results: List[Dict[str, str]] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for found in pool.map(lambda host: _probe(host, timeout), hosts):
            if found is not None:
                results.append(found)
    results.sort(key=lambda item: _address_key(item["ip"]))
    return results
