"""Repair fix flows: an offline thermostat can be recalibrated from its issue."""

from __future__ import annotations

from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .domain.thermostat_commands import CALIBRATE_PAYLOAD
from .entity import async_publish_thermostat_command
from .exceptions import MqttNotConnected
from .store import get_store


class RecalibrateThermostatFlow(RepairsFlow):
    """Sends the calibration command, which can bring a dropped reSENS back online."""

    def __init__(self, data: dict[str, Any]) -> None:
        self._entry_id = str(data.get("entry_id") or "")
        self._zone_key = str(data.get("zone_key") or "")
        self._zone = str(data.get("zone") or self._zone_key)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="confirm", description_placeholders={"zone": self._zone}
            )
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        store = get_store(entry) if entry is not None else None
        if store is None:
            return self.async_abort(reason="mqtt_not_connected")
        try:
            await async_publish_thermostat_command(
                store, store.zone_state.get(self._zone_key) or {}, CALIBRATE_PAYLOAD
            )
        except MqttNotConnected as err:
            return self.async_abort(reason=err.translation_key or "mqtt_not_connected")
        return self.async_create_entry(data={})


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    return RecalibrateThermostatFlow(data or {})
