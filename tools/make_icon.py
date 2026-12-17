"""Writes assets/mascot.ico (Windows shortcuts and exe) and assets/mascot.png (the Mac app's icon) from the sprite."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")      # no window needed, and no Dock icon on a Mac

from PySide6.QtGui import QGuiApplication  # noqa: E402

from mascot import sprites  # noqa: E402

app = QGuiApplication([])
os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
sprites.save_icon(os.path.join(ROOT, "assets", "mascot.ico"))
sprites.save_icon(os.path.join(ROOT, "assets", "mascot.png"), size=1024, margin=0.1)
print("wrote assets/mascot.ico and assets/mascot.png")
