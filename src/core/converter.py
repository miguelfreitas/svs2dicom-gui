"""Conversion service: metadata -> wsidicomizer -> verification -> manifest."""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from pydicom.uid import UID
from wsidicomizer import WsiDicomizer

from src import __version__
from src.core.dicom_verify import VerifyReport, verify_series
from src.core.metadata_builder import build_metadata
from src.core.models import CaseMetadata, SlideMetadata
from src.core.paths import (
    OutputExistsError,
    free_space_bytes,
    output_dir_for,
    sha256_head_tail,
)
from src.core.uids import study_uid as make_study_uid


class ConversionError(RuntimeError):
    pass


@dataclass
class ConversionResult:
    final_dir: str
    files: list[str]
    study_uid: str
    series_uid: str
    elapsed_seconds: float
    report: VerifyReport

    @property
    def ok(self) -> bool:
        return self.report.ok


def default_workers() -> int:
    return max(1, min(8, os.cpu_count() or 4))


def _write_manifest(
    directory: Path,
    case: CaseMetadata,
    slide: SlideMetadata,
    result: ConversionResult,
) -> None:
    source = Path(slide.path)
    stat = source.stat()
    payload = {
        "app_version": __version__,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "path": str(source),
            "size": stat.st_size,
            "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "sha256_head_tail": sha256_head_tail(source),
        },
        "case": {
            "accession_number": case.accession_number,
            "study_id": case.effective_study_id,
            "patient_id": case.patient_id,
            "manufacturer": case.manufacturer,
            "manufacturer_model": case.manufacturer_model,
            "include_confidential": case.include_confidential,
        },
        "slide": {
            "container_identifier": slide.container_identifier,
            "specimen_identifier": slide.effective_specimen_identifier,
            "stain": slide.stain,
            "custom_stain": slide.custom_stain,
        },
        "study_instance_uid": result.study_uid,
        "series_instance_uid": result.series_uid,
        "dicom_files": [
            {"name": Path(path).name, "size": Path(path).stat().st_size}
            for path in result.files
        ],
        "verification": {
            "ok": result.report.ok,
            "errors": result.report.errors,
            "warnings": result.report.warnings,
            "volume_levels": result.report.volume_levels,
        },
    }
    (directory / "manifest.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def convert_slide(
    case: CaseMetadata,
    slide: SlideMetadata,
    series_number: int,
    output_root: str | Path,
    workers: int | None = None,
    study: UID | None = None,
) -> ConversionResult:
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    source = Path(slide.path)
    if not source.is_file():
        raise ConversionError(f"Slide not found: {source}")
    required = int(source.stat().st_size * 1.25) + 64 * 1024 * 1024
    if free_space_bytes(output_root) < required:
        raise ConversionError("Not enough free disk space for the output.")

    study = study or make_study_uid(case)
    final_dir = output_dir_for(output_root, case.accession_number, slide.container_identifier)
    if final_dir.exists():
        raise OutputExistsError(
            f"Output folder already exists: {final_dir}. "
            "Remove it or choose another output folder."
        )

    partial_dir = final_dir.with_name(final_dir.name + ".partial")
    if partial_dir.exists():
        shutil.rmtree(partial_dir)
    partial_dir.mkdir(parents=True)

    started = time.monotonic()
    try:
        metadata, series, uid_generator = build_metadata(case, slide, study, series_number)
        written = WsiDicomizer.convert(
            str(source),
            str(partial_dir),
            metadata=metadata,
            workers=workers or default_workers(),
            include_label=True,
            include_overview=True,
            include_thumbnail=True,
            include_confidential=case.include_confidential,
            uid_generator=uid_generator,
            add_missing_levels=False,
            force_transcoding=False,
        )
        files = sorted(str(path) for path in written)
        missing = [path for path in files if not Path(path).is_file()]
        if missing:
            raise ConversionError(f"Converter reported missing files: {missing}")

        report = verify_series(files)
        if not report.ok:
            raise ConversionError(
                "Conversion produced non-conforming DICOM: " + "; ".join(report.errors[:5])
            )

        result = ConversionResult(
            final_dir=str(final_dir),
            files=files,
            study_uid=str(study),
            series_uid=str(series),
            elapsed_seconds=round(time.monotonic() - started, 3),
            report=report,
        )
        _write_manifest(partial_dir, case, slide, result)
        partial_dir.rename(final_dir)
        result.files = [str(final_dir / Path(path).name) for path in files]
        return result
    except Exception:
        shutil.rmtree(partial_dir, ignore_errors=True)
        raise


def result_to_dict(result: ConversionResult) -> dict:
    payload = asdict(result)
    payload["ok"] = result.ok
    return payload
