"""Main window: slide queue, previews, case and slide metadata, conversion."""

from __future__ import annotations

import copy
import os
from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QSettings, QStandardPaths, Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.converter import ConversionResult, convert_slide, default_workers
from src.core.models import STAIN_LABELS, CaseMetadata, SlideMetadata
from src.core.session_store import CASE_FIELDS, SLIDE_FIELDS, SessionStore, path_key
from src.core.slide_reader import SlideInfo, read_slide
from src.core.uids import study_uid as make_study_uid
from src.core.validators import validate_batch, validate_case
from src.ui.preview import pil_to_pixmap

COLUMNS = ("File", "Container", "Specimen", "Stain", "Status")
STATUS_COLORS = {
    "Incomplete": QColor("#fff3e0"),
    "Ready": QColor("#e8f5e9"),
    "Queued": QColor("#e3f2fd"),
    "Converting": QColor("#fff9c4"),
    "Done": QColor("#c8e6c9"),
    "Failed": QColor("#ffcdd2"),
}


def default_session_path() -> Path:
    """Per-user JSON file holding the last case and known slide entries."""
    base = QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation)
    return (Path(base) if base else Path.home()) / "svs2dicom" / "session.json"


class PreviewWorker(QThread):
    loaded = pyqtSignal(str, object)
    failed = pyqtSignal(str, str)

    def __init__(self, path: str) -> None:
        super().__init__()
        self._path = path

    def run(self) -> None:
        try:
            self.loaded.emit(self._path, read_slide(self._path))
        except Exception as error:  # noqa: BLE001 - reported to the user
            self.failed.emit(self._path, str(error))


class ConvertWorker(QThread):
    slide_started = pyqtSignal(int)
    slide_done = pyqtSignal(int, object)
    slide_failed = pyqtSignal(int, str)
    all_done = pyqtSignal(int, int)

    def __init__(
        self,
        case: CaseMetadata,
        slides: list[SlideMetadata],
        output_root: str,
        workers: int,
    ) -> None:
        super().__init__()
        self._case = case
        self._slides = slides
        self._output_root = output_root
        self._workers = workers

    def run(self) -> None:
        study = make_study_uid(self._case)
        succeeded = 0
        failed = 0
        for index, slide in enumerate(self._slides):
            self.slide_started.emit(index)
            try:
                result = convert_slide(
                    self._case,
                    slide,
                    index + 1,
                    self._output_root,
                    workers=self._workers,
                    study=study,
                )
            except Exception as error:  # noqa: BLE001 - reported per slide
                failed += 1
                self.slide_failed.emit(index, str(error))
            else:
                succeeded += 1
                self.slide_done.emit(index, result)
        self.all_done.emit(succeeded, failed)


class MainWindow(QWidget):
    def __init__(self, session_path: str | Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("SVS to DICOM converter")
        self.setAcceptDrops(True)

        self.case = CaseMetadata()
        self.slides: list[SlideMetadata] = []
        self._status_by_row: list[str] = []
        self._case_errors: dict[str, str] = {}
        self._slide_errors: dict[int, dict[str, str]] = {}
        self._loading = False
        self._busy = False
        self._silent = bool(os.environ.get("SVS2DICOM_SILENT"))
        self._worker: ConvertWorker | None = None
        self._preview_worker: PreviewWorker | None = None
        self._pending_preview_path: str | None = None
        self._preview_cache: dict[str, SlideInfo] = {}
        self._store = SessionStore(session_path or default_session_path())

        self._build_ui()
        self._load_settings()
        self._refresh_validation()

    # ---------------------------------------------------------------- layout

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_right())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    def _build_left(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        slide_group = QGroupBox("Slides (one patient / one case)")
        slide_layout = QVBoxLayout(slide_group)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 64)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 90)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        slide_layout.addWidget(self.table)
        buttons = QHBoxLayout()
        self.add_button = QPushButton("Add slides...")
        self.add_button.clicked.connect(self._add_slides)
        self.remove_button = QPushButton("Remove")
        self.remove_button.clicked.connect(self._remove_selected)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self._clear_slides)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.clear_button)
        buttons.addStretch(1)
        slide_layout.addLayout(buttons)
        layout.addWidget(slide_group, 2)

        preview_group = QGroupBox("Slide preview")
        preview_layout = QVBoxLayout(preview_group)
        self.preview_tabs = QTabWidget()
        self.label_view = QLabel("No slide selected")
        self.macro_view = QLabel("No slide selected")
        self.thumbnail_view = QLabel("No slide selected")
        for view in (self.label_view, self.macro_view, self.thumbnail_view):
            view.setAlignment(Qt.AlignCenter)
            view.setMinimumSize(360, 420)
            view.setStyleSheet("background: #fafafa;")
        self.preview_tabs.addTab(self.label_view, "Label")
        self.preview_tabs.addTab(self.macro_view, "Macro")
        self.preview_tabs.addTab(self.thumbnail_view, "Overview")
        preview_layout.addWidget(self.preview_tabs)
        self.preview_info = QLabel("Select a slide to inspect it.")
        self.preview_info.setWordWrap(True)
        preview_layout.addWidget(self.preview_info)
        layout.addWidget(preview_group, 3)

        return panel

    def _build_right(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        tabs = QTabWidget()
        self.meta_tabs = tabs

        case_tab = QWidget()
        case_tab_layout = QVBoxLayout(case_tab)
        case_scroll = QScrollArea()
        case_scroll.setWidgetResizable(True)
        case_container = QWidget()
        case_container_layout = QVBoxLayout(case_container)
        case_scroll.setWidget(case_container)
        case_tab_layout.addWidget(case_scroll)
        tabs.addTab(case_tab, "Case")

        case_group = QGroupBox("Case metadata (shared by all slides)")
        self.case_group = case_group
        case_form = QFormLayout(case_group)
        self.case_edits: dict[str, QLineEdit] = {}

        self._case_line(case_form, "Patient ID *", "patient_id", "MRN")
        self._case_line(case_form, "Family name *", "family_name")
        self._case_line(case_form, "Given name", "given_name")
        self._case_line(case_form, "Middle name", "middle_name")
        self._case_line(case_form, "Name prefix", "name_prefix")
        self._case_line(case_form, "Name suffix", "name_suffix")
        self._case_line(case_form, "Birth date", "birth_date", "YYYYMMDD")
        self.sex_combo = QComboBox()
        for code, label in (("", "-"), ("M", "Male"), ("F", "Female"), ("O", "Other")):
            self.sex_combo.addItem(label, code)
        self.sex_combo.currentIndexChanged.connect(self._on_sex_changed)
        case_form.addRow("Sex", self.sex_combo)
        self._case_line(case_form, "Accession number *", "accession_number", "max 16 chars")
        self._case_line(case_form, "Study ID", "study_id", "defaults to accession number")
        self._case_line(case_form, "Study description", "study_description")
        self._case_line(case_form, "Referring physician", "referring_physician_name")
        self._case_line(case_form, "Manufacturer", "manufacturer")
        self._case_line(case_form, "Model name", "manufacturer_model")
        self.confidential_check = QCheckBox("Copy label text, barcode and device serial number")
        self.confidential_check.setChecked(True)
        self.confidential_check.toggled.connect(self._on_confidential_toggled)
        case_form.addRow("Confidential", self.confidential_check)
        case_container_layout.addWidget(case_group)
        case_container_layout.addStretch(1)

        self.slide_group = QGroupBox("Selected slide metadata")
        self.slide_group.setEnabled(False)
        slide_form = QFormLayout(self.slide_group)
        self.slide_edits: dict[str, QLineEdit] = {}
        self._slide_line(slide_form, "Container ID *", "container_identifier", "sticker / barcode")
        self._slide_line(slide_form, "Specimen / block *", "specimen_identifier", "defaults to container ID")
        self.stain_combo = QComboBox()
        for key, label in STAIN_LABELS.items():
            self.stain_combo.addItem(label, key)
        self.stain_combo.currentIndexChanged.connect(self._on_stain_changed)
        slide_form.addRow("Stain *", self.stain_combo)
        self.custom_stain_edit = QLineEdit()
        self.custom_stain_edit.setPlaceholderText("Required for 'Other'")
        self.custom_stain_edit.textChanged.connect(
            lambda text: self._on_slide_edit("custom_stain", text)
        )
        slide_form.addRow("Custom stain", self.custom_stain_edit)
        self._slide_line(slide_form, "Series description", "series_description")

        slide_tab = QWidget()
        slide_tab_layout = QVBoxLayout(slide_tab)
        slide_tab_layout.addWidget(self.slide_group)
        slide_tab_layout.addStretch(1)
        tabs.addTab(slide_tab, "Selected slide")

        output_group = QGroupBox("Output")
        output_layout = QFormLayout(output_group)
        output_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Choose an output folder")
        self.output_edit.textChanged.connect(self._update_convert_button)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._choose_output)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(browse)
        output_layout.addRow("Folder", output_row)
        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(1, 16)
        self.workers_spin.setValue(default_workers())
        output_layout.addRow("Workers", self.workers_spin)

        layout.addWidget(tabs, 1)
        layout.addWidget(output_group)

        self.validation_label = QLabel()
        self.validation_label.setWordWrap(True)
        self.validation_label.setStyleSheet("color: #b71c1c;")
        layout.addWidget(self.validation_label)

        self.convert_button = QPushButton("Convert")
        self.convert_button.setMinimumHeight(36)
        self.convert_button.clicked.connect(self._start_conversion)
        layout.addWidget(self.convert_button)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        log_group = QGroupBox("Log")
        log_group.setMaximumHeight(170)
        log_layout = QVBoxLayout(log_group)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        log_layout.addWidget(self.log)
        layout.addWidget(log_group)
        return panel

    def _case_line(
        self, form: QFormLayout, label: str, attr: str, placeholder: str = ""
    ) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.textChanged.connect(lambda text, key=attr: self._on_case_edit(key, text))
        form.addRow(label, edit)
        self.case_edits[attr] = edit
        return edit

    def _slide_line(
        self, form: QFormLayout, label: str, attr: str, placeholder: str = ""
    ) -> QLineEdit:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.textChanged.connect(lambda text, key=attr: self._on_slide_edit(key, text))
        form.addRow(label, edit)
        self.slide_edits[attr] = edit
        return edit

    # ---------------------------------------------------------------- events

    def _on_case_edit(self, attr: str, text: str) -> None:
        if self._loading:
            return
        setattr(self.case, attr, text)
        self._invalidate_statuses()
        self._refresh_validation()

    def _on_slide_edit(self, attr: str, text: str) -> None:
        if self._loading:
            return
        row = self.table.currentRow()
        if not 0 <= row < len(self.slides):
            return
        setattr(self.slides[row], attr, text)
        self._invalidate_statuses()
        self._update_row(row)
        self._refresh_validation()

    def _invalidate_statuses(self) -> None:
        for index, status in enumerate(self._status_by_row):
            if status in ("Done", "Failed", "Queued", "Converting"):
                self._status_by_row[index] = "Incomplete"

    def _on_sex_changed(self) -> None:
        if self._loading:
            return
        self.case.sex = str(self.sex_combo.currentData() or "")
        self._invalidate_statuses()
        self._refresh_validation()

    def _on_confidential_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self.case.include_confidential = checked

    def _on_stain_changed(self) -> None:
        if self._loading:
            return
        row = self.table.currentRow()
        if not 0 <= row < len(self.slides):
            return
        stain = str(self.stain_combo.currentData())
        self.slides[row].stain = stain
        self.custom_stain_edit.setEnabled(stain == "Other")
        self._invalidate_statuses()
        self._update_row(row)
        self._refresh_validation()

    def _on_selection_changed(self) -> None:
        row = self.table.currentRow()
        if not 0 <= row < len(self.slides):
            self._load_slide_form(-1)
            return
        self._load_slide_form(row)
        self.meta_tabs.setCurrentIndex(1)
        self._start_preview(self.slides[row].path)

    def _load_slide_form(self, row: int) -> None:
        self._loading = True
        try:
            if row < 0:
                self.slide_group.setEnabled(False)
                for edit in self.slide_edits.values():
                    edit.clear()
                self.custom_stain_edit.clear()
                return
            slide = self.slides[row]
            self.slide_group.setEnabled(True)
            for attr, edit in self.slide_edits.items():
                edit.setText(getattr(slide, attr))
            index = self.stain_combo.findData(slide.stain)
            self.stain_combo.setCurrentIndex(max(0, index))
            self.custom_stain_edit.setText(slide.custom_stain)
            self.custom_stain_edit.setEnabled(slide.stain == "Other")
        finally:
            self._loading = False

    def _update_row(self, row: int) -> None:
        if not 0 <= row < len(self.slides):
            return
        slide = self.slides[row]
        values = (
            Path(slide.path).name,
            slide.container_identifier,
            slide.effective_specimen_identifier,
            slide.stain_label,
            self._status_by_row[row] if row < len(self._status_by_row) else "",
        )
        for column, value in enumerate(values):
            item = self.table.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(row, column, item)
            item.setText(value)
        item = self.table.item(row, 4)
        if item is not None:
            item.setBackground(
                STATUS_COLORS.get(item.text(), QColor("#ffffff"))
            )

    def _refresh_validation(self) -> None:
        self._case_errors = validate_case(self.case)
        self._slide_errors = validate_batch(self.case, self.slides)

        for attr, edit in self.case_edits.items():
            self._style(edit, self._case_errors.get(attr))

        row = self.table.currentRow()
        if 0 <= row < len(self.slides):
            for attr, edit in self.slide_edits.items():
                self._style(edit, self._slide_errors.get(row, {}).get(attr))
            self._style(self.custom_stain_edit, self._slide_errors.get(row, {}).get("custom_stain"))

        while len(self._status_by_row) < len(self.slides):
            self._status_by_row.append("Incomplete")
        del self._status_by_row[len(self.slides):]

        for index in range(len(self.slides)):
            current = self._status_by_row[index]
            if current in ("Incomplete", "Ready"):
                self._status_by_row[index] = "Incomplete" if self._slide_errors.get(index) else "Ready"
                self._update_row(index)

        messages: list[str] = []
        if self._case_errors:
            messages.append("Case: " + "; ".join(self._case_errors.values()))
        for index, errors in sorted(self._slide_errors.items()):
            if errors:
                messages.append(f"Slide {index + 1}: " + "; ".join(errors.values()))
        if not messages and not self.slides:
            messages.append("Add at least one .svs file.")
        self.validation_label.setText("\n".join(messages[:4]))
        self._update_convert_button()

    @staticmethod
    def _style(widget: QWidget, error: str | None) -> None:
        if error:
            widget.setStyleSheet("border: 1px solid #c62828;")
            widget.setToolTip(error)
        else:
            widget.setStyleSheet("")
            widget.setToolTip("")

    def _update_convert_button(self) -> None:
        if not hasattr(self, "convert_button"):
            return
        ready = (
            not self._busy
            and bool(self.slides)
            and not self._case_errors
            and not any(self._slide_errors.values())
            and bool(self.output_edit.text().strip())
        )
        self.convert_button.setEnabled(ready)

    # ---------------------------------------------------------------- slides

    def _add_slides(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add Aperio slides", "", "Aperio slides (*.svs);;All files (*)"
        )
        self._add_paths(paths)

    def _add_paths(self, paths: list[str]) -> None:
        existing = {
            os.path.normcase(os.path.abspath(slide.path)) for slide in self.slides
        }
        added = False
        for path in paths:
            if not path.lower().endswith(".svs"):
                continue
            key = os.path.normcase(os.path.abspath(path))
            if key in existing:
                continue
            existing.add(key)
            slide = SlideMetadata(path=path)
            self._apply_stored_slide(slide)
            self.slides.append(slide)
            row = self.table.rowCount()
            self.table.insertRow(row)
            self._status_by_row.append("Incomplete")
            self._update_row(row)
            added = True
        if added:
            self.table.selectRow(len(self.slides) - 1)
            self._refresh_validation()

    def _remove_selected(self) -> None:
        row = self.table.currentRow()
        if not 0 <= row < len(self.slides):
            return
        del self.slides[row]
        del self._status_by_row[row]
        self.table.removeRow(row)
        self._load_slide_form(-1)
        if self.slides:
            self.table.selectRow(min(row, len(self.slides) - 1))
        self._refresh_validation()

    def _clear_slides(self) -> None:
        if not self.slides:
            return
        if (
            QMessageBox.question(
                self, "Clear slides", "Remove all slides from the queue?"
            )
            != QMessageBox.Yes
        ):
            return
        self.slides.clear()
        self._status_by_row.clear()
        self.table.setRowCount(0)
        self._load_slide_form(-1)
        self._refresh_validation()

    # ---------------------------------------------------------------- preview

    def _start_preview(self, path: str) -> None:
        if path in self._preview_cache:
            self._show_preview(self._preview_cache[path])
            return
        self._pending_preview_path = path
        self._pump_preview()

    def _pump_preview(self) -> None:
        if self._preview_worker is not None or self._pending_preview_path is None:
            return
        path = self._pending_preview_path
        self._pending_preview_path = None
        self.preview_info.setText("Reading slide...")
        worker = PreviewWorker(path)
        worker.loaded.connect(self._on_preview_loaded)
        worker.failed.connect(self._on_preview_failed)
        worker.finished.connect(self._on_preview_finished)
        self._preview_worker = worker
        worker.start()

    def _on_preview_finished(self) -> None:
        worker = self._preview_worker
        self._preview_worker = None
        if worker is not None:
            worker.deleteLater()
        # A row selected while the previous slide was being read.
        self._pump_preview()

    def _on_preview_loaded(self, path: str, info: SlideInfo) -> None:
        self._preview_cache[path] = info
        if 0 <= self.table.currentRow() < len(self.slides):
            if self.slides[self.table.currentRow()].path == path:
                self._show_preview(info)

    def _on_preview_failed(self, path: str, message: str) -> None:
        if 0 <= self.table.currentRow() < len(self.slides):
            if self.slides[self.table.currentRow()].path == path:
                self.preview_info.setText(f"Could not read slide: {message}")

    def _show_preview(self, info: SlideInfo) -> None:
        self.preview_info.setText(info.summary)
        self._set_image(
            self.label_view, info.label, "No label image in this slide"
        )
        self._set_image(
            self.macro_view, info.macro, "No macro image in this slide"
        )
        self._set_image(
            self.thumbnail_view, info.thumbnail, "No overview image available"
        )

    @staticmethod
    def _set_image(view: QLabel, image: Image.Image | None, empty_text: str) -> None:
        if image is None:
            view.setPixmap(QPixmap())
            view.setText(empty_text)
            return
        view.setText("")
        view.setPixmap(pil_to_pixmap(image, 620, 420))

    # ---------------------------------------------------------------- output

    def _choose_output(self) -> None:
        start = self.output_edit.text().strip() or str(
            Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation))
        )
        directory = QFileDialog.getExistingDirectory(self, "Output folder", start)
        if directory:
            self.output_edit.setText(directory)

    def _load_settings(self) -> None:
        settings = QSettings("svs2dicom", "svs2dicom-gui")
        self.output_edit.setText(str(settings.value("output_root", "")))
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        self._loading = True
        try:
            for attr, value in self._store.case.items():
                setattr(self.case, attr, value)
            for attr, edit in self.case_edits.items():
                edit.setText(getattr(self.case, attr))
            self.sex_combo.setCurrentIndex(max(0, self.sex_combo.findData(self.case.sex)))
            self.confidential_check.setChecked(self.case.include_confidential)
        finally:
            self._loading = False

    def _save_settings(self) -> None:
        settings = QSettings("svs2dicom", "svs2dicom-gui")
        settings.setValue("output_root", self.output_edit.text().strip())
        settings.setValue("geometry", self.saveGeometry())

    def _apply_stored_slide(self, slide: SlideMetadata) -> None:
        stored = self._store.slides.get(path_key(slide.path))
        if not stored:
            return
        for attr in SLIDE_FIELDS:
            if attr in stored:
                setattr(slide, attr, stored[attr])

    def _save_session(self) -> None:
        case = {attr: getattr(self.case, attr) for attr in CASE_FIELDS}
        slides = [
            (slide.path, {attr: getattr(slide, attr) for attr in SLIDE_FIELDS})
            for slide in self.slides
        ]
        try:
            self._store.remember(case, slides)
        except OSError as error:
            self.log.appendPlainText(f"Could not save session data: {error}")

    # ---------------------------------------------------------------- convert

    def _start_conversion(self) -> None:
        if self._busy:
            return
        self._refresh_validation()
        if not self.convert_button.isEnabled():
            return
        output = Path(self.output_edit.text().strip()).expanduser()
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            if self._silent:
                self.log.appendPlainText(f"Output folder error: {error}")
            else:
                QMessageBox.critical(self, "Output folder", str(error))
            return

        self._busy = True
        self._status_by_row = ["Queued"] * len(self.slides)
        for row in range(len(self.slides)):
            self._update_row(row)
        self._set_controls_enabled(False)
        self.progress.setVisible(True)
        self.log.appendPlainText(f"Converting {len(self.slides)} slide(s) to {output}")

        self._worker = ConvertWorker(
            copy.deepcopy(self.case),
            [copy.deepcopy(slide) for slide in self.slides],
            str(output),
            self.workers_spin.value(),
        )
        self._worker.slide_started.connect(self._on_slide_started)
        self._worker.slide_done.connect(self._on_slide_done)
        self._worker.slide_failed.connect(self._on_slide_failed)
        self._worker.all_done.connect(self._on_all_done)
        self._worker.finished.connect(self._worker.deleteLater)
        self._worker.start()

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.add_button,
            self.remove_button,
            self.clear_button,
            self.table,
            self.case_group,
            self.slide_group,
            self.output_edit,
            self.workers_spin,
        ):
            widget.setEnabled(enabled)
        self.convert_button.setEnabled(False)
        if enabled:
            self._load_slide_form(self.table.currentRow())
            self._update_convert_button()

    def _on_slide_started(self, row: int) -> None:
        self._status_by_row[row] = "Converting"
        self._update_row(row)

    def _on_slide_done(self, row: int, result: ConversionResult) -> None:
        self._status_by_row[row] = "Done"
        self._update_row(row)
        self.log.appendPlainText(
            f"[{row + 1}] {self.slides[row].name}: {len(result.files)} instances, "
            f"{result.elapsed_seconds:.1f}s -> {result.final_dir}"
        )

    def _on_slide_failed(self, row: int, message: str) -> None:
        self._status_by_row[row] = "Failed"
        self._update_row(row)
        self.log.appendPlainText(f"[{row + 1}] {self.slides[row].name}: FAILED: {message}")

    def _on_all_done(self, succeeded: int, failed: int) -> None:
        self._busy = False
        self._worker = None
        self.progress.setVisible(False)
        self._set_controls_enabled(True)
        self.log.appendPlainText(f"Finished: {succeeded} succeeded, {failed} failed.")
        if self._silent:
            return
        if failed:
            QMessageBox.warning(
                self,
                "Conversion finished with errors",
                f"{succeeded} slide(s) converted, {failed} failed. See the log.",
            )
        else:
            QMessageBox.information(
                self, "Conversion finished", f"{succeeded} slide(s) converted."
            )

    # ---------------------------------------------------------------- window

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if any(
            url.toLocalFile().lower().endswith(".svs")
            for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.toLocalFile().lower().endswith(".svs")
        ]
        if paths:
            self._add_paths(paths)
            event.acceptProposedAction()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._busy:
            QMessageBox.warning(
                self,
                "Conversion running",
                "Wait for the current conversion to finish before closing.",
            )
            event.ignore()
            return
        worker = self._preview_worker
        self._preview_worker = None
        self._pending_preview_path = None
        if worker is not None:
            worker.wait(5000)
        self._save_settings()
        self._save_session()
        event.accept()
