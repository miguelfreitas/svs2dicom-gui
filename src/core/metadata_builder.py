"""Map the UI model to wsidicom metadata."""

from __future__ import annotations

import datetime

from pydicom.uid import UID
from wsidicom.conceptcode import SpecimenStainsCode
from wsidicom.metadata import (
    Equipment,
    Image,
    Label,
    Patient,
    PatientSex,
    Pyramid,
    Series,
    Slide,
    SlideSample,
    Staining,
    Study,
    WsiMetadata,
)

from src.core.models import CaseMetadata, SlideMetadata
from src.core.uids import (
    DeterministicUidGenerator,
    dimension_organization_uid,
    frame_of_reference_uid,
    pyramid_uid,
    sample_uid,
    series_uid,
)

# CID 8112 stain keys. H&E is two substances, never one code.
STAIN_KEYS_BY_NAME = {
    "H&E": ("HematoxylinStain", "WaterSolubleEosinStain"),
    "PAS": ("PeriodicAcidSchiffStain",),
    "Giemsa": ("GiemsaStain",),
    "Trichrome": ("TrichromeStain",),
}


def _stain_code(key: str) -> SpecimenStainsCode:
    meaning = SpecimenStainsCode.cid[key].meaning
    return SpecimenStainsCode(meaning)


def parse_birth_date(value: str) -> datetime.date | None:
    value = value.strip()
    if not value:
        return None
    return datetime.datetime.strptime(value, "%Y%m%d").date()


def build_metadata(
    case: CaseMetadata,
    slide: SlideMetadata,
    study: UID,
    series_number: int,
) -> tuple[WsiMetadata, UID, DeterministicUidGenerator]:
    """Return (metadata, series UID, SOP UID generator series)."""
    series = series_uid(study, slide.container_identifier)
    frame_of_reference = frame_of_reference_uid(series)
    sample = sample_uid(series)
    pyramid = pyramid_uid(series)

    sex = {"M": PatientSex.M, "F": PatientSex.F, "O": PatientSex.O}.get(case.sex)

    patient = Patient(
        name=case.patient_name or None,
        identifier=case.patient_id.strip() or None,
        birth_date=parse_birth_date(case.birth_date),
        sex=sex,
    )
    study_metadata = Study(
        uid=study,
        identifier=case.effective_study_id or None,
        accession_number=case.accession_number.strip() or None,
        description=case.study_description.strip() or None,
        referring_physician_name=case.referring_physician_name.strip() or None,
    )
    series_metadata = Series(
        uid=series,
        number=series_number,
        description=slide.series_description.strip() or None,
    )
    equipment = Equipment(
        manufacturer=case.manufacturer.strip() or None,
        model_name=case.manufacturer_model.strip() or None,
    )

    if slide.stain == "Other":
        staining = Staining([], description=slide.custom_stain.strip() or None)
    else:
        staining = Staining(
            [_stain_code(key) for key in STAIN_KEYS_BY_NAME[slide.stain]]
        )

    slide_metadata = Slide(
        identifier=slide.container_identifier.strip(),
        stainings=[staining],
        samples=[
            SlideSample(
                identifier=slide.effective_specimen_identifier,
                uid=sample,
            )
        ],
    )

    metadata = WsiMetadata(
        study=study_metadata,
        series=series_metadata,
        patient=patient,
        equipment=equipment,
        slide=slide_metadata,
        pyramid=Pyramid(uid=pyramid, image=Image(), optical_paths=[]),
        label=Label(),
        frame_of_reference_uid=frame_of_reference,
        dimension_organization_uids=[dimension_organization_uid(series)],
    )
    return metadata, series, DeterministicUidGenerator(series)
