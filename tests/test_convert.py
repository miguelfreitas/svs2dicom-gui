import json
from pathlib import Path

import pytest

from src.core.converter import convert_slide
from src.core.dicom_verify import verify_series
from src.core.paths import OutputExistsError


def test_conversion_is_deterministic_and_verified(case, slide_file, tmp_path):
    first = convert_slide(case, slide_file, 1, tmp_path / "out1")
    second = convert_slide(case, slide_file, 1, tmp_path / "out2")

    assert first.ok and second.ok
    assert first.study_uid == second.study_uid
    assert first.series_uid == second.series_uid
    assert [Path(path).name for path in first.files] == [
        Path(path).name for path in second.files
    ]

    final = Path(first.final_dir)
    assert final.is_dir()
    assert not list(final.parent.glob("*.partial"))
    assert all(Path(path).is_file() for path in first.files)

    manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["study_instance_uid"] == first.study_uid
    assert manifest["verification"]["ok"] is True
    assert manifest["source"]["sha256_head_tail"]
    assert "SILVA" not in json.dumps(manifest)


def test_existing_output_is_refused(case, slide_file, tmp_path):
    convert_slide(case, slide_file, 1, tmp_path)
    with pytest.raises(OutputExistsError):
        convert_slide(case, slide_file, 1, tmp_path)


def test_verifier_reports_missing_files():
    report = verify_series([])
    assert not report.ok
