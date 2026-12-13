"""Scenes for the apps the person is using: idle loops with props.

The mascot is idle while these play: the person works in some app and the
mascot keeps them company with a matching prop.  Canvas coordinates as in
sprites.py: the body sits at rows 6-17, cols 7-20 (eyes rows 10-11 at cols
10-11 and 16-17, mouth row 13, feet rows 16-17), free space at cols 0-6 and
21-27.  Hands that lie on top of a prop are drawn as "X" extras after it.
"""
from . import sprites
from .sprites import F, _art, _cells

PALETTE = {}      # the existing palette covers everything here

ARMS = {          # relative to the body's top-left (normal shape; body 14 wide x 12 tall)
    "apps_glasses": ((7, 13), (6, 14), (5, 14), (4, 13)),                  # hand up at the right temple
    "apps_mug_mid": ((7, 13), (7, 14)),                                    # reaching for the mug
    "apps_sip": ((8, 10), (8, 11)),                                        # holding the mug at the mouth
    "apps_phone": ((7, 12), (7, 13), (6, 14), (6, 15)),                    # hand up beside the face
    "apps_beret": ((7, 0), (6, -1), (5, -1), (4, -1), (3, -1), (2, 0), (1, 1)),   # left arm up to the head
    "apps_calc": ((7, 3), (8, 3), (7, 11)),                                # left hand on the calculator, right arm beside it
    "apps_salute": ((2, 9), (2, 10), (2, 11), (3, 12), (4, 13), (5, 13), (6, 13)),    # flat hand at the brow, arm bent out at the side
}


def _mv(cells: tuple, dr: int = 0, dc: int = 0) -> tuple:
    return tuple((r + dr, c + dc, k) for r, c, k in cells)


def _ring(top: int, left: int, h: int, w: int, key: str) -> tuple:
    """A hollow rectangle."""
    return tuple((top + r, left + c, key) for r in range(h) for c in range(w)
                 if r in (0, h - 1) or c in (0, w - 1))


def _x(*cells: tuple) -> tuple:
    return tuple((r, c, "X") for r, c in cells)


# -- coding: glasses and a coffee mug ------------------------------------------
# The lenses are 5 wide so the eyes can look left (towards the screen) inside them.
GLASSES = _ring(9, 8, 4, 5, "N") + _ring(9, 14, 4, 5, "N") + ((10, 13, "N"),)
GLASSES_UP = _mv(GLASSES, -1)
_MUG = ("VVV.", "WWWN", "WWWN", "WWW.")
MUG = _art(_MUG, 14, 22)            # on the ground, right
MUG_MID = _art(_MUG, 13, 21)        # being lifted
MUG_UP = _art(_MUG, 13, 13)         # at the mouth
STEAM_A = _cells(("...Q", ".QQ.", "Q.Q.", "Q..."), 10, 22, "Q")     # two wisps wobbling
STEAM_B = _cells(("..Q.", "Q..Q", ".Q.Q", ".Q.."), 10, 22, "Q")
DESK_A = GLASSES + MUG + STEAM_A
DESK_B = GLASSES + MUG + STEAM_B
_cd = dict(gaze=(-1, 0), track=False)
CODE_WATCH = (
    F(extras=DESK_A, ms=650, **_cd), F(extras=DESK_B, ms=650, **_cd),
    F(eyes="blink", extras=DESK_A, ms=110, **_cd), F(extras=DESK_A, ms=450, **_cd),
    F(dy=-1, extras=GLASSES_UP + MUG + STEAM_B, ms=170, **_cd), F(extras=DESK_B, ms=220, **_cd),      # nod
    F(dy=-1, extras=GLASSES_UP + MUG + STEAM_A, ms=170, **_cd), F(extras=DESK_A, ms=550, **_cd),
    F(gaze=(0, 0), extras=DESK_B, track=False, ms=400), F(gaze=(0, 0), eyes="blink", extras=DESK_B, track=False, ms=110),
    F(mouth="smile", extras=DESK_A, ms=500, **_cd))
CODE_SIP = (
    F(extras=DESK_B, ms=450, **_cd),
    F(gaze=(0, 0), arms="apps_mug_mid", extras=GLASSES + MUG_MID, track=False, ms=140),
    F(eyes="blink", arms="apps_sip", extras=GLASSES + MUG_UP, track=False, ms=900),
    F(gaze=(0, 0), arms="apps_sip", extras=GLASSES + MUG_UP, track=False, ms=250),
    F(gaze=(0, 0), arms="apps_mug_mid", extras=GLASSES + MUG_MID, track=False, ms=140),
    F(mouth="smile", extras=DESK_A, ms=600, **_cd), F(mouth="smile", eyes="blink", extras=DESK_A, ms=110, **_cd),
    F(extras=DESK_B, ms=500, **_cd))
CODE_NICE = (
    F(extras=DESK_A, ms=600, **_cd), F(extras=DESK_B, ms=600, **_cd),
    F(eyes="blink", mouth="smile", extras=DESK_A, track=False, ms=700),          # closed eyes: "nice"
    F(mouth="smile", extras=DESK_A, ms=400, **_cd), F(eyes="blink", extras=DESK_B, ms=110, **_cd),
    F(extras=DESK_B, ms=500, **_cd))
CODE_IN = (
    F(extras=MUG + STEAM_A, ms=350),
    F(eyes="blink", arms="apps_glasses", extras=DESK_A, track=False, ms=200),
    F(gaze=(0, 0), arms="apps_glasses", extras=DESK_B + ((8, 20, "S"),), track=False, ms=250),
    F(extras=DESK_A, ms=300, **_cd))


# -- reading: an open book in front of the lower body --------------------------
_THUMBS = _x((16, 9), (16, 18))
BOOK = _art(("WWWWVVWWWW", "WRRWVVWRRW", "WRRWVVWRWW", "VVVVVVVVVV"), 14, 9) + _THUMBS
_BOOK_R_BLANK = _art(("WWWWVVWWWW", "WRRWVVWWWW", "WRRWVVWWWW", "VVVVVVVVVV"), 14, 9) + _THUMBS
BOOK_TURN_A = _BOOK_R_BLANK + ((13, 15, "W"), (12, 15, "W"), (11, 15, "W"))     # page standing up
BOOK_TURN_B = _BOOK_R_BLANK + ((13, 13, "W"), (12, 13, "W"), (11, 12, "W"))     # falling to the left
BOOK_CLOSED = _art(("VVVVVW", "VVVVVW", "VVVVVW", "VVVVVV"), 14, 11) + _x((16, 11), (16, 16))
_rb = dict(extras=BOOK, track=False)
READ_SCAN = (
    F(gaze=(-1, 1), ms=450, **_rb), F(gaze=(0, 1), ms=450, **_rb), F(gaze=(1, 1), ms=450, **_rb),
    F(gaze=(-1, 1), ms=400, **_rb), F(gaze=(0, 1), eyes="blink", ms=110, **_rb), F(gaze=(0, 1), ms=350, **_rb),
    F(gaze=(1, 1), ms=450, **_rb), F(gaze=(1, 1), mouth="smile", ms=350, **_rb))
READ_TURN = (
    F(gaze=(1, 1), ms=400, **_rb),
    F(eyes="blink", extras=BOOK_TURN_A, track=False, ms=130), F(eyes="blink", extras=BOOK_TURN_B, track=False, ms=130),
    F(gaze=(-1, 1), ms=500, **_rb), F(gaze=(0, 1), ms=450, **_rb), F(gaze=(0, 1), eyes="blink", ms=110, **_rb),
    F(gaze=(1, 1), ms=500, **_rb), F(gaze=(-1, 1), ms=400, **_rb))
READ_CHUCKLE = (
    F(gaze=(0, 1), ms=600, **_rb), F(gaze=(1, 1), ms=400, **_rb),
    F(eyes="happy", mouth="grin", cheeks=True, extras=BOOK, track=False, ms=500),
    F(eyes="happy", mouth="grin", cheeks=True, dy=-1, extras=_mv(BOOK, -1), track=False, ms=120),
    F(eyes="happy", mouth="grin", cheeks=True, extras=BOOK, track=False, ms=400),
    F(gaze=(-1, 1), mouth="smile", ms=600, **_rb), F(gaze=(0, 1), eyes="blink", mouth="smile", ms=110, **_rb),
    F(gaze=(0, 1), ms=400, **_rb))
READ_IN = (
    F(gaze=(0, 1), extras=BOOK_CLOSED, track=False, ms=400),
    F(eyes="blink", extras=BOOK_CLOSED, track=False, ms=120),
    F(gaze=(-1, 1), mouth="smile", ms=350, **_rb))


# -- chatting: a phone held up beside the face ---------------------------------
_PHONE = ("NNN", "NUN", "NUN", "NUN", "NNN")
PHONE = _art(_PHONE, 7, 21)
PHONE_TAP = _art(_PHONE, 7, 22) + _x((10, 23))           # nudged by the thumb
PHONE_MSG = PHONE + ((8, 22, "C"),)                       # a new message bubble on the screen
BANG = ((3, 22, "S"), (4, 22, "S"), (6, 22, "S"))
PHONE_LOW = _art(_PHONE, 13, 21)
PHONE_MID = _art(_PHONE, 10, 21)
_ch = dict(arms="apps_phone", track=False)
CHAT_SCROLL = (
    F(gaze=(1, 0), extras=PHONE, ms=600, **_ch), F(gaze=(1, 0), extras=PHONE_TAP, ms=90, **_ch),
    F(gaze=(1, 0), extras=PHONE, ms=350, **_ch), F(gaze=(1, 0), extras=PHONE_TAP, ms=90, **_ch),
    F(gaze=(1, 0), extras=PHONE, ms=500, **_ch), F(gaze=(1, 0), eyes="blink", extras=PHONE, ms=110, **_ch),
    F(gaze=(1, -1), extras=PHONE, ms=500, **_ch), F(gaze=(1, 0), mouth="smile", extras=PHONE, ms=450, **_ch))
CHAT_TYPE = tuple(F(gaze=(1, 0), extras=PHONE_TAP if i % 2 == 0 else PHONE, ms=90 if i % 2 == 0 else 150, **_ch)
                  for i in range(8)) + (
    F(gaze=(1, 0), extras=PHONE, ms=400, **_ch), F(gaze=(1, 0), eyes="blink", extras=PHONE, ms=110, **_ch),
    F(gaze=(1, 0), mouth="smile", extras=PHONE, ms=500, **_ch))
CHAT_MSG = (
    F(gaze=(1, 0), extras=PHONE, ms=500, **_ch),
    F(gaze=(1, 0), eyes="wide", extras=PHONE_MSG + BANG, ms=350, **_ch),
    F(gaze=(1, 0), eyes="wide", extras=PHONE_MSG, ms=120, **_ch),
    F(gaze=(1, 0), eyes="wide", extras=PHONE_MSG + BANG, ms=250, **_ch),
    F(eyes="happy", mouth="smile", cheeks=True, extras=PHONE_MSG, ms=700, **_ch),
    F(gaze=(1, 0), mouth="smile", extras=PHONE_TAP, ms=90, **_ch), F(gaze=(1, 0), mouth="smile", extras=PHONE, ms=350, **_ch),
    F(gaze=(1, 0), mouth="smile", extras=PHONE_TAP, ms=90, **_ch), F(gaze=(1, 0), extras=PHONE, ms=500, **_ch))
CHAT_IN = (
    F(gaze=(1, 1), arms="reach_a", extras=PHONE_LOW, track=False, ms=250),
    F(gaze=(1, 0), extras=PHONE_MID, ms=120, **_ch),
    F(gaze=(1, 0), eyes="wide", extras=PHONE, ms=300, **_ch))


# -- creative: a beret, a brush and a canvas on an easel -----------------------
BERET = ((4, 11, "P"), (5, 9, "P"), (5, 10, "P"), (5, 11, "P"), (5, 12, "P"), (6, 8, "P"), (6, 9, "P"))
CANVAS = _cells(("WWWWW",) * 5, 8, 22, "W")
EASEL = ((7, 24, "V"),) + tuple((13, c, "V") for c in range(22, 27)) + (
    (14, 23, "V"), (15, 23, "V"), (16, 22, "V"), (17, 22, "V"), (14, 25, "V"), (15, 25, "V"), (16, 26, "V"), (17, 26, "V"))
STUDIO = CANVAS + EASEL + BERET


def _brush(hand: tuple, handle: tuple, tip: tuple, colour: str) -> tuple:
    return _x(*hand) + tuple((r, c, "Y") for r, c in handle) + ((tip[0], tip[1], colour),)


def _brush_rest(colour: str) -> tuple:                # held upright beside the canvas
    return _brush(((12, 20), (12, 21)), ((11, 21), (10, 21)), (9, 21), colour)


DAB_1 = _brush(((12, 20), (12, 21)), ((11, 22), (10, 23)), (9, 24), "S")
DAB_2 = _brush(((12, 20), (12, 21), (12, 22)), ((12, 23), (11, 24)), (10, 25), "H")
DAB_3 = _brush(((12, 20),), ((12, 21), (11, 22)), (10, 23), "T")
DOTS_1 = ((9, 24, "S"),)
DOTS_2 = DOTS_1 + ((10, 25, "H"),)
DOTS_3 = DOTS_2 + ((10, 23, "T"),)
_cr = dict(gaze=(1, 0), track=False)
PAINT = (
    F(extras=STUDIO + _brush_rest("S"), ms=400, **_cr),
    F(extras=STUDIO + DAB_1 + DOTS_1, ms=300, **_cr), F(extras=STUDIO + _brush_rest("H") + DOTS_1, ms=350, **_cr),
    F(extras=STUDIO + DAB_2 + DOTS_2, ms=300, **_cr), F(extras=STUDIO + _brush_rest("T") + DOTS_2, ms=350, **_cr),
    F(extras=STUDIO + DAB_3 + DOTS_3, ms=300, **_cr),
    F(eyes="blink", extras=STUDIO + _brush_rest("S") + DOTS_3, ms=110, **_cr),
    F(eyes="happy", mouth="smile", extras=STUDIO + _brush_rest("S") + DOTS_3, ms=700, **_cr))
ADMIRE = (
    F(extras=STUDIO + _brush_rest("S") + DOTS_3, ms=700, **_cr),
    F(gaze=(1, -1), mouth="flat", extras=STUDIO + _brush_rest("S") + DOTS_3, track=False, ms=600),
    F(gaze=(1, -1), eyes="blink", mouth="flat", extras=STUDIO + _brush_rest("S") + DOTS_3, track=False, ms=110),
    F(gaze=(1, 1), mouth="flat", extras=STUDIO + _brush_rest("S") + DOTS_3, track=False, ms=600),
    F(eyes="happy", mouth="smile", cheeks=True, extras=STUDIO + _brush_rest("S") + DOTS_3, ms=800, **_cr),
    F(mouth="smile", extras=STUDIO + _brush_rest("S") + DOTS_3, ms=400, **_cr))
CREATE_IN = (
    F(extras=CANVAS + EASEL, ms=300),
    F(eyes="blink", arms="apps_beret", extras=CANVAS + EASEL + _mv(BERET, -2), track=False, ms=200),
    F(arms="apps_beret", extras=STUDIO, ms=180),
    F(eyes="happy", mouth="smile", extras=STUDIO + _brush_rest("S"), ms=400, **_cr))


# -- spreadsheet: a calculator held in front -------------------------------------
# Held low (rows 14-18) so the mouth stays free; a bordered single key row keeps it from reading as teeth.
_CALC = ("NNNNNNN", "NUUUUUN", "NNNNNNN", "NWNWNWN", "NNNNNNN")
CALC = _art(_CALC, 14, 11)
CALC_LOW = _art(_CALC, 15, 11)


def _digits(n: int) -> tuple:                          # green digits fill the display from the right
    return tuple((15, 16 - i, "C") for i in range(n))


def _tap(c: int, n: int) -> tuple:                     # a finger on key column c, n digits shown
    return CALC + _x((17, c)) + _digits(n)


_sp = dict(gaze=(0, 1), arms="apps_calc", track=False)
CALC_SUM = (
    F(extras=CALC, ms=400, **_sp),
    F(extras=_tap(16, 1), ms=200, **_sp), F(extras=CALC + _digits(1), ms=150, **_sp),
    F(extras=_tap(14, 2), ms=200, **_sp), F(extras=CALC + _digits(2), ms=150, **_sp),
    F(extras=_tap(12, 3), ms=200, **_sp), F(extras=CALC + _digits(3), ms=150, **_sp),
    F(extras=_tap(14, 4), ms=200, **_sp), F(extras=CALC + _digits(4), ms=300, **_sp),
    F(eyes="blink", extras=CALC + _digits(4), ms=110, **_sp),
    F(extras=_tap(16, 5), ms=200, **_sp),
    F(eyes="wide", mouth="o", extras=CALC + _digits(5), ms=800, **_sp),
    F(eyes="wide", mouth="o", gaze=(0, 0), arms="apps_calc", extras=CALC + _digits(5), track=False, ms=400),
    F(mouth="smile", extras=CALC + _digits(5), ms=300, **_sp))
CALC_CHECK = (
    F(extras=CALC + _digits(3), ms=700, **_sp), F(eyes="blink", extras=CALC + _digits(3), ms=110, **_sp),
    F(gaze=(-1, 1), mouth="flat", arms="apps_calc", extras=CALC + _digits(3), track=False, ms=500),
    F(mouth="flat", extras=_tap(12, 3), ms=220, **_sp), F(extras=CALC, ms=400, **_sp),
    F(extras=_tap(16, 1), ms=200, **_sp), F(extras=CALC + _digits(1), ms=150, **_sp),
    F(extras=_tap(14, 2), ms=200, **_sp), F(mouth="smile", extras=CALC + _digits(2), ms=600, **_sp),
    F(eyes="blink", mouth="smile", extras=CALC + _digits(2), ms=110, **_sp), F(extras=CALC + _digits(2), ms=300, **_sp))
CALC_IN = (
    F(gaze=(0, 1), extras=CALC_LOW, track=False, ms=350),
    F(gaze=(0, 1), arms="hold_front", extras=CALC_LOW, track=False, ms=120),
    F(eyes="wide", extras=CALC, ms=300, **_sp))


# -- explorer: digging a hole with a shovel -------------------------------------
HOLE = tuple((18, c, "B") for c in range(24, 28))
HOLE_DEEP = HOLE + ((17, 25, "B"), (17, 26, "B"))
PILE = ((17, 22, "V"), (17, 23, "V"), (16, 23, "V"))
SHOVEL_UP = _x((12, 20), (12, 21)) + ((11, 22, "V"), (10, 23, "V"), (9, 24, "V")) + _cells(("MM", "MM"), 8, 25, "M")
SHOVEL_MID = _x((13, 20), (13, 21)) + ((13, 22, "V"), (14, 23, "V")) + _cells(("MM", "MM"), 14, 24, "M")
SHOVEL_DOWN = _x((14, 21), (14, 22)) + ((15, 23, "V"), (16, 24, "V")) + _cells(("MM", "MM"), 16, 25, "M")
SHOVEL_STAND = tuple((r, 25, "V") for r in range(12, 16)) + _cells(("MM", "MM"), 16, 25, "M")
DUST_R = ((15, 27, "Q"), (17, 24, "Q"), (16, 27, "Q"))
GRAB = _x((12, 20), (12, 21), (12, 22), (12, 23), (12, 24))
_dg = dict(track=False)
_DIG = (
    F(gaze=(1, 1), extras=SHOVEL_MID + HOLE + PILE, ms=110, **_dg),
    F(body="squash", gaze=(1, 0), mouth="flat", extras=SHOVEL_DOWN + HOLE + PILE + DUST_R, ms=160, **_dg),
    F(body="squash", gaze=(1, 0), extras=SHOVEL_DOWN + HOLE + PILE, ms=200, **_dg),
    F(gaze=(1, 1), extras=SHOVEL_MID + HOLE + PILE, ms=110, **_dg))
DIG = (F(gaze=(1, 0), extras=SHOVEL_UP + HOLE + PILE, ms=450, **_dg),) + _DIG + (
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=500, **_dg),
    F(gaze=(1, 1), eyes="blink", extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=110, **_dg),
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=400, **_dg)) + _DIG + (
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=600, **_dg),)
DIG_REST = (
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=800, **_dg),
    F(gaze=(1, 1), eyes="blink", extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=110, **_dg),
    F(gaze=(1, 1), mouth="o", extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=600, **_dg),
    F(gaze=(1, 0), mouth="flat", extras=SHOVEL_UP + HOLE_DEEP + PILE + sprites.SWEAT_L, ms=700, **_dg),
    F(gaze=(1, 1), eyes="happy", mouth="smile", extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=600, **_dg),
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=400, **_dg))
DIG_FAST = (F(gaze=(1, 0), extras=SHOVEL_UP + HOLE + PILE, ms=300, **_dg),) + _DIG * 3 + (
    F(gaze=(1, 1), mouth="flat", extras=SHOVEL_UP + HOLE_DEEP + PILE + sprites.SWEAT_L, ms=700, **_dg),
    F(gaze=(1, 1), eyes="blink", mouth="flat", extras=SHOVEL_UP + HOLE_DEEP + PILE + sprites.SWEAT_L, ms=110, **_dg),
    F(gaze=(1, 1), extras=SHOVEL_UP + HOLE_DEEP + PILE, ms=400, **_dg))
DIG_IN = (
    F(gaze=(1, 0), extras=SHOVEL_STAND, track=False, ms=350),
    F(gaze=(1, 0), extras=SHOVEL_STAND + GRAB, track=False, ms=200),
    F(gaze=(1, 0), extras=SHOVEL_UP, track=False, ms=300))


# -- mail: an envelope held with both hands ------------------------------------
_ENV = ("WWWWWW", "WNWWNW", "WWNNWW", "WWWWWW")      # dark flap lines, or it reads as a face mask
ENV_UP = _art(_ENV, 12, 11) + _x((13, 10), (13, 17), (14, 11), (14, 16))       # held up under the eyes
ENV_LOW = _art(_ENV, 14, 11) + _x((14, 10), (14, 17), (16, 11), (16, 16))      # lowered, mouth visible
ENV_HI = _art(_ENV, 6, 21) + _x((12, 20), (11, 20), (10, 21))                  # waved in the right hand
ENV_LO = _art(_ENV, 8, 21) + _x((13, 20), (12, 21))
ENV_FALL_A = _art(_ENV, 1, 11)
ENV_FALL_B = _art(_ENV, 5, 11)      # just above the wide eyes
_ml = dict(extras=ENV_UP, track=False)
MAIL_READ = (
    F(gaze=(-1, 0), ms=450, **_ml), F(gaze=(0, 0), ms=450, **_ml), F(gaze=(1, 0), ms=450, **_ml),
    F(gaze=(-1, 0), ms=400, **_ml), F(gaze=(0, 0), eyes="blink", ms=110, **_ml), F(gaze=(1, 0), ms=400, **_ml),
    F(eyes="happy", mouth="smile", extras=ENV_LOW, track=False, ms=700),
    F(eyes="happy", mouth="smile", cheeks=True, extras=ENV_LOW, track=False, ms=500),
    F(mouth="smile", extras=ENV_LOW, track=False, ms=300))
MAIL_SURPRISE = (
    F(gaze=(-1, 0), ms=450, **_ml), F(gaze=(0, 0), ms=450, **_ml), F(gaze=(1, 0), ms=300, **_ml),
    F(eyes="wide", mouth="o", extras=ENV_LOW, track=False, ms=600),
    F(eyes="blink", mouth="o", extras=ENV_LOW, track=False, ms=110),
    F(eyes="wide", mouth="o", gaze=(0, 0), extras=ENV_LOW, track=False, ms=400),
    F(mouth="smile", extras=ENV_LOW, track=False, ms=500))
MAIL_WAVE = (F(eyes="happy", mouth="grin", extras=ENV_HI, ms=240), F(eyes="happy", mouth="grin", extras=ENV_LO, ms=240)) * 3 + (
    F(mouth="smile", extras=ENV_LO, ms=600), F(eyes="blink", mouth="smile", extras=ENV_LO, ms=110),
    F(mouth="smile", extras=ENV_LO, ms=400))
MAIL_IN = (
    F(eyes="wide", mouth="o", gaze=(0, -1), extras=ENV_FALL_A, track=False, ms=200),
    F(eyes="wide", mouth="o", extras=ENV_FALL_B, track=False, ms=120),
    F(eyes="blink", extras=ENV_UP, track=False, ms=120),
    F(eyes="wide", gaze=(0, 0), extras=ENV_UP, track=False, ms=300))


# -- settings: a wrench on a bolt ---------------------------------------------------
WALL = tuple((r, 27, "R") for r in range(8, 17))                       # light panel edge
BOLT = WALL + _art(("NNN", "NMN", "NNN"), 11, 24)                      # dark nut; the wrench is mid grey
_JAW = ((10, 23, "M"), (10, 24, "M"), (11, 23, "M"), (13, 23, "M"), (14, 23, "M"), (14, 24, "M"))
WRENCH_A = _JAW + ((12, 23, "M"), (12, 22, "M"), (12, 21, "M")) + _x((12, 20))            # handle level
WRENCH_B = _JAW + ((12, 23, "M"), (13, 22, "M"), (14, 21, "M")) + _x((14, 20))            # handle pulled down
WRENCH_GROUND = ((17, 20, "M"), (17, 21, "M"), (17, 22, "M"), (16, 23, "M"), (17, 23, "M"), (18, 23, "M"),
                 (16, 24, "M"), (18, 24, "M"))
_st = dict(gaze=(1, 0), mouth="flat", track=False)
TURN = (F(extras=BOLT + WRENCH_A, ms=380, **_st), F(extras=BOLT + WRENCH_B, ms=380, **_st)) * 2 + (
    F(eyes="blink", extras=BOLT + WRENCH_A, ms=110, **_st),
    F(extras=BOLT + WRENCH_A + sprites.SWEAT_L, ms=500, **_st), F(extras=BOLT + WRENCH_B + sprites.SWEAT_L, ms=450, **_st),
    F(extras=BOLT + WRENCH_A, ms=400, **_st))
STUCK = (
    F(extras=BOLT + WRENCH_A, ms=600, **_st),
    F(extras=BOLT + WRENCH_B, ms=130, **_st), F(extras=BOLT + WRENCH_A, ms=130, **_st),
    F(extras=BOLT + WRENCH_B, ms=130, **_st), F(extras=BOLT + WRENCH_A, ms=130, **_st),
    F(gaze=(1, 0), mouth="frown", extras=BOLT + WRENCH_A + sprites.SWEAT_L, track=False, ms=700),
    F(gaze=(1, 0), eyes="blink", mouth="frown", extras=BOLT + WRENCH_A + sprites.SWEAT_L, track=False, ms=110),
    F(extras=BOLT + WRENCH_B + sprites.SWEAT_L, ms=500, **_st), F(extras=BOLT + WRENCH_A, ms=400, **_st))
TIGHT = (
    F(extras=BOLT + WRENCH_A, ms=400, **_st), F(extras=BOLT + WRENCH_B, ms=400, **_st),
    F(gaze=(1, 0), eyes="happy", mouth="smile", extras=BOLT + WRENCH_A + ((9, 25, "S"), (10, 26, "S")), track=False, ms=600),
    F(gaze=(1, 0), mouth="smile", extras=BOLT + WRENCH_A, track=False, ms=500),
    F(gaze=(1, 0), eyes="blink", mouth="smile", extras=BOLT + WRENCH_A, track=False, ms=110),
    F(extras=BOLT + WRENCH_A, ms=400, **_st))
SET_IN = (
    F(gaze=(1, 1), extras=BOLT + WRENCH_GROUND, track=False, ms=350),
    F(gaze=(1, 1), arms="reach_a", extras=BOLT + WRENCH_GROUND, track=False, ms=200),
    F(extras=BOLT + WRENCH_A, ms=300, **_st))


# -- claude: a salute, then a wave -----------------------------------------------
_sl = dict(gaze=(0, -1), arms="apps_salute", mouth="smile", track=False)
SALUTE = (
    F(ms=1100, **_sl), F(eyes="blink", ms=110, **_sl), F(ms=600, **_sl),
    F(gaze=(0, 0), mouth="smile", track=False, ms=400), F(mouth="smile", ms=700),
    F(eyes="blink", mouth="smile", ms=110), F(mouth="smile", ms=400))
WAVE_HI = (F(arms="wave_a", eyes="happy", mouth="smile", ms=280), F(arms="wave_b", eyes="happy", mouth="smile", ms=280)) * 2 + (
    F(eyes="happy", mouth="smile", cheeks=True, ms=600), F(mouth="smile", ms=500), F(eyes="blink", mouth="smile", ms=110),
    F(mouth="smile", ms=400))
ATTENTIVE = (
    F(mouth="smile", ms=1600), F(eyes="blink", mouth="smile", ms=120), F(mouth="smile", ms=300),
    F(gaze=(0, -1), mouth="smile", track=False, ms=600), F(eyes="happy", mouth="smile", ms=500))
CLAUDE_IN = (
    F(body="stretch", eyes="wide", mouth="o", ms=180), F(eyes="wide", mouth="o", ms=220),
    F(eyes="happy", ms=300, **_sl))


SCENES = {
    "coding": sprites.State(loops=(CODE_WATCH, CODE_SIP, CODE_NICE), weights=(5, 2, 2), entry=CODE_IN),
    "reading": sprites.State(loops=(READ_SCAN, READ_TURN, READ_CHUCKLE), weights=(5, 3, 1), entry=READ_IN),
    "chatting": sprites.State(loops=(CHAT_SCROLL, CHAT_TYPE, CHAT_MSG), weights=(5, 2, 2), entry=CHAT_IN),
    "creative": sprites.State(loops=(PAINT, ADMIRE), weights=(4, 2), entry=CREATE_IN),
    "spreadsheet": sprites.State(loops=(CALC_SUM, CALC_CHECK), weights=(4, 2), entry=CALC_IN),
    "explorer": sprites.State(loops=(DIG, DIG_REST, DIG_FAST), weights=(5, 2, 1), entry=DIG_IN),
    "mail": sprites.State(loops=(MAIL_READ, MAIL_SURPRISE, MAIL_WAVE), weights=(5, 2, 2), entry=MAIL_IN),
    "settings": sprites.State(loops=(TURN, STUCK, TIGHT), weights=(5, 2, 2), entry=SET_IN),
    "claude": sprites.State(loops=(SALUTE, WAVE_HI, ATTENTIVE), weights=(4, 3, 3), entry=CLAUDE_IN),
}
