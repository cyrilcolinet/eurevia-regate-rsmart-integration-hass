"""Hub firmware 4.1 moved the HVAC device topics one level down.

Checked against a retained-topic capture of a reGATE on 4.1.5 (firmware 1.3.7),
two wired terminals and six zones, anonymised: thermostat IEEEs and names are
replaced, the rest is as the hub published it.
"""

from __future__ import annotations

import json
from pathlib import Path

from eurevia_regate_rsmart.const import (
    hvac_unit_index,
    parse_hvac_device_id,
)
from eurevia_regate_rsmart.domain.airflow import zone_damper_open
from eurevia_regate_rsmart.domain.capabilities import discover_hvac_devices
from eurevia_regate_rsmart.domain.entity_discovery import zone_sensor_specs_for_zone
from eurevia_regate_rsmart.domain.mapping import (
    build_zone_cfg_from_zones_raw,
    compute_zone_mappings,
    is_thermostat_hvac_payload,
    normalize_th_id,
)
from homeassistant.const import UnitOfTime

PREFIX = "local"
SNAPSHOT = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "regate_4_1_snapshot.json").read_text()
)


def _hvac_raw() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for topic, payload in SNAPSHOT.items():
        device_id = parse_hvac_device_id(topic, PREFIX)
        if device_id is not None:
            out[device_id] = payload
    return out


def test_ids_of_the_grouped_layout():
    assert parse_hvac_device_id("local/hvac/devices/pac", PREFIX) == "pac"
    assert parse_hvac_device_id("local/hvac/devices/units/2", PREFIX) == "units/2"
    assert parse_hvac_device_id("local/hvac/devices/zones/02", PREFIX) == "zones/02"
    # Per-outlet settings and command topics are not device states.
    assert parse_hvac_device_id("local/hvac/devices/units/1/channels/3", PREFIX) is None
    assert parse_hvac_device_id("local/hvac/devices/units/1/set", PREFIX) is None
    assert parse_hvac_device_id("local/hvac/devices/zones/02/set", PREFIX) is None
    assert parse_hvac_device_id("local/hvac/devices/other/1", PREFIX) is None
    assert parse_hvac_device_id("local/hvac/devices/", PREFIX) is None
    # The 4.0 flat layout still parses the same way.
    assert parse_hvac_device_id("local/hvac/devices/101", PREFIX) == "101"


def test_unit_index():
    assert hvac_unit_index("units/2") == 2
    assert hvac_unit_index("zones/02") is None
    assert hvac_unit_index("10") is None


def test_discovery_finds_the_wired_terminals_only():
    discovery = discover_hvac_devices(_hvac_raw())
    assert discovery.system_id == "pac"
    assert discovery.scheduler_id == "ecs"
    # units/3..5 are published with `Channels: 0`: spare slots, not terminals.
    assert discovery.terminal_read_ids == ("units/1", "units/2")
    assert discovery.terminal_primary_id == "units/1"


def test_only_zones_with_a_thermostat_are_thermostats():
    raw = _hvac_raw()
    thermostats = sorted(i for i, p in raw.items() if is_thermostat_hvac_payload(p))
    assert thermostats == [f"zones/0{n}" for n in range(1, 7)]


def test_every_configured_zone_maps_to_its_device():
    raw = _hvac_raw()
    zone_cfg = build_zone_cfg_from_zones_raw(SNAPSHOT["local/zones"])
    hvac_id_to_th_id = {
        hvac_id: normalize_th_id(payload.get("Th_ID"))
        for hvac_id, payload in raw.items()
        if is_thermostat_hvac_payload(payload)
    }
    _, zone_key_to_hvac_id, _ = compute_zone_mappings(zone_cfg, None, raw, hvac_id_to_th_id)
    assert sorted(zone_key_to_hvac_id.values()) == [f"zones/0{n}" for n in range(1, 7)]


def test_damper_reads_the_unit_each_zone_is_ducted_to():
    raw = _hvac_raw()
    units = {1: raw["units/1"], 2: raw["units/2"]}
    terminals = list(units.values())
    # units/1 commands outlet 1 open, units/2 outlets 3 and 4.
    assert raw["units/1"]["Channels_Cmd"][:4] == [True, False, False, False]
    assert raw["units/2"]["Channels_Cmd"][:4] == [False, False, True, True]

    def damper(zone: str) -> bool | None:
        return zone_damper_open(raw[zone], terminals, units)

    assert damper("zones/04") is True  # U1 outlet 1
    assert damper("zones/01") is False  # U1 outlets 2-3
    assert damper("zones/02") is True  # U2 outlet 4
    assert damper("zones/06") is True  # U2 outlet 3
    assert damper("zones/03") is False  # U2 outlet 1: the same bit is open on U1
    assert damper("zones/05") is False  # U2 outlet 2


def test_damper_unknown_when_its_unit_is_not_reported():
    zone = {"U2_Channels": 8}
    assert zone_damper_open(zone, [], {1: {"Channels_Cmd": [True] * 16}}) is None


def test_telemetry_missing_when_zones_listed_but_no_device_maps():
    from eurevia_regate_rsmart.domain.mapping import hvac_telemetry_missing

    zones = SNAPSHOT["local/zones"]
    # What 1.12.0 saw on a 4.1 hub: rooms listed, no zone device received.
    assert hvac_telemetry_missing(zones, {}) is True
    assert hvac_telemetry_missing(zones, {"sejour": "zones/01"}) is False
    # No zones listed is a different problem, reported by zones_empty.
    assert hvac_telemetry_missing([], {}) is False


def test_command_topics_match_what_the_tablet_sends():
    from eurevia_regate_rsmart.const import topic_hvac_set

    # Captured on 4.1.6 while changing settings on the wall tablet.
    assert topic_hvac_set(PREFIX, "zones/02") == "local/hvac/devices/zones/02/set"
    assert topic_hvac_set(PREFIX, "units/1") == "local/hvac/devices/units/1/set"
    assert topic_hvac_set(PREFIX, "pac") == "local/hvac/devices/pac/set"
    assert topic_hvac_set(PREFIX, "ecs") == "local/hvac/devices/ecs/set"


def test_a_zone_reports_its_remaining_boost_minutes():
    raw = _hvac_raw()
    zone = raw["zones/02"]
    discovery = discover_hvac_devices(raw, {"zone": zone})
    specs = zone_sensor_specs_for_zone("zone", zone, discovery.zone_keys)
    spec = next(spec for spec in specs if spec.mqtt_key == "Timer_Left")
    assert spec.unit is UnitOfTime.MINUTES
    assert spec.value_fn(zone) == 92
