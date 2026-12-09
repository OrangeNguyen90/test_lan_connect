import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import ipaddress
import time
from PySide6.QtWidgets import QApplication
from lan_monitor.network import NetworkConfig
from lan_monitor.scanner import Observation
import lan_monitor.app as ui


def test_window_scan_monitor_stop_and_persistence(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    config = NetworkConfig('Ethernet', ipaddress.IPv4Address('4.70.114.10'), ipaddress.IPv4Network('4.70.114.0/24'))
    monkeypatch.setattr(ui, 'discover_networks', lambda: [config])
    def fake_scan(config, targets, cancelled, callback):
        for ip in targets:
            if cancelled.is_set(): break
            callback(Observation(ip, 'online', 1.0, 'test'))
    monkeypatch.setattr(ui, 'scan', fake_scan)
    window = ui.MainWindow(tmp_path)
    assert window.gateway.text() == '4.70.114.1'
    assert window.dns.text() == '4.70.255.202'
    window.start_ip.setText('4.70.114.2')
    window.end_ip.setText('4.70.114.3')
    window.start_monitor()
    deadline = time.monotonic() + 5
    while window.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.worker is None
    assert window.table.rowCount() == 2
    assert window.progress.value() == 2
    assert window.timer.isActive()
    assert len(window.db.history('4.70.114.2')) == 1
    window.stop_scan()
    assert not window.timer.isActive()
    assert window.once.isEnabled()
    window.close()
    reopened = ui.MainWindow(tmp_path)
    assert reopened.table.rowCount() == 2
    reopened.close()

def test_close_waits_for_active_worker(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    config = NetworkConfig('Ethernet', ipaddress.IPv4Address('4.70.114.10'), ipaddress.IPv4Network('4.70.114.0/24'))
    monkeypatch.setattr(ui, 'discover_networks', lambda: [config])
    def wait_for_cancel(config, targets, cancelled, callback):
        assert cancelled.wait(3)
    monkeypatch.setattr(ui, 'scan', wait_for_cancel)
    window = ui.MainWindow(tmp_path)
    window.start_ip.setText('4.70.114.2')
    window.end_ip.setText('4.70.114.3')
    window.start_scan()
    window.close()
    deadline = time.monotonic() + 5
    while window.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.worker is None
    assert window.closing
    assert not window.timer.isActive()


def test_interface_change_blocks_scan(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    config = NetworkConfig('Ethernet', ipaddress.IPv4Address('4.70.114.10'), ipaddress.IPv4Network('4.70.114.0/24'))
    monkeypatch.setattr(ui, 'discover_networks', lambda: [config])
    window = ui.MainWindow(tmp_path)
    monkeypatch.setattr(ui, 'discover_networks', lambda: [])
    warnings = []
    monkeypatch.setattr(ui.QMessageBox, 'warning', lambda *args: warnings.append(args[-1]))
    window.start_monitor()
    assert window.worker is None and not window.monitoring
    assert warnings and 'Card mạng' in warnings[0]
    window.close()
