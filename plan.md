# Project Specification: Portable SVS-to-DICOM WSI Converter GUI (rev 2)

## 1. Objective

Desktop GUI for pathologists that converts Aperio `.svs` whole slide images
into DICOM VL Whole Slide Microscopy Image (Supplement 145) series, with
mandatory clinical metadata, preview of the slide label, and a portable
Windows x64 `--onedir` build.

Batch mode means **several slides of the same patient**: patient, study and
accession metadata are entered once per case, while container identifier,
specimen/block identifier and stain are entered per slide. Mixed-case batches
are out of scope; the queue is one case per conversion.

## 2. Verified baseline (measured 2026-12-02)

These were verified on the development host, not assumed:

- `wsidicomizer` 0.33 + `opentile` 0.28 reads SVS natively; OpenSlide and
  `pyturbojpeg` are **not** dependencies of the current engine.
- SVS → DICOM is a lossless repackaging: 130/130 output frames were
  byte-identical to the source JPEG tiles (only even-length NUL padding
  differs). No pixel re-encoding.
- 177 MB / 46k x 33k / 3 levels / 23,220 frames converts in ~1 s, output
  177 MB (JPEG Baseline transfer syntax, SOP Class `1.2.840.10008.5.1.4.1.1.77.1.6`).
- Output instances: 3 VOLUME levels + THUMBNAIL + OVERVIEW + LABEL.
- `SpecificCharacterSet = ISO_IR 192` (UTF-8) is written automatically.
- Output directory must not exist or be empty; non-empty raises `ValueError`.
- There is **no progress or cancellation API** in `wsidicomizer`/`wsidicom`.
- No sample `.svs` exists on the dev host; public OpenSlide test data is used
  for development. Real scanner files are required for final QA.
- Wine 11.22 works in this sandbox after the `personality()` seccomp fix;
  Windows Python 3.12.10 (embeddable) runs, and the Windows wheels install.
  The wine prefix is `~/hg/tmp/wine-svs2dicom` (see §8).

## 3. Locked stack

| Component | Version | Note |
|---|---|---|
| Python (Windows) | 3.12.10 | required by `wsidicomizer` 0.33; embeddable zip used under wine |
| Python (Linux dev) | 3.13 venv | only for core logic/UI smoke tests |
| GUI | PyQt5 5.15.11 | GPL-3.0-only; source and bundle may be published under GPLv3 |
| Engine | `wsidicomizer` 0.33.0 | `wsidicom` 0.38.0, `opentile` 0.28.0, `opentile-jpeg` 0.1.0 |
| Slide reader | `tiffslide` 4.0.0 | previews only; already an engine dependency |
| DICOM | `pydicom` 3.0.2 | validation + post-convert checks |
| Images | `Pillow` 13.x | label/macro conversion to `QImage` |
| Packaging | PyInstaller 6.22.3 | `--onedir`, spec in `packaging/` |

Explicitly **not** used: `openslide-python`, `openslide-bin`,
`pyturbojpeg`, `turbojpeg.dll`. SVS tile reading, label and macro extraction
are covered by `opentile` and `tiffslide`.

## 4. Metadata model

### 4.1 Case-level (shared by all slides)

| Field | Required | wsidicom | DICOM VR / tag |
|---|---|---|---|
| PatientID | yes | `Patient.identifier` | LO (0010,0020), <=64 |
| FamilyName / GivenName / Middle / Prefix / Suffix | family + given yes | `Patient.name` composed `A^B^C^D^E` | PN (0010,0010), 64 **per component** |
| BirthDate | no | `Patient.birth_date` (`date`) | DA (0010,0030) |
| Sex | no | `PatientSex.M/F/O` | CS (0010,0040) |
| AccessionNumber | yes | `Study.accession_number` | SH (0008,0050), <=16 |
| StudyID | default = AccessionNumber | `Study.identifier` | SH (0020,0010), <=16 |
| StudyDescription | no | `Study.description` | LO (0008,1030) |
| ReferringPhysicianName | no | `Study.referring_physician_name` | PN (0008,0090) |
| StudyDate/Time | default from SVS acquisition | `Study.date/time` | DA/TM |
| Manufacturer | no, prefilled from SVS | `Equipment.manufacturer` | LO (0008,0070) |
| ManufacturerModelName | no, prefilled from SVS | `Equipment.model_name` | LO (0008,1090) |
| IncludeConfidential | no (default on) | `include_confidential` | copies label text/barcode/serial |

`StudyInstanceUID` is generated once per case and reused for every slide, so
all slides land in one study. `SeriesNumber` increments per slide.

### 4.2 Slide-level (one row per file)

| Field | Required | wsidicom | DICOM |
|---|---|---|---|
| File | yes | `convert(filepath)` | - |
| ContainerIdentifier | yes | `Slide.identifier` | LO (0040,0512), <=64 |
| SpecimenIdentifier (block) | yes, default = ContainerIdentifier | `SlideSample(identifier=...)` | LO (0040,0551) |
| Stain | yes | `Slide.stainings=[Staining([codes...])]` | CID 8112 coded |
| Custom stain text | only for "Other" | `Staining(description=...)` | free text, not a fake code |
| SeriesDescription | no | `Series.description` | LO (0008,103E) |

### 4.3 Stain mapping (CID 8112, verified codes)

- `H&E` → **two** substances: SCT `12710003` (hematoxylin) + SCT `36879007`
  (water soluble eosin). Never a single "H&E" code.
- `PAS` → `PeriodicAcidSchiffStain`
- `Giemsa` → `GiemsaStain`
- `Trichrome` → `TrichromeStain`
- `Other` → no code; write `Staining(description=<text>)`
- `IHC` is **not** a stain in CID 8112; require a specific marker description
  (e.g. "ER", "Ki-67") under `Other`, or leave the stain empty with a warning.

Passing a plain string to `Staining` writes ValueType `TEXT` under "Using
substance", which does not conform to TID 8001. Use `SpecimenStainsCode`.

### 4.4 Validation (pre-flight, must mirror pydicom)

- Validate every entered value with `pydicom.valuerep.validate_value(vr, value)`
  instead of hand-written length tables (it raises with the correct DICOM limit).
- PN: validate each component separately (64 chars each), not the joined string.
- Strip control characters; reject leading/trailing spaces on LO/SH/UI fields.
- Date: `YYYYMMDD`; Sex: `M/F/O`.
- Duplicate `ContainerIdentifier` across the queue is an error (identical output
  folder / ambiguous specimen).
- Validate output root exists/writable and has free space >= estimated output.
- Do not run conversion until case + all slide rows are valid.

## 5. UIDs and idempotency

- Study UID: deterministic per case via UUIDv5 over
  `accession + patient_id` under a fixed namespace, emitted as `2.25.<int>`
  (valid DICOM UID, <=64 chars). Re-running the same case keeps the same study.
- Series UID: deterministic per slide via UUIDv5 over
  `study_uid + container_identifier`.
- Frame-of-reference, dimension-organization, specimen, pyramid and SOP UIDs:
  use `wsidicom`'s `UidGenerator` with deterministic inputs (series UID + image
  type + instance identity) so a retry overwrites/replaces instead of
  duplicating.
- Implement in `src/core/uids.py`; unit-test that two runs produce identical
  Study/Series/SOP UIDs and that a different container produces different ones.
- `SeriesNumber`: 1..N in queue order.

## 6. Conversion contract

```python
WsiDicomizer.convert(
    filepath,
    output_dir,                  # must not exist or be empty
    metadata=WsiMetadata(...),
    workers=min(8, os.cpu_count()),   # one slide at a time
    include_label=True,
    include_overview=True,
    include_thumbnail=True,
    include_confidential=<case flag>,
    uid_generator=DeterministicUidGenerator(slide_key),
    add_missing_levels=False,    # SVS keeps its stored pyramid
    force_transcoding=False,     # native JPEG tiles pass through
)
```

- Returns a dict of written files (0.33; list in older versions).
- `workers` is the only concurrency knob; no per-slide parallelism.
- No progress callback: UI shows one row per slide with state
  (queued/reading/converting/verifying/done/failed), elapsed time, and the
  result summary. A progress bar is indeterminate per slide.
- Cancellation is not supported by the engine. The UI disables cancel during a
  slide; the core service is structured so it can be moved to a subprocess
  later without changing callers.
- Conversion is transactional: write to
  `<OutputRoot>/<sanitized_accession>_<sanitized_container>.partial/`,
  verify, then rename to the final directory. On failure remove the partial
  directory and report the exception.
- Write `manifest.json` in the final directory: source path, size, mtime,
  SHA-256 of the first and last 1 MiB, Study/Series/SOP UIDs, file list with
  sizes, operator, app version, timestamp, metadata digest, verification result.
  Never include patient name in logs/manifest.

## 7. Output verification

`src/core/dicom_verify.py`, run on every written instance:

- `SOPClassUID == 1.2.840.10008.5.1.4.1.1.77.1.6` for volume/label/overview/thumbnail.
- All instances in a series share `StudyInstanceUID`, `SeriesInstanceUID`,
  `FrameOfReferenceUID`.
- `ImageType` contains exactly one of VOLUME/LABEL/OVERVIEW/THUMBNAIL.
- Volume levels: `NumberOfFrames == ceil(TotalPixelMatrixColumns / Columns) *
  ceil(TotalPixelMatrixRows / Rows)`; ascending `TotalPixelMatrixColumns`.
- No empty value among fields the GUI controls (PatientID, PatientName,
  AccessionNumber, StudyID, ContainerIdentifier, SpecimenIdentifier,
  Modality, Manufacturer, ManufacturerModelName).
- `SpecificCharacterSet == ISO_IR 192`.
- Transfer syntax is encapsulated JPEG Baseline for SVS input.
- Optional: run `dciodvfy`/`dicom3tools` on the output in CI, not in the app.

## 8. Packaging (PyInstaller 6, onedir)

- Spec at `packaging/svs2dicom.spec`; build paths explicit
  (`--workpath build/pyinstaller`, `--distpath dist`).
- PyInstaller 6 layout is `dist/svs2dicom/svs2dicom.exe` + `_internal/`.
  `sys._MEIPASS` points to `_internal`, not the exe directory.
- Required collections (verified necessary):
  `imagecodecs` (68 dynamically imported `.pyd` codecs),
  `opentile`, `opentile_jpeg`, `wsidicom`, `wsidicomizer`,
  `ome_types` (XSL data), `xsdata` and `xsdata_pydantic_basemodel`
  (loaded through an `ome-types` entry point at import time), plus hidden
  imports for `tifffile`.
- Keep DLL registration defensive:
  ```python
  if getattr(sys, "frozen", False):
      base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
      if hasattr(os, "add_dll_directory"):
          _dll_handle = os.add_dll_directory(str(base))  # keep reference
  ```
- Add `--selftest` mode: convert a small SVS supplied with `--slide` to a temp
  directory, verify with pydicom, write JSON, exit 0/1. CI runs the frozen exe
  with `QT_QPA_PLATFORM=offscreen`.
- Wine build pipeline (works in this sandbox):
  ```bash
  export WINEPREFIX=~/hg/tmp/wine-svs2dicom WINEARCH=win64 WINEDEBUG=-all
  wine C:/Python312/python.exe -m PyInstaller --clean --noconfirm packaging/svs2dicom.spec
  wine dist/svs2dicom/svs2dicom.exe --selftest
  ```
- Verified frozen bundle (wine, 2026-12-02): `--selftest` produced 4 verified
  instances and exited 0; `--smoke-test` with `QT_QPA_PLATFORM=offscreen` and
  with the real `qwindows` plugin under Xvfb exited 0. `dist/svs2dicom` is
  ~223 MB; the portable zip is ~94 MB.
- Package the folder with:
  ```bash
  cp LICENSE THIRD_PARTY_NOTICES.md dist/svs2dicom/
  cp -r licenses dist/svs2dicom/
  cd dist && zip -qr svs2dicom-windows-x64.zip svs2dicom
  ```
- Final QA on native Windows 10/11: 4K DPI, UNC paths, long paths, Defender
  scan, PACS ingestion. Wine cannot validate those.
- License: GPL-3.0-only. PyQt5 is GPLv3, so the combined work is GPLv3.
  Publishing the source and the Windows bundle is permitted under GPLv3;
  ship `LICENSE` and `THIRD_PARTY_NOTICES.md` with the zip. A permissive
  license would require replacing PyQt5 with PySide6 (LGPL) first.

## 9. Directory layout

```text
svs2dicom-gui/
├── src/
│   ├── main.py                  # entry point, High-DPI, DLL paths, --selftest
│   ├── cli.py                   # headless convert for tests/CI
│   ├── ui/
│   │   ├── main_window.py       # queue + preview + case/slide forms
│   │   └── preview.py           # PIL -> QPixmap helpers
│   ├── core/
│   │   ├── models.py            # CaseMetadata, SlideMetadata dataclasses
│   │   ├── validators.py        # pydicom-based validation, PN components
│   │   ├── metadata_builder.py  # models -> WsiMetadata
│   │   ├── uids.py              # deterministic UidGenerator
│   │   ├── slide_reader.py      # tiffslide info/label/macro
│   │   ├── converter.py         # transaction, manifest, worker thread
│   │   └── dicom_verify.py      # post-conversion checks
│   └── assets/app_icon.ico
├── packaging/svs2dicom.spec
├── tests/                       # pytest, uses public CMU slides
├── requirements.txt
└── README.md
```

## 10. Milestones and acceptance

1. **Core service** — models, validators, UID policy, converter, verifier, CLI.
   Acceptance: convert both CMU test slides on Linux; run twice and get
   identical Study/Series/SOP UIDs; manifest and verification pass; queue
   rejects invalid PN/LO/SH/stain.
2. **GUI** — PyQt5 window, queue table, label/macro preview, case form, slide
   editor, validation highlighting, conversion log. Acceptance: offscreen
   smoke test creates the window; a real conversion through the UI produces
   the same files as the CLI.
3. **Windows bundle** — PyInstaller under wine; `--selftest` passes from frozen
   exe; dist contains Qt platform plugin, `imagecodecs` codecs, vcruntime.
   Acceptance: exe converts the test slide on wine and the output verifies.
4. **Native Windows QA** — 4K DPI, UNC, long paths, Defender, PACS ingestion
   with real scanner slides.

## 11. Known limits / non-goals

- Only JPEG-compressed Aperio SVS is validated. JPEG 2000 SVS variants would
  need an encoder path and are out of scope.
- No PACS push/STOW; the app writes a folder for import.
- No barcode decoding; ContainerIdentifier is operator-entered (filename shown
  beside it to reduce transcription errors).
- No multi-case batch; one patient per queue.
- No instance splitting/concatenation in v1. The 46k x 33k slide becomes one
  164 MB volume instance; if the target PACS rejects large instances, add
  `ConcatenationByBytes` in a later revision.
- UI language is English in v1; localization is a follow-up.

## 12. Implementation status (2026-12-02)

- Core, GUI, CLI, tests and the PyInstaller spec are implemented under `src/`.
- `pytest`: 18 tests pass (validators, UID determinism, conversion + manifest,
  path sanitization, offscreen UI smoke).
- Linux conversion of the public CMU-1-Small-Region slide produces 4 verified
  instances; the 177 MB CMU-1 slide produces 6 verified instances (3 pyramid
  levels + thumbnail + overview + label) in ~1 s.
- A wine-built `dist/svs2dicom` bundle is ~223 MB (~94 MB zipped); frozen
  `--selftest` and `--smoke-test` both exit 0, including a `qwindows` run under
  Xvfb.
- Remaining: native Windows QA (4K DPI, UNC, long paths, Defender, PACS
  ingestion) and validation with real scanner files from the target site.
