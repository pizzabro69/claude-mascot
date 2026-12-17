"""Settings live in config.json in the data folder; edit the file to change them.

The data folder is %LOCALAPPDATA%\\ClaudeMascot on Windows and
~/Library/Application Support/ClaudeMascot on macOS. Standard library only:
the hook client imports this and has to start fast.
"""
from __future__ import annotations

import getpass
import hashlib
import json
import logging
import os
import sys

APP_NAME = "ClaudeMascot"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
HOME = os.path.expanduser("~")


def _data_dir() -> str:
    override = os.environ.get("CLAUDE_MASCOT_DATA")      # a second, separate instance (tests)
    if override:
        return os.path.abspath(override)
    if IS_WIN:
        return os.path.join(os.environ.get("LOCALAPPDATA", HOME), APP_NAME)
    if IS_MAC:
        return os.path.join(HOME, "Library", "Application Support", APP_NAME)
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), APP_NAME)


def _control_name() -> str:
    """Where a running mascot listens: a named pipe on Windows, a socket file in the data folder elsewhere."""
    if not IS_WIN:
        path = os.path.join(DATA_DIR, "control.sock")
        if len(path.encode("utf-8")) > 100:          # a socket's path has to fit in 104 bytes on a Mac
            path = f"/tmp/{APP_NAME}-{os.getuid()}-{hashlib.sha1(DATA_DIR.encode('utf-8')).hexdigest()[:8]}.sock"
        return path
    name = f"{APP_NAME}-{getpass.getuser()}"
    if os.environ.get("CLAUDE_MASCOT_DATA"):
        name += "-" + hashlib.sha1(DATA_DIR.lower().encode("utf-8")).hexdigest()[:8]
    return name


DATA_DIR = _data_dir()
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
CONTROL_NAME = _control_name()

DEFAULTS: dict = {
    # Where the Claude Code CLI lives (its installer puts it in ~/.local/bin); found by itself on the first start.
    "claude_path": os.path.join(HOME, ".local", "bin", "claude.exe" if IS_WIN else "claude"),
    # Folder every task starts in. Claude can still reach the whole machine from there.
    "cwd": HOME,
    # "" = the CLI's default model; or an alias such as "sonnet" / "opus" (faster).
    "model": "",
    # "ask": the mascot waves and asks before a risky tool runs. "auto": never asks.
    "permissions": "ask",
    # Windows: "copilot" = the Copilot key, or a combo such as "ctrl+alt+space" / "win+c"; one key or several,
    # comma-separated: "copilot, apps" (apps = the menu key by right Ctrl).
    # macOS: a combo with at least one of ctrl, alt (option), shift, cmd, or a bare function key: "ctrl+alt+c", "f13".
    "hotkey": "ctrl+alt+c" if IS_MAC else "copilot",
    # Pixel size of the mascot (the canvas is 28x20 cells).
    "scale": 5,
    # Bottom-right corner of the mascot on screen; filled in after you drag it.
    "position": None,
    # Seconds the answer bubble stays open before the mascot goes back to idle.
    "done_timeout_s": 60,
    # 0 = no spending cap per task.
    "max_budget_usd": 0,
    # Show the CLI's cost estimate under each answer. With a claude.ai subscription
    # login nothing is billed per task; the number is what the tokens would cost at API prices.
    "show_cost": False,
    # Skip hooks, plugins and MCP servers from your settings for faster starts.
    "bare": False,
    # Buddy behaviour. sleep_after_s: fall asleep after this long without any keyboard or
    # mouse input (0 = never). hide_when_fullscreen: dive out of the way while a fullscreen
    # game or video is in front. chatter: occasional remarks in a small bubble.
    # stroll: wander a little along the taskbar (the Dock on a Mac) now and then.
    "sleep_after_s": 300,
    "hide_when_fullscreen": True,
    "watch_clipboard": True,
    "watch_battery": True,
    "chatter": True,
    "stroll": True,
    "scenes": True,            # popcorn for videos, headphones for music, a nightcap at night…
    "types_along": True,       # types when you type fast
    "break_after_min": 60,     # suggests a stretch after this long without a pause; 0 = never
    "holidays": True,          # a hat on Christmas, New Year, Halloween, King's Day, Easter, Sinterklaas, your birthday
    "birthday": "",            # "MM-DD" for a party hat and cake
    # Your own sites, pinged every services_interval_s: it worries when one is down. Each entry is
    # {"name": "blog", "url": "https://example.com/health"} (the server must answer) or
    # {"name": "nas", "host": "192.168.1.2", "port": 445}.
    "services": [],
    # the Claude desktop app: show what it is doing here (needs the hooks: tray menu → Link with the Claude app),
    # and hand a task started here to the app when it is done ("done") or never
    "mirror_app": True,
    "open_in_app": "done",
    "services_interval_s": 90,
    "system_prompt": (
        "You were started from a tiny desktop assistant bubble on the person's " + ("Mac" if IS_MAC else "Windows PC" if IS_WIN else "computer") + ". "
        "Do the task directly; nobody can answer questions while you work. "
        "Keep the final answer short, a few lines of plain text or simple Markdown, "
        "unless the task truly needs more."
    ),
}

log = logging.getLogger(__name__)


def load() -> dict:
    os.makedirs(LOG_DIR, exist_ok=True)
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, ValueError) as exc:
            log.warning("config unreadable, using defaults: %s", exc)
    else:
        save(cfg)
    return cfg


def save(cfg: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_PATH)
