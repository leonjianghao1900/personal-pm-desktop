# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for 应龙桌面 / Yinglong (Windows GUI + macOS .app)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

SPECDIR = Path(SPECPATH).resolve()
ROOT = SPECDIR.parent
VERSION_MATCH = re.search(
    r'(?m)^version\s*=\s*"([^"]+)"',
    (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
)
VERSION = VERSION_MATCH.group(1) if VERSION_MATCH else "1.1.1"
WIN_ICON = ROOT / "packaging" / "icons" / "yinglong.ico"
MAC_ICON = ROOT / "packaging" / "icons" / "yinglong.icns"

datas = [
    (str(ROOT / "migrations"), "migrations"),
    (str(ROOT / "src" / "pmdesktop" / "ui" / "themes"), "pmdesktop/ui/themes"),
    (str(ROOT / "src" / "pmdesktop" / "assets" / "icons"), "pmdesktop/assets/icons"),
]

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtSvg",
    "openpyxl",
    "openpyxl.cell",
    "openpyxl.drawing.image",
    "PIL",
    "PIL.Image",
    "PIL.ImageDraw",
    "PIL.ImageFont",
    "sqlite3",
]
if sys.platform == "darwin":
    hiddenimports.extend(["objc", "AppKit", "Foundation", "Cocoa", "Quartz"])

excludes = [
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtRemoteObjects",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "tkinter",
    "unittest",
]

a = Analysis(
    [str(ROOT / "src" / "pmdesktop" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Yinglong",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=sys.platform != "win32" and sys.platform != "darwin",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(WIN_ICON) if sys.platform == "win32" else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Yinglong",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Yinglong.app",
        icon=str(MAC_ICON),
        bundle_identifier="com.personalpm.desktop",
        info_plist={
            "CFBundleDisplayName": "应龙桌面",
            "CFBundleName": "Yinglong",
            "CFBundleIdentifier": "com.personalpm.desktop",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
