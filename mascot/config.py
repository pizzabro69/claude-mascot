"""Settings live in %LOCALAPPDATA%\\ClaudeMascot\\config.json; edit the file to change them."""
from __future__ import annotations

import json
import logging
import os

APP_NAME = "ClaudeMascot"
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
LOG_DIR = os.path.join(DATA_DIR, "logs")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DEFAULTS: dict = {
    # Where the Claude Code CLI lives (installed by https://claude.ai/install.ps1).
    "claude_path": os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe"),
    # Folder every task starts in. Claude can still reach the whole machine from there.
    "cwd": os.path.expanduser("~"),
    # "" = the CLI's default model; or an alias such as "sonnet" / "opus" (faster).
    "model": "",
    # "ask": the mascot waves and asks before a risky tool runs. "auto": never asks.
    "permissions": "ask",
    # "copilot" = the Copilot key, or a combo such as "ctrl+alt+space" / "win+c".
    "hotkey": "copilot",       # one key or several, comma-separated: "copilot, apps" (apps = the menu key by right Ctrl)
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
    # stroll: wander a little along the taskbar now and then.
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
        "You were started from a tiny desktop assistant bubble on the person's Windows PC. "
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
