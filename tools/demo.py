"""Renders assets/demo.gif offscreen: the mascot asked, working, waving for a permission, answering,
joining in with scenes, wearing a hat, dashing. No real Claude run; the engine is driven directly.

    .venv\\Scripts\\python.exe tools\\demo.py [out.gif]
"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))   # offscreen Qt has no fonts of its own
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from mascot import config  # noqa: E402
from mascot.window import MascotWindow  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "demo.gif")
ANCHOR = (700, 560)                  # bottom-right of the mascot on the offscreen screen
CANVAS = (560, 236)
ORIGIN = (ANCHOR[0] + 20 - CANVAS[0], ANCHOR[1] + 16 - CANVAS[1])
STEP_MS = 100

cfg = dict(config.DEFAULTS)
cfg.update({"position": list(ANCHOR), "scale": 5, "chatter": False, "stroll": False})
w = MascotWindow(cfg)
w.show_mascot()

frames: list[Image.Image] = []
steps: list[tuple[int, object]] = []


def at(t: int, fn) -> None:
    steps.append((t, fn))


def background() -> Image.Image:
    img = Image.new("RGB", CANVAS, (28, 30, 38))
    d = ImageDraw.Draw(img)
    for y in range(CANVAS[1]):
        c = 28 + y // 12
        d.line([(0, y), (CANVAS[0], y)], fill=(c, c + 2, c + 10))
    bar_top = ANCHOR[1] + 6 - ORIGIN[1]            # a taskbar under its feet
    d.rectangle([0, bar_top, CANVAS[0], CANVAS[1]], fill=(16, 17, 22))
    d.line([(0, bar_top), (CANVAS[0], bar_top)], fill=(48, 50, 60))
    return img


BG = background()


def capture() -> None:
    pix = w.grab()
    qimg = pix.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    ptr = qimg.constBits()
    src = Image.frombuffer("RGBA", (qimg.width(), qimg.height()), bytes(ptr), "raw", "BGRA", qimg.bytesPerLine(), 1)
    frame = BG.copy()
    frame.paste(src, (w.x() - ORIGIN[0], w.y() - ORIGIN[1]), src)
    frames.append(frame)


def type_text(text: str, start: int, every: int = 55) -> int:
    for i in range(1, len(text) + 1):
        at(start + i * every, (lambda s: lambda: w.edit.setText(s))(text[:i]))
    return start + len(text) * every


def status(text: str, kind: str):
    def f():
        w.show_status(text)
        w.set_activity(kind)
    return f


t = 1200
at(t, w.show_input); t += 500
t = type_text("Clean up my Downloads folder", t) + 700
at(t, status("Starting Claude…", "think")); t += 1200
for text, kind in (("Reading Downloads…", "read"), ("Searching for old installers…", "search"),
                   ("Moving 14 files to Archive…", "run"), ("Writing a summary…", "write")):
    at(t, status(text, kind)); t += 1400
at(t, lambda: w.show_permission("Bash", "Remove-Item ~\\Downloads\\setup-old.exe")); t += 2200
at(t, lambda: w.show_result("Moved 14 installers to Archive and freed 2.1 GB.", "41 s")); t += 2600
at(t, w.hide_bubble); at(t + 50, w.back_to_idle); t += 500
for scene in ("watching", "music", "night"):
    at(t, (lambda s: lambda: w.set_scene(s))(scene)); t += 1900
at(t, lambda: w.set_scene(None)); at(t + 50, lambda: w.set_holiday("christmas", "santa")); t += 1700
at(t, lambda: w.set_holiday(None, None)); at(t + 50, lambda: w.dash_to(w._gx - 230)); t += 2400
at(t, lambda: w.say("Stretch a bit?", 4000)); t += 2200
END = t
for tick in range(0, END, STEP_MS):
    QTimer.singleShot(tick, capture)
for when, fn in steps:
    QTimer.singleShot(when, fn)


def finish() -> None:
    if len(sys.argv) > 2:                      # a contact sheet of every 25th frame, to check the render
        picks = frames[::25]
        cols = 4
        rows = (len(picks) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * CANVAS[0], rows * CANVAS[1]))
        for i, f in enumerate(picks):
            sheet.paste(f, ((i % cols) * CANVAS[0], (i // cols) * CANVAS[1]))
        sheet.save(sys.argv[2])
    pal = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(OUT, save_all=True, append_images=pal[1:], duration=STEP_MS, loop=0, optimize=False)
    print(f"saved {OUT}: {len(frames)} frames, {os.path.getsize(OUT) // 1024} KB")
    app.quit()


QTimer.singleShot(END + 200, finish)
app.exec()
