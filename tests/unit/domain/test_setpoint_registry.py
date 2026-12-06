"""Tests for the writable zone setpoint registry."""

from eurevia_regate_rsmart.domain.setpoint_registry import (
    SETPOINT_SPECS_BY_KEY,
    setpoint_specs_for_keys,
)

# Trimmed from a live reGATE zone payload. The offsets are the installer's
# sensor calibration, and two of the three are negative.
ZONE = {
    "Stp_Comf": 22,
    "Stp_Comf_Min": 14,
    "Stp_Comf_Max": 23,
    "Stp_Eco_H": 16,
    "Stp_Eco_C": 25,
    "Stp_Reduc_H": 19,
    "Stp_Reduc_C": 28,
    "Tmp_Offset": -1.6,
}


def test_no_range_excludes_the_value_the_hub_publishes():
    """A number entity whose range excludes its own value cannot be edited at
    all: Home Assistant refuses the write before it reaches MQTT."""
    out_of_range = [
        f"{spec.mqtt_key}={ZONE[spec.mqtt_key]} outside [{spec.min_value}, {spec.max_value}]"
        for spec in setpoint_specs_for_keys(set(ZONE))
        if not spec.min_value <= ZONE[spec.mqtt_key] <= spec.max_value
    ]
    assert out_of_range == [], f"unwritable number entities: {out_of_range}"


def test_the_offset_range_spans_both_signs():
    """A calibration offset is normally negative; a room-temperature range
    cannot hold it."""
    spec = SETPOINT_SPECS_BY_KEY["Tmp_Offset"]
    assert spec.min_value < 0 < spec.max_value
    assert spec.step == 0.1


def test_the_temperature_setpoints_keep_the_room_range():
    for key in ("Stp_Comf", "Stp_Eco_H", "Stp_Reduc_H"):
        spec = SETPOINT_SPECS_BY_KEY[key]
        assert (spec.min_value, spec.max_value) == (5.0, 35.0), key
