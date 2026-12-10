"""Heat/cool axis read from device 0, using values captured in issue #28."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from eurevia_regate_rsmart.domain.capabilities import discover_hvac_devices
from eurevia_regate_rsmart.domain.setpoints import MODE_ECO, MODE_REDUCED, read_active_setpoint
from eurevia_regate_rsmart.store import RegateStore

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

# The 9 diagnostics from issue #28 (reversible heat pump, PAC stuck at 1), in capture order.
REVERSIBLE_HUB_CAPTURES = [
    ("heat", {"Mode": 2, "Mode_FB": 2}, False),
    ("auto, resolved to heat", {"Mode": 1, "Mode_FB": 2}, False),
    ("off", {"Mode": 0, "Mode_FB": 2}, False),
    ("heat, feedback still off", {"Mode": 2, "Mode_FB": 0}, False),
    ("heat +1 min", {"Mode": 2, "Mode_FB": 2}, False),
    ("cool, feedback still heat", {"Mode": 3, "Mode_FB": 2}, False),
    ("cool +1 min", {"Mode": 3, "Mode_FB": 3}, True),
    ("heat, feedback still cool", {"Mode": 2, "Mode_FB": 3}, True),
    ("heat +1 min", {"Mode": 2, "Mode_FB": 2}, False),
]


def store_from(hvac_raw: dict) -> RegateStore:
    return RegateStore(prefix="local", hvac_raw=hvac_raw, discovery=discover_hvac_devices(hvac_raw))


def store_with_system(system: dict) -> RegateStore:
    return store_from({"0": {"Heating_Mode": 1, "PAC": 1, "Comm": True, **system}})


@pytest.mark.parametrize(("tablet", "system", "cooling"), REVERSIBLE_HUB_CAPTURES)
def test_reversible_hub_follows_effective_mode_not_pac(tablet, system, cooling):
    assert store_with_system(system).cooling_active is cooling, tablet


def test_reversible_hub_in_heat_uses_heating_presets():
    zone = {"Stp_Eco_H": 18, "Stp_Eco_C": 27, "Stp_Reduc_H": 15, "Stp_Reduc_C": 30}
    heating = store_with_system({"Mode": 2, "Mode_FB": 2}).cooling_active
    assert read_active_setpoint({**zone, "Mode": MODE_ECO}, cooling_active=heating) == 18
    assert read_active_setpoint({**zone, "Mode": MODE_REDUCED}, cooling_active=heating) == 15


@pytest.mark.parametrize(
    ("case", "system", "cooling"),
    [
        # Original #28 report: tablet set to cool, only these three keys quoted.
        ("auto, no feedback: axis unknown, defaults to heat", {"Mode": 1, "PAC": 0}, False),
        ("cool, no feedback", {"Mode": 3, "PAC": 0}, True),
        ("heat, no feedback", {"Mode": 2, "PAC": 0}, False),
        ("null feedback falls back to mode", {"Mode": 3, "Mode_FB": None}, True),
    ],
)
def test_hub_without_mode_fb_falls_back_to_mode(case, system, cooling):
    assert store_with_system(system).cooling_active is cooling, case


@pytest.mark.parametrize("fixture", ["calling_zone_snapshot.json", "regate_snapshot.json"])
def test_heating_only_snapshots_stay_heating(fixture):
    hvac_raw = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))["hvac_devices"]
    store = RegateStore(
        prefix="local", hvac_raw=hvac_raw, discovery=discover_hvac_devices(hvac_raw)
    )
    assert store.discovery.system_id == "0"
    assert store.cooling_active is False


def test_cooling_active_false_without_system_device():
    assert RegateStore(prefix="local").cooling_active is False
