import json
import os
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .errors import UserError

GRIDS = {"2x2": (2, 2), "3x2": (3, 2), "4x3": (4, 3)}
DEFAULT_GRID = "3x2"
MAX_PAGES = 8
MAX_NAME = 60
MAX_SLEEP = 240


class ConfigError(UserError):
    pass


@dataclass
class Button:
    id: str
    name: str
    color: str
    icon: str | None
    action: dict


@dataclass
class Config:
    grid: str
    pages: list[list[Button | None]]
    sleep: int = 0


def grid_size(grid: str) -> int:
    cols, rows = GRIDS[grid]
    return cols * rows


def default_config() -> Config:
    return Config(DEFAULT_GRID, [[None] * grid_size(DEFAULT_GRID)])


def regrid(config: Config, grid: str) -> Config:
    if grid not in GRIDS:
        raise ConfigError("unknown_grid")
    if grid == config.grid:
        return config
    size = grid_size(grid)
    buttons = [b for page in config.pages for b in page if b]
    if len(buttons) > size * MAX_PAGES:
        raise ConfigError("too_many_buttons", count=len(buttons), limit=size * MAX_PAGES, pages=MAX_PAGES, size=size)
    cells = buttons + [None] * (-len(buttons) % size or (0 if buttons else size))
    return Config(grid, [cells[i:i + size] for i in range(0, len(cells), size)], config.sleep)


def _text(value, field: str, limit: int, empty_ok: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or (not empty_ok and not value.strip()):
        raise ConfigError("text_length", field=field, limit=limit)
    return value


def check_action(data) -> dict:
    kind = data.get("kind") if isinstance(data, dict) else None
    if kind == "app":
        return {"kind": "app", "app_id": _text(data.get("app_id"), "program", 500)}
    if kind == "url":
        url = _text(data.get("url"), "link", 2000).strip()
        try:
            parts = urlsplit(url)
            valid = parts.scheme in ("http", "https") and bool(parts.hostname)
        except ValueError:
            valid = False
        if not valid:
            raise ConfigError("bad_url")
        return {"kind": "url", "url": url,
                "browser": _text(data.get("browser", ""), "browser", 200, empty_ok=True)}
    if kind == "path":
        return {"kind": "path", "path": _text(data.get("path"), "path", 1000).strip().strip('"'),
                "args": _text(data.get("args", ""), "args", 1000, empty_ok=True)}
    raise ConfigError("no_target")


def check_button(data) -> Button | None:
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ConfigError("bad_button")
    button_id, color, icon = data.get("id"), data.get("color"), data.get("icon")
    if not isinstance(button_id, str) or not re.fullmatch(r"[\w-]{1,40}", button_id):
        raise ConfigError("bad_button")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ConfigError("bad_button")
    if icon is not None and (not isinstance(icon, str) or not re.fullmatch(r"[\w-]{1,80}\.png", icon)):
        raise ConfigError("bad_button")
    return Button(button_id, _text(data.get("name"), "name", MAX_NAME, empty_ok=True),
                  color, icon, check_action(data.get("action")))


def from_dict(data) -> Config:
    if not isinstance(data, dict) or data.get("grid") not in GRIDS:
        raise ConfigError("unknown_grid")
    pages = data.get("pages")
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES:
        raise ConfigError("bad_page_count", max=MAX_PAGES)
    size = grid_size(data["grid"])
    if any(not isinstance(page, list) or len(page) != size for page in pages):
        raise ConfigError("bad_layout")
    sleep = data.get("sleep", 0)
    if type(sleep) is not int or not 0 <= sleep <= MAX_SLEEP:
        raise ConfigError("bad_sleep", max=MAX_SLEEP)
    return Config(data["grid"], [[check_button(cell) for cell in page] for page in pages], sleep)


def to_dict(config: Config) -> dict:
    return asdict(config)


def save(config: Config, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(to_dict(config), ensure_ascii=False, indent=2),
                         encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def load(path: Path) -> Config:
    if not path.exists():
        return default_config()
    try:
        return from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, ConfigError, RecursionError):
        os.replace(path, path.with_name(f"{path.stem}.broken-{time.time_ns()}.json"))
        return default_config()
