"""Site icons: validate and re-encode uploads, and find the favicon of a web page."""

from __future__ import annotations

import asyncio
import io
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx
import resvg_py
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


def looks_svg(data: bytes) -> bool:
    return b"<svg" in data[:4096].lower()


def svg_to_png128(data: bytes) -> bytes:
    """A web page's SVG icon, drawn as the same 128 px PNG. Nothing outside the file is ever loaded."""
    text = data.decode("utf-8", "replace")
    if "<!entity" in text.lower() or any(not m.lower().startswith("data:")
                                         for m in re.findall(r"<(?:\w+:)?image\b[^>]*?href\s*=\s*[\"']\s*([^\"']*)", text, re.I | re.S)):
        raise Invalid("That SVG refers to other files.")
    try:
        return to_png128(bytes(resvg_py.svg_to_bytes(svg_string=text, width=SIZE * 2, height=SIZE * 2, skip_system_fonts=True)))
    except (ValueError, RuntimeError, OSError):
        raise Invalid("That SVG can't be drawn.") from None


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
        svg = href.lower().split("?")[0].endswith(".svg") or "svg" in a.get("type", "").lower()
        self.found.append((0 if "apple-touch-icon" in rels else 1 if svg else 2, href))


def icon_urls(page: bytes | None, base: str) -> list[str]:
    """Candidate icon URLs for a page: apple-touch-icon first, then an SVG icon, then other <link rel=icon>, then /favicon.ico."""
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
            data = bytes(buf)
            return await asyncio.to_thread(svg_to_png128 if len(data) <= MAX_UPLOAD and looks_svg(data) else to_png128, data)
        except (httpx.HTTPError, Invalid, TooLarge, ValueError):
            continue
    return None


async def fetch_page(client: httpx.AsyncClient, url: str, timeout: float = 6.0) -> tuple[str, bytes | None]:
    """(final URL, first part of the page), for sites whose check looks at another address than the app itself."""
    try:
        async with client.stream("GET", url, timeout=timeout) as r:
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) >= 256 * 1024:
                    break
            return str(r.url), bytes(buf)
    except (httpx.HTTPError, ValueError):
        return url, None
