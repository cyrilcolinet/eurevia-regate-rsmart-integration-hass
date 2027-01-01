"""Per-zone switches: which ones a zone gets, what they read and what they publish."""

from __future__ import annotations

import importlib
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from eurevia_regate_rsmart.store import RegateStore


@pytest.fixture
def switch_module(monkeypatch):
    """`switch.py` on real base classes: the shared stubs turn entity classes into mocks."""
    monkeypatch.setattr(
        sys.modules["homeassistant.helpers.entity"], "Entity", type("Entity", (), {})
    )
    monkeypatch.setitem(
        sys.modules,
        "homeassistant.components.switch",
        SimpleNamespace(SwitchEntity=type("SwitchEntity", (), {})),
    )
    names = [f"eurevia_regate_rsmart.{name}" for name in ("entity", "switch")]
    saved = {name: sys.modules.pop(name, None) for name in names}
    yield importlib.import_module("eurevia_regate_rsmart.switch")
    for name, module in saved.items():
        sys.modules.pop(name, None)
        if module is not None:
            sys.modules[name] = module


async def _switches(switch_module, monkeypatch, zone_state):
    store = RegateStore(prefix="local", mqtt_connected=True)
    store.client = MagicMock(publish=AsyncMock())
    store.zone_cfg = {"zone_1": {}}
    store.zone_state = {"zone_1": zone_state}
    store.zone_key_to_hvac_id = {"zone_1": "zones/01"}
    built = []
    monkeypatch.setattr(switch_module, "get_store", lambda entry: store)
    monkeypatch.setattr(sys.modules["eurevia_regate_rsmart.entity"], "get_store", lambda e: store)
    monkeypatch.setattr(
        switch_module,
        "setup_dynamic_entities",
        lambda hass, entry, add, build, signals: built.extend([build(), build()]),
    )
    await switch_module.async_setup_entry(MagicMock(), MagicMock(entry_id="entry"), MagicMock())
    first, second = built
    assert second == [], "a refresh must not add the same switch twice"
    return store, {entity.mqtt_key: entity for entity in first}


@pytest.mark.asyncio
async def test_a_zone_gets_a_switch_per_flag_it_publishes(switch_module, monkeypatch):
    _, both = await _switches(switch_module, monkeypatch, {"Override": False, "Boost": True})
    assert both["Override"]._attr_unique_id.endswith("_entry_zone_1_thermostat_override")
    assert both["Boost"]._attr_unique_id.endswith("_entry_zone_1_boost")
    assert both["Override"].is_on is False
    assert both["Boost"].is_on is True

    _, without_boost = await _switches(switch_module, monkeypatch, {"Override": False})
    assert set(without_boost) == {"Override"}


@pytest.mark.asyncio
async def test_boost_is_published_to_its_own_zone(switch_module, monkeypatch):
    store, switches = await _switches(switch_module, monkeypatch, {"Boost": False})

    await switches["Boost"].async_turn_on()
    await switches["Boost"].async_turn_off()

    sent = [call.args[:2] for call in store.client.publish.await_args_list]
    assert sent == [
        ("local/hvac/devices/zones/01/set", b'{"Boost": true}'),
        ("local/hvac/devices/zones/01/set", b'{"Boost": false}'),
    ]
