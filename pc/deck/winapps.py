import contextlib
import ctypes as C
import functools
import re
import winreg
from ctypes import wintypes as W
from dataclasses import dataclass

import pythoncom
import win32com.client
from PIL import Image

APPS_FOLDER = "shell:AppsFolder\\"
UNINSTALLER = re.compile(r"(uninstall|odinstaluj|usuń)\b", re.IGNORECASE)
NOT_APPS = (".url", ".html", ".htm", ".txt", ".pdf", ".chm", ".rtf", ".zip")


@dataclass(frozen=True)
class App:
    app_id: str
    name: str


@dataclass(frozen=True)
class Browser:
    id: str
    name: str
    exe: str


def uses_com(function):
    @functools.wraps(function)
    def wrapper(*args, **kw):
        pythoncom.CoInitialize()
        try:
            return function(*args, **kw)
        finally:
            pythoncom.CoUninitialize()
    return wrapper


@uses_com
def _all_items() -> list[App]:
    items = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items()
    return [App(item.Path, item.Name) for item in items]


def list_apps() -> list[App]:
    apps = _all_items()
    apps = [a for a in apps if a.name and not a.app_id.lower().startswith(("http:", "https:"))
            and not a.app_id.lower().endswith(NOT_APPS)]
    return sorted(apps, key=lambda a: (bool(UNINSTALLER.match(a.name)), a.name.casefold()))


def list_browsers() -> list[Browser]:
    found = {}
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        base = r"SOFTWARE\Clients\StartMenuInternet"
        try:
            with winreg.OpenKey(root, base) as key:
                names = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            continue
        for name in names:
            if name.upper() == "IEXPLORE.EXE":
                continue
            with contextlib.suppress(OSError):
                label = winreg.QueryValue(root, rf"{base}\{name}") or name
                exe = winreg.QueryValue(root, rf"{base}\{name}\shell\open\command").strip().strip('"')
                found[name] = Browser(name, label, exe)
    return sorted(found.values(), key=lambda b: b.name.casefold())


class _GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]


class _SIZE(C.Structure):
    _fields_ = [("cx", C.c_long), ("cy", C.c_long)]


class _BITMAP(C.Structure):
    _fields_ = [("type", C.c_long), ("width", C.c_long), ("height", C.c_long), ("stride", C.c_long),
                ("planes", W.WORD), ("bpp", W.WORD), ("bits", C.c_void_p)]


_ole32, _shell32, _gdi32 = C.OleDLL("ole32"), C.OleDLL("shell32"), C.WinDLL("gdi32")
_shell32.SHCreateItemFromParsingName.argtypes = [C.c_wchar_p, C.c_void_p, C.c_void_p, C.c_void_p]
_gdi32.GetObjectW.argtypes = [W.HANDLE, C.c_int, C.c_void_p]
_gdi32.GetBitmapBits.argtypes = [W.HANDLE, C.c_long, C.c_void_p]
_gdi32.DeleteObject.argtypes = [W.HANDLE]
_IID = _GUID()
_ole32.CLSIDFromString(C.c_wchar_p("{bcc18b79-ba16-442f-80c4-8a59c30c463b}"), C.byref(_IID))
_GetImage = C.WINFUNCTYPE(C.HRESULT, C.c_void_p, _SIZE, C.c_int, C.POINTER(W.HANDLE))
_Release = C.WINFUNCTYPE(C.c_ulong, C.c_void_p)
_ICON_ONLY = 0x4


@contextlib.contextmanager
def _shell_item(name: str):
    pointer = C.c_void_p()
    _shell32.SHCreateItemFromParsingName(name, None, C.byref(_IID), C.byref(pointer))
    table = C.cast(C.cast(pointer, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))
    try:
        yield pointer, table
    finally:
        _Release(table[2])(pointer)


@uses_com
def app_exists(app_id: str) -> bool:
    try:
        with _shell_item(APPS_FOLDER + app_id):
            return True
    except OSError:
        return False


def app_icon(app_id: str, size: int = 96) -> Image.Image | None:
    return _icon(APPS_FOLDER + app_id, size)


def file_icon(path: str, size: int = 96) -> Image.Image | None:
    return _icon(path, size)


@uses_com
def _icon(name: str, size: int) -> Image.Image | None:
    try:
        with _shell_item(name) as (pointer, table):
            handle = W.HANDLE()
            _GetImage(table[3])(pointer, _SIZE(size, size), _ICON_ONLY, C.byref(handle))
    except OSError:
        return None
    try:
        info = _BITMAP()
        _gdi32.GetObjectW(handle, C.sizeof(info), C.byref(info))
        if info.bpp != 32:
            return None
        pixels = C.create_string_buffer(info.stride * info.height)
        _gdi32.GetBitmapBits(handle, len(pixels), pixels)
    finally:
        _gdi32.DeleteObject(handle)
    return Image.frombuffer("RGBA", (info.width, info.height), pixels.raw, "raw", "BGRA", info.stride, 1).copy()
