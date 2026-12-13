"""Site icons: validate and re-encode uploads, and find the favicon of a web page."""

from __future__ import annotations

import io
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx
from PIL import Image, UnidentifiedImageError

from .db import Invalid, TooLarge

MAX_UPLOAD = 1024 * 1024
SIZE = 128
ALLOWED = {"PNG", "JPEG", "WEBP", "ICO"}
MAX_PIXELS = 4096 * 4096


def to_png128(data: bytes) -> bytes:
    """Any PNG/JPEG/WebP/ICO → a 128 px square PNG (transparent padding). Raises Invalid / TooLarge."""
    if len(data) > MAX_UPLOAD:
        raise TooLarge("That image is larger than 1 MB.")
    if not data:
        raise Invalid("The file is empty.")
    try:
        im = Image.open(io.BytesIO(data))
        fmt = im.format
        if fmt not in ALLOWED:
            raise Invalid("Use a PNG, JPEG, WebP or ICO image.")
        if im.width * im.height > MAX_PIXELS:
            raise Invalid("That image has too many pixels.")
        im.load()
        im = im.convert("RGBA")
    except Invalid:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise Invalid("Use a PNG, JPEG, WebP or ICO image.") from None
    scale = SIZE / max(im.size)
    w, h = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = im.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    canvas.paste(im, ((SIZE - w) // 2, (SIZE - h) // 2))
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[int, str]] = []   # (priority, href)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "link":
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        rels = a.get("rel", "").lower().split()
        href = a.get("href", "").strip()
        if not href or href.startswith("data:") or not any(r in ("icon", "apple-touch-icon") for r in rels):
            return
        if href.lower().split("?")[0].endswith(".svg") or "svg" in a.get("type", "").lower():
            return
        self.found.append((0 if "apple-touch-icon" in rels else 1, href))


def icon_urls(page: bytes | None, base: str) -> list[str]:
    """Candidate icon URLs for a page: apple-touch-icon first, then <link rel=icon>, then /favicon.ico."""
    urls: list[str] = []
    if page:
        p = _Links()
        try:
            p.feed(page.decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001 - broken HTML must never break a check
            pass
        urls = [urljoin(base, href) for _, href in sorted(p.found, key=lambda x: x[0])]
    parts = urlsplit(base)
    urls.append(f"{parts.scheme}://{parts.netloc}/favicon.ico")
    seen: list[str] = []
    for u in urls:
        if u.startswith(("http://", "https://")) and u not in seen:
            seen.append(u)
    return seen[:5]


async def fetch_auto(client: httpx.AsyncClient, base: str, page: bytes | None, timeout: float = 6.0) -> bytes | None:
    """Find and convert the site's favicon. None when nothing usable was found."""
    for url in icon_urls(page, base):
        try:
            async with client.stream("GET", url, timeout=timeout) as r:
                if r.status_code != 200:
                    continue
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > MAX_UPLOAD:
                        break
            return to_png128(bytes(buf))
        except (httpx.HTTPError, Invalid, TooLarge, ValueError):
            continue
    return None
