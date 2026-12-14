"""Mini clones: a half-size buddy for every other session that is working at the same time.

The main mascot acts out one session (its own task, or the app session the bubble
follows). Each further session gets a clone next to it, with a tiny prop for what
that session is doing. Clones pop in when a session starts and puff away when it
ends. The art shares the palette and the canvas height of `sprites.py`, so a strip
of clones lines up with the big one on the same ground row.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap

from .sprites import GROUND, H, PALETTE, SHADOW_ROW, _art, _cells

MW = 12                 # cells per clone: an arm's column, the 7-wide body, the prop beside it
TOP = GROUND - 5        # the head's top row: the body is 5 rows plus one of feet
POP_MS = 300            # how long popping in and puffing out take

_BODY = (
    ".XXXXX.",
    "XLLLLOX",
    "XOOOOOX",
    "XOOOOOX",
    ".XXXXX.",
    ".X...X.",
)
BODY = _art(_BODY, TOP, 1)
EYES = ((TOP + 2, 3, "E"), (TOP + 2, 5, "E"))
SHADOW = tuple((SHADOW_ROW, c, "G") for c in range(3, 7))

# the two typing arms, left and right of the body; the second frame has them one row higher
TYPE_A = ((TOP + 3, 0, "X"), (TOP + 3, 8, "X"))
TYPE_B = ((TOP + 2, 0, "X"), (TOP + 2, 8, "X"))
HOLD = ((TOP + 2, 8, "X"),)
WAVE_A = ((TOP + 2, 0, "X"), (TOP + 1, 0, "X"), (TOP, 0, "X"))
WAVE_B = ((TOP + 2, 0, "X"), (TOP + 1, 0, "X"), (TOP, 1, "X"))
BANG = ((TOP - 4, 4, "S"), (TOP - 3, 4, "S"), (TOP - 1, 4, "S"))          # a '!' over the head

# props, two frames each (what the main mascot's activity loops do, in miniature)
_PAPER = ("WWW", "WRW", "WWW")
READ = (_art(_PAPER, TOP + 1, 9) + HOLD, _art(_PAPER, TOP, 9) + HOLD)
_SHEET = _art(("WWW", "WWW"), TOP + 3, 9)
WRITE = (_SHEET + ((TOP + 1, 11, "Y"), (TOP + 2, 10, "Y")) + HOLD,
         _SHEET + ((TOP + 1, 10, "Y"), (TOP + 2, 9, "Y")) + ((TOP + 2, 8, "X"),))
_TERM = _art(("NNNN", "NBBN", "NBBN", "NNNN"), TOP, 8) + ((TOP + 1, 9, "C"),)
RUN = (_TERM + ((TOP + 2, 10, "C"),) + TYPE_A, _TERM + TYPE_B)
_RING = ("MMM", "M.M", "MMM")
SEARCH = (_cells(_RING, TOP, 9, "M") + ((TOP + 1, 10, "T"), (TOP + 3, 9, "X"), (TOP + 4, 8, "X")),
          _cells(_RING, TOP + 1, 9, "M") + ((TOP + 2, 10, "T"), (TOP + 4, 9, "X"), (TOP + 5, 8, "X")))
_CLOUD = _art(("WWW", "WWW"), TOP - 2, 9) + ((TOP, 9, "W"), (TOP + 1, 8, "W"))
THINK = (_CLOUD, _CLOUD + ((TOP - 1, 9, "R"), (TOP - 1, 11, "R")))
_CARD = _art(("WWW", "WRW", "WWW", "WRW"), TOP, 9)
PLAN = (_CARD + ((TOP + 1, 10, "C"),) + HOLD, _CARD + ((TOP + 1, 10, "C"), (TOP + 3, 10, "C")) + HOLD)
_TINY = _art(("XXX", "XEX", "XXX"), TOP + 2, 9)
DELEGATE = (_TINY + HOLD, _art(("XXX", "XEX", "XXX"), TOP + 1, 9) + HOLD)
TOOL = (_cells(("X.X", ".X.", "X.X"), TOP + 1, 9, "M") + TYPE_A, _cells((".X.", "XXX", ".X."), TOP + 1, 9, "M") + TYPE_B)
_GLASS = tuple((TOP, c, "X") for c in (9, 10, 11)) + tuple((TOP + 4, c, "X") for c in (9, 10, 11)) + (
    (TOP + 1, 9, "M"), (TOP + 1, 11, "M"), (TOP + 2, 10, "M"), (TOP + 3, 9, "M"), (TOP + 3, 11, "M"))
WAIT = (_GLASS + ((TOP + 1, 10, "S"),), _GLASS + ((TOP + 3, 10, "S"),))
PROPS = {"read": READ, "write": WRITE, "run": RUN, "search": SEARCH, "think": THINK, "plan": PLAN,
         "delegate": DELEGATE, "tool": TOOL, "wait": WAIT, "": (TYPE_A, TYPE_B)}

# popping in and out
EGG = _art(("XOOOX", "XXXXX"), GROUND - 1, 2)
SQUASH = _art((".XXXXXXX.", "XOLLLLLOX", "XOOOOOOOX", ".XXXXXXX."), GROUND - 3, 0) + ((GROUND - 2, 3, "E"), (GROUND - 2, 5, "E"))
PUFF = ((GROUND - 1, 2, "Q"), (GROUND, 1, "Q"), (GROUND - 1, 6, "Q"), (GROUND, 7, "Q"))


@dataclass(frozen=True)
class Mini:
    kind: str = ""          # an activity of PROPS; "waiting" waves with a '!'; "egg", "squash", "puff" while popping
    alt: bool = False       # the second of the two frames
    blink: bool = False
    hop: bool = False       # one row up (the last step of popping in)


def cells(m: Mini) -> tuple:
    if m.kind == "egg":
        return EGG + SHADOW
    if m.kind == "squash":
        return SQUASH + PUFF + SHADOW
    if m.kind == "puff":
        return PUFF
    out = BODY + (() if m.blink else EYES)
    if m.kind == "waiting":
        out += (WAVE_B if m.alt else WAVE_A) + BANG
    else:
        a, b = PROPS.get(m.kind, PROPS[""])
        out += b if m.alt else a
    if m.hop:
        out = tuple((r - 1, c, k) for r, c, k in out)
    return out + SHADOW


_cache: dict[tuple, QPixmap] = {}


def render(minis: tuple[Mini, ...], scale: int) -> QPixmap:
    """The clones side by side on one H-high strip, left to right."""
    key = (minis, scale)
    pix = _cache.get(key)
    if pix is None:
        img = QImage(MW * len(minis) * scale, H * scale, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setPen(Qt.NoPen)
        for i, m in enumerate(minis):
            for r, c, k in cells(m):
                if 0 <= r < H and 0 <= c < MW:
                    p.setBrush(PALETTE[k])
                    p.drawRect((i * MW + c) * scale, r * scale, scale, scale)
        p.end()
        pix = QPixmap.fromImage(img)
        if len(_cache) > 400:
            _cache.clear()
        _cache[key] = pix
    return pix


def pop_in(age_ms: float) -> Mini | None:
    """The frame of a clone that appeared `age_ms` ago, or None once it stands normally."""
    if age_ms < POP_MS / 3:
        return Mini("egg")
    if age_ms < 2 * POP_MS / 3:
        return Mini("squash")
    if age_ms < POP_MS:
        return Mini(hop=True)
    return None


def pop_out(age_ms: float) -> Mini | None:
    """The frame of a clone that started leaving `age_ms` ago, or None once it is gone."""
    if age_ms < POP_MS / 3:
        return Mini("squash")
    if age_ms < 2 * POP_MS / 3:
        return Mini("egg")
    if age_ms < POP_MS:
        return Mini("puff")
    return None
