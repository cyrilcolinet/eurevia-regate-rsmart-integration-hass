"""An offline thermostat's repair issue recalibrates it."""

from __future__ import annotations

import importlib
import json
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from eurevia_regate_rsmart.domain.thermostat_health import (
    CHECK_COMM_LOST,
    CHECK_LINK_WEAK,
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    HealthFinding,
)

IEEE = "0x00124b0012345678"


class _FakeRepairsFlow:
    def async_show_form(self, step_id, description_placeholders=None):
        return {"type": "form", "step_id": step_id, "placeholders": description_placeholders}

    def async_abort(self, reason):
        return {"type": "abort", "reason": reason}

    def async_create_entry(self, data):
        return {"type": "create_entry"}


@pytest.fixture
def repairs(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "homeassistant.components.repairs",
        SimpleNamespace(RepairsFlow=_FakeRepairsFlow),
    )
    monkeypatch.setitem(sys.modules, "homeassistant.data_entry_flow", MagicMock())
    sys.modules.pop("eurevia_regate_rsmart.repairs", None)
    yield importlib.import_module("eurevia_regate_rsmart.repairs")
    sys.modules.pop("eurevia_regate_rsmart.repairs", None)


def _flow(repairs, store):
    flow = repairs.RecalibrateThermostatFlow(
        {"entry_id": "e1", "zone_key": "chambre", "zone": "Chambre"}
    )
    entry = SimpleNamespace(runtime_data=store)
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_get_entry=lambda entry_id: entry)
    )
    return flow


def _store(connected=True, th_id=IEEE, named_layout=False):
    return SimpleNamespace(
        client=SimpleNamespace(publish=AsyncMock()),
        named_layout=named_layout,
        mqtt_connected=connected,
        prefix="local",
        zone_state={"chambre": {"Th_ID": th_id}},
    )


async def test_confirm_sends_calibration(repairs):
    store = _store()
    flow = _flow(repairs, store)

    form = await flow.async_step_init()
    assert form["step_id"] == "confirm"
    assert form["placeholders"] == {"zone": "Chambre"}

    assert (await flow.async_step_confirm({}))["type"] == "create_entry"
    topic, payload = store.client.publish.await_args.args
    assert topic == f"local/zigbee/devices/{IEEE}/set"
    assert json.loads(payload) == {"eurevia_calib_but": True}


async def test_hub_4_1_is_addressed_through_zigbee2mqtt(repairs):
    store = _store(named_layout=True)
    assert (await _flow(repairs, store).async_step_confirm({}))["type"] == "create_entry"
    assert store.client.publish.await_args.args[0] == f"zigbee2mqtt/{IEEE}/set"


async def test_aborts_when_mqtt_is_down(repairs):
    store = _store(connected=False)
    result = await _flow(repairs, store).async_step_confirm({})

    assert result == {"type": "abort", "reason": "mqtt_not_connected"}
    store.client.publish.assert_not_awaited()


async def test_aborts_without_zigbee_address(repairs):
    result = await _flow(repairs, _store(th_id="Th_ID")).async_step_confirm({})

    assert result == {"type": "abort", "reason": "mqtt_no_device"}


def test_only_comm_lost_is_fixable(monkeypatch):
    from eurevia_regate_rsmart import repair

    created = []
    monkeypatch.setattr(
        repair.ir, "async_create_issue", lambda *a, **kw: created.append(kw), raising=False
    )
    monkeypatch.setattr(repair, "_async_prune_issues", lambda *a: None)
    entry = SimpleNamespace(entry_id="e1")

    repair.async_sync_health_issues(
        MagicMock(),
        entry,
        [
            HealthFinding("chambre", CHECK_COMM_LOST, SEVERITY_ERROR, {"zone": "Chambre"}),
            HealthFinding("chambre", CHECK_LINK_WEAK, SEVERITY_WARNING, {"zone": "Chambre"}),
        ],
    )

    lost, weak = created
    assert lost["is_fixable"] is True
    assert lost["data"] == {"entry_id": "e1", "zone_key": "chambre", "zone": "Chambre"}
    assert weak["is_fixable"] is False
    assert weak["data"] is None
