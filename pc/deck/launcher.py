import ctypes
import os
import subprocess

import pywintypes
from win32com.shell import shell, shellcon

from .errors import UserError
from .winapps import APPS_FOLDER, app_exists, list_browsers, uses_com


class LaunchError(UserError):
    pass


def launch(action: dict) -> None:
    try:
        if action["kind"] == "app":
            if not app_exists(action["app_id"]):
                raise LaunchError("app_missing")
            _shell_open(APPS_FOLDER + action["app_id"])
        elif action["kind"] == "url":
            _open_link(action["url"], action.get("browser", ""))
        elif action["kind"] == "path":
            path = os.path.expandvars(action["path"])
            if not os.path.exists(path):
                raise LaunchError("path_missing", path=path)
            _shell_open(path, action.get("args", ""), None if os.path.isdir(path) else os.path.dirname(path))
        else:
            raise LaunchError("no_target")
    except OSError as error:
        raise LaunchError("windows_refused", reason=str(error)) from error


def _open_link(url: str, browser_id: str) -> None:
    if not browser_id:
        _shell_open(url)
        return
    browser = next((b for b in list_browsers() if b.id == browser_id), None)
    if browser is None:
        raise LaunchError("browser_missing")
    _spawn([browser.exe, url])


@uses_com
def _shell_open(target: str, args: str = "", folder: str | None = None) -> None:
    _allow_window_in_front()
    try:
        shell.ShellExecuteEx(
            fMask=shellcon.SEE_MASK_FLAG_NO_UI | 0x100,
            lpFile=target, lpParameters=args, lpDirectory=folder or "", nShow=1)
    except pywintypes.error as error:
        raise OSError(error.strerror) from error


def _spawn(argv: list[str]) -> None:
    _allow_window_in_front()
    subprocess.Popen(argv, close_fds=True)


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("data", ctypes.c_ulonglong * 4)]


def _allow_window_in_front() -> None:
    event = _Input()
    ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event))
    ctypes.windll.user32.AllowSetForegroundWindow(ctypes.c_ulong(-1))
