"""Headless conversion and frozen-bundle self test."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from src.core.converter import convert_slide, result_to_dict
from src.core.models import CaseMetadata, SlideMetadata
from src.core.validators import validate_case, validate_slide


def _name_parts(value: str) -> dict[str, str]:
    components = value.split("^")
    components += [""] * (5 - len(components))
    keys = ("family_name", "given_name", "middle_name", "name_prefix", "name_suffix")
    return dict(zip(keys, components[:5]))


def selftest(slide_path: str, output: str | None = None) -> dict:
    case = CaseMetadata(
        patient_id="SELFTEST-001",
        family_name="SELFTEST",
        given_name="PATIENT",
        accession_number="SELFTEST-ACC",
        study_id="SELFTEST-ACC",
        study_description="SVS to DICOM self test",
        manufacturer="Leica Biosystems",
        manufacturer_model="Aperio",
    )
    slide = SlideMetadata(
        path=slide_path,
        container_identifier="SELFTEST-SLIDE",
        specimen_identifier="SELFTEST-BLOCK",
        stain="H&E",
    )
    errors = {**validate_case(case), **validate_slide(slide)}
    if errors:
        return {"ok": False, "errors": errors}

    if output:
        result = convert_slide(case, slide, 1, output)
    else:
        with tempfile.TemporaryDirectory(prefix="svs2dicom-selftest-") as temp:
            result = convert_slide(case, slide, 1, temp)
            payload = result_to_dict(result)
            payload["final_dir"] = str(result.final_dir)
            return payload
    return result_to_dict(result)


def _convert(args: argparse.Namespace) -> int:
    case = CaseMetadata(
        patient_id=args.patient_id,
        accession_number=args.accession,
        study_id=args.study_id,
        study_description=args.study_description,
        referring_physician_name=args.referring_physician,
        sex=args.sex,
        birth_date=args.birth_date,
        manufacturer=args.manufacturer,
        manufacturer_model=args.manufacturer_model,
        include_confidential=not args.deidentify,
        **_name_parts(args.patient_name),
    )
    slide = SlideMetadata(
        path=args.slide,
        container_identifier=args.container,
        specimen_identifier=args.specimen,
        stain=args.stain,
        custom_stain=args.custom_stain,
        series_description=args.series_description,
    )
    errors = {**validate_case(case), **validate_slide(slide)}
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2))
        return 2

    result = convert_slide(case, slide, 1, args.output, workers=args.workers)
    print(json.dumps(result_to_dict(result), indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="svs2dicom")
    subparsers = parser.add_subparsers(dest="command", required=True)

    test = subparsers.add_parser("selftest", help="Convert a slide with test metadata.")
    test.add_argument("--slide", required=True)
    test.add_argument("--output")
    test.add_argument("--json-out")

    convert = subparsers.add_parser("convert", help="Convert one slide.")
    convert.add_argument("--slide", required=True)
    convert.add_argument("--output", required=True)
    convert.add_argument("--patient-id", required=True)
    convert.add_argument("--patient-name", required=True, help="FAMILY^GIVEN^MIDDLE^PREFIX^SUFFIX")
    convert.add_argument("--accession", required=True)
    convert.add_argument("--container", required=True)
    convert.add_argument("--specimen", default="")
    convert.add_argument("--stain", default="H&E")
    convert.add_argument("--custom-stain", default="")
    convert.add_argument("--study-id", default="")
    convert.add_argument("--study-description", default="")
    convert.add_argument("--referring-physician", default="")
    convert.add_argument("--series-description", default="")
    convert.add_argument("--sex", default="")
    convert.add_argument("--birth-date", default="")
    convert.add_argument("--manufacturer", default="")
    convert.add_argument("--manufacturer-model", default="")
    convert.add_argument("--workers", type=int, default=None)
    convert.add_argument("--deidentify", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "selftest":
        payload = selftest(args.slide, args.output)
        text = json.dumps(payload, indent=2, default=str)
        if args.json_out:
            Path(args.json_out).write_text(text, encoding="utf-8")
        if sys.stdout is not None:
            print(text)
        return 0 if payload.get("ok") else 1
    return _convert(args)


if __name__ == "__main__":
    raise SystemExit(main())
