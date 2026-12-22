"""Hosted-mode and Host-header checks shared by the API and the external workbench."""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Collection
from urllib.parse import urlsplit


def hosted_mode() -> bool:
    """The one reading of DURESS_HOSTED, shared by the API and the external workbench."""
    return os.environ.get("DURESS_HOSTED", "").strip().lower() in {"1", "true", "yes", "on"}


def loopback_address(value: str | None) -> bool:
    """True for a literal loopback IP (IPv4, IPv6 or IPv4-mapped IPv6)."""
    if not value:
        return False
    try:
        address = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback


def parse_authority(value: str) -> tuple[str, int | None] | None:
    """Split a Host header or URL netloc into (lowercase hostname, port), or None if malformed."""
    if not value or any(char in value for char in "\\\r\n\t ,"):
        return None
    try:
        parsed = urlsplit("//" + value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if not host or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        return None
    return host.rstrip(".").lower(), port


def host_is_loopback(host_header: str) -> bool:
    authority = parse_authority(host_header)
    if authority is None:
        return False
    hostname, _ = authority
    return hostname == "localhost" or loopback_address(hostname)


def host_allowed(host_header: str, extra_hosts: Collection[str] = ()) -> bool:
    """Loopback names always pass; other hostnames only when the operator listed them."""
    if host_is_loopback(host_header):
        return True
    authority = parse_authority(host_header)
    return authority is not None and authority[0] in extra_hosts
