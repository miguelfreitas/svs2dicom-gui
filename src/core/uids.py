"""Deterministic DICOM UIDs.

The same case and slide always produce the same study, series and instance
UIDs, so re-running a conversion updates the same identity instead of creating
a duplicate study in the PACS.
"""

from __future__ import annotations

import uuid

from pydicom.dataset import Dataset
from pydicom.uid import UID
from wsidicom.metadata import UidGenerator

from src.core.models import CaseMetadata

# Fixed namespace; never change it, or every previously issued UID changes.
_NAMESPACE = uuid.UUID("5b1f4c0e-6a5b-4c2e-9f6a-0d3d6f1b7c21")


def make_uid(*parts: object) -> UID:
    key = "|".join(str(part) for part in parts)
    return UID(f"2.25.{uuid.uuid5(_NAMESPACE, key).int}")


def study_uid(case: CaseMetadata) -> UID:
    return make_uid(
        "study",
        case.accession_number.strip(),
        case.patient_id.strip(),
    )


def series_uid(study: UID, container_identifier: str) -> UID:
    return make_uid("series", study, container_identifier.strip())


def frame_of_reference_uid(series: UID) -> UID:
    return make_uid("frame-of-reference", series)


def dimension_organization_uid(series: UID) -> UID:
    return make_uid("dimension-organization", series)


def pyramid_uid(series: UID) -> UID:
    return make_uid("pyramid", series)


def sample_uid(series: UID) -> UID:
    return make_uid("sample", series)


class DeterministicUidGenerator(UidGenerator):
    """Fills the SOP Instance UID from the identity of the written instance.

    Every other UID is set explicitly in the metadata, so only ``sop_uid``
    is expected to be called.
    """

    def __init__(self, series: UID) -> None:
        self._series = series
        self._counts: dict[tuple, int] = {}

    def study_uid(self, study):  # pragma: no cover - metadata sets it
        return make_uid("study-fallback", self._series)

    def series_uid(self, series):  # pragma: no cover - metadata sets it
        return self._series

    def frame_of_reference_uid(self, metadata):  # pragma: no cover
        return frame_of_reference_uid(self._series)

    def dimension_organization_uid(self, metadata):  # pragma: no cover
        return dimension_organization_uid(self._series)

    def sample_uid(self, sample):  # pragma: no cover
        return sample_uid(self._series)

    def pyramid_uid(self, pyramid):  # pragma: no cover
        return pyramid_uid(self._series)

    def sop_uid(self, dataset: Dataset) -> UID:
        image_type = "|".join(str(value) for value in dataset.get("ImageType", []))
        key = (
            image_type,
            dataset.get("TotalPixelMatrixColumns"),
            dataset.get("TotalPixelMatrixRows"),
            dataset.get("Rows"),
            dataset.get("Columns"),
            dataset.get("NumberOfFrames"),
        )
        index = self._counts.get(key, 0)
        self._counts[key] = index + 1
        return make_uid("sop", self._series, *key, index)

    def concatenation_uid(self, dataset: Dataset) -> UID:  # pragma: no cover
        return make_uid("concatenation", self.sop_uid(dataset))

    def concatenation_source_uid(self, dataset: Dataset) -> UID:  # pragma: no cover
        return make_uid("concatenation-source", self.sop_uid(dataset))

    def annotation_group_uid(self) -> UID:  # pragma: no cover
        return make_uid("annotations", self._series)
