from binascii import crc_hqx
from dataclasses import dataclass

PROTOCOL_VERSION = 1
MAGIC = b"\xa5\x5a"
HEADER = 8
MAX_PAYLOAD = 70000

HELLO, LAYOUT, TILE, RESULT, PING, CALIBRATE = 0x01, 0x02, 0x03, 0x04, 0x05, 0x06
READY, ACK, NAK, TOUCH, PONG = 0x81, 0x82, 0x83, 0x84, 0x85

RESULT_ERROR, RESULT_OK, RESULT_EMPTY = 0, 1, 2


@dataclass(frozen=True)
class Frame:
    type: int
    seq: int
    payload: bytes


def crc16(data: bytes) -> int:
    return crc_hqx(data, 0xFFFF)


def encode(type: int, seq: int, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload too long")
    body = bytes([type, seq]) + len(payload).to_bytes(4, "little") + payload
    return MAGIC + body + crc16(body).to_bytes(2, "little")


class Decoder:
    def __init__(self):
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Frame]:
        self._buffer += data
        frames = []
        while True:
            start = self._buffer.find(MAGIC)
            if start < 0:
                del self._buffer[:-1 if self._buffer[-1:] == MAGIC[:1] else None]
                return frames
            del self._buffer[:start]
            if len(self._buffer) < HEADER:
                return frames
            length = int.from_bytes(self._buffer[4:8], "little")
            if length > MAX_PAYLOAD:
                del self._buffer[:2]
                continue
            end = HEADER + length
            if len(self._buffer) < end + 2:
                return frames
            body = bytes(self._buffer[2:end])
            if crc16(body) == int.from_bytes(self._buffer[end:end + 2], "little"):
                frames.append(Frame(body[0], body[1], body[6:]))
                del self._buffer[:end + 2]
            else:
                del self._buffer[:2]
