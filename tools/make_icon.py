"""Writes assets/mascot.ico from the sprite so shortcuts get the right icon."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtGui import QGuiApplication  # noqa: E402

from mascot import sprites  # noqa: E402

app = QGuiApplication([])
os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
sprites.save_icon(os.path.join(ROOT, "assets", "mascot.ico"))
print("wrote assets/mascot.ico")
