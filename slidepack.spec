# -*- mode: python ; coding: utf-8 -*-
"""SlidePack tek dosya (onefile) PyInstaller derleme yapılandırması."""

from __future__ import annotations

import sys
from pathlib import Path

is_windows = sys.platform == "win32"
app_binary_name = "SlidePack" if is_windows else "slidepack"
icon_file = (
    Path("src/slidepack/assets/slidepack.ico")
    if is_windows
    else Path("src/slidepack/assets/slidepack.png")
)

hidden_imports = ["pymupdf"]
if is_windows:
    hidden_imports.extend(["win32com.client", "pythoncom", "pywintypes"])

a = Analysis(
    ["src/slidepack/main.py"],
    pathex=["src"],
    binaries=[],
    datas=[("src/slidepack/assets", "slidepack/assets")],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=app_binary_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_file) if icon_file.is_file() else None,
)
