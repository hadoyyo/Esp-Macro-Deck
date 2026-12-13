import os
import sys

import pytest

from deck import app, autostart


def test_autostart_shortcut_points_to_this_program(tmp_path, monkeypatch):
    monkeypatch.setattr(autostart, "startup_folder", lambda: tmp_path)
    assert not autostart.is_enabled()
    autostart.enable()
    assert autostart.is_enabled()
    assert [f.name for f in tmp_path.iterdir()] == ["Esp-Macro-Deck.lnk"]
    target, arguments, folder = autostart.read_shortcut()
    assert os.path.basename(target).lower() == "pythonw.exe"
    assert os.path.dirname(target).lower() == os.path.dirname(sys.executable).lower()
    assert arguments == "-m deck"
    assert os.path.samefile(folder, os.path.dirname(os.path.dirname(app.__file__)))
    autostart.disable()
    assert not autostart.is_enabled()
    autostart.disable()


def test_second_copy_notices_the_first():
    name = f"esp-macro-deck-test-{os.getpid()}"
    first = app.single_instance(name)
    assert first
    assert app.single_instance(name) is None


def test_touch_sends_the_result_back(monkeypatch):
    sent = []

    class Link:
        def send_result(self, *args):
            sent.append(args)

    class Store:
        def press(self, page, slot):
            return 1
    app.answer_touch(Store(), Link(), 2, 3)
    assert sent == [(2, 3, 1)]


@pytest.mark.parametrize("state,text", [("connected", "connected"), ("searching", "looking for the deck"), ("paused", "paused"), ("stuck", "USB cable"), ("mismatch", "screen size")])
def test_tray_title(state, text):
    assert text in app.title(state)
    assert app.title(state).startswith("Esp-Macro-Deck: ")


def test_tray_menu_is_in_english(monkeypatch):
    shown = {}

    class Icon:
        def __init__(self, name, picture, title, menu):
            self.title, shown["menu"] = title, menu

        def run(self):
            shown["items"] = [item.text for item in shown["menu"] if item is not app.pystray.Menu.SEPARATOR]

    class Link:
        state = "connected"
    monkeypatch.setattr(app.pystray, "Icon", Icon)
    app.run_tray(Link())
    assert shown["items"] == ["Settings", "Start with Windows", "Pause connection", "Quit"]
