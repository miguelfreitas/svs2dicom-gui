import pytest

from src.core.models import CaseMetadata, SlideMetadata
from src.core.validators import validate_batch, validate_case, validate_slide


def test_valid_case_and_slide(case, slide):
    assert validate_case(case) == {}
    assert validate_slide(slide) == {}


def test_patient_name_is_validated_per_component(case):
    case.family_name = "A" * 70
    assert "family_name" in validate_case(case)


def test_name_components_reject_delimiters(case):
    case.given_name = "JO^SE"
    assert "given_name" in validate_case(case)


def test_lo_and_sh_lengths(case):
    case.patient_id = "P" * 65
    case.accession_number = "A" * 17
    errors = validate_case(case)
    assert "patient_id" in errors
    assert "accession_number" in errors


def test_birth_date_and_sex(case):
    case.birth_date = "1970-05-06"
    case.sex = "X"
    errors = validate_case(case)
    assert "birth_date" in errors
    assert "sex" in errors


def test_optional_fields(case):
    case.study_description = "D" * 65
    case.manufacturer = "M" * 65
    errors = validate_case(case)
    assert "study_description" in errors
    assert "manufacturer" in errors


def test_custom_stain_requires_description():
    slide = SlideMetadata(
        path="x.svs",
        container_identifier="C",
        specimen_identifier="S",
        stain="Other",
    )
    assert "custom_stain" in validate_slide(slide)


def test_unknown_stain_is_rejected():
    slide = SlideMetadata(
        path="x.svs",
        container_identifier="C",
        specimen_identifier="S",
        stain="IHC",
    )
    assert "stain" in validate_slide(slide)


def test_duplicate_container_identifiers(case):
    slides = [
        SlideMetadata(path="a.svs", container_identifier="SAME", specimen_identifier="S"),
        SlideMetadata(path="b.svs", container_identifier="same", specimen_identifier="S"),
    ]
    errors = validate_batch(case, slides)
    assert "container_identifier" in errors[1]
