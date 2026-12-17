"""Pixel-art mascot: body shapes, faces, poses, effects and the animation tables.

Everything lives on a 28x20 cell canvas (the body is 14 wide, so there is
room for props on either side) and is painted crisp at any scale.
A Frame says which body shape to draw and where (dx, dy), which eyes, mouth,
cheeks and arms it wears, and which effect cells (sparkles, zzz, dust…) float
around it. Frames are immutable so renders can be cached by (frame, gaze, scale).
The window plays STATES (an entry clip, then looping frame lists) and CLIPS
(one-shot reactions that interrupt whatever is playing).
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap

W, H = 28, 20        # canvas cells
CX = 14              # column the body is centred on; the resting body spans rows 6-17, cols 7-20
GROUND = 17          # row of the feet's bottom when standing
SHADOW_ROW = 18

PALETTE = {
    "O": QColor("#D97757"),        # body
    "L": QColor("#EB9B76"),        # highlight
    "D": QColor("#BD6342"),        # shade
    "X": QColor("#7A3A1F"),        # outline, feet, arms, mouth
    "E": QColor("#1C1C1C"),        # eyes
    "K": QColor("#F3A88E"),        # cheeks
    "S": QColor("#FFD166"),        # sparkles
    "Z": QColor("#BFD7FF"),        # zzz
    "T": QColor("#7FC8FF"),        # sweat drop
    "Q": QColor("#E6E2DD"),        # dust puff
    "H": QColor("#FF6B8B"),        # heart
    "G": QColor(0, 0, 0, 55),      # ground shadow
    # props
    "W": QColor("#F4F1EC"),        # paper, white
    "R": QColor("#A9A7A3"),        # grey: text lines, empty boxes
    "Y": QColor("#F2C14E"),        # pencil yellow
    "B": QColor("#23262D"),        # terminal screen
    "N": QColor("#4A4F5A"),        # dark frames, glasses
    "C": QColor("#6EE7A0"),        # bright green: prompt, check marks
    "U": QColor("#3F8F62"),        # dim green: terminal output
    "M": QColor("#9AA7B5"),        # metal grey
    "P": QColor("#E04E4E"),        # red
    "V": QColor("#8C5A3C"),        # wood, brown
}


# -- body shapes ---------------------------------------------------------------

@dataclass(frozen=True)
class Shape:
    rows: tuple          # the pixel grid; '.' is transparent
    eye_l: tuple         # top-left cell of each eye, in grid coordinates
    eye_r: tuple
    mouth: tuple         # anchor cell of the mouth (left of its centre line)
    cheeks: tuple        # cells that blush
    gaze_x: int = 1      # how far the eyes may look sideways


NORMAL = Shape(
    rows=(
        "...XXXXXXXX...",
        "..XLLLLLLLOX..",
        ".XOLLOOOOOOOX.",
        ".XOOOOOOOOOOX.",
        ".XOOOOOOOOOOX.",
        ".XOOOOOOOOOOX.",
        ".XOOOOOOOOOOX.",
        ".XOOOOOOOOODX.",
        "..XODDDDDDDX..",
        "...XXXXXXXX...",
        "....XX..XX....",
        "....XX..XX....",
    ),
    eye_l=(4, 3), eye_r=(4, 9), mouth=(7, 6),
    cheeks=((6, 2), (6, 3), (6, 10), (6, 11)),
)

SQUASH = Shape(                     # landing, being pressed
    rows=(
        "....XXXXXXXX....",
        "..XXLLLLLLLOXX..",
        ".XOLLOOOOOOOOOX.",
        ".XOOOOOOOOOOOOX.",
        ".XOOOOOOOOOOOOX.",
        ".XOOOOOOOOOOODX.",
        "..XXODDDDDDDXX..",
        "....XXXXXXXX....",
        "...XX......XX...",
        "...XX......XX...",
    ),
    eye_l=(3, 4), eye_r=(3, 10), mouth=(5, 7),
    cheeks=((5, 2), (5, 3), (5, 12), (5, 13)),
)

STRETCH = Shape(                    # jumping, being lifted
    rows=(
        "....XXXX....",
        "..XXLLLLXX..",
        ".XOLLOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOOOX.",
        ".XOOOOOOODX.",
        "..XODDDDDX..",
        "...XXXXXX...",
        "...XX..XX...",
        "...XX..XX...",
    ),
    eye_l=(5, 2), eye_r=(5, 8), mouth=(8, 5),
    cheeks=((7, 2), (7, 3), (7, 8), (7, 9)),
    gaze_x=0,
)

WALK_A = Shape(rows=NORMAL.rows[:10] + ("...XX...XX....", "...XX...XX...."),
               eye_l=NORMAL.eye_l, eye_r=NORMAL.eye_r, mouth=NORMAL.mouth, cheeks=NORMAL.cheeks)
WALK_B = Shape(rows=NORMAL.rows[:10] + (".....XX...XX..", ".....XX...XX.."),
               eye_l=NORMAL.eye_l, eye_r=NORMAL.eye_r, mouth=NORMAL.mouth, cheeks=NORMAL.cheeks)

SHAPES = {"normal": NORMAL, "squash": SQUASH, "stretch": STRETCH, "walk_a": WALK_A, "walk_b": WALK_B}
BODY_RECT = (GROUND - 11, CX - 7, 12, 14)   # row, col, rows, cols of the body at rest


# -- faces ---------------------------------------------------------------------
# Eye cells are offsets from each eye's top-left; mouth cells from the mouth anchor.

_OPEN = ((0, 0), (0, 1), (1, 0), (1, 1))
_LINE = ((1, 0), (1, 1))
_ARC = ((0, 0), (0, 1), (1, -1), (1, 2))
_WIDE = ((-1, 0), (-1, 1), (0, 0), (0, 1), (1, 0), (1, 1))
_CROSS = ((0, -1), (0, 2), (1, 0), (1, 1), (2, -1), (2, 2))

EYES = {
    "open": (_OPEN, _OPEN),
    "blink": (_LINE, _LINE),
    "happy": (_ARC, _ARC),
    "wide": (_WIDE, _WIDE),
    "x": (_CROSS, _CROSS),
    "wink": (_OPEN, _ARC),
}

MOUTHS = {
    "none": (),
    "smile": ((0, -1), (1, 0), (1, 1), (0, 2)),
    "grin": ((0, -2), (1, -1), (1, 0), (1, 1), (1, 2), (0, 3)),
    "o": ((0, 0), (0, 1), (1, 0), (1, 1)),
    "flat": ((0, 0), (0, 1)),
    "frown": ((1, -1), (0, 0), (0, 1), (1, 2)),
    "yawn": ((0, -1), (0, 0), (0, 1), (0, 2), (1, -1), (1, 0), (1, 1), (1, 2)),
    "wavy": ((0, -1), (1, 0), (0, 1), (1, 2)),
}

# Arm cells in the coordinates of the shape they are drawn with (normal unless named).
ARMS = {
    "none": (),
    "type_a": ((7, -1), (7, 0), (7, 13), (7, 14)),
    "type_b": ((6, -1), (6, 0), (6, 13), (6, 14)),
    "wave_a": ((7, 0), (6, -1), (5, -1), (4, -1), (3, -1)),
    "wave_b": ((7, 0), (6, -1), (5, -2), (4, -2), (3, -2)),
    "up_stretch": ((5, 0), (4, -1), (3, -1), (2, -1), (5, 11), (4, 12), (3, 12), (2, 12)),
    "dangle_stretch": ((8, 0), (9, 0), (8, 11), (9, 11)),
    # holding and reaching (relative to the body's top-left; the body is 14 wide, cols -1/14 are just outside it)
    "hold_paper": ((7, 1), (7, 2), (7, 11), (7, 12)),
    "hold_front": ((8, 2), (8, 3), (8, 10), (8, 11)),
    "reach_a": ((7, 13), (8, 14), (9, 15)),
    "reach_b": ((7, 13), (8, 14), (8, 15), (9, 16)),
    "hold_up": ((5, 13), (4, 14), (3, 15)),
    "chin": ((8, 1), (8, 2), (8, 3), (7, 4)),
    "point_right": ((6, 13), (6, 14), (6, 15)),
}


# -- effects (canvas coordinates) -------------------------------------------------

def _cells(art: tuple, top: int, left: int, key: str) -> tuple:
    """Every non-"." cell of `art` placed at (top, left), all in one palette colour."""
    return tuple((top + r, left + c, key)
                 for r, line in enumerate(art) for c, ch in enumerate(line) if ch != ".")


def _art(art: tuple, top: int, left: int) -> tuple:
    """Like _cells, but each character is its own palette key: multi-colour props."""
    return tuple((top + r, left + c, ch)
                 for r, line in enumerate(art) for c, ch in enumerate(line) if ch != ".")


_PLUS = (".X.", "XXX", ".X.")
_Z_BIG = ("XXX", ".X.", "XXX")
_Z_SMALL = ("XX", ".X", "XX")
_HEART = (".X.X.", "XXXXX", ".XXX.", "..X..")

SPARK_A = _cells(_PLUS, 1, 2, "S") + _cells(_PLUS, 3, 19, "S") + ((0, 12, "S"), (8, 21, "S"), (7, 2, "S"))
SPARK_B = _cells(_PLUS, 0, 8, "S") + _cells(_PLUS, 5, 20, "S") + ((3, 3, "S"), (1, 17, "S"), (9, 1, "S"))
ZZZ = (
    _cells(_Z_SMALL, 5, 19, "Z"),
    _cells(_Z_SMALL, 3, 20, "Z"),
    _cells(_Z_BIG, 1, 20, "Z") + _cells(_Z_SMALL, 5, 19, "Z"),
    _cells(_Z_BIG, 0, 21, "Z") + _cells(_Z_SMALL, 3, 20, "Z"),
)
SWEAT = ((6, 19, "T"), (7, 19, "T"), (7, 20, "T"), (8, 19, "T"), (8, 20, "T"))
DUST_A = ((16, 3, "Q"), (17, 2, "Q"), (16, 20, "Q"), (17, 21, "Q"))
DUST_B = ((15, 2, "Q"), (17, 1, "Q"), (15, 21, "Q"), (17, 22, "Q"))
HEART_A = _cells(_HEART, 1, 17, "H")
HEART_B = _cells(_HEART, 0, 18, "H")

# the effects above were drawn for the body at cols 5-18; it now sits at 7-20
def _shift(cells: tuple, dc: int) -> tuple:
    return tuple((r, c + dc, k) for r, c, k in cells)

SPARK_A, SPARK_B, SWEAT = _shift(SPARK_A, 2), _shift(SPARK_B, 2), _shift(SWEAT, 2)
DUST_A, DUST_B, HEART_A, HEART_B = _shift(DUST_A, 2), _shift(DUST_B, 2), _shift(HEART_A, 2), _shift(HEART_B, 2)
ZZZ = tuple(_shift(z, 2) for z in ZZZ)
SWEAT_L = ((6, 6, "T"), (7, 5, "T"), (7, 6, "T"), (8, 5, "T"), (8, 6, "T"))   # sweat on the left, when a prop is on the right


# -- frames and animation tables ------------------------------------------------

@dataclass(frozen=True)
class Frame:
    ms: int = 200
    body: str = "normal"
    eyes: str = "open"
    gaze: tuple = (0, 0)      # (dx, dy) in cells, used when track is False
    mouth: str = "none"
    cheeks: bool = False
    arms: str = "none"
    dx: int = 0
    dy: int = 0               # negative = up
    extras: tuple = ()        # ((row, col, palette key), ...)
    shadow: bool = True
    track: bool = True        # the cursor may steer the eyes
    step: int = 0             # window moves this many px sideways when the frame shows (strolls)


F = Frame


@dataclass(frozen=True)
class State:
    loops: tuple              # frame tuples; one is picked each time the loop restarts
    weights: tuple = ()       # random pick weights; empty = uniform (working: chosen by the window)
    entry: tuple = ()         # played once when the state starts
    interject: tuple = ()     # (clip name, chance) played between loops


# idle: mostly resting with blinks, sometimes a look around, a hop, a stretch or a wiggle
REST = (F(ms=3200), F(eyes="blink", ms=120), F(ms=170), F(eyes="blink", ms=110))
SINGLE = (F(ms=2600), F(eyes="blink", ms=130))
LOOK = (F(ms=500), F(gaze=(-1, 0), track=False, ms=700), F(gaze=(-1, 0), eyes="blink", track=False, ms=110),
        F(gaze=(-1, 0), track=False, ms=500), F(ms=250), F(gaze=(1, 0), track=False, ms=800), F(ms=1000))
HOP = (F(ms=1500), F(body="squash", ms=90), F(body="stretch", dy=-2, ms=100), F(dy=-3, ms=120),
       F(body="stretch", dy=-1, ms=80), F(body="squash", extras=DUST_A, ms=90), F(ms=1400))
STRETCHY = (F(ms=1800), F(body="stretch", eyes="blink", arms="up_stretch", mouth="yawn", ms=800),
            F(eyes="blink", ms=150), F(ms=800))
WIGGLE = (F(ms=1600), F(dx=-1, ms=90), F(dx=1, ms=90), F(dx=-1, ms=90), F(dx=1, ms=90), F(ms=1200))

DOZE = (F(eyes="blink", mouth="yawn", ms=900), F(eyes="blink", ms=500))
SLEEP = tuple(F(eyes="blink", extras=z, track=False, ms=750) for z in ZZZ)

WORK = tuple(F(gaze=(0, 1), arms=a, track=False, ms=190) for a in ("type_a", "type_b", "type_a", "type_b"))
WORK_SWEAT = tuple(F(gaze=(0, 1), arms=a, extras=SWEAT if i < 2 else (), track=False, ms=190)
                   for i, a in enumerate(("type_a", "type_b", "type_a", "type_b")))
HMM = (F(gaze=(-1, -1), mouth="flat", track=False, ms=700), F(gaze=(1, -1), mouth="flat", track=False, ms=600),
       F(eyes="blink", mouth="flat", track=False, ms=110))

PERK = (F(body="stretch", eyes="wide", mouth="o", ms=180), F(eyes="wide", mouth="o", ms=220))
WAVE = (F(arms="wave_a", mouth="o", ms=280), F(arms="wave_b", mouth="o", ms=280)) * 2
HOP_SHORT = (F(body="squash", mouth="o", ms=80), F(body="stretch", dy=-2, eyes="wide", mouth="o", ms=110),
             F(body="squash", mouth="o", extras=DUST_A, ms=80))

CELEBRATE = (F(body="squash", eyes="happy", ms=90),
             F(body="stretch", eyes="happy", arms="up_stretch", dy=-2, ms=100),
             F(body="stretch", eyes="happy", arms="up_stretch", dy=-5, extras=SPARK_A, ms=150),
             F(body="stretch", eyes="happy", arms="up_stretch", dy=-4, extras=SPARK_B, ms=120),
             F(eyes="happy", dy=-1, extras=SPARK_A, ms=90),
             F(body="squash", eyes="happy", mouth="grin", cheeks=True, extras=DUST_A, ms=100),
             F(eyes="happy", mouth="grin", cheeks=True, extras=SPARK_B, ms=450))
CONTENT = (F(eyes="happy", mouth="smile", cheeks=True, extras=SPARK_A, ms=450),
           F(eyes="happy", mouth="smile", cheeks=True, ms=500),
           F(eyes="happy", mouth="smile", cheeks=True, extras=SPARK_B, ms=450),
           F(mouth="smile", cheeks=True, ms=1500), F(eyes="blink", mouth="smile", cheeks=True, ms=120))
TWINKLE = (F(eyes="wink", mouth="smile", cheeks=True, extras=SPARK_B, ms=350),)

WOBBLE = (F(eyes="x", mouth="wavy", dx=-2, track=False, ms=80), F(eyes="x", mouth="wavy", dx=2, track=False, ms=80)) * 3 \
    + (F(eyes="x", mouth="wavy", dx=-1, track=False, ms=70), F(eyes="x", mouth="wavy", dx=1, track=False, ms=70))
DIZZY = (F(eyes="x", mouth="wavy", extras=SWEAT, track=False, ms=900), F(eyes="x", mouth="wavy", track=False, ms=900))

STATES = {
    "idle": State(loops=(REST, SINGLE, LOOK, HOP, STRETCHY, WIGGLE), weights=(5, 4, 3, 1, 1, 1)),
    "sleep": State(loops=(SLEEP,), entry=DOZE),
    "working": State(loops=(WORK, WORK_SWEAT), interject=("hmm", 0.15)),
    "waiting": State(loops=(WAVE,), entry=PERK, interject=("hop", 0.3)),
    "done": State(loops=(CONTENT,), entry=CELEBRATE, interject=("twinkle", 0.35)),
    "error": State(loops=(DIZZY,), entry=WOBBLE),
}

CLIPS = {
    "perk": PERK,
    "love": (F(eyes="happy", mouth="smile", cheeks=True, extras=HEART_A, ms=550),
             F(eyes="happy", mouth="smile", cheeks=True, extras=HEART_B, ms=550)),
    "release": (F(body="stretch", ms=70),),
    "land": (F(body="squash", extras=DUST_A, ms=90), F(body="stretch", ms=60), F(body="squash", extras=DUST_B, ms=60)),
    "wake": (F(eyes="wide", mouth="o", ms=350), F(eyes="blink", ms=120), F(mouth="smile", ms=500)),
    "hmm": HMM,
    "hop": HOP_SHORT,
    "twinkle": TWINKLE,
    "vanish": (F(eyes="wide", mouth="o", ms=130), F(body="squash", ms=90), F(body="stretch", dy=-3, ms=100),
               F(body="stretch", dy=3, shadow=False, ms=70), F(body="stretch", dy=8, shadow=False, extras=DUST_A, ms=70),
               F(body="stretch", dy=14, shadow=False, extras=DUST_B, ms=70)),
    "appear": (F(body="stretch", dy=14, shadow=False, ms=30), F(body="stretch", dy=8, shadow=False, ms=60),
               F(body="stretch", dy=3, ms=70), F(body="stretch", dy=-2, ms=80), F(body="squash", extras=DUST_A, ms=90),
               F(body="stretch", ms=60), F(eyes="happy", mouth="smile", ms=450)),
}

# A speed blitz: wind up, lean back, a few huge strides with speed lines, land in a puff. The window fills in
# the stride lengths (`step`) and the direction.
SPEED_L = _cells(("XXXXX",), 9, 1, "Q") + _cells(("XXXX",), 12, 1, "Q") + _cells(("XXXXX",), 15, 1, "Q")
SPEED_R = _cells(("XXXXX",), 9, 22, "Q") + _cells(("XXXX",), 12, 23, "Q") + _cells(("XXXXX",), 15, 22, "Q")
DASH_WINDUP = (F(body="squash", eyes="wide", mouth="o", ms=110), F(body="stretch", eyes="wide", mouth="o", ms=70))
DASH_STRIDE = F(body="stretch", eyes="blink", ms=45)
DASH_LAND = (F(body="squash", extras=DUST_A, ms=90), F(body="stretch", ms=60), F(body="squash", extras=DUST_B, ms=60), F(ms=120))
CLIPS["cheer"] = CELEBRATE
CLIPS["worry"] = (F(mouth="frown", extras=SWEAT, track=False, ms=1200), F(eyes="blink", mouth="frown", extras=SWEAT, track=False, ms=150),
                  F(mouth="frown", extras=SWEAT, track=False, ms=900))
CLIPS["dizzy"] = WOBBLE + (F(eyes="x", mouth="frown", track=False, ms=500), F(mouth="frown", ms=600), F(mouth="flat", ms=400))

SIT = (F(body="squash", ms=2200), F(body="squash", eyes="blink", ms=120), F(body="squash", ms=900),
       F(body="squash", gaze=(1, 0), track=False, ms=700), F(body="squash", gaze=(-1, 0), track=False, ms=700))
CLIPS["stretch"] = STRETCHY[1:]


# -- what Claude is doing: working loops with props ------------------------------
# Canvas coordinates; the body sits at rows 6-17, cols 7-20 (eyes rows 10-11, mouth row 13).

PAPER = _art(("WWWWWWWW", "WRRRRRRW", "WWWWWWWW", "WRRRRRWW"), 13, 10)
PAPER_FLIP = _art(("WWWWWWW.", "WRRRRRW.", "WWWWWWW.", "WRRRRWW."), 13, 11)
_rd = dict(arms="hold_paper", track=False)
READ = (F(gaze=(-1, 1), extras=PAPER, ms=450, **_rd), F(gaze=(0, 1), extras=PAPER, ms=450, **_rd),
        F(gaze=(1, 1), extras=PAPER, ms=450, **_rd), F(gaze=(-1, 1), extras=PAPER, ms=400, **_rd),
        F(gaze=(0, 1), eyes="blink", extras=PAPER, ms=110, **_rd), F(gaze=(1, 1), extras=PAPER, ms=450, **_rd),
        F(gaze=(0, 1), extras=PAPER_FLIP, ms=150, **_rd), F(gaze=(-1, 1), mouth="smile", extras=PAPER, ms=350, **_rd))

SHEET = _art(("WWWWWWW", "WWWWWWW", "WWWWWWW"), 15, 21)
PEN_A = ((12, 25, "Y"), (13, 24, "Y"), (14, 23, "Y"), (15, 22, "X"))
PEN_B = ((12, 27, "Y"), (13, 26, "Y"), (14, 25, "Y"), (15, 24, "X"))
_S1 = ((16, 22, "R"), (16, 23, "R"))
_S2 = _S1 + ((16, 24, "R"), (16, 25, "R"))
_S3 = _S2 + ((17, 22, "R"), (17, 23, "R"), (17, 24, "R"))
_wr = dict(gaze=(1, 1), mouth="flat", track=False, ms=170)
WRITE = (F(arms="reach_a", extras=SHEET + PEN_A, **_wr), F(arms="reach_b", extras=SHEET + PEN_B + _S1, **_wr),
         F(arms="reach_a", extras=SHEET + PEN_A + _S1, **_wr), F(arms="reach_b", extras=SHEET + PEN_B + _S2, **_wr),
         F(arms="reach_a", extras=SHEET + PEN_A + _S2, **_wr), F(arms="reach_b", extras=SHEET + PEN_B + _S3, **_wr),
         F(arms="reach_a", extras=SHEET + PEN_A + _S3, gaze=(1, 1), track=False, ms=450),
         F(arms="reach_a", extras=SHEET + PEN_A + _S3, gaze=(1, 1), eyes="blink", track=False, ms=110),
         F(arms="reach_a", extras=SHEET + PEN_A + _S3, gaze=(1, 1), mouth="smile", track=False, ms=500))

TERM = _art(("NNNNNNN", "NBBBBBN", "NBBBBBN", "NBBBBBN", "NBBBBBN", "NBBBBBN", "NNNNNNN"), 5, 21) + ((5, 22, "P"),)
_PROMPT = ((7, 22, "C"),)
_CURSOR = ((7, 24, "C"),)
_L1 = ((8, 22, "U"), (8, 23, "U"), (8, 24, "U"))
_L2 = _L1 + ((9, 22, "U"), (9, 23, "U"))
_L3 = _L2 + ((10, 22, "U"), (10, 23, "U"), (10, 24, "U"), (10, 25, "U"))
_rn = dict(gaze=(1, 0), track=False, ms=230)
_run_steps = (((), True), ((), False), (_L1, True), (_L1, False), (_L2, True), (_L2, False), (_L3, True), (_L3, False))
RUN = tuple(F(arms="type_a" if i % 2 else "type_b", extras=TERM + _PROMPT + (_CURSOR if cur else ()) + lines, **_rn)
            for i, (lines, cur) in enumerate(_run_steps))
RUN_SWEAT = tuple(F(arms="type_a" if i % 2 else "type_b", mouth="flat",
                    extras=TERM + _PROMPT + (_CURSOR if cur else ()) + lines + (SWEAT_L if i in (0, 1, 4, 5) else ()), **_rn)
                  for i, (lines, cur) in enumerate(_run_steps))

_RING = ("MMM", "M.M", "MMM")
MAG = _cells(_RING, 3, 23, "M") + ((4, 24, "T"), (6, 22, "X"), (7, 22, "X"), (8, 21, "X"))
MAG_B = _cells(_RING, 3, 22, "M") + ((4, 23, "T"), (6, 22, "X"), (7, 22, "X"), (8, 21, "X"))
_se = dict(eyes="wide", arms="hold_up", track=False)
SEARCH = (F(gaze=(1, -1), extras=MAG, ms=500, **_se), F(gaze=(1, -1), extras=MAG_B, ms=400, **_se),
          F(gaze=(0, -1), extras=MAG, ms=400, **_se), F(gaze=(-1, -1), extras=MAG_B, ms=500, **_se),
          F(gaze=(0, 0), eyes="blink", arms="hold_up", extras=MAG, track=False, ms=110),
          F(gaze=(1, -1), mouth="o", extras=MAG, ms=500, **_se))

CLOUD = _art((".WWW.", "WWWWW", "WWWWW", ".WWW."), 1, 23) + ((5, 22, "W"), (7, 21, "W"))
_D1 = ((2, 24, "R"),)
_D2 = _D1 + ((2, 25, "R"),)
_D3 = _D2 + ((2, 26, "R"),)
_th = dict(arms="chin", mouth="flat", track=False)
THINK = (F(gaze=(1, -1), extras=CLOUD + _D1, ms=500, **_th), F(gaze=(1, -1), extras=CLOUD + _D2, ms=500, **_th),
         F(gaze=(1, -1), extras=CLOUD + _D3, ms=700, **_th), F(gaze=(0, -1), eyes="blink", extras=CLOUD + _D3, ms=110, **_th),
         F(gaze=(0, -1), extras=CLOUD + _D3, ms=600, **_th), F(gaze=(1, -1), arms="chin", mouth="o", extras=CLOUD + _D3, track=False, ms=400))

CARD = _art(("WWWWWWW", "WRWRRRW", "WWWWWWW", "WRWRRRW", "WWWWWWW", "WRWRRRW", "WWWWWWW"), 6, 21)
_C1 = ((7, 22, "C"),)
_C2 = _C1 + ((9, 22, "C"),)
_C3 = _C2 + ((11, 22, "C"),)
_pl = dict(arms="point_right", gaze=(1, 0), track=False)
PLAN = (F(extras=CARD, ms=450, **_pl), F(extras=CARD + _C1, ms=450, **_pl), F(extras=CARD + _C2, ms=450, **_pl),
        F(extras=CARD + _C3, ms=450, **_pl), F(extras=CARD + _C3, eyes="blink", ms=110, **_pl),
        F(extras=CARD + _C3, mouth="smile", ms=600, **_pl))

_MINI = (".XXX.", "XOOOX", "XOOOX", "XOOOX", ".X.X.")
MINI = _art(_MINI, 13, 22) + ((14, 23, "E"), (14, 25, "E"))
MINI_UP = _art(_MINI, 12, 22) + ((13, 23, "E"), (13, 25, "E"))
_dg = dict(arms="point_right", gaze=(1, 0), track=False, ms=300)
DELEGATE = (F(mouth="o", extras=MINI, **_dg), F(extras=MINI_UP, **_dg), F(mouth="o", extras=MINI, **_dg), F(extras=MINI_UP, **_dg),
            F(mouth="smile", extras=MINI, arms="point_right", gaze=(1, 0), track=False, ms=500),
            F(eyes="blink", extras=MINI, arms="point_right", gaze=(1, 0), track=False, ms=110),
            F(extras=MINI, arms="point_right", gaze=(1, 0), track=False, ms=400))

GEAR_A = _cells(("..X..", ".XXX.", "XXXXX", ".XXX.", "..X.."), 5, 22, "M")
GEAR_B = _cells(("X...X", ".XXX.", ".XXX.", ".XXX.", "X...X"), 5, 22, "M")
_tl = dict(gaze=(1, 0), track=False, ms=250)
TOOL = (F(arms="type_a", extras=GEAR_A, **_tl), F(arms="type_b", extras=GEAR_B, **_tl)) * 3 + (
    F(arms="type_a", eyes="blink", extras=GEAR_A, gaze=(1, 0), track=False, ms=110),
    F(arms="type_a", extras=GEAR_A, gaze=(1, 0), track=False, ms=300))

_HG_FRAME = tuple((7, c, "X") for c in range(22, 27)) + tuple((12, c, "X") for c in range(22, 27)) + (
    (8, 22, "M"), (8, 26, "M"), (9, 23, "M"), (9, 25, "M"), (10, 23, "M"), (10, 25, "M"), (11, 22, "M"), (11, 26, "M"))
HG_A = _HG_FRAME + ((8, 23, "S"), (8, 24, "S"), (8, 25, "S"), (9, 24, "S"), (11, 24, "S"))
HG_B = _HG_FRAME + ((8, 24, "S"), (10, 24, "S"), (11, 23, "S"), (11, 24, "S"), (11, 25, "S"))
_wt = dict(gaze=(1, 0), track=False)
WAIT = (F(extras=HG_A, ms=450, **_wt), F(body="walk_b", extras=HG_A, ms=350, **_wt),
        F(extras=HG_B, ms=450, **_wt), F(body="walk_b", extras=HG_B, ms=350, **_wt),
        F(extras=HG_A, eyes="blink", ms=110, **_wt), F(extras=HG_A, eyes="blink", mouth="yawn", ms=700, **_wt),
        F(extras=HG_B, ms=900))

ACTIVITY = {   # kind -> (loop, loop after 40 s of the same kind or None)
    "read": (READ, None), "write": (WRITE, None), "run": (RUN, RUN_SWEAT), "search": (SEARCH, None),
    "think": (THINK, None), "plan": (PLAN, None), "delegate": (DELEGATE, None), "tool": (TOOL, None),
}

PRESSED = F(body="squash")                                                # held while the mouse is down
HELD = F(body="stretch", eyes="wide", mouth="o", arms="dangle_stretch", shadow=False)   # while being dragged


# -- rendering -------------------------------------------------------------------

def _layout(frame: Frame):
    shape = SHAPES[frame.body]
    h, w = len(shape.rows), len(shape.rows[0])
    return GROUND - h + 1 + frame.dy, CX - w // 2 + frame.dx, shape, h, w


def _paint(img: QImage, frame: Frame, gaze: tuple, scale: int) -> None:
    p = QPainter(img)
    p.setPen(Qt.NoPen)

    def cell(row: int, col: int, key: str) -> None:
        if 0 <= row < H and 0 <= col < W:
            p.setBrush(PALETTE[key])
            p.drawRect(col * scale, row * scale, scale, scale)

    top, left, shape, h, w = _layout(frame)
    if frame.shadow:
        k = 2 + max(0, -frame.dy)
        for c in range(left + k, left + w - k):
            cell(SHADOW_ROW, c, "G")
    for r, line in enumerate(shape.rows):
        for c, ch in enumerate(line):
            if ch != ".":
                cell(top + r, left + c, ch)
    if frame.cheeks:
        for r, c in shape.cheeks:
            cell(top + r, left + c, "K")
    gx = max(-shape.gaze_x, min(shape.gaze_x, gaze[0]))
    gy = max(-1, min(1, gaze[1]))
    for (er, ec), cells in zip((shape.eye_l, shape.eye_r), EYES[frame.eyes]):
        for dr, dc in cells:
            cell(top + er + dr + gy, left + ec + dc + gx, "E")
    mr, mc = shape.mouth
    for dr, dc in MOUTHS[frame.mouth]:
        cell(top + mr + dr, left + mc + dc, "X")
    for r, c in ARMS[frame.arms]:
        cell(top + r, left + c, "X")
    for r, c, key in frame.extras:
        cell(r, c, key)
    p.end()


_cache: dict[tuple, QPixmap] = {}


def render(frame: Frame, gaze: tuple, scale: int) -> QPixmap:
    key = (frame, gaze, scale)
    pix = _cache.get(key)
    if pix is None:
        img = QImage(W * scale, H * scale, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        _paint(img, frame, gaze, scale)
        pix = QPixmap.fromImage(img)
        _cache[key] = pix
    return pix


def hit_rects(frame: Frame) -> list[tuple[int, int, int, int]]:
    """Cell rectangles (row, col, rows, cols) that the frame paints; the window masks itself to them."""
    top, left, shape, h, w = _layout(frame)
    rects = [(top, left, h, w)]
    rects += [(top + r, left + c, 1, 1) for r, c in ARMS[frame.arms]]
    if frame.shadow:
        rects.append((SHADOW_ROW, left + 2, 1, w - 4))
    rects += [(r, c, 1, 1) for r, c, _ in frame.extras]
    return rects


def icon() -> QIcon:
    """Tray and window icon: the resting body, cropped from the canvas."""
    ic = QIcon()
    r, c, nr, nc = BODY_RECT
    for s in (1, 2, 3, 4):
        ic.addPixmap(render(Frame(), (0, 0), s).copy(c * s, r * s, nc * s, nr * s))
    return ic


def save_icon(path: str, size: int = 256, margin: float = 0.0) -> None:
    """The body on a transparent square: .ico for Windows shortcuts, .png for the Mac app's icon (with a margin)."""
    r, c, nr, nc = BODY_RECT
    s = int(size * (1 - 2 * margin)) // nc
    body = render(Frame(), (0, 0), s).copy(c * s, r * s, nc * s, nr * s).toImage()
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.drawImage((size - body.width()) // 2, (size - body.height()) // 2, body)
    p.end()
    img.save(path, "PNG" if path.lower().endswith(".png") else "ICO")
