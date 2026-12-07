import pytest

from utils import strip_id
from utils.strip_id import get_strip_id


@pytest.fixture
def paths(tmp_path, monkeypatch):
    serial, cpuinfo = tmp_path / "serial-number", tmp_path / "cpuinfo"
    monkeypatch.setattr(strip_id, "SERIAL_PATH", str(serial))
    monkeypatch.setattr(strip_id, "CPUINFO_PATH", str(cpuinfo))
    monkeypatch.setattr(strip_id.uuid, "getnode", lambda: 0xABCDEF012345)
    return serial, cpuinfo


@pytest.fixture
def fake_serial(paths):
    paths[0].write_bytes(b"10000000ABCD\x00")


def test_id_from_serial_and_channel(fake_serial):
    assert get_strip_id(1) == "10000000abcd-1"


def test_override_wins():
    assert get_strip_id(0, "desk") == "desk"


def test_override_applies_as_given():
    assert get_strip_id(1, "Desk") == "Desk"


def test_empty_override_means_automatic(fake_serial):
    assert get_strip_id(0, "") == "10000000abcd-0"


@pytest.mark.parametrize("devicetree", [None, b"\x00"])
def test_serial_from_cpuinfo(paths, devicetree):
    if devicetree is not None:
        paths[0].write_bytes(devicetree)
    paths[1].write_text("processor\t: 0\nSerial\t\t: 00000000DEADBEEF\nModel\t\t: Pi\n")
    assert get_strip_id(0) == "00000000deadbeef-0"


@pytest.mark.parametrize("cpuinfo", [None, "processor\t: 0\n"])
def test_serial_from_mac_address(paths, cpuinfo):
    if cpuinfo is not None:
        paths[1].write_text(cpuinfo)
    assert get_strip_id(0) == "abcdef012345-0"


@pytest.mark.parametrize("override", [7, 0, False, ["desk"], "d" * 129, "a/b", "/", ".", ".."])
def test_invalid_override_is_rejected(override):
    with pytest.raises(ValueError, match="websocket.strip_id"):
        get_strip_id(0, override)


def test_override_with_dots_is_kept():
    assert get_strip_id(0, "...") == "..."


def test_override_at_the_length_limit():
    assert get_strip_id(0, "d" * 128) == "d" * 128
