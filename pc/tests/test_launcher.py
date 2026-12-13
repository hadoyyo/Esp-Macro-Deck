import subprocess
import sys

import pytest

from deck import launcher, winapps
from deck.launcher import LaunchError, launch


@pytest.fixture
def system(monkeypatch):
    calls = []
    monkeypatch.setattr(launcher, "_shell_open", lambda target, args="", folder=None: calls.append(("shell", target, args)))
    monkeypatch.setattr(launcher, "_spawn", lambda argv: calls.append(("spawn", argv)))
    monkeypatch.setattr(launcher, "app_exists", lambda app_id: app_id == "Claude_x!Claude")
    monkeypatch.setattr(launcher, "list_browsers", lambda: [winapps.Browser("Chrome", "Google Chrome", r"C:\Program Files\chrome.exe")])
    return calls


def test_app_opens_through_the_apps_folder(system):
    launch({"kind": "app", "app_id": "Claude_x!Claude"})
    assert system == [("shell", "shell:AppsFolder\\Claude_x!Claude", "")]


def test_uninstalled_app_is_reported(system):
    with pytest.raises(LaunchError, match="app_missing"):
        launch({"kind": "app", "app_id": "Gone!App"})
    assert system == []


def test_missing_path_is_reported(system, tmp_path):
    with pytest.raises(LaunchError, match="path_missing.*gone.exe"):
        launch({"kind": "path", "path": str(tmp_path / "gone.exe"), "args": ""})
    assert system == []


def test_path_with_spaces_and_arguments(system, tmp_path):
    target = tmp_path / "my tool.exe"
    target.touch()
    launch({"kind": "path", "path": str(target), "args": '--open "a b" & calc'})
    assert system == [("shell", str(target), '--open "a b" & calc')]


def test_environment_variables_in_path(system, tmp_path, monkeypatch):
    monkeypatch.setenv("DECK_TEST", str(tmp_path))
    launch({"kind": "path", "path": "%DECK_TEST%", "args": ""})
    assert system == [("shell", str(tmp_path), "")]


def test_link_in_default_browser(system):
    launch({"kind": "url", "url": "https://github.com/a b", "browser": ""})
    assert system == [("shell", "https://github.com/a b", "")]


def test_link_in_chosen_browser_is_one_argument(system):
    launch({"kind": "url", "url": "https://x.pl/?a=1&b=2", "browser": "Chrome"})
    assert system == [("spawn", [r"C:\Program Files\chrome.exe", "https://x.pl/?a=1&b=2"])]


def test_removed_browser_is_reported(system):
    with pytest.raises(LaunchError, match="browser_missing"):
        launch({"kind": "url", "url": "https://x.pl", "browser": "Opera"})
    assert system == []


def test_system_refusal_becomes_launch_error(system, monkeypatch, tmp_path):
    def refuse(*_args, **_kw):
        raise OSError("Odmowa dostępu")
    monkeypatch.setattr(launcher, "_shell_open", refuse)
    with pytest.raises(LaunchError, match="windows_refused.*Odmowa"):
        launch({"kind": "path", "path": str(tmp_path), "args": ""})


def test_uninstallers_come_last(monkeypatch):
    names = ["Uninstall Node.js", "Steam", "Odinstaluj WPS Office", "Usuń Minecraft", "Arduino", "Usługi"]
    monkeypatch.setattr(winapps, "_all_items", lambda: [winapps.App(n, n) for n in names])
    assert [a.name for a in winapps.list_apps()] == [
        "Arduino", "Steam", "Usługi", "Odinstaluj WPS Office", "Uninstall Node.js", "Usuń Minecraft"]


@pytest.mark.windows
def test_real_app_list_and_icon():
    apps = winapps.list_apps()
    assert len(apps) > 50
    assert winapps.app_exists(apps[0].app_id)
    assert not winapps.app_exists("Nope_123!Nope")
    assert winapps.app_icon(apps[0].app_id, 96).size == (96, 96)
    assert winapps.app_icon("Nope_123!Nope", 96) is None


@pytest.mark.windows
def test_real_browsers():
    assert any("Edge" in b.name for b in winapps.list_browsers())


@pytest.mark.windows
def test_windows_objects_are_released_in_time():
    code = ("import pathlib, tempfile\n"
            "from deck import autostart, winapps\n"
            "autostart.startup_folder = lambda: pathlib.Path(tempfile.mkdtemp())\n"
            "autostart.enable(); autostart.read_shortcut(); winapps.list_apps(); winapps.app_icon('x')\n"
            "print('done')\n")
    result = subprocess.run([sys.executable, "-X", "faulthandler", "-c", code], capture_output=True, text=True, timeout=60)
    assert (result.stdout.strip(), result.stderr) == ("done", "")
