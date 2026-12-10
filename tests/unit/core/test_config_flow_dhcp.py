"""DHCP discovery follows the reGATE when its IP changes."""

from __future__ import annotations

import importlib
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


class _Abort(Exception):
    pass


class _FakeFlowBase:
    def __init_subclass__(cls, **kwargs):
        pass

    def __init__(self, entries):
        self._entries = entries
        self.unique_id = None
        self.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=self._update))

    def _update(self, entry, unique_id):
        entry.unique_id = unique_id

    def _async_current_entries(self, include_ignore=None):
        return self._entries

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self, updates=None):
        for entry in self._entries:
            if entry.unique_id == self.unique_id:
                entry.data.update(updates or {})
                raise _Abort("already_configured")

    def async_abort(self, reason):
        return {"type": "abort", "reason": reason}

    def async_show_form(self, step_id, data_schema, errors=None):
        return {"type": "form", "step_id": step_id}


@pytest.fixture
def flow_cls(monkeypatch):
    monkeypatch.setitem(sys.modules, "voluptuous", MagicMock())
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.service_info", MagicMock())
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.service_info.dhcp", MagicMock())
    config_entries = sys.modules["homeassistant.config_entries"]
    monkeypatch.setattr(config_entries, "ConfigFlow", _FakeFlowBase, raising=False)
    monkeypatch.setattr(
        sys.modules["homeassistant"], "config_entries", config_entries, raising=False
    )
    dr = sys.modules["homeassistant.helpers.device_registry"]
    monkeypatch.setattr(dr, "format_mac", lambda mac: mac.lower(), raising=False)
    sys.modules.pop("eurevia_regate_rsmart.config_flow", None)
    module = importlib.import_module("eurevia_regate_rsmart.config_flow")
    yield module.EureviaRegateConfigFlow
    sys.modules.pop("eurevia_regate_rsmart.config_flow", None)


def _discovery(ip):
    return SimpleNamespace(ip=ip, macaddress="AA:BB:CC:DD:EE:FF")


async def test_known_mac_updates_host(flow_cls):
    entry = SimpleNamespace(unique_id="aa:bb:cc:dd:ee:ff", data={"host": "10.0.0.5"})
    with pytest.raises(_Abort):
        await flow_cls([entry]).async_step_dhcp(_discovery("10.0.0.9"))
    assert entry.data["host"] == "10.0.0.9"


async def test_manual_entry_on_same_ip_adopts_mac(flow_cls):
    entry = SimpleNamespace(
        unique_id="eurevia_regate_rsmart_10.0.0.5_1883_local", data={"host": "10.0.0.5"}
    )
    with pytest.raises(_Abort):
        await flow_cls([entry]).async_step_dhcp(_discovery("10.0.0.5"))
    assert entry.unique_id == "aa:bb:cc:dd:ee:ff"


async def test_manual_entry_elsewhere_is_left_alone(flow_cls):
    entry = SimpleNamespace(
        unique_id="eurevia_regate_rsmart_10.0.0.5_1883_local", data={"host": "10.0.0.5"}
    )
    result = await flow_cls([entry]).async_step_dhcp(_discovery("10.0.0.9"))
    assert result["reason"] == "single_instance_allowed"
    assert entry.data["host"] == "10.0.0.5"


async def test_new_hub_prefills_form(flow_cls):
    result = await flow_cls([]).async_step_dhcp(_discovery("10.0.0.9"))
    assert result == {"type": "form", "step_id": "user"}
