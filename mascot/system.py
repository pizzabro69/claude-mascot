"""What the mascot needs from the operating system, behind one interface.

`system_win.py` and `system_mac.py` implement the same names; everything else
imports this module and never asks which one it got:

    NAME, NATIVE_PIXELS, MEDIA_TITLES, BAR, LOGIN_ITEM
    visible_windows(own_pid), foreground(own_pid), idle_seconds(), key_count(), battery()
    activate_window(widget), release_focus(), focus_claude_app()
    prepare_app(), app_ready(), window_flags(), prepare_window(widget), window_shown(widget)
    gui_python(), find_claude(), extra_path(), login_item(), set_login_item(on)

On anything else the mascot still draws and runs tasks; it just sees nothing
of the desktop around it.
"""
from __future__ import annotations

import sys

if sys.platform == "win32":
    from .system_win import (BAR, LOGIN_ITEM, MEDIA_TITLES, NAME, NATIVE_PIXELS, activate_window, app_ready, battery,  # noqa: F401
                             extra_path, find_claude, focus_claude_app, foreground, gui_python, idle_seconds, key_count,
                             login_item, prepare_app, prepare_window, release_focus, set_login_item, visible_windows,
                             window_flags, window_shown)
elif sys.platform == "darwin":
    from .system_mac import (BAR, LOGIN_ITEM, MEDIA_TITLES, NAME, NATIVE_PIXELS, activate_window, app_ready, battery,  # noqa: F401
                             extra_path, find_claude, focus_claude_app, foreground, gui_python, idle_seconds, key_count,
                             login_item, prepare_app, prepare_window, release_focus, set_login_item, visible_windows,
                             window_flags, window_shown)
else:
    import shutil

    NAME, NATIVE_PIXELS, MEDIA_TITLES, BAR, LOGIN_ITEM = "other", False, False, "panel", False

    def visible_windows(own_pid: int) -> list:
        return []

    def foreground(own_pid: int):
        return None

    def idle_seconds() -> float:
        return 0.0

    def key_count():
        return None

    def battery() -> dict:
        return {"percent": None, "plugged": True, "low": False}

    def activate_window(widget) -> None:
        pass

    def release_focus() -> None:
        pass

    def focus_claude_app() -> bool:
        return False

    def prepare_app() -> None:
        pass

    def app_ready() -> None:
        pass

    def window_flags():
        from PySide6.QtCore import Qt
        return Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool

    def prepare_window(widget) -> None:
        pass

    def window_shown(widget) -> None:
        pass

    def gui_python() -> str:
        return sys.executable

    def find_claude():
        return shutil.which("claude")

    def extra_path() -> list:
        return []

    def login_item() -> bool:
        return False

    def set_login_item(on: bool) -> None:
        raise NotImplementedError
