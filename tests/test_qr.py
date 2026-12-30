from __future__ import annotations

import io

import pytest
from PIL import Image

from webyard.db import Invalid
from webyard.qr import qr_png

from .conftest import H

URL = "http://100.64.0.1:8830/app/"


@pytest.fixture
def site(owner):
    links = [{"label": "Website", "url": "https://app.example.com/"}, {"label": "API docs", "url": URL + "docs"}]
    return owner.post("/api/v1/sites", json={"name": "Surflex", "url": URL, "links": links}, headers=H).json()["site"]


def test_qr_of_the_address_and_of_each_link(owner, site):
    at = f"/api/v1/sites/{site['id']}/qr"
    r = owner.get(at)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.content == qr_png(URL)
    assert owner.get(at + "?link=0").content == qr_png("https://app.example.com/")
    assert owner.get(at + "?link=1").content == qr_png(URL + "docs")
    assert owner.get(at + "?link=2").status_code == 404
    assert owner.get(at + "?link=-1").status_code == 404


def test_qr_needs_a_sign_in_and_a_site(owner, site):
    assert owner.get("/api/v1/sites/nope/qr").status_code == 404
    owner.delete(f"/api/v1/sites/{site['id']}", headers=H)
    assert owner.get(f"/api/v1/sites/{site['id']}/qr").status_code == 404
    owner.cookies.clear()
    assert owner.get(f"/api/v1/sites/{site['id']}/qr").status_code == 401


def test_picture_is_big_black_on_white_with_a_quiet_zone():
    im = Image.open(io.BytesIO(qr_png(URL))).convert("L")
    assert im.width == im.height and 700 <= im.width <= 1000
    assert {c for _, c in im.getcolors()} == {0, 255}
    box = im.point(lambda p: 255 - p).getbbox()              # where the black is
    unit = (box[2] - box[0]) / 29                            # this address fits version 3, 29 squares wide
    assert box[0] == box[1] == im.width - box[2] == 4 * unit


def test_long_addresses():
    assert qr_png("https://example.com/" + "a" * 1980)       # the longest a site may have
    with pytest.raises(Invalid):
        qr_png("https://example.com/" + "अ" * 1980)
