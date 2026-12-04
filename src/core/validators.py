"""DICOM value validation using pydicom as the single source of truth."""

from __future__ import annotations

import datetime

from pydicom.config import RAISE
from pydicom.valuerep import VR, validate_value

from src.core.models import SEX_CODES, CaseMetadata, SlideMetadata

NAME_DELIMITERS = "^=\\"


def _check_vr(vr: str, value: str) -> str | None:
    if value == "":
        return None
    try:
        validate_value(vr, value, RAISE)
    except ValueError as error:
        return str(error)
    return None


def _check_name_component(component: str) -> str | None:
    if any(delimiter in component for delimiter in NAME_DELIMITERS):
        return "Name components must not contain ^ = or \\."
    return _check_vr(VR.PN, component)


def validate_case(case: CaseMetadata) -> dict[str, str]:
    errors: dict[str, str] = {}

    def require(field: str, vr: str, value: str, label: str) -> None:
        if not value.strip():
            errors[field] = f"{label} is required."
            return
        problem = _check_vr(vr, value.strip())
        if problem:
            errors[field] = problem

    require("patient_id", VR.LO, case.patient_id, "Patient ID")
    require("accession_number", VR.SH, case.accession_number, "Accession number")
    require("study_id", VR.SH, case.effective_study_id, "Study ID")

    problem = _check_vr(VR.LO, case.study_description.strip())
    if problem:
        errors["study_description"] = problem
    problem = _check_vr(VR.LO, case.manufacturer.strip())
    if problem:
        errors["manufacturer"] = problem
    problem = _check_vr(VR.LO, case.manufacturer_model.strip())
    if problem:
        errors["manufacturer_model"] = problem

    for field, value, label in (
        ("family_name", case.family_name, "Family name"),
        ("given_name", case.given_name, "Given name"),
        ("middle_name", case.middle_name, "Middle name"),
        ("name_prefix", case.name_prefix, "Name prefix"),
        ("name_suffix", case.name_suffix, "Name suffix"),
    ):
        problem = _check_name_component(value.strip())
        if problem:
            errors[field] = problem

    if not case.patient_name:
        errors["family_name"] = "Enter at least a family or a given name."
    else:
        problem = _check_vr(VR.PN, case.patient_name)
        if problem:
            errors["family_name"] = problem

    problem = _check_vr(VR.PN, case.referring_physician_name.strip())
    if problem:
        errors["referring_physician_name"] = problem

    if case.birth_date.strip():
        try:
            datetime.datetime.strptime(case.birth_date.strip(), "%Y%m%d")
        except ValueError:
            errors["birth_date"] = "Birth date must be YYYYMMDD."

    if case.sex not in SEX_CODES:
        errors["sex"] = "Sex must be M, F or O."

    return errors


def validate_slide(slide: SlideMetadata) -> dict[str, str]:
    errors: dict[str, str] = {}

    if not slide.path:
        errors["path"] = "No file selected."
    if not slide.container_identifier.strip():
        errors["container_identifier"] = "Container identifier is required."
    else:
        problem = _check_vr(VR.LO, slide.container_identifier.strip())
        if problem:
            errors["container_identifier"] = problem

    specimen = slide.effective_specimen_identifier
    if not specimen:
        errors["specimen_identifier"] = "Specimen identifier is required."
    else:
        problem = _check_vr(VR.LO, specimen)
        if problem:
            errors["specimen_identifier"] = problem

    if slide.stain not in ("H&E", "PAS", "Giemsa", "Trichrome", "Other"):
        errors["stain"] = "Select a stain."
    elif slide.stain == "Other" and not slide.custom_stain.strip():
        errors["custom_stain"] = "Describe the custom stain."

    problem = _check_vr(VR.LO, slide.series_description.strip())
    if problem:
        errors["series_description"] = problem

    return errors


def validate_batch(case: CaseMetadata, slides: list[SlideMetadata]) -> dict[int, dict[str, str]]:
    """Return per-slide errors, including duplicate container identifiers."""
    errors = {index: validate_slide(slide) for index, slide in enumerate(slides)}
    seen: dict[str, int] = {}
    for index, slide in enumerate(slides):
        key = slide.container_identifier.strip().casefold()
        if not key:
            continue
        if key in seen:
            errors[index]["container_identifier"] = (
                "Duplicate container identifier (also slide "
                f"{seen[key] + 1}); each slide needs a unique identifier."
            )
        else:
            seen[key] = index
    return errors
