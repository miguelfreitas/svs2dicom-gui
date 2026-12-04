import os

import pytest


def test_window_smoke(monkeypatch):
    pytest.importorskip("PyQt5")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("SVS2DICOM_SILENT", "1")

    from PyQt5.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from src.ui.main_window import MainWindow

    window = MainWindow()
    window._add_paths(["/tmp/example.svs"])
    assert window.table.rowCount() == 1
    assert window.validation_label.text()
    window.close()
    app.processEvents()
