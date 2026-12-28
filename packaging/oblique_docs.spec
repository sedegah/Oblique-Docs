# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Oblique Docs Windows desktop application."""

from pathlib import Path

project_root = Path(SPECPATH).parent
icon_file = project_root / "oblique" / "assets" / "logo.ico"
version_file = project_root / "packaging" / "version_info.txt"

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        (str(project_root / "oblique" / "assets"), "oblique/assets"),
    ],
    hiddenimports=[
        "PySide6.QtSvg",
        "PySide6.QtPdf",
        "PySide6.QtWebChannel",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "oblique.engine.merge",
        "oblique.engine.organize",
        "oblique.engine.optimize",
        "oblique.engine.convert",
        "oblique.engine.edit",
        "oblique.engine.security",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtMultimedia",
        "pytest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ObliqueDocs",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=str(icon_file) if icon_file.exists() else None,
    version=str(version_file) if version_file.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ObliqueDocs",
)
