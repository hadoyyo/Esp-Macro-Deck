import argparse
import ctypes
import logging
import logging.handlers
import secrets
import threading
import time
import webbrowser
from pathlib import Path

import pystray
import win32api
import win32event
import winerror
from PIL import Image, ImageDraw
from werkzeug.serving import make_server

from . import autostart
from .link import DeckLink
from .web import HOST, PORT, Store, create_app

DATA = Path(__file__).resolve().parents[2] / "data"
URL = f"http://{HOST}:{PORT}/"
TITLES = {"connected": "Esp-Macro-Deck: connected", "searching": "Esp-Macro-Deck: looking for the deck",
          "paused": "Esp-Macro-Deck: connection paused",
          "stuck": "Esp-Macro-Deck: unplug the USB cable and plug it back in",
          "mismatch": "Esp-Macro-Deck: the deck has a different screen size"}

log = logging.getLogger("deck")


def title(state: str) -> str:
    return TITLES[state]


def single_instance(name: str = "esp-macro-deck"):
    handle = win32event.CreateMutex(None, False, f"Local\\{name}")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32api.CloseHandle(handle)
        return None
    return handle


def answer_touch(store, link, page: int, slot: int) -> None:
    link.send_result(page, slot, store.press(page, slot))


def tray_picture() -> Image.Image:
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 63, 63), 14, fill="#18201d")
    for x, y, color in ((12, 14, "#5fc7ad"), (34, 14, "#e8eeeb"), (12, 34, "#e8eeeb"), (34, 34, "#5fc7ad")):
        draw.rounded_rectangle((x, y, x + 18, y + 16), 4, fill=color)
    return image


def run_tray(link: DeckLink) -> None:
    def toggle_autostart(_icon, _item):
        autostart.disable() if autostart.is_enabled() else autostart.enable()

    def toggle_pause(_icon, _item):
        link.resume() if link.state == "paused" else link.pause()

    icon = pystray.Icon("esp-macro-deck", tray_picture(), title(link.state), pystray.Menu(
        pystray.MenuItem("Settings", lambda: webbrowser.open(URL), default=True),
        pystray.MenuItem("Start with Windows", toggle_autostart, checked=lambda _item: autostart.is_enabled()),
        pystray.MenuItem("Pause connection", toggle_pause, checked=lambda _item: link.state == "paused"),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", lambda: icon.stop()),
    ))

    def keep_title():
        while True:
            if icon.title != title(link.state):
                icon.title = title(link.state)
                icon.update_menu()
            time.sleep(1)

    threading.Thread(target=keep_title, daemon=True).start()
    icon.run()


def main() -> None:
    options = argparse.ArgumentParser(prog="deck")
    options.add_argument("--data", type=Path, default=DATA, help="folder for settings and icons")
    options.add_argument("--no-tray", action="store_true", help="run without the icon next to the clock")
    options.add_argument("--no-deck", action="store_true", help="do not open any serial port")
    args = options.parse_args()

    running = single_instance()
    if running is None:
        webbrowser.open(URL)
        return

    args.data.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(args.data / "deck.log", maxBytes=200_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    first_start = not (args.data / "config.json").exists()
    store = Store(args.data / "config.json")
    icons = args.data / "icons"
    link = DeckLink(icon_dir=icons, on_touch=lambda page, slot: answer_touch(store, link, page, slot),
                    **({"find_ports": lambda: []} if args.no_deck else {}))
    link.show(store.config)

    try:
        server = make_server(HOST, PORT, create_app(store, link, secrets.token_urlsafe(32), icons), threaded=True)
    except (OSError, SystemExit):
        log.exception("port %s is taken", PORT)
        ctypes.windll.user32.MessageBoxW(
            None, f"Another program is using port {PORT}, so the settings page cannot start.", "Esp-Macro-Deck", 0x10)
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link.start()

    try:
        if args.no_tray:
            threading.Event().wait()
        else:
            if first_start:
                webbrowser.open(URL)
            run_tray(link)
    finally:
        link.stop()
