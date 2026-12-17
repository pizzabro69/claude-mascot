#!/bin/sh
# Builds a standalone Mac app with PyInstaller: dist/ClaudeMascot.app, zipped as
# dist/ClaudeMascot-macos-<arch>.zip. Needs the venv from install.sh (or any Python 3.10+).
#   ./build.sh
set -e
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
"$PY" -m pip install -q -r requirements-dev.txt
"$PY" tools/make_icon.py
"$PY" -m PyInstaller --noconfirm --clean mascot.spec
ZIP="dist/ClaudeMascot-macos-$(uname -m).zip"
rm -f "$ZIP"
ditto -c -k --keepParent dist/ClaudeMascot.app "$ZIP"
echo "Built dist/ClaudeMascot.app and $ZIP"
