import pytest
from PIL import Image

from deck.model import Button
from deck.protocol import MAX_PAYLOAD
from deck import render
from deck.render import fit_text, label_font, render_tile, tile_size, to_rgb565


def button(name="Claude", color="#202830", icon=None):
    return Button("b1", name, color, icon, {"kind": "path", "path": "C:\\", "args": ""})


@pytest.mark.parametrize("grid,size", [("2x2", (160, 104)), ("3x2", (106, 104)), ("4x3", (80, 69))])
def test_tile_sizes(grid, size, tmp_path):
    assert tile_size(grid) == size
    assert render_tile(button(), size, tmp_path).size == size


def test_rgb565_is_little_endian():
    assert to_rgb565(Image.new("RGB", (2, 1), (255, 0, 0))) == b"\x00\xf8\x00\xf8"
    assert to_rgb565(Image.new("RGB", (1, 1), (0, 255, 0))) == b"\xe0\x07"
    assert to_rgb565(Image.new("RGB", (1, 1), (0, 0, 255))) == b"\x1f\x00"


def test_long_name_is_shortened_to_the_width():
    font = label_font(15)
    text = fit_text("Zażółć gęślą jaźń i jeszcze trochę", font, 90)
    assert text.startswith("Za") and text.endswith("…")
    assert font.getlength(text) <= 90


def test_short_name_stays_whole():
    assert fit_text("Claude", label_font(15), 90) == "Claude"


def test_name_never_touches_the_tile_edge(tmp_path):
    tile = render_tile(button("W" * 60, "#000000"), (80, 69), tmp_path)
    edge = [tile.getpixel((x, y)) for y in range(69) for x in (0, 79)]
    assert len(set(edge)) == 1


def test_icon_is_drawn(tmp_path):
    Image.new("RGBA", (96, 96), (255, 0, 0, 255)).save(tmp_path / "a.png")
    tile = render_tile(button(icon="a.png"), (106, 104), tmp_path)
    assert tile.getpixel((53, 40)) == (255, 0, 0)


def test_missing_or_broken_icon_shows_only_the_name(tmp_path):
    (tmp_path / "bad.png").write_text("not a picture")
    plain = render_tile(button(), (106, 104), tmp_path).tobytes()
    assert render_tile(button(icon="gone.png"), (106, 104), tmp_path).tobytes() == plain
    assert render_tile(button(icon="bad.png"), (106, 104), tmp_path).tobytes() == plain


def test_text_colour_follows_the_background(tmp_path):
    light = render_tile(button(color="#ffffff"), (106, 104), tmp_path).convert("L")
    dark = render_tile(button(color="#000000"), (106, 104), tmp_path).convert("L")
    centre = (20, 30, 86, 80)
    assert light.crop(centre).getextrema()[0] < 60
    assert dark.crop(centre).getextrema()[1] > 200


def test_empty_slot_is_dark(tmp_path):
    tile = render_tile(None, (106, 104), tmp_path)
    assert max(high for _, high in tile.getextrema()) < 60


@pytest.mark.parametrize("grid,size", [("2x2", (240, 144)), ("3x2", (160, 144)), ("4x3", (120, 96))])
def test_larger_screen_gets_larger_tiles_and_icons(grid, size, tmp_path, monkeypatch):
    Image.new("RGBA", (96, 96), (255, 0, 0, 255)).save(tmp_path / "a.png")

    def icon_width():
        tile = render_tile(button(icon="a.png"), tile_size(grid), tmp_path)
        row = [tile.getpixel((x, tile.height // 3)) for x in range(tile.width)]
        return row.count((255, 0, 0))
    normal = icon_width()
    monkeypatch.setattr(render, "SCREEN", (480, 320))
    assert tile_size(grid) == size
    assert icon_width() == pytest.approx(normal * 4 / 3, abs=1)


def test_largest_supported_tile_fits_in_a_frame(monkeypatch):
    monkeypatch.setattr(render, "SCREEN", (480, 320))
    width, height = tile_size("2x2")
    assert 6 + width * height * 2 <= MAX_PAYLOAD
