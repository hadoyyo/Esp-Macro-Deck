from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .model import GRIDS, Button

SCREEN = (320, 240)
BAR_HEIGHT = 32
BACKGROUND = (0, 0, 0)
EMPTY = (22, 24, 28)
GAP = 3


def tile_size(grid: str) -> tuple[int, int]:
    cols, rows = GRIDS[grid]
    return SCREEN[0] // cols, (SCREEN[1] - BAR_HEIGHT) // rows


@lru_cache
def label_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype("seguisb.ttf" if _has("seguisb.ttf") else "segoeui.ttf", size)


def _has(name: str) -> bool:
    try:
        ImageFont.truetype(name, 10)
        return True
    except OSError:
        return False


def fit_text(text: str, font: ImageFont.FreeTypeFont, width: int) -> str:
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text + "…") > width:
        text = text[:-1].rstrip()
    return text + "…"


def _open_icon(button: Button, icon_dir: Path, size: int) -> Image.Image | None:
    if not button.icon:
        return None
    try:
        with Image.open(icon_dir / button.icon) as source:
            icon = source.convert("RGBA")
    except (OSError, ValueError):
        return None
    scale = size / max(icon.size)
    return icon.resize((max(1, round(icon.width * scale)), max(1, round(icon.height * scale))),
                       Image.Resampling.LANCZOS)


def _rounded(size: tuple[int, int], color) -> Image.Image:
    big = Image.new("RGB", (size[0] * 4, size[1] * 4), BACKGROUND)
    ImageDraw.Draw(big).rounded_rectangle(
        (GAP * 4, GAP * 4, (size[0] - GAP) * 4 - 1, (size[1] - GAP) * 4 - 1), 40, fill=color)
    return big.resize(size, Image.Resampling.LANCZOS)


def render_tile(button: Button | None, size: tuple[int, int], icon_dir: Path) -> Image.Image:
    return draw_tile(button, size, icon_dir)[0]


def _scaled(pixels: int) -> int:
    return round(pixels * min(SCREEN[0] / 320, SCREEN[1] / 240))


def draw_tile(button: Button | None, size: tuple[int, int], icon_dir: Path) -> tuple[Image.Image, str]:
    width, height = size
    if button is None:
        return _rounded(size, EMPTY), ""

    color = tuple(int(button.color[i:i + 2], 16) for i in (1, 3, 5))
    tile = _rounded(size, color)
    draw = ImageDraw.Draw(tile)
    luminance = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    ink = (16, 16, 18) if luminance > 150 else (255, 255, 255)

    small = height < _scaled(80)
    name = button.name.strip()
    icon = _open_icon(button, icon_dir, _scaled(36 if small else 56) if name else height - 24)
    font = label_font(_scaled((12 if small else 15) if icon else (14 if small else 18)))
    text = fit_text(name, font, width - 2 * GAP - 8)

    if icon is None:
        draw.text((width / 2, height / 2), text, fill=ink, font=font, anchor="mm")
        return tile, text

    label_height = _scaled(16 if small else 22) if name else 0
    top = (height - label_height - icon.height) // 2
    tile.paste(icon, ((width - icon.width) // 2, top), icon)
    if name:
        draw.text((width / 2, top + icon.height + label_height / 2 + 1), text,
                  fill=ink, font=font, anchor="mm")
    return tile, text


def to_rgb565(image: Image.Image) -> bytes:
    raw = image.convert("RGB").tobytes()
    out = bytearray(len(raw) // 3 * 2)
    for i in range(len(raw) // 3):
        r, g, b = raw[3 * i], raw[3 * i + 1], raw[3 * i + 2]
        out[2 * i] = (g & 0x1C) << 3 | b >> 3
        out[2 * i + 1] = r & 0xF8 | g >> 5
    return bytes(out)
