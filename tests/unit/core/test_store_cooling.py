"""Heat/cool axis read from device 0, using values captured in issue #28."""

from __future__ import annotations

import pytest
from eurevia_regate_rsmart.domain.capabilities import discover_hvac_devices
from eurevia_regate_rsmart.store import RegateStore


def store_with_system(system: dict) -> RegateStore:
    hvac_raw = {"0": {"Heating_Mode": 1, "Comm": True, **system}}
    return RegateStore(prefix="local", hvac_raw=hvac_raw, discovery=discover_hvac_devices(hvac_raw))


@pytest.mark.parametrize(
    ("tablet", "system", "cooling"),
    [
        ("heat", {"Mode": 2, "Mode_FB": 2, "PAC": 1}, False),
        ("cool", {"Mode": 3, "Mode_FB": 3, "PAC": 1}, True),
        ("auto resolved to heat", {"Mode": 1, "Mode_FB": 2, "PAC": 1}, False),
        ("off", {"Mode": 0, "Mode_FB": 2, "PAC": 1}, False),
        ("cool, feedback still lagging", {"Mode": 3, "Mode_FB": 2, "PAC": 1}, False),
        ("heat, feedback still lagging", {"Mode": 2, "Mode_FB": 3, "PAC": 1}, True),
        ("no Mode_FB, auto: axis unknown, defaults to heat", {"Mode": 1, "PAC": 0}, False),
        ("no Mode_FB, cool", {"Mode": 3, "PAC": 0}, True),
    ],
)
def test_cooling_active_follows_effective_mode(tablet, system, cooling):
    assert store_with_system(system).cooling_active is cooling, tablet


def test_cooling_active_false_without_system_device():
    assert RegateStore(prefix="local").cooling_active is False
