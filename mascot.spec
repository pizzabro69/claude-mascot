# PyInstaller spec, one for both platforms (one folder, no console):
#   Windows  .\\build.ps1  ->  dist\\ClaudeMascot\\ClaudeMascot.exe
#   macOS    ./build.sh   ->  dist/ClaudeMascot.app
# The same program also serves as the permission MCP server (`--permission-tool`) and the hook client (`--hook`).
import re
import sys

from PyInstaller.utils.hooks import collect_submodules

MAC = sys.platform == "darwin"
with open("mascot/__init__.py", encoding="utf-8") as f:
    VERSION = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)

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
    icon="assets/mascot.png" if MAC else "assets/mascot.ico",
    console=False,
    disable_windowed_traceback=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="ClaudeMascot")
if MAC:
    app = BUNDLE(
        coll,
        name="ClaudeMascot.app",
        icon="assets/mascot.png",                    # PyInstaller turns it into an .icns with Pillow
        bundle_identifier="io.github.pizzabro69.claude-mascot",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Claude Mascot",
            "LSUIElement": True,                     # a menu bar extra: no Dock icon, no app menu
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
