"""The mascot's personality: what it says and does about the world around it.

Pure glue between the window and the system watcher. It greets you when you
come back after being away, falls asleep when you are, moves to your other
monitor when a fullscreen window takes its own (or hides if there is none),
glances at the window you switch to, picks a scene for what you are doing
(headphones for music, a controller for games, glasses and coffee for code,
a nightcap at night…), cheers when a game starts, worries about the battery,
offers text you copied and spots error messages in it, dashes somewhere else
along the taskbar now and then (never while you watch, play or are in a call),
types along with you, suggests a stretch after an hour, and drops the odd
remark. Everything here is optional and switched by the settings file.
"""
from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from datetime import date, datetime

from PySide6.QtCore import QObject, QRect, QTimer
from PySide6.QtGui import QGuiApplication

from . import config, holidays, system
from .hotkey import DEFAULT as DEFAULT_HOTKEY, key_name
from .services import ServiceWatcher

log = logging.getLogger(__name__)

OWN_EXES = {"pythonw.exe", "python.exe"}
BROWSERS = ("chrome", "opera", "firefox", "msedge", "brave", "vivaldi", "zen", "librewolf", "arc")

# In the lines below {key} is the hotkey in a sentence ("the Copilot key", "⌃⌥C"), {Key} the same at the start
# of one, {bar} the taskbar or the Dock, {cwd} the folder tasks start in. Buddy._t() fills them in.

# app name prefix -> what the mascot says when that game comes to the front
GAME_LINES = {
    "robloxplayerbeta": "Roblox! Try not to get banned.",
    "robloxstudio": "Studio time. Need a script? {Key}.",
    "gta": "GTA 6. Finally. Go.",
    "helldivers": "For Super Earth! o7",
    "eso64": "Tank up. Taunt everything.",
    "wow": "Azeroth awaits. Don't forget to eat.",
    "ffxiv": "Eorzea? Say hi to the catboys.",
    "minecraft": "Diamonds are at Y = -59. You're welcome.",
    "cs2": "Rush B. Don't stop.",
    "valorant": "Headshots only. No pressure.",
    "fortnite": "Build. Edit. Cry. Repeat.",
    "league": "Mid or feed?",
    "rocketleague": "What a save!",
    "eldenring": "Try finger, but hole.",
    "overwatch": "Payload's not going to push itself.",
    "r5apex": "Drop hot. Regret it.",
    "steam": None,                     # the launcher is not a game
}

APP_LINES = {
    "code": "VS Code. I can edit too, you know.",
    "devenv": "Visual Studio. The big one. Respect.",
    "obsidian": "Vault time. I read your notes when you ask me things.",
    "blender": "Blender. Press N. Everyone forgets N.",
    "discord": "Discord. Tell them the mascot says hi.",
}

# what the person is doing, from the app in front: scene name -> name prefixes (exe names without ".exe")
SCENE_EXES = (
    ("watching", ("vlc", "mpc-hc", "mpc-be", "mpv", "kodi", "jellyfinmediaplayer", "potplayer", "wmplayer", "video.ui", "netflix")),
    ("meeting", ("zoom", "ms-teams", "msteams")),
    ("chatting", ("discord", "whatsapp", "telegram", "signal", "slack", "teams", "messenger")),
    ("coding", ("code", "devenv", "windowsterminal", "pycharm", "idea", "rider", "clion", "webstorm", "sublime_text",
                "notepad++", "cursor", "vim", "nvim", "neovide", "godot", "unity", "powershell", "cmd", "conhost")),
    ("reading", ("acrord", "acrobat", "sumatrapdf", "foxit", "obsidian", "notion", "winword", "onenote", "kindle",
                 "calibre", "logseq", "notepad")),
    ("creative", ("blender", "photoshop", "gimp", "premiere", "afterfx", "resolve", "krita", "paintdotnet", "figma",
                  "affinity", "inkscape", "audacity", "aseprite", "clipstudio", "lightroom", "davinci")),
    ("spreadsheet", ("excel", "scalc")),
    ("mail", ("outlook", "thunderbird", "olk")),
    ("settings", ("systemsettings", "taskmgr", "regedit", "control", "mmc", "devmgmt", "perfmon")),
    ("explorer", ("explorer",)),
    ("claude", ("claude",)),
)
# in a browser the page title says what it is; order matters (music before watching)
TITLE_SCENES = (
    ("music", ("youtube music", "soundcloud", "spotify", "deezer", "tidal", "bandcamp")),
    ("watching", ("youtube", "netflix", "twitch", "jellyfin", "disney+", "prime video", "hbo", "videoland", "npo start",
                  "vimeo", "plex", "crunchyroll", "kick.com", "tiktok", "dailymotion", "watch ", "episode", "anime",
                  "stream", " online")),
    ("meeting", ("google meet", "meet -", "teams call", "zoom meeting", "| teams")),
    ("mail", ("gmail", "outlook", "proton mail", "mail -", "inbox")),
    ("coding", ("github", "stack overflow", "localhost", "gitlab", "codepen", "jsfiddle")),
    ("spreadsheet", ("google sheets", "- sheets", "excel")),
    ("reading", ("wikipedia", ".pdf", "docs.google", "medium", "reddit", "wiki", "documentation", "readme")),
)

if system.NAME == "mac":
    # There the name is the app's own, lower-case and without spaces: "Google Chrome" -> "googlechrome".
    BROWSERS += ("googlechrome", "safari", "microsoftedge", "chromium", "duckduckgo", "orion")
    _MAC_SCENES = {
        "watching": ("quicktimeplayer", "tv", "iina", "infuse", "plex", "elmediaplayer"),
        "meeting": ("microsoftteams", "facetime", "webex"),
        "chatting": ("messages",),
        "coding": ("terminal", "iterm", "warp", "ghostty", "kitty", "alacritty", "wezterm", "xcode", "zed", "nova",
                   "textmate", "bbedit", "intellij", "androidstudio", "sublimetext"),
        "reading": ("preview", "books", "notes", "pages", "microsoftword", "adobeacrobat", "textedit", "skim"),
        "creative": ("finalcut", "logicpro", "garageband", "pixelmator", "adobe", "sketch", "procreate", "imovie",
                     "keynote", "photos"),
        "spreadsheet": ("numbers", "microsoftexcel"),
        "mail": ("mail", "microsoftoutlook", "spark", "mimestream"),
        "settings": ("systempreferences", "activitymonitor", "console", "diskutility"),
        "explorer": ("finder",),
        "music": ("music",),
    }
    SCENE_EXES = tuple((sc, prefixes + _MAC_SCENES.pop(sc, ())) for sc, prefixes in SCENE_EXES) + tuple(_MAC_SCENES.items())
    GAME_LINES["roblox"] = GAME_LINES["robloxplayerbeta"]      # one app there, "Roblox"; Studio is "RobloxStudio"
    GAME_LINES["counter-strike"] = GAME_LINES["cs2"]
    APP_LINES["xcode"] = "Xcode. May your build succeed on the first try."

TIPS = (
    "{Key}. Any time.",
    "Drop a file on me and I'll look at it.",
    "Hold {key} and I'll get out of your way.",
    "Right-click me. I have a menu. I'm fancy.",
    "I run tasks in {cwd} unless you say otherwise.",
    "Copy something, then ask me about it. I'll offer it.",
    "Press ↑ in my bubble to reuse a question.",
    "'Allow everything for this task' saves clicks on long jobs.",
    "Follow up keeps the same session. I remember.",
    "Open in app hands the task to the big Claude window.",
    "Pet me. Go on.",
    "I blink. That's a feature, not a bug.",
    "Put a video on. I'll bring popcorn.",
    "I walk around when you're not looking. Don't tell anyone.",
    "Copy an error message and I'll offer to look at it.",
)

ATTENTION = {"watching", "gaming", "meeting"}      # scenes where it keeps still and quiet

ERROR_RE = re.compile(
    r"(?i)\b(traceback|exception|error|errno|fatal|panic|segfault|stack ?trace|unhandled|cannot find|not found|"
    r"undefined|null ?reference|nullpointer|exit code \d+|0x[0-9a-f]{8}|syntaxerror|typeerror|keyerror|"
    r"modulenotfounderror|permission denied|access is denied|failed to|could not)\b")


MISSED_PATH = os.path.join(config.DATA_DIR, "missed.json")


def _load_missed() -> list[dict]:
    try:
        with open(MISSED_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return [m for m in data if isinstance(m, dict) and "text" in m] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_missed(items: list[dict]) -> None:
    try:
        if items:
            os.makedirs(config.DATA_DIR, exist_ok=True)
            with open(MISSED_PATH, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=1)
        elif os.path.exists(MISSED_PATH):
            os.remove(MISSED_PATH)
    except OSError:
        log.warning("could not save the missed results", exc_info=True)


def _hour_line(hour: int) -> str | None:
    if 0 <= hour < 5:
        return f"It's {datetime.now():%H:%M}. Sleep is a feature too."
    if 5 <= hour < 9:
        return "Morning. Coffee first, tasks second."
    if 12 <= hour < 14:
        return "Lunch? I'll keep the {bar} warm."
    if 22 <= hour < 24:
        return "Getting late. I don't mind, I'm nocturnal."
    return None


def _time_scene(now: datetime) -> str | None:
    h = now.hour + now.minute / 60
    if h < 5:
        return "night"
    if 6 <= h < 9.5:
        return "morning"
    if 12 <= h < 13.5:
        return "lunch"
    if h >= 20:
        return "evening"
    return None


def _away_text(seconds: float) -> str:
    h, m = divmod(int(seconds // 60), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def _exe_name(exe: str) -> str:
    return exe[:-4] if exe.endswith(".exe") else exe


def _is_game(name: str) -> bool:
    return any(name.startswith(g) for g, line in GAME_LINES.items() if line)


class Buddy(QObject):
    def __init__(self, window, watcher, cfg: dict, parent=None):
        super().__init__(parent)
        self.window = window
        self.watcher = watcher
        self.cfg = cfg
        self._last_line: dict[str, float] = {}
        self._was_low = False
        self._fullscreen = False
        self._scene: str | None = None
        self._fg_exe = ""
        self._fg_title = ""
        self._fg_rect = QRect()
        self._media = ""
        self._windows: list[dict] = []
        self._power_scene: str | None = None
        self._active_since: float | None = time.monotonic()
        self._away = False                       # idle for a while, or asleep: results get stacked up
        self._missed: list[dict] = _load_missed()   # task results that landed while away (kept on disk)
        self._greeted_on: date | None = None
        self.services = ServiceWatcher(cfg.get("services") or [], int(cfg.get("services_interval_s") or 90), self)
        self.services.changed.connect(self._on_service)
        window.services_requested.connect(self._tell_services)

        watcher.fullscreen_changed.connect(self._on_fullscreen)
        watcher.foreground_changed.connect(self._on_foreground)
        watcher.idle_changed.connect(self._on_idle)
        watcher.battery_changed.connect(self._on_battery)
        watcher.clipboard_text.connect(self._on_clipboard)
        watcher.media_changed.connect(self._on_media)
        watcher.windows_changed.connect(self._on_windows)

        self._chatter = QTimer(self)
        self._chatter.setSingleShot(True)
        self._chatter.timeout.connect(self._remark)
        self._stroller = QTimer(self)
        self._stroller.setSingleShot(True)
        self._stroller.timeout.connect(self._wander)
        self._minute = QTimer(self)
        self._minute.setInterval(60_000)
        self._minute.timeout.connect(self._every_minute)
        self._minute.start()
        self._schedule(self._chatter, 12 * 60, 25 * 60)
        self._schedule(self._stroller, 120, 300)
        QTimer.singleShot(2500, self._hello)
        QTimer.singleShot(1500, self._first_scene)
        self._check_holiday()
        self.services.start()
        if self._missed:
            QTimer.singleShot(7000, self._report_missed)

    # -- helpers ------------------------------------------------------------------

    @staticmethod
    def _schedule(timer: QTimer, lo_s: int, hi_s: int) -> None:
        timer.start(random.randint(lo_s, hi_s) * 1000)

    def _person_active(self) -> bool:
        return self.watcher.idle_seconds() < 120

    def _free(self) -> bool:
        w = self.window
        return w.isVisible() and w.mode is None and w.state == "idle"

    def _cooled(self, key: str, seconds: float) -> bool:
        now = time.monotonic()
        if now - self._last_line.get(key, 0) < seconds:
            return False
        self._last_line[key] = now
        return True

    def _quiet_time(self) -> bool:
        """Watching, playing, a call, or a fullscreen window: keep still and say nothing."""
        return self._fullscreen or self._scene in ATTENTION

    def focus_ok(self) -> bool:
        """May a window be brought to the front now? Not over a game, a call, or a fullscreen window on this screen."""
        return not self._fullscreen and self._scene not in ("gaming", "meeting")

    def _t(self, text: str) -> str:
        """Fill in what a line calls the hotkey, the taskbar and the task folder on this machine."""
        if "{" not in text:
            return text
        spec = self.cfg.get("hotkey") or DEFAULT_HOTKEY
        cwd = os.path.abspath(os.path.expanduser(str(self.cfg.get("cwd") or "~")))
        home = os.path.expanduser("~")
        where = "your home folder" if cwd == home else os.path.relpath(cwd, home) if cwd.startswith(home + os.sep) else cwd
        return (text.replace("{key}", key_name(spec)).replace("{Key}", key_name(spec, article=False))
                .replace("{bar}", system.BAR).replace("{cwd}", where))

    # -- scenes: what the person is doing ---------------------------------------------

    def _scene_for(self, exe: str, title: str) -> str | None:
        """What a window is for, from its exe and title."""
        name = _exe_name(exe)
        if not name or exe in OWN_EXES:
            return None
        if _is_game(name):
            return "gaming"
        if name.startswith(BROWSERS):
            t = title.lower()
            return next((sc for sc, words in TITLE_SCENES if any(w in t for w in words)), None)
        if name.startswith("spotify"):           # open is not playing: only where the title names the song can we tell
            return "music" if self._media or not system.MEDIA_TITLES else None
        return next((sc for sc, prefixes in SCENE_EXES if any(name.startswith(p) for p in prefixes)), None)

    def _desired_scene(self) -> tuple[str | None, QRect | None]:
        """The scene to play and the monitor it is about (a video or game showing anywhere, not only in focus)."""
        if not self.cfg.get("scenes", True):
            return None, None
        if self._power_scene:
            return self._power_scene, None
        # Something to watch, play or attend on any monitor wins, fullscreen first, then the biggest.
        shows = [(self._scene_for(w["exe"], w["title"]), w) for w in self._windows]
        shows = [(sc, w) for sc, w in shows if sc in ATTENTION]
        if shows:
            shows.sort(key=lambda sw: (not sw[1]["fullscreen"], -sw[1]["rect"].width() * sw[1]["rect"].height()))
            return shows[0]
        scene = self._scene_for(self._fg_exe, self._fg_title)
        if scene is None and self._fullscreen:
            scene = "watching"
        if scene is None and self._media:
            scene = "music"
        return scene or _time_scene(datetime.now()), None

    def _update_scene(self) -> None:
        self._scene, about = self._desired_scene()
        mon = about["monitor"] if about else None
        self.window.watch_screen(self.window.screen_of(mon).name() if mon is not None and not mon.isEmpty() else None)
        self.window.set_scene(self._scene)

    def _on_windows(self, windows: list) -> None:
        self._windows = windows
        self._update_scene()

    def _first_scene(self) -> None:
        """The watcher only reports foreground changes, so look at what is in front at start."""
        exe, title, rect = self.watcher.foreground()
        if exe and exe not in OWN_EXES:
            self._fg_exe, self._fg_title, self._fg_rect = exe, title, rect
        self._update_scene()

    # -- reactions ------------------------------------------------------------------

    def _hello(self) -> None:
        if self._free():
            self.window.say(self._t("Hi! Tap {key} to ask me something, hold it to hide me."), 8000)

    def _on_fullscreen(self, on: bool, monitor: QRect) -> None:
        """A fullscreen window on the mascot's screen: move to another monitor, or hide if there is none."""
        self._fullscreen = on
        if self.cfg.get("hide_when_fullscreen", True):
            device = self.window.screen_of(monitor).name() if not monitor.isEmpty() else self.window.screen_name()
            if not on:
                log.info("fullscreen window gone: coming home")
                self.window.set_auto_hidden(False)
                self.window.move_to_screen(None)
                if self._missed:
                    QTimer.singleShot(2500, self._report_missed)
            elif device != self.window.screen_name():
                log.info("fullscreen window on another screen (%s): staying put", device)
            else:
                other = next((s.name() for s in QGuiApplication.screens() if s.name() != device), None)
                if other:
                    log.info("fullscreen window on my screen: moving to %s", other)
                    self.window.move_to_screen(other)
                else:
                    log.info("fullscreen window on my only screen: hiding")
                    self.window.set_auto_hidden(True)
        self._update_scene()

    def _on_foreground(self, exe: str, title: str, rect: QRect) -> None:
        if exe in OWN_EXES:
            return
        self._fg_exe, self._fg_title, self._fg_rect = exe, title, rect
        self._update_scene()
        if not self.window.isVisible():
            return
        self.window.look_at(rect.center().x(), rect.center().y())
        name = _exe_name(exe)
        for prefix, line in GAME_LINES.items():
            if line and name.startswith(prefix):
                if self._cooled("game:" + prefix, 30 * 60) and self._free():
                    self.window.play("cheer")
                    QTimer.singleShot(900, lambda: self.window.say(self._t(line)))
                return
        if not self.cfg.get("chatter", True):
            return
        for prefix, line in APP_LINES.items():
            if name.startswith(prefix) and random.random() < 0.3:
                if self._cooled("app:" + prefix, 60 * 60) and self._free():
                    self.window.say(line)
                return

    def _on_media(self, title: str) -> None:
        self._media = title
        self._update_scene()
        if (title and self._cooled("media", 20 * 60) and self._free() and self.cfg.get("chatter", True)
                and not self._quiet_time() and random.random() < 0.35):
            song = title.split(" - ", 1)
            self.window.say(f"♪ {song[1]} · {song[0]}" if len(song) == 2 else "♪ " + title, 6000)

    def _on_idle(self, away: bool, seconds: float) -> None:
        if away:
            self._active_since = None
            self._away = True
            if self.cfg.get("sleep_after_s", 300):
                self.window.set_sleeping(True)
            return
        self._active_since = time.monotonic()
        self._away = False
        self.window.set_sleeping(False)
        if self._missed:
            QTimer.singleShot(1200, self._report_missed)
            return
        if seconds < 20 * 60 or not self.cfg.get("chatter", True):
            return
        hour = datetime.now().hour
        if seconds >= 3 * 3600:
            if 4 <= hour < 11:
                text = f"Good morning! You were gone {_away_text(seconds)}. {self._t('{Key}')} when you're ready."
            else:
                text = f"Welcome back! {_away_text(seconds)} away. I napped the whole time."
        elif random.random() < 0.5:
            text = f"Oh hi. {_away_text(seconds)}. Did you get snacks?"
        else:
            return
        QTimer.singleShot(1500, lambda: self.window.say(text, 9000))

    def _on_battery(self, info: dict) -> None:
        if not self.cfg.get("watch_battery", True):
            return
        low, pct = bool(info.get("low")), info.get("percent")
        quiet = self.window.isVisible() and self.window.mode in (None, "say")
        if low and not self._was_low:
            self._power_scene = "lowbattery"
            if quiet:
                self.window.play("worry")
                self.window.say(f"Battery at {pct} %. Charger?", 9000)
        elif self._was_low and not low and info.get("plugged"):
            self._power_scene = "charging"
            QTimer.singleShot(25_000, self._end_charging)
            if quiet:
                self.window.play("twinkle")
                self.window.say("Charging. Phew.", 5000)
        elif not low:
            self._power_scene = None if self._power_scene == "lowbattery" else self._power_scene
        self._was_low = low
        self._update_scene()

    def _end_charging(self) -> None:
        if self._power_scene == "charging":
            self._power_scene = None
            self._update_scene()

    def _on_clipboard(self, text: str) -> None:
        if not self.cfg.get("watch_clipboard", True):
            return
        self.window.offer_clipboard(text)
        if (len(text) >= 20 and ERROR_RE.search(text) and self.window.isVisible()
                and self.window.mode in (None, "say") and self._cooled("error", 120)):
            self.window.play("hmm")
            self.window.say("That looks like an error. Want me to look?", 12_000, action="Ask Claude",
                            on_action=lambda: self.window.ask_about_clip("Explain this error and how to fix it."))

    def _remark(self) -> None:
        self._schedule(self._chatter, 12 * 60, 25 * 60)
        if not self.cfg.get("chatter", True) or not self._free() or not self._person_active() or self._quiet_time():
            return
        line = _hour_line(datetime.now().hour) if random.random() < 0.4 else None
        self.window.play("hmm")
        QTimer.singleShot(700, lambda: self.window.say(self._t(line or random.choice(TIPS))))

    def _wander(self) -> None:
        """Dash somewhere else along the taskbar: only when you are around but not in the middle of something."""
        self._schedule(self._stroller, 120, 300)
        idle = self.watcher.idle_seconds()
        if (self.cfg.get("stroll", True) and self._free() and 10 <= idle < 120 and not self._quiet_time()
                and self.window.on_home_screen()):
            self.window.wander()

    def _every_minute(self) -> None:
        self._update_scene()
        self._check_holiday()
        limit = int(self.cfg.get("break_after_min") or 0)
        if (limit and self._active_since is not None and time.monotonic() - self._active_since >= limit * 60
                and self._person_active() and self._free() and self.cfg.get("chatter", True) and not self._quiet_time()):
            self._active_since = time.monotonic()
            self.window.play("stretch")
            QTimer.singleShot(900, lambda: self.window.say(f"{limit} minutes nonstop. Stretch a bit?", 9000))

    # -- holidays -----------------------------------------------------------------

    def _check_holiday(self) -> None:
        if not self.cfg.get("holidays", True):
            self.window.set_holiday(None, None)
            return
        today = date.today()
        name, hat, line = holidays.today_holiday(today, str(self.cfg.get("birthday") or ""))
        self.window.set_holiday(name, hat)
        if line and self._greeted_on != today and self.cfg.get("chatter", True):
            self._greeted_on = today
            self.window.play("cheer")
            QTimer.singleShot(1200, lambda: self.window.say(line, 10000))

    # -- services -------------------------------------------------------------------

    def _on_service(self, name: str, up: bool, detail: str) -> None:
        if up:
            self.window.play("cheer")
            QTimer.singleShot(900, lambda: self.window.say(f"{name} is back up.", 8000))
            return
        self.window.play("worry")
        prompt = f"{name} seems down ({detail}). Check why and tell me what is wrong; fix it only if it is safe and obvious."
        QTimer.singleShot(900, lambda: self.window.say(f"{name} is down: {detail}.", 20000, action="Ask Claude",
                                                       on_action=lambda: self.window.ask_with(prompt)))

    def _tell_services(self) -> None:
        rows = self.services.status()
        if not rows:
            self.window.say("No services to watch. Add some under \"services\" in the settings.", 9000)
            return
        self.services.check_now()
        parts = []
        for r in rows:
            if r["up"] is None:
                parts.append(f"{r['name']}: checking")
            elif r["up"]:
                parts.append(f"{r['name']}: up ({r['ms']} ms)")
            else:
                parts.append(f"{r['name']}: DOWN, {r['detail']}")
        down = [r for r in rows if r["up"] is False]
        self.window.play("worry" if down else "perk")
        self.window.say("  ·  ".join(parts), 12000)

    # -- results that landed while away -----------------------------------------------

    def is_away(self) -> bool:
        """Away from the keyboard, asleep, or hidden under a fullscreen window: a result bubble would go unseen.

        A fullscreen video on the other monitor does not count: the person asked a moment ago and is waiting.
        """
        return self._away or self.window.state == "sleep" or self.window.auto_hidden()

    def stash_result(self, prompt: str, ok: bool, text: str, meta: str) -> None:
        self._missed.append({"prompt": prompt, "ok": ok, "text": text, "meta": meta, "at": datetime.now().strftime("%H:%M")})
        _save_missed(self._missed)
        log.info("result stashed for later (%d waiting)", len(self._missed))

    def _report_missed(self) -> None:
        if not self._missed or self.is_away():
            return
        n = len(self._missed)
        failed = sum(1 for m in self._missed if not m["ok"])
        what = f"{n} tasks finished" if n > 1 else "a task finished"
        if failed:
            what += f", {failed} failed" if n > 1 else " (it failed)"
        log.info("reporting %d result(s) that landed while away", n)
        self.window.play("perk")
        QTimer.singleShot(900, lambda: self.window.say(f"While you were gone: {what}.", 20000, action="Show",
                                                       on_action=self._show_missed))

    def _show_missed(self) -> None:
        missed, self._missed = self._missed, []
        _save_missed([])
        log.info("showing %d stashed result(s)", len(missed))
        if len(missed) == 1:
            m = missed[0]
            self.window.show_result(m["text"] if m["ok"] else f"**Failed:** {m['text']}", f"{m['at']}  ·  {m['meta']}")
            return
        parts = []
        for m in missed:
            head = m["prompt"].strip().splitlines()[0][:70] if m["prompt"].strip() else "(files)"
            parts.append(f"### {m['at']}  {'✓' if m['ok'] else '✗'}  {head}\n\n{m['text']}")
        self.window.show_result("\n\n---\n\n".join(parts), f"{len(missed)} results while you were gone")
