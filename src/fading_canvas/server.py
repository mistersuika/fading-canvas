"""Local HTTP server for the fading painting."""

from __future__ import annotations

import base64
import html
import json
import time
import threading
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from . import HEIGHT, WIDTH, __version__
from .pngutil import encode_png
from .state import CanvasStore
from .wear import render_wear_map

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_PATH = 2048
RATE = 5
RATE_WINDOW = 1.0

_PAGE_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0;
  background: #efe8dc;
  color: #3a332c;
  font-family: Georgia, "Palatino Linotype", Palatino, "Times New Roman", serif;
  line-height: 1.55;
}
main {
  max-width: 28rem;
  margin: 0 auto;
  padding: 2.2rem 1.2rem 3.5rem;
}
h1 {
  font-weight: normal;
  letter-spacing: 0.02em;
  font-size: 1.85rem;
  margin: 0 0 0.2rem;
}
.subtitle {
  margin: 0 0 1.6rem;
  color: #6a5e52;
  font-style: italic;
}
figure { margin: 0 0 1.6rem; }
img {
  display: block;
  width: 100%;
  height: auto;
  background: #d8cbb8;
  box-shadow: 0 8px 28px rgba(40, 30, 18, 0.18);
}
figcaption {
  margin-top: 0.7rem;
  font-size: 0.95rem;
  color: #5a5048;
}
.count { font-variant-numeric: oldstyle-nums; }
p { margin: 0 0 1rem; }
.lang { color: #5a5048; }
footer {
  margin-top: 2.2rem;
  border-top: 1px solid #d4c8b8;
  padding-top: 0.9rem;
  font-size: 0.9rem;
  color: #6a5e52;
}
""".strip()


class RateLimiter:
    """Simple global limit so a tight loop cannot race the painting to dust."""

    def __init__(self, rate: int = RATE, window: float = RATE_WINDOW) -> None:
        self.rate = rate
        self.window = window
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._times and now - self._times[0] > self.window:
                self._times.popleft()
            if len(self._times) >= self.rate:
                return False
            self._times.append(now)
            return True


def _is_loopback(host: str) -> bool:
    return host in {"127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1"}


def _render_page(views: int, painting_png: bytes, wear_png: bytes, limited: bool, width: int, height: int) -> bytes:
    painting_b64 = base64.b64encode(painting_png).decode("ascii")
    wear_b64 = base64.b64encode(wear_png).decode("ascii")
    if views == 1:
        count_en = "This painting has been viewed once."
        count_fr = "Ce tableau a été vu une fois."
    else:
        count_en = f"This painting has been viewed {views} times."
        count_fr = f"Ce tableau a été vu {views} fois."
    if limited:
        note = " A short pause was applied; this visit did not add further wear."
        note_fr = " Une courte pause a été appliquée ; cette visite n'a pas usé l'œuvre davantage."
    else:
        note = " This visit has already left a permanent trace."
        note_fr = " Cette visite a deja laisse une trace permanente."
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>Fading Canvas</title>
<style>{_PAGE_STYLE}</style>
</head>
<body>
<main>
  <h1>Fading Canvas</h1>
  <p class="subtitle">Le tableau qui vieillit</p>
  <figure>
    <img src="data:image/png;base64,{painting_b64}" width="{width}" height="{height}" alt="The fading painting, in its current state">
    <figcaption class="count">{html.escape(count_en)}{html.escape(note)}</figcaption>
  </figure>
  <p>A single field of deep pigment on raw linen. Each time someone looks at it, a little of that colour thins and the ground shows through. There is no undo. The original is not kept on the server: only the present, already slightly older surface remains.</p>
  <p class="lang">Un seul champ de pigment, d'un rouge profond, posé sur une toile de lin. À chaque regard, un peu de cette couleur s'efface et la toile apparaît. On ne peut pas revenir en arrière.</p>
  <figure>
    <img src="data:image/png;base64,{wear_b64}" width="{width}" height="{height}" alt="Traces of the gaze, printed in the same pigment on linen">
    <figcaption>Traces of the gaze. What looking has taken from the field of pigment, gathered on the linen.</figcaption>
  </figure>
  <footer>Fading Canvas {html.escape(__version__)}. Local viewing only. No accounts, no analytics, no third-party scripts.</footer>
</main>
</body>
</html>
"""
    return body.encode("utf-8")


def make_handler(store: CanvasStore, limiter: RateLimiter):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"FadingCanvas/{__version__}"
        sys_version = ""

        def log_message(self, format: str, *args) -> None:
            # Keep logs short and free of extra client data.
            sys_stderr = __import__("sys").stderr
            sys_stderr.write("%s %s\n" % (self.log_date_time_string(), format % args))

        def _headers(self, status: HTTPStatus, content_type: str, length: int, extra=None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src data: 'self'; style-src 'unsafe-inline'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            )
            if extra:
                for key, value in extra:
                    self.send_header(key, value)
            self.end_headers()

        def _send(self, status: HTTPStatus, content_type: str, body: bytes, extra=None) -> None:
            self._headers(status, content_type, len(body), extra)
            self.wfile.write(body)

        def _forbidden_path(self, path: str) -> bool:
            if len(path) > MAX_PATH:
                return True
            if "\\" in path or "\x00" in path:
                return True
            lowered = path.lower()
            if ".." in path or "//" in path or path.startswith("/."):
                return True
            if "data/" in lowered or lowered.endswith(".rgb") or lowered.endswith(".bin"):
                return True
            return False

        def _request_path(self) -> str | None:
            """Return a safe path, or None if the request target is not acceptable."""
            # Python 3.13's BaseHTTPRequestHandler collapses a leading '//'
            # in self.path, so we also inspect the raw request target.
            try:
                target = self.requestline.split(" ")[1]
            except (AttributeError, IndexError):
                target = self.path
            if len(target) > MAX_PATH or len(self.path) > MAX_PATH:
                return None
            parsed = urlparse(target)
            if parsed.scheme or parsed.netloc:
                return None
            path = unquote(parsed.path or "/")
            if not path.startswith("/") or self._forbidden_path(path) or self._forbidden_path(target.split("?", 1)[0]):
                return None
            return path

        def do_GET(self) -> None:  # noqa: N802
            if len(self.path) > MAX_PATH:
                self._send(HTTPStatus.URI_TOO_LONG, "text/plain; charset=utf-8", b"path too long\n")
                return
            path = self._request_path()
            if path is None:
                self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"not found\n")
                return
            if path == "/":
                self._handle_page()
                return
            if path == "/canvas.png":
                self._handle_canvas()
                return
            if path == "/wear.png":
                self._handle_wear()
                return
            if path == "/status.json":
                self._handle_status()
                return
            if path == "/favicon.ico":
                self._send(HTTPStatus.NO_CONTENT, "image/x-icon", b"")
                return
            self._send(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"not found\n")

        def do_HEAD(self) -> None:  # noqa: N802
            # HEAD never wears the painting; it only describes the current page.
            path = self._request_path()
            if path is None or path not in {"/", "/canvas.png", "/wear.png", "/status.json", "/favicon.ico"}:
                self._headers(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", 0)
                return
            if path == "/favicon.ico":
                self._headers(HTTPStatus.NO_CONTENT, "image/x-icon", 0)
                return
            snap = store.snapshot()
            if path == "/":
                painting = encode_png(snap["width"], snap["height"], snap["rgb"])
                traces = encode_png(snap["width"], snap["height"], render_wear_map(snap["wear"], snap["width"], snap["height"], snap["seed"]))
                body = _render_page(snap["views"], painting, traces, limited=False, width=snap["width"], height=snap["height"])
                self._headers(HTTPStatus.OK, "text/html; charset=utf-8", len(body))
            elif path == "/status.json":
                body = json.dumps({"views": snap["views"], "width": snap["width"], "height": snap["height"]}).encode()
                self._headers(HTTPStatus.OK, "application/json; charset=utf-8", len(body))
            else:
                rgb = snap["rgb"] if path == "/canvas.png" else render_wear_map(snap["wear"], snap["width"], snap["height"], snap["seed"])
                body = encode_png(snap["width"], snap["height"], rgb)
                self._headers(HTTPStatus.OK, "image/png", len(body))

        def do_POST(self) -> None:  # noqa: N802
            self._send(HTTPStatus.METHOD_NOT_ALLOWED, "text/plain; charset=utf-8", b"method not allowed\n")

        def _bundle(self, wear: bool):
            limited = False
            if wear:
                if limiter.allow():
                    return store.view_once(), False
                limited = True
            return store.snapshot(), limited

        def _handle_page(self) -> None:
            snap, limited = self._bundle(wear=True)
            painting = encode_png(snap["width"], snap["height"], snap["rgb"])
            traces = encode_png(
                snap["width"],
                snap["height"],
                render_wear_map(snap["wear"], snap["width"], snap["height"], snap["seed"]),
            )
            body = _render_page(snap["views"], painting, traces, limited, width=snap["width"], height=snap["height"])
            extra = [("X-View-Count", str(snap["views"]))]
            if limited:
                extra.append(("Retry-After", "1"))
                extra.append(("X-View-Limited", "1"))
            self._send(HTTPStatus.OK, "text/html; charset=utf-8", body, extra)

        def _handle_canvas(self) -> None:
            snap, limited = self._bundle(wear=True)
            body = encode_png(snap["width"], snap["height"], snap["rgb"])
            extra = [("X-View-Count", str(snap["views"]))]
            if limited:
                extra.append(("Retry-After", "1"))
                extra.append(("X-View-Limited", "1"))
            self._send(HTTPStatus.OK, "image/png", body, extra)

        def _handle_wear(self) -> None:
            snap, _ = self._bundle(wear=False)
            body = encode_png(
                snap["width"],
                snap["height"],
                render_wear_map(snap["wear"], snap["width"], snap["height"], snap["seed"]),
            )
            self._send(HTTPStatus.OK, "image/png", body, [("X-View-Count", str(snap["views"]))])

        def _handle_status(self) -> None:
            snap, _ = self._bundle(wear=False)
            body = json.dumps(
                {
                    "views": snap["views"],
                    "width": snap["width"],
                    "height": snap["height"],
                    "seed": snap["seed"],
                }
            ).encode("utf-8")
            self._send(HTTPStatus.OK, "application/json; charset=utf-8", body)

    return Handler


def serve(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    data_dir: str = "data",
    seed: int = None,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> None:
    from . import DEFAULT_SEED

    if seed is None:
        seed = DEFAULT_SEED
    if not _is_loopback(host):
        import sys

        sys.stderr.write(
            f"warning: binding to {host} exposes the painting on the network.\n"
            "The default is 127.0.0.1 (this machine only).\n"
        )
    store = CanvasStore(data_dir, seed=seed, width=width, height=height)
    store.snapshot()  # create a fresh canvas on first run, without wearing it
    limiter = RateLimiter()
    handler = make_handler(store, limiter)
    httpd = ThreadingHTTPServer((host, port), handler)
    actual_host, actual_port = httpd.server_address[:2]
    print(f"Fading Canvas is at http://{actual_host}:{actual_port}/")
    print("Each visit to the page or to /canvas.png leaves a permanent mark.")
    print("Press Ctrl+C to stop. The worn state is kept in the data directory.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
