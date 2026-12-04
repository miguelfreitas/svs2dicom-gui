# Third-party notices

This application is licensed **GPL-3.0-only**. It is built with, and the Windows
bundle contains, the components below. Each component remains under its own
license; upstream copyright and license texts are retained in the package
metadata inside the bundle (`_internal/<package>-*.dist-info/licenses/`).

## Runtime components

| Component | Version | License | Upstream |
|---|---|---|---|
| PyQt5 | 5.15.11 | GPL-3.0-only or commercial | https://www.riverbankcomputing.com/software/pyqt/ |
| PyQt5-sip | 12.20.1 | GPL-3.0-only or commercial | https://www.riverbankcomputing.com/software/sip/ |
| Qt 5 runtime (PyQt5-Qt5) | 5.15.x | LGPL-3.0-only, GPL-3.0-only, or commercial | https://www.qt.io/licensing/ |
| wsidicom | 0.38.0 | Apache-2.0 | https://github.com/imi-bigpicture/wsidicom |
| wsidicomizer | 0.33.0 | Apache-2.0 | https://github.com/imi-bigpicture/wsidicomizer |
| opentile | 0.28.0 | Apache-2.0 | https://github.com/imi-bigpicture/opentile |
| opentile-jpeg | 0.1.0 | Apache-2.0 | https://github.com/imi-bigpicture/opentile-jpeg |
| tiffslide | 4.0.0 | BSD-3-Clause | https://github.com/bayer-science-for-a-better-life/tiffslide |
| pydicom | 3.0.2 | MIT | https://github.com/pydicom/pydicom |
| Pillow | 13.x | MIT-CMU | https://python-pillow.org/ |
| imagecodecs | 2026.11.11 | BSD-3-Clause | https://github.com/cgohlke/imagecodecs |
| numpy | 2.5.x | BSD-3-Clause (bundled components also 0BSD, MIT, Zlib, CC0-1.0) | https://numpy.org/ |
| lxml | 6.2.1 | BSD-3-Clause | https://lxml.de/ |
| ome-types | 0.7.0 | MIT | https://github.com/tlambert03/ome-types |
| xsdata | 26.11.1 | MIT | https://github.com/tefra/xsdata |
| pydantic / pydantic-core | 2.14.x | MIT | https://github.com/pydantic/pydantic |
| universal-pathlib | 0.3.11 | MIT | https://github.com/fsspec/universal_pathlib |
| fsspec | 2026.9.0 | BSD-3-Clause | https://github.com/fsspec/filesystem_spec |
| czifile | 2026.11.26 | BSD-3-Clause | https://github.com/cgohlke/czifile |
| tifffile | 2026.11.26 | BSD-3-Clause | https://github.com/cgohlke/tifffile |
| marshmallow | 4.4.0 | MIT | https://github.com/marshmallow-code/marshmallow |
| cachetools | 8.0.5 | MIT | https://github.com/tkem/cachetools |
| zarr | 3.4.2 | MIT | https://github.com/zarr-developers/zarr-python |

Transitive dependencies are listed in the `*.dist-info` metadata in the bundle.
The GPLv3 and LGPLv3 texts and the PyInstaller bootloader exception are in
`licenses/`.

## PyInstaller

PyInstaller 6.22.3 is used only to build the bundle. Its bootloader is
distributed under GPL-2.0-or-later with the PyInstaller bootloader exception,
which permits distributing the resulting executable under GPL-3.0-only. The
exception text is in `licenses/PyInstaller-COPYING.txt`.

## Publishing a binary release

The bundle can be published on GitHub together with the source. To stay within
the GPLv3 and third-party terms:

- Publish the complete corresponding source for the exact release tag. This
  repository contains the application source, build spec, requirements and
  packaging instructions.
- Attach `LICENSE` and this file to the release, and include them next to
  `svs2dicom.exe` in the zip.
- Keep the upstream `*.dist-info/licenses/` files that PyInstaller already
  copies into the bundle. Do not remove copyright or license notices.
- Do not add restrictions on top of GPLv3 (for example, do not forbid
  redistribution or modification of the GPL-covered code).
- Qt is LGPL-3.0 (or GPL-3.0/commercial). The onedir bundle keeps Qt as
  replaceable DLLs; include the LGPL text (`licenses/LGPL-3.0-only.txt`) and
  the Qt source link above.
- If you modify any LGPL/GPL component, publish the modified source for it.

PyQt5 is GPLv3, not LGPL. That is why the application as a whole is
GPL-3.0-only. If you later want a permissive or non-GPL application license,
replace PyQt5 with PySide6 (LGPL) before relicensing.

This notice is a practical summary, not legal advice. Confirm the release
terms with counsel before a public distribution.
