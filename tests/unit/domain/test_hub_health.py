"""Tests for the hub vitals reader."""

from __future__ import annotations

import json
from pathlib import Path

from eurevia_regate_rsmart.domain.hub_health import (
    HUB_HEALTH_SPECS,
    global_alarm_active,
    hub_health_specs,
    parse_percent,
    parse_uptime_minutes,
)

# One whole `{prefix}/global/health` message, as captured. Whole rather than
# trimmed: the point of most of what follows is that nothing in it is missed.
PAYLOAD = json.loads(
    (Path(__file__).resolve().parents[3] / "tests/fixtures/hub_health.json").read_text()
)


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
    # Captured on 4.1.6 once the hub had run for more than a day.
    assert parse_uptime_minutes("2 days 9:37") == 3457
    assert parse_uptime_minutes("1 day 0:05") == 1445


def test_an_unknown_uptime_shape_stays_unknown():
    # A guess here would read as a real reboot age; None is the honest answer.
    assert parse_uptime_minutes("3 days") is None
    assert parse_uptime_minutes("1:07:42") is None
    assert parse_uptime_minutes(None) is None


def test_every_spec_reads_a_value_off_the_real_payload():
    """A spec reading None against a payload that carries its key is a sensor
    that would show `unknown` for ever — which is what a typo in one of the
    hub's space-separated keys looks like."""
    silent = sorted(key for key, value in spec_values(PAYLOAD).items() if value is None)
    assert silent == [], f"specs that read nothing: {silent}"


def test_the_parsers_agree_with_the_wire():
    values = spec_values(PAYLOAD)
    assert values["hub_uptime"] == 678  # "11:18"
    assert values["hub_cpu_temp"] == 57.0
    assert values["hub_disk"] == 22  # "22%"
    assert values["hub_hard_reboots"] == 3
    assert values["hub_last_incident"] == "none"
    assert values["hub_ram_node_red"] == 320260


def test_every_published_vital_has_a_sensor():
    """`hub_health_specs` filters by the payload, so a key with no spec is not
    an error anywhere — it is simply absent. This is where that gets loud."""
    unexposed = sorted(set(PAYLOAD) - {spec.mqtt_key for spec in HUB_HEALTH_SPECS})
    assert unexposed == [], f"vitals the hub publishes with no sensor: {unexposed}"


def test_no_spec_reads_a_key_the_hub_never_sends():
    phantom = sorted({spec.mqtt_key for spec in HUB_HEALTH_SPECS} - set(PAYLOAD))
    assert phantom == [], f"specs with no key on the wire: {phantom}"


def test_suffixes_are_unique():
    """`suffix` is the tail of the unique_id: a collision drops an entity
    silently, and the generated families make that easy to do."""
    suffixes = [spec.suffix for spec in HUB_HEALTH_SPECS]
    assert sorted(suffixes) == sorted(set(suffixes))


def test_only_the_since_boot_extremes_are_hidden_by_default():
    """38 rows on one device page is a wall, so the extremes ship available and
    off. The rest — per-service memory and the watchdog counters — ship on."""
    off = {spec.suffix for spec in HUB_HEALTH_SPECS if not spec.enabled_by_default}
    assert off == {s.suffix for s in HUB_HEALTH_SPECS if s.suffix.endswith(("_min", "_max"))}
    on = {spec.suffix for spec in HUB_HEALTH_SPECS if spec.enabled_by_default}
    assert {
        "hub_ram_node_red",
        "hub_ram_zigbee2mqtt",
        "hub_load_restart_zigbee2mqtt",
        "hub_load_reboot_system",
    } <= on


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
