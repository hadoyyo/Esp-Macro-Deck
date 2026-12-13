#pragma once
#include <Arduino.h>

const uint8_t  PROTOCOL_VERSION = 1;
const uint32_t MAX_PAYLOAD = 70000;

const uint8_t MSG_HELLO = 0x01, MSG_LAYOUT = 0x02, MSG_TILE = 0x03;
const uint8_t MSG_RESULT = 0x04, MSG_PING = 0x05, MSG_CALIBRATE = 0x06;
const uint8_t MSG_READY = 0x81, MSG_ACK = 0x82, MSG_NAK = 0x83, MSG_TOUCH = 0x84, MSG_PONG = 0x85;

inline uint16_t crc16(uint16_t crc, const uint8_t* data, uint32_t length) {
  while (length--) {
    crc ^= (uint16_t)(*data++) << 8;
    for (uint8_t bit = 0; bit < 8; bit++) crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
  }
  return crc;
}

inline void sendFrame(Stream& port, uint8_t type, uint8_t seq, const uint8_t* payload = nullptr, uint32_t length = 0) {
  uint8_t head[8] = {0xA5, 0x5A, type, seq, (uint8_t)length, (uint8_t)(length >> 8), (uint8_t)(length >> 16), (uint8_t)(length >> 24)};
  uint16_t crc = crc16(crc16(0xFFFF, head + 2, 6), payload, length);
  uint8_t tail[2] = {(uint8_t)crc, (uint8_t)(crc >> 8)};
  port.write(head, sizeof(head));
  if (length) port.write(payload, length);
  port.write(tail, sizeof(tail));
}

class FrameReader {
 public:
  uint8_t  type = 0;
  uint8_t  seq = 0;
  uint32_t length = 0;
  uint8_t* payload = nullptr;
  bool     damaged = false;

  bool poll(Stream& port) {
    damaged = false;
    if (received && millis() - lastByte > 200) received = 0;

    while (port.available()) {
      lastByte = millis();
      if (received < 8) {
        uint8_t value = port.read();
        if (received == 0 && value != 0xA5) continue;
        if (received == 1 && value != 0x5A) { received = (value == 0xA5) ? 1 : 0; continue; }
        head[received++] = value;
        if (received < 8) continue;
        length = head[4] | (uint32_t)head[5] << 8 | (uint32_t)head[6] << 16 | (uint32_t)head[7] << 24;
        if (length > MAX_PAYLOAD) received = 0;
        continue;
      }
      uint32_t have = received - 8;
      uint32_t wanted = length + 2 - have;
      uint32_t count = port.readBytes(payload + have, min(wanted, (uint32_t)port.available()));
      received += count;
      if (count < wanted) continue;

      received = 0;
      uint16_t crc = crc16(crc16(0xFFFF, head + 2, 6), payload, length);
      if (crc != (payload[length] | (uint16_t)payload[length + 1] << 8)) { damaged = true; return false; }
      type = head[2];
      seq = head[3];
      return true;
    }
    return false;
  }

 private:
  uint8_t  head[8];
  uint32_t received = 0;
  uint32_t lastByte = 0;
};
