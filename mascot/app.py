"""Wires the window, the hotkey, the runner, the permission bridge and the tray together."""
from __future__ import annotations

import logging
import os
import sys

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import config, hook, sprites, system
from .appsync import AppMirror
from .bridge import ControlServer, PermissionBridge, send_control
from .buddy import Buddy
from .hotkey import DEFAULT as DEFAULT_HOTKEY, HotkeyListener
from .runner import ClaudeRunner, describe_input
from .watchers import SystemWatcher
from .window import MascotWindow

log = logging.getLogger("mascot")


def _setup_logging() -> None:
    os.makedirs(config.LOG_DIR, exist_ok=True)
    handler = logging.FileHandler(os.path.join(config.LOG_DIR, "mascot.log"), encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


class App:
    def __init__(self, qapp: QApplication, cfg: dict):
        self.qapp = qapp
        self.cfg = cfg
        self.last_session: str | None = None
        self._followup = False
        self._allow_all = False
        self._pending: list[dict] = []

        self.bridge = PermissionBridge()
        self.bridge.request.connect(self._on_permission)
        self.control = ControlServer()
        self.control.command.connect(self._on_control)
        self.runner = ClaudeRunner(cfg, self.bridge)
        self.runner.started.connect(self._on_started)
        self.runner.status.connect(self._on_status)
        self.runner.finished.connect(self._on_finished)
        self.runner.activity.connect(lambda kind: self.window.set_activity(kind))

        self.window = MascotWindow(cfg)
        w = self.window
        w.submitted.connect(self.start_task)
        w.permission_answered.connect(self._on_answer)
        w.followup_requested.connect(self._followup_prompt)
        w.open_in_app_requested.connect(self.open_in_app)
        w.cancel_requested.connect(self._cancel)
        w.open_logs_requested.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(config.LOG_DIR)))
        w.edit_config_requested.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(config.CONFIG_PATH)))
        w.quit_requested.connect(qapp.quit)
        w.position_changed.connect(self._save_position)

        try:
            self.hotkey = HotkeyListener(cfg.get("hotkey") or DEFAULT_HOTKEY)
            self.hotkey.pressed.connect(w.hotkey_pressed)   # short tap
            self.hotkey.held.connect(w.toggle_mascot)       # held >= HOLD_MS
            if cfg.get("types_along", True):
                self.hotkey.typing.connect(w.typing_burst)
            self.hotkey.start()
        except ValueError as exc:
            log.error("hotkey not registered: %s", exc)
            self.hotkey = None
            QTimer.singleShot(2500, lambda: w.say(f"I could not read the hotkey setting ({exc}). Fix it and restart me.", 15000,
                                                  action="Open settings", on_action=self.edit_config_requested_fallback))

        self.tray = QSystemTrayIcon(sprites.icon(), qapp)
        menu = QMenu()
        menu.addAction("Ask Claude Code", w.show_input)
        self._toggle_action = menu.addAction("Hide mascot", self._toggle_visible)
        menu.addAction("Open log folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(config.LOG_DIR)))
        menu.addAction("Edit settings file", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(config.CONFIG_PATH)))
        self._link_action = menu.addAction("Link with the Claude app", self._toggle_link)
        self._login_action = None
        if system.LOGIN_ITEM:                               # a Mac: on Windows install.ps1 makes the Startup shortcut
            self._login_action = menu.addAction("Start at login", self._toggle_login)
            self._login_action.setCheckable(True)
        menu.addSeparator()
        menu.addAction("Quit", qapp.quit)
        menu.aboutToShow.connect(self._sync_toggle_label)   # the hotkey hold toggles too
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Claude mascot" + (f"  ({self.hotkey.spec})" if self.hotkey else ""))
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

        w.visibility_changed.connect(lambda _shown: self._sync_toggle_label())
        w.show_mascot()
        self.watcher = SystemWatcher(idle_after_s=float(cfg.get("sleep_after_s") or 300))
        self.buddy = Buddy(w, self.watcher, cfg)
        self.mirror = AppMirror(self)                 # Claude Code sessions in the desktop app, through its hooks
        self.window.clone_clicked.connect(self.mirror.show)
        self.runner.finished.connect(lambda _res: self.mirror.refresh())     # after _on_finished: the clones stay, the bubble is the result's
        self._app_sid = ""                            # the app session whose answer the bubble shows
        self.watcher.start()
        QTimer.singleShot(4000, self._check_claude)
        QTimer.singleShot(12000, self._offer_link)
        log.info("mascot up; permission bridge on port %s", self.bridge.port)

    def edit_config_requested_fallback(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(config.CONFIG_PATH))

    def _check_claude(self) -> None:
        """First run on a new machine: find the Claude Code CLI, or say how to get it."""
        path = self.cfg.get("claude_path") or ""
        if os.path.exists(path):
            return
        found = system.find_claude()
        if found:
            log.info("claude CLI found at %s", found)
            self.cfg["claude_path"] = found
            config.save(self.cfg)
            return
        log.warning("claude CLI not found (claude_path=%s)", path)
        self.window.play("worry")
        self.window.say("I can't find Claude Code. Install it (claude.ai/code), log in once with `claude`, then restart me "
                        "or set claude_path in the settings.", 30000, action="Open settings", on_action=self.edit_config_requested_fallback)

    # -- the Claude desktop app ----------------------------------------------

    def _offer_link(self) -> None:
        """Once: suggest following the desktop app too."""
        marker = os.path.join(config.DATA_DIR, "link-offered")
        if os.path.exists(marker) or hook.installed() or not os.path.exists(self.cfg.get("claude_path") or ""):
            return
        try:
            open(marker, "w").close()
        except OSError:
            pass
        self.window.say("Shall I follow what Claude does in the desktop app too? Its hooks would tell me.", 20000,
                        action="Link it", on_action=self._toggle_link)

    def _toggle_link(self) -> None:
        try:
            if hook.installed():
                hook.remove()
                log.info("hooks removed from %s", hook.SETTINGS_PATH)
                self.window.say("Unlinked from the Claude app.", 6000)
            else:
                cmd = hook.install()
                log.info("hooks installed in %s: %s", hook.SETTINGS_PATH, cmd)
                self.window.say("Linked with the Claude app: what Claude does there shows up here, from its next session on.", 10000)
        except (OSError, ValueError) as exc:
            log.error("hooks: %s", exc)
            self.window.show_error(f"Couldn't change {hook.SETTINGS_PATH}: {exc}")
        self._sync_toggle_label()

    def show_app_result(self, sid: str, text: str, meta: str) -> None:
        """The answer of a turn Claude did in the app, with a button that shows the app."""
        self._app_sid = sid
        self.window.show_result(text, meta, source="app")

    def _toggle_login(self) -> None:
        try:
            system.set_login_item(not system.login_item())
            self.window.say("I'll be here when you log in." if system.login_item() else "I won't start by myself any more.", 6000)
        except OSError as exc:
            log.error("login item: %s", exc)
            self.window.show_error(f"Couldn't change the login item: {exc}")
        self._sync_toggle_label()

    def _focus_claude_app(self, sid: str) -> None:
        if system.focus_claude_app():
            log.info("bringing the Claude app to the front")
            return
        log.info("no Claude app window found; opening session %s by deep link", sid)
        QDesktopServices.openUrl(QUrl(f"claude://resume?session={sid}"))

    # -- tasks ---------------------------------------------------------------

    def start_task(self, text: str, files: list[str] | None = None, clip: str = "") -> None:
        if self.runner.busy():
            self.window.show_error("Still working on the last task. Right-click the mascot to stop it.")
            return
        resume = self.last_session if self._followup else None
        self._followup = False
        self._allow_all = False
        self._pending.clear()
        self.window.show_status("Starting Claude…")
        self.mirror.refresh()                       # app sessions step aside: clones only, while this runs
        self._current_prompt = text
        prompt = text or ("Look at the copied text and do what seems intended." if clip
                          else "Look at the attached files and do what seems intended.")
        if clip:
            prompt += "\n\nText I copied, as context:\n```\n" + clip + "\n```"
        self.runner.run(prompt, resume, files)

    def _followup_prompt(self) -> None:
        self._followup = bool(self.last_session)
        self.window.show_input("Follow-up on the last task  ·  Esc to hide")

    def _cancel(self) -> None:
        self.runner.cancel()

    def _on_started(self, session_id: str) -> None:
        if session_id:
            self.last_session = session_id
            self.window.has_session = True

    def _on_status(self, text: str) -> None:
        self.window.show_status(text)

    def _on_finished(self, res: dict) -> None:
        for req in self._pending:
            self.bridge.answer(req["_socket"], False, "task ended")
        self._pending.clear()
        if res.get("session_id"):
            self.last_session = res["session_id"]
            self.window.has_session = True
        ok = bool(res.get("ok"))
        text = (res.get("text") or "") if ok else (res.get("error") or "Something went wrong.")
        meta = f"{res.get('seconds', 0):.0f} s"
        if ok and self.cfg.get("show_cost") and res.get("cost") is not None:
            meta += f"  ·  ~${res['cost']:.2f} at API prices"
        if self.buddy.is_away():                 # nobody is looking: keep it for the 'while you were gone' report
            self.buddy.stash_result(getattr(self, "_current_prompt", ""), ok, text, meta)
            self.window.last_result = text
            self.window.hide_bubble()
            self.window.set_state("idle")
        elif ok:
            self.window.show_result(text, meta)
            if self.cfg.get("open_in_app") == "done" and self.buddy.focus_ok():
                QTimer.singleShot(400, self.open_in_app)   # the conversation appears in the app without a click
        else:
            self.window.show_error(text)

    # -- permissions -----------------------------------------------------------

    def _on_permission(self, req: dict) -> None:
        name = req.get("tool_name", "")
        log.info("permission request: %s %s", name, describe_input(name, req.get("input"))[:160])
        if self._allow_all:
            self.bridge.answer(req["_socket"], True)
            return
        self._pending.append(req)
        if len(self._pending) == 1:
            self._show_pending()

    def _show_pending(self) -> None:
        req = self._pending[0]
        name = req.get("tool_name", "a tool")
        self.window.show_permission(name, describe_input(name, req.get("input")))

    def _on_answer(self, allow: bool, allow_all: bool) -> None:
        log.info("permission answer: allow=%s all=%s pending=%d", allow, allow_all, len(self._pending))
        if not self._pending:
            self.window.hide_bubble()
            return
        req = self._pending.pop(0)
        self.bridge.answer(req["_socket"], allow, "" if allow else "The person at the mascot denied this.")
        if allow and allow_all:
            self._allow_all = True
            for other in self._pending:
                self.bridge.answer(other["_socket"], True)
            self._pending.clear()
        if self._pending:
            self._show_pending()
        else:
            self.window.show_status("Working…")

    # -- misc ------------------------------------------------------------------

    def open_in_app(self) -> None:
        """Hand the last task's session to the Claude desktop app through its resume deep link."""
        if self.window.mode == "result" and self.window.result_source == "app":
            self._focus_claude_app(self._app_sid)    # the app already has this one: just show it
            self.window.back_to_idle()
            return
        if not self.last_session:
            return
        log.info("opening session %s in the desktop app", self.last_session)
        if not QDesktopServices.openUrl(QUrl(f"claude://resume?session={self.last_session}")):
            self.window.show_error("Couldn't open the Claude desktop app. Is it installed?")
            return
        self.window.back_to_idle()

    def _save_position(self, pos: list) -> None:
        self.cfg["position"] = pos
        config.save(self.cfg)

    def _toggle_visible(self) -> None:
        self.window.toggle_mascot()
        self._sync_toggle_label()

    def _sync_toggle_label(self) -> None:
        self._toggle_action.setText("Hide mascot" if self.window.isVisible() else "Show mascot")
        self._link_action.setText("Unlink from the Claude app" if hook.installed() else "Link with the Claude app")
        if self._login_action is not None:
            self._login_action.setChecked(system.login_item())

    def _tray_activated(self, reason) -> None:
        if system.NAME == "mac":       # there a click on the menu bar icon opens the menu, and that is all it should do
            return
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.window.show_input()

    def _on_control(self, cmd: dict) -> None:
        kind = cmd.get("cmd")
        if kind == "show":
            self.window.show_input()
        elif kind == "ask":
            self.start_task(cmd.get("text") or "", cmd.get("files") or [])
        elif kind == "quit":
            self.qapp.quit()
        elif kind == "app":  # a Claude Code hook event, forwarded by hook.py
            if self.cfg.get("mirror_app", True):
                self.mirror.on_event(cmd.get("event") or {})
        elif kind == "ui":   # debugging aid: drive the bubble without a task
            action = cmd.get("action")
            if action == "app":         # as if Claude Code sent this hook event (event: the hook's JSON)
                self.mirror.on_event(cmd.get("event") or {})
            elif action == "status":
                self.window.show_status(cmd.get("text", ""))
            elif action == "result":
                self.window.show_result(cmd.get("text", ""), cmd.get("meta", ""))
            elif action == "error":
                self.window.show_error(cmd.get("text", ""))
            elif action == "permission":
                self.window.show_permission(cmd.get("tool", "Bash"), cmd.get("detail", ""))
            elif action == "state":
                self.window.set_state(cmd.get("state", "idle"))
            elif action == "input":
                self.window.show_input()
            elif action == "hide":
                self.window.hide_bubble()
            elif action == "clip":      # play a one-shot reaction clip
                self.window.play(cmd.get("name", "perk"))
            elif action == "say":
                self.window.say(cmd.get("text", "…"), int(cmd.get("ms", 7000)))
            elif action == "stroll":
                self.window.wander()
            elif action == "home":
                self.window.go_home()
            elif action == "here":
                self.window.come_here()
            elif action == "activity":  # read, write, run, search, think, plan, delegate, tool
                self.window.set_activity(cmd.get("kind", "think"))
            elif action == "scene":     # a scene name from mascot/scenes.py, or null
                self.window.set_scene(cmd.get("name"))
            elif action == "typing":
                self.window.typing_burst()
            elif action == "sleep":
                self.window.set_sleeping(bool(cmd.get("on", True)))
            elif action == "fullscreen":  # pretend a fullscreen window came or went (on the mascot's screen)
                self.watcher.fullscreen_changed.emit(bool(cmd.get("on", True)), QRect())
            elif action == "screen":      # move to a screen by name (\\.\DISPLAY2), or null for home
                self.window.move_to_screen(cmd.get("name"))
            elif action == "clipboard": # as if this text was just copied (offer + error radar)
                self.watcher.clipboard_text.emit(cmd.get("text", ""))
            elif action == "service":   # as if a watched service went down (up: false) or came back
                self.buddy._on_service(cmd.get("name", "test"), bool(cmd.get("up")), cmd.get("detail", "timed out"))
            elif action == "click":     # press the button in the remark bubble
                self.window._say_clicked()
            elif action == "services":  # the menu's status line
                self.buddy._tell_services()
            elif action == "holiday":   # wear a hat: name + hat, or null to take it off
                self.window.set_holiday(cmd.get("name"), cmd.get("hat"))
            elif action == "away":      # pretend the person left (on) or came back (off: reports what landed meanwhile)
                self.buddy._away = bool(cmd.get("on"))
                if not self.buddy._away:
                    self.buddy._report_missed()
            elif action == "stash":     # a finished task's result while away
                self.buddy.stash_result(cmd.get("prompt", "test task"), cmd.get("ok", True), cmd.get("text", "Done."), cmd.get("meta", "3 s"))
            elif action == "press":     # same as a short tap of the hotkey
                self.window.hotkey_pressed()
            elif action == "hold":      # same as holding the hotkey
                self.window.toggle_mascot()
            elif action == "answer":
                self.window._answer(bool(cmd.get("allow", True)))
            elif action == "open_app":
                self.open_in_app()
            elif action == "clone":         # as if a clone was clicked (id: the session)
                self.mirror.show(cmd.get("id", ""))
            elif action == "shot":          # grab the window to a PNG (path)
                ok = self.window.grab().save(cmd.get("path", ""))
                log.info("shot: %s -> %s", cmd.get("path"), "saved" if ok else "failed")
            elif action == "dump":
                w = self.window
                mask = w.mask()
                log.info("dump: fg=%#x fullscreen=%s idle=%.0fs visible=%s active=%s mode=%s state=%s scene=%s activity=%s clones=%d gx=%s win=%s sprite=%s bubble=%s bubble_visible=%s "
                         "mask_rects=%s mask_bounds=%s pixmap=%s", self.watcher._current_id, self.watcher.is_fullscreen(), self.watcher.idle_seconds(), self.window.isVisible(),
                         self.qapp.focusWindow() is not None and self.qapp.applicationState() == Qt.ApplicationActive, w.mode, w.state, w._scene, w._activity, w.clones.count(), w._gx, w.geometry(), w.sprite.geometry(), w.bubble.geometry(),
                         w.bubble.isVisible(), mask.rectCount(), mask.boundingRect(),
                         w.sprite.pixmap().size() if w.sprite.pixmap() else None)


def _control_command(argv: list[str]) -> dict | None:
    if "--show" in argv:
        return {"cmd": "show"}
    if "--quit" in argv:
        return {"cmd": "quit"}
    if "--ask" in argv:
        i = argv.index("--ask")
        return {"cmd": "ask", "text": " ".join(argv[i + 1:])}
    if "--ui" in argv:
        i = argv.index("--ui")
        import json
        return {"cmd": "ui", **json.loads(argv[i + 1])}
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--permission-tool" in argv:
        from .permission_tool import main as tool_main
        return tool_main(argv)
    if "--hook" in argv:
        return hook.main(argv)
    if "--install-hooks" in argv or "--remove-hooks" in argv:
        _setup_logging()
        if "--install-hooks" in argv:
            print("hooks installed in", hook.SETTINGS_PATH + ":", hook.install())
        else:
            print("hooks removed" if hook.remove() else "no mascot hooks were installed")
        return 0

    _setup_logging()
    cmd = _control_command(argv)
    if send_control(cmd or {"cmd": "ping"}):      # a mascot is already running: it has the command, nothing to start
        return 0
    if cmd is not None and cmd.get("cmd") == "quit":
        return 0

    system.prepare_app()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    qapp.setApplicationName("Claude Mascot")
    qapp.setWindowIcon(sprites.icon())

    cfg = config.load()
    sys.excepthook = lambda *exc: log.error("unhandled error", exc_info=exc)
    system.app_ready()
    try:
        app = App(qapp, cfg)
    except Exception:
        log.exception("startup failed")
        return 1
    if cmd is not None and cmd.get("cmd") != "show":
        app._on_control(cmd)
    return qapp.exec()
