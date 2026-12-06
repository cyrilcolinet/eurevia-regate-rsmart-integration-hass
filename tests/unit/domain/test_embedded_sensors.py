"""The hub's own sensor board, checked against its own `exposes`.

Both halves of the fixture come off the same hub: the state it publishes, and
the `exposes` document declaring what each number means. The scale is the thing
worth testing — `tmp: 203` read raw is a fever.
"""

from __future__ import annotations

import json
from pathlib import Path

from eurevia_regate_rsmart.domain.embedded_sensors import (
    EMBEDDED_SENSOR_SPECS,
    embedded_sensor_specs,
)
from homeassistant.components.sensor import SensorDeviceClass

FIXTURE = json.loads(
    (Path(__file__).resolve().parents[3] / "tests/fixtures/embedded_sensors.json").read_text(
        encoding="utf-8"
    )
)
STATE = FIXTURE["state"]
EXPOSES = {item["property"]: item for item in FIXTURE["exposes"]}


def values():
    return {spec.mqtt_key: spec.value_fn(STATE) for spec in EMBEDDED_SENSOR_SPECS}


def test_the_tenths_are_divided_and_the_rest_are_not():
    assert values() == {"tmp": 20.3, "rh": 53.3, "dist": 71, "light": 0}


def test_a_zero_reading_is_zero_and_not_unknown():
    """`light` reads 0 in the dark, and `0 or None` is the classic way to lose
    it. Same trap on a 0 °C room."""
    assert values()["light"] == 0
    assert embedded_sensor_specs({"tmp": 0, "rh": 0, "dist": 0, "light": 0}) != []
    zeroed = {spec.mqtt_key: spec.value_fn({"tmp": 0, "rh": 0}) for spec in EMBEDDED_SENSOR_SPECS}
    assert zeroed["tmp"] == 0.0
    assert zeroed["rh"] == 0.0


def test_a_missing_reading_stays_unknown():
    for spec in EMBEDDED_SENSOR_SPECS:
        assert spec.value_fn({}) is None, spec.mqtt_key


def test_every_spec_divides_exactly_when_exposes_says_tenths():
    """The division is driven by the hub's declaration, not by taste: a spec
    scaling a `cm` reading, or leaving a `0.1*` one raw, is the bug."""
    wrong = []
    for spec in EMBEDDED_SENSOR_SPECS:
        declared = EXPOSES[spec.mqtt_key]["unit"]
        tenths = bool(declared) and declared.startswith("0.1*")
        raw = STATE[spec.mqtt_key] or 1  # 0 divides to 0 either way
        scaled = spec.value_fn({spec.mqtt_key: raw}) != raw
        if tenths != scaled:
            wrong.append(f"{spec.mqtt_key}: exposes says {declared!r}, spec scales={scaled}")
    assert wrong == [], wrong


def test_the_unitless_reading_claims_no_unit_and_no_device_class():
    """`exposes` gives `light` no unit, so an ILLUMINANCE device class would
    promise lux the hub never said it sends."""
    light = next(s for s in EMBEDDED_SENSOR_SPECS if s.mqtt_key == "light")
    assert EXPOSES["light"]["unit"] is None
    assert light.unit is None
    assert light.device_class is None


def test_temperature_and_humidity_are_not_diagnostics():
    """They are a room's readings, and on a zone with no reSENS they are the
    only ones. Filed under Diagnostic they would be out of the way."""
    by_key = {spec.mqtt_key: spec for spec in EMBEDDED_SENSOR_SPECS}
    assert by_key["tmp"].entity_category is None
    assert by_key["rh"].entity_category is None
    assert by_key["tmp"].device_class is SensorDeviceClass.TEMPERATURE
    assert by_key["rh"].device_class is SensorDeviceClass.HUMIDITY


def test_the_registry_is_filtered_by_the_payload():
    assert len(embedded_sensor_specs(STATE)) == len(EMBEDDED_SENSOR_SPECS)
    assert embedded_sensor_specs({}) == []
    assert embedded_sensor_specs(None) == []
    assert [s.mqtt_key for s in embedded_sensor_specs({"dist": 60})] == ["dist"]


def test_every_exposed_property_has_a_spec():
    unexposed = sorted(set(EXPOSES) - {spec.mqtt_key for spec in EMBEDDED_SENSOR_SPECS})
    assert unexposed == [], f"board readings with no sensor: {unexposed}"


def test_suffixes_and_keys_are_unique():
    suffixes = [spec.suffix for spec in EMBEDDED_SENSOR_SPECS]
    keys = [spec.mqtt_key for spec in EMBEDDED_SENSOR_SPECS]
    assert sorted(suffixes) == sorted(set(suffixes))
    assert sorted(keys) == sorted(set(keys))
