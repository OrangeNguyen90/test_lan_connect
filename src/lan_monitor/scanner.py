"""Bounded ICMP / TCP probes; no authentication or share access."""
from __future__ import annotations

import platform
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from threading import Event
from typing import Callable

from .network import NetworkConfig


@dataclass(frozen=True)
class Observation:
    ip: str
    state: str
    latency_ms: float | None
    detail: str
    mac: str | None = None
    hostname: str | None = None


def probe(ip: str, source: str, timeout: float = 1.0) -> Observation:
    windows = platform.system() == "Windows"
    command = (["ping", "-n", "1", "-w", str(int(timeout * 1000)), "-S", source, ip]
               if windows else ["ping", "-n", "-c", "1", "-W", str(max(1, int(timeout))), "-I", source, ip])
    started = time.monotonic()
    responsive = False
    latency = None
    detail: list[str] = []
    probe_error = False
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                timeout=timeout + 1, creationflags=0x08000000 if windows else 0)
        responsive = result.returncode == 0 and bool(re.search(r"ttl[= ]\d+", result.stdout, re.I))
        if responsive:
            match = re.search(r"(?:time|thời gian)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", result.stdout, re.I)
            latency = (float(match[2].replace(",", ".")) if match else None)
        detail.append("ICMP phản hồi" if responsive else "ICMP không phản hồi")
    except subprocess.TimeoutExpired:
        detail.append("ICMP hết thời gian chờ")
    except OSError as exc:
        probe_error = True
        detail.append(f"Không chạy được ping: {exc}")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.bind((source, 0))
            tcp_started = time.monotonic()
            sock.connect((ip, 445))
            if not responsive:
                latency = (time.monotonic() - tcp_started) * 1000
            responsive = True
            detail.append("TCP 445 mở (chưa xác minh SMB/chia sẻ)")
    except ConnectionRefusedError:
        responsive = True
        detail.append("TCP 445 từ chối kết nối; máy có phản hồi")
    except OSError as exc:
        detail.append(f"TCP 445 không kết nối: {exc}")
    state = "online" if responsive else ("error" if probe_error else "unresponsive")
    mac = None
    hostname = None
    if responsive and windows:
        try:
            arp = subprocess.run(["arp", "-a", ip], capture_output=True, text=True,
                                 errors="replace", timeout=0.5, creationflags=0x08000000)
            match = re.search(r"\b(?:[0-9a-f]{2}[-:]){5}[0-9a-f]{2}\b", arp.stdout, re.I)
            mac = match.group(0).replace("-", ":").upper() if match else None
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            names = subprocess.run(["nbtstat", "-A", ip], capture_output=True, text=True,
                                   errors="replace", timeout=0.7, creationflags=0x08000000)
            match = re.search(r"^\s*([^\s]+)\s+<00>\s+UNIQUE\b", names.stdout, re.I | re.M)
            hostname = match.group(1) if match else None
        except (OSError, subprocess.TimeoutExpired):
            pass
    return Observation(ip, state, round(latency, 2) if latency is not None else None,
                       "; ".join(detail), mac, hostname)


def scan(config: NetworkConfig, targets: list[str], cancelled: Event,
         on_result: Callable[[Observation], None], probe_fn=probe) -> None:
    # Validate the complete batch before starting any network work.
    validated = list(dict.fromkeys(str(config.validate_target(ip)) for ip in targets))
    if len(validated) > 1024:
        raise ValueError("Tối đa 1024 địa chỉ mỗi lượt quét")

    def run(ip: str) -> Observation | None:
        if cancelled.is_set():
            return None
        return probe_fn(ip, str(config.address))

    with ThreadPoolExecutor(max_workers=24, thread_name_prefix="lan-probe") as pool:
        futures = [pool.submit(run, ip) for ip in validated]
        for future in as_completed(futures):
            if cancelled.is_set():
                for pending in futures:
                    pending.cancel()
                break
            result = future.result()
            if result is not None:
                on_result(result)
