"""Follows what Claude Code does elsewhere: the desktop app, a terminal, an editor.

The other half is `hook.py`, which Claude Code runs on its hook events and which
sends each event's JSON here through the control pipe. A session seen this way
gets the same treatment as a task started at the mascot: the status line and the
working props while it runs, a wave when it waits for an OK, the answer in the
bubble when the turn ends (kept for the 'while you were gone' report when nobody
is looking). The mascot's own tasks come first: while one runs, or while its
answer is showing, app sessions are only tracked.
"""
from __future__ import annotations

import json
import logging
import os
import time

from PySide6.QtCore import QObject, QTimer

from .runner import activity_of, describe_tool

log = logging.getLogger("mascot.appsync")

STALE_S = 15 * 60          # a session quiet this long without a Stop is forgotten
TAIL_BYTES = 400_000       # how much of a transcript to read for the last answer


def _short(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def last_assistant_text(path: str) -> str:
    """The last thing Claude said in a session transcript (JSONL), from its tail only.

    One turn can be several records that share a message id (a text block, a tool
    call, more text); they are joined. Subagent lines are skipped.
    """
    if not path:
        return ""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > TAIL_BYTES:
                f.seek(size - TAIL_BYTES)
                f.readline()                     # drop the cut line
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    parts: list[str] = []
    last_id = None
    fallback = ""
    for line in reversed(lines):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("type") != "assistant" or rec.get("isSidechain"):
            continue
        msg = rec.get("message") or {}
        content = msg.get("content")
        if isinstance(content, str):
            texts = [content]
        else:
            texts = [b.get("text", "") for b in (content or []) if isinstance(b, dict) and b.get("type") == "text"]
        text = "\n".join(t for t in texts if t and t.strip())
        mid = msg.get("id")
        if last_id is None:
            last_id = mid
        if mid == last_id and mid is not None:
            if text:
                parts.append(text)
            continue
        if parts:
            break
        if text:                                 # the final message had no text: the last one that did
            fallback = text
            break
    joined = "\n\n".join(reversed(parts)).strip()
    return joined or fallback.strip()


class AppMirror(QObject):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.window = app.window
        self.sessions: dict[str, dict] = {}
        self._shown: str | None = None           # the session the status bubble follows right now
        self._seen: set[str] = set()             # event kinds logged once with their fields
        self._sweep = QTimer(self)
        self._sweep.setInterval(60_000)
        self._sweep.timeout.connect(self._forget_stale)
        self._sweep.start()

    # -- may this mirror use the bubble right now? ------------------------------------

    def _free(self) -> bool:
        w = self.window
        if self.app.runner.busy() or not w.isVisible() or w.state == "sleep":
            return False
        if w.mode in (None, "say"):
            return True
        return w.mode == "status" and self._shown is not None

    # -- events from hook.py ----------------------------------------------------------

    def on_event(self, ev: dict) -> None:
        sid = str(ev.get("session_id") or "")
        kind = str(ev.get("hook_event_name") or "")
        if not sid or not kind:
            return
        if kind not in self._seen:
            self._seen.add(kind)
            log.info("first %s event; fields: %s", kind, ", ".join(sorted(ev)))
        now = time.monotonic()
        s = self.sessions.get(sid)
        if s is None:
            s = self.sessions[sid] = {"prompt": "", "title": "", "steps": 0, "started": now, "last": now, "transcript": "", "cwd": "",
                                      "busy": False, "status": "", "activity": "think", "waiting": False}
        s["last"] = now
        if ev.get("transcript_path"):
            s["transcript"] = str(ev["transcript_path"])
        if ev.get("cwd"):
            s["cwd"] = str(ev["cwd"])

        if kind == "UserPromptSubmit":
            prompt = str(ev.get("prompt") or "").strip()
            if prompt.startswith("<"):           # a system message (a task notification), not something the person typed
                prompt = ""
            s.update(prompt=prompt, title=str(ev.get("session_title") or "").strip(), steps=0, started=now)
            log.info("app session %s: prompt %r", sid[:8], _short(prompt, 80))
            self._status(sid, "In the app: " + _short(prompt, 90) if prompt else "In the app: working…", "think")
        elif kind == "PreToolUse":
            s["steps"] += 1
            name = str(ev.get("tool_name") or "tool")
            inp = ev.get("tool_input") if isinstance(ev.get("tool_input"), dict) else None
            log.info("app session %s: %s", sid[:8], _short(describe_tool(name, inp), 100))
            self._status(sid, describe_tool(name, inp), activity_of(name))
        elif kind == "Notification":
            ntype = str(ev.get("notification_type") or "")
            log.info("app session %s: notification %s", sid[:8], ntype or "?")
            if ntype == "permission_prompt":
                self._status(sid, "Needs your OK in the app", "think", waiting=True)
            elif ntype == "idle_prompt":
                self._status(sid, "Waiting for you in the app", "think", waiting=True)
        elif kind == "Stop":
            text = str(ev.get("last_assistant_message") or "") or last_assistant_text(s["transcript"])
            secs = now - s["started"]
            meta = f"in the app  ·  {secs:.0f} s" + (f"  ·  {s['steps']} steps" if s["steps"] else "")
            log.info("app session %s: stopped after %.0f s, %d steps, %d chars of answer", sid[:8], secs, s["steps"], len(text))
            self._finish(sid, s, text, meta)
        elif kind == "SessionEnd":
            log.info("app session %s: ended (%s)", sid[:8], ev.get("reason") or "?")
            self.sessions.pop(sid, None)
            self._release(sid)
        self.refresh()

    # -- the bubble ------------------------------------------------------------------

    def _status(self, sid: str, text: str, activity: str, waiting: bool = False) -> None:
        s = self.sessions[sid]
        s.update(busy=True, status=text, activity=activity, waiting=waiting)
        if not self._free():
            return
        self._shown = sid
        self.window.show_status(text, owner=sid)
        self.window.set_activity(activity)
        if waiting:
            self.window.set_state("waiting")

    def _finish(self, sid: str, s: dict, text: str, meta: str) -> None:
        s.update(busy=False, waiting=False)
        text = text.strip()
        if not text:
            self._release(sid)
            return
        what = s.get("title") or s["prompt"]
        label = "In the app: " + _short(what, 60) if what else "A task in the app"
        if self.app.buddy.is_away():             # nobody is looking: the 'while you were gone' report gets it
            self.app.buddy.stash_result(label, True, text, meta)
            self._release(sid)
            return
        if not self._free():                     # the bubble has something of its own; the app shows the answer anyway
            self._shown = None
            return
        self._shown = None
        self.app.show_app_result(sid, text, meta)

    def _release(self, sid: str) -> None:
        """The session is over or silent: give the bubble back if it was ours."""
        if self._shown != sid:
            return
        self._shown = None
        w = self.window
        if w.mode == "status" and not self.app.runner.busy():
            w.hide_bubble()
            w.set_state("idle")
        self.refresh()

    # -- several at once ---------------------------------------------------------------

    @staticmethod
    def label(s: dict) -> str:
        what = s.get("title") or s.get("prompt") or ""
        return _short(what, 48) if what else "another session"

    def refresh(self) -> None:
        """Every busy session the mascot is not acting out itself gets a clone and a line in the bubble."""
        primary = None if self.app.runner.busy() else self._shown
        clones, lines = [], []
        for sid, s in self.sessions.items():
            if not s["busy"] or sid == primary:
                continue
            clones.append((sid, s["activity"], s["waiting"], f"{self.label(s)}\n{s['status']}"))
            lines.append(f"•  {self.label(s)}  ·  {s['status']}")
        self.window.set_clones(clones)
        self.window.set_others(lines)

    def show(self, sid: str) -> None:
        """A clone was clicked: the bubble follows that session from now on."""
        s = self.sessions.get(sid)
        if s is None or not s["busy"] or self.app.runner.busy():
            return
        w = self.window
        if w.mode not in (None, "say", "status"):
            return
        self._shown = sid
        w.show_status(s["status"] or "In the app: working…", owner=sid)
        w.set_activity(s["activity"])
        w.set_state("waiting" if s["waiting"] else "working")
        self.refresh()

    def _forget_stale(self) -> None:
        now = time.monotonic()
        stale = [k for k, v in self.sessions.items() if now - v["last"] > STALE_S]
        for sid in stale:
            log.info("app session %s: no news for %d min, forgetting it", sid[:8], STALE_S // 60)
            self.sessions.pop(sid, None)
            self._release(sid)
        if stale:
            self.refresh()
