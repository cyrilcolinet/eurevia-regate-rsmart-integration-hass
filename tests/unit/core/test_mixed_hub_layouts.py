"""Both hub layouts, and the switch from one to the other while running."""

from __future__ import annotations

from eurevia_regate_rsmart.domain.capabilities import discover_hvac_devices
from eurevia_regate_rsmart.domain.mapping import compute_zone_mappings, is_thermostat_hvac_payload
from eurevia_regate_rsmart.store import RegateStore

IEEE = "0xcafebabe11111111"
ZONE = {"Mode": 1, "Stp_Comf": 21, "Tmp": 20.0, "Th_ID": IEEE, "Com_Th": True}
TERMINAL = {"Assembly": 3, "Channels": 3, "Comm": True, "Water_Temp": 38.9}


def test_offline_thermostat_without_temperature_stays_mapped():
    # Captured on 4.1.6: an offline thermostat loses `Tmp` and `RH`.
    offline = {"Mode": 0, "Stp_Comf": 21, "Th_ID": IEEE, "Com_Th": False}
    assert is_thermostat_hvac_payload(offline)
    assert not is_thermostat_hvac_payload({**offline, "Th_ID": "Th_ID"})
    _, mapped, state = compute_zone_mappings(
        {"room": {"devices": [IEEE]}}, None, {"zones/02": offline}, {"zones/02": IEEE}
    )
    assert mapped == {"room": "zones/02"}
    assert state["room"]["Com_Th"] is False


def test_hub_update_drops_the_numeric_devices():
    store = RegateStore(prefix="local")
    for hvac_id, payload in (("0", {"PAC": 0}), ("10", TERMINAL), ("101", ZONE)):
        assert store.record_hvac_payload(hvac_id, payload) == (True, False)
    store.hvac_id_to_th_id["101"] = IEEE
    assert not store.named_layout

    assert store.record_hvac_payload("pac", {"PAC": 0}) == (True, True)
    assert store.record_hvac_payload("units/1", TERMINAL) == (True, False)
    assert store.hvac_id_to_th_id == {}
    assert store.named_layout
    # A numeric topic still retained on the broker does not come back.
    assert store.record_hvac_payload("10", TERMINAL) == (False, False)

    discovery = discover_hvac_devices(store.hvac_raw)
    assert (discovery.system_id, discovery.terminal_read_ids) == ("pac", ("units/1",))


def test_terminal_with_live_readings_is_never_a_spare_slot():
    single_outlet = {"Assembly": 1, "Channels": 0, "Comm": True, "Water_Temp": 30.0}
    spare = {"Assembly": 1, "Channels": 0, "Fan_Speed": 0}
    discovery = discover_hvac_devices({"10": single_outlet, "20": spare})
    assert discovery.terminal_read_ids == ("10",)
