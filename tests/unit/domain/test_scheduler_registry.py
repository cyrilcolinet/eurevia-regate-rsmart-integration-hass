"""Tests for scheduler number registry."""

from eurevia_regate_rsmart.domain.scheduler_registry import (
    SCHEDULER_NUMBER_SPECS,
    read_scheduler_value,
    scheduler_number_specs_for_keys,
    scheduler_write_payload,
)


def test_scheduler_specs_from_snapshot_keys():
    specs = scheduler_number_specs_for_keys({"Day", "Night", "Stp", "Hyst", "Boost"})
    keys = {spec.mqtt_key for spec in specs}

    assert keys == {"Day", "Night", "Stp", "Hyst"}


def test_scheduler_specs_empty_when_no_scheduler_keys():
    assert scheduler_number_specs_for_keys({"Boost"}) == []


def test_nested_day_and_night_are_read_through_their_hour():
    """The hub sends `{"hour": 6, "min": 0}`; a flat read of the key is None."""
    state = {"Day": {"hour": 6, "min": 0}, "Night": {"hour": 0, "min": 0}, "Stp": 54, "Hyst": 14}
    by_key = {spec.mqtt_key: spec for spec in SCHEDULER_NUMBER_SPECS}

    assert read_scheduler_value(state, by_key["Day"]) == 6.0
    assert read_scheduler_value(state, by_key["Night"]) == 0.0
    assert read_scheduler_value(state, by_key["Stp"]) == 54.0
    assert read_scheduler_value(state, by_key["Hyst"]) == 14.0
    # A key the hub has not sent, and a nested key sent as a bare number.
    assert read_scheduler_value({}, by_key["Day"]) is None
    assert read_scheduler_value({"Day": 6}, by_key["Day"]) is None


def test_writing_an_hour_keeps_the_minutes():
    """Sending `{"Day": 7}` would replace the object; dropping `min` would move
    a schedule set at half past the hour."""
    by_key = {spec.mqtt_key: spec for spec in SCHEDULER_NUMBER_SPECS}
    state = {"Day": {"hour": 6, "min": 30}, "Stp": 54}

    assert scheduler_write_payload(state, by_key["Day"], 7) == {"Day": {"hour": 7, "min": 30}}
    assert scheduler_write_payload(state, by_key["Stp"], 55.5) == {"Stp": 55.5}
    assert scheduler_write_payload(state, by_key["Stp"], 55.0) == {"Stp": 55}
    # Nothing published yet: the hub still has to receive a usable object.
    assert scheduler_write_payload({}, by_key["Night"], 22) == {"Night": {"hour": 22}}


def test_every_scheduler_range_holds_the_value_the_hub_publishes():
    """A range that excludes the live value makes the entity uneditable. The
    water setpoint arrived at 54 C against a 5-35 range built for room air."""
    live = {"Day": {"hour": 6, "min": 0}, "Night": {"hour": 0, "min": 0}, "Stp": 54, "Hyst": 14}
    for spec in SCHEDULER_NUMBER_SPECS:
        value = read_scheduler_value(live, spec)
        assert value is not None, spec.mqtt_key
        assert spec.min_value <= value <= spec.max_value, (
            f"{spec.mqtt_key}={value} outside [{spec.min_value}, {spec.max_value}]"
        )
