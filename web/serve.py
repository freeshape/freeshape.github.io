"""Serve the browser version of FreeShape on this computer, for trying it out:

    python web/serve.py            then open http://localhost:8800

The page needs two headers (COOP / COEP) for the shared memory its Python uses to wait for your clicks; this server
sends them. app.zip (FreeShape's Python code plus the Qt stand-in) is made fresh on every load, so changes to the
code show after a reload.
"""
from __future__ import annotations

import http.server
import io
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def app_zip() -> bytes:
    """freeshape/ and web/py/ as one zip (what the worker unpacks): made as build_web.py makes it."""
    sys.path.insert(0, HERE)
    import build_web
    buf = io.BytesIO()
    build_web.app_zip(buf, compresslevel=6)
    return buf.getvalue()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == "/app.zip":
            data = app_zip()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        if "404" in (args[1] if len(args) > 1 else ""):
            super().log_message(fmt, *args)


Handler.extensions_map.update({".wasm": "application/wasm", ".mjs": "text/javascript", ".js": "text/javascript"})

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8800
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler) as srv:
        print(f"FreeShape for the browser: http://localhost:{port}", flush=True)
        srv.serve_forever()
