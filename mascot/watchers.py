"""Watch the system so the mascot can react to what the person is doing.

`SystemWatcher` polls Windows through ctypes (user32 / kernel32) and Qt and
emits plain signals; it draws nothing itself. The pet uses them to

- hide when a fullscreen game or video is in front (`fullscreen_changed`, with the monitor it covers),
- see what Spotify is playing (`media_changed`),
- glance at the window you just switched to (`foreground_changed`),
- fall asleep when you walk away and wake up when you are back (`idle_changed`),
- worry about a battery that is running down unplugged (`battery_changed`),
- offer to do something with text you just copied (`clipboard_text`).

Everything is best-effort: a failing Win32 call is logged at DEBUG and skipped,
it never raises into the Qt event loop. Idle time comes from GetLastInputInfo,
which sees keyboard and mouse input but not game controllers.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os

from PySide6.QtCore import QObject, QRect, QTimer, Signal
from PySide6.QtGui import QGuiApplication

__all__ = ["SystemWatcher"]

log = logging.getLogger(__name__)

POLL_MS = 1000           # foreground / fullscreen / idle
BATTERY_POLL_MS = 30_000
DEBOUNCE_POLLS = 2       # a window must stay in front this many polls to count as a switch
IDLE_RESUME_S = 2.0      # idle stretch ends once idle time drops under this
LOW_BATTERY_PERCENT = 20
BATTERY_STEP = 5         # re-emit when the percentage moved at least this much
CLIP_MIN, CLIP_MAX = 3, 4000

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
WINDOWS_EVERY_POLLS = 2   # the scan of every visible window (scenes, Spotify, fullscreen anywhere)
DWMWA_CLOAKED = 14
MEDIA_EXE = "spotify.exe"
NOT_PLAYING_TITLES = {"spotify", "spotify premium", "spotify free"}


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


def _visible_windows(own_pid: int) -> list[dict]:
    """Every real top-level window showing on any monitor: exe, title, rect, its monitor, fullscreen or not."""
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
            wins.append({"hwnd": hwnd, "exe": _process_name(pid), "title": title, "rect": rect, "monitor": mon,
                         "fullscreen": _covers(rect, mon)})
        except Exception:
            log.debug("window %#x unreadable", hwnd, exc_info=True)
        return True

    user32.EnumWindows(WNDENUMPROC(visit), 0)
    return wins


def _covers(win: QRect, mon: QRect, tol: int = 1) -> bool:
    return (win.left() <= mon.left() + tol and win.top() <= mon.top() + tol
            and win.right() >= mon.right() - tol and win.bottom() >= mon.bottom() - tol)


class SystemWatcher(QObject):
    """Emits what the pet needs to know about the desktop. Call `start()` once a QGuiApplication exists."""

    fullscreen_changed = Signal(bool, QRect)      # a fullscreen window is showing (anywhere, focused or not); its monitor (physical px)
    media_changed = Signal(str)                   # Spotify's window title while a song plays ("Artist - Song"), "" when not
    windows_changed = Signal(list)                # every visible window (dicts: exe, title, rect, monitor, fullscreen) when the set changes
    foreground_changed = Signal(str, str, QRect)  # exe name (lower-case, no path), window title, window rect
    idle_changed = Signal(bool, float)            # (True, idle_s) when away for idle_after_s; (False, longest_idle_s) when back
    battery_changed = Signal(dict)                # {"percent": int | None, "plugged": bool, "low": bool}
    clipboard_text = Signal(str)                  # text the user copied (stripped, 3..4000 chars)

    def __init__(self, idle_after_s: float = 300.0, ignore_own_process: bool = True, parent=None):
        super().__init__(parent)
        self._idle_after = float(idle_after_s)
        self._ignore_own = bool(ignore_own_process)
        self._own_pid = os.getpid()
        self._running = False
        self._warned = False

        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._battery_timer = QTimer(self)
        self._battery_timer.setInterval(BATTERY_POLL_MS)
        self._battery_timer.timeout.connect(self._poll_battery)
        self._clipboard = None

        # foreground debounce
        self._current_hwnd = 0      # last window reported as foreground
        self._candidate_hwnd = 0    # window seen in front on the latest poll(s)
        self._candidate_polls = 0
        # fullscreen
        self._fullscreen = False
        # idle
        self._idle_active = False
        self._idle_peak = 0.0
        # battery
        self._last_battery: dict | None = None
        # clipboard
        self._last_clip = ""
        # the visible windows (every monitor)
        self._media = ""
        self._windows: list[dict] = []
        self._windows_sig = None
        self._fs_monitor = QRect()
        self._polls = 0

    # ---- lifecycle ----

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        try:
            hwnd = _foreground_hwnd()
            self._current_hwnd = self._candidate_hwnd = hwnd
            self._candidate_polls = DEBOUNCE_POLLS
        except Exception:
            log.debug("initial foreground probe failed", exc_info=True)
        try:
            self._poll_windows()
        except Exception:
            log.debug("initial window scan failed", exc_info=True)
        self._poll_battery(force=True)
        try:
            app = QGuiApplication.instance()
            self._clipboard = app.clipboard() if app is not None else None
            if self._clipboard is not None:
                self._clipboard.dataChanged.connect(self._on_clipboard)
            else:
                log.debug("no QGuiApplication, clipboard watching disabled")
        except Exception:
            self._clipboard = None
            log.debug("clipboard connect failed", exc_info=True)
        self._timer.start()
        self._battery_timer.start()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._timer.stop()
        self._battery_timer.stop()
        if self._clipboard is not None:
            try:
                self._clipboard.dataChanged.disconnect(self._on_clipboard)
            except (RuntimeError, TypeError):
                pass
            self._clipboard = None

    # ---- current values ----

    def idle_seconds(self) -> float:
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

    def is_fullscreen(self) -> bool:
        return self._fullscreen

    def battery(self) -> dict:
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

    # ---- polling ----

    def _poll(self) -> None:
        try:
            self._poll_foreground()
        except Exception:
            if not self._warned:
                self._warned = True
                log.warning("foreground poll failed", exc_info=True)
        try:
            self._poll_idle()
        except Exception:
            log.debug("idle poll failed", exc_info=True)
        self._polls += 1
        if self._polls % WINDOWS_EVERY_POLLS == 0:
            try:
                self._poll_windows()
            except Exception:
                log.debug("window scan failed", exc_info=True)

    def _poll_foreground(self) -> None:
        hwnd = _foreground_hwnd()
        if hwnd and _window_pid(hwnd) == os.getpid():
            return                     # our own bubble or sprite took focus: nothing changed out there
        if hwnd:
            if hwnd == self._candidate_hwnd:
                self._candidate_polls += 1
            else:
                self._candidate_hwnd, self._candidate_polls = hwnd, 1
            if self._candidate_polls >= DEBOUNCE_POLLS and hwnd != self._current_hwnd:
                self._current_hwnd = hwnd
                self._emit_foreground(hwnd)

    def foreground(self) -> tuple[str, str, QRect]:
        """The window in front right now: (exe name, title, rect in physical px); the first one is never emitted."""
        h = self._current_hwnd
        if not h:
            return "", "", QRect()
        try:
            return _process_name(_window_pid(h)), _window_title(h), _window_rect(h) or QRect()
        except Exception:
            return "", "", QRect()

    def _emit_foreground(self, hwnd: int) -> None:
        name = title = ""
        rect = None
        try:
            name = _process_name(_window_pid(hwnd))
        except Exception:
            log.debug("process name of hwnd %#x unreadable", hwnd, exc_info=True)
        try:
            title = _window_title(hwnd)
        except Exception:
            log.debug("title of hwnd %#x unreadable", hwnd, exc_info=True)
        try:
            rect = _window_rect(hwnd)
        except Exception:
            log.debug("rect of hwnd %#x unreadable", hwnd, exc_info=True)
        self.foreground_changed.emit(name, title, rect if rect is not None else QRect())

    def _poll_idle(self) -> None:
        idle = self.idle_seconds()
        if not self._idle_active:
            if idle >= self._idle_after:
                self._idle_active = True
                self._idle_peak = idle
                self.idle_changed.emit(True, idle)
        else:
            self._idle_peak = max(self._idle_peak, idle)
            if idle < IDLE_RESUME_S:
                self._idle_active = False
                total, self._idle_peak = self._idle_peak, 0.0
                self.idle_changed.emit(False, total)

    def _poll_windows(self) -> None:
        """Scan every visible window: what plays on Spotify, a fullscreen window on any monitor, the set of windows."""
        wins = _visible_windows(self._own_pid) if user32 is not None else []
        self._windows = wins
        title = next((w["title"] for w in wins if w["exe"] == MEDIA_EXE), "")
        title = title if " - " in title and title.lower() not in NOT_PLAYING_TITLES else ""
        if title != self._media:
            self._media = title
            self.media_changed.emit(title)
        fs = next((w for w in wins if w["fullscreen"]), None)
        if (fs is not None) != self._fullscreen or (fs is not None and fs["monitor"] != self._fs_monitor):
            self._fullscreen = fs is not None
            self._fs_monitor = fs["monitor"] if fs else QRect()
            log.info("fullscreen window %s (%s %r)", "showing" if fs else "gone", fs["exe"] if fs else "", fs["title"][:40] if fs else "")
            self.fullscreen_changed.emit(self._fullscreen, self._fs_monitor)
        sig = tuple(sorted((w["exe"], w["title"], w["fullscreen"]) for w in wins))
        if sig != self._windows_sig:
            self._windows_sig = sig
            self.windows_changed.emit(wins)

    def windows(self) -> list[dict]:
        return self._windows

    def media(self) -> str:
        return self._media

    def _poll_battery(self, force: bool = False) -> None:
        try:
            now = self.battery()
            if force or self._battery_differs(self._last_battery, now):
                self._last_battery = now
                self.battery_changed.emit(dict(now))
        except Exception:
            log.debug("battery poll failed", exc_info=True)

    @staticmethod
    def _battery_differs(old: dict | None, new: dict) -> bool:
        if old is None:
            return True
        if old["plugged"] != new["plugged"] or old["low"] != new["low"]:
            return True
        op, np_ = old["percent"], new["percent"]
        if op is None or np_ is None:
            return op is not np_
        return abs(np_ - op) >= BATTERY_STEP

    # ---- clipboard ----

    def _on_clipboard(self) -> None:
        try:
            cb = self._clipboard
            if cb is None or cb.ownsClipboard():  # we put it there ourselves
                return
            mime = cb.mimeData()
            if mime is None or not mime.hasText():
                return
            text = (mime.text() or "").strip()
            if not (CLIP_MIN <= len(text) <= CLIP_MAX) or text == self._last_clip:
                return
            self._last_clip = text
            self.clipboard_text.emit(text)
        except Exception:
            log.debug("clipboard read failed", exc_info=True)
