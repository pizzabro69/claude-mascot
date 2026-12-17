"""Start the real app on the real screen, drive it through its control endpoint, save pictures of it.

    python tools/smoke.py [--out DIR] [--app PATH] [--quiet]

The app gets a data folder of its own (and with it its own control endpoint and
hotkey), so a mascot that is already running is left alone. No Claude needed:
sessions are played with hook events, the way the Claude app sends them.

--app     test a built app instead of the source: dist/ClaudeMascot.app or dist\\ClaudeMascot\\ClaudeMascot.exe
--quiet   skip the steps that take the keyboard or look at the whole screen (for a desk someone is working at)

Hard checks fail the run. Soft checks only report: they depend on what the
machine allows (posting a key press, grabbing the screen).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("--out")
ap.add_argument("--app")
ap.add_argument("--quiet", action="store_true")
args = ap.parse_args()

OUT = os.path.abspath(args.out) if args.out else tempfile.mkdtemp(prefix="mascot-smoke-")
DATA = os.path.join(OUT, "data")
shutil.rmtree(DATA, ignore_errors=True)
os.makedirs(os.path.join(DATA, "logs"))
os.environ["CLAUDE_MASCOT_DATA"] = DATA
os.environ.pop("CLAUDE_MASCOT_OWN", None)
sys.path.insert(0, ROOT)
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtNetwork import QLocalSocket  # noqa: E402

from mascot import config  # noqa: E402


def send_control(cmd: dict, timeout_ms: int = 30000) -> bool:
    """Like bridge.send_control, but only true once the app has answered: it has handled the command.

    A busy app (still starting on a slow machine) would otherwise let commands pile up and run them in one
    burst, and the pauses between the steps would mean nothing.
    """
    sock = QLocalSocket()
    sock.connectToServer(config.CONTROL_NAME)
    if not sock.waitForConnected(2000):
        return False
    sock.write((json.dumps(cmd) + "\n").encode("utf-8"))
    sock.flush()
    answered = sock.waitForReadyRead(timeout_ms) and bytes(sock.readAll()).startswith(b"ok")
    sock.disconnectFromServer()
    return answered

MAC = sys.platform == "darwin"
HOTKEY = "ctrl+alt+shift+f9"                 # nobody's shortcut, and not the one a running mascot listens to
LOG = os.path.join(config.LOG_DIR, "mascot.log")
BODY, HAT_RED = (217, 119, 87), (224, 78, 78)

# Nothing may pop up by itself halfway: no chatter, no hat of the day, and no "I can't find Claude Code" or
# "link me with the app?" bubble a few seconds after the start (claude_path only has to exist for that).
with open(config.CONFIG_PATH, "w", encoding="utf-8") as f:
    json.dump({"hotkey": HOTKEY, "chatter": False, "stroll": False, "holidays": False, "watch_clipboard": False,
               "services": [], "open_in_app": "never", "claude_path": sys.executable,
               "sleep_after_s": 0}, f)                # a build machine nobody touches would have it asleep, and silent
open(os.path.join(DATA, "link-offered"), "w").close()

app = args.app
if app and app.rstrip("/").endswith(".app"):
    app = os.path.join(app.rstrip("/"), "Contents", "MacOS", "ClaudeMascot")
command = [os.path.abspath(app)] if app else [sys.executable, os.path.join(ROOT, "run.pyw")]

failed: list[str] = []


def check(name: str, ok: bool, detail: object = "", soft: bool = False) -> bool:
    print(f"{'ok  ' if ok else 'note' if soft else 'FAIL'}  {name}" + (f"   {detail}" if detail != "" else ""), flush=True)
    if not ok and not soft:
        failed.append(name)
    return ok


def log_text() -> str:
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def ui(action: str, wait: float = 0.3, **kw) -> None:
    if not send_control({"cmd": "ui", "action": action, **kw}):
        raise SystemExit(f"FAIL  the app stopped answering at {action!r}\n{log_text()[-3000:]}")
    time.sleep(wait)


def dump() -> dict:
    ui("dump", 0.2)
    lines = [ln for ln in log_text().splitlines() if " dump: " in ln]
    return dict(re.findall(r"(\w+)=(\S+)", lines[-1])) if lines else {}


def shot(name: str) -> str:
    path = os.path.join(OUT, name + ".png")
    ui("shot", 0.2, path=path)
    return path


def count(path: str, rgb: tuple[int, int, int]) -> int:
    """How many pixels of the picture are (almost) this colour."""
    img = QImage(path)
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            n += c.alpha() > 200 and abs(c.red() - rgb[0]) < 6 and abs(c.green() - rgb[1]) < 6 and abs(c.blue() - rgb[2]) < 6
    return n


def hook(event: dict) -> None:
    """One Claude Code hook event, through the same client Claude Code would start."""
    subprocess.run(command + ["--hook"], input=json.dumps(event).encode("utf-8"), timeout=30, check=False)
    time.sleep(0.2)


def front_pid() -> int:
    """The process id of the app that has the keyboard (macOS), 0 if unknown."""
    try:
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=10).stdout.strip()
        info = subprocess.run(["lsappinfo", "info", "-only", "pid", asn], capture_output=True, text=True, timeout=10).stdout
        return int(re.search(r"(\d+)", info.split("=")[-1]).group(1))
    except Exception:  # noqa: BLE001
        return 0


def front_name() -> str:
    try:
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=10).stdout.strip()
        info = subprocess.run(["lsappinfo", "info", "-only", "name", asn], capture_output=True, text=True, timeout=10).stdout
        return info.split("=")[-1].strip().strip('"') or "?"
    except Exception:  # noqa: BLE001
        return "?"


def hotkey_opens_bubble() -> tuple[bool, str]:
    """Press the hotkey the way a keyboard would, if this machine lets a program do that: two ways to try."""
    tried = []

    def opened() -> bool:
        time.sleep(1.2)
        return "pressed" in log_text().split("mascot up")[-1] and dump().get("mode") == "input"

    try:
        import Quartz
        tried.append(f"CGEventPost (allowed to post: {bool(Quartz.CGPreflightPostEventAccess())})")
        flags = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate | Quartz.kCGEventFlagMaskShift
        src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(src, 101, down)          # 101 = F9
            Quartz.CGEventSetFlags(ev, flags)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
            time.sleep(0.08)
        if opened():
            return True, tried[-1]
    except Exception as exc:  # noqa: BLE001
        tried.append(f"CGEventPost failed: {exc}")
    try:
        r = subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 101 using {control down, option down, shift down}'],
                           capture_output=True, text=True, timeout=20)
        tried.append("System Events" + (f" ({r.stderr.strip()[:120]})" if r.returncode else ""))
        if opened():
            return True, tried[-1]
    except Exception as exc:  # noqa: BLE001
        tried.append(f"System Events failed: {exc}")
    return False, "; ".join(tried)


print(f"starting {' '.join(command)}\ndata and pictures in {OUT}", flush=True)
out_file = open(os.path.join(OUT, "stdout.txt"), "wb")
proc = subprocess.Popen(command, stdout=out_file, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
try:
    deadline = time.time() + 60
    while time.time() < deadline and proc.poll() is None and not send_control({"cmd": "ping"}, 3000):
        time.sleep(0.5)
    if not check("the app starts and answers on its control endpoint", proc.poll() is None and send_control({"cmd": "ping"}, 5000),
                 f"exit code {proc.poll()}" if proc.poll() is not None else config.CONTROL_NAME):
        raise SystemExit(1)
    time.sleep(2.5)                                                     # the pop-up animation

    d = dump()
    check("the window is on screen", d.get("visible") == "True", d.get("win", ""))
    shot("0-start")                                                     # with the greeting, or the "can't find Claude" note
    ui("hide", 0.5)
    idle = shot("1-idle")
    check("the sprite is drawn", os.path.exists(idle) and count(idle, BODY) > 500, f"{count(idle, BODY)} body pixels")
    check("no hat before the holiday", count(idle, HAT_RED) == 0)

    ui("holiday", name="christmas", hat="santa")
    hat = shot("2-santa-hat")
    check("the Santa hat is drawn whole", count(hat, HAT_RED) > 400, f"{count(hat, HAT_RED)} red pixels")
    ui("holiday", name=None, hat=None)

    ui("say", 0.9, text="Hello from the smoke test. This is the remark bubble.", ms=6000)
    say = shot("3-say")
    check("the remark bubble shows", dump().get("mode") == "say" and QImage(say).height() > QImage(idle).height())
    ui("hide")

    # three sessions at once, the first through the real hook client
    hook({"hook_event_name": "UserPromptSubmit", "session_id": "aaaa1111", "prompt": "Convert the track to WAV", "cwd": ROOT})
    hook({"hook_event_name": "PreToolUse", "session_id": "aaaa1111", "tool_name": "Bash",
          "tool_input": {"command": "ffmpeg -i track.mp3 track.wav", "description": "Converting the track"}})
    check("a hook event reaches the app through the hook client", "app session aaaa1111" in log_text())
    for sid, prompt, tool, inp in (("bbbb2222", "Tidy the downloads folder", "Glob", {"pattern": "**/*.zip"}),
                                   ("cccc3333", "Write the release notes", "Write", {"file_path": "NOTES.md", "content": "x"})):
        ui("app", 0.1, event={"hook_event_name": "UserPromptSubmit", "session_id": sid, "prompt": prompt})
        ui("app", 0.1, event={"hook_event_name": "PreToolUse", "session_id": sid, "tool_name": tool, "tool_input": inp})
    time.sleep(1.2)
    shot("4-three-sessions")
    d = dump()
    check("three sessions: the mascot and two clones", d.get("clones") == "2" and d.get("mode") == "status", f"clones={d.get('clones')} mode={d.get('mode')}")
    for sid in ("aaaa1111", "bbbb2222", "cccc3333"):
        ui("app", 0.1, event={"hook_event_name": "SessionEnd", "session_id": sid})
    time.sleep(1.0)
    check("the clones leave when the sessions end", dump().get("clones") == "0")
    ui("hide")

    if not args.quiet:
        if MAC:                                      # an app to take the keyboard from, and to give it back to
            subprocess.run(["open", "-a", "Finder"], check=False)
            time.sleep(1.5)
        start_front = front_pid() if MAC else 0
        check("the mascot does not take the keyboard by itself", not MAC or start_front != proc.pid,
              f"in front: {front_name()}" if MAC else "", soft=True)
        ui("permission", 1.0, tool="Bash", detail="rm -rf build")
        shot("5-permission")
        d = dump()
        check("the permission question shows", d.get("mode") == "permission")
        check("the permission question has the keyboard", d.get("active") == "True", soft=True)
        ui("answer", allow=False)
        ui("hide", 1.0)
        if MAC:
            check("after the permission answer the keyboard is back where it was", front_pid() == start_front,
                  f"in front: {front_name()}", soft=True)

        before = front_pid() if MAC else 0
        ui("input", 1.2)
        shot("6-input")
        d = dump()
        check("the input bubble opens", d.get("mode") == "input")
        check("the input bubble has the keyboard", d.get("active") == "True", soft=True)
        if MAC:
            check("the mascot is the app in front while the bubble is open", front_pid() == proc.pid,
                  f"front pid {front_pid()}, mascot {proc.pid}, before {before}", soft=True)
        ui("hide", 1.0)
        if MAC:
            check("the keyboard goes back to the app that had it", front_pid() == before != proc.pid and dump().get("active") == "False",
                  f"in front: {front_name()}", soft=True)
            ok, how = hotkey_opens_bubble()
            check("a posted key press of the hotkey opens the bubble", ok, how, soft=True)
            ui("hide")

        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(os.path.join(OUT, "7-screen.png"))
            check("a picture of the whole screen", True, "7-screen.png", soft=True)
        except Exception as exc:  # noqa: BLE001
            check("a picture of the whole screen", False, exc, soft=True)

    send_control({"cmd": "quit"})
    try:
        proc.wait(15)
    except subprocess.TimeoutExpired:
        pass
    check("the app quits when told", proc.poll() is not None, f"exit code {proc.poll()}")
finally:
    if proc.poll() is None:
        proc.kill()
    out_file.close()
    if os.path.exists(LOG):
        shutil.copyfile(LOG, os.path.join(OUT, "mascot.log"))
    if not config.IS_WIN and os.path.exists(config.CONTROL_NAME):
        os.remove(config.CONTROL_NAME)               # a socket file left by a killed app

text = log_text()
check("the log says the app came up", "mascot up" in text)
bad = [ln for ln in text.splitlines() if " ERROR " in ln or "Traceback" in ln or " CRITICAL " in ln]
check("no errors in the log", not bad, "; ".join(bad[:3]))
if MAC:
    check("the hotkey is registered", "hotkey registered for ⌃⌥⇧F9 (1 of 1)" in text,
          next((ln for ln in text.splitlines() if "hotkey" in ln), "no hotkey line"))
    check("pyobjc is in use", "pyobjc is not installed" not in text)
with open(os.path.join(OUT, "stdout.txt"), encoding="utf-8", errors="replace") as f:
    printed = f.read().strip()
if printed:
    print("--- the app printed ---\n" + printed[-2500:])
print("--- log ---\n" + "\n".join(text.splitlines()[-25:]))
print()
print(f"{len(failed)} failed: {', '.join(failed)}" if failed else "smoke test passed")
sys.exit(1 if failed else 0)
