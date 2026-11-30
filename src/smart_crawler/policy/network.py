"""Network guard: never send a request to a non-public address (SSRF).

The fetcher applies these checks at three points:

1. Before connecting, every address the host name resolves to must be public
   (resolve_public).
2. The moment the TCP connection opens, before TLS and before any request
   bytes are sent, the connected address must be public (check_peer, from an
   httpcore trace hook). This closes the gap where DNS answers differently the
   second time (rebinding).
3. After the response headers arrive, as a backstop (check_peer again). If
   the connected address cannot be determined, the check fails closed.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from typing import Any

Resolver = Callable[[str, int], Awaitable[list[str]]]


class UnsafeTarget(Exception):
    """The request would reach a non-public address."""


def _parse(address: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    return ipaddress.ip_address(address.split("%", 1)[0])  # drop an IPv6 zone id


def is_public_address(address: str) -> bool:
    """True only for globally routable unicast addresses."""
    try:
        ip = _parse(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _is_ip_literal(host: str) -> bool:
    try:
        _parse(host)
    except ValueError:
        return False
    return True


async def system_resolver(host: str, port: int) -> list[str]:
    """Resolve a host name with the operating system's resolver."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses: list[str] = []
    for *_, sockaddr in infos:
        address = str(sockaddr[0])
        if address not in addresses:
            addresses.append(address)
    return addresses


async def resolve_public(host: str, port: int, resolver: Resolver) -> list[str]:
    """Return the host's addresses, or raise UnsafeTarget if any is not public."""
    bare = host.strip("[]")
    addresses = [bare] if _is_ip_literal(bare) else await resolver(bare, port)
    if not addresses:
        raise UnsafeTarget(f"{host} resolved to no addresses")
    unsafe = [address for address in addresses if not is_public_address(address)]
    if unsafe:
        raise UnsafeTarget(f"{host} resolves to non-public address {', '.join(unsafe)}")
    return addresses


def check_peer(server_addr: tuple[Any, ...] | None) -> None:
    """Raise UnsafeTarget unless the connected peer address is known and public."""
    if not server_addr:
        raise UnsafeTarget("peer address unavailable; refusing to read the response")
    address = str(server_addr[0])
    if not is_public_address(address):
        raise UnsafeTarget(f"connected to non-public address {address}")
