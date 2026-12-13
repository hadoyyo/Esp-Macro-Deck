import pytest

from deck.protocol import MAX_PAYLOAD, Decoder, Frame, crc16, encode


def test_crc_reference_value():
    assert crc16(b"123456789") == 0x29B1


def test_frame_layout():
    raw = encode(0x02, 7, b"\x03\x02\x01")
    assert raw[:8] == b"\xa5\x5a\x02\x07\x03\x00\x00\x00"
    assert raw[8:11] == b"\x03\x02\x01"
    assert raw[11:] == crc16(raw[2:11]).to_bytes(2, "little")


def test_byte_by_byte():
    decoder, frames = Decoder(), []
    for value in encode(0x84, 1, b"\x00\x05"):
        frames += decoder.feed(bytes([value]))
    assert frames == [Frame(0x84, 1, b"\x00\x05")]


def test_boot_text_before_frame_is_skipped():
    noise = b"ets Jul 29 2019\r\nrst:0x1 \xa5\xa5"
    assert Decoder().feed(noise + encode(0x81, 0, b"\x01")) == [Frame(0x81, 0, b"\x01")]


def test_damaged_frame_does_not_take_the_next_one_with_it():
    damaged = bytearray(encode(0x84, 1, b"\x00\x01"))
    damaged[9] ^= 0xFF
    assert Decoder().feed(bytes(damaged) + encode(0x84, 2, b"\x00\x02")) == [Frame(0x84, 2, b"\x00\x02")]


def test_impossible_length_starts_a_new_search():
    bogus = b"\xa5\x5a\x03\x00" + (MAX_PAYLOAD + 1).to_bytes(4, "little")
    assert Decoder().feed(bogus + encode(0x85, 3)) == [Frame(0x85, 3, b"")]


def test_payload_over_limit_is_refused():
    with pytest.raises(ValueError):
        encode(0x03, 0, bytes(MAX_PAYLOAD + 1))
