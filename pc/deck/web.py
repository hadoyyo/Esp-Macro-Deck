import hashlib
import hmac
import io
import threading
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, abort, jsonify, request
from PIL import Image, ImageStat
from werkzeug.exceptions import HTTPException

from . import model, render
from .favicon import fetch_favicon
from .launcher import LaunchError, launch
from .protocol import RESULT_EMPTY, RESULT_ERROR, RESULT_OK
from .winapps import app_icon, file_icon, list_apps, list_browsers

HOST, PORT = "127.0.0.1", 8765
STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 5 * 1024 * 1024
ICON_SIZE = 192


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.config = model.load(path)
        self._lock = threading.Lock()

    def save(self, config: model.Config) -> None:
        with self._lock:
            model.save(config, self.path)
            self.config = config

    def press(self, page: int, slot: int) -> int:
        pages = self.config.pages
        button = pages[page][slot] if page < len(pages) and slot < len(pages[page]) else None
        if button is None:
            return RESULT_EMPTY
        try:
            launch(button.action)
            return RESULT_OK
        except LaunchError:
            return RESULT_ERROR


def _save_icon(image: Image.Image | None, icon_dir: Path, prefix: str = "auto") -> str | None:
    if image is None:
        return None
    image = image.convert("RGBA")
    if max(image.size) > ICON_SIZE:
        image.thumbnail((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    name = f"{prefix}-{hashlib.sha256(buffer.getvalue()).hexdigest()[:24]}.png"
    icon_dir.mkdir(parents=True, exist_ok=True)
    (icon_dir / name).write_bytes(buffer.getvalue())
    return name


def _is_dark(image: Image.Image | None) -> bool:
    if image is None:
        return False
    alpha = image.convert("RGBA").getchannel("A").point(lambda a: 255 if a > 127 else 0)
    if alpha.getextrema() != (0, 255):
        return False
    return ImageStat.Stat(image.convert("L"), alpha).mean[0] < 70


def create_app(store: Store, link, token: str, icon_dir: Path) -> Flask:
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD + 10_000
    app.json.sort_keys = False
    hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

    @app.before_request
    def only_this_page():
        if request.headers.get("Host") not in hosts:
            abort(403)
        origin = request.headers.get("Origin")
        if origin is not None and origin.removeprefix("http://") not in hosts:
            abort(403)
        if request.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
            abort(403)
        if request.method != "GET" and not hmac.compare_digest(
                request.headers.get("X-Deck-Token", "").encode(), token.encode()):
            abort(403)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    def problem(status: int, code: str, **params):
        return jsonify(error=code, params=params), status

    @app.errorhandler(model.ConfigError)
    def bad_config(error):
        return problem(400, error.code, **error.params)

    @app.errorhandler(HTTPException)
    def http_error(error):
        codes = {400: "bad_data", 403: "no_access", 413: "file_too_large"}
        return problem(error.code, codes.get(error.code, "failed"))

    def body() -> dict:
        data = request.get_json()
        return data if isinstance(data, dict) else abort(400)

    @app.get("/")
    def page():
        html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{token}}", token)
        html = html.replace("{{screen}}", "{}x{}".format(*render.SCREEN))
        return Response(html, mimetype="text/html")

    @app.get("/api/config")
    def get_config():
        return jsonify(model.to_dict(store.config))

    @app.put("/api/config")
    def put_config():
        config = model.from_dict(body())
        store.save(config)
        link.show(config)
        return jsonify(model.to_dict(config))

    @app.post("/api/regrid")
    def regrid():
        data = body()
        config = model.from_dict(data.get("config"))
        try:
            return jsonify(model.to_dict(model.regrid(config, data.get("grid"))))
        except model.ConfigError as error:
            return problem(409, error.code, **error.params)

    @app.get("/api/apps")
    def apps():
        return jsonify([{"id": a.app_id, "name": a.name} for a in list_apps()])

    @app.get("/api/apps/icon")
    def icon_of_app():
        icon = app_icon(request.args.get("id", ""), 48)
        if icon is None:
            abort(404)
        response = _png(icon)
        response.headers["Cache-Control"] = "private, max-age=3600"
        return response

    @app.get("/api/browsers")
    def browsers():
        return jsonify([{"id": b.id, "name": b.name} for b in list_browsers()])

    @app.post("/api/icon")
    def upload_icon():
        upload = request.files.get("file") or abort(400)
        try:
            with Image.open(upload.stream, formats=("PNG", "JPEG", "WEBP", "ICO")) as image:
                return jsonify(icon=_save_icon(image, icon_dir, "own"))
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return problem(400, "bad_image")

    @app.post("/api/icon/auto")
    def automatic_icon():
        action = model.check_action(body().get("action"))
        if action["kind"] == "app":
            image = app_icon(action["app_id"])
        elif action["kind"] == "url":
            image = fetch_favicon(action["url"])
        else:
            image = file_icon(action["path"])
        return jsonify(icon=_save_icon(image, icon_dir), dark=_is_dark(image))

    @app.post("/api/preview")
    def preview():
        data = body()
        if data.get("grid") not in model.GRIDS:
            abort(400)
        button = model.check_button(data.get("button"))
        image, shown = render.draw_tile(button, render.tile_size(data["grid"]), icon_dir)
        response = _png(image)
        if button and shown != button.name.strip():
            response.headers["X-Short-Name"] = quote(shown)
        return response

    @app.post("/api/try")
    def try_button():
        try:
            launch(model.check_action(body().get("action")))
        except LaunchError as error:
            return problem(422, error.code, **error.params)
        return jsonify(ok=True)

    @app.post("/api/calibrate")
    def calibrate():
        if link.state != "connected":
            return problem(409, "not_connected")
        link.calibrate()
        return jsonify(ok=True)

    @app.get("/api/status")
    def status():
        return jsonify(state=link.state, synced=link.synced)

    return app


def _png(image: Image.Image) -> Response:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return Response(buffer.getvalue(), mimetype="image/png")
