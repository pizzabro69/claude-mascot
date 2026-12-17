"""The mascot itself: a frameless, always-on-top sprite with one speech bubble.

Bubble modes: input, status, permission, result, error and say (a small remark).
The window is masked to the sprite's painted cells plus the bubble, so the
transparent rest of it never swallows clicks meant for the desktop.

The sprite is a little animation engine. Each state (idle, sleep, working,
waiting, done, error) has an entry clip and looping frame lists; one-shot clips
interrupt them for reactions (hover, press, drag, landing, waking, vanishing,
appearing, strolling); and the eyes follow the mouse cursor, or glance at a
window the person switched to, whenever the current frame allows it.
"""
from __future__ import annotations

import json
import logging
import os
import random
import re
import sys
import time
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFontDatabase, QGuiApplication, QPainterPath, QPalette, QRegion
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLayout,
                               QLineEdit, QMenu, QPushButton, QTextBrowser, QVBoxLayout,
                               QWidget, QToolTip)

from . import config, holidays, minis, scenes, sprites, system
from .hotkey import DEFAULT as DEFAULT_HOTKEY, key_name

log = logging.getLogger(__name__)

BUBBLE_W = 440
RESULT_W = 540
SAY_W = 300
RADIUS = 16
HISTORY_MAX = 30
CLIP_FRESH_S = 600          # how long copied text stays on offer in the input bubble
HISTORY_PATH = os.path.join(os.path.dirname(config.LOG_DIR), "history.json")

STYLE = """
QFrame#bubble { background: rgba(30, 30, 32, 238); border-radius: 16px; }
QLabel { color: #ECECEC; font-family: 'Segoe UI'; font-size: 10.5pt; background: transparent; }
QLabel#hint { color: #8A8A8E; font-size: 8.5pt; }
QLabel#detail { color: #C9C9CE; font-family: 'Cascadia Mono', 'Consolas'; font-size: 9pt; }
QLabel#error { color: #FFA394; }
QLabel#say { color: #F2F2F2; font-size: 10pt; }
QLabel#others { color: #B0B0B4; font-size: 9pt; }
QLineEdit { background: transparent; border: none; color: #F2F2F2; font-family: 'Segoe UI';
            font-size: 11.5pt; selection-background-color: #D97757; }
QPushButton { background: rgba(255, 255, 255, 18); border: none; border-radius: 8px; color: #ECECEC;
              padding: 5px 12px; font-family: 'Segoe UI'; font-size: 9.5pt; }
QPushButton:hover { background: rgba(255, 255, 255, 36); }
QPushButton#primary { background: #D97757; color: #1A1A1A; }
QPushButton#primary:hover { background: #E68A6A; }
QPushButton#icon { padding: 0; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
                   border-radius: 14px; font-size: 14pt; color: #B0B0B4; }
QPushButton#chip { padding: 3px 10px; font-size: 8.5pt; color: #F0D9CF; background: rgba(217, 119, 87, 48); }
QPushButton#chip:hover { background: rgba(217, 119, 87, 90); }
QTextBrowser { background: transparent; border: none; color: #ECECEC; font-family: 'Segoe UI';
               font-size: 10.5pt; }
QCheckBox { color: #B0B0B4; font-family: 'Segoe UI'; font-size: 9pt; background: transparent; }
QCheckBox::indicator { width: 14px; height: 14px; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 60); border-radius: 3px; min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #262628; color: #ECECEC; border: 1px solid #3A3A3E; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background: #3A3A3E; }
QMenu::item:disabled { color: #6E6E72; }
"""


def _css(css: str) -> str:
    """The stylesheet for this platform. It is written for Windows: Segoe UI, sizes in points at 96 dpi.

    Elsewhere the system's own fonts take over, and on a Mac, where Qt draws a
    point as one pixel, the sizes grow by 96/72 so the text is as big as designed.
    """
    if sys.platform == "win32":
        return css
    ui = QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()
    mono = QFontDatabase.systemFont(QFontDatabase.FixedFont).family()
    css = css.replace("'Segoe UI'", f"'{ui}'").replace("'Cascadia Mono', 'Consolas'", f"'{mono}', 'Menlo'")
    if sys.platform == "darwin":
        css = re.sub(r"(\d+(?:\.\d+)?)pt", lambda m: f"{float(m.group(1)) * 96 / 72:g}pt", css)
    return css


def _load_history() -> list[str]:
    try:
        with open(HISTORY_PATH, encoding="utf-8") as f:
            items = json.load(f)
        return [str(x) for x in items][-HISTORY_MAX:]
    except (OSError, ValueError):
        return []


def _save_history(items: list[str]) -> None:
    try:
        with open(HISTORY_PATH, "w", encoding="utf-8") as f:
            json.dump(items[-HISTORY_MAX:], f, ensure_ascii=False, indent=0)
    except OSError as exc:
        log.debug("history not saved: %s", exc)


class SpriteLabel(QLabel):
    clicked = Signal()
    context = Signal(QPoint)
    pressed = Signal()
    released = Signal()
    drag_started = Signal()
    drag_finished = Signal()
    hovered = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press: QPoint | None = None
        self._moved = False
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint() - self.window().pos()
            self._moved = False
            self.setCursor(Qt.ClosedHandCursor)
            self.pressed.emit()

    def mouseMoveEvent(self, e):
        if self._press is None or not (e.buttons() & Qt.LeftButton):
            return
        target = e.globalPosition().toPoint() - self._press
        if not self._moved and (target - self.window().pos()).manhattanLength() < 4:
            return
        if not self._moved:
            self._moved = True
            self.drag_started.emit()
        self.window().move(target)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self.setCursor(Qt.OpenHandCursor)
        moved, self._press = self._moved, None
        self.released.emit()
        (self.drag_finished if moved else self.clicked).emit()

    def contextMenuEvent(self, e):
        self.context.emit(e.globalPos())

    def enterEvent(self, e):
        self.hovered.emit(True)

    def leaveEvent(self, e):
        self.hovered.emit(False)


class CloneStrip(QLabel):
    """The mini clones in a row next to the mascot: one per other session that is working."""
    changed = Signal()              # how many clones stand there changed
    clicked = Signal(str)           # a clone was clicked: its session id

    def __init__(self, scale: int, parent=None):
        super().__init__(parent)
        self.scale = scale
        self._items: list[dict] = []
        self._shown: tuple = ()
        self._blink_at = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._tick)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(0, sprites.H * scale)
        self.hide()

    def set_items(self, items: list[tuple[str, str, bool, str]]) -> None:
        """(session id, activity, waiting, tooltip) per clone; new ones pop in, missing ones puff away."""
        now = time.monotonic()
        by_id = {it["id"]: it for it in self._items}
        keep = set()
        for sid, kind, waiting, tip in items:
            keep.add(sid)
            it = by_id.get(sid)
            if it is None:
                self._items.append({"id": sid, "kind": kind, "waiting": waiting, "tip": tip, "born": now, "dying": None})
            else:
                it.update(kind=kind, waiting=waiting, tip=tip)
                if it["dying"] is not None:           # it came back before the puff was done
                    it["dying"], it["born"] = None, now
        for it in self._items:
            if it["id"] not in keep and it["dying"] is None:
                it["dying"] = now
        if self._items and not self._timer.isActive():
            self._timer.start()
        self._tick()

    def count(self) -> int:
        return sum(1 for it in self._items if it["dying"] is None)

    def _tick(self) -> None:
        now = time.monotonic()
        ms = now * 1000
        if now >= self._blink_at:                     # all the clones blink together now and then
            self._blink_at = now + random.uniform(2.5, 5.0)
        blinking = self._blink_at - now > 2.35 and self._blink_at - now < 2.5
        alt = int(ms / 450) % 2 == 1
        frames: list[minis.Mini] = []
        live: list[dict] = []
        before = self.count()
        for it in self._items:
            if it["dying"] is not None:
                f = minis.pop_out(ms - it["dying"] * 1000)
                if f is None:
                    continue                          # gone
            else:
                f = minis.pop_in(ms - it["born"] * 1000) or minis.Mini(
                    "waiting" if it["waiting"] else it["kind"], alt=alt, blink=blinking)
            frames.append(f)
            live.append(it)
        self._items = live
        shown = tuple(frames)
        if shown != self._shown:
            self._shown = shown
            if shown:
                dpr = self.devicePixelRatioF()
                pix = minis.render(shown, max(1, round(self.scale * dpr)))
                pix.setDevicePixelRatio(dpr)
                self.setPixmap(pix)
                self.setFixedWidth(minis.MW * len(shown) * self.scale)
                self.show()
            else:
                self.clear()
                self.setFixedWidth(0)
                self.hide()
                self._timer.stop()
        if self.count() != before or (not shown and before) or len(shown) != len(self._shown):
            self.changed.emit()

    def rects(self) -> list[QRect]:
        """Where each clone is drawn, in this label's coordinates (for the window's mask)."""
        cs = self.scale
        return [QRect(i * minis.MW * cs, (minis.TOP - 5) * cs, minis.MW * cs, (sprites.SHADOW_ROW + 1 - minis.TOP + 5) * cs)
                for i in range(len(self._shown))]

    def _slot(self, x: int) -> dict | None:
        i = x // (minis.MW * self.scale)
        live = [it for it in self._items]
        return live[i] if 0 <= i < len(live) else None

    def mouseReleaseEvent(self, e):
        it = self._slot(int(e.position().x()))
        if e.button() == Qt.LeftButton and it is not None and it["dying"] is None:
            self.clicked.emit(it["id"])

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            it = self._slot(int(e.pos().x()))
            if it is not None:
                QToolTip.showText(e.globalPos(), it["tip"], self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)


class MascotWindow(QWidget):
    clone_clicked = Signal(str)              # a mini clone was clicked: that session's id
    submitted = Signal(str, list, str)       # prompt, attached files, copied text to include ("" if none)
    permission_answered = Signal(bool, bool)  # allow, allow everything for this task
    followup_requested = Signal()
    open_in_app_requested = Signal()
    cancel_requested = Signal()
    open_logs_requested = Signal()
    edit_config_requested = Signal()
    quit_requested = Signal()
    position_changed = Signal(list)          # [right, bottom] of the sprite on screen
    visibility_changed = Signal(bool)        # the mascot appeared or vanished
    services_requested = Signal()            # 'How are my services?' in the menu

    def __init__(self, cfg: dict):
        super().__init__(None, system.window_flags())
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        system.prepare_window(self)
        self.setAcceptDrops(True)
        self.setStyleSheet(_css(STYLE))
        self.cfg = cfg
        self.key = key_name(cfg.get("hotkey") or DEFAULT_HOTKEY)      # what to call the hotkey: "the Copilot key", "⌃⌥C"
        self.scale = int(cfg.get("scale") or 5)
        self.mode: str | None = None
        self.state = ""            # set_state("idle") below must see a change to paint
        self.last_result: str | None = None
        self.has_session = False
        self.result_source = "own"
        self._files: list[str] = []
        self._history = _load_history()
        self._hist_i: int | None = None
        self._draft = ""
        self._clip_text = ""
        self._clip_time = 0.0
        self._clip_attached = False
        self._task_started = time.monotonic()
        self._steps = 0
        self._status_owner = "own"   # whose task the status counts: the own run, or an app session's id
        self._status_at = 0.0   # when the status text last changed

        # animation engine
        self._current: sprites.Frame | None = None
        self._painted: sprites.Frame | None = None    # the frame as drawn: with the hat, the typing arms, the smile
        self._queue: list[sprites.Frame] = []
        self._loop: list[sprites.Frame] = []
        self._loop_i = 0
        self._then = None
        self._hold: sprites.Frame | None = None
        self._gaze = (0, 0)
        self._look: tuple | None = None
        self._look_until = 0.0
        self._glance_until = 0.0          # the mascot glances at its clones now and then
        self._others = ""
        self._hover = False
        self._woke = False
        self._clicks: list[float] = []
        self._vanishing = False
        self._appearing = False
        self._user_hidden = False
        self._auto_hidden = False
        self._hat: str | None = None
        self._holiday: str | None = None
        self._state_since = time.monotonic()
        self._activity = ""               # what Claude is doing (read, write, run…), for the working loop
        self._activity_since = 0.0
        self._scene: str | None = None     # a themed idle (popcorn, headphones…) picked by the buddy
        self._gx: int | None = None        # where the sprite's left edge stands on screen: it moves around
        # Screens are kept by name, never as QScreen objects: Qt deletes those when a monitor is unplugged
        # (a stale one crashed the painter on 2026-12-13 after the monitors changed).
        self._on_screen: str | None = None       # the screen it dodged to; None = the home (primary) screen
        self._target_screen: str | None = None
        self._watch_screen: str | None = None    # the monitor with the fullscreen video, if any: where 'the screen' is
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda _s: QTimer.singleShot(0, self._screens_changed))
        app.screenRemoved.connect(lambda _s: QTimer.singleShot(0, self._screens_changed))
        app.primaryScreenChanged.connect(lambda _s: QTimer.singleShot(0, self._screens_changed))
        self._align_left = False
        self._typing_until = 0.0
        self._say_action = None

        self._anim = QTimer(self)
        self._anim.setSingleShot(True)
        self._anim.timeout.connect(self._advance)
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.back_to_idle)
        self._gaze_timer = QTimer(self)
        self._gaze_timer.setInterval(100)
        self._gaze_timer.timeout.connect(self._update_gaze)
        self._love_timer = QTimer(self)
        self._love_timer.setSingleShot(True)
        self._love_timer.timeout.connect(self._love)
        self._say_timer = QTimer(self)
        self._say_timer.setSingleShot(True)
        self._say_timer.timeout.connect(self._say_done)
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._update_status_meta)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.setSizeConstraint(QLayout.SetFixedSize)

        self.bubble = QFrame(objectName="bubble")
        bl = QVBoxLayout(self.bubble)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.setSpacing(8)

        # input
        self.input_row = QWidget()
        hl = QHBoxLayout(self.input_row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        self.attach_btn = QPushButton("+", objectName="icon")
        self.attach_btn.setToolTip("Attach files (or drop them on the mascot)")
        self.attach_btn.clicked.connect(self._pick_files)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Ask Claude Code…")
        pal = self.edit.palette()
        pal.setColor(QPalette.PlaceholderText, QColor("#8A8A8E"))
        self.edit.setPalette(pal)
        self.edit.returnPressed.connect(self._submit)
        hl.addWidget(self.attach_btn)
        hl.addWidget(self.edit, 1)
        self.files_label = QLabel(objectName="hint")
        self.input_foot = QWidget()
        fl = QHBoxLayout(self.input_foot)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(8)
        self.hint = QLabel("Enter to send  ·  Esc to hide  ·  ↑ history", objectName="hint")
        self.clip_btn = QPushButton("Use copied text", objectName="chip")
        self.clip_btn.setToolTip("Include the text you copied last, as context for the task")
        self.clip_btn.clicked.connect(self._attach_clip)
        self.clip_btn.hide()
        fl.addWidget(self.hint)
        fl.addStretch(1)
        fl.addWidget(self.clip_btn)

        # status
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_others = QLabel(objectName="others")      # one line per other session working meanwhile
        self.status_meta = QLabel(objectName="hint")

        # permission
        self.perm_box = QWidget()
        pl = QVBoxLayout(self.perm_box)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(8)
        self.perm_title = QLabel()
        self.perm_detail = QLabel(objectName="detail")
        self.perm_detail.setWordWrap(True)
        self.perm_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.allow_btn = QPushButton("Allow", objectName="primary")
        self.deny_btn = QPushButton("Deny")
        self.allow_all = QCheckBox("Allow everything for this task")
        self.allow_btn.clicked.connect(lambda: self._answer(True))
        self.deny_btn.clicked.connect(lambda: self._answer(False))
        row.addWidget(self.allow_btn)
        row.addWidget(self.deny_btn)
        row.addStretch(1)
        row.addWidget(self.allow_all)
        pl.addWidget(self.perm_title)
        pl.addWidget(self.perm_detail)
        pl.addLayout(row)

        # result
        self.result_view = QTextBrowser()
        self.result_view.setOpenExternalLinks(True)
        self.result_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.result_row = QWidget()
        rl = QHBoxLayout(self.result_row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.result_meta = QLabel(objectName="hint")
        self.followup_btn = QPushButton("Follow up", objectName="primary")
        self.copy_btn = QPushButton("Copy")
        self.app_btn = QPushButton("Open in app")
        self.followup_btn.clicked.connect(self.followup_requested.emit)
        self.copy_btn.clicked.connect(self._copy_result)
        self.app_btn.clicked.connect(self.open_in_app_requested.emit)
        rl.addWidget(self.result_meta)
        rl.addStretch(1)
        rl.addWidget(self.followup_btn)
        rl.addWidget(self.copy_btn)
        rl.addWidget(self.app_btn)

        # error and remarks
        self.error_label = QLabel(objectName="error")
        self.error_label.setWordWrap(True)
        self.error_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.say_label = QLabel(objectName="say")
        self.say_label.setWordWrap(True)
        self.say_row = QWidget()
        sl = QHBoxLayout(self.say_row)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addStretch(1)
        self.say_btn = QPushButton(objectName="primary")
        self.say_btn.clicked.connect(self._say_clicked)
        sl.addWidget(self.say_btn)

        for w in (self.input_row, self.files_label, self.input_foot, self.status_label, self.status_others, self.status_meta,
                  self.perm_box, self.result_view, self.result_row, self.error_label, self.say_label, self.say_row):
            bl.addWidget(w)
        root.addWidget(self.bubble, 0, Qt.AlignRight)

        self.sprite = SpriteLabel()
        self.sprite.setFixedSize(sprites.W * self.scale, sprites.H * self.scale)
        self.sprite.setAlignment(Qt.AlignCenter)
        self.sprite.clicked.connect(self._sprite_clicked)
        self.sprite.context.connect(self._context_menu)
        self.sprite.pressed.connect(self._on_press)
        self.sprite.released.connect(self._on_release)
        self.sprite.drag_started.connect(self._on_drag_started)
        self.sprite.drag_finished.connect(self._drag_finished)
        self.sprite.hovered.connect(self._on_hover)
        self.badge = QLabel("", self.sprite)
        self.badge.setFixedSize(18, 18)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setStyleSheet(_css("background: #FFD166; color: #1A1A1A; border-radius: 9px;"
                                      "font: bold 9pt 'Segoe UI';"))
        self._place_badge()
        self.badge.hide()
        self.clones = CloneStrip(self.scale)
        self.clones.changed.connect(self._clones_changed)
        self.clones.clicked.connect(self.clone_clicked)
        self.row = QWidget()
        rl = QHBoxLayout(self.row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(self.scale)                       # a cell of air between the mascot's props and the clones
        rl.addWidget(self.clones, 0, Qt.AlignBottom)
        rl.addWidget(self.sprite, 0, Qt.AlignBottom)
        root.addWidget(self.row, 0, Qt.AlignRight)
        self._glance_timer = QTimer(self)
        self._glance_timer.setInterval(7000)
        self._glance_timer.timeout.connect(self._glance_at_clones)

        self._set_mode(None)
        self.set_state("idle")

    # -- placement ----------------------------------------------------------

    @staticmethod
    def _screen_named(name: str | None):
        return next((s for s in QGuiApplication.screens() if s.name() == name), None) if name else None

    def _screen(self):
        return self._screen_named(self._on_screen) or QGuiApplication.primaryScreen()

    def _screens_changed(self) -> None:
        """A monitor came or went: forget screens that are gone and settle on the ones that are here."""
        names = [s.name() for s in QGuiApplication.screens()]
        log.info("screens changed: %s (primary %s)", names, QGuiApplication.primaryScreen().name())
        if self._on_screen not in names:
            self._on_screen = None
        if self._watch_screen not in names:
            self._watch_screen = None
        self._target_screen = None
        self._gx = None
        self._refresh_geometry()

    def screen_name(self) -> str:
        return self._screen().name()

    def on_home_screen(self) -> bool:
        return self._on_screen is None

    @staticmethod
    def screen_of(rect: QRect):
        """The QScreen that shows a monitor rect as the system reports it (physical pixels on Windows, points on a Mac)."""
        best, best_d = None, None
        for scr in QGuiApplication.screens():
            g, dpr = scr.geometry(), scr.devicePixelRatio()
            for ox, oy in ((g.x(), g.y()), (round(g.x() * dpr), round(g.y() * dpr))):
                if QRect(ox, oy, round(g.width() * dpr), round(g.height() * dpr)) == rect:
                    return scr
            d = (g.center() - rect.center()).manhattanLength()
            if best_d is None or d < best_d:
                best, best_d = scr, d
        return best or QGuiApplication.primaryScreen()

    def _anchor(self) -> QPoint:
        """Bottom-right corner of the sprite's home: the saved spot, kept clear of the taskbar and screen edges."""
        scr = self._screen()
        area = scr.availableGeometry()
        # An auto-hiding taskbar reserves no space, so keep clear of where it pops up. (A Mac's menu bar always
        # takes its strip at the top, so the height says nothing there: stand on the Dock, or on the bottom edge.)
        bottom_gap = 6 if area.height() < scr.geometry().height() or system.NAME == "mac" else 64
        pos = self.cfg.get("position")
        if self._on_screen is None and isinstance(pos, list) and len(pos) == 2:
            x = max(area.left() + self._sprite_w(), min(int(pos[0]), area.right() + 1))
            y = max(area.top() + sprites.H * self.scale, min(int(pos[1]), area.bottom() + 1 - bottom_gap))
            return QPoint(x, y)
        return QPoint(area.right() - 24, area.bottom() + 1 - bottom_gap)

    def _sprite_w(self) -> int:
        return sprites.W * self.scale      # the label's own width is wrong until it is laid out

    def home_x(self) -> int:
        return self._anchor().x() - self._sprite_w()

    def _place(self) -> None:
        """Put the window where the sprite currently stands (it walks around), keeping the bubble on screen."""
        a = self._anchor()
        area = self._screen().availableGeometry()
        sw = self._sprite_w()
        if self._gx is None:
            self._gx = a.x() - sw
        self._gx = max(area.left(), min(self._gx, area.right() + 1 - sw))
        align_left = self._gx + sw - self.width() < area.left()
        if align_left != self._align_left:
            self._align_left = align_left
            al = Qt.AlignLeft if align_left else Qt.AlignRight
            lay = self.layout()
            lay.setAlignment(self.bubble, al)
            lay.setAlignment(self.row, al)
            rl = self.row.layout()
            rl.removeWidget(self.clones)
            rl.insertWidget(1 if align_left else 0, self.clones, 0, Qt.AlignBottom)   # clones on the inner side
            lay.activate()
        self.move(self._gx - self._sprite_pos().x(), a.y() - self.height())

    def _sprite_pos(self) -> QPoint:
        return self.sprite.mapTo(self, QPoint(0, 0))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()
        self._update_mask()
        QTimer.singleShot(0, self._refresh_geometry)

    def _cell_metrics(self) -> tuple[float, float, float]:
        """Logical pixels per cell and the pixmap's offset inside the sprite label."""
        dpr = self.devicePixelRatioF()
        cs = max(1, round(self.scale * dpr)) / dpr
        return cs, (self.sprite.width() - sprites.W * cs) / 2, (self.sprite.height() - sprites.H * cs) / 2

    def _sprite_region(self) -> QRegion:
        frame = self._painted or self._hold or self._current or sprites.Frame()   # what is on screen, hat and all
        cs, ox, oy = self._cell_metrics()
        region = QRegion()
        for r, c, nr, nc in sprites.hit_rects(frame):
            region |= QRegion(QRectF(ox + c * cs, oy + r * cs, nc * cs, nr * cs).toAlignedRect().adjusted(-1, -1, 1, 1))
        return region.translated(self._sprite_pos())

    def _update_mask(self) -> None:
        region = self._sprite_region()
        if self.clones.isVisible():
            at = self.clones.mapTo(self, QPoint(0, 0))
            for r in self.clones.rects():
                region |= QRegion(r.translated(at))
        if self.bubble.isVisible():
            path = QPainterPath()
            path.addRoundedRect(self.bubble.geometry(), RADIUS, RADIUS)
            region |= QRegion(path.toFillPolygon().toPolygon())
        self.setMask(region)

    def _place_badge(self) -> None:
        cs, ox, oy = self._cell_metrics()
        r, c, nr, nc = sprites.BODY_RECT
        self.badge.move(round(ox + (c + nc) * cs) - 10, round(oy + r * cs) - 8)

    def _face_center(self) -> QPoint:
        cs, ox, oy = self._cell_metrics()
        r, c, nr, nc = sprites.BODY_RECT
        return self.sprite.mapToGlobal(QPoint(round(ox + (c + nc / 2) * cs), round(oy + (r + 5) * cs)))

    # -- bubble modes -------------------------------------------------------

    def _set_mode(self, mode: str | None) -> None:
        show = {
            "input": (self.input_row, self.input_foot),
            "status": (self.status_label, self.status_others, self.status_meta),
            "permission": (self.perm_box,),
            "result": (self.result_view, self.result_row),
            "error": (self.error_label,),
            "say": (self.say_label, self.say_row),
        }
        visible = set(show.get(mode, ()))
        for widgets in show.values():
            for w in widgets:
                w.setVisible(w in visible)
        self.say_row.setVisible(mode == "say" and self._say_action is not None)
        self.status_others.setVisible(mode == "status" and bool(self._others))
        if self.mode in ("input", "permission") and mode not in ("input", "permission"):
            system.release_focus()               # the keyboard goes back to the app that had it
        self.mode = mode
        self._update_files_label()
        self.bubble.setFixedWidth(RESULT_W if mode == "result" else SAY_W if mode == "say" else BUBBLE_W)
        self.bubble.setVisible(mode is not None)
        if mode != "say":
            self._say_timer.stop()
        if mode == "status":
            self._status_timer.start()
        else:
            self._status_timer.stop()
        if mode is not None:
            self._queue = [f for f in self._queue if not f.step]     # a bubble cuts a stroll short
        self._refresh_geometry()
        QTimer.singleShot(0, self._refresh_geometry)

    def _refresh_geometry(self) -> None:
        """Lay out synchronously, then re-anchor and re-mask with settled child geometries."""
        self.layout().activate()
        self._place()
        self._update_mask()

    def _ensure_shown(self) -> None:
        if not self.isVisible() or self._vanishing:
            self.show_mascot()

    def show_input(self, hint: str | None = None) -> None:
        self._ensure_shown()
        if self.state == "sleep":
            self._wake()
        self.hint.setText(hint or "Enter to send  ·  Esc to hide  ·  ↑ history")
        self._hist_i = None
        self._draft = ""
        self._update_clip_chip()
        self._set_mode("input")
        self.raise_()
        system.activate_window(self)
        self.activateWindow()
        self.edit.setFocus(Qt.OtherFocusReason)
        self.edit.selectAll()

    def show_status(self, text: str, owner: str = "own") -> None:
        self._ensure_shown()
        if self.state not in ("working", "waiting") or owner != self._status_owner:
            self._task_started = time.monotonic()
            self._steps = 0
            self._activity = ""      # the generic typing loop until Claude's first tool call
        self._status_owner = owner
        self._steps += 1
        self.status_label.setText(text)
        self._status_at = time.monotonic()
        self._update_status_meta()
        if self.mode != "permission":
            self._set_mode("status")
        self.set_state("working")

    def set_others(self, lines: list[str]) -> None:
        """What the other sessions are doing, one line each under the status (empty: none)."""
        fm = self.status_others.fontMetrics()
        width = BUBBLE_W - 40
        text = "\n".join(fm.elidedText(line, Qt.TextElideMode.ElideRight, width) for line in lines)
        if text == self._others:
            return
        self._others = text
        self.status_others.setText(text)
        self.status_others.setVisible(self.mode == "status" and bool(text))
        self._refresh_geometry()
        QTimer.singleShot(0, self._refresh_geometry)

    def set_clones(self, items: list[tuple[str, str, bool, str]]) -> None:
        """A mini clone per other session that is working: (session id, activity, waiting, tooltip)."""
        self.clones.set_items(items)

    def _clones_changed(self) -> None:
        if self.clones.count():
            if not self._glance_timer.isActive():
                self._glance_timer.start()
                QTimer.singleShot(600, self._glance_at_clones)
            if self.state in ("idle", "working") and self._hold is None and not self._vanishing and not self._queue:
                self.play("perk")                              # someone new arrived
        else:
            self._glance_timer.stop()
        self._refresh_geometry()
        QTimer.singleShot(0, self._refresh_geometry)

    def _glance_at_clones(self) -> None:
        if not self.clones.count() or self.state not in ("idle", "working") or self._hold is not None:
            return
        self._glance_until = time.monotonic() + 0.9
        f = self._current
        if f is not None:
            self._paint(f)
        QTimer.singleShot(950, lambda: self._current is not None and self._paint(self._current))

    def _update_status_meta(self) -> None:
        now = time.monotonic()
        elapsed = int(now - self._task_started)
        meta = f"{elapsed} s  ·  {self._steps} step{'s' if self._steps != 1 else ''}"
        quiet = now - self._status_at
        if quiet >= 90:   # a long command or a wait: say so, or it looks frozen
            meta += f"  ·  no news for {max(1, round(quiet / 60))} min"
            if quiet >= 5 * 60:
                meta += "  ·  right-click me to stop"
        self.status_meta.setText(meta)

    def show_permission(self, tool: str, detail: str) -> None:
        self._ensure_shown()
        self.perm_title.setText(f"Allow <b>{tool}</b>?")
        self.perm_detail.setText(detail[:600] or "(no details)")
        self.allow_all.setChecked(False)
        self._set_mode("permission")
        self.set_state("waiting")
        self.raise_()
        system.activate_window(self)
        self.activateWindow()
        self.allow_btn.setFocus()

    def show_result(self, text: str, meta: str = "", source: str = "own") -> None:
        """An answer: the mascot's own task, or one Claude did in the app (source "app")."""
        self._ensure_shown()
        self.last_result = text
        self.result_source = source
        self.followup_btn.setVisible(source == "own")
        self.app_btn.setText("Open in app" if source == "own" else "Show in app")
        self.result_view.setMarkdown(text or "(no answer)")
        doc = self.result_view.document()
        doc.setTextWidth(RESULT_W - 36)
        height = int(doc.size().height()) + 10
        self.result_view.setFixedHeight(max(28, min(height, 320)))
        self.result_meta.setText(meta)
        self._set_mode("result")
        self.set_state("done")
        self._idle_timer.start(int(self.cfg.get("done_timeout_s") or 60) * 1000)

    def show_error(self, text: str) -> None:
        self._ensure_shown()
        self.error_label.setText(text)
        self._set_mode("error")
        self.set_state("error")
        self._idle_timer.start(25_000)

    def say(self, text: str, ms: int = 7000, action: str | None = None, on_action=None) -> bool:
        """A small remark bubble, with an optional button; only when nothing more important is showing."""
        if self.mode not in (None, "say") or not self.isVisible() or self._vanishing:
            return False
        self.say_label.setText(text)
        self._say_action = on_action if action else None
        self.say_btn.setText(action or "")
        self._set_mode("say")
        self._say_timer.start(ms)
        return True

    def _say_clicked(self) -> None:
        cb, self._say_action = self._say_action, None
        self.hide_bubble()
        if cb is not None:
            cb()

    def ask_about_clip(self, prompt: str) -> None:
        """Open the input with the copied text attached and a prompt filled in; Enter sends it."""
        self.show_input()
        self._clip_attached = True
        self.clip_btn.hide()
        self._update_files_label()
        self.edit.setText(prompt)
        self.edit.selectAll()
        self._refresh_geometry()

    def ask_with(self, prompt: str) -> None:
        """Open the input with a prompt filled in (nothing attached); Enter sends it."""
        self.show_input()
        self.edit.setText(prompt)
        self.edit.selectAll()
        self._refresh_geometry()

    def _say_done(self) -> None:
        if self.mode == "say":
            self.hide_bubble()

    def hide_bubble(self) -> None:
        self._set_mode(None)
        self.clearFocus()
        if self.state in ("done", "error"):
            self._badge("✓" if self.state == "done" else "!")

    def back_to_idle(self) -> None:
        self._set_mode(None)
        self.set_state("idle")

    def toggle_input(self) -> None:
        if self.mode == "input":
            self.hide_bubble()
        else:
            self.show_input()

    # -- actions ------------------------------------------------------------

    def _submit(self) -> None:
        text = self.edit.text().strip()
        files = list(self._files)
        clip = self._clip_text if self._clip_attached else ""
        if not text and not files and not clip:
            return
        if text and (not self._history or self._history[-1] != text):
            self._history.append(text)
            del self._history[:-HISTORY_MAX]
            _save_history(self._history)
        self.edit.clear()
        self._files.clear()
        self._clip_attached = False
        self._clip_text = ""
        self.submitted.emit(text, files, clip)

    def _answer(self, allow: bool) -> None:
        allow_all = self.allow_all.isChecked()
        self.status_label.setText("Working…")
        self._steps += 1
        self._set_mode("status")
        self.set_state("working")
        self.permission_answered.emit(allow, allow_all)

    def _copy_result(self) -> None:
        QGuiApplication.clipboard().setText(self.last_result or "")
        self.result_meta.setText("Copied")

    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Attach files")
        if paths:
            self.add_files(paths)

    def add_files(self, paths: list[str]) -> None:
        for p in paths:
            if p and p not in self._files:
                self._files.append(p)
        if self.mode != "input":
            self.show_input()
        else:
            self._update_files_label()
            self._refresh_geometry()

    def _update_files_label(self) -> None:
        parts = []
        if self._files:
            n = len(self._files)
            parts.append(f"{n} file{'s' if n != 1 else ''}: " + ", ".join(os.path.basename(p) for p in self._files)[:100])
        if self._clip_attached:
            parts.append(f"copied text attached ({len(self._clip_text)} chars)")
        self.files_label.setText("  ·  ".join(parts))
        self.files_label.setVisible(self.mode == "input" and bool(parts))

    def offer_clipboard(self, text: str) -> None:
        """Remember what the person just copied so the input bubble can offer it as context."""
        self._clip_text = text
        self._clip_time = time.monotonic()
        self._clip_attached = False
        if self.mode == "input":
            self._update_clip_chip()
            self._refresh_geometry()
        elif self.mode is None and self.state == "idle" and self._hold is None and self.isVisible():
            self.play("perk")

    def _update_clip_chip(self) -> None:
        fresh = bool(self._clip_text) and time.monotonic() - self._clip_time < CLIP_FRESH_S and not self._clip_attached
        self.clip_btn.setText(f"Use copied text ({len(self._clip_text)} chars)")
        self.clip_btn.setVisible(fresh)

    def _attach_clip(self) -> None:
        self._clip_attached = True
        self.clip_btn.hide()
        self._update_files_label()
        self._refresh_geometry()
        self.edit.setFocus()

    def _sprite_clicked(self) -> None:
        if self._woke:
            self._woke = False
            return
        if self.mode is not None:
            self.hide_bubble()
        elif self.state == "working":
            self._set_mode("status")
        elif self.state == "done" and self.last_result:
            self._set_mode("result")
            self.badge.hide()
        else:
            self.show_input()

    def _context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction("Ask Claude Code", self.show_input)
        follow = menu.addAction("Follow up on the last task", self.followup_requested.emit)
        follow.setEnabled(self.has_session)
        last = menu.addAction("Show the last answer", lambda: self.show_result(self.last_result or "", source=self.result_source))
        last.setEnabled(bool(self.last_result))
        app = menu.addAction("Open the last task in the Claude app", self.open_in_app_requested.emit)
        app.setEnabled(self.has_session)
        stop = menu.addAction("Stop the current task", self.cancel_requested.emit)
        stop.setEnabled(self.state == "working" or self.state == "waiting")
        menu.addAction("How are my services?", self.services_requested.emit)
        menu.addSeparator()
        if self.state == "sleep":
            menu.addAction("Wake up", self._wake)
        else:
            nap = menu.addAction("Take a nap", lambda: self.set_sleeping(True))
            nap.setEnabled(self.state == "idle" and self.mode is None)
        walk = menu.addAction("Go for a stroll", self.wander)
        walk.setEnabled(self.state == "idle" and self.mode is None)
        home = menu.addAction("Go home", self.go_home)
        home.setEnabled(self.state == "idle" and self.mode is None and (not self.on_home_screen() or abs((self._gx or 0) - self.home_x()) > 6))
        menu.addAction(f"Hide (or hold {self.key})", self.toggle_mascot)
        menu.addSeparator()
        menu.addAction("Open log folder", self.open_logs_requested.emit)
        menu.addAction("Edit settings file", self.edit_config_requested.emit)
        menu.addSeparator()
        menu.addAction("Quit", self.quit_requested.emit)
        menu.exec(pos)

    # -- keyboard and drops ---------------------------------------------------

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key_Escape:
            if self.mode == "permission":
                self._answer(False)
            else:
                self.hide_bubble()
            return
        if self.mode == "permission" and key in (Qt.Key_Return, Qt.Key_Enter):
            self._answer(True)
            return
        if self.mode == "input" and key in (Qt.Key_Up, Qt.Key_Down) and self._history:
            if self._hist_i is None:
                self._draft = self.edit.text()
                self._hist_i = len(self._history)
            self._hist_i += -1 if key == Qt.Key_Up else 1
            self._hist_i = max(0, min(len(self._history), self._hist_i))
            self.edit.setText(self._history[self._hist_i] if self._hist_i < len(self._history) else self._draft)
            self.edit.end(False)
            return
        super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_files(paths)
            e.acceptProposedAction()

    # -- showing and hiding the whole mascot ------------------------------------

    def showEvent(self, e):
        super().showEvent(e)
        system.window_shown(self)
        self._gaze_timer.start()
        if self._hold is None and not self._anim.isActive():
            self._advance()

    def hideEvent(self, e):
        super().hideEvent(e)
        for t in (self._anim, self._gaze_timer, self._love_timer, self._say_timer, self._status_timer):
            t.stop()

    def show_mascot(self, then=None) -> None:
        """Pop up from below the taskbar, then carry on with whatever state is current."""
        if self.isVisible() and not self._vanishing:
            if then is not None:
                then()
            return
        was_vanishing = self._vanishing
        self._vanishing = False
        self._auto_hidden = False
        if self.state == "sleep":
            self.state = "idle"
            self._state_since = time.monotonic()
            self._loop = []
        self._appearing = True
        self._queue = list(sprites.CLIPS["appear"]) + ([] if was_vanishing else self._queue)
        self._then = then
        if self.isVisible():
            self._anim.stop()
            self._advance()
        else:
            self.show()
        self.visibility_changed.emit(True)

    def hide_mascot(self) -> None:
        """Dive down behind the taskbar and hide."""
        if not self.isVisible() or self._vanishing:
            return
        self._vanishing = True
        self._hold = None
        self._set_mode(None)
        self.badge.hide()
        self._love_timer.stop()
        self._queue = list(sprites.CLIPS["vanish"])
        self._then = self._finish_hide
        self._anim.stop()
        self._advance()

    def _finish_hide(self) -> None:
        self.hide()
        self._vanishing = False
        self.visibility_changed.emit(False)

    def toggle_mascot(self) -> None:
        """What holding the hotkey does: the whole mascot comes or goes."""
        if self.isVisible() and not self._vanishing:
            self._user_hidden = True
            self.hide_mascot()
        else:
            self._user_hidden = False
            self.show_mascot()

    def hotkey_pressed(self) -> None:
        """What a short tap of the hotkey does: the input bubble comes or goes, showing the mascot first."""
        if not self.isVisible() or self._vanishing:
            self._user_hidden = False
            self.show_mascot(then=self.show_input)
        else:
            self.toggle_input()

    def auto_hidden(self) -> bool:
        return self._auto_hidden

    def set_auto_hidden(self, on: bool) -> None:
        """Get out of the way while a fullscreen window is in front, and come back afterwards."""
        if on:
            if self.isVisible() and not self._vanishing:
                self.hide_mascot()
                self._auto_hidden = True
        elif self._auto_hidden and not self._user_hidden and not self.isVisible():
            self.show_mascot()

    # -- the animation engine -----------------------------------------------------

    def _badge(self, text: str) -> None:
        self.badge.setText(text)
        self.badge.show()

    def set_state(self, state: str) -> None:
        if state == self.state and state != "done":
            return
        self.state = state
        self._state_since = time.monotonic()
        if state == "waiting":
            self._badge("!")
        else:
            self.badge.hide()
        if state in ("working", "idle", "waiting", "sleep"):
            self._idle_timer.stop()
        st = sprites.STATES[state]
        keep = self._queue if self._appearing else []
        self._queue = keep + list(st.entry)
        self._loop = []
        self._loop_i = 0
        if self._hold is None and self.isVisible():
            self._anim.stop()
            self._advance()

    def play(self, name: str, then=None) -> None:
        """Interrupt with a one-shot clip; the state's loop resumes afterwards."""
        self._queue = list(sprites.CLIPS[name]) + self._queue
        if then is not None:
            self._then = then
        if self._hold is None and self.isVisible():
            self._anim.stop()
            self._advance()

    def _advance(self) -> None:
        if self._hold is not None or not self.isVisible():
            return
        frame = self._next()
        if frame is not None:
            self._show(frame)

    def _next(self) -> sprites.Frame | None:
        if not self._queue:
            self._appearing = False
            if self._then is not None:
                cb, self._then = self._then, None
                cb()
                if not self.isVisible():
                    return None
        if self._queue:
            return self._queue.pop(0)
        st = sprites.STATES[self.state]
        if self._loop_i >= len(self._loop):
            self._loop_i = 0
            if self._loop and st.interject and random.random() < st.interject[1]:
                self._queue = list(sprites.CLIPS[st.interject[0]])
                return self._queue.pop(0)
            self._loop = list(self._pick_loop(st))
        frame = self._loop[self._loop_i]
        self._loop_i += 1
        return frame

    def _pick_loop(self, st: sprites.State) -> tuple:
        now = time.monotonic()
        if self.state == "working":
            if now - self._status_at > 90:                      # a long command or a wait: hourglass
                return sprites.WAIT
            if self._activity in sprites.ACTIVITY:
                loop, long = sprites.ACTIVITY[self._activity]
                return long if long and now - self._activity_since > 40 else loop
            return st.loops[1] if now - self._state_since > 40 else st.loops[0]
        if self.state == "idle" and self._scene in scenes.SCENES:
            st = scenes.SCENES[self._scene]
        if st.weights:
            return random.choices(st.loops, weights=st.weights)[0]
        return random.choice(st.loops)

    def _show(self, frame: sprites.Frame) -> None:
        self._current = frame
        if frame.step:
            self._gx = (self._gx or 0) + frame.step
            self._place()
        self._paint(frame)
        self._anim.start(max(1, frame.ms))

    def set_holiday(self, name: str | None, hat: str | None) -> None:
        """A hat (and a floating heart on Valentine's) on every frame until told otherwise."""
        if (name, hat) != (self._holiday, self._hat):
            self._holiday, self._hat = name, hat
            f = self._hold or self._current
            if f is not None:
                self._paint(f)

    def _paint(self, frame: sprites.Frame) -> None:
        if self._hover and frame.mouth == "none" and self.state in ("idle", "done", "waiting") and not self._vanishing:
            frame = replace(frame, mouth="smile", cheeks=True)
        if (not frame.track and frame.gaze == (-1, -1) and self.state == "idle" and self._scene in ("watching", "gaming")):
            frame = replace(frame, gaze=self._content_dir())      # 'at the screen' means the real screen
        if (time.monotonic() < self._typing_until and self.state == "idle" and self.mode is None and self._hold is None
                and frame.arms == "none" and frame.body == "normal" and not self._vanishing):   # typing along
            frame = replace(frame, arms="type_a" if int(time.monotonic() * 8) % 2 else "type_b", gaze=(0, 1), track=False)
        if time.monotonic() < self._glance_until and self.clones.count() and not self._vanishing:
            frame = replace(frame, gaze=(1 if self._align_left else -1, 0), track=False)   # a look at the clones
        if self._hat and self._scene not in holidays.HATLESS_SCENES and not self._vanishing:
            frame = replace(frame, extras=tuple(frame.extras) + holidays.hat_cells(self._hat, frame))
        elif self._holiday and not self._vanishing:
            frame = replace(frame, extras=tuple(frame.extras) + holidays.holiday_extras(self._holiday))
        gaze = self._gaze if frame.track else frame.gaze
        dpr = self.devicePixelRatioF()
        pix = sprites.render(frame, gaze, max(1, round(self.scale * dpr)))
        pix.setDevicePixelRatio(dpr)
        self.sprite.setPixmap(pix)
        self._painted = frame            # the mask follows what was drawn, or the hat gets cut off at the head
        self._update_mask()

    def _update_gaze(self) -> None:
        if not self.isVisible():
            return
        if time.monotonic() < self._typing_until + 0.2:      # keep the typing arms moving
            f = self._hold or self._current
            if f is not None:
                self._paint(f)
        if self._look is not None and time.monotonic() < self._look_until:
            g = self._look
        else:
            self._look = None
            if self.mode == "input":
                g = (-1, -1)                        # reading along in the bubble
            else:
                p = QCursor.pos()
                c = self._face_center()
                dx, dy = p.x() - c.x(), p.y() - c.y()
                if abs(dx) > 700 or abs(dy) > 600:
                    g = (0, 0)
                else:
                    g = ((dx > 40) - (dx < -40), (dy > 30) - (dy < -30))
        if g != self._gaze:
            self._gaze = g
            f = self._hold or self._current
            if f is not None and f.track:
                self._paint(f)

    def look_at(self, x: int, y: int, seconds: float = 1.6) -> None:
        """Glance at a point on screen, as the system reports it (a window that just came to the front)."""
        dpr = self.devicePixelRatioF() if system.NATIVE_PIXELS else 1.0
        x, y = x / dpr, y / dpr
        c = self._face_center()
        dx, dy = x - c.x(), y - c.y()
        g = ((dx > 60) - (dx < -60), (dy > 60) - (dy < -60))
        if g == (0, 0):
            return
        self._look = g
        self._look_until = time.monotonic() + seconds

    # -- reactions -------------------------------------------------------------------

    def _on_hover(self, on: bool) -> None:
        self._hover = on
        if on:
            if self.state == "sleep":
                self._wake()
            elif self._hold is None and self.mode is None and self.state == "idle":
                self.play("perk")
            elif self._hold is None and self.state == "done":
                self.play("twinkle")
            self._love_timer.start(1500)
        else:
            self._love_timer.stop()
        f = self._hold or self._current
        if f is not None:
            self._paint(f)

    def _love(self) -> None:
        if self._hover and self.state == "idle" and self._hold is None and self.mode is None:
            self.play("love")

    def _on_press(self) -> None:
        now = time.monotonic()
        self._clicks = [t for t in self._clicks if now - t < 1.2] + [now]
        self._woke = self.state == "sleep"
        if self._woke:
            self._wake()
        self._hold = sprites.PRESSED
        self._anim.stop()
        self._paint(self._hold)
        if len(self._clicks) >= 4:                   # poked too much
            self._clicks.clear()
            self._queue = list(sprites.CLIPS["dizzy"]) + self._queue

    def _on_release(self) -> None:
        if self._hold is sprites.PRESSED:
            self._hold = None
            self.play("release")

    def _on_drag_started(self) -> None:
        self._hold = sprites.HELD
        self._paint(self._hold)

    def _drag_finished(self) -> None:
        self._hold = None
        self.play("land")
        at = self.sprite.mapToGlobal(QPoint(0, 0))
        self._gx = at.x()
        scr = QGuiApplication.screenAt(at + QPoint(self._sprite_w() // 2, self.sprite.height() // 2))
        self._on_screen = None if scr is None or scr == QGuiApplication.primaryScreen() else scr.name()
        if self._on_screen is None:                      # a spot on another screen is not kept as home
            self.cfg["position"] = [self._gx + self._sprite_w(), self.geometry().bottom() + 1]
            a = self._anchor()                           # clamped: never inside the taskbar or off the edge
            self.cfg["position"] = [a.x(), a.y()]
            self._gx = a.x() - self._sprite_w()
            self._place()
            self.position_changed.emit(list(self.cfg["position"]))

    def set_sleeping(self, on: bool) -> None:
        if on:
            if self.state == "idle" and self.mode is None and self._hold is None and not self._hover and self.isVisible():
                self.set_state("sleep")
        else:
            self._wake()

    def _wake(self) -> None:
        if self.state == "sleep":
            self.set_state("idle")
            self.play("wake")

    # -- what Claude is doing, what the person is doing ----------------------------------

    def set_activity(self, kind: str) -> None:
        """What Claude is doing right now; the working loop shows it with a prop."""
        if kind == self._activity:
            return
        self._activity = kind
        self._activity_since = time.monotonic()
        if self.state == "working":
            self._loop = []
            self._loop_i = 0

    def set_scene(self, name: str | None) -> None:
        """A themed idle (popcorn for a video, headphones for music…); None is the plain idle."""
        if name == self._scene:
            return
        self._scene = name
        if self.state != "idle":
            return
        self._loop = []
        self._loop_i = 0
        sc = scenes.SCENES.get(name) if name else None
        if sc is not None and sc.entry and self.mode is None and self._hold is None and self.isVisible():
            self._queue = list(sc.entry) + [f for f in self._queue if not f.step]
            self._anim.stop()
            self._advance()

    def typing_burst(self) -> None:
        """The person is typing fast: type along for a moment (only while idle with no bubble)."""
        self._typing_until = time.monotonic() + 2.2

    # -- moving around ---------------------------------------------------------------

    def _dash_frames(self, target: int) -> list:
        dist = target - self._gx
        if abs(dist) < 6:
            return []
        d = 1 if dist > 0 else -1
        n = max(3, min(7, round(abs(dist) / 120)))
        lines = sprites.SPEED_L if d > 0 else sprites.SPEED_R
        frames = [replace(f, dx=-d, gaze=(d, 0), track=False) for f in sprites.DASH_WINDUP]
        left = abs(dist)
        for i in range(n):
            st = left if i == n - 1 else round(abs(dist) / n)
            left -= st
            frames.append(replace(sprites.DASH_STRIDE, dx=d, extras=lines, step=d * st))
        frames += [replace(f, gaze=(-d, 0), track=False) for f in sprites.DASH_LAND[:3]] + [sprites.DASH_LAND[3]]
        return frames

    def dash_to(self, target: int, then=None) -> None:
        """A speed blitz along the taskbar until the sprite's left edge is at `target`."""
        if self._hold is not None or not self.isVisible() or self._vanishing or self.mode is not None:
            return
        frames = self._dash_frames(target)
        if not frames:
            if then is not None:
                then()
            return
        self._queue = frames + [f for f in self._queue if not f.step]
        self._then = then
        self._anim.stop()
        self._advance()

    def wander(self) -> None:
        """Idle movement: a dash somewhere else along the taskbar, then a bit of business there."""
        if (self.state != "idle" or self.mode is not None or self._hold is not None or self._hover
                or not self.isVisible() or self._vanishing or any(f.step for f in self._queue)):
            return
        area = self._screen().availableGeometry()
        sw = self._sprite_w()
        lo, hi = area.left() + 8, area.right() + 1 - sw - 8
        home = max(lo, min(hi, self.home_x()))
        far = abs(self._gx - home) > (hi - lo) * 0.45
        if random.random() < (0.6 if far else 0.25):
            target = home + random.randint(-30, 30)
        else:
            target = self._gx + random.choice((-1, 1)) * random.randint(120, 500)
        self.dash_to(max(lo, min(hi, target)), then=self._arrived)

    def _arrived(self) -> None:
        bits = (sprites.LOOK, sprites.HOP_SHORT, sprites.CLIPS["stretch"], sprites.SIT, (sprites.F(ms=1400),), sprites.WIGGLE)
        self._queue = list(random.choice(bits)) + self._queue

    def go_home(self) -> None:
        if not self.on_home_screen():
            self.move_to_screen(None)
        else:
            self.dash_to(self.home_x())

    def come_here(self) -> None:
        """Dash to under the mouse pointer."""
        self.dash_to(QCursor.pos().x() - self._sprite_w() // 2, then=lambda: self.play("perk"))

    # -- other screens ---------------------------------------------------------------

    def watch_screen(self, name: str | None) -> None:
        """Which monitor the person is watching (a fullscreen video); None = the one the mascot is on."""
        self._watch_screen = name

    def _content_dir(self) -> tuple[int, int]:
        """The direction from the face to the middle of the watched screen, as a gaze."""
        c = (self._screen_named(self._watch_screen) or self._screen()).geometry().center()
        f = self._face_center()
        dx, dy = c.x() - f.x(), c.y() - f.y()
        return ((dx > 80) - (dx < -80), (dy > 80) - (dy < -80))

    def move_to_screen(self, name: str | None) -> None:
        """Blink over to another monitor (None = the home screen) and carry on there."""
        target = None
        if name is not None and name != QGuiApplication.primaryScreen().name():
            if self._screen_named(name) is None:
                log.warning("no screen named %r", name)
                return
            target = name
        if target == self._on_screen:
            return
        self._target_screen = target
        log.info("blinking to screen %s (visible=%s vanishing=%s mode=%s)", name or "home", self.isVisible(), self._vanishing, self.mode)
        if not self.isVisible() or self._vanishing or self._hold is not None or self.mode is not None:
            self._land_on_screen()              # mid-hide, held, or with a bubble open: just relocate
            return
        self._vanishing = True
        self._queue = list(sprites.CLIPS["vanish"])
        self._then = self._land_on_screen
        self._anim.stop()
        self._advance()

    def _land_on_screen(self) -> None:
        self._on_screen = self._target_screen
        self._gx = None
        self._vanishing = False
        self._refresh_geometry()
        log.info("landed on %s at %s", self.screen_name(), self.geometry())
        if self.isVisible():
            self._appearing = True
            self._queue = list(sprites.CLIPS["appear"]) + [f for f in self._queue if not f.step]
