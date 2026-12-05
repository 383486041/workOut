# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成免安装的 WorkOut.exe。

用法::

    pip install pyinstaller
    pyinstaller build.spec --noconfirm
"""

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('app/resources', 'app/resources')],
    hiddenimports=['PyQt6.QtNetwork', 'PyQt6.QtSvg'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'PIL'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WorkOut',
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
    icon=['icon.ico'],
)
