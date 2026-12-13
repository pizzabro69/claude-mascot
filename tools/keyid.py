r"""Shows what a key sends: run it, press the key, read the lines. Stops after 20 s or Ctrl+C.

    .venv\Scripts\python.exe tools\keyid.py
"""
import ctypes
import sys
import time
from ctypes import wintypes as wt

WH_KEYBOARD_LL = 13
ULONG_PTR = ctypes.c_size_t
user32 = ctypes.WinDLL("user32", use_last_error=True)
HOOKPROC = ctypes.CFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.PeekMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.GetKeyNameTextW.argtypes = [wt.LONG, wt.LPWSTR, ctypes.c_int]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


def name_of(vk: int, scan: int, flags: int) -> str:
    buf = ctypes.create_unicode_buffer(64)
    lparam = (scan << 16) | ((flags & 1) << 24)
    user32.GetKeyNameTextW(lparam, buf, 64)
    return buf.value or f"vk{vk:#04x}"


def hook(n_code, w_param, l_param):
    if n_code == 0:
        kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        kind = "down" if w_param in (0x100, 0x104) else "up  "
        tag = " injected" if kb.flags & 0x10 else ""
        print(f"{kind} vk={kb.vkCode:#04x} scan={kb.scanCode:#04x} ext={int(bool(kb.flags & 1))} {name_of(kb.vkCode, kb.scanCode, kb.flags)}{tag}", flush=True)
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def main(seconds: float) -> None:
    proc = HOOKPROC(hook)
    h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, None, 0)
    if not h:
        sys.exit(f"hook failed: {ctypes.get_last_error()}")
    print(f"press the key now (listening {seconds:.0f} s)…", flush=True)
    msg = ctypes.create_string_buffer(48)
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            user32.PeekMessageW(msg, None, 0, 0, 1)
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass
    user32.UnhookWindowsHookEx(h)
    print("done")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 20)
