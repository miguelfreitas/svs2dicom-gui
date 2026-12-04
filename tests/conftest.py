import os

import pytest

from src.core.models import CaseMetadata, SlideMetadata


@pytest.fixture
def slide_path() -> str:
    path = os.environ.get("SVS2DICOM_TEST_SLIDE")
    if not path or not os.path.isfile(path):
        pytest.skip("Set SVS2DICOM_TEST_SLIDE to a small .svs file to run conversion tests")
    return path


@pytest.fixture
def case() -> CaseMetadata:
    return CaseMetadata(
        patient_id="TEST-001",
        family_name="SILVA",
        given_name="JOSE",
        birth_date="19700506",
        sex="M",
        accession_number="ACC-001",
        study_id="ACC-001",
        study_description="Conversion test",
        manufacturer="Leica Biosystems",
        manufacturer_model="Aperio",
    )


@pytest.fixture
def slide() -> SlideMetadata:
    return SlideMetadata(
        path="slide.svs",
        container_identifier="SLIDE-001",
        specimen_identifier="BLOCK-001",
        stain="H&E",
    )


@pytest.fixture
def slide_file(slide_path: str) -> SlideMetadata:
    return SlideMetadata(
        path=slide_path,
        container_identifier="SLIDE-001",
        specimen_identifier="BLOCK-001",
        stain="H&E",
    )
