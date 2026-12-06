"""Tests for the hub vitals reader."""

from __future__ import annotations

from eurevia_regate_rsmart.domain.hub_health import (
    HUB_HEALTH_SPECS,
    global_alarm_active,
    hub_health_specs,
    parse_percent,
    parse_uptime_minutes,
)

# Trimmed from a real `{prefix}/global/health` payload.
PAYLOAD = {
    "uptime": "1:12",
    "loadavg": 0.60,
    "loadavg max": 4.21,
    "cpu temp": 56,
    "ram usage": 727576,
    "/apps usage": "22%",
    "zigbee2mqtt reboots": 0,
    "hard reboot": 3,
    "last incident": "none",
}


def spec_values(payload):
    return {spec.translation_key: spec.value_fn(payload) for spec in HUB_HEALTH_SPECS}


def test_percent_strings_lose_their_sign():
    assert parse_percent("22%") == 22
    assert parse_percent("100%") == 100
    assert parse_percent(None) is None
    assert parse_percent("n/a") is None


def test_uptime_is_read_as_minutes():
    assert parse_uptime_minutes("1:12") == 72
    assert parse_uptime_minutes("0:07") == 7
    assert parse_uptime_minutes("120:00") == 7200


def test_an_unknown_uptime_shape_stays_unknown():
    # A guess here would read as a real reboot age; None is the honest answer.
    assert parse_uptime_minutes("3 days") is None
    assert parse_uptime_minutes("1:07:42") is None
    assert parse_uptime_minutes(None) is None


def test_every_spec_reads_the_real_payload():
    assert spec_values(PAYLOAD) == {
        "hub_uptime": 72,
        "hub_cpu_temp": 56.0,
        "hub_load": 0.6,
        "hub_ram": 727576,
        "hub_disk": 22,
        "hub_zigbee_restarts": 0,
        "hub_hard_reboots": 3,
        "hub_last_incident": "none",
    }


def test_specs_are_filtered_to_published_keys():
    assert [spec.translation_key for spec in hub_health_specs({"uptime": "1:12"})] == ["hub_uptime"]
    assert hub_health_specs({}) == []
    assert hub_health_specs(None) == []
    assert len(hub_health_specs(PAYLOAD)) == len(HUB_HEALTH_SPECS)


def test_global_alarm_only_trips_on_a_true_flag():
    assert global_alarm_active({"Seasons": 0, "Global_Alarm": True}) is True
    assert global_alarm_active({"Seasons": 0, "Global_Alarm": False}) is False
    # Read through as_bool like every other hub flag: the hub has only ever been
    # seen publishing a JSON boolean here, so don't assume that is all it sends.
    assert global_alarm_active({"Global_Alarm": "true"}) is True
    assert global_alarm_active({"Global_Alarm": 1}) is True
    assert global_alarm_active({"Global_Alarm": "false"}) is False
    # An absent or unreadable flag is not an alarm.
    assert global_alarm_active({"Seasons": 0}) is False
    assert global_alarm_active({"Global_Alarm": "peut-etre"}) is False
    assert global_alarm_active(None) is False
