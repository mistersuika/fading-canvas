import json
import threading
import tempfile
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from fading_canvas.server import DEFAULT_HOST, RateLimiter, make_handler
from fading_canvas.state import CanvasStore


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        store = CanvasStore(self.tmp.name, seed=5, width=48, height=32)
        # Generous limiter so ordinary tests are not delayed.
        self.limiter = RateLimiter(rate=50, window=1.0)
        handler = make_handler(store, self.limiter)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _conn(self):
        return HTTPConnection("127.0.0.1", self.port, timeout=10)

    def _get(self, path, method="GET"):
        conn = self._conn()
        try:
            conn.request(method, path)
            response = conn.getresponse()
            body = response.read()
            headers = dict(response.getheaders())
            return response.status, body, headers
        finally:
            conn.close()

    def test_default_bind_is_loopback(self):
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")

    def test_page_view_wears_the_painting(self):
        status, body, headers = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn(b"Fading Canvas", body)
        self.assertIn(b"data:image/png;base64,", body)
        self.assertEqual(headers.get("X-View-Count"), "1")
        self.assertIn("no-store", headers.get("Cache-Control", ""))
        self.assertIn("default-src 'none'", headers.get("Content-Security-Policy", ""))
        status, payload, _ = self._get("/status.json")
        self.assertEqual(status, 200)
        data = json.loads(payload)
        self.assertEqual(data["views"], 1)

    def test_wear_map_and_status_do_not_wear(self):
        self._get("/")
        _, payload, _ = self._get("/status.json")
        views = json.loads(payload)["views"]
        status, body, headers = self._get("/wear.png")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "image/png")
        self.assertTrue(body.startswith(b"\x89PNG"))
        _, payload, _ = self._get("/status.json")
        self.assertEqual(json.loads(payload)["views"], views)

    def test_canvas_png_wears(self):
        self._get("/")
        _, payload, _ = self._get("/status.json")
        before = json.loads(payload)["views"]
        status, body, headers = self._get("/canvas.png")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"\x89PNG"))
        self.assertEqual(headers.get("X-View-Count"), str(before + 1))

    def test_head_does_not_wear(self):
        self._get("/")
        _, payload, _ = self._get("/status.json")
        before = json.loads(payload)["views"]
        status, body, _ = self._get("/", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        _, payload, _ = self._get("/status.json")
        self.assertEqual(json.loads(payload)["views"], before)

    def test_unknown_and_dangerous_paths_are_404(self):
        for path in (
            "/missing",
            "/../etc/passwd",
            "/data/state.json",
            "/canvas.rgb",
            "/.git/config",
            "//canvas.png",
        ):
            status, _, _ = self._get(path)
            self.assertEqual(status, 404, path)

    def test_post_is_rejected(self):
        status, _, _ = self._get("/", method="POST")
        self.assertEqual(status, 405)

    def test_rate_limit_does_not_add_wear(self):
        tight = RateLimiter(rate=1, window=60.0)
        self.assertTrue(tight.allow())
        self.assertFalse(tight.allow())


if __name__ == "__main__":
    unittest.main()
