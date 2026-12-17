"""macOS: what the mascot needs from the system, through pyobjc (AppKit, Quartz) and ctypes.

Window rects are in points, the space Qt itself uses on a Mac. Nothing here
asks for a permission. Two things get better when the mascot has one anyway:
window titles only come back with Screen Recording (without it an app is
recognised by its name, which is enough for everything except "which page is
the browser showing"), and that is all. Idle time and the typing counter come
from the event source's public counters, which need none.

Everything is best-effort: a failing call returns a harmless default, it never
raises into the Qt event loop.
"""
from __future__ import annotations

import ctypes
import logging
import os
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication

log = logging.getLogger(__name__)

try:                                   # pyobjc; the mascot still runs without it, just blind to other windows
    import AppKit
    import Quartz
except Exception:                      # noqa: BLE001 - any import trouble means "not available"
    AppKit = Quartz = None
    log.warning("pyobjc is not installed: no window watching, no focus handling (pip install -r requirements.txt)")

NAME = "mac"
NATIVE_PIXELS = False        # window rects come in points, like Qt's own coordinates
MEDIA_TITLES = False         # Spotify's window title does not name the song here
BAR = "Dock"
LOW_BATTERY_PERCENT = 20

HOME = os.path.expanduser("~")
CLAUDE_BUNDLE_ID = "com.anthropic.claudefordesktop"
LOGIN_LABEL = "io.github.pizzabro69.claude-mascot"
LOGIN_PLIST = os.path.join(HOME, "Library", "LaunchAgents", LOGIN_LABEL + ".plist")

MENUBAR_LAYER = 24           # kCGMainMenuWindowLevel: the menu bar's own window
NOTCH_MAX = 40               # a fullscreen window on a notched display starts this far down at most
# owners whose windows are furniture, not something the person is looking at
SYSTEM_OWNERS = {"windowserver", "dock", "controlcenter", "notificationcenter", "spotlight", "systemuiserver",
                 "windowmanager", "loginwindow", "screenshot", "screencaptureui", "textinputmenuagent",
                 "wallpaper", "coreservicesuiagent", "universalcontrol", "accessibilityuiserver"}

_HID_STATE = 1               # kCGEventSourceStateHIDSystemState: what the hardware did
_ANY_INPUT = 0xFFFFFFFF      # kCGAnyInputEventType
_KEY_DOWN = 10               # kCGEventKeyDown


def _load_cg():
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        cg.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
        cg.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        cg.CGEventSourceCounterForEventType.restype = ctypes.c_uint32
        cg.CGEventSourceCounterForEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        return cg
    except (OSError, AttributeError) as exc:
        log.debug("CoreGraphics unavailable: %s", exc)
        return None


_cg = _load_cg()


# ---- the window server's list ----

def _norm(name) -> str:
    """'Google Chrome' -> 'googlechrome': app names the way the scene tables spell them."""
    return "".join(str(name or "").lower().split())


_snap: tuple[float, list[dict], list[QRect]] = (0.0, [], [])
_full: dict[int, tuple] = {}     # window id -> its rect when it was judged fullscreen (see visible_windows)


def _snapshot() -> tuple[list[dict], list[QRect]]:
    """Every on-screen window, front to back, and the menu bars showing; cached for half a second."""
    global _snap
    now = time.monotonic()
    if now - _snap[0] < 0.5:
        return _snap[1], _snap[2]
    wins: list[dict] = []
    menubars: list[QRect] = []
    if Quartz is not None:
        try:
            opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
            for info in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or ():
                b = info.get("kCGWindowBounds") or {}
                rect = QRect(int(b.get("X", 0)), int(b.get("Y", 0)), int(b.get("Width", 0)), int(b.get("Height", 0)))
                layer = int(info.get("kCGWindowLayer", 0))
                exe = _norm(info.get("kCGWindowOwnerName"))
                if layer == MENUBAR_LAYER and exe == "windowserver":
                    menubars.append(rect)
                    continue
                if float(info.get("kCGWindowAlpha", 1.0)) <= 0.01:
                    continue
                wins.append({"id": int(info.get("kCGWindowNumber", 0)), "pid": int(info.get("kCGWindowOwnerPID", 0)),
                             "exe": exe, "title": str(info.get("kCGWindowName") or ""), "rect": rect, "layer": layer})
        except Exception:
            log.debug("window list unreadable", exc_info=True)
    _snap = (now, wins, menubars)
    return wins, menubars


def _screen_rect(rect: QRect) -> QRect:
    """The display a window is on (the one holding its centre), in the same points."""
    c = rect.center()
    screens = QGuiApplication.screens() if QGuiApplication.instance() is not None else []
    for s in screens:
        if s.geometry().contains(c):
            return s.geometry()
    return screens[0].geometry() if screens else QRect()


def _covers(win: QRect, mon: QRect, tol: int = 1) -> bool:
    return (win.left() <= mon.left() + tol and win.top() <= mon.top() + tol
            and win.right() >= mon.right() - tol and win.bottom() >= mon.bottom() - tol)


def _below_notch(win: QRect, mon: QRect) -> bool:
    """Covers the display except a strip at the top: fullscreen on a notched display, or a zoomed window with the Dock hidden."""
    return (win.left() <= mon.left() + 1 and win.right() >= mon.right() - 1 and win.bottom() >= mon.bottom() - 1
            and mon.top() < win.top() <= mon.top() + NOTCH_MAX)


def _is_fullscreen(wid: int, rect: QRect, mon: QRect, menubars: list[QRect]) -> bool:
    if mon.isEmpty():
        return False
    if _covers(rect, mon):
        return True
    key = (rect.x(), rect.y(), rect.width(), rect.height())
    if _full.get(wid) == key:                     # judged fullscreen before and it has not moved: the menu bar
        return True                               # sliding in over it does not end the fullscreen
    if _below_notch(rect, mon) and not any(mon.contains(m.topLeft()) for m in menubars):
        _full[wid] = key
        return True
    return False


def visible_windows(own_pid: int) -> list[dict]:
    """Every real window showing on any display: id, exe (the app's name), title, rect, its display, fullscreen or not."""
    raw, menubars = _snapshot()
    wins: list[dict] = []
    seen: set[int] = set()
    for w in raw:
        if w["layer"] != 0 or w["pid"] == own_pid or w["exe"] in SYSTEM_OWNERS:
            continue
        rect = w["rect"]
        if rect.width() < 200 or rect.height() < 150:
            continue
        mon = _screen_rect(rect)
        seen.add(w["id"])
        wins.append({"id": w["id"], "exe": w["exe"], "title": w["title"], "rect": rect, "monitor": mon,
                     "fullscreen": _is_fullscreen(w["id"], rect, mon, menubars)})
    for wid in [k for k in _full if k not in seen]:
        del _full[wid]
    return wins


def foreground(own_pid: int) -> dict | None:
    """The window in front (the first normal one in the window server's order): id, exe, title, rect."""
    raw, _ = _snapshot()
    for w in raw:
        if w["layer"] != 0 or w["exe"] in SYSTEM_OWNERS or w["rect"].width() < 120 or w["rect"].height() < 80:
            continue
        if w["pid"] == own_pid:
            return None
        return {"id": w["id"], "exe": w["exe"], "title": w["title"], "rect": w["rect"]}
    return None


# ---- idle, typing, battery ----

def idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input; 0.0 if unknown."""
    if _cg is None:
        return 0.0
    try:
        return max(0.0, float(_cg.CGEventSourceSecondsSinceLastEventType(_HID_STATE, _ANY_INPUT)))
    except Exception:
        log.debug("idle time unreadable", exc_info=True)
        return 0.0


def key_count() -> int | None:
    """How many keys went down since login (a counter, not the keys themselves); None if unknown."""
    if _cg is None:
        return None
    try:
        return int(_cg.CGEventSourceCounterForEventType(_HID_STATE, _KEY_DOWN))
    except Exception:
        return None


def battery() -> dict:
    """Current power state. Without a battery (a desktop Mac): percent None, plugged True, low False."""
    state = {"percent": None, "plugged": True, "low": False}
    try:
        out = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return state
    m = re.search(r"(\d+)%", out)
    if not m:
        return state
    percent = int(m.group(1))
    plugged = "Battery Power" not in (out.splitlines() or [""])[0]
    return {"percent": percent, "plugged": plugged, "low": percent <= LOW_BATTERY_PERCENT and not plugged}


# ---- focus ----

_previous_app = None     # the app that was in front before the bubble took the keyboard


def _cocoa() -> bool:
    """On the real screen, with AppKit to talk to (not Qt's offscreen platform, as in the tests)."""
    return AppKit is not None and QGuiApplication.platformName() == "cocoa"


def _front_app():
    """The app in front that is not this one: by AppKit's word, else the owner of the frontmost window."""
    me = os.getpid()
    try:
        front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is not None and front.processIdentifier() != me:
            return front
    except Exception:
        log.warning("frontmost app unreadable", exc_info=True)
    raw, _ = _snapshot()
    for w in raw:
        if w["layer"] == 0 and w["pid"] != me and w["exe"] not in SYSTEM_OWNERS:
            return AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(w["pid"])
    return None


def activate_window(widget) -> None:
    """Give our window the keyboard: an app in the background has to come forward first."""
    global _previous_app
    if not _cocoa():
        return
    try:
        me = AppKit.NSApplication.sharedApplication()
        if not me.isActive():                        # already in front (two bubbles in a row): keep who had it before
            _previous_app = _front_app()
            log.info("taking the keyboard from %s", _previous_app.localizedName() if _previous_app is not None else "nobody")
        me.activateIgnoringOtherApps_(True)
    except Exception:
        log.warning("could not take the keyboard", exc_info=True)


def release_focus() -> None:
    """The bubble is done with the keyboard: give it back to the app that had it."""
    global _previous_app
    app, _previous_app = _previous_app, None
    if not _cocoa() or app is None:
        return
    try:
        me = AppKit.NSApplication.sharedApplication()
        if not me.isActive() or app.isTerminated():  # the person already clicked into something else
            return
        if hasattr(me, "yieldActivationToApplication_"):
            # macOS 14 and later: an app is only let to the front when the one in front yields to it
            me.yieldActivationToApplication_(app)
            handed = app.activateFromApplication_options_(AppKit.NSRunningApplication.currentApplication(), 0)
        else:
            handed = app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
        log.info("keyboard back to %s: %s", app.localizedName(), "ok" if handed else "refused")
    except Exception:
        log.warning("could not hand the keyboard back", exc_info=True)


def focus_claude_app() -> bool:
    """Bring the Claude desktop app to the front; False when it is not running."""
    if AppKit is None:
        return False
    try:
        apps = list(AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(CLAUDE_BUNDLE_ID) or ())
        if not apps:
            apps = [a for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications()
                    if str(a.localizedName() or "") == "Claude" and a.activationPolicy() == 0]
        if not apps:
            return False
        apps[0].activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
        return True
    except Exception:
        log.debug("could not bring the Claude app forward", exc_info=True)
        return False


# ---- the app and its window ----

def prepare_app() -> None:
    """Before the QApplication exists: keep Qt from giving this process a Dock icon."""
    os.environ.setdefault("QT_MAC_DISABLE_FOREGROUND_APPLICATION_TRANSFORM", "1")


def app_ready() -> None:
    """Once the QApplication exists: a menu bar extra without a Dock icon that can still take the keyboard."""
    threading.Thread(target=_read_shell_path, name="shell-path", daemon=True).start()
    if not _cocoa():
        return
    try:
        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    except Exception:
        log.debug("activation policy not set", exc_info=True)


def window_flags():
    return Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint


def prepare_window(widget) -> None:
    """Before the window shows: a tool window normally hides when its app is not the active one."""
    widget.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)


def window_shown(widget) -> None:
    """Once the window is on screen: on every Space, over fullscreen apps, no shadow around the sprite."""
    if not _cocoa():
        return
    try:
        import objc
        view = objc.objc_object(c_void_p=int(widget.winId()))
        win = view.window()
        if win is None:
            return
        win.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                                   | AppKit.NSWindowCollectionBehaviorStationary
                                   | AppKit.NSWindowCollectionBehaviorIgnoresCycle
                                   | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
        win.setHidesOnDeactivate_(False)
        win.setHasShadow_(False)
    except Exception:
        log.debug("window not prepared", exc_info=True)


def gui_python() -> str:
    """The interpreter to start helper processes with."""
    return sys.executable


# ---- the Claude Code CLI and its PATH ----

_STATIC_PATH = [os.path.join(HOME, ".local", "bin"), os.path.join(HOME, "bin"), "/opt/homebrew/bin",
                "/opt/homebrew/sbin", "/usr/local/bin"]
_shell_path: list[str] = []


def _read_shell_path() -> None:
    """The PATH a terminal would have: an app started from the Finder or at login gets a bare one."""
    shell = os.environ.get("SHELL") or "/bin/zsh"
    try:
        out = subprocess.run([shell, "-lc", 'printf "\\n%s" "$PATH"'], capture_output=True, text=True, timeout=6,
                             stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return
    last = (out.strip().splitlines() or [""])[-1]
    _shell_path[:] = [p for p in last.split(":") if p.startswith("/")]
    log.info("login shell PATH has %d folders", len(_shell_path))


def extra_path() -> list[str]:
    """Folders to put on PATH for the Claude run, in order, without the ones already there."""
    have = set((os.environ.get("PATH") or "").split(":"))
    out: list[str] = []
    for p in _shell_path + _STATIC_PATH:
        if p not in have and p not in out and os.path.isdir(p):
            out.append(p)
    return out


def find_claude() -> str | None:
    """The Claude Code CLI, wherever its installer, Homebrew or npm put it."""
    for folder in [None] + _shell_path + _STATIC_PATH + [os.path.join(HOME, ".claude", "local"),
                                                          os.path.join(HOME, ".npm-global", "bin")]:
        found = shutil.which("claude") if folder is None else os.path.join(folder, "claude")
        if found and os.path.isfile(found) and os.access(found, os.X_OK):
            return found
    return None


# ---- start at login ----

LOGIN_ITEM = True


def _launch_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run.pyw")]


def login_item() -> bool:
    return os.path.exists(LOGIN_PLIST)


def set_login_item(on: bool) -> None:
    """A LaunchAgent that starts the mascot when you log in; removing the file is all it takes to undo."""
    if not on:
        if os.path.exists(LOGIN_PLIST):
            os.remove(LOGIN_PLIST)
        return
    os.makedirs(os.path.dirname(LOGIN_PLIST), exist_ok=True)
    with open(LOGIN_PLIST, "wb") as f:
        plistlib.dump({"Label": LOGIN_LABEL, "ProgramArguments": _launch_command(), "RunAtLoad": True,
                       "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua", "WorkingDirectory": HOME}, f)
