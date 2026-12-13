from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TEXTS = {
    "LOADING": ["Loading…"],
    "NO_LINK": ["No connection", "to the computer"],
    "CALIBRATION": ["Touch the arrows", "in the corners"],
    "NO_PSRAM": ["No PSRAM found", "Select board: ESP32 Wrover"],
}

out = ["#pragma once", "#include <Arduino.h>", "",
       "struct Message { uint16_t width, height; const uint8_t* pixels; };", ""]
font = ImageFont.truetype("segoeui.ttf", 22)
for name, lines in TEXTS.items():
    width = int(max(font.getlength(line) for line in lines)) + 4
    width += width % 2
    height = 32 * len(lines)
    image = Image.new("L", (width, height))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((width / 2, 32 * i + 16), line, fill=255, font=font, anchor="mm")
    grey = [value >> 4 for value in image.tobytes()]
    packed = [grey[i] << 4 | grey[i + 1] for i in range(0, len(grey), 2)]
    out.append(f"const uint8_t {name}_PIXELS[] PROGMEM = {{")
    out += ["  " + "".join(f"0x{v:02X}," for v in packed[i:i + 24]) for i in range(0, len(packed), 24)]
    out += ["};", f"const Message {name} = {{{width}, {height}, {name}_PIXELS}};", ""]
target = Path(__file__).resolve().parents[1] / "firmware" / "esp_macro_deck" / "messages.h"
target.write_text("\n".join(out), encoding="utf-8", newline="\n")
print(target, target.stat().st_size, "bytes")
