import ipaddress

import pytest

from lan_monitor.network import NetworkConfig


def test_suggested_targets_are_clamped_to_subnet() -> None:
    config = NetworkConfig("eth0", ipaddress.IPv4Address("192.168.1.10"), ipaddress.IPv4Network("192.168.1.0/24"))
    targets = config.suggested_targets
    assert len(targets) == 238
    assert ipaddress.IPv4Address("192.168.1.1") not in targets
    assert ipaddress.IPv4Address("192.168.1.240") in targets


def test_validate_target_rejects_out_of_subnet() -> None:
    config = NetworkConfig("eth0", ipaddress.IPv4Address("10.1.2.3"), ipaddress.IPv4Network("10.1.2.0/24"))
    with pytest.raises(ValueError):
        config.validate_target("10.1.3.4")
