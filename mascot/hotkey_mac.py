"""Global hotkey on macOS through Carbon's RegisterEventHotKey.

It needs no permission (unlike an event tap), and the combo is swallowed before
the app in front sees it. Carbon delivers a press and a release event on the
main thread, through the same run loop Qt runs, so tap versus hold works the
way it does on Windows: a short tap (released within HOLD_MS) emits `pressed`;
keeping the key down emits `held` once, the moment HOLD_MS passes.

`typing` comes from the event source's key-down counter, polled a few times a
second. It counts keys; which keys they were never reaches this process.
"""
from __future__ import annotations

import collections
import ctypes
import logging
import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import system_mac

log = logging.getLogger(__name__)

HOLD_MS = 400      # key still down after this long counts as a hold, not a press
DEFAULT = "ctrl+alt+c"

CMD, SHIFT, OPTION, CONTROL = 0x0100, 0x0200, 0x0800, 0x1000      # Carbon modifier masks
MODS = {"cmd": CMD, "command": CMD, "win": CMD, "shift": SHIFT, "alt": OPTION, "option": OPTION, "opt": OPTION,
        "ctrl": CONTROL, "control": CONTROL}
SYMBOLS = ((CONTROL, "⌃"), (OPTION, "⌥"), (SHIFT, "⇧"), (CMD, "⌘"))

# virtual key codes (they name a position on the ANSI layout)
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13,
    "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25,
    "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38,
    "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
    "enter": 36, "return": 36, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "escape": 53,
    "delete": 117, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109,
    "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113, "f16": 106, "f17": 64, "f18": 79, "f19": 80, "f20": 90,
}

_KEYBOARD_CLASS = 0x6B657962     # 'keyb'
_HOTKEY_PRESSED, _HOTKEY_RELEASED = 5, 6
_PARAM_DIRECT = 0x2D2D2D2D       # '----'
_TYPE_HOTKEY_ID = 0x686B6964     # 'hkid'
_SIGNATURE = 0x434D7363          # 'CMsc'


class EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


EventHandlerUPP = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


def _load_carbon():
    carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
    carbon.GetApplicationEventTarget.argtypes = []
    carbon.InstallEventHandler.restype = ctypes.c_int32
    carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, EventHandlerUPP, ctypes.c_ulong, ctypes.POINTER(EventTypeSpec),
                                           ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    carbon.RemoveEventHandler.restype = ctypes.c_int32
    carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
    carbon.RegisterEventHotKey.restype = ctypes.c_int32
    carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, EventHotKeyID, ctypes.c_void_p,
                                           ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    carbon.UnregisterEventHotKey.restype = ctypes.c_int32
    carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
    carbon.GetEventKind.restype = ctypes.c_uint32
    carbon.GetEventKind.argtypes = [ctypes.c_void_p]
    carbon.GetEventParameter.restype = ctypes.c_int32
    carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                         ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
    return carbon


def parse(spec: str) -> tuple[int, int, str]:
    """'ctrl+alt+c' -> (modifier mask, key code, '⌃⌥C'). A key without a modifier must be a function key."""
    spec = (spec or DEFAULT).strip().lower()
    if spec in ("copilot", "apps", "menu"):
        raise ValueError(f"a Mac keyboard has no {spec} key; use a combo such as {DEFAULT}")
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    if not parts:
        raise ValueError("empty hotkey")
    mask = 0
    for m in parts[:-1]:
        if m not in MODS:
            raise ValueError(f"unknown modifier in hotkey {spec!r}")
        mask |= MODS[m]
    key = parts[-1]
    if key not in KEYCODES:
        raise ValueError(f"unknown key in hotkey {spec!r}")
    if not mask and not (key.startswith("f") and key[1:].isdigit()):
        raise ValueError(f"hotkey {spec!r} needs ctrl, alt, shift or cmd (or be a function key)")
    pretty = "".join(sym for bit, sym in SYMBOLS if mask & bit) + (key.upper() if len(key) <= 3 else key.capitalize())
    return mask, KEYCODES[key], pretty


def parse_many(spec) -> list[tuple[int, int, str]]:
    """Several hotkeys: a list, or one string with commas: 'ctrl+alt+c, f13'."""
    parts = spec if isinstance(spec, (list, tuple)) else str(spec or DEFAULT).split(",")
    keys = [parse(p) for p in parts if str(p).strip()]
    return keys or [parse(DEFAULT)]


def key_name(spec, article: bool = True) -> str:
    """What to call the (first) hotkey in a sentence: '⌃⌥C'."""
    try:
        return parse_many(spec)[0][2]
    except ValueError:
        return "the hotkey" if article else "Hotkey"


class HotkeyListener(QObject):
    """`pressed` for a short tap of the hotkey, `held` once it has been down for HOLD_MS; `typing` while the person types fast."""

    pressed = Signal()
    held = Signal()
    typing = Signal()      # the person is typing quickly (any keys), at most once a second

    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self.keys = parse_many(spec)                 # raises ValueError on a bad setting, before anything is registered
        self.spec = ", ".join(pretty for _m, _k, pretty in self.keys)
        self._carbon = None
        self._handler = EventHandlerUPP(self._on_event)   # keep a reference or the callback dies
        self._handler_ref = ctypes.c_void_p()
        self._refs: list[ctypes.c_void_p] = []
        self._down = 0                               # id of the hotkey that is down (1-based), 0 when none
        self._held = False
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.setInterval(HOLD_MS)
        self._hold.timeout.connect(self._on_hold)
        self._key_timer = QTimer(self)
        self._key_timer.setInterval(250)
        self._key_timer.timeout.connect(self._poll_keys)
        self._keys: collections.deque = collections.deque(maxlen=64)   # recent key-down times
        self._last_count: int | None = None
        self._typing_at = 0.0
        self.registered = 0

    def start(self) -> None:
        self._key_timer.start()
        try:
            carbon = self._carbon = _load_carbon()
            target = carbon.GetApplicationEventTarget()
            kinds = (EventTypeSpec * 2)(EventTypeSpec(_KEYBOARD_CLASS, _HOTKEY_PRESSED),
                                        EventTypeSpec(_KEYBOARD_CLASS, _HOTKEY_RELEASED))
            status = carbon.InstallEventHandler(target, self._handler, 2, kinds, None, ctypes.byref(self._handler_ref))
            if status != 0:
                log.error("hotkey handler not installed (status %s)", status)
                return
            for i, (mask, code, pretty) in enumerate(self.keys, start=1):
                ref = ctypes.c_void_p()
                status = carbon.RegisterEventHotKey(code, mask, EventHotKeyID(_SIGNATURE, i), target, 0, ctypes.byref(ref))
                if status != 0:
                    log.error("hotkey %s not registered (status %s): another app may hold it", pretty, status)
                    continue
                self._refs.append(ref)
                self.registered += 1
            log.info("hotkey registered for %s (%d of %d)", self.spec, self.registered, len(self.keys))
        except (OSError, AttributeError):
            log.exception("hotkeys are not available")

    def stop(self) -> None:
        self._hold.stop()
        self._key_timer.stop()
        if self._carbon is None:
            return
        for ref in self._refs:
            self._carbon.UnregisterEventHotKey(ref)
        self._refs.clear()
        if self._handler_ref:
            self._carbon.RemoveEventHandler(self._handler_ref)
            self._handler_ref = ctypes.c_void_p()

    # -- Carbon calls this on the main thread -----------------------------------------

    def _on_event(self, _next, event, _user) -> int:
        try:
            hk = EventHotKeyID()
            self._carbon.GetEventParameter(event, _PARAM_DIRECT, _TYPE_HOTKEY_ID, None, ctypes.sizeof(hk), None, ctypes.byref(hk))
            if hk.signature != _SIGNATURE:
                return 0
            kind = self._carbon.GetEventKind(event)
            if kind == _HOTKEY_PRESSED and not self._down:
                self._down, self._held = int(hk.id), False
                self._hold.start()
            elif kind == _HOTKEY_RELEASED and self._down == int(hk.id):
                self._hold.stop()
                short, self._down, self._held = not self._held, 0, False
                if short:
                    log.info("hotkey %s pressed", self._name(hk.id))
                    self.pressed.emit()
        except Exception:   # never let an exception escape into the native caller
            log.exception("hotkey handler failed")
        return 0

    def _on_hold(self) -> None:
        if self._down and not self._held:
            self._held = True
            log.info("hotkey %s held", self._name(self._down))
            self.held.emit()

    def _name(self, i: int) -> str:
        return self.keys[i - 1][2] if 0 < i <= len(self.keys) else "?"

    # -- typing along --------------------------------------------------------------------

    def _poll_keys(self) -> None:
        """Six key-downs within two seconds count as typing; a burst too fast for fingers is a key held down."""
        n = system_mac.key_count()
        if n is None:
            self._key_timer.stop()
            return
        now = time.monotonic()
        if self._last_count is not None and n > self._last_count:
            fresh = n - self._last_count
            if fresh <= 4:
                self._keys.extend([now] * fresh)
            else:
                self._keys.clear()
        self._last_count = n
        while self._keys and now - self._keys[0] > 2.0:
            self._keys.popleft()
        if len(self._keys) >= 6 and now - self._typing_at > 1.0:
            self._typing_at = now
            self.typing.emit()
