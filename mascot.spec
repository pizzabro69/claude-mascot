# PyInstaller spec: `.\build.ps1` builds dist\ClaudeMascot\ClaudeMascot.exe (one folder, no console).
# The same exe also serves as the permission MCP server (`ClaudeMascot.exe --permission-tool`).
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ["run.pyw"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=collect_submodules("mascot"),
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets", "PySide6.QtMultimedia", "PySide6.Qt3DCore", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtPdf", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml",
              "PySide6.QtOpenGL", "PySide6.QtSvg", "PySide6.QtPrintSupport"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ClaudeMascot",
    icon="assets/mascot.ico",
    console=False,
    disable_windowed_traceback=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="ClaudeMascot")
