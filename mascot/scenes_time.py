"""Scenes for the time of day and the laptop's power: idle loops with props.

Canvas coordinates as in sprites.py: the resting body sits at rows 6-17,
cols 7-20 (eyes rows 10-11, mouth rows 13-14, feet rows 16-17, shadow row 18).
Props live in cols 0-6 and 21-27, or in front of the body: extras are painted
after the body, so a cell there reads as something held in front of it.
The main app merges PALETTE and ARMS into sprites before playing SCENES.
"""
from PySide6.QtGui import QColor

from . import sprites
from .sprites import F, _art, _cells

PALETTE = {
    "j": QColor("#8EB0E0"),   # nightcap shade (darker light blue)
    "k": QColor("#EFD28C"),   # bread
    "l": QColor("#C98A3E"),   # tea
}

ARMS = {
    # morning: the right arm holds the mug at the side / at the mouth
    "time_mug_down": ((7, 13), (7, 14), (8, 14)),
    "time_mug_up": ((7, 11), (8, 9)),
    # lunch: both arms go down to the hands on the sandwich (the hands are extras)
    "time_sand_a": ((7, 2), (7, 11)),
    "time_sand_d": ((7, 2), (7, 11), (8, 3), (8, 4), (8, 9), (8, 10)),
}


# -- shared props --------------------------------------------------------------

def _mug(top: int, left: int, drink: str) -> tuple:
    """A 4x4 white mug with the drink showing in the rim and a handle on the right."""
    return _art(("W" + drink + drink + "W", "WWWW", "WWWW", "WWWW"), top, left) + (
        (top + 1, left + 4, "W"), (top + 2, left + 5, "W"), (top + 3, left + 4, "W"))


def _steam(top: int, left: int) -> tuple:
    """Two phases of steam rising from a mug whose rim is at (top, left)."""
    return (((top - 1, left + 1, "Q"), (top - 2, left + 2, "Q"), (top - 3, left + 1, "Q")),
            ((top - 1, left + 2, "Q"), (top - 2, left + 1, "Q"), (top - 3, left + 2, "Q")))


# -- night: nightcap and a candle ---------------------------------------------------

_CAP = (
    "........Zj...",
    "......ZZZjWW.",
    "....ZZZZZjWW.",
    "..ZZZZZZZj...",
    ".ZZZZZZZZj...",
    "WWWWWWWWWW...",
)
CAP = _art(_CAP, 1, 9)          # brim on the head's top outline (row 6), pompom drooping right
CAP_UP = _art(_CAP, 0, 9)       # one row higher: about to land

CANDLE = _cells(("MMMMM",), 17, 22, "M") + _cells(("WWW", "WWW", "WWW", "WWW"), 13, 23, "W") + ((12, 24, "X"),)
FLAME_A = ((11, 24, "S"), (10, 24, "S"), (9, 24, "P"))
FLAME_B = ((11, 24, "S"), (10, 24, "S"), (10, 25, "S"), (9, 25, "P"))
FLAME_C = ((11, 24, "S"), (10, 23, "P"), (10, 24, "S"))
_NA, _NB, _NC = (CAP + CANDLE + f for f in (FLAME_A, FLAME_B, FLAME_C))

NIGHT_REST = (F(extras=_NA, ms=600), F(extras=_NB, ms=500), F(extras=_NA, ms=400),
              F(eyes="blink", extras=_NC, ms=260), F(extras=_NA, ms=700), F(extras=_NB, ms=500),
              F(eyes="blink", extras=_NA, ms=220), F(extras=_NC, ms=500))
NIGHT_YAWN = (F(extras=_NA, ms=500), F(eyes="blink", mouth="yawn", extras=_NB, ms=900),
              F(eyes="blink", mouth="yawn", extras=_NC, ms=500), F(eyes="blink", extras=_NA, ms=200),
              F(mouth="flat", extras=_NB, ms=500), F(extras=_NA, ms=400))
NIGHT_DROWSY = (F(extras=_NA, ms=500), F(eyes="blink", extras=_NB, ms=900), F(extras=_NA, ms=250),
                F(eyes="blink", extras=_NC, ms=900), F(eyes="blink", extras=_NA, ms=600), F(extras=_NB, ms=600))
NIGHT_ENTRY = (F(eyes="wide", gaze=(0, -1), track=False, extras=CAP_UP + CANDLE + FLAME_A, ms=150),
               F(eyes="blink", extras=_NB, ms=140), F(mouth="smile", extras=_NA, ms=450))


# -- morning: a coffee mug, sips and a stretch ---------------------------------------

MUG_GROUND = _mug(14, 22, "V")
MUG_DOWN = _mug(12, 22, "V")
MUG_MID = _mug(12, 17, "V") + ((14, 19, "X"), (14, 20, "X"))      # fingers around the mug
MUG_UP = _mug(12, 12, "V") + ((14, 15, "X"),)
STEAM_G_A, STEAM_G_B = _steam(14, 22)
STEAM_A, STEAM_B = _steam(12, 22)
_dn = dict(arms="time_mug_down")
_MA, _MB = MUG_DOWN + STEAM_A, MUG_DOWN + STEAM_B
_GA, _GB = MUG_GROUND + STEAM_G_A, MUG_GROUND + STEAM_G_B

MORNING_HOLD = (F(extras=_MA, ms=600, **_dn), F(extras=_MB, ms=600, **_dn),
                F(eyes="blink", extras=_MA, ms=110, **_dn), F(extras=_MB, ms=500, **_dn),
                F(gaze=(1, 1), track=False, extras=_MA, ms=600, **_dn),
                F(gaze=(1, 1), track=False, eyes="blink", extras=_MB, ms=110, **_dn),
                F(mouth="smile", extras=_MA, ms=700, **_dn))
MORNING_SIP = (F(extras=_MA, ms=400, **_dn), F(eyes="blink", extras=MUG_MID, ms=120),
               F(eyes="happy", arms="time_mug_up", extras=MUG_UP, ms=900),
               F(eyes="happy", cheeks=True, arms="time_mug_up", extras=MUG_UP, ms=500),
               F(extras=MUG_MID, ms=120),
               F(eyes="happy", mouth="smile", cheeks=True, extras=_MB, ms=700, **_dn),
               F(mouth="smile", extras=_MA, ms=500, **_dn))
MORNING_STRETCH = (F(extras=_MA, ms=500, **_dn),
                   F(arms="reach_b", gaze=(1, 1), track=False, extras=_GA, ms=250),
                   F(extras=_GB, ms=300),
                   F(body="stretch", eyes="blink", arms="up_stretch", mouth="yawn", extras=_GA, ms=800),
                   F(eyes="blink", extras=_GB, ms=150), F(extras=_GA, ms=300),
                   F(arms="reach_b", gaze=(1, 1), track=False, extras=_GB, ms=250),
                   F(mouth="smile", extras=_MA, ms=500, **_dn))
MORNING_ENTRY = (F(gaze=(1, 1), track=False, extras=_GA, ms=400),
                 F(arms="reach_b", gaze=(1, 1), track=False, extras=_GB, ms=300),
                 F(mouth="smile", extras=_MA, ms=400, **_dn))


# -- lunch: a sandwich, eaten in three bites ----------------------------------------
# The body floats one row up (dy=-1) so the mouth (rows 12-13) stays clear of the
# sandwich held in front of the belly at rows 14-17.

def _sandwich(c0: int, c1: int) -> tuple:
    """Bread with a brown crust, lettuce and tomato at cols c0..c1, a hand gripping each end."""
    w = c1 - c0 + 1
    bread = ("V" + "k" * (w - 2) + "V") if w > 2 else "k" * w
    hands = tuple((r, c, "X") for r in (14, 15, 16) for c in (c0 - 1, c1 + 1))
    return _art((bread, "C" * w, "P" * w, bread), 14, c0) + hands


SAND_FULL, SAND_BITTEN, SAND_LAST = _sandwich(9, 18), _sandwich(11, 16), _sandwich(13, 14)
_sf = dict(dy=-1, arms="time_sand_a", extras=SAND_FULL)
_sb = dict(dy=-1, arms="time_sand_a", extras=SAND_BITTEN)
_sl = dict(dy=-1, arms="time_sand_d", extras=SAND_LAST)
_yum = dict(body="squash", eyes="happy", cheeks=True)

LUNCH_MUNCH = (F(ms=300, **_sf), F(mouth="o", ms=350, **_sf),
               F(ms=200, **_sb), F(mouth="flat", ms=200, **_sb), F(ms=200, **_sb), F(mouth="o", ms=300, **_sb),
               F(ms=200, **_sl), F(mouth="flat", ms=200, **_sl), F(eyes="blink", ms=150, **_sl), F(mouth="o", ms=300, **_sl),
               F(body="squash", eyes="blink", ms=250), F(mouth="flat", ms=250, **_yum), F(mouth="smile", ms=700, **_yum))
LUNCH_ADMIRE = (F(gaze=(0, 1), track=False, ms=700, **_sf), F(gaze=(0, 1), track=False, eyes="blink", ms=110, **_sf),
                F(gaze=(0, 1), track=False, mouth="smile", ms=600, **_sf),
                F(eyes="happy", mouth="smile", cheeks=True, ms=800, **_sf), F(mouth="smile", ms=400, **_sf))
LUNCH_ENTRY = (F(eyes="wide", mouth="o", ms=200), F(eyes="wide", mouth="o", ms=350, **_sf),
               F(eyes="happy", mouth="smile", cheeks=True, ms=400, **_sf))


# -- evening: tea on the ground, slippers, slow blinks ---------------------------------

TEA = _mug(14, 22, "l")
TEA_A, TEA_B = (TEA + s for s in _steam(14, 22))
SLIPPERS = tuple((17, c, "H") for c in (10, 11, 12, 15, 16, 17))
_EA, _EB = SLIPPERS + TEA_A, SLIPPERS + TEA_B
_ev = dict(mouth="smile")

EVENING_REST = (F(extras=_EA, ms=800, **_ev), F(extras=_EB, ms=800, **_ev), F(eyes="blink", extras=_EA, ms=160, **_ev),
                F(extras=_EB, ms=700, **_ev), F(extras=_EA, ms=600, **_ev), F(eyes="blink", extras=_EB, ms=140, **_ev),
                F(extras=_EA, ms=500, **_ev))
EVENING_DOZE = (F(extras=_EA, ms=600, **_ev), F(eyes="happy", cheeks=True, extras=_EB, ms=900, **_ev),
                F(eyes="blink", extras=_EA, ms=900, **_ev), F(eyes="blink", extras=_EB, ms=300, **_ev), F(extras=_EA, ms=300, **_ev),
                F(eyes="blink", extras=_EA, ms=130, **_ev), F(extras=_EB, ms=500, **_ev))
EVENING_STRETCH = (F(extras=_EA, ms=700, **_ev),
                   F(body="stretch", eyes="blink", arms="up_stretch", extras=_EB, ms=700, **_ev),
                   F(body="stretch", eyes="blink", arms="up_stretch", mouth="yawn", extras=_EA, ms=500),
                   F(eyes="blink", extras=_EB, ms=200, **_ev), F(eyes="happy", cheeks=True, extras=_EA, ms=800, **_ev),
                   F(extras=_EB, ms=400, **_ev))
EVENING_ENTRY = (F(body="walk_a", gaze=(0, 1), track=False, extras=_EA, ms=250),
                 F(body="walk_b", gaze=(0, 1), track=False, extras=_EB, ms=250),
                 F(body="walk_a", gaze=(0, 1), track=False, extras=_EA, ms=200),
                 F(eyes="happy", gaze=(0, 1), track=False, extras=_EB, ms=500, **_ev))


# -- power: plugged in / battery low ----------------------------------------------------

BOLT = _cells((".SS", "SS.", "SSS", ".S.", "S.."), 8, 22, "S")
_ch = dict(eyes="happy", mouth="smile", cheeks=True)
CHARGE = (F(extras=BOLT, dx=-1, ms=220, **_ch), F(dx=1, ms=220, **_ch)) * 3 + (
    F(eyes="happy", mouth="grin", cheeks=True, extras=BOLT, ms=600),
    F(eyes="happy", mouth="grin", cheeks=True, ms=300),
    F(eyes="happy", mouth="grin", cheeks=True, extras=BOLT, ms=500))
CHARGE_ENTRY = (F(eyes="wide", mouth="o", gaze=(1, 0), track=False, extras=BOLT, ms=200),)

_BAT = (".MM.", "MMMM", "MBBM", "MBBM", "MBBM", "MPPM", "MMMM")
BAT_ON = _art(_BAT, 7, 22)                                   # one red bar left
BAT_OFF = _art(_BAT[:5] + ("MBBM", "MMMM"), 7, 22)           # the bar blinks off
_lb = dict(gaze=(1, 0), track=False)
LOWBAT = (F(mouth="frown", extras=BAT_ON + sprites.SWEAT_L, ms=700, **_lb),
          F(mouth="frown", eyes="blink", extras=BAT_OFF + sprites.SWEAT_L, ms=110, **_lb),
          F(mouth="frown", extras=BAT_ON, ms=500, **_lb),
          F(mouth="wavy", extras=BAT_OFF + sprites.SWEAT_L, ms=400, **_lb),
          F(mouth="wavy", dx=-1, extras=BAT_ON + sprites.SWEAT_L, ms=80, **_lb),
          F(mouth="wavy", dx=1, extras=BAT_ON + sprites.SWEAT_L, ms=80, **_lb),
          F(mouth="wavy", extras=BAT_OFF + sprites.SWEAT_L, ms=400, **_lb),
          F(mouth="frown", extras=BAT_ON, ms=600, **_lb))
LOWBAT_ENTRY = (F(eyes="wide", mouth="o", extras=BAT_ON, ms=300, **_lb),
                F(eyes="wide", mouth="o", extras=BAT_ON + sprites.SWEAT_L, ms=250, **_lb))


SCENES = {
    "night": sprites.State(loops=(NIGHT_REST, NIGHT_YAWN, NIGHT_DROWSY), weights=(4, 1, 2), entry=NIGHT_ENTRY),
    "morning": sprites.State(loops=(MORNING_HOLD, MORNING_SIP, MORNING_STRETCH), weights=(4, 2, 1), entry=MORNING_ENTRY),
    "lunch": sprites.State(loops=(LUNCH_MUNCH, LUNCH_ADMIRE), weights=(3, 1), entry=LUNCH_ENTRY),
    "evening": sprites.State(loops=(EVENING_REST, EVENING_DOZE, EVENING_STRETCH), weights=(4, 2, 1), entry=EVENING_ENTRY),
    "charging": sprites.State(loops=(CHARGE,), entry=CHARGE_ENTRY),
    "lowbattery": sprites.State(loops=(LOWBAT,), entry=LOWBAT_ENTRY),
}
