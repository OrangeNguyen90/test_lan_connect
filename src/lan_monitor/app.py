"""Vietnamese desktop UI with cancellable background monitoring."""
from __future__ import annotations
import ipaddress
import sys
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from PySide6.QtCore import QSettings, QStandardPaths, QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget)
from .database import Database
from .network import discover_networks
from .report import export_csv
from .scanner import scan

STATES = {'online': 'Online', 'unresponsive': 'Không phản hồi', 'error': 'Lỗi kiểm tra', 'unknown': 'Chưa rõ'}

def local_time(value):
    """Render a stored SQLite UTC timestamp in the PC's local timezone."""
    if not value:
        return '—'
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except ValueError:
        return str(value)

class ScanWorker(QThread):
    observed = Signal(object)
    failed = Signal(str)
    def __init__(self, config, targets, parent=None):
        super().__init__(parent)
        self.config, self.targets = config, targets
        self.cancelled = Event()
    def run(self):
        try:
            scan(self.config, self.targets, self.cancelled, self.observed.emit)
        except Exception as exc:
            self.failed.emit(str(exc))

class MainWindow(QMainWindow):
    def __init__(self, data_dir: Path | None = None):
        super().__init__()
        self.setWindowTitle('LAN Monitor Pro')
        self.resize(1150, 760)
        self.setMinimumSize(920, 650)
        data_dir = data_dir or Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        self.db = Database(data_dir / 'monitor.db')
        self.db.prune()
        self.settings = QSettings(str(data_dir / 'settings.ini'), QSettings.Format.IniFormat)
        self.worker = None
        self.monitoring = self.closing = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.start_scan)
        self.networks = []
        page = QWidget()
        page.setObjectName('page')
        layout = QVBoxLayout(page)
        title = QLabel('LAN MONITOR PRO · Giám sát mạng nội bộ')
        title.setObjectName('title')
        title.setStyleSheet('font-size: 22px; font-weight: bold; padding: 10px')
        layout.addWidget(title)
        form = QFormLayout()
        self.interfaces = QComboBox()
        self.interfaces.currentIndexChanged.connect(self.select_network)
        form.addRow('Card mạng / subnet:', self.interfaces)
        self.gateway = QLineEdit(str(self.settings.value('gateway', '4.70.114.1')))
        self.dns = QLineEdit(str(self.settings.value('dns', '4.70.255.202')))
        form.addRow('Gateway tham chiếu:', self.gateway)
        form.addRow('DNS tham chiếu:', self.dns)
        self.start_ip, self.end_ip = QLineEdit(), QLineEdit()
        form.addRow('Quét từ IP:', self.start_ip)
        form.addRow('Đến IP:', self.end_ip)
        self.interval = QSpinBox()
        self.interval.setRange(10, 3600)
        self.interval.setValue(int(self.settings.value('interval', 60)))
        self.interval.setSuffix(' giây sau mỗi lượt')
        form.addRow('Chu kỳ giám sát:', self.interval)
        layout.addLayout(form)
        layout.addWidget(QLabel('Gateway/DNS là tham chiếu, không thay đổi Windows. DNS ngoài subnet không được quét.'))
        buttons = QHBoxLayout()
        self.refresh, self.once = QPushButton('Nhận diện lại'), QPushButton('Quét một lượt')
        self.monitor, self.stop = QPushButton('Bắt đầu giám sát'), QPushButton('Dừng')
        self.export = QPushButton('Xuất CSV')
        for button in (self.refresh, self.once, self.monitor, self.stop, self.export):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.refresh.clicked.connect(self.refresh_networks)
        self.once.clicked.connect(self.start_scan)
        self.monitor.clicked.connect(self.start_monitor)
        self.stop.clicked.connect(self.stop_scan)
        self.export.clicked.connect(self.export_report)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['IP', 'Tên PC', 'Địa chỉ MAC', 'Trạng thái', 'Lần cuối online', 'Cập nhật'])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.cellDoubleClicked.connect(self.show_history)
        layout.addWidget(self.table, 1)
        layout.addWidget(QLabel('Nhấp đúp thiết bị để xem lịch sử. Không phản hồi không đồng nghĩa máy đã tắt.'))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(300)
        self.log.setMaximumHeight(130)
        layout.addWidget(self.log)
        self.setCentralWidget(page)
        self.setStyleSheet('''
            QWidget#page { background: #f3f6fb; color: #172b4d; font-family: "Segoe UI"; font-size: 10pt; }
            QLabel { color: #42526e; }
            QLabel#title { color: #143b68; font-size: 19pt; font-weight: 700; padding: 8px 4px; }
            QLineEdit, QComboBox, QSpinBox, QTextEdit { background: #fff; border: 1px solid #cbd5e1; border-radius: 5px; padding: 6px; }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #3b82f6; }
            QPushButton { background: #e7eef8; color: #173b67; border: 1px solid #cfdaea; border-radius: 5px; padding: 8px 12px; font-weight: 600; }
            QPushButton:hover { background: #d9e7f8; }
            QPushButton:disabled { color: #94a3b8; background: #edf1f6; }
            QPushButton[text="Bắt đầu giám sát"], QPushButton[text="Quét một lượt"] { background: #1d4ed8; color: white; border-color: #1d4ed8; }
            QPushButton[text="Bắt đầu giám sát"]:hover, QPushButton[text="Quét một lượt"]:hover { background: #1e40af; }
            QPushButton[text="Dừng"] { background: #fee2e2; color: #991b1b; border-color: #fecaca; }
            QTableWidget { background: white; alternate-background-color: #f7f9fc; border: 1px solid #d8e0eb; gridline-color: #e6ebf2; }
            QHeaderView::section { background: #e8eef7; color: #334b68; padding: 8px; border: none; border-bottom: 1px solid #cfdaea; font-weight: 700; }
            QProgressBar { background: #e2e8f0; border: none; border-radius: 4px; height: 9px; }
            QProgressBar::chunk { background: #3b82f6; border-radius: 4px; }
        ''')
        self.refresh_networks()
        self.render_devices()
        self.set_busy(False)

    def refresh_networks(self):
        try:
            self.networks = discover_networks()
        except Exception as exc:
            QMessageBox.warning(self, 'Nhận diện mạng', str(exc))
            self.networks = []
        self.interfaces.blockSignals(True)
        self.interfaces.clear()
        for config in self.networks:
            self.interfaces.addItem(f'{config.interface}: {config.address} / {config.network}')
        self.interfaces.blockSignals(False)
        try:
            gateway = ipaddress.IPv4Address(self.gateway.text())
            selected = next((i for i, n in enumerate(self.networks) if gateway in n.network), 0)
        except ValueError:
            selected = 0
        self.interfaces.setCurrentIndex(selected if self.networks else -1)
        self.select_network(self.interfaces.currentIndex())

    def select_network(self, index):
        targets = self.networks[index].suggested_targets if 0 <= index < len(self.networks) else ()
        self.start_ip.setText(str(targets[0]) if targets else '')
        self.end_ip.setText(str(targets[-1]) if targets else '')

    def set_busy(self, busy):
        for widget in (self.interfaces, self.gateway, self.dns, self.start_ip, self.end_ip,
                       self.interval, self.refresh, self.once, self.monitor):
            widget.setEnabled(not busy)
        self.stop.setEnabled(busy)

    def start_monitor(self):
        self.monitoring = True
        self.start_scan()

    def start_scan(self):
        if self.worker is not None:
            return
        try:
            index = self.interfaces.currentIndex()
            if index < 0:
                raise ValueError('Chưa có card mạng IPv4 hoạt động')
            config = self.networks[index]
            if config not in discover_networks():
                raise ValueError('Card mạng đã thay đổi. Hãy nhận diện lại trước khi quét.')
            gateway = str(ipaddress.IPv4Address(self.gateway.text().strip()))
            dns = str(ipaddress.IPv4Address(self.dns.text().strip()))
            start = int(config.validate_target(self.start_ip.text().strip()))
            end = int(config.validate_target(self.end_ip.text().strip()))
            if end < start or end - start >= 1024:
                raise ValueError('Dải IP phải tăng dần và không quá 1024 địa chỉ')
            targets = [str(ipaddress.IPv4Address(ip)) for ip in range(start, end + 1) if ip != int(config.address)]
            for ip in targets:
                config.validate_target(ip)
            self.settings.setValue('gateway', gateway)
            self.settings.setValue('dns', dns)
            self.settings.setValue('interval', self.interval.value())
            self.settings.sync()
        except (ValueError, RuntimeError, OSError) as exc:
            self.monitoring = False
            self.set_busy(False)
            QMessageBox.warning(self, 'Không thể quét', str(exc))
            return
        self.set_busy(True)
        self.progress.setRange(0, len(targets))
        self.progress.setValue(0)
        self.log.append(f'Bắt đầu kiểm tra {len(targets)} IP trên {config.interface}.')
        self.worker = ScanWorker(config, targets, self)
        self.worker.observed.connect(self.record_observation)
        self.worker.failed.connect(self.scan_failed)
        self.worker.finished.connect(self.scan_finished)
        self.worker.start()

    def record_observation(self, observation):
        try:
            previous = self.db.connection.execute('SELECT state FROM devices WHERE ip=?', (observation.ip,)).fetchone()
            self.db.record(observation.ip, observation.state, observation.latency_ms,
                           observation.detail, observation.hostname, observation.mac)
        except Exception as exc:
            self.scan_failed(f'Không lưu được dữ liệu: {exc}')
            self.stop_scan()
            return
        if previous and previous[0] != observation.state:
            self.log.append(f'CẢNH BÁO {observation.ip}: {STATES.get(previous[0], previous[0])} → {STATES[observation.state]}')
            QApplication.beep()
        self.progress.setValue(self.progress.value() + 1)

    def scan_failed(self, message):
        self.monitoring = False
        self.log.append('Lỗi: ' + message)

    def scan_finished(self):
        cancelled = self.worker.cancelled.is_set()
        self.worker.deleteLater()
        self.worker = None
        try:
            self.render_devices()
            self.db.prune()
        except Exception as exc:
            self.scan_failed(str(exc))
        self.log.append('Đã dừng quét.' if cancelled else 'Đã kết thúc lượt quét.')
        if self.closing:
            self.close()
        elif self.monitoring:
            self.timer.start(self.interval.value() * 1000)
        else:
            self.set_busy(False)

    def stop_scan(self):
        self.monitoring = False
        self.timer.stop()
        if self.worker:
            self.worker.cancelled.set()
            self.log.append('Đang dừng, chờ các kiểm tra đang chạy kết thúc…')
        else:
            self.set_busy(False)

    def render_devices(self):
        rows = sorted(self.db.devices(), key=lambda row: ipaddress.IPv4Address(row[0]))
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if c == 3:
                    label = STATES.get(value, value)
                elif c in (1, 2):
                    label = str(value or 'Chưa nhận diện')
                elif c in (4, 5):
                    label = local_time(value)
                else:
                    label = str(value or '—')
                item = QTableWidgetItem(label)
                if c == 3:
                    item.setBackground(QColor({'online': '#dcfce7', 'unresponsive': '#fef3c7', 'error': '#fee2e2'}.get(value, '#e2e8f0')))
                    item.setForeground(QColor({'online': '#166534', 'unresponsive': '#92400e', 'error': '#991b1b'}.get(value, '#475569')))
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        for column, width in ((0, 105), (1, 150), (2, 150)):
            self.table.setColumnWidth(column, max(width, self.table.columnWidth(column)))

    def show_history(self, row, _column):
        ip = self.table.item(row, 0).text()
        dialog = QDialog(self)
        dialog.setWindowTitle(f'Lịch sử {ip} · giờ địa phương')
        dialog.resize(900, 450)
        layout = QVBoxLayout(dialog)
        text = QTextEdit()
        text.setReadOnly(True)
        lines = []
        for when, state, latency, detail in self.db.history(ip):
            latency_text = str(latency) if latency is not None else '—'
            lines.append(f'{local_time(when)} | {STATES.get(state, state)} | {latency_text} ms\n{detail or ""}')
        text.setPlainText('\n\n'.join(lines))
        layout.addWidget(text)
        dialog.exec()

    def export_report(self):
        filename, _ = QFileDialog.getSaveFileName(self, 'Xuất danh sách thiết bị', 'lan-monitor.csv', 'CSV (*.csv)')
        if filename:
            try:
                rows = [(*row[:4], local_time(row[4]), local_time(row[5])) for row in self.db.devices()]
                export_csv(Path(filename), rows)
                self.log.append('Đã xuất báo cáo: ' + filename)
            except OSError as exc:
                QMessageBox.warning(self, 'Xuất CSV thất bại', str(exc))

    def closeEvent(self, event):
        self.timer.stop()
        if self.worker is not None:
            self.closing = True
            self.stop_scan()
            event.ignore()
            return
        self.db.close()
        event.accept()

def main():
    app = QApplication(sys.argv)
    app.setOrganizationName('LANMonitor')
    app.setApplicationName('LAN Monitor Pro')
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == '__main__':
    raise SystemExit(main())
