"""Zone outlets read from a 4.1.6 hub: Chambre du Poux (outlet 3) was the only
zone calling, and the terminal had only outlet 3 commanded open."""

from eurevia_regate_rsmart.domain.capabilities import discover_hvac_devices
from eurevia_regate_rsmart.store import RegateStore

_UNIT = {
    "Assembly": 3,
    "Channels": 3,
    "Comm": True,
    "Water_Temp": 41.6,
    "Air_Temp": 38.5,
    "Fan_Speed": 20,
    "Valve_Cmd": 1,
    "Channels_Cmd": [False, False, True] + [False] * 13,
}


def _store(unit=_UNIT):
    hvac_raw = {"units/1": unit}
    return RegateStore(prefix="local", hvac_raw=hvac_raw, discovery=discover_hvac_devices(hvac_raw))


def test_each_zone_reads_its_unit_outlet():
    store = _store()
    assert store.zone_damper_open({"U1_Channels": 1}) is False
    assert store.zone_damper_open({"U1_Channels": 2}) is False
    assert store.zone_damper_open({"U1_Channels": 4}) is True


def test_unknown_without_outlet_commands():
    store = _store({key: value for key, value in _UNIT.items() if key != "Channels_Cmd"})
    assert store.zone_damper_open({"U1_Channels": 4}) is None
    assert RegateStore(prefix="local").zone_damper_open({"U1_Channels": 4}) is None
