"""Outdoor conditions and air quality.

The fixture is a real `{prefix}/global/devices/5` message with `city` replaced:
the real one names the installation's town, and a repository is a bad place for
that. Everything the tests assert is unaffected by the swap.
"""

from __future__ import annotations

import json
from pathlib import Path

from eurevia_regate_rsmart.domain.outdoor import (
    LOCATION_KEYS,
    MICROGRAMS,
    OUTDOOR_SPECS,
    has_path,
    outdoor_specs,
    read_path,
)
from homeassistant.components.sensor import SensorDeviceClass

PAYLOAD = json.loads(
    (Path(__file__).resolve().parents[3] / "tests/fixtures/outdoor.json").read_text(
        encoding="utf-8"
    )
)
BY_SUFFIX = {spec.suffix: spec for spec in OUTDOOR_SPECS}


def values():
    return {spec.suffix: spec.value_fn(PAYLOAD) for spec in OUTDOOR_SPECS}


def test_the_nested_payload_is_read_through():
    assert values() == {
        "outdoor_temperature": 6.7,
        "outdoor_condition": "Clear",
        "outdoor_co": 257.0,
        "outdoor_no2": 29.4,
        "outdoor_o3": 25.0,
        "outdoor_so2": 1.8,
        "outdoor_pm25": 13.9,
        "outdoor_pm10": 19.2,
        "outdoor_epa_index": 1,
        "outdoor_defra_index": 2,
    }


def test_a_path_that_stops_short_reads_none_instead_of_raising():
    """`current.aqi.pm10` on a payload whose `current` is a string, or absent,
    must not take the integration down with an AttributeError."""
    for broken in ({}, {"current": None}, {"current": "unavailable"}, {"current": {}}):
        for spec in OUTDOOR_SPECS:
            assert spec.value_fn(broken) is None, (spec.suffix, broken)
    assert read_path(None, "current.temperature") is None
    assert read_path({"current": []}, "current.temperature") is None


def test_a_published_zero_counts_as_present():
    """`has_path` decides which entities exist. `in` rather than a truth test,
    so an air-quality reading of 0 does not delete its own sensor."""
    zeroed = {"current": {"temperature": 0, "aqi": {"co": 0}}}
    assert has_path(zeroed, "current.aqi.co") is True
    assert has_path(zeroed, "current.temperature") is True
    assert has_path(zeroed, "current.aqi.no2") is False
    suffixes = {spec.suffix for spec in outdoor_specs(zeroed)}
    assert "outdoor_co" in suffixes
    assert "outdoor_temperature" in suffixes


def test_the_registry_is_filtered_by_the_payload():
    assert len(outdoor_specs(PAYLOAD)) == len(OUTDOOR_SPECS)
    assert outdoor_specs({}) == []
    assert outdoor_specs(None) == []


def test_every_published_reading_has_a_sensor():
    """Whatever the hub sends under `current` reaches an entity, bar the two
    location keys that are left out on purpose."""
    published = {f"current.{key}" for key in PAYLOAD["current"] if key != "aqi"}
    published |= {f"current.aqi.{key}" for key in PAYLOAD["current"]["aqi"]}
    assert published - {spec.mqtt_key for spec in OUTDOOR_SPECS} == set()


def test_the_location_is_not_exposed():
    """`city` and `country` say where the installation is. No sensor reads
    them, and no spec path touches them."""
    assert set(PAYLOAD) >= LOCATION_KEYS
    paths = " ".join(spec.mqtt_key for spec in OUTDOOR_SPECS)
    for key in LOCATION_KEYS:
        assert key not in paths, key
    assert PAYLOAD["city"] not in {str(v) for v in values().values()}


def test_carbon_monoxide_claims_no_device_class():
    """Home Assistant's CO device class accepts parts per million and nothing
    else; WeatherAPI gives µg/m³. Claiming the class would claim the unit."""
    co = BY_SUFFIX["outdoor_co"]
    assert co.unit == MICROGRAMS
    assert co.device_class is None


def test_every_other_pollutant_carries_the_class_that_takes_micrograms():
    expected = {
        "outdoor_no2": SensorDeviceClass.NITROGEN_DIOXIDE,
        "outdoor_o3": SensorDeviceClass.OZONE,
        "outdoor_so2": SensorDeviceClass.SULPHUR_DIOXIDE,
        "outdoor_pm25": SensorDeviceClass.PM25,
        "outdoor_pm10": SensorDeviceClass.PM10,
    }
    for suffix, device_class in expected.items():
        assert BY_SUFFIX[suffix].device_class is device_class, suffix
        assert BY_SUFFIX[suffix].unit == MICROGRAMS, suffix


def test_the_indices_are_bare_numbers():
    """1-6 for the EPA and 1-10 for DEFRA are ordinal bands. A unit would be a
    lie and a device class would need the whole label set."""
    for suffix in ("outdoor_epa_index", "outdoor_defra_index"):
        assert BY_SUFFIX[suffix].unit is None, suffix
        assert BY_SUFFIX[suffix].device_class is None, suffix


def test_the_readings_are_not_filed_as_diagnostics():
    """An outdoor temperature and an air-quality figure are readings, not
    plumbing: under Diagnostic they would be out of the way."""
    filed = [spec.suffix for spec in OUTDOOR_SPECS if spec.entity_category is not None]
    assert filed == []


def test_suffixes_and_paths_are_unique():
    suffixes = [spec.suffix for spec in OUTDOOR_SPECS]
    paths = [spec.mqtt_key for spec in OUTDOOR_SPECS]
    assert sorted(suffixes) == sorted(set(suffixes))
    assert sorted(paths) == sorted(set(paths))


def test_the_payload_stays_out_of_the_diagnostics_export():
    """`store.hub_health` is exported wholesale and carries nothing
    identifying; this payload carries the installation's town, so it must not
    follow it in. Read off the source because `diagnostics.py` cannot be
    imported under the Home Assistant stubs."""
    source = (
        Path(__file__).resolve().parents[3]
        / "custom_components/eurevia_regate_rsmart/diagnostics.py"
    ).read_text()
    for forbidden in ("store.outdoor", "outdoor"):
        assert forbidden not in source, (
            f"diagnostics.py mentions {forbidden!r}: the outdoor payload holds "
            "`city` and `country`, and REDACT would not touch them"
        )
