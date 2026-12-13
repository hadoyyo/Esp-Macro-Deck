import io
import re
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from PIL import Image

TIMEOUT = 5
MAX_BYTES = 2 * 1024 * 1024
FORMATS = ("PNG", "JPEG", "WEBP", "ICO", "GIF")


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.base, self.found = None, []

    def handle_starttag(self, tag, attrs):
        attrs = {name: value or "" for name, value in attrs}
        if tag == "base" and self.base is None:
            self.base = attrs.get("href")
        if tag != "link" or not attrs.get("href"):
            return
        rel = attrs.get("rel", "").lower().split()
        rank = 2 if any(r.startswith("apple-touch-icon") for r in rel) else 1 if "icon" in rel else 0
        if rank:
            sizes = [int(n) for n in re.findall(r"(\d+)x\d+", attrs.get("sizes", "").lower())]
            self.found.append((rank, max(sizes, default=0), attrs["href"]))


def _read(url: str) -> tuple[str, bytes]:
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("not a web address")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (icon fetcher)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("answer too large")
        return response.geturl(), body


def fetch_favicon(url: str) -> Image.Image | None:
    candidates = []
    try:
        page_url, body = _read(url)
        links = _Links()
        links.feed(body.decode("utf-8", errors="replace"))
        base = urljoin(page_url, links.base or "")
        candidates = [urljoin(base, href) for _, _, href in sorted(links.found, key=lambda f: f[:2], reverse=True)]
        url = page_url
    except (OSError, ValueError):
        pass
    for candidate in candidates[:5] + [urljoin(url, "/favicon.ico")]:
        try:
            with Image.open(io.BytesIO(_read(candidate)[1]), formats=FORMATS) as icon:
                return icon.convert("RGBA")
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return None
