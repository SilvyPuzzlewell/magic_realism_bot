"""Serve the browser UI on localhost and open it.

    python3 tools/serve.py                # http://127.0.0.1:8000/ui/
    python3 tools/serve.py --port 9000 --no-browser
"""

import argparse
import functools
import http.server
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        # Mirror the published artifact, where grammar/ sits beside the page.
        if path.startswith("/ui/grammar/"):
            path = path[len("/ui"):]
        return super().translate_path(path)

    # Each page load fetches ~70 grammar files; only report real failures.
    def log_request(self, code="-", size="-"):
        if str(code).startswith(("4", "5")) and self.path != "/favicon.ico":
            super().log_request(code, size)

    def log_error(self, format, *args):
        if self.path != "/favicon.ico":
            super().log_error(format, *args)


def main():
    ap = argparse.ArgumentParser(description="Serve the Magic Realism Bot UI locally.")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    handler = functools.partial(QuietHandler, directory=ROOT)
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)  # port busy: take any free one

    url = f"http://127.0.0.1:{server.server_address[1]}/ui/"
    print(f"Magic Realism Bot UI at {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
