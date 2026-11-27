# PyInstaller spec: one windowed KeyPulse.exe.
# Build with .\build_exe.ps1 (it creates build\keypulse.ico and build\icon.png first).

from pathlib import Path

ROOT = Path(SPECPATH)
ICON_PNG = ROOT / "build" / "icon.png"
if not ICON_PNG.exists():
    ICON_PNG = ROOT / "icon.png"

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

# Qt C++ DLLs and plugins pulled transitively by PySide6 hooks that KeyPulse
# never uses (pure 2D Fusion QWidget app using QLocalServer IPC only).
DROP_BINARY_PREFIXES = (
    "opengl32sw.dll",
    "d3dcompiler_",
    "qt6quick",
    "qt6qml",
    "qt6pdf",
    "qt6opengl",
    "qt6virtualkeyboard",
    "qt6websockets",
    "qt6webengine",
    "qt6multimedia",
    "qt6sql",
    "qt6dbus",
    "qt63d",
    "qt6charts",
    "qt6shadertools",
    "libssl-3-x64.dll",
    "libcrypto-3-x64.dll",
)
DROP_PLUGIN_DIRS = (
    "plugins/tls/",
    "plugins/networkinformation/",
    "plugins/generic/",
    "plugins/platforminputcontexts/",
    "plugins/styles/",
    "plugins/sqldrivers/",
    "plugins/multimedia/",
    "plugins/qmltooling/",
)
KEEP_PLATFORMS = {"qwindows.dll"}
KEEP_IMAGEFORMATS = {"qsvg.dll", "qico.dll"}
KEEP_TRANSLATIONS = {"qtbase_zh_cn.qm", "qtbase_en.qm"}


def _keep_binary(entry) -> bool:
    dest, src = entry[0].replace("\\", "/").lower(), str(entry[1]).replace("\\", "/").lower()
    name = dest.rsplit("/", 1)[-1]
    if any(name.startswith(prefix) for prefix in DROP_BINARY_PREFIXES):
        return False
    if any(part in dest for part in DROP_PLUGIN_DIRS):
        return False
    if "plugins/platforms/" in dest and name not in KEEP_PLATFORMS:
        return False
    if "plugins/imageformats/" in dest and name not in KEEP_IMAGEFORMATS:
        return False
    # Never bundle Universal CRT shims picked up from unrelated host apps (e.g. SVN/JDK).
    if name.startswith("api-ms-win-") or name == "ucrtbase.dll":
        return False
    return True


def _keep_data(entry) -> bool:
    dest = entry[0].replace("\\", "/").lower()
    name = dest.rsplit("/", 1)[-1]
    if "pyside6/translations/" in dest and name not in KEEP_TRANSLATIONS:
        return False
    return True


a = Analysis(
    [str(ROOT / "run_keypulse.pyw")],
    pathex=[str(ROOT)],
    datas=[(str(ICON_PNG), ".")],
    # pynput picks its backend at runtime, so PyInstaller cannot see it.
    hiddenimports=["pynput.keyboard._win32"],
    excludes=["tkinter", "unittest", "pydoc", *UNUSED_QT],
    noarchive=False,
)
a.binaries = [b for b in a.binaries if _keep_binary(b)]
a.datas = [d for d in a.datas if _keep_data(d)]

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
