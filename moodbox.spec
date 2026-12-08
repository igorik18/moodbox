# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller moodbox.spec  →  dist/Moodbox.exe (single file, no console)

a = Analysis(
    ["main.py"],
    pathex=[],
    datas=[("assets", "assets")],
    hiddenimports=["moodbox.worker", "soundfile"],
    excludes=[
        "tkinter", "matplotlib", "IPython", "pytest",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts", "PySide6.QtDataVisualization",
        "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Moodbox",
    icon="assets/icon.ico",
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
