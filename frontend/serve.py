"""Local static file server for the HBMS frontend with browser caching disabled."""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("HBMS_FRONTEND_PORT", "3000"))
HOST = os.environ.get("HBMS_FRONTEND_HOST", "127.0.0.1")
FRONTEND_DIR = os.path.dirname(os.path.abspath(__file__))


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


if __name__ == "__main__":
    handler = partial(NoCacheHandler, directory=FRONTEND_DIR)
    server = ThreadingHTTPServer((HOST, PORT), handler)
    print(f"HBMS Frontend serving {FRONTEND_DIR} at http://{HOST}:{PORT} (no-cache)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
