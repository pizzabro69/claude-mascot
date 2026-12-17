"""Windows: what the mascot needs from the system, through ctypes (user32, kernel32, dwmapi).

Window rects are in physical pixels, as Win32 reports them. Everything is
best-effort: a failing call returns a harmless default, it never raises into
the Qt event loop. Idle time comes from GetLastInputInfo, which sees keyboard
and mouse input but not game controllers.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os
import shutil

from PySide6.QtCore import QRect

log = logging.getLogger(__name__)

NAME = "windows"
NATIVE_PIXELS = True         # window rects come in physical pixels
MEDIA_TITLES = True          # Spotify's window title names the song that plays
BAR = "taskbar"
LOW_BATTERY_PERCENT = 20

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
DWMWA_CLOAKED = 14


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wt.DWORD),
        ("BatteryFullLifeTime", wt.DWORD),
    ]


def _load_win32():
    """Private DLL handles so our argtypes/restypes never leak into other modules."""
    try:
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
    except (AttributeError, OSError) as exc:  # not Windows, or no DLLs
        log.debug("win32 unavailable: %s", exc)
        return None, None
    try:
        u.GetForegroundWindow.argtypes = []
        u.GetForegroundWindow.restype = wt.HWND
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.GetWindowThreadProcessId.restype = wt.DWORD
        u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.restype = ctypes.c_int
        u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.GetWindowRect.restype = wt.BOOL
        u.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
        u.MonitorFromWindow.restype = wt.HMONITOR
        u.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
        u.GetMonitorInfoW.restype = wt.BOOL
        u.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        u.GetLastInputInfo.restype = wt.BOOL
        k.GetTickCount.argtypes = []
        k.GetTickCount.restype = wt.DWORD
        k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k.OpenProcess.restype = wt.HANDLE
        k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        k.QueryFullProcessImageNameW.restype = wt.BOOL
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.CloseHandle.restype = wt.BOOL
        k.GetSystemPowerStatus.argtypes = [ctypes.POINTER(SYSTEM_POWER_STATUS)]
        k.GetSystemPowerStatus.restype = wt.BOOL
        u.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
        u.EnumWindows.restype = wt.BOOL
        u.IsWindowVisible.argtypes = [wt.HWND]
        u.IsWindowVisible.restype = wt.BOOL
        u.IsIconic.argtypes = [wt.HWND]
        u.IsIconic.restype = wt.BOOL
    except AttributeError as exc:
        log.debug("win32 prototype setup failed: %s", exc)
        return None, None
    return u, k


user32, kernel32 = _load_win32()


# ---- low-level readers (each returns a harmless default on failure) ----

def _load_dwm():
    try:
        d = ctypes.WinDLL("dwmapi")
        d.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
        d.DwmGetWindowAttribute.restype = ctypes.c_long
        return d
    except (AttributeError, OSError):
        return None


dwmapi = _load_dwm()


def _cloaked(hwnd: int) -> bool:
    """A window Windows keeps but does not show (a suspended Store app, another virtual desktop)."""
    if dwmapi is None:
        return False
    v = wt.DWORD(0)
    return dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v)) == 0 and v.value != 0


def _foreground_hwnd() -> int:
    if user32 is None:
        return 0
    try:
        return int(user32.GetForegroundWindow() or 0)
    except Exception:
        log.debug("GetForegroundWindow failed", exc_info=True)
        return 0


def _window_pid(hwnd: int) -> int:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _process_name(pid: int) -> str:
    """Lower-cased exe basename of `pid`, or '' when it cannot be read (e.g. protected process)."""
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = user32.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value[:n] if n > 0 else ""


def _window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    n = user32.GetClassNameW(hwnd, buf, len(buf))
    return buf.value[:n] if n > 0 else ""


def _window_rect(hwnd: int) -> QRect | None:
    rc = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
        return None
    return QRect(rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)


def _monitor_rect(hwnd: int) -> QRect | None:
    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not mon:
        return None
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
        return None
    rc = info.rcMonitor
    return QRect(rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)


def visible_windows(own_pid: int) -> list[dict]:
    """Every real top-level window showing on any monitor: id, exe, title, rect, its monitor, fullscreen or not."""
    if user32 is None:
        return []
    wins: list[dict] = []

    def visit(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or _cloaked(hwnd):
                return True
            title = _window_title(hwnd)
            if not title or _window_class(hwnd) in SHELL_CLASSES:
                return True
            pid = _window_pid(hwnd)
            if pid == own_pid:
                return True
            rect, mon = _window_rect(hwnd), _monitor_rect(hwnd)
            if rect is None or mon is None or mon.isEmpty() or rect.width() < 200 or rect.height() < 150:
                return True
            wins.append({"id": int(hwnd), "exe": _process_name(pid), "title": title, "rect": rect, "monitor": mon,
                         "fullscreen": _covers(rect, mon)})
        except Exception:
            log.debug("window %#x unreadable", hwnd, exc_info=True)
        return True

    user32.EnumWindows(WNDENUMPROC(visit), 0)
    return wins


def _covers(win: QRect, mon: QRect, tol: int = 1) -> bool:
    return (win.left() <= mon.left() + tol and win.top() <= mon.top() + tol
            and win.right() >= mon.right() - tol and win.bottom() >= mon.bottom() - tol)


# ---- the rest of the interface ----

def foreground(own_pid: int) -> dict | None:
    """The window in front: id, exe, title, rect. None when it is one of ours, or nothing is."""
    hwnd = _foreground_hwnd()
    if not hwnd:
        return None
    try:
        pid = _window_pid(hwnd)
        if pid == own_pid:
            return None
        return {"id": hwnd, "exe": _process_name(pid), "title": _window_title(hwnd), "rect": _window_rect(hwnd) or QRect()}
    except Exception:
        log.debug("foreground window unreadable", exc_info=True)
        return None


def idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input anywhere on the system; 0.0 if unknown."""
    if user32 is None:
        return 0.0
    try:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = int(kernel32.GetTickCount())
        return ((now - int(info.dwTime)) % 2**32) / 1000.0  # tick count wraps every 49.7 days
    except Exception:
        log.debug("GetLastInputInfo failed", exc_info=True)
        return 0.0


def battery() -> dict:
    """Current power state. Without a readable battery: percent None, plugged True, low False."""
    state = {"percent": None, "plugged": True, "low": False}
    if kernel32 is None:
        return state
    try:
        sps = SYSTEM_POWER_STATUS()
        if not kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            return state
        percent = None if sps.BatteryLifePercent == 255 else int(sps.BatteryLifePercent)
        plugged = sps.ACLineStatus == 1
        low = percent is not None and percent <= LOW_BATTERY_PERCENT and not plugged
        return {"percent": percent, "plugged": plugged, "low": low}
    except Exception:
        log.debug("GetSystemPowerStatus failed", exc_info=True)
        return state


def _force_foreground(hwnd: int) -> None:
    """Windows refuses focus to background processes; attach to the foreground thread first."""
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    fg = u.GetForegroundWindow()
    if fg == hwnd:
        return
    fg_tid = u.GetWindowThreadProcessId(fg, None) if fg else 0
    my_tid = k.GetCurrentThreadId()
    attached = bool(fg_tid and fg_tid != my_tid and u.AttachThreadInput(fg_tid, my_tid, True))
    u.SetForegroundWindow(hwnd)
    u.BringWindowToTop(hwnd)
    if attached:
        u.AttachThreadInput(fg_tid, my_tid, False)


def activate_window(widget) -> None:
    """Give our window the keyboard (the input bubble, a permission question)."""
    _force_foreground(int(widget.winId()))


def release_focus() -> None:
    """Nothing to do: Windows hands the keyboard back by itself when the bubble closes."""


def focus_claude_app() -> bool:
    """Bring the Claude desktop app's window to the front; False when it has none."""
    for win in visible_windows(os.getpid()):
        if win["exe"] == "claude.exe":
            _force_foreground(win["id"])
            return True
    return False


def prepare_app() -> None:
    """Before the QApplication exists: nothing needed here."""


def app_ready() -> None:
    """Once the QApplication exists: nothing needed here."""


def prepare_window(widget) -> None:
    """Before the window shows: nothing needed here."""


def window_shown(widget) -> None:
    """Once the window is on screen: nothing needed here."""


def key_count() -> int | None:
    """Not used here: the keyboard hook in hotkey_win.py sees the typing itself."""
    return None


def window_flags():
    from PySide6.QtCore import Qt
    return Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool


def gui_python() -> str:
    """The interpreter to start helper processes with: pythonw, so no console window flashes."""
    import sys
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return pythonw if os.path.exists(pythonw) else sys.executable


def find_claude() -> str | None:
    """The Claude Code CLI, wherever its installer or npm put it."""
    home = os.path.expanduser("~")
    return shutil.which("claude") or next((c for c in (
        os.path.join(home, ".local", "bin", "claude.exe"),
        os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd"),
    ) if os.path.exists(c)), None)


def extra_path() -> list[str]:
    """Folders to add to PATH for the Claude run: none, a Windows process inherits the full one."""
    return []


LOGIN_ITEM = False            # autostart is the Startup-folder shortcut that install.ps1 makes


def login_item() -> bool:
    return False


def set_login_item(on: bool) -> None:
    raise NotImplementedError
