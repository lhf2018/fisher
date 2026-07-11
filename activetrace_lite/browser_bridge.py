from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .database import Database
from .models import BrowserSnapshot


class BrowserStateCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest = None  # type: Optional[BrowserSnapshot]

    def update(self, snapshot: BrowserSnapshot) -> None:
        with self._lock:
            self._latest = snapshot

    def get_recent(self, max_age_seconds: int, title_hint: str = "") -> Optional[BrowserSnapshot]:
        with self._lock:
            snapshot = self._latest
        if snapshot is None:
            return None
        if datetime.now() - snapshot.observed_at > timedelta(seconds=max_age_seconds):
            return None
        if title_hint and snapshot.title and snapshot.title not in title_hint:
            return None
        return snapshot


class BrowserBridgeServer:
    def __init__(self, host: str, port: int, cache: BrowserStateCache, database: Database) -> None:
        self.host = host
        self.port = port
        self.cache = cache
        self.database = database
        self._server = None  # type: Optional[ThreadingHTTPServer]
        self._thread = None  # type: Optional[threading.Thread]
        self.last_error = None  # type: Optional[str]

    def start(self) -> None:
        if self._server is not None:
            return
        handler = self._build_handler()
        try:
            self._server = ThreadingHTTPServer((self.host, self.port), handler)
        except OSError as exc:
            self.last_error = str(exc)
            self._server = None
            return
        self._server.bridge = self  # type: ignore[attr-defined]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._server = None
        self._thread = None

    def _build_handler(self):
        class BrowserEventHandler(BaseHTTPRequestHandler):
            server_version = "ActiveTraceLiteBridge/0.1"

            def do_OPTIONS(self) -> None:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()

            def do_POST(self) -> None:
                if self.path != "/browser-event":
                    self._send_json(404, {"ok": False, "error": "not_found"})
                    return

                try:
                    content_length = int(self.headers.get("Content-Length", "0"))
                    raw_body = self.rfile.read(content_length)
                    payload = json.loads(raw_body.decode("utf-8"))
                    observed_at = payload.get("observed_at")
                    if observed_at and observed_at.endswith("Z"):
                        observed_at = observed_at[:-1] + "+00:00"
                    snapshot = BrowserSnapshot(
                        browser=str(payload.get("browser", "unknown")),
                        domain=str(payload["domain"]).strip(),
                        title=str(payload.get("title", "")).strip(),
                        observed_at=datetime.fromisoformat(observed_at) if observed_at else datetime.now(),
                    )
                except Exception as exc:  # noqa: BLE001
                    self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                bridge = self.server.bridge  # type: ignore[attr-defined]
                bridge.cache.update(snapshot)
                bridge.database.insert_browser_event(snapshot)
                self._send_json(200, {"ok": True})

            def log_message(self, format: str, *args: object) -> None:
                return

            def _send_json(self, status_code: int, payload: dict) -> None:
                encoded = json.dumps(payload).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(encoded)

        return BrowserEventHandler
