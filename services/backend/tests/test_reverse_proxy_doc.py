"""The reverse-proxy guide's examples stay right (release phase 4).

``docs/deployment/reverse-proxy.md`` is what a self-hoster copies. Pinned here:

- the nginx example lets through the largest request the app accepts, like
  the sample config (``test_nginx_sample_body_size.py``);
- both examples **overwrite** ``CF-Connecting-IP`` with the real peer. The
  app's rate limits key on that header whenever it is present
  (``rate_limit.client_key``), so a proxy that passes a client's own value
  through lets it pick a fresh bucket for every sign-in attempt;
- it names only documentation hosts and addresses (``example.com``,
  RFC 5737), never somebody's real install.
"""

import re
from pathlib import Path

from tests.test_nginx_sample_body_size import _app_largest_body, _nginx_bytes

GUIDE = Path(__file__).resolve().parents[3] / "docs" / "deployment" / "reverse-proxy.md"


def _blocks(language: str):
    return re.findall(rf"```{language}\n(.*?)```", GUIDE.read_text(encoding="utf-8"), re.S)


def test_the_nginx_example_allows_the_largest_request(monkeypatch):
    (nginx,) = _blocks("nginx")
    (size,) = re.findall(r"client_max_body_size\s+(\S+?);", nginx)
    largest = _app_largest_body(monkeypatch)
    assert largest <= _nginx_bytes(size) <= largest + 1024 * 1024


def test_the_nginx_example_overwrites_the_client_address_header():
    (nginx,) = _blocks("nginx")
    assert re.search(r"proxy_set_header\s+CF-Connecting-IP\s+\$remote_addr;", nginx)


def test_the_caddy_example_overwrites_the_client_address_header():
    (caddy,) = _blocks("caddyfile")
    assert re.search(r"header_up\s+CF-Connecting-IP\s+\{remote_host\}", caddy)


def test_the_guide_uses_only_documentation_names_and_addresses():
    text = GUIDE.read_text(encoding="utf-8")
    hosts = set(re.findall(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|me|io|lan|local))\b", text))
    allowed = {"hoppybrew.example.com"}
    assert hosts <= allowed, hosts - allowed
    for ip in re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", text):
        # The others are "every address", this computer and Docker's networks.
        known = ("127.0.0.1", "0.0.0.0", "127.0.0.0", "172.16.0.0")
        assert ip.startswith("192.0.2.") or ip in known, ip


def test_both_ways_to_install_get_the_same_settings():
    """``compose.yaml`` has no ``.env``, so a setting there would do nothing (#217)."""
    compose = next(block for block in _blocks("yaml") if "environment:" in block)
    in_compose = dict(re.findall(r'^\s+([A-Z_]+): "(.*)"$', compose, re.M))
    in_env = dict(re.findall(r"^([A-Z_]+)=(.*)$", next(iter(_blocks("sh"))), re.M))
    assert in_compose == in_env
    assert set(in_env) == {"AUTH_COOKIE_SECURE", "PRODUCTION", "TRUSTED_PROXIES"}
    # Beside the proxy the port is closed, and otherwise as install/compose.yaml has it.
    (port,) = re.findall(r'- "(127\.0\.0\.1:.*)"', compose)
    original = (GUIDE.parents[2] / "install" / "compose.yaml").read_text(encoding="utf-8")
    assert port.replace("127.0.0.1", "0.0.0.0", 1) in original


def test_the_guide_names_the_volumes_there_are():
    table = GUIDE.read_text(encoding="utf-8").split("## The short version")[0]
    for name in ("install/compose.yaml", "docker-compose.example.yml"):
        volumes = (GUIDE.parents[2] / name).read_text(encoding="utf-8").split("\nvolumes:\n")[1]
        for volume in re.findall(r"^  (\w+):", volumes, re.M):
            assert volume == "secrets" or f"`{volume}`" in table, volume
