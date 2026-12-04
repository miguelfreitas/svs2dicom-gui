"""Application entry point.

Qt attributes are set before the QApplication is created. When frozen, the
PyInstaller ``_internal`` directory is registered for DLL lookup.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _setup_dll_paths() -> None:
    if not getattr(sys, "frozen", False):
        return
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    if hasattr(os, "add_dll_directory"):
        # The returned handle must stay referenced for the directory to remain
        # registered.
        global _DLL_HANDLE
        _DLL_HANDLE = os.add_dll_directory(str(base))
    os.environ["PATH"] = str(base) + os.pathsep + os.environ.get("PATH", "")


def _selftest(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="svs2dicom")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--slide", required=True)
    parser.add_argument("--output")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    from src.cli import selftest

    payload = selftest(args.slide, args.output)
    import json

    text = json.dumps(payload, indent=2, default=str)
    if args.json_out:
        Path(args.json_out).write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        print(text)
    return 0 if payload.get("ok") else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    _setup_dll_paths()

    if "--selftest" in argv:
        return _selftest(argv)

    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    application = QApplication([sys.argv[0], *argv])
    application.setApplicationName("SVS to DICOM")
    application.setOrganizationName("svs2dicom")

    from src.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    if "--smoke-test" in argv:
        from PyQt5.QtCore import QTimer

        QTimer.singleShot(1000, application.quit)
    return application.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
