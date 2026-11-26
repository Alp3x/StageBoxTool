"""Network helpers: LAN addresses and PIN generation."""
from __future__ import annotations

import secrets
import socket

# Common gateway ranges phones hand out when sharing their connection (hotspot / USB tethering).
HOTSPOT_PREFIXES = ("172.20.10.", "192.168.43.", "192.168.137.", "172.16.", "25.")


def _label_ip(ip: str) -> str:
    if ip.startswith("172.20.10.") or ip.startswith("192.168.43.") or ip.startswith("192.168.137."):
        return "Phone hotspot"
    if ip.startswith(("192.168.", "10.")):
        return "Wi-Fi / LAN"
    if ip.startswith("127."):
        return "This computer only"
    return "Network"


def _primary_ip() -> str | None:
    """The address on the interface with the default route — i.e. the network the laptop is
    actually using right now (the hotspot, when joined to one). This is the address to share."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))                # no packet is sent; just picks the main interface
        ip = s.getsockname()[0]
        s.close()
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def lan_addresses() -> list:
    """Returns [(ip, label)]. The active interface is first and marked “use this”."""
    primary = _primary_ip()
    ips: list = [primary] if primary else []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    out = []
    for ip in ips:
        if ip.startswith("127.") or ip.startswith("169.254."):
            continue
        label = _label_ip(ip)
        if ip == primary:
            label += "  ·  use this"
        out.append((ip, label))
    return out or [("127.0.0.1", "This computer only")]


def new_pin() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"
