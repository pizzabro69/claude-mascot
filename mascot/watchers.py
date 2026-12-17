"""Watch the system so the mascot can react to what the person is doing.

`SystemWatcher` polls the desktop through `system.py` (Win32 on Windows, the
window server on a Mac) and Qt, and emits plain signals; it draws nothing
itself. The pet uses them to

- hide when a fullscreen game or video is in front (`fullscreen_changed`, with the monitor it covers),
- see what Spotify is playing (`media_changed`, where the window title says so),
- glance at the window you just switched to (`foreground_changed`),
- fall asleep when you walk away and wake up when you are back (`idle_changed`),
- worry about a battery that is running down unplugged (`battery_changed`),
- offer to do something with text you just copied (`clipboard_text`).

Everything is best-effort: a failing poll is logged and skipped, it never
raises into the Qt event loop.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import QObject, QRect, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from . import system

__all__ = ["SystemWatcher"]

log = logging.getLogger(__name__)

POLL_MS = 1000           # foreground / fullscreen / idle
BATTERY_POLL_MS = 30_000
DEBOUNCE_POLLS = 2       # a window must stay in front this many polls to count as a switch
IDLE_RESUME_S = 2.0      # idle stretch ends once idle time drops under this
BATTERY_STEP = 5         # re-emit when the percentage moved at least this much
CLIP_MIN, CLIP_MAX = 3, 4000
WINDOWS_EVERY_POLLS = 2   # the scan of every visible window (scenes, Spotify, fullscreen anywhere)
MEDIA_APP = "spotify"
NOT_PLAYING_TITLES = {"spotify", "spotify premium", "spotify free"}


class SystemWatcher(QObject):
    """Emits what the pet needs to know about the desktop. Call `start()` once a QGuiApplication exists."""

    fullscreen_changed = Signal(bool, QRect)      # a fullscreen window is showing (anywhere, focused or not); its monitor
    media_changed = Signal(str)                   # Spotify's window title while a song plays ("Artist - Song"), "" when not
    windows_changed = Signal(list)                # every visible window (dicts: id, exe, title, rect, monitor, fullscreen) when the set changes
    foreground_changed = Signal(str, str, QRect)  # the app (exe name on Windows, app name on a Mac; lower-case), window title, window rect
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
        self._current_id = 0        # last window reported as foreground
        self._current: dict | None = None
        self._candidate_id = 0      # window seen in front on the latest poll(s)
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
            fg = system.foreground(self._own_pid)
            self._current = fg
            self._current_id = self._candidate_id = fg["id"] if fg else 0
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
        return system.idle_seconds()

    def is_fullscreen(self) -> bool:
        return self._fullscreen

    def battery(self) -> dict:
        """Current power state. Without a readable battery: percent None, plugged True, low False."""
        return system.battery()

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
        fg = system.foreground(self._own_pid)
        if fg is None:                 # our own bubble or sprite took focus (or nothing is in front): nothing changed out there
            return
        wid = fg["id"]
        if wid == self._candidate_id:
            self._candidate_polls += 1
        else:
            self._candidate_id, self._candidate_polls = wid, 1
        if wid == self._current_id:
            self._current = fg         # same window, maybe a new title or place
        elif self._candidate_polls >= DEBOUNCE_POLLS:
            self._current_id, self._current = wid, fg
            self.foreground_changed.emit(fg["exe"], fg["title"], fg["rect"])

    def foreground(self) -> tuple[str, str, QRect]:
        """The window in front right now: (app, title, rect); the first one is never emitted."""
        fg = self._current
        return (fg["exe"], fg["title"], fg["rect"]) if fg else ("", "", QRect())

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
        wins = system.visible_windows(self._own_pid)
        self._windows = wins
        title = next((w["title"] for w in wins if w["exe"].startswith(MEDIA_APP)), "") if system.MEDIA_TITLES else ""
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
