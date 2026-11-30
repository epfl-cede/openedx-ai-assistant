"""In-process HTTP server for the Playwright DOM suite.

Serves the real shipped fragment HTML (rendered by the real Django template
engine), the real shipped static assets from the checkout, and a mocked HTTP
layer for the package-owned ``history`` / ``ask`` / ``reset`` JSON endpoints.
This keeps the DOM test against the real client artifacts without requiring a
Django live server or a real LMS (SPEC section 8 seam 4).
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATIC_ROOT = os.path.abspath(
    os.path.join(REPO_ROOT, "openedx_ai_assistant", "static")
)
FIXTURES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "fixtures"))

_CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}


class _Handler(BaseHTTPRequestHandler):
    server: "MockLMSServer"  # type: ignore[name-defined]

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._serve_html()
        elif path.startswith("/static/"):
            self._serve_static(path)
        elif path.startswith("/tests_dom/fixtures/"):
            self._serve_fixture(path)
        elif path.endswith("/ai_assistant/history/"):
            self._serve_json(self.server.history_payload)
        elif path.endswith("/ai_assistant/ask/"):
            self._serve_json(self.server.ask_payload)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404, "not found")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path.endswith("/ai_assistant/ask/"):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            self.server.ask_records.append(
                {
                    "path": path,
                    "content_type": self.headers.get("Content-Type"),
                    "x_csrftoken": self.headers.get("X-CSRFToken"),
                    "body": body.decode("utf-8"),
                }
            )
            if self.server.ask_delay:
                time.sleep(self.server.ask_delay)
            self._serve_json(self.server.ask_payload, status=self.server.ask_status)
        elif path.endswith("/ai_assistant/reset/"):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            self.server.reset_records.append(
                {
                    "path": path,
                    "content_type": self.headers.get("Content-Type"),
                    "x_csrftoken": self.headers.get("X-CSRFToken"),
                    "body": body.decode("utf-8"),
                }
            )
            self.server.history_payload = {"messages": []}
            self._serve_json({"reset": True})
        else:
            self.send_error(404, "not found")

    def _serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(self.server.html.encode("utf-8"))))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Set-Cookie", f"csrftoken={self.server.csrf_token}; Path=/"
        )
        self.end_headers()
        self.wfile.write(self.server.html.encode("utf-8"))

    def _serve_static(self, path):
        self._serve_file(path[len("/static/") :], STATIC_ROOT)

    def _serve_fixture(self, path):
        self._serve_file(path[len("/tests_dom/fixtures/") :], FIXTURES_ROOT)

    def _serve_file(self, relative, root):
        candidate = os.path.normpath(os.path.join(root, relative))
        if candidate != root and not candidate.startswith(root + os.sep):
            self.send_error(404, "not found")
            return
        if not os.path.isfile(candidate):
            self.send_error(404, "not found")
            return
        ext = os.path.splitext(candidate)[1].lower()
        content_type = _CONTENT_TYPES.get(ext, "application/octet-stream")
        with open(candidate, "rb") as handle:
            self._serve_bytes(handle.read(), content_type)

    def _serve_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_bytes(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        # Silence per-request logging so test output stays readable.
        pass


class MockLMSServer:
    """Serve one page state plus a configurable mocked history/ask payload."""

    def __init__(
        self,
        html,
        history_payload=None,
        ask_payload=None,
        csrf_token="mock-csrf-token",
        ask_status=200,
        ask_delay=0.0,
    ):
        self.html = html
        initial_history = (
            history_payload if history_payload is not None else {"messages": []}
        )
        self.ask_payload = (
            ask_payload if ask_payload is not None else {"answer": "mocked answer"}
        )
        self.csrf_token = csrf_token
        self.ask_status = ask_status
        self.ask_delay = ask_delay
        self.ask_records = []
        self.reset_records = []

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.html = self.html
        self._server.history_payload = initial_history
        self._server.ask_payload = self.ask_payload
        self._server.csrf_token = self.csrf_token
        self._server.ask_status = self.ask_status
        self._server.ask_delay = self.ask_delay
        self._server.ask_records = self.ask_records
        self._server.reset_records = self.reset_records
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def history_payload(self):
        """Current server-side history payload (mutated by ``reset/``)."""
        return self._server.history_payload

    @property
    def url(self):
        host, port = self._server.server_address
        return f"http://{host}:{port}/"

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
