"""End-to-end checks on a live snapshot where one zone calls without warming up.

The frozen `regate_snapshot` is deliberately healthy, so it can only prove the
checks stay silent. This snapshot is the opposite case, taken off a real hub:
Zone Alpha has been calling for hours with hot water at the terminal and its
temperature has not moved, while its two sisters sit above their setpoints.
It is what pins the numbers Home Assistant shows for temperature, setpoint and
demand to the payloads the hub actually publishes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from eurevia_regate_rsmart.const import (
    HEALTH_STALL_AFTER_S,
    HEALTH_STALL_MIN_DELTA_C,
    HEALTH_STALL_MIN_GAP_C,
    HEALTH_WEAK_LQI_PERCENT,
)
from eurevia_regate_rsmart.domain.field_registry import (
    TERMINAL_FIELD_SPECS,
    TERMINAL_FIELD_SPECS_BY_KEY,
    ZONE_FIELD_SPECS,
)
from eurevia_regate_rsmart.domain.hvac_mode import (
    aggregate_zone_hvac_activity,
    resolve_zone_hvac_activity,
)
from eurevia_regate_rsmart.domain.mapping import (
    build_zone_cfg_from_zones_raw,
    compute_zone_mappings,
    is_thermostat_hvac_payload,
    normalize_th_id,
)
from eurevia_regate_rsmart.domain.setpoint_registry import (
    SETPOINT_SPECS_BY_KEY,
    setpoint_specs_for_keys,
)
from eurevia_regate_rsmart.domain.setpoints import read_active_setpoint, resolve_zone_hvac_action
from eurevia_regate_rsmart.domain.thermostat_commands import thermostat_ieee
from eurevia_regate_rsmart.domain.thermostat_health import (
    CHECK_NO_TEMP_MOVE,
    TempTrendSample,
    active_demand_direction,
    evaluate_health,
)
from eurevia_regate_rsmart.lib.conversion import as_float
from homeassistant.const import UnitOfTime

pytestmark = pytest.mark.e2e

SNAPSHOT = Path(__file__).resolve().parent.parent / "fixtures" / "calling_zone_snapshot.json"

THRESHOLDS = {
    "stall_after_s": HEALTH_STALL_AFTER_S,
    "min_delta_c": HEALTH_STALL_MIN_DELTA_C,
    "min_gap_c": HEALTH_STALL_MIN_GAP_C,
    "weak_lqi_percent": HEALTH_WEAK_LQI_PERCENT,
}


@pytest.fixture(scope="module")
def snapshot():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def zone_cfg(snapshot):
    return build_zone_cfg_from_zones_raw(snapshot["zones"])


@pytest.fixture(scope="module")
def zone_state(snapshot, zone_cfg):
    """Zone states as the integration builds them, not as hand-picked dicts."""
    hvac_raw = snapshot["hvac_devices"]
    hvac_id_to_th_id = {
        device_id: normalize_th_id(payload.get("Th_ID"))
        for device_id, payload in hvac_raw.items()
        if is_thermostat_hvac_payload(payload)
    }
    _th, _ids, state = compute_zone_mappings(
        zone_cfg, snapshot["zigbee_devices"], hvac_raw, hvac_id_to_th_id
    )
    assert set(state) == set(zone_cfg), "every zone of the snapshot must map"
    return state


def zone_by_name(zone_cfg, zone_state, name):
    for key, cfg in zone_cfg.items():
        if cfg.get("name") == name:
            return zone_state[key]
    raise AssertionError(f"zone {name} missing from the snapshot")


def test_each_zone_reports_its_own_temperature_and_setpoint(zone_cfg, zone_state):
    """The pair a thermostat card shows: measured temperature and active setpoint."""
    expected = {
        "Zone Alpha": (18.6, 22.0),
        "Zone Beta": (21.7, 21.0),
        "Zone Gamma": (20.6, 20.0),
    }
    for name, (temp, setpoint) in expected.items():
        state = zone_by_name(zone_cfg, zone_state, name)
        # Exactly what EureviaRegateZoneClimate exposes: as_float(Tmp) and the
        # setpoint of the active mode. climate.py cannot be imported under the
        # test stubs, so these two calls are the closest the suite can get.
        assert as_float(state.get("Tmp")) == temp, name
        assert read_active_setpoint(state, cooling_active=False) == setpoint, name
        # Comfort mode on a heating install reads as heat, never as the raw mode.
        assert resolve_zone_hvac_action(state, cooling_active=False) == "heat", name


def test_only_the_zone_under_its_setpoint_calls_for_heat(zone_cfg, zone_state):
    """Who the integration counts as calling. The hub's own deadband decides
    this, not the raw gap, so the direction is asserted per zone rather than
    derived from the temperatures."""
    expected = {"Zone Alpha": "heat", "Zone Beta": None, "Zone Gamma": None}
    for name, direction in expected.items():
        state = zone_by_name(zone_cfg, zone_state, name)
        assert active_demand_direction(state, cooling_active=False) == direction, name


def test_nothing_is_flagged_on_the_first_tick(zone_cfg, zone_state):
    """A fresh trend sample cannot stall: the two healthy zones must stay quiet."""
    findings, samples = evaluate_health(
        zone_state,
        zone_cfg,
        {},
        now=datetime.now(UTC),
        cooling_active=False,
        **THRESHOLDS,
    )
    assert findings == []
    # Only the calling zone starts a trend sample.
    assert len(samples) == 1


def test_the_zone_that_calls_without_warming_is_the_only_one_reported(zone_cfg, zone_state):
    start = datetime(2026, 12, 6, 16, 11, tzinfo=UTC)
    later = start + timedelta(seconds=HEALTH_STALL_AFTER_S + 60)
    _first, samples = evaluate_health(
        zone_state, zone_cfg, {}, now=start, cooling_active=False, **THRESHOLDS
    )

    findings, _ = evaluate_health(
        zone_state, zone_cfg, samples, now=later, cooling_active=False, **THRESHOLDS
    )

    assert [finding.check for finding in findings] == [CHECK_NO_TEMP_MOVE]
    finding = findings[0]
    assert finding.placeholders["zone"] == "Zone Alpha"
    assert finding.placeholders["setpoint"] == "22.0"
    assert finding.placeholders["start_temp"] == "18.6"
    assert finding.placeholders["temp"] == "18.6"


def test_a_real_rise_clears_the_stall(zone_cfg, zone_state):
    """Guards the guard: the same zone must go quiet once it actually warms."""
    state = dict(zone_by_name(zone_cfg, zone_state, "Zone Alpha"))
    sample = TempTrendSample("heat", datetime(2026, 12, 6, 16, 11, tzinfo=UTC), 18.6)
    later = sample.since + timedelta(seconds=HEALTH_STALL_AFTER_S + 60)

    state["Tmp"] = 18.6 + HEALTH_STALL_MIN_DELTA_C
    warmed = {key: state for key, cfg in zone_cfg.items() if cfg.get("name") == "Zone Alpha"}
    cfg = {key: zone_cfg[key] for key in warmed}
    findings, _ = evaluate_health(
        warmed, cfg, dict.fromkeys(warmed, sample), now=later, cooling_active=False, **THRESHOLDS
    )
    assert findings == []


def test_terminal_sensors_read_the_live_terminal_payload(snapshot):
    """Water, air, fan and valve: what the repair tells the user to go and check."""
    terminal = snapshot["hvac_devices"]["10"]
    expected = {
        "Water_Temp": 42.7,
        "Air_Temp": 48.9,
        "Fan_Speed": 20,
        "Valve_Cmd": 100,
        "Valve_Cmd_Corrected": 90,
    }
    for key, value in expected.items():
        spec = TERMINAL_FIELD_SPECS_BY_KEY[key]
        assert spec.value_fn(terminal) == value, key


def test_terminal_enum_fields_stay_text(snapshot):
    """The hub sends labels here, and `as_int` on one of them reads as unknown."""
    terminal = snapshot["hvac_devices"]["10"]
    expected = {
        "Operating_Priority": "Auto",
        "Window_Open_Mode": "Off",
        "Absence_Detection_Mode": "Stand-By",
    }
    for key, value in expected.items():
        assert terminal[key] == value, f"snapshot drifted on {key}"
        spec = TERMINAL_FIELD_SPECS_BY_KEY[key]
        assert spec.value_fn(terminal) == value, key


@pytest.mark.parametrize("which", ["terminal", "zone"])
def test_no_published_field_reads_as_unknown(snapshot, zone_cfg, zone_state, which):
    """A spec that returns None on a value the hub published shows as `unknown`
    in Home Assistant. That is how the three enum fields hid for months, so the
    whole registry is swept instead of the keys someone remembered to list."""
    if which == "terminal":
        specs, payloads = TERMINAL_FIELD_SPECS, [snapshot["hvac_devices"]["10"]]
    else:
        specs, payloads = ZONE_FIELD_SPECS, list(zone_state.values())

    blind = []
    for payload in payloads:
        for spec in specs:
            if spec.value_fn is None or payload.get(spec.mqtt_key) is None:
                continue
            if spec.value_fn(payload) is None:
                blind.append(f"{spec.mqtt_key}={payload[spec.mqtt_key]!r}")

    assert blind == [], f"{which} specs returning None on a published value: {blind}"


def test_no_writable_setpoint_rejects_the_value_the_hub_publishes(zone_state):
    """A number entity whose range excludes the live value cannot be edited at
    all: Home Assistant refuses the write before it reaches MQTT. `Tmp_Offset`
    sat at -1.6 under a floor of 5.0, so every correction was rejected."""
    out_of_range = []
    for zone_key, state in zone_state.items():
        for spec in setpoint_specs_for_keys(set(state)):
            value = as_float(state.get(spec.mqtt_key))
            if value is None:
                continue
            if not spec.min_value <= value <= spec.max_value:
                out_of_range.append(
                    f"{zone_key}.{spec.mqtt_key}={value} outside "
                    f"[{spec.min_value}, {spec.max_value}]"
                )

    assert out_of_range == [], f"unwritable number entities: {out_of_range}"


def test_the_offset_range_spans_both_signs():
    """A calibration offset is normally negative; a temperature range cannot hold it."""
    spec = SETPOINT_SPECS_BY_KEY["Tmp_Offset"]
    assert spec.min_value < 0 < spec.max_value
    assert spec.step == 0.1


def test_the_card_shows_which_zone_is_actually_being_heated(zone_cfg, zone_state):
    """`hvac_mode` is `heat` on all three zones, so only the activity tells the
    served zone from the satisfied ones."""
    expected = {"Zone Alpha": "heating", "Zone Beta": "idle", "Zone Gamma": "idle"}
    for name, activity in expected.items():
        state = zone_by_name(zone_cfg, zone_state, name)
        assert resolve_zone_hvac_activity(state, cooling_active=False) == activity, name

    states = list(zone_state.values())
    assert aggregate_zone_hvac_activity(states, cooling_active=False) == "heating"


def test_no_timer_is_published_in_the_wrong_unit(snapshot):
    """A delay in milliseconds labelled as minutes reads as months on the card:
    the absence delay showed `300000 min`, which is 208 days."""
    minute_specs = [
        spec
        for spec in TERMINAL_FIELD_SPECS
        if spec.unit is UnitOfTime.MINUTES and spec.value_fn is not None
    ]
    assert minute_specs, "stub comparison broke: no spec matched UnitOfTime.MINUTES"

    a_day = 24 * 60
    implausible = []
    for payload in (snapshot["hvac_devices"]["10"], snapshot["hvac_devices"]["20"]):
        for spec in minute_specs:
            value = spec.value_fn(payload)
            if value is not None and value > a_day:
                implausible.append(f"{spec.mqtt_key}={value} min")

    assert implausible == [], f"timers that cannot be minutes: {implausible}"


def test_only_the_zones_with_a_radio_get_a_reboot_button(zone_state):
    """Zone Alpha is read from the hub's own embedded sensor rather than a
    reSENS, so the hub reports `Th_ID: "0"` for it: there is no radio to reboot.
    The other two carry an IEEE and are addressable."""
    addressable = {zone_key: thermostat_ieee(state) for zone_key, state in zone_state.items()}
    assert sum(ieee is not None for ieee in addressable.values()) == 2, addressable
    for zone_key, ieee in addressable.items():
        raw = zone_state[zone_key].get("Th_ID")
        if ieee is None:
            assert raw in ("0", "", "Th_ID", None), (zone_key, raw)
            # `Th_Type` is the hub's own discriminant, and it agrees: 0 is the
            # embedded sensor, 1 a reSENS. Asserted so the claim in the
            # docstring stays tied to the capture rather than to a comment.
            assert zone_state[zone_key].get("Th_Type") == 0, zone_key
        else:
            assert ieee == raw
            assert zone_state[zone_key].get("Th_Type") == 1, zone_key
