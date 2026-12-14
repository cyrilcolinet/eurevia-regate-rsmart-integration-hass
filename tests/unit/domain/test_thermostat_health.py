"""Tests for per-zone thermostat health checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from eurevia_regate_rsmart.domain.thermostat_health import (
    CHECK_BATTERY_LOW,
    CHECK_COMM_LOST,
    CHECK_LINK_WEAK,
    CHECK_NO_TEMP_MOVE,
    CHECK_NOT_AUTHORIZED,
    SEVERITY_ERROR,
    TempTrendSample,
    active_demand_direction,
    evaluate_health,
    evaluate_zone_health,
    track_temp_trend,
    zigbee_inventory,
)

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
LATE = NOW + timedelta(minutes=120)
THRESHOLDS = {
    "stall_after_s": 5400,
    "min_delta_c": 0.3,
    "min_gap_c": 1.0,
    "weak_lqi_percent": 25,
}


def healthy(**overrides):
    state = {
        "Com_Th": True,
        "Battery": "Good",
        "Battery_low": False,
        "LQI_percent": 60,
        "Authorized": True,
        "Water_Auth": True,
        "Operating_Auth": True,
        "Demand": False,
        "Window": "Close",
        "Mode": 1,
        "Tmp": 20.0,
        "Stp_Comf": 21.0,
    }
    state.update(overrides)
    return state


def findings_for(state, sample=None, now=NOW, cooling_active=False):
    return evaluate_zone_health(
        "chambre",
        "Chambre",
        state,
        sample,
        now=now,
        cooling_active=cooling_active,
        **THRESHOLDS,
    )


def checks(state, sample=None, now=NOW, cooling_active=False):
    return {f.check for f in findings_for(state, sample, now, cooling_active)}


def test_healthy_zone_has_no_findings():
    assert checks(healthy()) == set()


def test_comm_lost_is_an_error_and_hides_authorization():
    findings = findings_for(healthy(Com_Th=False, Authorized=False))
    assert [f.check for f in findings] == [CHECK_COMM_LOST]
    assert findings[0].severity == SEVERITY_ERROR
    assert findings[0].translation_key == "zone_comm_lost"
    assert findings[0].placeholders["zone"] == "Chambre"


def test_not_authorized_while_comm_is_alive():
    assert checks(healthy(Authorized=False)) == {CHECK_NOT_AUTHORIZED}


def test_battery_trips_on_the_flag_and_on_known_bad_labels_only():
    assert checks(healthy(Battery_low=True)) == {CHECK_BATTERY_LOW}
    assert checks(healthy(Battery="Low")) == {CHECK_BATTERY_LOW}
    assert checks(healthy(Battery="OK")) == set()
    # An unknown label must not become a standing warning.
    assert checks(healthy(Battery="Niveau 3")) == set()
    assert checks(healthy(Battery=None)) == set()


def test_weak_link_uses_percent_threshold():
    assert checks(healthy(LQI_percent=20)) == {CHECK_LINK_WEAK}
    assert checks(healthy(LQI_percent=25)) == set()
    assert checks(healthy(LQI_percent=None)) == set()


def test_active_demand_direction_follows_the_installation_axis():
    calling = healthy(Demand=True, Tmp=18.0)
    assert active_demand_direction(calling, cooling_active=False) == "heat"
    assert active_demand_direction(calling, cooling_active=True) == "cool"


def test_active_demand_direction_ignores_blocked_zones():
    def direction(**overrides):
        return active_demand_direction(healthy(**overrides), cooling_active=False)

    assert direction(Demand=True) == "heat"
    assert direction(Demand=False) is None
    assert direction(Demand=True, Mode=0) is None
    assert direction(Demand=True, Window="Open") is None
    assert direction(Demand=True, Window=True) is None
    assert direction(Demand=True, Water_Auth=False) is None
    assert direction(Demand=True, Operating_Auth=False) is None
    assert direction(Demand=True, Authorized=False) is None
    assert direction(Demand=True, Com_Th=False) is None


def track(state, previous=None, now=NOW, cooling_active=False):
    return track_temp_trend(
        state,
        previous,
        now=now,
        cooling_active=cooling_active,
        min_gap_c=THRESHOLDS["min_gap_c"],
    )


def test_trend_sample_restarts_when_demand_stops_or_the_axis_flips():
    calling = healthy(Demand=True, Tmp=18.0)
    first = track(calling)
    assert first == TempTrendSample("heat", NOW, 18.0)

    later = NOW + timedelta(minutes=30)
    assert track(calling, first, now=later) is first
    assert track(healthy(Demand=False), first, now=later) is None

    flipped = healthy(Demand=True, Tmp=24.0, Stp_Comf=21.0)
    assert track(flipped, first, now=later, cooling_active=True) == TempTrendSample(
        "cool", later, 24.0
    )


def test_stall_reported_only_past_the_window_and_without_a_rise():
    sample = TempTrendSample("heat", NOW, 18.0)
    calling = healthy(Demand=True, Tmp=18.1)

    assert checks(calling, sample, now=NOW + timedelta(minutes=60)) == set()

    findings = findings_for(calling, sample, now=LATE)
    assert [f.check for f in findings] == [CHECK_NO_TEMP_MOVE]
    assert findings[0].placeholders == {
        "zone": "Chambre",
        "minutes": "120",
        "setpoint": "21.0",
        "start_temp": "18.0",
        "temp": "18.1",
    }

    # A real rise clears it.
    assert checks(healthy(Demand=True, Tmp=18.4), sample, now=LATE) == set()


def test_a_rise_that_fell_back_is_not_a_stall():
    first = track(healthy(Demand=True, Tmp=20.1, Stp_Comf=22.0))
    risen = track(
        healthy(Demand=True, Tmp=20.4, Stp_Comf=22.0), first, now=NOW + timedelta(minutes=40)
    )
    assert risen == TempTrendSample("heat", NOW, 20.1, best=20.4)
    fallen = healthy(Demand=True, Tmp=20.0, Stp_Comf=22.0)
    kept = track(fallen, risen, now=LATE)
    assert kept is risen
    assert checks(fallen, kept, now=LATE) == set()


def test_no_stall_without_a_real_gap_left_to_the_setpoint():
    sample = TempTrendSample("heat", NOW, 20.7)
    # Hovering just under setpoint, and sitting above it, are both fine.
    assert checks(healthy(Demand=True, Tmp=20.7, Stp_Comf=21.0), sample, now=LATE) == set()
    assert checks(healthy(Demand=True, Tmp=23.0, Stp_Comf=21.0), sample, now=LATE) == set()


def test_cooling_stall_counts_the_drop():
    sample = TempTrendSample("cool", NOW, 26.0)
    cooling = {"Mode": 1, "Stp_Comf": 22.0, "Demand": True}
    assert checks(healthy(Tmp=25.9, **cooling), sample, now=LATE, cooling_active=True) == {
        CHECK_NO_TEMP_MOVE
    }
    assert checks(healthy(Tmp=25.5, **cooling), sample, now=LATE, cooling_active=True) == set()
    # Already below its cooling setpoint: nothing left to prove.
    assert checks(healthy(Tmp=21.5, **cooling), sample, now=LATE, cooling_active=True) == set()


def test_evaluate_health_names_zones_and_returns_samples():
    findings, samples = evaluate_health(
        {
            "sejour": healthy(Demand=True, Tmp=18.0),
            "chambre": healthy(Com_Th=False),
            "vide": {},
        },
        {"sejour": {"name": "Séjour"}},
        {},
        now=NOW,
        cooling_active=False,
        **THRESHOLDS,
    )
    assert [(f.zone_key, f.check) for f in findings] == [("chambre", CHECK_COMM_LOST)]
    assert samples == {"sejour": TempTrendSample("heat", NOW, 18.0)}


def test_zigbee_inventory_spots_the_repeater():
    payload = [
        {"deviceId": "0x01", "deviceInfo": {"type": "Coordinator", "network_address": 0}},
        {
            "deviceId": "0x02",
            "deviceInfo": {
                "type": "EndDevice",
                "network_address": 41189,
                "definition": {"model": "THERMOSTAT", "vendor": "Eurevia"},
            },
        },
        {
            "deviceId": "0x03",
            "deviceInfo": {
                "type": "Router",
                "network_address": 31037,
                "definition": {"model": "ZGA002", "vendor": "Aeotec"},
            },
        },
    ]
    inventory = zigbee_inventory(payload)
    assert inventory["device_count"] == 3
    assert inventory["router_count"] == 1
    assert inventory["has_repeater"] is True
    assert inventory["devices"][2]["model"] == "ZGA002"
    # IEEE addresses must stay out: diagnostics get pasted into issues.
    assert all("ieee" not in device for device in inventory["devices"])

    assert zigbee_inventory(None) == {
        "device_count": 0,
        "router_count": 0,
        "has_repeater": False,
        "devices": [],
    }


def test_a_rise_of_exactly_the_threshold_clears_the_stall():
    """Floating point decided this, not the rise: `18.9 - 18.6` is
    0.29999999999999716, so the zone that had moved stayed reported as stalled
    while `18.0 -> 18.3`, the same rise, cleared."""
    for start, reached in ((18.6, 18.9), (21.1, 21.4), (18.0, 18.3), (19.7, 20.0)):
        sample = TempTrendSample("heat", NOW, start)
        state = healthy(Demand=True, Tmp=reached, Stp_Comf=start + 4)
        assert checks(state, sample, now=LATE) == set(), f"{start} -> {reached}"

    # One step below the threshold is still a stall, whatever the decimals.
    for start, reached in ((18.6, 18.8), (21.1, 21.3)):
        sample = TempTrendSample("heat", NOW, start)
        state = healthy(Demand=True, Tmp=reached, Stp_Comf=start + 4)
        assert checks(state, sample, now=LATE) == {CHECK_NO_TEMP_MOVE}, f"{start} -> {reached}"


def test_a_gap_of_exactly_the_minimum_still_counts():
    """The same float error on the gap comparison hides a real stall instead.

    Rarer than on the rise: of the 0.1 K pairs exactly 1.0 K apart between 5 and
    35 degrees, six land under, and `16.4 - 15.4` is one of them at
    0.9999999999999982.
    """
    sample = TempTrendSample("heat", NOW, 15.4)
    state = healthy(Demand=True, Tmp=15.4, Stp_Comf=16.4)
    assert checks(state, sample, now=LATE) == {CHECK_NO_TEMP_MOVE}


def test_the_clock_only_runs_while_the_zone_has_ground_to_cover():
    """A window earned under one setpoint must not be spent against another.

    Switching to reduced or eco drops the zone to a lower setpoint it usually
    already meets. Carrying the comfort-era clock across would report a stall
    the moment the mode came back.
    """
    # Comfort at 22 with the room at 18.9: a real gap, the clock runs.
    comfort = healthy(Demand=True, Tmp=18.9, Mode=1, Stp_Comf=22.0)
    started = track(comfort)
    assert started is not None

    # Same room, now in reduced: 18.9 against Stp_Reduc_H 19.0 is 0.1 K.
    reduced = healthy(Demand=True, Tmp=18.9, Mode=2, Stp_Reduc_H=19.0)
    later = NOW + timedelta(minutes=200)
    assert track(reduced, started, now=later) is None

    # Back to comfort: a fresh window, not the three hours earned before.
    resumed = track(comfort, None, now=later)
    assert resumed is not None
    assert resumed.since == later


def test_a_zone_hovering_at_its_setpoint_never_accumulates_time():
    """`min_gap_c` is the whole eligibility rule, so a near-equal setpoint is
    silent however long it calls."""
    hovering = healthy(Demand=True, Tmp=20.5, Mode=1, Stp_Comf=21.0)
    assert track(hovering) is None
    assert checks(hovering, TempTrendSample("heat", NOW, 20.5), now=LATE) == set()


def test_raising_the_setpoint_does_not_restart_the_clock():
    """The opposite failure: keying the window on the setpoint would let a user
    nudging a cold room postpone the warning indefinitely."""
    calling = healthy(Demand=True, Tmp=18.0, Mode=1, Stp_Comf=22.0)
    first = track(calling)

    later = NOW + timedelta(minutes=60)
    nudged = healthy(Demand=True, Tmp=18.0, Mode=1, Stp_Comf=23.0)
    assert track(nudged, first, now=later) is first
