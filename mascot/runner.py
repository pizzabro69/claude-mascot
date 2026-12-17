"""Runs one Claude Code task headlessly and turns its event stream into status lines.

`claude -p --output-format stream-json` prints one JSON object per line: an init
event with the session id, every assistant message (text and tool calls), tool
results, and a final result. The prompt goes in over stdin so quoting never
matters. Permission prompts are routed through permission_tool.py unless
config "permissions" is "auto".
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from . import config, system

log = logging.getLogger(__name__)


def _base(path) -> str:
    s = str(path or "")
    return os.path.basename(s.rstrip("\\/")) or s


def describe_tool(name: str, inp: dict | None) -> str:
    """One short line for the status bubble."""
    inp = inp or {}
    if name in ("Bash", "PowerShell"):
        return inp.get("description") or ("Running: " + (inp.get("command") or "")[:70])
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return "Editing " + _base(inp.get("file_path") or inp.get("notebook_path"))
    if name == "Read":
        return "Reading " + _base(inp.get("file_path"))
    if name in ("Glob", "Grep"):
        return "Searching files"
    if name == "WebSearch":
        return ("Searching the web: " + str(inp.get("query", "")))[:90]
    if name == "WebFetch":
        return "Reading " + (urlparse(str(inp.get("url", ""))).netloc or "a web page")
    if name in ("Agent", "Task"):
        return inp.get("description") or "Delegating a subtask"
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate"):
        return "Planning"
    if name.startswith("mcp__"):
        parts = name.split("__")
        return f"Using {parts[1]}: {parts[-1]}" if len(parts) >= 3 else f"Using {name}"
    return f"Using {name}"


def activity_of(name: str) -> str:
    """The kind of work a tool call is, for the mascot's animation."""
    if name in ("Bash", "PowerShell"):
        return "run"
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return "write"
    if name == "Read":
        return "read"
    if name in ("Glob", "Grep", "WebSearch", "WebFetch"):
        return "search"
    if name in ("Agent", "Task"):
        return "delegate"
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate", "EnterPlanMode", "ExitPlanMode"):
        return "plan"
    return "tool"


def describe_input(name: str, inp: dict | None) -> str:
    """What exactly a tool wants to do, for the permission bubble."""
    inp = inp or {}
    if name in ("Bash", "PowerShell"):
        desc = str(inp.get("description") or "").strip()
        cmd = str(inp.get("command") or "").strip()
        return f"{desc}\n{cmd}" if desc else cmd
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Read"):
        return str(inp.get("file_path") or inp.get("notebook_path") or "")
    if name in ("WebFetch",):
        return str(inp.get("url", ""))
    if name == "WebSearch":
        return str(inp.get("query", ""))
    try:
        return json.dumps(inp, ensure_ascii=False)[:400]
    except (TypeError, ValueError):
        return str(inp)[:400]


def permission_tool_command() -> tuple[str, list[str]]:
    """How Claude Code should start the permission MCP server."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--permission-tool"]
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "permission_tool.py")
    return system.gui_python(), [script]


class ClaudeRunner(QObject):
    started = Signal(str)      # session id
    status = Signal(str)       # one line of progress
    activity = Signal(str)     # what kind of thing Claude is doing now: read, write, run, search, think, plan, delegate, tool
    finished = Signal(dict)    # ok, text, error, session_id, cost, seconds

    def __init__(self, cfg: dict, bridge, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.bridge = bridge
        self.proc: QProcess | None = None
        self.session_id: str | None = None
        self._buf = b""
        self._stderr = b""
        self._activity = ""
        self._result: dict | None = None
        self._t0 = 0.0
        self._raw_log = None

    def busy(self) -> bool:
        return self.proc is not None and self.proc.state() != QProcess.NotRunning

    def cancel(self) -> None:
        if self.busy():
            self.proc.kill()

    def run(self, prompt: str, resume: str | None = None, files: list[str] | None = None) -> None:
        cfg = self.cfg
        args = ["-p", "--output-format", "stream-json", "--verbose"]
        if cfg.get("model"):
            args += ["--model", cfg["model"]]
        if cfg.get("max_budget_usd"):
            args += ["--max-budget-usd", str(cfg["max_budget_usd"])]
        if cfg.get("system_prompt"):
            args += ["--append-system-prompt", cfg["system_prompt"]]
        if cfg.get("bare"):
            args.append("--bare")
        if cfg.get("strict_mcp", True):
            args.append("--strict-mcp-config")
        if resume:
            args += ["--resume", resume]
        if cfg.get("permissions") == "auto":
            args.append("--dangerously-skip-permissions")
        else:
            command, tool_args = permission_tool_command()
            mcp_path = os.path.join(config.DATA_DIR, "permission-mcp.json")
            with open(mcp_path, "w", encoding="utf-8") as f:
                json.dump({"mcpServers": {"mascot": {
                    "command": command,
                    "args": tool_args + ["--port", str(self.bridge.port), "--token", self.bridge.token],
                }}}, f)
            args += ["--permission-prompt-tool", "mcp__mascot__approve", "--mcp-config", mcp_path]
        if files:
            prompt += "\n\nFiles the person attached:\n" + "\n".join(f"- {p}" for p in files)

        env = QProcessEnvironment.systemEnvironment()
        for key in env.keys():
            if key.upper().startswith("CLAUDE"):
                env.remove(key)
        env.insert("CLAUDE_MASCOT_OWN", "1")     # hook.py skips the mascot's own runs: their stream is followed here
        extra = system.extra_path()              # a Mac app started at login has a bare PATH: no Homebrew, no ~/.local/bin
        if extra:
            env.insert("PATH", os.pathsep.join(extra + [env.value("PATH", "")]))
        cwd = cfg.get("cwd") or ""
        if not os.path.isdir(cwd):
            cwd = os.path.expanduser("~")

        self.session_id = None
        self._buf = b""
        self._stderr = b""
        self._result = None
        self._t0 = time.time()
        self._activity = ""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self._raw_log = open(os.path.join(config.LOG_DIR, f"run-{stamp}.jsonl"), "ab")

        proc = QProcess(self)
        proc.setProcessEnvironment(env)
        proc.setWorkingDirectory(cwd)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self.proc = proc
        log.info("starting claude in %s: %s", cwd, " ".join(args[:6]))
        proc.start(cfg["claude_path"], args)
        if not proc.waitForStarted(8000):
            self._emit_error(f"Could not start Claude Code at {cfg['claude_path']}")
            return
        proc.write(prompt.encode("utf-8"))
        proc.closeWriteChannel()
        self.status.emit("Starting Claude…")

    # -- process plumbing -------------------------------------------------

    def _on_stdout(self) -> None:
        self._buf += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self._buf:
            line, _, self._buf = self._buf.partition(b"\n")
            if self._raw_log:
                self._raw_log.write(line + b"\n")
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                log.debug("non-json stdout: %r", line[:120])
                continue
            try:
                self._handle(ev)
            except Exception:
                log.exception("event handling failed")

    def _on_stderr(self) -> None:
        chunk = bytes(self.proc.readAllStandardError())
        self._stderr = (self._stderr + chunk)[-8000:]
        if chunk.strip():
            log.info("claude stderr: %s", chunk.decode("utf-8", "replace").strip()[:500])

    def _handle(self, ev: dict) -> None:
        kind = ev.get("type")
        if kind == "system" and ev.get("subtype") == "init":
            self.session_id = ev.get("session_id")
            self.started.emit(self.session_id or "")
        elif kind == "system" and ev.get("subtype") == "thinking_tokens":
            self._set_activity("think")
        elif kind == "user":                      # a tool result came back: Claude reads it
            self._set_activity("think")
        elif kind == "assistant":
            for block in (ev.get("message") or {}).get("content") or []:
                btype = block.get("type")
                if btype == "tool_use":
                    self._set_activity(activity_of(block.get("name", "")))
                    self.status.emit(describe_tool(block.get("name", ""), block.get("input")))
                elif btype == "text":
                    text = (block.get("text") or "").strip()
                    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
                    if first:
                        self.status.emit(first[:100])
        elif kind == "result":
            self._result = ev
            if ev.get("session_id"):
                self.session_id = ev["session_id"]

    def _set_activity(self, kind: str) -> None:
        if kind != self._activity:
            self._activity = kind
            self.activity.emit(kind)

    def _on_error(self, err) -> None:
        if err == QProcess.FailedToStart:
            self._emit_error(f"Could not start Claude Code at {self.cfg['claude_path']}")

    def _on_finished(self, code: int, _status) -> None:
        if self._raw_log:
            self._raw_log.close()
            self._raw_log = None
        self._on_stdout()
        seconds = time.time() - self._t0
        res = self._result
        if res is None:
            err = self._stderr.decode("utf-8", "replace").strip()
            low = err.lower()
            if "login" in low or "not logged in" in low or "authentication" in low:
                err = "Claude Code isn't logged in yet. Run `claude auth login` in a terminal."
            self._emit_error(err or f"Claude Code exited with code {code} and no answer")
            return
        ok = not res.get("is_error", False)
        text = (res.get("result") or "").strip()
        if not ok and "not logged in" in text.lower():
            text = "Claude Code isn't logged in yet. Run `claude auth login` in a terminal, then try again."
        if not ok and not text:
            text = res.get("subtype", "error").replace("_", " ")
        self.finished.emit({
            "ok": ok, "text": text, "error": "" if ok else text,
            "session_id": self.session_id, "cost": res.get("total_cost_usd"),
            "seconds": seconds,
        })

    def _emit_error(self, message: str) -> None:
        self.finished.emit({"ok": False, "text": "", "error": message,
                            "session_id": self.session_id, "cost": None,
                            "seconds": time.time() - self._t0})
