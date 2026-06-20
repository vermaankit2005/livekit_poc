"""
server.py
=========
A tiny local web server so you can talk to the agent from your browser.

It does two things, nothing more:
  1. Serves the static voice client at  http://localhost:5000/
  2. Mints a LiveKit access token at    http://localhost:5000/token?identity=you

The browser uses that token to join a LiveKit room. The agent worker (agent.py)
auto-joins the same room and starts talking. No cloud, no API keys beyond the
local livekit-server dev key/secret.
"""

from __future__ import annotations

import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from dotenv import load_dotenv
from livekit import api

load_dotenv()

LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")
ROOM_BASE = os.getenv("ROOM_NAME", "airbnb")
PORT = int(os.getenv("CLIENT_PORT", "5000"))

WEB_DIR = Path(__file__).parent / "web"


def make_token(identity: str, room: str) -> str:
    return (
        api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(identity)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)

        if parsed.path == "/token":
            qs = parse_qs(parsed.query)
            identity = qs.get("identity", [f"guest-{uuid.uuid4().hex[:6]}"])[0]
            # IMPORTANT: a UNIQUE room per connection. LiveKit fires automatic
            # agent dispatch only when a room is first CREATED. Reusing one fixed
            # room name means a reconnect joins the still-existing room and NO new
            # agent is dispatched (you'd talk to an empty room). A fresh room name
            # each time guarantees the agent is always dispatched in.
            room = f"{ROOM_BASE}-{uuid.uuid4().hex[:8]}"
            payload = json.dumps(
                {"token": make_token(identity, room), "url": LIVEKIT_URL, "room": room}
            ).encode()
            self._send(200, payload, "application/json")
            return

        # Static files (index.html by default).
        rel = parsed.path.lstrip("/") or "index.html"
        fpath = (WEB_DIR / rel).resolve()
        if not str(fpath).startswith(str(WEB_DIR.resolve())) or not fpath.is_file():
            self._send(404, b"not found", "text/plain")
            return

        ctype = "text/html" if fpath.suffix == ".html" else "application/octet-stream"
        if fpath.suffix == ".js":
            ctype = "application/javascript"
        self._send(200, fpath.read_bytes(), ctype)

    def log_message(self, *args) -> None:  # quieter console
        pass


if __name__ == "__main__":
    print(f"Voice client:  http://localhost:{PORT}/")
    print(f"LiveKit URL :  {LIVEKIT_URL}   room base: {ROOM_BASE}-<random>")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
