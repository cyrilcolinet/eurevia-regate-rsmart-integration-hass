"""What a reSENS says about itself.

The fixture is a real `{prefix}/zigbee/devices/{ieee}` payload with the room
name replaced — `eurevia_cfg_heading_text` is whatever the installer typed into
the thermostat, and a repository is a bad place for it.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from eurevia_regate_rsmart.const import parse_zigbee_device_ieee, topic_zigbee_device_states
from eurevia_regate_rsmart.domain.thermostat_device import (
    PRIVATE_KEYS,
    THERMOSTAT_DEVICE_SPECS,
    parse_last_seen,
    thermostat_device_specs,
    thermostat_firmware,
)
from homeassistant.components.sensor import SensorDeviceClass

PAYLOAD = json.loads(
    (Path(__file__).resolve().parents[3] / "tests/fixtures/resens_device.json").read_text(
        encoding="utf-8"
    )
)
# Shaped like the real thing, and deliberately not one of them.
IEEE = "0xcafebabe22222222"


def test_the_two_readings_come_off_the_real_payload():
    values = {spec.suffix: spec.value_fn(PAYLOAD) for spec in THERMOSTAT_DEVICE_SPECS}
    assert values["thermostat_voltage"] == 5.74
    assert values["thermostat_last_seen"] == datetime(2026, 12, 6, 20, 23, 18, 253000, tzinfo=UTC)


def test_last_seen_is_milliseconds_and_aware():
    """Read as seconds this lands in 1970, and a naive datetime makes Home
    Assistant reject a `timestamp` sensor outright."""
    seen = parse_last_seen(PAYLOAD["last_seen"])
    assert seen is not None
    assert seen.year == 2026
    assert seen.tzinfo is not None
    assert parse_last_seen(None) is None
    assert parse_last_seen(0) is None
    assert parse_last_seen(-1) is None
    assert parse_last_seen("not-a-number") is None
    # Far out of range must not raise inside a state property.
    assert parse_last_seen(10**20) is None


def test_the_voltage_is_a_supply_not_a_battery():
    """5.74 V is mains. The zone's `Battery: "Good"` is nominal, so a battery
    device class here would invent a battery that is not there."""
    voltage = next(s for s in THERMOSTAT_DEVICE_SPECS if s.suffix == "thermostat_voltage")
    assert voltage.device_class is SensorDeviceClass.VOLTAGE
    assert PAYLOAD["eurevia_voltage"] > 3.6


def test_the_firmware_carries_both_facts_in_one_field():
    assert thermostat_firmware(PAYLOAD) == "4.9.0 (22/01/26)"
    assert thermostat_firmware({"eurevia_sw_version": "4.9.0"}) == "4.9.0"
    assert thermostat_firmware({"eurevia_sw_version": "4.9.0", "eurevia_sw_date": "  "}) == "4.9.0"
    # No version means no `sw_version`, never "None" or " ()" on the page.
    assert thermostat_firmware({"eurevia_sw_date": "22/01/26"}) is None
    assert thermostat_firmware({}) is None
    assert thermostat_firmware(None) is None


def test_the_serial_is_not_mistaken_for_one():
    """`eurevia_product_sn` reads 0 on the captured thermostats, so it is not a
    serial. Nothing reads it, and `DeviceInfo.serial_number` would show "0"."""
    assert PAYLOAD["eurevia_product_sn"] == 0
    assert "eurevia_product_sn" in PRIVATE_KEYS
    assert "eurevia_product_sn" not in {spec.mqtt_key for spec in THERMOSTAT_DEVICE_SPECS}


def test_the_room_name_is_read_by_nothing():
    assert "eurevia_cfg_heading_text" in PRIVATE_KEYS
    assert "eurevia_cfg_heading_text" not in {s.mqtt_key for s in THERMOSTAT_DEVICE_SPECS}


def test_nothing_the_zone_already_publishes_is_duplicated():
    """A second temperature or setpoint entity per zone, reading the same thing
    through a different topic, is worse than none."""
    duplicated = {
        "eurevia_temperature",
        "eurevia_humidity",
        "eurevia_tmp_final",
        "eurevia_req_final",
        "eurevia_tmp_offset",
        "linkquality",
    }
    assert duplicated & {spec.mqtt_key for spec in THERMOSTAT_DEVICE_SPECS} == set()


def test_the_registry_is_filtered_by_the_payload():
    assert len(thermostat_device_specs(PAYLOAD)) == len(THERMOSTAT_DEVICE_SPECS)
    assert thermostat_device_specs({}) == []
    assert thermostat_device_specs(None) == []
    assert [s.mqtt_key for s in thermostat_device_specs({"last_seen": 1})] == ["last_seen"]


def test_the_wildcard_subscription_only_accepts_real_devices():
    """`{prefix}/zigbee/devices/+` also matches the hub's own children of that
    namespace. Storing `scan` or `info` under them as a device would create
    entities for topics that are not thermostats at all."""
    assert topic_zigbee_device_states("local") == "local/zigbee/devices/+"
    assert parse_zigbee_device_ieee(f"local/zigbee/devices/{IEEE}", "local") == IEEE
    assert parse_zigbee_device_ieee(f"zigbee2mqtt/{IEEE}", "local") == IEEE
    assert parse_zigbee_device_ieee(f"zigbee2mqtt/{IEEE}/set", "local") is None
    for sibling in ("scan", "whitelist", "info", "config"):
        assert parse_zigbee_device_ieee(f"local/zigbee/devices/{sibling}", "local") is None, sibling
    # Grandchildren and a foreign prefix are not device states either.
    assert parse_zigbee_device_ieee(f"local/zigbee/devices/{IEEE}/set", "local") is None
    assert parse_zigbee_device_ieee(f"local/zigbee/devices/{IEEE}/exposes", "local") is None
    assert parse_zigbee_device_ieee("local/zigbee/devices", "local") is None
    assert parse_zigbee_device_ieee(f"other/zigbee/devices/{IEEE}", "local") is None
    # A truncated or over-long address is not an IEEE.
    assert parse_zigbee_device_ieee("local/zigbee/devices/0x00124b", "local") is None
    assert parse_zigbee_device_ieee(f"local/zigbee/devices/{IEEE}aa", "local") is None


def test_the_payload_stays_out_of_the_diagnostics_export():
    source = (
        Path(__file__).resolve().parents[3]
        / "custom_components/eurevia_regate_rsmart/diagnostics.py"
    ).read_text()
    assert "zigbee_device_state" not in source, (
        "diagnostics.py would export the per-thermostat payload, which holds "
        "the room name the installer typed in"
    )
