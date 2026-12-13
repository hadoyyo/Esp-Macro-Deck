import copy
import time

import pytest
from fake_deck import FakeDeck, wait_for

from deck.link import DeckLink
from deck.model import Button, Config


def button(n, name="x"):
    return Button(f"b{n}", name, "#202830", None, {"kind": "path", "path": "C:\\", "args": ""})


def two_pages():
    return Config("2x2", [[button(1), button(2), None, None], [button(3), None, None, None]])


@pytest.fixture
def deck():
    return FakeDeck()


@pytest.fixture
def make_link(deck, tmp_path):
    links = []

    def make(config=None, **kw):
        link = DeckLink(**{"icon_dir": tmp_path, "find_ports": lambda: ["COM9"], "open_port": deck.open, **kw})
        link.retry_delay, link.unknown_device_delay, link.ack_timeout = 0.02, 0.05, 0.15
        link.hello_time, link.hello_interval = 0.3, 0.05
        link.show(config or two_pages())
        links.append(link)
        link.start()
        return link
    yield make
    for link in links:
        link.stop()


def complete(deck, pages=2):
    return lambda: len(deck.tiles) == pages * 4


def test_first_connection_sends_layout_then_pages_in_order(deck, make_link):
    link = make_link()
    assert wait_for(complete(deck))
    assert deck.log == [("layout", 2, 2, 2)] + [("tile", p, s) for p in range(2) for s in range(4)]
    assert link.state == "connected"
    assert len(deck.tiles[0, 0]) == 4 + 160 * 104 * 2


def test_one_changed_button_sends_one_tile(deck, make_link):
    link = make_link()
    assert wait_for(complete(deck))
    deck.log.clear()
    changed = copy.deepcopy(two_pages())
    changed.pages[1][0].name = "Nowa nazwa"
    link.show(changed)
    assert wait_for(lambda: deck.log)
    time.sleep(0.1)
    assert deck.log == [("tile", 1, 0)]


def test_restarted_board_gets_everything_again(deck, make_link):
    make_link()
    assert wait_for(complete(deck))
    deck.log.clear()
    deck.power_cycle()
    assert wait_for(complete(deck))
    assert deck.log[0] == ("layout", 2, 2, 2)


def test_cable_pulled_in_the_middle_of_sending(deck, make_link):
    deck.unplug_in_tiles = 3
    link = make_link()
    assert wait_for(lambda: not deck.plugged and link.state == "searching")
    deck.restart()
    deck.plugged = True
    assert wait_for(complete(deck))
    assert link.state == "connected"


def test_lost_answer_is_repeated(deck, make_link):
    deck.drop_acks = 2
    make_link()
    assert wait_for(complete(deck))
    assert deck.opened == 1


def test_refused_frame_is_repeated(deck, make_link):
    deck.send_naks = 2
    make_link()
    assert wait_for(complete(deck))
    assert deck.opened == 1


def test_endless_refusals_reconnect_instead_of_hanging(deck, make_link):
    deck.send_naks = 5
    make_link()
    assert wait_for(complete(deck))
    assert deck.opened >= 2


def test_touch_reaches_the_program(deck, make_link):
    touches = []
    make_link(on_touch=lambda page, slot: touches.append((page, slot)))
    assert wait_for(complete(deck))
    deck.touch(1, 0)
    assert wait_for(lambda: touches == [(1, 0)])


def test_slow_or_failing_launch_does_not_stop_the_link(deck, make_link):
    def on_touch(page, slot):
        if slot == 0:
            raise RuntimeError("boom")
        time.sleep(0.5)
    link = make_link(on_touch=on_touch)
    assert wait_for(complete(deck))
    deck.touch(0, 0)
    deck.touch(0, 1)
    time.sleep(0.05)
    link.send_result(0, 1, 1)
    assert wait_for(lambda: ("result", 0, 1, 1) in deck.log, timeout=0.3)


def test_pause_frees_the_port_and_resume_returns(deck, make_link):
    link = make_link()
    assert wait_for(complete(deck))
    link.pause()
    assert wait_for(lambda: not deck.is_open, timeout=1)
    assert link.state == "paused"
    opened = deck.opened
    time.sleep(0.1)
    assert deck.opened == opened
    deck.restart()
    link.resume()
    assert wait_for(complete(deck))


def test_other_device_is_left_alone_for_a_while(deck, make_link):
    deck.silent = True
    link = make_link()
    link.unknown_device_delay = 60
    assert wait_for(lambda: deck.opened == 1 and not deck.is_open)
    time.sleep(0.3)
    assert deck.opened == 1
    assert link.state == "searching"


def test_busy_port_is_not_an_error(deck, make_link):
    deck.plugged = False
    link = make_link()
    time.sleep(0.1)
    assert link.state == "searching"
    deck.plugged = True
    assert wait_for(complete(deck))


def test_board_that_appears_later_is_found(deck, make_link):
    ports = []
    link = make_link(find_ports=lambda: ports)
    time.sleep(0.1)
    assert (link.state, deck.opened) == ("searching", 0)
    ports.append("COM9")
    assert wait_for(complete(deck))


def test_replugged_port_is_tried_at_once(deck, make_link):
    ports = ["COM9"]
    deck.silent = True
    link = make_link(find_ports=lambda: list(ports))
    link.unknown_device_delay = 60
    assert wait_for(lambda: deck.opened == 1 and not deck.is_open)
    ports.clear()
    time.sleep(0.1)
    deck.silent = False
    ports.append("COM9")
    assert wait_for(complete(deck))


def test_repeated_error_is_logged_once(deck, make_link, caplog):
    deck.plugged = False
    with caplog.at_level("INFO", logger="deck.link"):
        make_link()
        time.sleep(0.2)
    assert [r.getMessage() for r in caplog.records] == ["COM9: no such port"]


def test_hung_usb_adapter_is_named(deck, make_link):
    deck.hung = True
    link = make_link()
    assert wait_for(lambda: link.state == "stuck")
    states = set()
    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        states.add(link.state)
    assert states == {"stuck"}
    deck.hung = False
    assert wait_for(complete(deck))
    assert link.state == "connected"


def test_unplugged_hung_adapter_is_no_longer_named(deck, make_link):
    ports = ["COM9"]
    deck.hung = True
    link = make_link(find_ports=lambda: list(ports))
    assert wait_for(lambda: link.state == "stuck")
    ports.clear()
    assert wait_for(lambda: link.state == "searching")


def test_synced_only_when_the_deck_confirmed_everything(deck, make_link):
    link = make_link()
    assert wait_for(lambda: link.synced)
    assert complete(deck)()
    deck.drop_acks = 1
    changed = copy.deepcopy(two_pages())
    changed.pages[0][0].name = "Inna"
    link.show(changed)
    assert not link.synced
    assert wait_for(lambda: deck.drop_acks == 0)
    assert not link.synced
    assert wait_for(lambda: link.synced)
    deck.plugged = False
    assert wait_for(lambda: not link.synced)


def test_deck_learns_the_sleep_time_and_its_changes(deck, make_link):
    config = two_pages()
    config.sleep = 5
    link = make_link(config)
    link.ping_interval = 0.05
    assert wait_for(lambda: deck.sleep == 300)
    assert wait_for(complete(deck))
    deck.log.clear()
    config = copy.deepcopy(config)
    config.sleep = 0
    link.show(config)
    assert wait_for(lambda: deck.sleep == 0)
    assert deck.log == []
    config = copy.deepcopy(config)
    config.sleep = 240
    link.show(config)
    assert wait_for(lambda: deck.sleep == 14400)


def test_deck_with_another_screen_size_is_named(deck, make_link):
    deck.size = (480, 320)
    link = make_link()
    assert wait_for(lambda: link.state == "mismatch")
    time.sleep(0.1)
    assert (link.state, deck.tiles) == ("mismatch", {})
    deck.size = (320, 240)
    assert wait_for(complete(deck))
    assert link.state == "connected"
