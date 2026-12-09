"""Portable entry point and unattended packaging smoke test."""
import sys
from lan_monitor.app import main

if __name__ == '__main__':
    if '--smoke-test' in sys.argv:
        import os
        import tempfile
        from pathlib import Path
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from lan_monitor.app import MainWindow
        app = QApplication([])
        with tempfile.TemporaryDirectory(prefix='lan-monitor-smoke-') as folder:
            window = MainWindow(Path(folder))
            window.show()
            QTimer.singleShot(500, window.close)
            result = app.exec()
        raise SystemExit(result)
    raise SystemExit(main())
