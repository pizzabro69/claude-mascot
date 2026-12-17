"""Checks that need no screen and no Claude: run on Windows and on a Mac, by hand or in CI.

    python tools/selftest.py

Qt runs on its offscreen platform, so nothing shows. It tests the parts that
differ per platform (paths, the control endpoint, the hook client, the system
backend, the hotkey parser) and the drawing bugs that have bitten before (the
hat cut off by the window mask).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
DATA = tempfile.mkdtemp(prefix="mascot-selftest-")
os.environ["CLAUDE_MASCOT_DATA"] = DATA          # its own data folder and control endpoint: a running mascot is left alone
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from mascot import bridge, buddy, config, holidays, hook, hotkey, system, watchers  # noqa: E402
from mascot.window import MascotWindow, _css  # noqa: E402

failed: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + (f"   {detail}" if detail != "" else ""))
    if not ok:
        failed.append(name)


def spin(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


# ---- paths ----
check("data folder follows CLAUDE_MASCOT_DATA", os.path.samefile(config.DATA_DIR, DATA), config.DATA_DIR)
check("control endpoint is this test's own",
      (config.CONTROL_NAME.startswith("ClaudeMascot-") and config.CONTROL_NAME.count("-") == 2) if config.IS_WIN
      else config.CONTROL_NAME.endswith(".sock") and len(config.CONTROL_NAME.encode()) <= 104, config.CONTROL_NAME)
check("default claude path fits the platform", config.DEFAULTS["claude_path"].endswith("claude.exe" if config.IS_WIN else "claude"))

# ---- system backend ----
wins = system.visible_windows(os.getpid())
check("visible_windows() returns window dicts", isinstance(wins, list)
      and all({"id", "exe", "title", "rect", "monitor", "fullscreen"} <= set(w) for w in wins), f"{len(wins)} windows on {system.NAME}")
fg = system.foreground(os.getpid())
check("foreground() returns a window or None", fg is None or {"id", "exe", "title", "rect"} <= set(fg), fg and fg["exe"])
idle = system.idle_seconds()
check("idle_seconds() is a number", isinstance(idle, float) and idle >= 0, f"{idle:.1f} s")
batt = system.battery()
check("battery() has percent, plugged, low", set(batt) == {"percent", "plugged", "low"}, batt)
check("gui_python() exists", os.path.exists(system.gui_python()), system.gui_python())
check("extra_path() is a list of folders", all(os.path.isdir(p) for p in system.extra_path()), system.extra_path())
check("find_claude() answers", system.find_claude() is None or os.path.exists(system.find_claude()), system.find_claude())
keys = system.key_count()
check("key_count() fits the platform", keys is None if system.NAME != "mac" else isinstance(keys, int), keys)
watcher = watchers.SystemWatcher()
watcher._poll()
check("the watcher polls without error", isinstance(watcher.windows(), list) and isinstance(watcher.foreground(), tuple))

if system.NAME == "mac":
    import plistlib

    from mascot import system_mac
    system_mac.LOGIN_PLIST = os.path.join(DATA, "login.plist")           # not the real LaunchAgents folder
    system.set_login_item(True)
    with open(system_mac.LOGIN_PLIST, "rb") as f:
        agent = plistlib.load(f)
    check("'Start at login' writes a LaunchAgent that starts this mascot", system.login_item() and agent["RunAtLoad"] is True
          and os.path.exists(agent["ProgramArguments"][0]) and agent["ProgramArguments"][-1].endswith("run.pyw"), agent["ProgramArguments"])
    system.set_login_item(False)
    check("and takes it away again", not system.login_item())

# ---- hotkey ----
listener = hotkey.HotkeyListener(config.DEFAULTS["hotkey"])
check("the default hotkey parses", bool(listener.spec), f"{config.DEFAULTS['hotkey']} -> {listener.spec}")
check("the hotkey has a name for sentences", bool(hotkey.key_name(config.DEFAULTS["hotkey"])), hotkey.key_name(config.DEFAULTS["hotkey"]))
try:
    hotkey.HotkeyListener("nonsense+q")
    check("a bad hotkey is refused", False)
except ValueError as exc:
    check("a bad hotkey is refused", True, exc)

# ---- the window: hats inside the mask, clones, fonts ----
cfg = dict(config.DEFAULTS)
cfg.update({"position": [600, 560], "scale": 5, "chatter": False, "stroll": False})
w = MascotWindow(cfg)
w.show_mascot()
spin(900)
for hat in holidays.HATS:
    w.set_holiday("x", hat)
    spin(60)
    cells = holidays.hat_cells(hat, w._current)
    cs, ox, oy = w._cell_metrics()
    at, mask = w._sprite_pos(), w.mask()
    inside = sum(mask.contains(QPoint(int(at.x() + ox + (c + 0.5) * cs), int(at.y() + oy + (r + 0.5) * cs))) for r, c, _ in cells)
    check(f"{hat} hat is inside the window mask", inside == len(cells), f"{inside}/{len(cells)} cells")
w.set_holiday(None, None)
w.show_status("Editing a file")
w.set_clones([("a", "run", False, "Convert the track\nRunning ffmpeg"), ("b", "search", True, "Tidy downloads\nNeeds your OK")])
spin(700)
check("two sessions show two clones", w.clones.count() == 2 and w.clones.isVisible())
w.set_clones([])
spin(600)
check("clones leave when their sessions end", w.clones.count() == 0 and not w.clones.isVisible())
w.show_input()
spin(200)
check("the input bubble opens", w.mode == "input" and w.bubble.isVisible())
w.hide_bubble()
spin(100)
css = _css("font: 9pt 'Segoe UI'; font-family: 'Cascadia Mono', 'Consolas';")
check("the stylesheet uses this platform's fonts", ("Segoe UI" in css) == config.IS_WIN and ("12pt" in css) == config.IS_MAC, css)
check("the key in the menu matches the hotkey", w.key == hotkey.key_name(cfg["hotkey"]), w.key)

# ---- the buddy's lines and scenes ----
b = buddy.Buddy.__new__(buddy.Buddy)             # only the text and scene helpers, no timers
b.cfg, b._media = cfg, ""
line = b._t("Tap {key}. {Key} any time. The {bar}. In {cwd}.")
check("lines name the key, the bar and the folder", "{" not in line and system.BAR in line, line)
front = {"windows": ("code.exe", "coding"), "mac": ("code", "coding")}.get(system.NAME, ("code", "coding"))
check("an editor in front is the coding scene", b._scene_for(front[0], "") == front[1])
if system.NAME == "mac":
    check("Safari with a YouTube title is watching", b._scene_for("safari", "Some video - YouTube") == "watching")
    check("zoom.us is a meeting", b._scene_for("zoom.us", "") == "meeting")
    check("Finder is the explorer scene", b._scene_for("finder", "") == "explorer")

# ---- control endpoint + the hook client (stdlib only, its own process) ----
got: list[dict] = []
server = bridge.ControlServer()
server.command.connect(got.append)
check("nothing answers before a command is sent", got == [])
event = {"hook_event_name": "UserPromptSubmit", "session_id": "selftest", "prompt": "hello"}
env = {k: v for k, v in os.environ.items() if k != "CLAUDE_MASCOT_OWN"}
proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "run.pyw"), "--hook"], stdin=subprocess.PIPE, env=env)
proc.stdin.write(json.dumps(event).encode("utf-8"))
proc.stdin.close()
for _ in range(100):
    spin(50)
    if got and proc.poll() is not None:
        break
check("the hook client delivers an event", bool(got) and got[0].get("cmd") == "app" and got[0]["event"].get("session_id") == "selftest",
      f"exit {proc.poll()}, got {got[:1]}")
proc = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); from mascot.bridge import send_control; "
                         "sys.exit(0 if send_control({'cmd': 'ping'}) else 3)", ROOT], env=env)
for _ in range(100):
    spin(50)
    if proc.poll() is not None:
        break
check("send_control reaches the server without a QApplication", proc.poll() == 0 and got[-1] == {"cmd": "ping"}, f"exit {proc.poll()}")
server._server.close()
check("send_control says no when nothing listens", bridge.send_control({"cmd": "ping"}, 300) is False)

# ---- hook install / remove on a settings file of our own ----
settings = os.path.join(DATA, "settings.json")
with open(settings, "w", encoding="utf-8") as f:
    json.dump({"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo keep-me"}]}]}}, f)
hook.install(settings)
with open(settings, encoding="utf-8") as f:
    data = json.load(f)
check("install adds a hook for every event and keeps the rest", hook.installed(settings) and data.get("model") == "opus"
      and all(ev in data["hooks"] for ev in hook.EVENTS) and "keep-me" in json.dumps(data["hooks"]["Stop"]))
hook.remove(settings)
with open(settings, encoding="utf-8") as f:
    data = json.load(f)
check("remove takes only the mascot's hooks out", not hook.installed(settings) and "keep-me" in json.dumps(data) and data.get("model") == "opus")

print()
print(f"{len(failed)} failed: {', '.join(failed)}" if failed else "all checks passed")
sys.exit(1 if failed else 0)
