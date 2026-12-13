import time

import serial

from deck.protocol import (ACK, HELLO, LAYOUT, NAK, PING, PONG, READY, RESULT, TILE, TOUCH, Decoder, encode)


class FakeDeck:
    def __init__(self):
        self.plugged = True
        self.is_open = False
        self.silent = False
        self.hung = False
        self.drop_acks = 0
        self.send_naks = 0
        self.unplug_in_tiles = None
        self.restart()
        self.log = []
        self.opened = 0
        self.sleep = None
        self.size = (320, 240)

    def restart(self):
        self.decoder, self.layout, self.tiles, self.out = Decoder(), None, {}, bytearray()

    def open(self, _name):
        if not self.plugged:
            raise OSError("no such port")
        self.is_open = True
        self.opened += 1
        return self

    def read(self):
        if not self.plugged:
            raise OSError("unplugged")
        if not self.out:
            time.sleep(0.002)
        data, self.out = bytes(self.out), bytearray()
        return data

    def write(self, data):
        if self.hung:
            raise serial.SerialTimeoutException("Write timeout")
        if not self.plugged:
            raise OSError("unplugged")
        if not self.silent:
            for frame in self.decoder.feed(data):
                self._handle(frame)

    def close(self):
        self.is_open = False

    def _hello(self):
        return b"\x01" + b"".join(n.to_bytes(2, "little") for n in self.size)

    def _handle(self, frame):
        if frame.type == HELLO:
            self.out += encode(READY, frame.seq, self._hello())
        elif frame.type == PING:
            self.sleep = int.from_bytes(frame.payload, "little")
            self.out += encode(PONG, frame.seq)
        elif frame.type == RESULT:
            self.log.append(("result", *frame.payload))
        elif frame.type in (LAYOUT, TILE):
            if frame.type == TILE and self.unplug_in_tiles is not None:
                self.unplug_in_tiles -= 1
                if self.unplug_in_tiles < 0:
                    self.plugged, self.unplug_in_tiles = False, None
                    raise OSError("unplugged")
            if self.send_naks:
                self.send_naks -= 1
                self.out += encode(NAK, 0, bytes([frame.seq]))
                return
            if frame.type == LAYOUT:
                self.layout, self.tiles = tuple(frame.payload), {}
                self.log.append(("layout", *frame.payload))
            else:
                self.tiles[frame.payload[0], frame.payload[1]] = frame.payload[2:]
                self.log.append(("tile", frame.payload[0], frame.payload[1]))
            if self.drop_acks:
                self.drop_acks -= 1
                return
            self.out += encode(ACK, 0, bytes([frame.seq]))

    def touch(self, page, slot):
        self.out += encode(TOUCH, 0, bytes([page, slot]))

    def power_cycle(self):
        self.restart()
        self.out += b"ets Jul 29 2019\r\n" + encode(READY, 0, self._hello())


def wait_for(condition, timeout=4.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False
