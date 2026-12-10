"""Tests for system device number specs."""

from eurevia_regate_rsmart.domain.system_registry import (
    system_number_specs_for_keys,
)


def test_system_number_specs_only_for_present_keys():
    specs = system_number_specs_for_keys({"Heating_Mode", "PAC", "Comm"})
    assert [spec.mqtt_key for spec in specs] == ["Heating_Mode", "PAC"]
