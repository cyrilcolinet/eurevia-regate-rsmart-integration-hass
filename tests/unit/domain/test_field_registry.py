"""Tests for the MQTT field -> sensor metadata registry."""

from eurevia_regate_rsmart.domain.field_registry import TERMINAL_FIELD_SPECS_BY_KEY

# Trimmed from a live reGATE terminal payload.
TERMINAL = {
    "Operating_Mode": "Auto",
    "Operating_Priority": "Auto",
    "Window_Open_Mode": "Off",
    "Absence_Detection_Mode": "Stand-By",
    "Water_Temp": 42.7,
    "Fan_Speed": 20,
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
