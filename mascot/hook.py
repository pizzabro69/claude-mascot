"""The Claude Code side of the link with the desktop app.

Claude Code runs this on its hook events (a prompt sent, a tool about to run, a
notification, a turn ending, a session ending) and it forwards the event's JSON
to the running mascot's control pipe, where `appsync.py` turns it into the same
status line, props and answer bubble a task started at the mascot gets.

Standard library only, so each call starts fast; the hooks are installed as
async, so Claude Code never waits for it. `install()` and `remove()` edit the
hooks in ~/.claude/settings.json; nothing else in that file is touched.
"""
from __future__ import annotations

import json
import os
import sys

from .config import CONTROL_NAME, IS_WIN

EVENTS = ("UserPromptSubmit", "PreToolUse", "Notification", "Stop", "SessionEnd")
SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
OWN_ENV = "CLAUDE_MASCOT_OWN"      # set on the mascot's own claude -p runs, which it already follows through their stream


def main(argv: list[str] | None = None) -> int:
    """Forward one hook event from stdin to the mascot; never fails loudly."""
    if os.environ.get(OWN_ENV):
        return 0
    try:
        raw = sys.stdin.buffer.read() if sys.stdin is not None else b""
        event = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else {}
    except (OSError, ValueError):
        return 0
    if not isinstance(event, dict) or not event:
        return 0
    line = (json.dumps({"cmd": "app", "event": event}) + "\n").encode("utf-8")
    try:
        if IS_WIN:
            with open(rf"\\.\pipe\{CONTROL_NAME}", "r+b", buffering=0) as pipe:
                pipe.write(line)
                pipe.read(3)                  # "ok\n": the mascot has it
        else:
            import socket
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(3)
                sock.connect(CONTROL_NAME)
                sock.sendall(line)
                sock.recv(3)
    except OSError:
        pass                                  # no mascot running: nothing to do
    return 0


# -- the hooks in ~/.claude/settings.json ----------------------------------------------

def hook_command() -> tuple[str, list[str]]:
    """What Claude Code should run on each event: the app itself, or Python (pythonw on Windows) with run.pyw."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--hook"]
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    python = pythonw if IS_WIN and os.path.exists(pythonw) else sys.executable
    run = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run.pyw")
    return python, [run, "--hook"]


def _ours(entry: dict) -> bool:
    if not isinstance(entry, dict) or entry.get("type") != "command":
        return False
    args = [str(a) for a in (entry.get("args") or [])]
    command = str(entry.get("command") or "")
    return "--hook" in args and ("mascot" in command.lower() or any(a.lower().endswith("run.pyw") for a in args))


def _load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("settings.json is not a JSON object")
    return data


def _save(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".mascot-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(tmp, encoding="utf-8") as f:
        json.load(f)                          # never leave a broken settings file behind
    os.replace(tmp, path)


def _strip(data: dict) -> bool:
    """Take our entries out of every event; True when something was removed."""
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False
    removed = False
    for event in list(hooks):
        groups = hooks.get(event)
        if not isinstance(groups, list):
            continue
        kept = []
        for group in groups:
            entries = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(entries, list):
                before = len(entries)
                entries[:] = [e for e in entries if not _ours(e)]
                removed |= len(entries) != before
                if not entries:
                    continue
            kept.append(group)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        del data["hooks"]
    return removed


def installed(path: str = SETTINGS_PATH) -> bool:
    try:
        hooks = _load(path).get("hooks") or {}
    except (OSError, ValueError):
        return False
    return any(_ours(e) for groups in hooks.values() if isinstance(groups, list)
               for g in groups if isinstance(g, dict) for e in (g.get("hooks") or []))


def install(path: str = SETTINGS_PATH) -> str:
    """Add (or refresh) our hooks; returns the command they run."""
    data = _load(path)
    _strip(data)
    command, args = hook_command()
    hooks = data.setdefault("hooks", {})
    for event in EVENTS:
        groups = hooks.setdefault(event, [])
        groups.append({"hooks": [{"type": "command", "command": command, "args": args, "async": True, "timeout": 10}]})
    _save(path, data)
    return " ".join([command, *args])


def remove(path: str = SETTINGS_PATH) -> bool:
    data = _load(path)
    if not _strip(data):
        return False
    _save(path, data)
    return True


if __name__ == "__main__":
    sys.exit(main())
