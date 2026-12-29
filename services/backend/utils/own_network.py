"""Which addresses say nothing about who the visitor is.

In a container a visitor can arrive with an address of Docker's instead of
their own: the gateway's (from this computer, over IPv6, everybody with Docker
Desktop), the container's own (Podman), or another container's that passes the
connection on. Such an address looks like one on the home network, whoever is
behind it.

Read from Linux's own tables in ``/proc``. Where they are missing (macOS,
Windows) HoppyBrew is not in a container and nothing is hidden.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from functools import lru_cache
from typing import NamedTuple, Tuple

PROC = "/proc/net"
#: Docker Desktop's own network on every computer it runs on.
_DOCKER_DESKTOP = ipaddress.ip_network("192.168.65.0/24")
_ROUTE_UP, _ROUTE_GATEWAY = 0x1, 0x2


class OwnNetwork(NamedTuple):
    gateways: frozenset
    #: The networks this computer or container is directly on.
    attached: Tuple
    in_container: bool


def _lines(name: str) -> list:
    try:
        with open(os.path.join(PROC, name), encoding="ascii") as table:
            return [line.split() for line in table]
    except (OSError, UnicodeDecodeError):
        return []


def _v4(word: str) -> ipaddress.IPv4Address:
    # The kernel prints the four bytes as one number in this machine's order.
    return ipaddress.IPv4Address(socket.htonl(int(word, 16)))


def _read_v4(gateways: set, attached: set) -> None:
    for row in _lines("route")[1:]:
        try:
            flags = int(row[3], 16)
            if row[0] == "lo" or not flags & _ROUTE_UP:
                continue
            if flags & _ROUTE_GATEWAY:
                gateways.add(_v4(row[2]))
            else:
                attached.add(ipaddress.ip_network(f"{_v4(row[1])}/{_v4(row[7])}"))
        except (ValueError, IndexError):
            continue


def _read_v6(gateways: set, attached: set) -> None:
    for row in _lines("ipv6_route"):
        try:
            flags = int(row[8], 16)
            if row[9] == "lo" or not flags & _ROUTE_UP:
                continue
            network = ipaddress.ip_network((int(row[0], 16).to_bytes(16, "big"), int(row[1], 16)))
            if flags & _ROUTE_GATEWAY:
                gateways.add(ipaddress.IPv6Address(int(row[4], 16)))
            elif 0 < network.prefixlen < 128 and not network.is_multicast:
                attached.add(network)
        except (ValueError, IndexError):
            continue


def _in_container() -> bool:
    """In a container with a network of its own.

    One that shares the computer's network sees Docker's bridge there, and its
    visitors come with their own addresses.
    """
    marked = os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")
    return marked and not any(
        os.path.exists(f"/sys/class/net/{bridge}") for bridge in ("docker0", "podman0")
    )


@lru_cache(maxsize=1)
def own_network() -> OwnNetwork:
    gateways: set = set()
    attached: set = set()
    _read_v4(gateways, attached)
    _read_v6(gateways, attached)
    return OwnNetwork(frozenset(gateways), tuple(attached), _in_container())


def is_gateway(ip) -> bool:
    return ip in own_network().gateways


def hides_the_visitor(ip) -> bool:
    """May somebody else be behind this address?"""
    own = own_network()
    if ip in own.gateways or ip in _DOCKER_DESKTOP:
        return True
    return own.in_container and any(ip in network for network in own.attached)
