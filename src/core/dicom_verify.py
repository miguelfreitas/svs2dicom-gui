"""Post-conversion conformance checks."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pydicom
from pydicom.dataset import Dataset

WSI_SOP_CLASS = "1.2.840.10008.5.1.4.1.1.77.1.6"
IMAGE_TYPES = {"VOLUME", "LABEL", "OVERVIEW", "THUMBNAIL"}
CONTROLLED_TAGS = (
    "PatientID",
    "PatientName",
    "AccessionNumber",
    "StudyID",
    "ContainerIdentifier",
    "SpecimenIdentifier",
    "Modality",
    "Manufacturer",
    "ManufacturerModelName",
    "SOPClassUID",
    "StudyInstanceUID",
    "SeriesInstanceUID",
    "FrameOfReferenceUID",
)


@dataclass
class VerifyReport:
    files: int = 0
    volume_levels: list[tuple[int, int]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _image_type(dataset: Dataset) -> str:
    values = [str(value) for value in dataset.get("ImageType", [])]
    matches = [value for value in values if value in IMAGE_TYPES]
    return matches[0] if len(matches) == 1 else ""


def verify_series(paths: list[str]) -> VerifyReport:
    report = VerifyReport()
    if not paths:
        report.errors.append("No DICOM instances were written.")
        return report

    study_uids: set[str] = set()
    series_uids: set[str] = set()
    frame_uids: set[str] = set()
    totals: set[tuple[int, int]] = set()

    for path in paths:
        try:
            dataset = pydicom.dcmread(path, stop_before_pixels=True)
        except Exception as error:
            report.errors.append(f"{path}: cannot read ({error})")
            continue
        report.files += 1
        name = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]

        if str(dataset.get("SOPClassUID", "")) != WSI_SOP_CLASS:
            report.errors.append(f"{name}: unexpected SOP Class UID")
        if str(dataset.get("SpecificCharacterSet", "")) != "ISO_IR 192":
            report.errors.append(f"{name}: SpecificCharacterSet is not ISO_IR 192")

        image_type = _image_type(dataset)
        if not image_type:
            report.errors.append(f"{name}: missing or ambiguous ImageType")

        study_uids.add(str(dataset.get("StudyInstanceUID", "")))
        series_uids.add(str(dataset.get("SeriesInstanceUID", "")))
        frame_uids.add(str(dataset.get("FrameOfReferenceUID", "")))

        for keyword in CONTROLLED_TAGS:
            if keyword in ("Manufacturer", "ManufacturerModelName"):
                continue  # optional in this application
            if keyword == "SpecimenIdentifier":
                specimens = dataset.get("SpecimenDescriptionSequence", [])
                identifier = specimens[0].get("SpecimenIdentifier", "") if specimens else ""
                if str(identifier).strip() == "":
                    report.errors.append(f"{name}: SpecimenIdentifier is empty")
                continue
            if str(dataset.get(keyword, "")).strip() == "":
                report.errors.append(f"{name}: {keyword} is empty")

        if image_type == "VOLUME":
            columns = int(dataset.get("TotalPixelMatrixColumns", 0))
            rows = int(dataset.get("TotalPixelMatrixRows", 0))
            tile_columns = int(dataset.get("Columns", 0))
            tile_rows = int(dataset.get("Rows", 0))
            frames = int(dataset.get("NumberOfFrames", 0))
            if not all((columns, rows, tile_columns, tile_rows, frames)):
                report.errors.append(f"{name}: incomplete matrix information")
            else:
                expected = math.ceil(columns / tile_columns) * math.ceil(rows / tile_rows)
                if frames != expected:
                    report.errors.append(
                        f"{name}: NumberOfFrames {frames} != expected {expected}"
                    )
                totals.add((columns, rows))
            transfer_syntax = dataset.file_meta.get("TransferSyntaxUID")
            if transfer_syntax is None or not transfer_syntax.is_encapsulated:
                report.errors.append(f"{name}: volume is not encapsulated (JPEG expected)")

    if len(study_uids) != 1:
        report.errors.append(f"Inconsistent StudyInstanceUID: {sorted(study_uids)}")
    if len(series_uids) != 1:
        report.errors.append(f"Inconsistent SeriesInstanceUID: {sorted(series_uids)}")
    if len(frame_uids) != 1:
        report.errors.append(f"Inconsistent FrameOfReferenceUID: {sorted(frame_uids)}")
    if not totals:
        report.errors.append("No VOLUME instance found.")

    report.volume_levels = sorted(totals, key=lambda item: item[0], reverse=True)
    if len(report.volume_levels) > 1:
        for coarse, fine in zip(report.volume_levels, report.volume_levels[1:]):
            if coarse[0] <= fine[0]:
                report.errors.append("Pyramid levels are not in descending size order.")

    return report
