import json

from webyard import cli
from webyard.config import Settings
from webyard.db import DB
from webyard.store import Store


def test_import_adds_sites(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WEBYARD_DATA", str(tmp_path))
    f = tmp_path / "sites.json"
    f.write_text(json.dumps({"version": 1, "sites": [
        {"id": "a", "name": "A", "url": "http://100.64.0.1:8001/", "group": "Tools"},
        {"name": "B", "url": "http://100.64.0.1:8002/", "check": {"kind": "tcp"}}]}))
    assert cli.main(["import", str(f)]) == 0
    assert "Added 2" in capsys.readouterr().out
    assert cli.main(["import", str(f)]) == 0
    assert "updated 2" in capsys.readouterr().out
    st = Settings.from_env()
    names = sorted(s["name"] for s in Store(DB(st.data / "webyard.sqlite"), st.data).export()["sites"])
    assert names == ["A", "B"]
