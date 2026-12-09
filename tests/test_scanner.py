import ipaddress
import subprocess
from threading import Event
from types import SimpleNamespace
import pytest
from lan_monitor.network import NetworkConfig
from lan_monitor.scanner import Observation, probe, scan
from lan_monitor.report import export_csv


def config(address='4.70.114.10', network='4.70.114.0/24'):
    return NetworkConfig('Ethernet', ipaddress.IPv4Address(address), ipaddress.IPv4Network(network))

@pytest.mark.parametrize('ip', ['4.70.114.0', '4.70.114.255', '4.70.114.10', '4.70.255.202', '::1'])
def test_invalid_targets(ip):
    with pytest.raises(ValueError):
        config().validate_target(ip)

def test_small_subnet_excludes_broadcast():
    c = config('4.70.114.130', '4.70.114.128/25')
    assert c.suggested_targets[0] == ipaddress.IPv4Address('4.70.114.129')
    assert all(c.validate_target(str(ip)) for ip in c.suggested_targets)

def test_large_subnet_stays_in_current_octet():
    assert str(config(network='4.70.0.0/16').suggested_targets[0]) == '4.70.114.2'

def test_scan_validates_batch_before_probing():
    calls = []
    with pytest.raises(ValueError):
        scan(config(), ['4.70.114.2', '8.8.8.8'], Event(), calls.append, lambda *args: calls.append(args))
    assert calls == []

def test_scan_deduplicates_and_cancels():
    rows = []
    fake = lambda ip, source: Observation(ip, 'online', 1, source)
    scan(config(), ['4.70.114.2'] * 2, Event(), rows.append, fake)
    assert len(rows) == 1
    stop = Event()
    stop.set()
    scan(config(), ['4.70.114.3'], stop, rows.append, fake)
    assert len(rows) == 1

class Socket:
    error = TimeoutError()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def settimeout(self, value): pass
    def bind(self, value): pass
    def connect(self, value):
        if self.error: raise self.error

@pytest.mark.parametrize('output,code,error,state', [
    ('Reply TTL=128 time=2ms', 0, TimeoutError(), 'online'),
    ('Destination host unreachable', 0, TimeoutError(), 'unresponsive'),
    ('', 1, None, 'online'),
    ('', 1, ConnectionRefusedError(), 'online'),
])
def test_probe_evidence(monkeypatch, output, code, error, state):
    import lan_monitor.scanner as scanner
    monkeypatch.setattr(scanner.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=output, returncode=code))
    sock = Socket()
    sock.error = error
    monkeypatch.setattr(scanner.socket, 'socket', lambda *a: sock)
    assert probe('4.70.114.2', '4.70.114.10').state == state

def test_missing_ping_is_error(monkeypatch):
    import lan_monitor.scanner as scanner
    def missing(*a, **k): raise FileNotFoundError('ping')
    monkeypatch.setattr(scanner.subprocess, 'run', missing)
    monkeypatch.setattr(scanner.socket, 'socket', lambda *a: Socket())
    assert probe('4.70.114.2', '4.70.114.10').state == 'error'

def test_export_escapes_formulas(tmp_path):
    path = tmp_path / 'out.csv'
    export_csv(path, [('=1+1', 'online', None, '@bad')])
    text = path.read_text(encoding='utf-8-sig')
    assert "'=1+1" in text and "'@bad" in text
