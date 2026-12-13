"""Render frame tables to a PNG for eyeballing the art.

    python tools/sheet.py out.png                      # every state, clip and activity loop in sprites.py
    python tools/sheet.py out.png mascot.scenes_media  # the SCENES (and ARMS/PALETTE) of one module

Each row is one loop, each column one frame, drawn at 6x.
"""
import importlib
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

app = QGuiApplication([])
from mascot import sprites  # noqa: E402

S = 6
out = sys.argv[1]
rows = []
if len(sys.argv) > 2 and sys.argv[2] == "activity":
    for name, (loop, long) in sprites.ACTIVITY.items():
        rows.append((f"act {name}", loop))
        if long:
            rows.append((f"act {name} long", long))
    rows.append(("wait", sprites.WAIT))
    rows.append(("dash/sit", sprites.DASH_WINDUP + (sprites.F(body="stretch", eyes="blink", dx=1, extras=sprites.SPEED_L, ms=45),) * 2 + sprites.DASH_LAND + sprites.SIT))
elif len(sys.argv) > 2:
    mod = importlib.import_module(sys.argv[2])
    sprites.PALETTE.update(getattr(mod, "PALETTE", {}))
    sprites.ARMS.update(getattr(mod, "ARMS", {}))
    for name, st in mod.SCENES.items():
        if st.entry:
            rows.append((f"{name} entry", st.entry))
        for i, loop in enumerate(st.loops):
            rows.append((f"{name} {i}", loop))
else:
    for name, st in sprites.STATES.items():
        if st.entry:
            rows.append((f"{name} entry", st.entry))
        for i, loop in enumerate(st.loops):
            rows.append((f"{name} {i}", loop))
    for name, (loop, long) in sprites.ACTIVITY.items():
        rows.append((f"act {name}", loop))
        if long:
            rows.append((f"act {name} long", long))
    rows.append(("wait", sprites.WAIT))
    for name, clip in sprites.CLIPS.items():
        rows.append((f"clip {name}", clip))
    rows.append(("dash/sit", sprites.DASH_WINDUP + (sprites.F(body="stretch", eyes="blink", dx=1, extras=sprites.SPEED_L, ms=45),) * 2 + sprites.DASH_LAND + sprites.SIT))
cw, ch = sprites.W * S, sprites.H * S
maxn = max(len(f) for _, f in rows)
label_w = 110
img = QImage(label_w + maxn * (cw + 4), len(rows) * (ch + 4), QImage.Format_ARGB32_Premultiplied)
img.fill(QColor("#2B2B30"))
p = QPainter(img)
p.setPen(QColor("#DDDDDD"))
p.setFont(QFont("Segoe UI", 8))
for r, (name, frames) in enumerate(rows):
    y = r * (ch + 4)
    p.drawText(4, y + ch // 2, name)
    for i, f in enumerate(frames):
        p.drawPixmap(label_w + i * (cw + 4), y, sprites.render(f, f.gaze, S))
p.end()
img.save(out)
print("saved", out, img.width(), img.height(), "rows:", len(rows))
