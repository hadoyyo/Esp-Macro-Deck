import json

import pytest

from deck.model import GRIDS, Button, Config, ConfigError, from_dict, load, regrid, save, to_dict


def button(n, **action):
    return Button(id=f"b{n}", name=f"Przycisk {n}", color="#202830", icon=None,
                  action=action or {"kind": "path", "path": f"C:\\{n}", "args": ""})


def filled(grid, count):
    cols, rows = GRIDS[grid]
    size = cols * rows
    cells = [button(n) for n in range(count)]
    cells += [None] * (-count % size)
    return Config(grid, [cells[i:i + size] for i in range(0, len(cells), size)])


def ids(config):
    return [b.id for page in config.pages for b in page if b]


def test_regrid_keeps_order():
    result = regrid(filled("4x3", 12), "2x2")
    assert result.grid == "2x2"
    assert [len(p) for p in result.pages] == [4, 4, 4]
    assert ids(result) == [f"b{n}" for n in range(12)]


def test_regrid_drops_pages_left_empty():
    result = regrid(filled("2x2", 8), "4x3")
    assert len(result.pages) == 1
    assert ids(result) == [f"b{n}" for n in range(8)]


def test_regrid_refuses_overflow():
    config = filled("4x3", 96)
    before = to_dict(config)
    with pytest.raises(ConfigError) as caught:
        regrid(config, "2x2")
    assert (caught.value.code, caught.value.params) == ("too_many_buttons", {"count": 96, "limit": 32, "pages": 8, "size": 4})
    assert to_dict(config) == before


def test_regrid_to_same_grid_keeps_gaps():
    config = Config("2x2", [[None, button(1), None, button(2)]])
    assert regrid(config, "2x2") == config


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///c:/x", "github.com", "https://", ""])
def test_rejects_links_other_than_http(url):
    data = to_dict(Config("2x2", [[button(1, kind="url", url=url, browser=""), None, None, None]]))
    with pytest.raises(ConfigError):
        from_dict(data)


def test_accepts_https_link():
    data = to_dict(Config("2x2", [[button(1, kind="url", url="https://github.com", browser=""), None, None, None]]))
    assert from_dict(data).pages[0][0].action["url"] == "https://github.com"


@pytest.mark.parametrize("change", [
    {"color": "red"}, {"icon": "..\\..\\secret.png"}, {"name": 5}, {"name": "x" * 61},
    {"action": {"kind": "shell", "cmd": "x"}}, {"action": {"kind": "app", "app_id": ""}},
])
def test_rejects_bad_button(change):
    data = to_dict(Config("2x2", [[button(1), None, None, None]]))
    data["pages"][0][0].update(change)
    with pytest.raises(ConfigError):
        from_dict(data)


@pytest.mark.parametrize("data", [
    [], {"grid": "9x9", "pages": [[]]}, {"grid": "2x2", "pages": []},
    {"grid": "2x2", "pages": [[None] * 3]}, {"grid": "2x2", "pages": [[None] * 4] * 9},
])
def test_rejects_bad_layout(data):
    with pytest.raises(ConfigError):
        from_dict(data)


def test_round_trip(tmp_path):
    config = filled("3x2", 7)
    config.pages[0][0].name = "Zażółć"
    save(config, tmp_path / "data" / "config.json")
    assert load(tmp_path / "data" / "config.json") == config


def test_screen_never_sleeps_by_default():
    data = to_dict(filled("2x2", 1))
    del data["sleep"]
    assert from_dict(data).sleep == 0


def test_sleep_time_survives_saving_and_a_grid_change(tmp_path):
    config = filled("4x3", 3)
    config.sleep = 15
    save(config, tmp_path / "config.json")
    assert load(tmp_path / "config.json").sleep == 15
    assert regrid(config, "2x2").sleep == 15


@pytest.mark.parametrize("minutes", [-1, 241, 2.5, "5", True, None])
def test_rejects_bad_sleep_time(minutes):
    data = dict(to_dict(filled("2x2", 1)), sleep=minutes)
    with pytest.raises(ConfigError) as caught:
        from_dict(data)
    assert (caught.value.code, caught.value.params) == ("bad_sleep", {"max": 240})


def test_missing_file_gives_one_empty_page(tmp_path):
    assert load(tmp_path / "config.json") == Config("3x2", [[None] * 6])


@pytest.mark.parametrize("content", ["{", json.dumps({"grid": "9x9", "pages": []})])
def test_broken_file_is_kept(tmp_path, content):
    path = tmp_path / "config.json"
    path.write_text(content, encoding="utf-8")
    assert load(path) == Config("3x2", [[None] * 6])
    copies = list(tmp_path.glob("config.broken-*.json"))
    assert [c.read_text(encoding="utf-8") for c in copies] == [content]
