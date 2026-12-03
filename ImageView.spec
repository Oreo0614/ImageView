# -*- mode: python ; coding: utf-8 -*-
import glob
import os

from PyInstaller.utils.hooks import collect_all

datas = [("assets", "assets")]
binaries = []
hiddenimports = [
    "imageview.ui.compare",
    "imageview.bursts",
    "imageview.cache",
    "imageview.memory",
    "imageview.catalog",
    "imageview.xmp",
]

for package in ("rawpy", "exifread", "pillow_heif"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# pillow-heif keeps its extension module and libheif DLL at the site-packages
# root rather than inside the package directory, so PyInstaller needs a nudge.
try:
    import pillow_heif

    site_dir = os.path.dirname(os.path.dirname(os.path.abspath(pillow_heif.__file__)))
    for pattern in ("libheif-*.dll", "_pillow_heif*.pyd"):
        for filename in glob.glob(os.path.join(site_dir, pattern)):
            binaries.append((filename, "."))
    hiddenimports += ["pillow_heif", "pillow_heif.HeifImagePlugin"]
except Exception:
    pass

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "scipy",
        "pandas",
        "IPython",
        "jupyter",
        "notebook",
        "nbconvert",
        "PyQt5.QtWebEngine",
        "PyQt5.QtWebEngineWidgets",
        "PyQt5.QtWebKit",
        "PyQt5.QtWebKitWidgets",
        "PyQt5.QtMultimedia",
        "PyQt5.QtMultimediaWidgets",
        "PyQt5.QtQml",
        "PyQt5.QtQuick",
        "PyQt5.QtQuickWidgets",
        "PyQt5.Qt3DCore",
        "PyQt5.Qt3DRender",
        "PyQt5.Qt3DInput",
        "PyQt5.Qt3DLogic",
        "PyQt5.QtBluetooth",
        "PyQt5.QtNfc",
        "PyQt5.QtPositioning",
        "PyQt5.QtSensors",
        "PyQt5.QtSerialPort",
        "PyQt5.QtTest",
        "PyQt5.QtXml",
        "tkinter",
        "unittest",
        "pydoc_data",
        "test",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ImageView",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app.ico",
    version="version_info.txt",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ImageView",
)
