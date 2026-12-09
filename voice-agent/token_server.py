"""
Lightweight token server for the AURA voice frontend.
Generates LiveKit access tokens so the browser can join a room.

Run: python token_server.py
Endpoint: GET http://localhost:8082/get-token?room=aura-room&identity=user-123
"""

from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from livekit.api import AccessToken, VideoGrants
from dotenv import load_dotenv
import os
import json
import time

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")
LIVEKIT_URL = os.getenv("LIVEKIT_URL")
PORT = 8082


class TokenHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5.0)

    def _send_json(self, status: int, body_bytes: bytes):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/getToken":
            params = parse_qs(parsed.query)
            room = params.get("room", [None])[0]
            if not room:
                room = f"aura-room-{int(time.time())}"
            identity = params.get("identity", ["aura-user"])[0]
            conversation_id = params.get("conversation_id", [None])[0]

            token_builder = AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET) \
                .with_identity(identity) \
                .with_grants(VideoGrants(room_join=True, room=room))
            
            if conversation_id:
                token_builder.with_metadata(json.dumps({"conversation_id": conversation_id}))

            token = token_builder.to_jwt()

            payload = json.dumps({
                "token": token,
                "url": LIVEKIT_URL,
            }).encode()

            self._send_json(200, payload)

        elif parsed.path == "/health":
            self._send_json(200, b'{"status":"ok"}')

        else:
            body = b"Not found"
            self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

    def do_OPTIONS(self):
        """Handle CORS preflight."""
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        print(f"[TokenServer] {args[0]}", flush=True)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print(f"[TokenServer] AURA Token Server running on http://localhost:{PORT}", flush=True)
    print(f"   LiveKit URL: {LIVEKIT_URL}", flush=True)
    ReusableThreadingHTTPServer(("0.0.0.0", PORT), TokenHandler).serve_forever()
