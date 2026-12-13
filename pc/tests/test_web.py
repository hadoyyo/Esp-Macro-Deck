import io
from urllib.parse import unquote

import pytest
from flask.testing import FlaskClient
from PIL import Image

from deck import web
from deck.launcher import LaunchError
from deck.model import default_config, load, to_dict

TOKEN = "secret-token"
LOCAL = "http://127.0.0.1:8765"


class LocalClient(FlaskClient):
    def open(self, *args, headers=None, **kw):
        headers = {"Host": "127.0.0.1:8765", "X-Deck-Token": TOKEN, "Origin": LOCAL, **(headers or {})}
        return super().open(*args, headers=headers, **kw)


class FakeLink:
    def __init__(self):
        self.state, self.synced, self.shown, self.calibrated = "connected", True, [], 0

    def show(self, config):
        self.shown.append(config)

    def calibrate(self):
        self.calibrated += 1


@pytest.fixture
def link():
    return FakeLink()


@pytest.fixture
def client(tmp_path, link):
    store = web.Store(tmp_path / "config.json")
    app = web.create_app(store, link, TOKEN, tmp_path / "icons")
    app.test_client_class = LocalClient
    return app.test_client()


def png(size=(300, 200), color=(255, 0, 0)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


def config_with_link(url="https://github.com"):
    data = to_dict(default_config())
    data["pages"][0][0] = {"id": "a1", "name": "GitHub", "color": "#24292f", "icon": None,
                           "action": {"kind": "url", "url": url, "browser": ""}}
    return data


@pytest.mark.parametrize("host", ["evil.com", "evil.com:8765", "127.0.0.1:9999", "127.0.0.1.evil.com:8765"])
def test_foreign_host_is_refused(client, host):
    assert client.get("/", headers={"Host": host}).status_code == 403
    assert client.get("/api/config", headers={"Host": host}).status_code == 403


def test_localhost_name_is_accepted(client):
    assert client.get("/api/config", headers={"Host": "localhost:8765"}).status_code == 200


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.com"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}])
def test_other_sites_are_refused(client, headers):
    assert client.post("/api/try", json={}, headers=headers).status_code == 403
    assert client.get("/api/apps", headers=headers).status_code == 403


@pytest.mark.parametrize("token", ["", "wrong"])
def test_changes_need_the_token(client, link, token, monkeypatch):
    launched = []
    monkeypatch.setattr(web, "launch", launched.append)
    headers = {"X-Deck-Token": token, "Origin": LOCAL}
    assert client.put("/api/config", json=config_with_link(), headers=headers).status_code == 403
    for path in ("try", "regrid", "icon", "icon/auto", "preview", "calibrate"):
        assert client.post(f"/api/{path}", json={}, headers=headers).status_code == 403, path
    assert link.shown == [] and launched == [] and link.calibrated == 0


def test_page_knows_the_screen_size(client, monkeypatch):
    assert 'data-screen="320x240"' in client.get("/").text
    monkeypatch.setattr(web.render, "SCREEN", (480, 320))
    assert 'data-screen="480x320"' in client.get("/").text


def test_page_carries_the_token_and_cannot_be_framed(client):
    response = client.get("/", headers={"X-Deck-Token": ""})
    assert response.status_code == 200
    assert TOKEN in response.text
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_save_writes_the_file_and_updates_the_deck(client, link, tmp_path):
    response = client.put("/api/config", json=config_with_link())
    assert response.status_code == 200
    assert to_dict(load(tmp_path / "config.json")) == config_with_link()
    assert to_dict(link.shown[-1]) == config_with_link()
    assert client.get("/api/config").json == config_with_link()


def test_bad_link_changes_nothing(client, link, tmp_path):
    client.put("/api/config", json=config_with_link())
    before = (tmp_path / "config.json").read_bytes()
    response = client.put("/api/config", json=config_with_link("javascript:alert(1)"))
    assert response.status_code == 400
    assert response.json == {"error": "bad_url", "params": {}}
    assert (tmp_path / "config.json").read_bytes() == before
    assert len(link.shown) == 1


def test_body_that_is_not_json(client):
    assert client.put("/api/config", data="{", content_type="application/json").status_code == 400


def test_regrid_answers_without_saving(client, link):
    response = client.post("/api/regrid", json={"config": config_with_link(), "grid": "4x3"})
    assert response.json["grid"] == "4x3" and len(response.json["pages"][0]) == 12
    assert client.get("/api/config").json["grid"] == "3x2"


def test_regrid_overflow_explains_why(client):
    cell = config_with_link()["pages"][0][0]
    full = {"grid": "4x3", "pages": [[dict(cell, id=f"b{p}-{s}") for s in range(12)] for p in range(8)]}
    response = client.post("/api/regrid", json={"config": full, "grid": "2x2"})
    assert response.status_code == 409
    assert response.json["error"] == "too_many_buttons"
    assert response.json["params"]["count"] == 96


def test_uploaded_picture_becomes_a_small_png(client, tmp_path):
    response = client.post("/api/icon", data={"file": (io.BytesIO(png((2000, 1000))), "x.png")})
    with Image.open(tmp_path / "icons" / response.json["icon"]) as icon:
        assert (icon.format, icon.mode, icon.size) == ("PNG", "RGBA", (192, 96))


def test_text_pretending_to_be_a_picture(client, tmp_path):
    response = client.post("/api/icon", data={"file": (io.BytesIO(b"hello"), "x.png")})
    assert response.status_code == 400
    assert not list((tmp_path / "icons").glob("*"))


def test_unsupported_format(client):
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, "TIFF")
    assert client.post("/api/icon", data={"file": (io.BytesIO(buffer.getvalue()), "x.png")}).status_code == 400


def test_too_large_file(client):
    response = client.post("/api/icon", data={"file": (io.BytesIO(bytes(6 * 1024 * 1024)), "x.png")})
    assert response.status_code == 413
    assert response.json["error"] == "file_too_large"


@pytest.mark.parametrize("action,source", [
    ({"kind": "app", "app_id": "A!A"}, "app_icon"),
    ({"kind": "url", "url": "https://x.pl", "browser": ""}, "fetch_favicon"),
    ({"kind": "path", "path": "C:\\x.exe", "args": ""}, "file_icon"),
])
def test_automatic_icon(client, monkeypatch, tmp_path, action, source):
    monkeypatch.setattr(web, source, lambda _target: Image.new("RGBA", (96, 96), (0, 0, 255, 255)))
    name = client.post("/api/icon/auto", json={"action": action}).json["icon"]
    assert (tmp_path / "icons" / name).exists()
    monkeypatch.setattr(web, source, lambda _target: None)
    assert client.post("/api/icon/auto", json={"action": action}).json == {"icon": None, "dark": False}


def test_preview_is_the_deck_tile(client):
    cell = config_with_link()["pages"][0][0]
    response = client.post("/api/preview", json={"grid": "3x2", "button": cell})
    assert response.mimetype == "image/png"
    assert Image.open(io.BytesIO(response.data)).size == (106, 104)
    assert "X-Short-Name" not in response.headers


def test_preview_tells_when_the_name_is_cut(client):
    cell = dict(config_with_link()["pages"][0][0], name="Zażółć gęślą jaźń")
    response = client.post("/api/preview", json={"grid": "4x3", "button": cell})
    short = unquote(response.headers["X-Short-Name"])
    assert short.startswith("Zaż") and short.endswith("…") and len(short) < 17


def test_uploaded_icon_is_recognisable(client, monkeypatch):
    own = client.post("/api/icon", data={"file": (io.BytesIO(png()), "x.png")}).json["icon"]
    monkeypatch.setattr(web, "app_icon", lambda _id: Image.new("RGBA", (9, 9), (0, 0, 255, 255)))
    automatic = client.post("/api/icon/auto", json={"action": {"kind": "app", "app_id": "A"}}).json["icon"]
    assert own.startswith("own-") and automatic.startswith("auto-")


def test_try_reports_the_reason(client, monkeypatch):
    def refuse(_action):
        raise LaunchError("path_missing", path="C:\\x")
    monkeypatch.setattr(web, "launch", refuse)
    response = client.post("/api/try", json={"action": {"kind": "app", "app_id": "x"}})
    assert (response.status_code, response.json) == (422, {"error": "path_missing", "params": {"path": "C:\\x"}})


def test_try_launches(client, monkeypatch):
    launched = []
    monkeypatch.setattr(web, "launch", launched.append)
    action = {"kind": "app", "app_id": "x"}
    assert client.post("/api/try", json={"action": action}).status_code == 200
    assert launched == [action]


def test_calibration_needs_a_connected_deck(client, link):
    assert client.post("/api/calibrate").status_code == 200
    link.state = "searching"
    assert client.post("/api/calibrate").status_code == 409
    assert link.calibrated == 1


def test_status(client):
    assert client.get("/api/status").json == {"state": "connected", "synced": True}


def test_press_on_the_deck_launches_and_reports(tmp_path, monkeypatch):
    store = web.Store(tmp_path / "config.json")
    from deck.model import from_dict
    store.save(from_dict(config_with_link()))
    launched = []
    monkeypatch.setattr(web, "launch", launched.append)
    assert store.press(0, 0) == 1
    assert launched == [config_with_link()["pages"][0][0]["action"]]
    assert store.press(0, 1) == 2
    assert store.press(7, 11) == 2

    def refuse(_action):
        raise LaunchError("x")
    monkeypatch.setattr(web, "launch", refuse)
    assert store.press(0, 0) == 0


@pytest.mark.parametrize("ink,background,dark", [
    ((20, 20, 24, 255), (0, 0, 0, 0), True),
    ((240, 240, 240, 255), (0, 0, 0, 0), False),
    ((20, 20, 24, 255), (255, 255, 255, 255), False),
])
def test_dark_icon_is_marked(client, monkeypatch, ink, background, dark):
    image = Image.new("RGBA", (96, 96), background)
    image.paste(ink, (20, 20, 76, 76))
    monkeypatch.setattr(web, "fetch_favicon", lambda _url: image)
    answer = client.post("/api/icon/auto", json={"action": {"kind": "url", "url": "https://x.pl", "browser": ""}})
    assert answer.json["dark"] is dark
