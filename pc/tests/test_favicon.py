import io
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

from deck import favicon
from deck.favicon import fetch_favicon


def picture(color, size=64, format="PNG"):
    buffer = io.BytesIO()
    Image.new("RGB", (size, size), color).save(buffer, format)
    return buffer.getvalue()


@pytest.fixture
def site():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            found = self.server.pages.get(self.path)
            self.send_response(200 if found else 404)
            self.send_header("Content-Type", found[0] if found else "text/plain")
            self.end_headers()
            self.wfile.write(found[1] if found else b"")

        def log_message(self, *_args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.pages = {}
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def colour(icon):
    return icon.convert("RGB").getpixel((5, 5))


def test_touch_icon_wins(site):
    site.pages = {
        "/app/": ("text/html", b'<link rel="icon" href="/small.png"><link rel="apple-touch-icon" href="big.png">'),
        "/small.png": ("image/png", picture("red")), "/app/big.png": ("image/png", picture("blue")),
    }
    assert colour(fetch_favicon(site.url + "/app/")) == (0, 0, 255)


def test_largest_icon_and_shortcut_icon(site):
    site.pages = {
        "/": ("text/html", b'<link rel="shortcut icon" sizes="16x16" href="/a.png"><link rel="icon" sizes="192x192" href="/b.png">'),
        "/a.png": ("image/png", picture("red")), "/b.png": ("image/png", picture("blue")),
    }
    assert colour(fetch_favicon(site.url)) == (0, 0, 255)


def test_unusable_icon_falls_back_to_the_next(site):
    site.pages = {
        "/": ("text/html", b'<link rel="apple-touch-icon" href="/gone.png"><link rel="icon" href="/x.svg">'),
        "/x.svg": ("image/svg+xml", b"<svg/>"), "/favicon.ico": ("image/x-icon", picture("lime", format="ICO")),
    }
    assert colour(fetch_favicon(site.url)) == (0, 255, 0)


def test_no_icon_at_all(site):
    site.pages = {"/": ("text/html", b"<h1>hi</h1>")}
    assert fetch_favicon(site.url) is None


def test_too_large_answer_is_dropped(site, monkeypatch):
    monkeypatch.setattr(favicon, "MAX_BYTES", 100)
    site.pages = {"/favicon.ico": ("image/x-icon", picture("red", 256))}
    assert fetch_favicon(site.url) is None


def test_unreachable_site():
    assert fetch_favicon("http://127.0.0.1:9") is None
