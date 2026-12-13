import sys
from pathlib import Path

import win32com.client
from win32com.shell import shell, shellcon

from .winapps import uses_com

NAME = "Esp-Macro-Deck.lnk"


def startup_folder() -> Path:
    return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, None, 0))


def _shortcut():
    return win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(startup_folder() / NAME))


def is_enabled() -> bool:
    return (startup_folder() / NAME).exists()


@uses_com
def enable() -> None:
    link = _shortcut()
    link.TargetPath = str(Path(sys.executable).with_name("pythonw.exe"))
    link.Arguments = "-m deck"
    link.WorkingDirectory = str(Path(__file__).resolve().parents[1])
    link.Description = "Esp-Macro-Deck"
    link.Save()


def disable() -> None:
    (startup_folder() / NAME).unlink(missing_ok=True)


@uses_com
def read_shortcut() -> tuple[str, str, str]:
    link = _shortcut()
    return link.TargetPath, link.Arguments, link.WorkingDirectory
