"""Switch platform: per-zone thermostat override."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    SIGNAL_DISCOVERY_UPDATED,
    SIGNAL_HVAC_DEVICE_STATE_UPDATED,
    SIGNAL_ZONES_UPDATED,
)
from .domain.entity_discovery import zone_entity_cache_key
from .entity import EureviaZoneEntity, async_publish_hvac_command, zone_device_info
from .lib import as_bool
from .platforms import setup_dynamic_entities, zone_keys_from_store
from .store import get_store

_OVERRIDE_KEY = "Override"
_OVERRIDE_SUFFIX = "thermostat_override"


class EureviaRegateZoneOverrideSwitch(EureviaZoneEntity, SwitchEntity):
    """The zone's `Override` flag.

    Off, the hub copies the thermostat's reported mode into the zone and pushes
    it back, so a thermostat slow to apply a command gets reverted. On, the zone
    mode set from Home Assistant wins and the thermostat panel no longer drives
    the zone.
    """

    _attr_translation_key = "thermostat_override"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str, zone_key: str
    ) -> None:
        super().__init__(hass, entry, entry_id, zone_key)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{zone_key}_{_OVERRIDE_SUFFIX}"

    @property
    def device_info(self):
        return zone_device_info(self._entry, self._zone_key, self._zone_cfg)

    @property
    def is_on(self) -> bool | None:
        return as_bool(self._zone_state.get(_OVERRIDE_KEY))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._publish(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._publish(False)

    async def _publish(self, value: bool) -> None:
        hvac_id = self._store.zone_key_to_hvac_id.get(self._zone_key)
        await async_publish_hvac_command(
            self._store, str(hvac_id) if hvac_id else "", {_OVERRIDE_KEY: value}
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    store = get_store(entry)
    added = store.added("switch")

    @callback
    def build_entities() -> list[SwitchEntity]:
        entities: list[SwitchEntity] = []
        for zone_key in zone_keys_from_store(store):
            if _OVERRIDE_KEY not in (store.zone_state.get(zone_key) or {}):
                continue
            entity_key = zone_entity_cache_key(zone_key, _OVERRIDE_SUFFIX)
            if entity_key in added:
                continue
            added.add(entity_key)
            entities.append(EureviaRegateZoneOverrideSwitch(hass, entry, entry.entry_id, zone_key))
        return entities

    setup_dynamic_entities(
        hass,
        entry,
        async_add_entities,
        build_entities,
        (SIGNAL_ZONES_UPDATED, SIGNAL_DISCOVERY_UPDATED, SIGNAL_HVAC_DEVICE_STATE_UPDATED),
    )
