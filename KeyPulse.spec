# PyInstaller spec: one windowed KeyPulse.exe.
# Build with .\build_exe.ps1 (it creates build\keypulse.ico first).

from pathlib import Path

ROOT = Path(SPECPATH)

# Qt modules KeyPulse never imports; leaving them out keeps the exe small.
UNUSED_QT = [
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel", "PySide6.QtWebSockets",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtXml",
]

a = Analysis(
    [str(ROOT / "run_keypulse.pyw")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "icon.png"), ".")],
    # pynput picks its backend at runtime, so PyInstaller cannot see it.
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    excludes=["tkinter", "unittest", "pydoc", *UNUSED_QT],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="KeyPulse",
    icon=str(ROOT / "build" / "keypulse.ico"),
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
