"""Pings the person's own services in the background and reports when one goes down or comes back."""
from __future__ import annotations

import logging
import socket
import threading
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, QTimer, Signal

log = logging.getLogger(__name__)

FAILS_BEFORE_DOWN = 2       # consecutive failed rounds before it counts as down (no alarm on one hiccup)


def check(service: dict) -> tuple[bool, str, int]:
    """(up, detail, ms) for one service: a URL answered by the server, or a host:port that accepts a connection."""
    timeout = float(service.get("timeout") or 8)
    t0 = time.monotonic()
    try:
        if service.get("url"):
            req = urllib.request.Request(service["url"], headers={"User-Agent": "ClaudeMascot/1 (service watch)"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    code = r.status
            except urllib.error.HTTPError as e:
                code = e.code
            ms = int((time.monotonic() - t0) * 1000)
            return code < 500, f"HTTP {code}", ms
        host, port = service.get("host"), int(service.get("port") or 0)
        if not host or not port:
            return True, "nothing to check", 0
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return True, "port open", int((time.monotonic() - t0) * 1000)
    except socket.timeout:
        return False, "timed out", int((time.monotonic() - t0) * 1000)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, socket.timeout) or "timed out" in str(reason):
            return False, "timed out", int((time.monotonic() - t0) * 1000)
        if isinstance(reason, socket.gaierror):
            return False, "DNS failed", 0
        return False, f"{reason}"[:60], int((time.monotonic() - t0) * 1000)
    except socket.gaierror:
        return False, "DNS failed", 0
    except ConnectionRefusedError:
        return False, "connection refused", int((time.monotonic() - t0) * 1000)
    except OSError as e:
        return False, (e.strerror or str(e))[:60], int((time.monotonic() - t0) * 1000)


class ServiceWatcher(QObject):
    changed = Signal(str, bool, str)     # name, up, detail: only on a change (after FAILS_BEFORE_DOWN failed rounds)
    checked = Signal(list)               # every round: [{"name", "up", "detail", "ms", "url"}]
    _round_done = Signal(list)           # from the worker thread to the Qt thread (queued, so _apply runs on the Qt side)

    def __init__(self, services: list[dict], interval_s: int = 90, parent=None):
        super().__init__(parent)
        self.services = [s for s in (services or []) if isinstance(s, dict) and s.get("name")]
        self._state: dict[str, dict] = {s["name"]: {"up": None, "fails": 0, "detail": "", "ms": 0} for s in self.services}
        self._timer = QTimer(self)
        self._timer.setInterval(max(20, int(interval_s)) * 1000)
        self._timer.timeout.connect(self.check_now)
        self._busy = False
        self._round_done.connect(self._apply)

    def start(self) -> None:
        if self.services:
            QTimer.singleShot(8000, self.check_now)
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def status(self) -> list[dict]:
        return [{"name": s["name"], "url": s.get("url") or f"{s.get('host')}:{s.get('port')}", **self._state[s["name"]]}
                for s in self.services]

    def check_now(self) -> None:
        """One round in a background thread; the results come back on the Qt thread through the signals."""
        if self._busy or not self.services:
            return
        self._busy = True
        threading.Thread(target=self._round, name="service-watch", daemon=True).start()

    def _round(self) -> None:
        results = []
        for s in self.services:
            up, detail, ms = check(s)
            results.append((s["name"], up, detail, ms))
        self._round_done.emit(results)

    def _apply(self, results: list) -> None:
        self._busy = False
        report = []
        for name, up, detail, ms in results:
            st = self._state[name]
            st["detail"], st["ms"] = detail, ms
            if up:
                st["fails"] = 0
                if st["up"] is False:
                    st["up"] = True
                    log.info("service %s is back up (%s)", name, detail)
                    self.changed.emit(name, True, detail)
                elif st["up"] is None:
                    st["up"] = True
            else:
                st["fails"] += 1
                if st["up"] is not False and st["fails"] >= FAILS_BEFORE_DOWN:
                    st["up"] = False
                    log.warning("service %s is down (%s)", name, detail)
                    self.changed.emit(name, False, detail)
            report.append({"name": name, "up": st["up"] is not False, "detail": detail, "ms": ms})
        self.checked.emit(report)
