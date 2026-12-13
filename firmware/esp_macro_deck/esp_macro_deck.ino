#include <Preferences.h>
#include <TFT_eSPI.h>
#include "frame.h"
#include "messages.h"

const uint32_t BAUD = 921600;
const uint16_t SCREEN_W = DECK_WIDTH, SCREEN_H = DECK_HEIGHT, BAR_H = 32, GRID_H = SCREEN_H - BAR_H;
static_assert(SCREEN_W >= 320 && SCREEN_H >= 240 && SCREEN_W / 2 * (GRID_H / 2) * 2 + 6 <= MAX_PAYLOAD,
              "Supported screens: from 320 x 240 to 480 x 320");
const uint8_t  MAX_PAGES = 8, MAX_SLOTS = 12;

const uint32_t LINK_TIMEOUT = 6000;
const uint32_t RESULT_TIME = 1000;
const uint32_t LAUNCH_PAUSE = 400;
const uint32_t TOUCH_INTERVAL = 15;
const uint16_t TOUCH_PRESSURE = 400;

const int NOTHING = -1, ARROW_LEFT = 100, ARROW_RIGHT = 101;

TFT_eSPI    tft;
Preferences settings;
FrameReader reader;

uint8_t   cols = 0, rows = 0, pages = 0, page = 0;
uint16_t  tileW = 0, tileH = 0;
uint16_t* tiles = nullptr;
bool      present[MAX_PAGES][MAX_SLOTS];

enum Screen { BOOT, OFFLINE, LOADING_TILES, GRID };
Screen   screen = BOOT;
uint32_t lastFrame = 0;

int      touched = NOTHING;
bool     waitRelease = false;
int      lastSample = NOTHING;
uint32_t lastSampleAt = 0, lastLaunch = 0;

int      resultSlot = NOTHING;
uint32_t resultAt = 0;

volatile bool calibrating = false;

bool     asleep = false;
uint32_t sleepAfter = 0;
uint32_t lastUse = 0;

void showMessage(const Message& message) {
  tft.fillScreen(TFT_BLACK);
  uint16_t line[SCREEN_W];
  int x = (SCREEN_W - message.width) / 2, y = (SCREEN_H - message.height) / 2;
  const uint8_t* source = message.pixels;
  for (int row = 0; row < message.height; row++) {
    for (int i = 0; i < message.width; i += 2, source++) {
      uint8_t left = (*source >> 4) * 17, right = (*source & 15) * 17;
      line[i] = tft.color565(left, left, left);
      line[i + 1] = tft.color565(right, right, right);
    }
    tft.pushImage(x, y + row, message.width, 1, line);
  }
}

uint16_t* tileData(uint8_t p, uint8_t slot) {
  return tiles + ((uint32_t)p * cols * rows + slot) * tileW * tileH;
}

int tileX(int slot) { return (SCREEN_W - cols * tileW) / 2 + (slot % cols) * tileW; }
int tileY(int slot) { return (slot / cols) * tileH; }

void drawTile(int slot) {
  if (present[page][slot]) tft.pushImage(tileX(slot), tileY(slot), tileW, tileH, tileData(page, slot));
  else tft.fillRect(tileX(slot), tileY(slot), tileW, tileH, TFT_BLACK);
}

void drawBorder(int slot, uint16_t color) {
  for (int i = 0; i < 4; i++)
    tft.drawRoundRect(tileX(slot) + 3 + i, tileY(slot) + 3 + i, tileW - 6 - 2 * i, tileH - 6 - 2 * i, 10 - i, color);
}

void drawArrow(int tipX, int middle, int direction) {
  const int SIZE = 8;
  const float THICKNESS = 2.5;
  int backX = tipX - direction * SIZE;
  tft.drawWideLine(backX, middle - SIZE, tipX, middle, THICKNESS, TFT_WHITE, TFT_BLACK);
  tft.drawWideLine(backX, middle + SIZE, tipX, middle, THICKNESS, TFT_WHITE, TFT_BLACK);
}

void drawBar() {
  tft.fillRect(0, GRID_H, SCREEN_W, BAR_H, TFT_BLACK);
  if (pages < 2) return;
  int middle = GRID_H + BAR_H / 2;
  drawArrow(23, middle, -1);
  drawArrow(SCREEN_W - 24, middle, 1);
  for (int i = 0; i < pages; i++) {
    int x = SCREEN_W / 2 - (pages - 1) * 8 + i * 16;
    if (i == page) tft.fillCircle(x, middle, 4, TFT_WHITE);
    else tft.drawCircle(x, middle, 4, TFT_DARKGREY);
  }
}

void drawGrid() {
  screen = GRID;
  touched = resultSlot = NOTHING;
  tft.fillRect(0, 0, SCREEN_W, GRID_H, TFT_BLACK);
  for (int slot = 0; slot < cols * rows; slot++) drawTile(slot);
  drawBar();
}

void refresh() {
  if (millis() - lastFrame > LINK_TIMEOUT) { screen = OFFLINE; showMessage(NO_LINK); }
  else if (!pages) { screen = LOADING_TILES; showMessage(LOADING); }
  else drawGrid();
}

void calibrationTask(void*) {
  uint16_t data[5];
  showMessage(CALIBRATION);
  tft.calibrateTouch(data, TFT_YELLOW, TFT_BLACK, 20);
  tft.setTouch(data);
  settings.putBytes("touch", data, sizeof(data));
  tft.fillScreen(TFT_BLACK);
  while (tft.getTouchRawZ() > TOUCH_PRESSURE) delay(20);
  waitRelease = false;
  calibrating = false;
  vTaskDelete(nullptr);
}

void goToSleep() {
  asleep = true;
  touched = resultSlot = NOTHING;
  tft.fillScreen(TFT_BLACK);
  digitalWrite(TFT_BL, LOW);
}

void wake() {
  lastUse = millis();
  if (!asleep) return;
  asleep = false;
  lastLaunch = lastUse;
  waitRelease = true;
  lastSample = NOTHING;
  refresh();
  digitalWrite(TFT_BL, HIGH);
}

void startCalibration() {
  if (calibrating) return;
  calibrating = true;
  touched = resultSlot = NOTHING;
  xTaskCreatePinnedToCore(calibrationTask, "calibration", 8192, nullptr, 1, nullptr, 1);
}

bool applyLayout() {
  const uint8_t* p = reader.payload;
  if (reader.length != 3 || !p[0] || !p[1] || p[0] * p[1] > MAX_SLOTS || !p[2] || p[2] > MAX_PAGES) return false;
  cols = p[0]; rows = p[1]; pages = p[2];
  tileW = SCREEN_W / cols;
  tileH = GRID_H / rows;
  if (page >= pages) page = 0;
  memset(present, 0, sizeof(present));
  wake();
  if (!calibrating) drawGrid();
  return true;
}

bool storeTile() {
  const uint8_t* p = reader.payload;
  if (reader.length < 6 || !pages) return false;
  uint8_t tilePage = p[0], slot = p[1];
  uint16_t w = p[2] | p[3] << 8, h = p[4] | p[5] << 8;
  if (tilePage >= pages || slot >= cols * rows || w != tileW || h != tileH || reader.length != 6 + (uint32_t)w * h * 2) return false;
  memcpy(tileData(tilePage, slot), p + 6, (uint32_t)w * h * 2);
  present[tilePage][slot] = true;
  wake();
  if (!calibrating && screen == GRID && tilePage == page) drawTile(slot);
  return true;
}

void showResult() {
  const uint8_t* p = reader.payload;
  if (reader.length != 3 || calibrating || asleep || screen != GRID || p[0] != page || p[1] >= cols * rows || p[2] > 1) return;
  if (resultSlot != NOTHING) drawTile(resultSlot);
  resultSlot = p[1];
  resultAt = millis();
  drawBorder(resultSlot, p[2] ? TFT_GREEN : TFT_RED);
}

void sendReady(uint8_t seq) {
  uint8_t payload[5] = {PROTOCOL_VERSION, SCREEN_W & 0xFF, SCREEN_W >> 8, SCREEN_H & 0xFF, SCREEN_H >> 8};
  sendFrame(Serial, MSG_READY, seq, payload, sizeof(payload));
}

void reply(bool ok) {
  sendFrame(Serial, ok ? MSG_ACK : MSG_NAK, 0, &reader.seq, 1);
}

void applySleepTime() {
  if (reader.length != 2) return;
  uint32_t seconds = reader.payload[0] | reader.payload[1] << 8;
  if (seconds * 1000 == sleepAfter) return;
  sleepAfter = seconds * 1000;
  wake();
}

void handleFrame() {
  bool wasOffline = screen != GRID;
  lastFrame = millis();
  switch (reader.type) {
    case MSG_HELLO:     sendReady(reader.seq); break;
    case MSG_LAYOUT:    reply(applyLayout()); break;
    case MSG_TILE:      reply(storeTile()); break;
    case MSG_RESULT:    showResult(); break;
    case MSG_PING:      applySleepTime(); sendFrame(Serial, MSG_PONG, reader.seq); break;
    case MSG_CALIBRATE: wake(); startCalibration(); break;
  }
  if (wasOffline && screen == OFFLINE && !calibrating && !asleep) refresh();
}

int targetAt(uint16_t x, uint16_t y) {
  if (y >= GRID_H) {
    if (pages < 2) return NOTHING;
    if (x < 80) return ARROW_LEFT;
    if (x >= SCREEN_W - 80) return ARROW_RIGHT;
    return NOTHING;
  }
  int col = min((int)(x / tileW), cols - 1), row = min((int)(y / tileH), rows - 1);
  int slot = row * cols + col;
  return present[page][slot] ? slot : NOTHING;
}

void onPress(int target) {
  if (target == ARROW_LEFT || target == ARROW_RIGHT) {
    page = (page + (target == ARROW_RIGHT ? 1 : pages - 1)) % pages;
    waitRelease = true;
    drawGrid();
  } else if (target != NOTHING) {
    if (resultSlot == target) resultSlot = NOTHING;
    touched = target;
    drawBorder(target, TFT_WHITE);
  }
}

void onRelease() {
  int slot = touched;
  touched = NOTHING;
  drawTile(slot);
  if (millis() - lastLaunch < LAUNCH_PAUSE) return;
  lastLaunch = millis();
  uint8_t payload[2] = {page, (uint8_t)slot};
  sendFrame(Serial, MSG_TOUCH, 0, payload, 2);
}

void readTouch() {
  if (millis() - lastSampleAt < TOUCH_INTERVAL) return;
  lastSampleAt = millis();

  const int RELEASED = -2;
  uint16_t x, y;
  int sample = tft.getTouch(&x, &y, TOUCH_PRESSURE) ? targetAt(x, y) : RELEASED;
  bool stable = sample == lastSample;
  lastSample = sample;
  if (sample != RELEASED) lastUse = millis();
  if (!stable) return;

  if (sample == RELEASED) {
    waitRelease = false;
    if (touched != NOTHING) onRelease();
  } else if (waitRelease) {
    return;
  } else if (touched == NOTHING) {
    onPress(sample);
    if (touched == NOTHING) waitRelease = true;
  } else if (sample != touched) {
    drawTile(touched);
    touched = NOTHING;
    waitRelease = true;
  }
}

void waitForWakeTouch() {
  if (millis() - lastSampleAt < TOUCH_INTERVAL) return;
  lastSampleAt = millis();
  uint16_t x, y;
  int sample = tft.getTouch(&x, &y, TOUCH_PRESSURE) ? ARROW_LEFT : NOTHING;
  if (sample != NOTHING && sample == lastSample) wake();
  else lastSample = sample;
}

void setup() {
  Serial.setRxBufferSize(16384);
  Serial.begin(BAUD);
  tft.init();
  tft.setRotation(1);
  tft.setSwapBytes(true);

  tiles = (uint16_t*)ps_malloc((uint32_t)MAX_PAGES * SCREEN_W * GRID_H * 2);
  reader.payload = (uint8_t*)ps_malloc(MAX_PAYLOAD + 2);
  if (!tiles || !reader.payload) {
    showMessage(NO_PSRAM);
    while (true) delay(1000);
  }

  lastFrame = lastUse = millis();
  showMessage(LOADING);
  settings.begin("deck");
  uint16_t data[5];
  if (settings.getBytesLength("touch") == sizeof(data)) {
    settings.getBytes("touch", data, sizeof(data));
    tft.setTouch(data);
  } else {
    startCalibration();
  }
  sendReady(0);
}

void loop() {
  static bool wasCalibrating = false;

  if (reader.poll(Serial)) handleFrame();
  else if (reader.damaged) reply(false);

  if (calibrating) { wasCalibrating = true; return; }
  if (wasCalibrating) { wasCalibrating = false; lastUse = millis(); refresh(); }
  if (asleep) { waitForWakeTouch(); return; }
  if (sleepAfter && millis() - lastUse > sleepAfter) { goToSleep(); return; }

  if (screen != OFFLINE && millis() - lastFrame > LINK_TIMEOUT) refresh();
  if (screen != GRID) return;

  readTouch();
  if (resultSlot != NOTHING && millis() - resultAt > RESULT_TIME) {
    if (resultSlot != touched) drawTile(resultSlot);
    resultSlot = NOTHING;
  }
}
