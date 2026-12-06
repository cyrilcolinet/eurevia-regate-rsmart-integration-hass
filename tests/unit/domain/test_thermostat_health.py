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
STALL_AFTER_S = 5400
MIN_DELTA_C = 0.3
MIN_GAP_C = 1.0
WEAK_LQI = 25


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


def checks(state, sample=None, now=NOW):
    findings = evaluate_zone_health(
        "chambre",
        "Chambre",
        state,
        sample,
        now=now,
        stall_after_s=STALL_AFTER_S,
        min_delta_c=MIN_DELTA_C,
        min_gap_c=MIN_GAP_C,
        weak_lqi_percent=WEAK_LQI,
    )
    return {finding.check for finding in findings}


def test_healthy_zone_has_no_findings():
    assert checks(healthy()) == set()


def test_comm_lost_is_an_error_and_hides_authorization():
    findings = evaluate_zone_health(
        "chambre",
        "Chambre",
        healthy(Com_Th=False, Authorized=False),
        None,
        now=NOW,
        stall_after_s=STALL_AFTER_S,
        min_delta_c=MIN_DELTA_C,
        min_gap_c=MIN_GAP_C,
        weak_lqi_percent=WEAK_LQI,
    )
    assert [finding.check for finding in findings] == [CHECK_COMM_LOST]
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


def test_active_demand_direction_ignores_blocked_zones():
    assert active_demand_direction(healthy(Demand=True, Tmp=18.0)) == "heat"
    assert active_demand_direction(healthy(Demand=True, Tmp=22.0)) == "cool"
    assert active_demand_direction(healthy(Demand=False)) is None
    assert active_demand_direction(healthy(Demand=True, Mode=0)) is None
    assert active_demand_direction(healthy(Demand=True, Window="Open")) is None
    assert active_demand_direction(healthy(Demand=True, Window=True)) is None
    assert active_demand_direction(healthy(Demand=True, Water_Auth=False)) is None
    assert active_demand_direction(healthy(Demand=True, Com_Th=False)) is None


def test_trend_sample_restarts_when_demand_stops():
    calling = healthy(Demand=True, Tmp=18.0)
    first = track_temp_trend(calling, None, now=NOW)
    assert first == TempTrendSample("heat", NOW, 18.0)

    later = NOW + timedelta(minutes=30)
    assert track_temp_trend(calling, first, now=later) is first
    assert track_temp_trend(healthy(Demand=False), first, now=later) is None

    flipped = healthy(Demand=True, Tmp=24.0)
    assert track_temp_trend(flipped, first, now=later) == TempTrendSample("cool", later, 24.0)


def test_stall_reported_only_past_the_window_and_without_a_rise():
    sample = TempTrendSample("heat", NOW, 18.0)
    calling = healthy(Demand=True, Tmp=18.1)

    assert checks(calling, sample, now=NOW + timedelta(minutes=60)) == set()

    late = NOW + timedelta(minutes=120)
    findings = evaluate_zone_health(
        "chambre",
        "Chambre",
        calling,
        sample,
        now=late,
        stall_after_s=STALL_AFTER_S,
        min_delta_c=MIN_DELTA_C,
        min_gap_c=MIN_GAP_C,
        weak_lqi_percent=WEAK_LQI,
    )
    assert [finding.check for finding in findings] == [CHECK_NO_TEMP_MOVE]
    assert findings[0].placeholders == {
        "zone": "Chambre",
        "minutes": "120",
        "setpoint": "21.0",
        "start_temp": "18.0",
        "temp": "18.1",
    }

    assert checks(healthy(Demand=True, Tmp=18.4), sample, now=late) == set()


def test_no_stall_when_the_zone_already_sits_at_its_setpoint():
    sample = TempTrendSample("heat", NOW, 20.7)
    late = NOW + timedelta(minutes=120)
    assert checks(healthy(Demand=True, Tmp=20.7, Stp_Comf=21.0), sample, now=late) == set()


def test_cooling_stall_counts_the_drop():
    sample = TempTrendSample("cool", NOW, 26.0)
    late = NOW + timedelta(minutes=120)
    assert checks(healthy(Demand=True, Tmp=25.9, Stp_Comf=22.0), sample, now=late) == {
        CHECK_NO_TEMP_MOVE
    }
    assert checks(healthy(Demand=True, Tmp=25.5, Stp_Comf=22.0), sample, now=late) == set()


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
        stall_after_s=STALL_AFTER_S,
        min_delta_c=MIN_DELTA_C,
        min_gap_c=MIN_GAP_C,
        weak_lqi_percent=WEAK_LQI,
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

    assert zigbee_inventory(None) == {
        "device_count": 0,
        "router_count": 0,
        "has_repeater": False,
        "devices": [],
    }
