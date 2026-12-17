#!/bin/sh
# Installs the mascot on a Mac: a venv with its packages, started now and at every login (a LaunchAgent).
# Runs from source; no build step. Run it again after pulling changes: it restarts the mascot.
#   ./install.sh            install + start
#   ./install.sh --remove   stop + remove the login item
set -e
cd "$(dirname "$0")"
PY=.venv/bin/python
LABEL=io.github.pizzabro69.claude-mascot
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ -x "$PY" ]; then "$PY" run.pyw --quit || true; fi
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true

if [ "$1" = "--remove" ]; then
    rm -f "$PLIST"
    echo "Stopped and removed from login."
    exit 0
fi

if [ ! -x "$PY" ]; then
    if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        echo "Python 3.10 or newer is needed: python.org, or 'brew install python'." >&2
        exit 1
    fi
    python3 -m venv .venv
fi
"$PY" -m pip install -q -r requirements.txt
"$PY" -c "import sys; sys.path.insert(0, '.'); from mascot import system; system.set_login_item(True)"
launchctl bootstrap "gui/$(id -u)" "$PLIST"          # RunAtLoad starts it right away

echo "Running, and it starts at login from now on ($PLIST)."
echo "Ask with Control-Option-C. Settings: ~/Library/Application Support/ClaudeMascot/config.json"
