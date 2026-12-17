"""Global hotkey on Windows through a low-level keyboard hook (no PowerToys or AutoHotkey needed).

The Copilot key is really the chord Shift+Win+F23. The hook sees the F23 press
before Windows handles the chord and swallows the key, so Copilot never opens.
A Ctrl tap is injected while Win is held so Windows does not read the lone Win
press as "open the Start menu".

A short tap (released within HOLD_MS) emits `pressed`; keeping the key down
emits `held` once, the moment HOLD_MS passes, and its release emits nothing.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import collections
import threading
import time

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
MODIFIER_VKS = {0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x14}   # shift, ctrl, alt, win, caps
WM_QUIT = 0x0012
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
MARK = 0x4D415343  # dwExtraInfo tag on keys we inject ourselves
HOLD_MS = 400      # key still down after this long counts as a hold, not a press
DEFAULT = "copilot"

VK = {
    "lshift": 0xA0, "rshift": 0xA1, "lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4, "ralt": 0xA5,
    "lwin": 0x5B, "rwin": 0x5C, "ctrl": 0x11, "shift": 0x10, "alt": 0x12,
    "space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backspace": 0x08,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pause": 0x13,
    "scrolllock": 0x91, "printscreen": 0x2C, "apps": 0x5D, "menu": 0x5D,
    "copilot": 0x86,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})

ULONG_PTR = ctypes.c_size_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wt.DWORD),
        ("scanCode", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


HOOKPROC = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wt.DWORD]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
kernel32.GetModuleHandleW.restype = ctypes.c_void_p


def parse(spec: str) -> tuple[set[str], int]:
    """'copilot' -> ({'shift','win'}, F23); 'ctrl+alt+space' -> ({'ctrl','alt'}, VK_SPACE)."""
    spec = (spec or "copilot").strip().lower()
    if spec == "copilot":
        return {"shift", "win"}, VK["copilot"]
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    mods = {p for p in parts[:-1]}
    bad = mods - {"ctrl", "alt", "shift", "win"}
    if bad or not parts:
        raise ValueError(f"unknown modifier in hotkey {spec!r}")
    key = parts[-1]
    if key in VK:
        vk = VK[key]
    elif len(key) == 1:
        res = user32.VkKeyScanW(ord(key))
        if res == -1:
            raise ValueError(f"no virtual key for {key!r}")
        vk = res & 0xFF
    else:
        raise ValueError(f"unknown key in hotkey {spec!r}")
    return mods, vk


def parse_many(spec) -> list[tuple[set[str], int]]:
    """Several hotkeys: a list, or one string with commas: 'copilot, apps'."""
    parts = spec if isinstance(spec, (list, tuple)) else str(spec or "copilot").split(",")
    keys = [parse(p) for p in parts if str(p).strip()]
    return keys or [parse("copilot")]


def _key_name(vk: int) -> str:
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:      # digits and letters are their own key codes
        return chr(vk).lower()
    return next((k for k, v in VK.items() if v == vk), f"vk{vk:#04x}")


def key_name(spec, article: bool = True) -> str:
    """What to call the (first) hotkey in a sentence: 'the Copilot key', 'the menu key', 'Ctrl+Alt+Space'."""
    try:
        mods, vk = parse_many(spec)[0]
    except ValueError:
        return "the hotkey" if article else "Hotkey"
    if vk == VK["copilot"]:
        return "the Copilot key" if article else "Copilot key"
    if vk == VK["apps"] and not mods:
        return "the menu key" if article else "Menu key"
    return "+".join([m.capitalize() for m in ("ctrl", "alt", "shift", "win") if m in mods] + [_key_name(vk).capitalize()])


def _down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _mods_down(mods: set[str]) -> bool:
    checks = {
        "shift": ("lshift", "rshift"), "ctrl": ("lctrl", "rctrl"),
        "alt": ("lalt", "ralt"), "win": ("lwin", "rwin"),
    }
    for m in ("shift", "ctrl", "alt", "win"):
        held = any(_down(VK[k]) for k in checks[m])
        if (m in mods) != held:
            return False
    return True


def _tap_ctrl() -> None:
    inputs = (INPUT * 2)()
    for i, flags in enumerate((0, KEYEVENTF_KEYUP)):
        inputs[i].type = INPUT_KEYBOARD
        inputs[i].ki = KEYBDINPUT(VK["ctrl"], 0, flags, 0, MARK)
    user32.SendInput(2, inputs, ctypes.sizeof(INPUT))


class HotkeyListener(QObject):
    """`pressed` for a short tap of the hotkey, `held` once it has been down for HOLD_MS.

    Both signals are emitted from worker threads (the hook thread and a timer
    thread), so slots on main-thread QObjects run queued on the main thread.
    """

    pressed = Signal()
    held = Signal()
    typing = Signal()      # the person is typing quickly (any keys), at most once a second

    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self.keys: dict[int, set[str]] = {vk: mods for mods, vk in parse_many(spec)}   # key -> the modifiers it needs
        self.spec = ", ".join("copilot" if vk == VK["copilot"] else "+".join(sorted(mods) + [_key_name(vk)]) for vk, mods in self.keys.items())
        self._active_vk = 0                     # which of the keys is down right now
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._hook = None
        self._proc = HOOKPROC(self._callback)   # keep a reference or the hook dies
        self._lock = threading.Lock()           # guards the press state below
        self._down = False                      # hotkey key currently held
        self._held = False                      # `held` already emitted for this press
        self._timer: threading.Timer | None = None
        self._gen = 0                           # press counter; a stale timer must not fire
        self._keys: collections.deque = collections.deque(maxlen=16)   # recent key-down times
        self._last_vk = 0
        self._typing_at = 0.0

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="hotkey", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    def _callback(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code == 0:
            kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if kb.dwExtraInfo != MARK and kb.vkCode in self.keys:
                is_down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
                if is_down:
                    if self._down:                  # keyboard auto-repeat while held
                        return 1
                    if _mods_down(self.keys[kb.vkCode]):
                        self._key_down(kb.vkCode)
                        return 1
                elif self._down and kb.vkCode == self._active_vk:
                    self._key_up()
                    return 1
            elif kb.dwExtraInfo != MARK and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN) and kb.vkCode not in MODIFIER_VKS:
                self._note_key(kb.vkCode)
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _note_key(self, vk: int) -> None:
        """Six key-downs within two seconds count as typing; auto-repeat of one key does not."""
        now = time.monotonic()
        if vk == self._last_vk and self._keys and now - self._keys[-1] < 0.08:
            return
        self._last_vk = vk
        self._keys.append(now)
        if len(self._keys) >= 6 and now - self._keys[-6] < 2.0 and now - self._typing_at > 1.0:
            self._typing_at = now
            self._emit(self.typing)

    # `_down` is only written from the hook thread; the lock serialises it with the timer.

    def _key_down(self, vk: int) -> None:
        with self._lock:
            self._gen += 1
            self._down = True
            self._active_vk = vk
            self._held = False
            self._timer = threading.Timer(HOLD_MS / 1000, self._on_hold, (self._gen,))
            self._timer.daemon = True
            self._timer.start()
        if "win" in self.keys[vk]:
            _tap_ctrl()   # so Windows does not read the lone Win press as "open Start"

    def _key_up(self) -> None:
        with self._lock:
            self._down = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            short = not self._held
            self._held = False
        if short:
            log.info("hotkey %s pressed", _key_name(self._active_vk))
            self._emit(self.pressed)

    def _on_hold(self, gen: int) -> None:
        with self._lock:
            if gen != self._gen or not self._down or self._held:
                return   # released (or re-pressed) before the timer got the lock
            self._held = True
            self._timer = None
        log.info("hotkey %s held", _key_name(self._active_vk))
        self._emit(self.held)

    def _emit(self, signal) -> None:
        try:
            signal.emit()
        except Exception:   # never let an exception escape into the hook or timer thread
            log.exception("hotkey handler failed")

    def _run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc,
                                              kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            log.error("SetWindowsHookEx failed: %s", ctypes.get_last_error())
            return
        log.info("hotkey hook installed for %s", self.spec)
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(self._hook)
        self._hook = None
