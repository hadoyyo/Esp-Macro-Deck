import contextlib
import logging
import queue
import threading
import time
from pathlib import Path
from typing import Callable

import serial
from serial.tools import list_ports

from . import protocol as p
from .model import GRIDS, Config
from . import render
from .render import render_tile, tile_size, to_rgb565

log = logging.getLogger("deck.link")

BAUD = 921600
USB_CHIPS = {0x1A86, 0x10C4, 0x0403}


def find_usb_ports() -> list[str]:
    return [port.device for port in list_ports.comports() if port.vid in USB_CHIPS]


class SerialPort:
    def __init__(self, name: str):
        self._port = serial.Serial(baudrate=BAUD, timeout=0.05, write_timeout=5)
        self._port.dtr = self._port.rts = False
        self._port.port = name
        self._port.open()

    def read(self) -> bytes:
        return self._port.read(max(1, self._port.in_waiting))

    def write(self, data: bytes) -> None:
        self._port.write(data)

    def close(self) -> None:
        self._port.close()


class LinkLost(Exception):
    pass


class WrongSize(LinkLost):
    pass


class DeckLink:
    ping_interval = 2.0
    silence_limit = 6.0
    ack_timeout = 2.0
    retries = 3
    hello_time = 4.0
    hello_interval = 0.5
    retry_delay = 2.0
    unknown_device_delay = 60.0

    def __init__(self, icon_dir: Path, on_touch: Callable[[int, int], None] = lambda page, slot: None,
                 find_ports: Callable[[], list[str]] = find_usb_ports, open_port=SerialPort):
        self.state = "searching"
        self._delivered: dict | None = None
        self._icon_dir, self._on_touch = icon_dir, on_touch
        self._find_ports, self._open_port = find_ports, open_port
        self._lock = threading.Lock()
        self._layout: bytes | None = None
        self._sleep = 0
        self._tiles: dict[tuple[int, int], bytes] = {}
        self._messages: queue.SimpleQueue = queue.SimpleQueue()
        self._touches: queue.SimpleQueue = queue.SimpleQueue()
        self._wake, self._stopping, self._paused = threading.Event(), False, False
        self._ignored: dict[str, float] = {}
        self._last_error = ""
        self._threads = [threading.Thread(target=self._run, name="deck-link", daemon=True),
                         threading.Thread(target=self._run_touches, name="deck-touch", daemon=True)]

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        self._touches.put(None)
        self._threads[0].join(3)

    def pause(self) -> None:
        self._paused = True
        self._wake.set()

    def resume(self) -> None:
        self._ignored.clear()
        self._paused = False
        self._wake.set()

    def show(self, config: Config) -> None:
        cols, rows = GRIDS[config.grid]
        width, height = size = tile_size(config.grid)
        head = width.to_bytes(2, "little") + height.to_bytes(2, "little")
        tiles = {(page, slot): bytes([page, slot]) + head + to_rgb565(render_tile(button, size, self._icon_dir))
                 for page, buttons in enumerate(config.pages) for slot, button in enumerate(buttons)}
        with self._lock:
            self._layout, self._tiles = bytes([cols, rows, len(config.pages)]), tiles
            self._sleep = config.sleep * 60

    @property
    def synced(self) -> bool:
        with self._lock:
            return self.state == "connected" and self._delivered is self._tiles

    def send_result(self, page: int, slot: int, status: int) -> None:
        self._send_later(p.RESULT, bytes([page, slot, status]))

    def calibrate(self) -> None:
        self._send_later(p.CALIBRATE)

    def _send_later(self, type: int, payload: bytes = b"") -> None:
        if self.state == "connected":
            self._messages.put((type, payload))

    def _run_touches(self) -> None:
        while (touch := self._touches.get()) is not None:
            try:
                self._on_touch(*touch)
            except Exception:
                log.exception("touch handler failed")

    def _run(self) -> None:
        while not self._stopping:
            self._wake.clear()
            if self._paused:
                self.state = "paused"
                self._wake.wait()
                continue
            if self.state == "paused":
                self.state = "searching"
            found = "searching"
            ports = self._find_ports()
            for name in self._ignored.keys() - set(ports):
                del self._ignored[name]
            for name in ports:
                if self._interrupted() or time.monotonic() < self._ignored.get(name, 0):
                    continue
                problem = self._use_port(name)
                if problem:
                    found = problem
                elif self.state == "connected":
                    self.state = "searching"
            self.state = found
            if not self._interrupted():
                self._wake.wait(self.retry_delay)

    def _interrupted(self) -> bool:
        return self._stopping or self._paused

    def _use_port(self, name: str) -> str | None:
        port, problem = None, None
        try:
            port = self._open_port(name)
            if _Session(self, port).greet():
                self._ignored.pop(name, None)
                log.info("deck connected on %s", name)
                self._last_error = ""
                self.state = "connected"
                _drain(self._messages)
                _Session(self, port).run()
            elif not self._interrupted():
                self._ignored[name] = time.monotonic() + self.unknown_device_delay
        except (OSError, LinkLost) as error:
            if str(error) != self._last_error:
                log.info("%s: %s", name, error)
            self._last_error = str(error)
            if isinstance(error, serial.SerialTimeoutException):
                problem = "stuck"
            elif isinstance(error, WrongSize):
                problem = "mismatch"
        finally:
            if port is not None:
                with contextlib.suppress(OSError):
                    port.close()
        return problem


def _drain(messages: queue.SimpleQueue) -> None:
    with contextlib.suppress(queue.Empty):
        while True:
            messages.get_nowait()


class _Session:
    def __init__(self, link: DeckLink, port):
        self.link, self.port = link, port
        self.decoder = p.Decoder()
        self.seq = 0
        self.forget()

    def forget(self) -> None:
        self.link._delivered = None
        self.sent_layout: bytes | None = None
        self.sent_tiles: dict[tuple[int, int], bytes] = {}
        self.waiting: tuple[int, int, bytes] | None = None
        self.attempts, self.sent_at = 0, 0.0

    def send(self, type: int, payload: bytes = b"") -> int:
        self.seq = self.seq % 255 + 1
        self.port.write(p.encode(type, self.seq, payload))
        return self.seq

    def greet(self) -> bool:
        end, next_hello = time.monotonic() + self.link.hello_time, 0.0
        while time.monotonic() < end and not self.link._interrupted():
            if time.monotonic() >= next_hello:
                self.send(p.HELLO, bytes([p.PROTOCOL_VERSION]))
                next_hello = time.monotonic() + self.link.hello_interval
            for frame in self.decoder.feed(self.port.read()):
                if frame.type == p.READY and frame.payload[:1] == bytes([p.PROTOCOL_VERSION]):
                    size = tuple(int.from_bytes(frame.payload[i:i + 2], "little") for i in (1, 3))
                    if size != render.SCREEN:
                        raise WrongSize(f"the deck has a {size[0]}x{size[1]} screen, the program is set to "
                                        f"{render.SCREEN[0]}x{render.SCREEN[1]}")
                    return True
        return False

    def run(self) -> None:
        last_seen, next_ping = time.monotonic(), 0.0
        while not self.link._interrupted():
            for frame in self.decoder.feed(self.port.read()):
                last_seen = time.monotonic()
                self.receive(frame)
            now = time.monotonic()
            if now - last_seen > self.link.silence_limit:
                raise LinkLost("the deck stopped answering")
            if now >= next_ping:
                self.send(p.PING, self.link._sleep.to_bytes(2, "little"))
                next_ping = now + self.link.ping_interval
            with contextlib.suppress(queue.Empty):
                self.send(*self.link._messages.get_nowait())
            if self.waiting is None:
                self.send_next()
            elif now - self.sent_at > self.link.ack_timeout:
                self.repeat()

    def receive(self, frame: p.Frame) -> None:
        if frame.type == p.TOUCH and len(frame.payload) == 2:
            self.link._touches.put(tuple(frame.payload))
        elif frame.type == p.READY and frame.seq == 0:
            self.forget()
        elif frame.type == p.NAK and self.waiting:
            self.repeat()
        elif frame.type == p.ACK and self.waiting and frame.payload == bytes([self.waiting[0]]):
            _, type, payload = self.waiting
            if type == p.LAYOUT:
                self.sent_layout, self.sent_tiles = payload, {}
            else:
                self.sent_tiles[payload[0], payload[1]] = payload
            self.waiting = None

    def send_next(self) -> None:
        with self.link._lock:
            layout, tiles = self.link._layout, self.link._tiles
        if layout is None or tiles is self.link._delivered:
            return
        if layout != self.sent_layout:
            self.transmit(p.LAYOUT, layout)
            return
        for key, payload in tiles.items():
            if self.sent_tiles.get(key) != payload:
                self.transmit(p.TILE, payload)
                return
        self.link._delivered = tiles

    def transmit(self, type: int, payload: bytes) -> None:
        self.attempts = 0
        self.waiting = (self.send(type, payload), type, payload)
        self.sent_at = time.monotonic()

    def repeat(self) -> None:
        if self.attempts >= self.link.retries:
            raise LinkLost("the deck refused a frame")
        self.attempts += 1
        _, type, payload = self.waiting
        self.waiting = (self.send(type, payload), type, payload)
        self.sent_at = time.monotonic()
