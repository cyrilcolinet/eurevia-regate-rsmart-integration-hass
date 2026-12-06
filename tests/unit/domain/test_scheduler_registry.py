"""Tests for scheduler number registry."""

from eurevia_regate_rsmart.domain.scheduler_registry import (
    SCHEDULER_NUMBER_SPECS,
    scheduler_number_specs_for_keys,
)


def test_scheduler_specs_from_snapshot_keys():
    specs = scheduler_number_specs_for_keys({"Day", "Night", "Stp", "Hyst", "Boost"})
    keys = {spec.mqtt_key for spec in specs}

    assert keys == {"Day", "Night", "Stp", "Hyst"}


def test_scheduler_specs_empty_when_no_scheduler_keys():
    assert scheduler_number_specs_for_keys({"Boost"}) == []


def test_every_flat_scheduler_range_holds_the_value_the_hub_publishes():
    """A range that excludes the live value makes the entity uneditable. The
    water setpoint arrived at 54 C against a 5-35 range built for room air."""
    live = {"Stp": 54, "Hyst": 14}
    for spec in SCHEDULER_NUMBER_SPECS:
        if spec.mqtt_key not in live:
            continue
        value = float(live[spec.mqtt_key])
        assert spec.min_value <= value <= spec.max_value, (
            f"{spec.mqtt_key}={value} outside [{spec.min_value}, {spec.max_value}]"
        )
