# <img width="36" align="absbottom" src="./pc/deck/static/icon.svg" alt=""/> Esp-Macro-Deck (EMD)

## Table of Contents
- 🚀 [Project Overview](#project-overview)
- ✨ [Features](#features)
- 🧩 [How It Works](#how-it-works)
- 💻 [Technologies](#technologies)
- 📋 [Requirements](#requirements)
- 🔌 [Wiring](#wiring)
- 🛠️ [Setup Instructions](#setup-instructions)
- 📖 [Usage](#usage)
- 📐 [Other Displays](#other-displays)
- 💡 [Backlight Control](#backlight-control-optional)
- 🩺 [Troubleshooting](#troubleshooting)
- 🧪 [Development](#development)
- 📸 [Screenshots](#screenshots)

## Project Overview
Esp-Macro-Deck turns an ESP32 and a 2.8″ touch display into a panel with shortcuts for a Windows PC. Touching an icon opens a program, a website, a file or a folder. The buttons are edited in a browser, so nothing has to be uploaded to the board again after a change.

The deck is connected with a single USB cable, which provides both power and communication. It needs no Wi-Fi, no account and no cloud service.

> [!NOTE]  
> The program on the computer works only on Windows. The settings page is available in English and Polish.

## Features

**Deck**
- 👆 Opens apps, websites, files and folders with one touch
- 🔲 Three grids: 2 × 2, 3 × 2 and 4 × 3
- 📄 Up to 8 pages, switched with on-screen arrows
- ✅ Green or red frame showing whether Windows accepted the command
- 🌙 Idle screen turns off after a chosen time, and the first touch only wakes it up
- 🔄 Reconnects by itself after unplugging the cable or restarting the computer

**Settings page**
- 🔍 Searchable list of installed apps, with the name and icon filled in automatically
- 🌐 Website icons downloaded directly from the given page
- 🖱️ Drag and drop between places and pages, with full keyboard support
- 🖼️ Custom icons (PNG, JPG, WEBP, ICO) and background colours
- 👀 Preview that uses exactly the same pictures as the deck
- 🌗 Light and dark theme

## How It Works

```
┌──────────────────────┐        USB cable         ┌──────────────────────┐
│ Program on Windows   │  ── finished tiles ───>  │ ESP32 with display   │
│ settings, icons,     │                          │ shows the tiles,     │
│ opening programs     │  <── page + position ──  │ reports touches      │
└──────────▲───────────┘                          └──────────────────────┘
           │ http://127.0.0.1:8765
┌──────────┴───────────┐
│ Settings in browser  │
└──────────────────────┘
```

The program runs next to the Windows clock. It keeps the settings, draws every tile and opens things. The ESP32 only shows the finished pictures and sends back which button was touched, so it never knows what a button opens.

Data is sent in frames with a checksum, and every tile has to be confirmed by the deck. A damaged frame is sent again.

> [!IMPORTANT]  
> The settings page listens only on `127.0.0.1` and is not visible in the network. It rejects requests coming from other websites, and every change needs a token generated at each start of the program.

## Technologies
**Deck**
- C++ (Arduino)
- TFT_eSPI

**Program**
- Python
- Flask
- Pillow
- pyserial
- pystray
- pywin32

**Settings page**
- HTML
- CSS
- JavaScript (no external libraries)

## Requirements

**Hardware**
- 1 × ESP32-WROVER-E (a board with PSRAM)
- 1 × 2.8″ TFT SPI display 240 × 320 with the ILI9341 driver **and** the XPT2046 touch controller (for other sizes see [Other Displays](#other-displays))
- 1 × USB cable that transfers data
- 12 × jumper wire
- 1 × resistor 1 kΩ (optional, for switching the backlight off)

**Software** versions used for development:
- Windows 11
- Arduino IDE 1.8.19
- esp32 board package by Espressif 3.3.7
- TFT_eSPI 2.5.43
- Python 3.12

> [!WARNING]  
> Compatibility with other versions has not been tested. `install.bat` looks specifically for Python 3.12.

## Wiring

> [!CAUTION]  
> Connect the wires with the USB cable unplugged, and make sure 3.3V and GND are not swapped. If the board has a camera module, remove it, because it shares pins with the display.

| Display pin | ESP32 pin | Purpose |
|---|---|---|
| VCC | 3.3V | power |
| GND | GND | ground |
| CS | 15 | display select |
| RESET | 4 | display reset |
| DC | 2 | data / command |
| SDI (MOSI) | 23 | data to the display |
| SCK | 18 | clock |
| LED | 3.3V, or 32 through a 1 kΩ resistor | backlight, see [Backlight Control](#backlight-control-optional) |
| SDO (MISO) | – | leave unconnected, it disturbs the touch readings |
| T_CLK | 18 | touch clock, shared with SCK |
| T_CS | 33 | touch select |
| T_DIN | 23 | data to the touch controller, shared with SDI |
| T_DO | 19 | data from the touch controller |
| T_IRQ | – | leave unconnected |

Two wires go to each of the pins 18 and 23, and also to 3.3V when LED is connected there. On a breadboard, put both in the same row.

<img src="./img/wiring.webp" width="60%" alt="Wiring diagram with LED connected to 3.3V"/>

> [!NOTE]  
> The diagrams show an ESP32-WROOM-32 board. On a WROVER board the pins may be in other places, so follow the pin labels, not their position.

## Setup Instructions

### 1. Prepare the Arduino IDE
1. Open **File → Preferences** and add this address to **Additional Boards Manager URLs**:
```
https://espressif.github.io/arduino-esp32/package_esp32_index.json
```
2. In **Tools → Board → Boards Manager** install **esp32** by Espressif Systems.
3. In **Tools → Manage Libraries** install **TFT_eSPI** by Bodmer.

> [!NOTE]  
> There is no need to edit `User_Setup.h` in the TFT_eSPI library. The display settings are in `tft_setup.h` next to the sketch.

### 2. Upload the sketch
1. Download or clone this repository.
2. Open `firmware/esp_macro_deck/esp_macro_deck.ino`.
3. Choose **Tools → Board → ESP32 Wrover Module** and the port of the board.
4. Click **Upload**.
5. When the deck shows arrows in the corners, touch them one after another. The calibration is saved on the board.

After that the deck shows **No connection to the computer**. This is correct, because the program is not running yet.

### 3. Install the program
1. Install [Python 3.12](https://www.python.org/downloads/).
2. Run `install.bat`. It creates a separate Python environment in the `.venv` folder, installs the required packages and starts the program.
3. On the first start the settings page opens in the browser. Later it is available at [http://127.0.0.1:8765](http://127.0.0.1:8765).
4. Right-click the icon next to the Windows clock and choose **Start with Windows** to start the program with the system.

> [!TIP]  
> Windows may hide the icon. Click the **^** arrow next to the clock and drag it onto the taskbar.

## Usage

### Adding a button
1. Click an empty place in the preview.
2. Choose what it opens: **App**, **Website** or **File or folder**.
3. Pick an app from the list, or paste an address or a path. The name and icon are filled in automatically and can be changed.
4. Click **Try it** to check the button, then **Save** to send the changes to the deck.

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| Arrow keys | select a button in the preview |
| Ctrl + arrow | move the selected button |
| Delete | delete the selected button |
| Ctrl + Z | undo the last deletion, move between pages or grid change |
| Ctrl + S | save |

### Menu next to the clock

<img src="./img/tray.png" alt="Esp-Macro-Deck icon next to the Windows clock with the text: connected"/>

Click the icon to open the settings page, or right-click it to open the menu. Point at it to see whether the deck is connected.

| Option | Action |
|---|---|
| Settings | opens the settings page |
| Start with Windows | turns automatic start on or off |
| Pause connection | releases the USB port, for example to upload a sketch |
| Quit | closes the program |

> [!IMPORTANT]  
> The program keeps the serial port open. Choose **Pause connection** before uploading a sketch from the Arduino IDE, and choose it again afterwards.

### Your data
Buttons and icons are stored in the `data` folder, which is excluded from git. To move the settings to another computer, copy this folder. Apps installed under a different identifier have to be picked again.

## Other Displays
The project was built for a 320 × 240 display with the ILI9341 driver. Other SPI displays can be used if they have the **XPT2046** touch controller. The resolution and the driver name are usually given in the seller's description or printed on the back of the module.

| Resolution | Typical sizes | What to change |
|---|---|---|
| 320 × 240 | 2.4″, 2.8″, 3.2″ | nothing, or only the driver (step 1) |
| 480 × 320 | 3.5″, 4.0″ | steps 1–3 |
| smaller than 320 × 240 or larger than 480 × 320 | – | not supported |

> [!WARNING]  
> Only the 320 × 240 ILI9341 display has been tested on real hardware. The sketch also compiles for the other drivers listed below, but the picture and touch have not been checked on them.

**1. Choose the driver** in `firmware/esp_macro_deck/tft_setup.h`. Replace `ILI9341_DRIVER` with the one that matches the display:
```cpp
#define ILI9341_DRIVER
```

| Driver chip | Line to use |
|---|---|
| ILI9341 | `#define ILI9341_DRIVER` |
| ST7789 | `#define ST7789_DRIVER` |
| ILI9488 | `#define ILI9488_DRIVER` |
| ST7796 | `#define ST7796_DRIVER` |

**2. Set the size on the deck** in the same file. The deck works horizontally, so the longer side is the width:
```cpp
#define DECK_WIDTH  480
#define DECK_HEIGHT 320
```

**3. Set the same size in the program** in `pc/deck/render.py`:
```python
SCREEN = (480, 320)
```

**4. Upload the sketch again**, then choose **Quit** in the menu next to the clock and start the program with `install.bat`.

**5. Calibrate the touch** with the **Calibrate touch** button on the settings page.

The tiles, icons, text and preview adjust to the new size. Saved buttons stay as they are. A page on a 480 × 320 screen has twice as much data, so sending changes takes about twice as long.

If the colours are inverted, add `#define TFT_INVERSION_ON` or `#define TFT_INVERSION_OFF` to `tft_setup.h`. If red and blue are swapped, add `#define TFT_RGB_ORDER TFT_BGR` or `#define TFT_RGB_ORDER TFT_RGB` (not available for ILI9488).

> [!IMPORTANT]  
> Larger displays have a stronger backlight. Do the resistor test from the next section before connecting the LED pin to pin 32.

## Backlight Control (optional)
With the LED pin connected to 3.3V the idle screen turns black, but the backlight stays on. The sketch can switch the backlight off completely through **pin 32**, provided that the display module has its own backlight transistor. Not every module has one.

1. Unplug the USB cable and disconnect the LED pin from 3.3V.
2. Put a **1 kΩ resistor** between 3.3V and LED, plug the cable back in and look at the screen:
   - **The brightness has not changed:** the module has a transistor, go to the next step.
   - **The screen is very dim or dark:** connect LED directly to 3.3V again. This module cannot be controlled from pin 32.
3. Unplug the cable and move the other end of the resistor from 3.3V to **pin 32**:
```
pin 32 ──[ 1 kΩ ]── LED
```

<img src="./img/wiring-backlight.webp" width="60%" alt="Wiring diagram with LED connected to pin 32 through a 1 kΩ resistor"/>

Leave the resistor in place. It does not change the brightness, and it limits the current to about 3 mA, so the pin stays safe even if the test was read wrongly.

> [!IMPORTANT]  
> LED must not be connected to 3.3V and pin 32 at the same time. The VCC wire stays on 3.3V.

## Troubleshooting

| Problem | What to check |
|---|---|
| The screen is completely dark | VCC, GND and LED. The backlight does not depend on the code when LED is on 3.3V. |
| The screen is white | CS, DC and RESET, and whether the driver in `tft_setup.h` matches the display |
| The picture is correct, but touch does not work | T_DO and T_CS, and whether SDO is disconnected. Some modules are sold without the touch controller. |
| Touch works in the wrong places | **Calibrate touch** on the settings page |
| "No PSRAM found" on the screen | the board has to have PSRAM, and **ESP32 Wrover Module** has to be selected |
| "Looking for the deck" on the settings page | the USB cable and whether another program, such as the Serial Monitor, is using the port |
| "The deck has a different screen size than the program" | `DECK_WIDTH` and `DECK_HEIGHT` in `tft_setup.h` and `SCREEN` in `render.py` have to be the same |
| "The deck is not taking data" | unplug the USB cable and plug it back in, the reset button is not enough |
| The board keeps disconnecting | another cable, another USB port, and the 3.3V and GND wires |
| Upload fails because the port is busy | **Pause connection** in the menu next to the clock |

The program writes its log to `data/deck.log`.

## Development

```
esp_macro_deck/
├── firmware/esp_macro_deck/   sketch for the ESP32
├── pc/
│   ├── deck/                  program for Windows
│   │   └── static/            settings page
│   └── tests/
├── tools/                     helper scripts
├── img/                       pictures used in this file
├── install.bat
├── requirements.txt
└── requirements-dev.txt
```

Install the test packages and run the tests from the main folder:
```
.venv\Scripts\python -m pip install -r requirements-dev.txt
cd pc
..\.venv\Scripts\python -m pytest
node --test tests/i18n.test.mjs tests/logic.test.mjs
```

The tests of the settings page need Node.js (22.14.0 was used). The connection is tested with a simulated deck, so no hardware is required.

The messages shown by the deck itself are stored as pictures. To change them, edit `tools/make_messages.py`, run it and upload the sketch again:
```
.venv\Scripts\python tools\make_messages.py
```

## Screenshots

### Light theme
![Settings page in the light theme](./img/settings-light.png)

### Dark theme
![Settings page in the dark theme](./img/settings-dark.png)

### Deck
<img src="./img/deck.jpg" width="50%" alt="Photo of the deck with six buttons on the display"/>
