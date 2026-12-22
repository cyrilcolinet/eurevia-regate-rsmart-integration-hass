"""Tests for zone HVAC action aggregation (single installation heat/cool axis)."""

from eurevia_regate_rsmart.domain.hvac_mode import (
    aggregate_zone_hvac_action,
    aggregate_zone_hvac_activity,
    resolve_zone_hvac_activity,
)
from eurevia_regate_rsmart.domain.setpoints import (
    MODE_COMFORT,
    MODE_ECO,
    MODE_OFF,
    resolve_zone_hvac_action,
)


def test_resolve_zone_hvac_action_off():
    assert resolve_zone_hvac_action({"Mode": MODE_OFF}, cooling_active=False) == "off"


def test_resolve_zone_hvac_action_heat():
    assert resolve_zone_hvac_action({"Mode": MODE_COMFORT}, cooling_active=False) == "heat"


def test_aggregate_off_when_all_zones_off():
    zones = [{"Mode": MODE_OFF}, {"Mode": MODE_OFF}]
    assert aggregate_zone_hvac_action(zones, cooling_active=False) == "off"


def test_aggregate_heat_when_any_zone_on_and_not_cooling():
    zones = [{"Mode": MODE_OFF}, {"Mode": MODE_COMFORT}]
    assert aggregate_zone_hvac_action(zones, cooling_active=False) == "heat"


def test_aggregate_cool_when_system_is_cooling():
    zones = [{"Mode": MODE_ECO}, {"Mode": MODE_COMFORT}]
    assert aggregate_zone_hvac_action(zones, cooling_active=True) == "cool"


def calling(**overrides):
    """A zone that is enabled, allowed to run and asking for heat."""
    state = {
        "Mode": MODE_COMFORT,
        "Demand": True,
        "Com_Th": True,
        "Window": "Close",
        "Authorized": True,
        "Water_Auth": True,
        "Operating_Auth": True,
    }
    state.update(overrides)
    return state


def test_activity_separates_a_served_zone_from_a_satisfied_one():
    assert resolve_zone_hvac_activity(calling(), cooling_active=False) == "heating"
    # Same mode, nothing asked for: the mode alone cannot tell these apart.
    assert resolve_zone_hvac_activity(calling(Demand=False), cooling_active=False) == "idle"
    assert resolve_zone_hvac_activity({"Mode": MODE_OFF}, cooling_active=False) == "off"


def test_activity_follows_the_installation_axis():
    assert resolve_zone_hvac_activity(calling(), cooling_active=True) == "cooling"


def test_a_blocked_zone_is_idle_not_heating():
    """Demand alone is not enough: the terminal cannot answer a blocked call."""
    for blocked in (
        {"Window": "Open"},
        {"Com_Th": False},
        {"Authorized": False},
        {"Water_Auth": False},
        {"Operating_Auth": False},
    ):
        state = calling(**blocked)
        assert resolve_zone_hvac_activity(state, cooling_active=False) == "idle", blocked


def test_aggregate_activity_reports_the_busiest_zone():
    satisfied = calling(Demand=False)
    assert aggregate_zone_hvac_activity([satisfied, calling()], cooling_active=False) == "heating"
    assert aggregate_zone_hvac_activity([satisfied, satisfied], cooling_active=False) == "idle"
    assert (
        aggregate_zone_hvac_activity([{"Mode": MODE_OFF}, {"Mode": MODE_OFF}], cooling_active=False)
        == "off"
    )
    # An empty state must not be read as a zone sitting idle.
    assert aggregate_zone_hvac_activity([{}, {}], cooling_active=False) == "off"


def test_a_closed_outlet_overrides_the_call():
    """The terminal is not blowing into the zone, whatever the thermostat asks."""
    for damper, expected in ((False, "idle"), (True, "heating"), (None, "heating")):
        activity = resolve_zone_hvac_activity(calling(), cooling_active=False, damper_open=damper)
        assert activity == expected, damper


def test_an_open_outlet_alone_is_not_heating():
    """Older hubs keep every enabled zone's outlet open, call or not."""
    state = calling(Demand=False)
    assert resolve_zone_hvac_activity(state, cooling_active=False, damper_open=True) == "idle"


def test_aggregate_activity_reads_each_zone_outlet():
    states = [calling(), calling(Demand=False)]
    assert (
        aggregate_zone_hvac_activity(states, cooling_active=False, dampers=[False, True]) == "idle"
    )
    assert (
        aggregate_zone_hvac_activity(states, cooling_active=False, dampers=[True, False])
        == "heating"
    )
