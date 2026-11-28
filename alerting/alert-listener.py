#!/usr/bin/env python3
"""Tiny HTTP listener for n8n disk alerts on kubebase.

Accepts POSTs (any path), appends the request body as one clean JSON line
to /var/log/cluster_alerts.log, and returns 200 immediately (so the n8n
HTTP node does not hang waiting for a reply, unlike the socat listener
on :9000 which never answers). Also records the full raw request
(method, path, headers, body) in /var/log/cluster_alerts_debug.log so a
misbehaving sender can be diagnosed from the bytes it actually sent.

Listens on 0.0.0.0:9001. Run as root (the alert log is root:adm, mode
rw-r-----). Managed by systemd unit alert-listener.service.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALERT_LOG = "/var/log/cluster_alerts.log"
DEBUG_LOG = "/var/log/cluster_alerts_debug.log"
PORT = 9001


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep stdout quiet

    def _debug(self, body):
        try:
            with open(DEBUG_LOG, "a") as f:
                f.write(json.dumps({
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                }) + "\n")
        except Exception:
            pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        body = raw.decode("utf-8", errors="replace").strip()
        self._debug(body)
        if body:
            try:
                with open(ALERT_LOG, "a") as f:
                    f.write(body + "\n")
            except Exception:
                pass
        payload = b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        payload = b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
