"""Docker's own addresses, which say nothing about the visitor (utils/own_network.py)."""

import sys
from ipaddress import IPv4Address, ip_address, ip_network

import pytest

from config import settings
from utils import own_network
from utils.client_ip import is_trusted, resolve_client_ip


def _word(address: str) -> str:
    return f"{int.from_bytes(IPv4Address(address).packed, sys.byteorder):08X}"


@pytest.fixture
def tables(tmp_path, monkeypatch):
    """The two routing tables as a container on 172.28.0.0/16 and fd00:28::/64 has them."""
    def row(destination, gateway, flags, mask, device="eth0"):
        return (
            f"{device}\t{_word(destination)}\t{_word(gateway)}\t{flags:04X}"
            f"\t0\t0\t0\t{_word(mask)}\t0\t0\t0\n"
        )

    (tmp_path / "route").write_text(
        "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
        + row("0.0.0.0", "172.28.0.1", 3, "0.0.0.0")
        + row("172.28.0.0", "0.0.0.0", 1, "255.255.0.0")
        + "eth0\tnonsense\n"
    )
    zero = "0" * 32
    net = ip_address("fd00:28::").packed.hex()
    gateway = ip_address("fd00:28::1").packed.hex()
    end = "00000100 00000001 00000000"
    (tmp_path / "ipv6_route").write_text(
        f"{net} 40 {zero} 00 {zero} {end} 00000001 eth0\n"
        f"{zero} 00 {zero} 00 {gateway} {end} 00000003 eth0\n"
        f"{zero} 00 {zero} 00 {zero} ffffffff 00000001 00000000 00200200 lo\n"
    )
    monkeypatch.setattr(own_network, "PROC", str(tmp_path))
    monkeypatch.setattr(own_network, "_in_container", lambda: True)
    own_network.own_network.cache_clear()
    yield monkeypatch
    own_network.own_network.cache_clear()


def test_the_tables_are_read(tables):
    own = own_network.own_network()
    assert own.gateways == {ip_address("172.28.0.1"), ip_address("fd00:28::1")}
    assert set(own.attached) == {ip_network("172.28.0.0/16"), ip_network("fd00:28::/64")}


@pytest.mark.parametrize(
    "address, hidden",
    [
        ("172.28.0.1", True),
        ("172.28.0.9", True),  # another container, or the container itself
        ("fd00:28::1", True),
        ("192.168.65.1", True),  # Docker Desktop
        ("192.168.1.30", False),
        ("127.0.0.1", False),
        ("2001:db8::9", False),
    ],
)
def test_who_is_hidden_in_a_container(tables, address, hidden):
    assert own_network.hides_the_visitor(ip_address(address)) is hidden


def test_on_the_computers_own_network_only_the_gateway_hides(tables):
    tables.setattr(own_network, "_in_container", lambda: False)
    own_network.own_network.cache_clear()
    assert own_network.hides_the_visitor(ip_address("172.28.0.1"))
    assert not own_network.hides_the_visitor(ip_address("172.28.0.9"))


def test_without_the_tables_nothing_is_hidden(tables, tmp_path):
    tables.setattr(own_network, "PROC", str(tmp_path / "none"))
    tables.setattr(own_network, "_in_container", lambda: False)
    own_network.own_network.cache_clear()
    assert own_network.own_network() == (frozenset(), (), False)
    assert not own_network.hides_the_visitor(ip_address("192.168.1.30"))


def test_the_gateway_is_a_proxy_only_when_the_settings_say_so(tables):
    told = {"x-forwarded-for": "203.0.113.7"}
    tables.setattr(settings, "TRUSTED_PROXIES_SET", False)
    assert not is_trusted("172.28.0.1")
    assert not is_trusted("::ffff:172.28.0.1")
    # Whoever comes through it cannot choose an address to be counted under.
    assert resolve_client_ip("172.28.0.1", told) == "172.28.0.1"
    # A proxy in a container of its own is still believed.
    assert resolve_client_ip("172.28.0.9", told) == "203.0.113.7"

    tables.setattr(settings, "TRUSTED_PROXIES_SET", True)
    assert resolve_client_ip("172.28.0.1", told) == "203.0.113.7"
