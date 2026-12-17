"""The global hotkey: tap to ask, hold to hide. One listener per platform, same signals.

Windows: a low-level keyboard hook (`hotkey_win.py`), so the Copilot key works.
macOS: Carbon's RegisterEventHotKey (`hotkey_mac.py`), no permission needed.
Elsewhere there is no hotkey; the tray menu and `--show` still open the bubble.
"""
from __future__ import annotations

import sys

if sys.platform == "win32":
    from .hotkey_win import DEFAULT, HOLD_MS, HotkeyListener, key_name  # noqa: F401
elif sys.platform == "darwin":
    from .hotkey_mac import DEFAULT, HOLD_MS, HotkeyListener, key_name  # noqa: F401
else:
    from PySide6.QtCore import QObject, Signal

    DEFAULT, HOLD_MS = "", 400

    def key_name(spec, article: bool = True) -> str:
        return "the tray menu" if article else "Tray menu"

    class HotkeyListener(QObject):
        pressed = Signal()
        held = Signal()
        typing = Signal()

        def __init__(self, spec, parent=None):
            super().__init__(parent)
            self.spec = ""

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass
