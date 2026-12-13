"""Holiday hats and lines: what to wear on which day, placed on whatever body shape is showing."""
from __future__ import annotations

from datetime import date, timedelta

from . import sprites
from .sprites import _art

# Hats are drawn relative to the body: the bottom row sits on the body's top row, centred on the head.
HATS: dict[str, tuple[str, ...]] = {
    "santa": (
        "...........WW.",
        ".......PPPPWW.",
        ".....PPPPPP...",
        "....PPPPPPP...",
        "...PPPPPPPP...",
        ".WWWWWWWWWWWW.",
    ),
    "party": (
        "......H.......",
        "......SS......",
        ".....SZZS.....",
        ".....SSSS.....",
        "....SZZZZS....",
        "....SSSSSS....",
    ),
    "witch": (
        "......NN......",
        ".....NNN......",
        ".....NNNN.....",
        "....NNNNN.....",
        "....NSSNNN....",
        "NNNNNNNNNNNNNN",
    ),
    "crown": (
        "..............",
        "..S....S....S.",
        "..SS...S...SS.",
        "..SSSSSSSSSSS.",
        "..SSSSSSSSSSS.",
        "..SSSSSSSSSSS.",
    ),
    "mijter": (
        "......PP......",
        ".....PSSP.....",
        "....PSSSSP....",
        "....PPSSPP....",
        "...PPPSSPPP...",
        "...PPPPPPPP...",
    ),
    "bunny": (
        "..WW......WW..",
        "..WHW....WHW..",
        "..WHW....WHW..",
        "..WHW....WHW..",
        "..WWW....WWW..",
        "...WW....WW...",
    ),
}

# scenes that already wear something on the head: no hat on top of it
HATLESS_SCENES = {"night", "music", "meeting", "creative"}


def _easter(year: int) -> date:
    """Easter Sunday (Gregorian, Anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def today_holiday(today: date, birthday: str = "") -> tuple[str | None, str | None, str | None]:
    """(holiday name, hat name, greeting line) for a date; the greeting only on the day itself."""
    m, d = today.month, today.day
    if birthday:
        try:
            bm, bd = (int(x) for x in birthday.split("-"))
            if (m, d) == (bm, bd):
                return "birthday", "party", "Happy birthday! Cake first, tasks later."
        except ValueError:
            pass
    if (m, d) == (12, 5):
        return "sinterklaas", "mijter", "Sinterklaas evening! Been good this year?"
    if m == 12 and 15 <= d <= 26:
        line = "Merry Christmas!" if d in (25, 26) else ("Christmas Eve. Cosy." if d == 24 else None)
        return "christmas", "santa", line
    if (m, d) == (12, 31):
        return "newyear", "party", "Last day of the year. Make it count."
    if (m, d) == (1, 1):
        return "newyear", "party", "Happy New Year!"
    if (m, d) == (10, 31):
        return "halloween", "witch", "Boo."
    if (m, d) == (4, 27):
        return "kingsday", "crown", "Happy King's Day!"
    if (m, d) == (2, 14):
        return "valentine", None, "Happy Valentine's. You have me, at least."
    easter = _easter(today.year)
    if today in (easter, easter + timedelta(days=1)):
        return "easter", "bunny", "Happy Easter. No eggs in the taskbar, I checked."
    return None, None, None


def hat_cells(hat: str, frame: sprites.Frame) -> tuple:
    """The hat's cells for this frame, sitting on the body's head wherever the body is."""
    art = HATS.get(hat)
    if not art:
        return ()
    top, left, _shape, _h, w = sprites._layout(frame)
    hw, hh = len(art[0]), len(art)
    return _art(art, top - hh + 1, left + w // 2 - hw // 2)


def holiday_extras(name: str | None) -> tuple:
    """Extras that float next to the body on a holiday without a hat (a heart on Valentine's)."""
    return sprites.HEART_A if name == "valentine" else ()
