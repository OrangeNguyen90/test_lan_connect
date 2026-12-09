"""Các tiện ích cấu hình và bảo vệ phạm vi quét IPv4."""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class NetworkConfig:
    interface: str
    address: ipaddress.IPv4Address
    network: ipaddress.IPv4Network
    gateway: ipaddress.IPv4Address | None = None

    @property
    def suggested_targets(self) -> tuple[ipaddress.IPv4Address, ...]:
        """Đề xuất octet .2–.240 trong subnet hiện tại, không vượt subnet."""
        base = int(self.address) & 0xFFFFFF00
        candidates = (
            ipaddress.IPv4Address(base + last)
            for last in range(2, 241)
        )
        return tuple(ip for ip in candidates if ip in self.network and ip != self.address
                     and ip not in (self.network.network_address, self.network.broadcast_address))

    def validate_target(self, value: str) -> ipaddress.IPv4Address:
        ip = ipaddress.ip_address(value)
        if not isinstance(ip, ipaddress.IPv4Address) or ip not in self.network:
            raise ValueError(f"Địa chỉ {value} nằm ngoài subnet được phép {self.network}")
        if ip in (self.network.network_address, self.network.broadcast_address, self.address):
            raise ValueError("Không quét địa chỉ mạng, broadcast hoặc chính máy này")
        return ip


def discover_networks() -> list[NetworkConfig]:
    """Lấy IPv4/prefix từ card mạng đang hoạt động, không hardcode subnet."""
    try:
        import psutil
    except ImportError as exc:  # pragma: no cover - depends on installation
        raise RuntimeError("Cần cài psutil để nhận diện card mạng") from exc

    configs: list[NetworkConfig] = []
    stats = psutil.net_if_stats()
    for name, entries in psutil.net_if_addrs().items():
        if name not in stats or not stats[name].isup:
            continue
        for entry in entries:
            if entry.family != socket.AF_INET or not entry.address or not entry.netmask:
                continue
            try:
                interface = ipaddress.ip_interface(f"{entry.address}/{entry.netmask}")
                if interface.ip.is_loopback or interface.ip.is_link_local:
                    continue
                configs.append(NetworkConfig(name, interface.ip, interface.network))
            except ValueError:
                continue
    return configs
