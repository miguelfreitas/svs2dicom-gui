# SVS to DICOM converter

Windows desktop converter for Aperio `.svs` whole slide images. It writes DICOM
VL Whole Slide Microscopy Image (Supplement 145) series using
[`wsidicomizer`](https://github.com/imi-bigpicture/wsidicomizer) / `opentile`.
JPEG-compressed SVS tiles are repackaged without re-encoding.

The application is built for one patient/case per queue: patient, study and
accession metadata are shared, while container identifier, specimen identifier
and stain are entered per slide.

## Requirements

- Windows 10/11 x64 for the packaged app.
- Python 3.12 for the Windows build (the current `wsidicomizer` requires >= 3.12).
- Python 3.13 on Linux for development is fine (tested).

PyQt5 is GPLv3. The application is therefore licensed GPL-3.0-only; the
source in this repository is the corresponding source for the published Windows
bundle. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.

## Development on Linux

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

# public 1.9 MB test slide
curl -L -o tests/data/CMU-1-Small-Region.svs \
  https://openslide.cs.cmu.edu/download/openslide-testdata/Aperio/CMU-1-Small-Region.svs

SVS2DICOM_TEST_SLIDE=tests/data/CMU-1-Small-Region.svs \
QT_QPA_PLATFORM=offscreen .venv/bin/pytest
```

Run the GUI (needs a display):

```bash
.venv/bin/python -m src.main
```

Headless conversion:

```bash
.venv/bin/python -m src.cli selftest \
  --slide tests/data/CMU-1-Small-Region.svs \
  --output /tmp/svs-out
```

## Metadata

Case-level: Patient ID, patient name components, birth date, sex, accession
number, study ID (defaults to accession), study description, referring
physician, manufacturer/model, confidential-metadata switch.

Slide-level: container identifier (sticker/barcode), specimen/block identifier
(defaults to the container identifier), stain, series description.

Validation uses `pydicom.valuerep.validate_value`, so VR limits are the DICOM
limits. `PatientName` is validated **per component** (64 characters each), not
as one string. Duplicate container identifiers in one queue are rejected.

Stains are written as CID 8112 coded concepts:

| Selection | Coded substances |
|---|---|
| H&E | SCT 12710003 hematoxylin + SCT 36879007 water soluble eosin |
| PAS | SCT 255808002 periodic acid Schiff |
| Giemsa | SCT 373646006 Giemsa |
| Trichrome | SCT 406989007 trichrome |
| Other | free-text processing step description |

"IHC" is not a stain in CID 8112; describe the marker under "Other".

## Output

```text
<output>/<accession>_<container>/
├── <SOPInstanceUID>.dcm   # volume levels, label, overview, thumbnail
└── manifest.json
```

- The conversion writes to `<name>.partial/`, runs verification, then renames
  to the final folder. Interrupted runs never look complete.
- Existing output folders are refused; remove them or choose another root.
- Study/Series/instance UIDs are deterministic: re-running the same case and
  container yields the same identities, so a retry does not create a duplicate
  study in the PACS.
- `manifest.json` records the source fingerprint, UIDs, file list, verification
  result and no patient name.
- No instance splitting/concatenation is done. A 46k x 33k SVS becomes one
  volume instance of roughly the source size (164 MB in the test slide). If the
  PACS rejects large instances, add `ConcatenationByBytes` later.

## UI

- Add `.svs` files with the button or by drag and drop.
- Select a row to inspect the label, macro and overview and to edit its
  container/specimen/stain fields. Selecting a row while another slide is still
  being read queues the new preview instead of dropping it.
- Case fields and per-slide fields are remembered. On start the case form
  shows the previous session's values; adding a previously entered `.svs` file
  restores its container/specimen/stain by absolute path. Entries live in
  `session.json` under the user's config directory
  (`~/.config/svs2dicom/session.json` on Linux,
  `%LOCALAPPDATA%\svs2dicom\session.json` on Windows). That file contains
  patient identifiers in plain text and is never uploaded anywhere.
- The Convert button stays disabled until the case and every slide are valid
  and an output folder is set.
- Each slide shows Queued/Converting/Done/Failed and elapsed time. The engine
  has no progress callback, so the progress bar is indeterminate.

## Windows build under wine

The wine prefix used during development:

```bash
export WINEPREFIX=~/hg/tmp/wine-svs2dicom
export WINEARCH=win64
export WINEDEBUG=-all
wineboot -i
```

Windows Python 3.12.10 embeddable is installed at `C:\Python312`. The Python
installer aborts under wine with exit code 0x582, so the embeddable zip is used:

```bash
curl -L -o python-3.12.10-embed-amd64.zip \
  https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip
unzip -q python-3.12.10-embed-amd64.zip -d "$WINEPREFIX/drive_c/Python312"
sed -i 's/^#import site/import site/' "$WINEPREFIX/drive_c/Python312/python312._pth"
wine C:/Python312/python.exe get-pip.py
wine C:/Python312/python.exe -m pip install -r requirements.txt pyinstaller==6.22.3
```

Build and self-test:

```bash
wine C:/Python312/python.exe -m PyInstaller --clean --noconfirm \
  --workpath build/pyinstaller --distpath dist packaging/svs2dicom.spec

wine dist/svs2dicom/svs2dicom.exe --selftest \
  --slide Z:/home/you/slides/test.svs --json-out Z:/tmp/selftest.json
```

`--selftest` converts with fixed metadata into a temporary directory, verifies
the output and writes JSON. Exit code 0 means success. This is how the frozen
bundle is checked in CI.

`--smoke-test` starts the GUI and exits after one second; run it with
`QT_QPA_PLATFORM=offscreen` to verify that Qt plugins load in the bundle.

Package the portable folder:

```bash
cp LICENSE README.md THIRD_PARTY_NOTICES.md CHANGELOG.md dist/svs2dicom/
cp -r licenses dist/svs2dicom/
cd dist && zip -qr svs2dicom-windows-x64.zip svs2dicom
```

The unpacked bundle is ~223 MB; the zip is ~94 MB.

PyInstaller 6 produces `dist/svs2dicom/svs2dicom.exe` plus `_internal/`. The
spec collects `imagecodecs` codecs dynamically, `opentile`, `opentile_jpeg`,
`wsidicom`, `wsidicomizer`, `ome_types` data and `pydicom`. Do not downgrade to
PyInstaller 5 layouts.

## Native Windows QA

Wine cannot validate these; run them on Windows 10/11:

- 4K/HiDPI scaling at 150% and 200%.
- UNC paths (`\\server\share\slide.svs`) and output to a network share.
- Long paths and folder names with spaces/accents.
- Windows Defender scan and first-run startup.
- PACS ingestion of the output folder (instance size, transfer syntax,
  patient/study merge behaviour).
- Real Aperio scanner files from the target site; the public test slide is a
  2009 Aperio CS file.

## Known limits

- JPEG-compressed Aperio SVS only. JPEG 2000 SVS variants are not supported.
- No PACS push/STOW; the app writes folders for import.
- No barcode decoding; container identifiers are operator-entered.
- One patient per queue; no mixed-case batches.
- UI is English; localization is a follow-up.

## License

GPL-3.0-only. Copyright (C) 2026 Miguel Freitas.

PyQt5 is GPLv3, so the application as a whole is GPLv3. The source in this
repository (including the PyInstaller spec and requirements) is the
corresponding source for the Windows bundle. Publishing the source and the
bundle is permitted under GPLv3 provided the license and third-party notices
accompany the binary. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.
