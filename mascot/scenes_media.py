"""Scenes for watching, gaming, listening and calls: idle loops with props.

Canvas coordinates everywhere: the body sits at rows 6-17, cols 7-20 (eyes rows
10-11, mouth row 13, feet rows 16-17).  Arm cells are relative to the body's
top-left (6, 7).  Props that the body carries are shifted along with dx/dy.
"""
from PySide6.QtGui import QColor

from . import sprites
from .sprites import F, _art, _cells

PALETTE = {
    "a": QColor("#FFF1C1"),        # popcorn, cream
    "b": QColor("#B9A3FF"),        # music notes, lavender
}

ARMS = {
    # both arms down the sides to the rim of a bucket held low in front
    "media_bucket": ((8, 1), (9, 2), (10, 2), (8, 12), (9, 11), (10, 11)),
    # left arm on the bucket, right hand at the top of the pile
    "media_bucket_pick": ((8, 1), (9, 2), (10, 2), (8, 11), (9, 11)),
    # left arm on the bucket, right hand up beside the mouth
    "media_bucket_mouth": ((8, 1), (9, 2), (10, 2), (8, 10), (7, 9)),
    # hands at the top corners of a controller held in front
    "media_pad": ((8, 1), (9, 2), (8, 12), (9, 11)),
    # both arms raised along the sides (lifting headphones over the head)
    "media_lift": ((7, 0), (6, -1), (5, -1), (4, -1), (3, -1), (7, 13), (6, 14), (5, 14), (4, 14), (3, 14)),
    # left hand up, one finger over the lips
    "media_shh": ((8, 3), (8, 4), (8, 5), (7, 6), (6, 6)),
}


def _mv(cells: tuple, dr: int = 0, dc: int = 0) -> tuple:
    """The same cells shifted (for props that travel with the body's dx/dy); cells leaving the canvas are dropped."""
    return tuple((r + dr, c + dc, k) for r, c, k in cells
                 if 0 <= r + dr < sprites.H and 0 <= c + dc < sprites.W)


# -- watching: popcorn --------------------------------------------------------------

_BUCKET = (
    "aSa..aSa",        # row 15: bumps on the pile, the mouth rows 13-14 stay free
    "SaSaSaSa",        # row 16: the pile
    "PWPWPWPW",        # rows 17-19: red/white striped bucket, tapering
    "PWPWPWPW",
    ".PWPWPW.",
)
BUCKET = _art(_BUCKET, 15, 10)
BUCKET_PICKED = tuple(c for c in BUCKET if (c[0], c[1]) != (15, 17))   # the right bump is in the hand
KERNEL = ((13, 15, "a"),)                                              # held beside the mouth


def _w(**kw) -> F:
    d = dict(gaze=(-1, -1), track=False, arms="media_bucket", extras=BUCKET)
    d.update(kw)
    return F(**d)


MUNCH = (
    _w(ms=700), _w(eyes="blink", ms=110), _w(ms=500),
    _w(arms="media_bucket_pick", ms=220),
    _w(arms="media_bucket_mouth", mouth="o", extras=BUCKET_PICKED + KERNEL, ms=260),
    _w(arms="media_bucket_mouth", mouth="o", extras=BUCKET_PICKED, ms=180),
    _w(mouth="none", extras=BUCKET_PICKED, ms=170), _w(mouth="o", extras=BUCKET_PICKED, ms=150),
    _w(mouth="none", extras=BUCKET_PICKED, ms=170), _w(mouth="o", extras=BUCKET_PICKED, ms=150),
    _w(mouth="smile", extras=BUCKET_PICKED, ms=600),
)
LAUGH = (
    _w(ms=400),
    _w(eyes="happy", mouth="grin", ms=200),
    _w(eyes="happy", mouth="grin", dy=-1, extras=_mv(BUCKET, -1), ms=160),
    _w(eyes="happy", mouth="grin", ms=160),
    _w(eyes="happy", mouth="grin", dy=-1, extras=_mv(BUCKET, -1), ms=160),
    _w(eyes="happy", mouth="grin", ms=160),
    _w(eyes="happy", mouth="grin", dy=-1, extras=_mv(BUCKET, -1), ms=160),
    _w(eyes="happy", mouth="grin", cheeks=True, ms=500),
    _w(mouth="smile", ms=600), _w(eyes="blink", mouth="smile", ms=110), _w(mouth="smile", ms=300),
)
GASP = (
    _w(ms=500),
    _w(arms="media_bucket_mouth", eyes="wide", mouth="o", ms=700),
    _w(arms="media_bucket_mouth", eyes="blink", mouth="o", ms=110),
    _w(arms="media_bucket_mouth", eyes="wide", mouth="o", ms=400),
    _w(mouth="flat", ms=600),
)
WATCH_IN = (
    F(eyes="happy", mouth="smile", ms=200),
    F(eyes="happy", mouth="smile", arms="media_bucket", extras=_mv(BUCKET, 1), ms=160),
    F(eyes="happy", mouth="smile", arms="media_bucket", extras=BUCKET, ms=450),
)


# -- gaming: controller -------------------------------------------------------------

_PAD_A = (
    ".NNNNNNNN.",      # rows 15-18, cols 9-18
    "NMBMMMMCXN",      # d-pad top, green button, right thumb (X = hand colour) beside it
    "NBBBMMPMMN",      # d-pad arms, red button
    ".NBN..NNN.",      # grips
)
_PAD_B = (
    ".NNNNNNNN.",
    "NXBMMMMXMN",      # left thumb on the d-pad, right thumb pressing the green button
    "NBBBMMPMMN",
    ".NBN..NNN.",
)
PAD_A = _art(_PAD_A, 15, 9)
PAD_B = _art(_PAD_B, 15, 9)


def _g(pad=PAD_A, dx: int = 0, dy: int = 0, fx: tuple = (), **kw) -> F:
    d = dict(eyes="wide", gaze=(-1, -1), mouth="flat", arms="media_pad", track=False,
             dx=dx, dy=dy, extras=_mv(pad, dy, dx) + fx)
    d.update(kw)
    return F(**d)


PLAY = (
    _g(ms=260), _g(PAD_B, dx=-1, ms=200), _g(PAD_A, dx=-1, ms=200), _g(PAD_B, ms=200),
    _g(PAD_A, dx=1, ms=200), _g(PAD_B, dx=1, ms=200), _g(ms=260),
    _g(PAD_B, eyes="blink", ms=110), _g(ms=300), _g(PAD_B, ms=200), _g(ms=400),
)
WIN = (
    _g(ms=250),
    _g(dy=-2, fx=sprites.SPARK_A, eyes="happy", mouth="grin", ms=180),
    _g(dy=-1, fx=sprites.SPARK_B, eyes="happy", mouth="grin", ms=160),
    _g(fx=sprites.SPARK_A, eyes="happy", mouth="grin", ms=200),
    _g(dy=-1, fx=sprites.SPARK_B, eyes="happy", mouth="grin", ms=160),
    _g(fx=sprites.SPARK_A, eyes="happy", mouth="grin", cheeks=True, ms=500),
    _g(eyes="happy", mouth="smile", cheeks=True, ms=500),
    _g(eyes="open", mouth="smile", ms=400),
)
LOSE = (
    _g(ms=250),
    _g(dx=-1, eyes="x", mouth="wavy", gaze=(0, 0), ms=100), _g(dx=1, eyes="x", mouth="wavy", gaze=(0, 0), ms=100),
    _g(dx=-1, eyes="x", mouth="wavy", gaze=(0, 0), ms=100), _g(dx=1, eyes="x", mouth="wavy", gaze=(0, 0), ms=100),
    _g(eyes="x", mouth="wavy", gaze=(0, 0), ms=600),
    _g(eyes="open", mouth="frown", gaze=(0, 1), ms=500),
    _g(eyes="open", mouth="flat", ms=400),
)
GAME_IN = (
    F(eyes="happy", mouth="smile", ms=180),
    F(eyes="happy", mouth="smile", arms="media_pad", extras=_mv(PAD_A, 2), ms=140),
    F(eyes="happy", mouth="smile", arms="media_pad", extras=_mv(PAD_A, 1), ms=120),
    _g(ms=350),
)


# -- music: headphones and notes ------------------------------------------------------

_HP_BAND = (
    "...NNNNNNNN...",   # row 5, over the top of the head
    "..N........N..",   # row 6
    ".N..........N.",   # row 7
    "N............N",   # row 8, down to the pads
)
HP = (_cells(_HP_BAND, 5, 7, "N")
      + _art(("NB", "NB", "NB"), 9, 6) + _art(("BN", "BN", "BN"), 9, 20))   # pads, cushion against the body
BOOM = ((12, 20, "M"), (13, 19, "M"), (14, 18, "M"), (14, 17, "B"), (14, 16, "B"))   # mic arm from the right pad


def _hp(dx: int = 0, dy: int = 0, mic: bool = False) -> tuple:
    return _mv(HP + (BOOM if mic else ()), dy, dx)


_NOTE = ("..b", "..b", "bbb", "bb.")
_NSTEPS = ((14, 22), (12, 22), (10, 23), (8, 24), (6, 25), (4, 25))    # a note rises on the right
NOTES = tuple(_art(_NOTE, *_NSTEPS[i]) + _art(_NOTE, *_NSTEPS[(i + 3) % 6]) for i in range(6))


def _m(i: int, dx: int = 0, dy: int = 0, **kw) -> F:
    d = dict(eyes="happy", mouth="smile", track=False, dx=dx, dy=dy, extras=_hp(dx, dy) + NOTES[i % 6])
    d.update(kw)
    return F(**d)


_SWAY = ((0, 0), (-1, -1), (0, 0), (1, -1))       # (dx, dy) per beat: bob up on the off-beats
BOB = tuple(_m(i, *_SWAY[i % 4], ms=300) for i in range(8)) + (
    _m(8, 0, 0, ms=190), _m(8, 0, 0, eyes="blink", ms=110),
    _m(9, -1, -1, ms=300), _m(10, 0, 0, ms=300), _m(11, 1, -1, ms=300))
VIBE = (
    _m(0, -1, eyes="blink", ms=450), _m(1, 0, eyes="blink", ms=450), _m(2, 1, eyes="blink", ms=450),
    _m(3, 0, eyes="blink", ms=450), _m(4, -1, eyes="blink", ms=450), _m(5, 0, eyes="blink", ms=450),
)
STEP = (
    _m(0, 0, -1, body="walk_a", mouth="grin", ms=250), _m(1, 0, 0, body="walk_b", mouth="grin", ms=250),
    _m(2, 0, -1, body="walk_a", mouth="grin", ms=250), _m(3, 0, 0, body="walk_b", mouth="grin", ms=250),
    _m(4, 0, -1, body="walk_a", mouth="grin", ms=250), _m(5, 0, 0, body="walk_b", mouth="grin", ms=250),
    _m(0, 0, -1, body="walk_a", mouth="grin", ms=250), _m(1, 0, 0, body="walk_b", mouth="grin", ms=250),
    _m(2, 0, 0, mouth="grin", cheeks=True, ms=500),
)
MUSIC_IN = (
    F(arms="media_lift", eyes="wide", mouth="o", extras=_hp(0, -3), ms=260),
    F(arms="media_lift", eyes="wide", mouth="o", extras=_hp(0, -1), ms=160),
    _m(0, ms=400),
)


# -- meeting: headset, listening -----------------------------------------------------

def _e(dx: int = 0, dy: int = 0, **kw) -> F:
    d = dict(gaze=(0, -1), track=False, arms="chin", mouth="flat", dx=dx, dy=dy, extras=_hp(dx, dy, mic=True))
    d.update(kw)
    return F(**d)


LISTEN = (
    _e(ms=900), _e(gaze=(-1, -1), ms=300), _e(eyes="blink", ms=110), _e(ms=900),
    _e(gaze=(1, -1), ms=700), _e(gaze=(1, -1), eyes="blink", ms=110), _e(ms=600),
)
NOD = (
    _e(ms=400),
    _e(dy=1, mouth="smile", ms=180), _e(mouth="smile", ms=180), _e(dy=1, mouth="smile", ms=180),
    _e(mouth="smile", ms=700), _e(eyes="blink", mouth="smile", ms=110), _e(mouth="smile", ms=500),
)
SHH = (
    _e(ms=400),
    _e(arms="media_shh", mouth="none", ms=900), _e(arms="media_shh", mouth="none", eyes="blink", ms=110),
    _e(arms="media_shh", mouth="none", gaze=(-1, -1), ms=600),
    _e(ms=500),
)
MEET_IN = (
    F(arms="media_lift", eyes="wide", mouth="o", extras=_hp(0, -3), ms=260),   # boom tucked: it would cross the eye up here
    F(arms="media_lift", mouth="o", extras=_hp(0, -1, mic=True), ms=160),
    _e(ms=400),
)


SCENES = {
    "watching": sprites.State(loops=(MUNCH, LAUGH, GASP), weights=(6, 2, 1), entry=WATCH_IN),
    "gaming": sprites.State(loops=(PLAY, WIN, LOSE), weights=(7, 1, 1), entry=GAME_IN),
    "music": sprites.State(loops=(BOB, VIBE, STEP), weights=(5, 3, 2), entry=MUSIC_IN),
    "meeting": sprites.State(loops=(LISTEN, NOD, SHH), weights=(6, 3, 1), entry=MEET_IN),
}
