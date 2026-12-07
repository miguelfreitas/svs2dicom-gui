import os
import time

import pytest


def _app():
    from PyQt5.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _wait_for(app, predicate, timeout=30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def window(monkeypatch, tmp_path):
    pytest.importorskip("PyQt5")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("SVS2DICOM_SILENT", "1")

    from src.ui.main_window import MainWindow

    app = _app()
    created = []

    def make():
        instance = MainWindow(session_path=tmp_path / "session.json")
        created.append(instance)
        return instance

    yield app, make

    for instance in created:
        instance.close()
    app.processEvents()


def test_window_smoke(window):
    app, make = window
    instance = make()
    instance._add_paths(["/tmp/example.svs"])
    assert instance.table.rowCount() == 1
    assert instance.validation_label.text()
    assert _wait_for(app, lambda: instance._preview_worker is None)
    instance.close()
    app.processEvents()


def test_preview_worker_can_be_restarted(window):
    app, make = window
    instance = make()
    instance._add_paths(["/tmp/missing-a.svs"])
    assert _wait_for(app, lambda: instance._preview_worker is None)
    # A second selection used to touch the already deleted worker wrapper.
    instance._add_paths(["/tmp/missing-b.svs"])
    assert _wait_for(app, lambda: instance._preview_worker is None)
    assert "Could not read slide" in instance.preview_info.text()
    instance.close()
    app.processEvents()


def test_metadata_is_remembered(window):
    app, make = window
    first = make()
    first.case_edits["patient_id"].setText("PID-42")
    first.case_edits["family_name"].setText("DOE")
    first._add_paths(["/tmp/remember.svs"])
    first.slide_edits["container_identifier"].setText("SLIDE-7")
    first.slide_edits["specimen_identifier"].setText("BLOCK-3")
    first.stain_combo.setCurrentIndex(first.stain_combo.findData("PAS"))
    first.close()
    app.processEvents()

    second = make()
    assert second.case_edits["patient_id"].text() == "PID-42"
    assert second.case_edits["family_name"].text() == "DOE"
    second._add_paths(["/tmp/remember.svs"])
    assert second.slides[0].container_identifier == "SLIDE-7"
    assert second.slides[0].specimen_identifier == "BLOCK-3"
    assert second.slides[0].stain == "PAS"
    second.close()
    app.processEvents()
