from src.core.models import CaseMetadata
from src.core.uids import series_uid, study_uid


def test_uids_are_deterministic(case: CaseMetadata):
    first = study_uid(case)
    assert first == study_uid(case)
    assert len(str(first)) <= 64
    assert str(first).startswith("2.25.")
    assert series_uid(first, "SLIDE-1") == series_uid(first, "SLIDE-1")
    assert series_uid(first, "SLIDE-1") != series_uid(first, "SLIDE-2")


def test_different_cases_differ(case: CaseMetadata):
    other = CaseMetadata(
        patient_id=case.patient_id,
        accession_number="ACC-002",
    )
    assert study_uid(case) != study_uid(other)
