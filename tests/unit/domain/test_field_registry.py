"""Tests for the MQTT field -> sensor metadata registry."""

from eurevia_regate_rsmart.domain.field_registry import (
    TERMINAL_FIELD_SPECS,
    TERMINAL_FIELD_SPECS_BY_KEY,
    ZONE_FIELD_SPECS,
)
from homeassistant.const import UnitOfTemperature, UnitOfTime

# Trimmed from a live reGATE terminal payload.
TERMINAL = {
    "Operating_Mode": "Auto",
    "Operating_Priority": "Auto",
    "Window_Open_Mode": "Off",
    "Absence_Detection_Mode": "Stand-By",
    "Operating_authorization": True,
    "Water_Auth": True,
    "Comm": True,
    "Water_Temp": 42.7,
    "Fan_Speed": 20,
    "Window_Open_Timer": 30000,
    "Window_Close_Timer": 5000,
    "Absence_Detection_Timer": 300000,
    "Presence_Detection_Timer": 0,
    "Fan_Timer": 0,
    "P_Timer_Max": 120,
    "P_Timer_Def": 30,
}
ZONE = {
    "Com_Th": True,
    "Authorized": True,
    "Water_Auth": True,
    "Operating_Auth": True,
    "Demand": False,
}


def test_enum_fields_are_read_as_text():
    """The hub sends labels for these, and `as_int` on a label yields None,
    which Home Assistant renders as `unknown` rather than the value."""
    expected = {
        "Operating_Priority": "Auto",
        "Window_Open_Mode": "Off",
        "Absence_Detection_Mode": "Stand-By",
    }
    for key, value in expected.items():
        assert TERMINAL_FIELD_SPECS_BY_KEY[key].value_fn(TERMINAL) == value, key


def test_a_missing_enum_field_stays_none():
    for key in ("Operating_Priority", "Window_Open_Mode", "Absence_Detection_Mode"):
        assert TERMINAL_FIELD_SPECS_BY_KEY[key].value_fn({}) is None, key


def test_no_timer_is_published_in_the_wrong_unit():
    """A delay in milliseconds labelled as minutes reads as months on the card:
    the absence delay showed `300000 min`, which is 208 days."""
    a_day = 24 * 60
    implausible = [
        f"{spec.mqtt_key}={spec.value_fn(TERMINAL)} min"
        for spec in TERMINAL_FIELD_SPECS
        if spec.unit is UnitOfTime.MINUTES
        and spec.value_fn is not None
        and (spec.value_fn(TERMINAL) or 0) > a_day
    ]
    assert implausible == [], f"timers that cannot be minutes: {implausible}"


def test_the_window_and_detection_delays_are_milliseconds():
    for key in (
        "Window_Open_Timer",
        "Window_Close_Timer",
        "Absence_Detection_Timer",
        "Presence_Detection_Timer",
    ):
        assert TERMINAL_FIELD_SPECS_BY_KEY[key].unit is UnitOfTime.MILLISECONDS, key


def test_the_countdown_timers_stay_minutes():
    """`Fan_Timer` and `P_Timer_Left` are the user-facing countdowns, in the same
    unit as `P_Timer_Def` (30) and `P_Timer_Max` (120)."""
    for key in ("Fan_Timer", "P_Timer_Left"):
        assert TERMINAL_FIELD_SPECS_BY_KEY[key].unit is UnitOfTime.MINUTES, key


def test_a_boolean_field_renders_as_a_boolean():
    """`Operating_authorization` read `1` beside five siblings reading `True`:
    the same kind of value in two representations."""
    assert TERMINAL_FIELD_SPECS_BY_KEY["Operating_authorization"].value_fn(TERMINAL) is True


def test_no_boolean_field_is_rendered_as_a_number():
    mixed = []
    for specs, payload in ((TERMINAL_FIELD_SPECS, TERMINAL), (ZONE_FIELD_SPECS, ZONE)):
        for spec in specs:
            raw = payload.get(spec.mqtt_key)
            if not isinstance(raw, bool) or spec.value_fn is None:
                continue
            value = spec.value_fn(payload)
            if not isinstance(value, bool):
                mixed.append(f"{spec.mqtt_key}: {raw!r} -> {value!r}")

    assert mixed == [], f"booleans not rendered as booleans: {mixed}"


def test_the_zone_temperature_is_a_measurement_sensor():
    """`Tmp` is what the zone's climate entity shows as its current temperature;
    as a sensor it gets long-term statistics without a template helper."""
    spec = next(spec for spec in ZONE_FIELD_SPECS if spec.mqtt_key == "Tmp")
    assert spec.translation_key == "zone_temperature"
    assert spec.unit is UnitOfTemperature.CELSIUS
    assert spec.entity_category is None
    assert spec.value_fn({"Tmp": "21.5"}) == 21.5
    assert spec.value_fn({}) is None
