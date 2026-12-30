"""A site's link as a QR code picture, drawn here: the address never leaves the server."""

from __future__ import annotations

import io

import segno

from .db import Invalid

SIZE = 1000     # about this many pixels wide, sharp on a phone and on a big screen


def qr_png(url: str) -> bytes:
    """Black on white with the full quiet zone, because many phone cameras can't read inverted or edge-to-edge codes."""
    try:
        code = segno.make(url, error="m", micro=False)
    except segno.DataOverflowError:
        try:
            code = segno.make(url, error="l", micro=False)
        except segno.DataOverflowError:
            raise Invalid("This link is too long for a QR code.") from None
    out = io.BytesIO()
    code.save(out, kind="png", border=4, scale=max(4, SIZE // code.symbol_size(border=4)[0]))
    return out.getvalue()
