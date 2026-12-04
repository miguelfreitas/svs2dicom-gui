# -*- mode: python ; coding: utf-8 -*-

"""PyInstaller spec for the portable Windows build.

Build from the project root:
    python -m PyInstaller --clean --noconfirm packaging/svs2dicom.spec
"""

from pathlib import Path
import sysconfig

from PyInstaller.utils.hooks import collect_all, copy_metadata

spec_path = Path(SPECPATH).resolve()
candidates = [spec_path, spec_path.parent, spec_path.parent.parent, Path.cwd()]
root = next(
    (candidate for candidate in candidates if (candidate / "src" / "main.py").is_file()),
    Path.cwd(),
)

datas = []
binaries = []
hiddenimports = []

# opentile_jpeg uses a delocated MSVC runtime in a sibling .libs directory
# (delvewheel layout). Keep the relative directory so the extension can find it
# at runtime; PyInstaller does not collect sibling .libs directories.
site_packages = Path(sysconfig.get_paths()["purelib"])
opentile_libs = site_packages / "opentile_jpeg.libs"
if opentile_libs.is_dir():
    binaries += [
        (str(dll), "opentile_jpeg.libs") for dll in opentile_libs.glob("*.dll")
    ]

# imagecodecs loads its codecs through importlib at runtime; PyInstaller cannot
# see them statically. opentile/wsidicom packages carry schema data and native
# helpers that also need explicit collection.
for package in (
    "imagecodecs",
    "opentile",
    "opentile_jpeg",
    "wsidicom",
    "wsidicomizer",
    "tiffslide",
    "pydicom",
    "ome_types",
    "xsdata",
    "xsdata_pydantic_basemodel",
):
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

datas += copy_metadata("universal-pathlib")
datas += copy_metadata("fsspec")

icon = root / "src" / "assets" / "app_icon.ico"

a = Analysis(
    [str(root / "src" / "main.py")],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["tifffile", "PIL.Image"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "pandas",
        "PyQt5.QtWebEngineWidgets",
        "PyQt5.QtQml",
        "PyQt5.QtQuick",
        "PyQt5.QtMultimedia",
        "PyQt5.QtDesigner",
        "PyQt5.QtHelp",
        "PyQt5.QtLocation",
        "PyQt5.QtNfc",
        "PyQt5.QtPositioning",
        "PyQt5.QtBluetooth",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="svs2dicom",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon) if icon.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="svs2dicom",
)
