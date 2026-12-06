"""Button platform: Zigbee network-map scan, and a reboot per thermostat."""

from __future__ import annotations

import json

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    SIGNAL_DISCOVERY_UPDATED,
    SIGNAL_HVAC_DEVICE_STATE_UPDATED,
    SIGNAL_ZONES_UPDATED,
    Z2M_NETWORKMAP_REQUEST_PAYLOAD,
    Z2M_NETWORKMAP_REQUEST_TOPIC,
    topic_zigbee_device_set,
)
from .domain.entity_discovery import zone_entity_cache_key
from .domain.thermostat_commands import REBOOT_PAYLOAD, thermostat_ieee
from .entity import (
    EureviaRegateEntity,
    EureviaZoneEntity,
    bloc_cvc_device_info,
    zone_device_info,
)
from .exceptions import MqttNotConnected
from .platforms import setup_dynamic_entities, zone_keys_from_store
from .store import get_store


class EureviaRegateZigbeeScanButton(EureviaRegateEntity, ButtonEntity):
    """Asks the hub's zigbee2mqtt for a fresh network map.

    On demand only: the scan polls every router's neighbour and routing tables
    and takes up to a minute, so it must never run on a timer.
    """

    _attr_translation_key = "zigbee_mesh_scan"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str) -> None:
        super().__init__(hass, entry, entry_id)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_zigbee_mesh_scan"

    @property
    def device_info(self):
        return bloc_cvc_device_info(self._entry)

    async def async_press(self) -> None:
        store = self._store
        client = store.client
        if client is None or not store.mqtt_connected:
            raise MqttNotConnected()
        try:
            await client.publish(
                Z2M_NETWORKMAP_REQUEST_TOPIC,
                Z2M_NETWORKMAP_REQUEST_PAYLOAD.encode("utf-8"),
            )
        except RuntimeError as err:
            raise MqttNotConnected() from err


class EureviaRegateThermostatRebootButton(EureviaZoneEntity, ButtonEntity):
    """Reboots the zone's reSENS thermostat, keeping its configuration.

    Only offered for a zone whose thermostat has an IEEE: one that was never
    interviewed cannot be addressed, and a button that silently does nothing is
    worse than no button.
    """

    _attr_translation_key = "thermostat_reboot"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str, zone_key: str
    ) -> None:
        super().__init__(hass, entry, entry_id, zone_key)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{zone_key}_thermostat_reboot"

    @property
    def device_info(self):
        return zone_device_info(self._zone_key, self._zone_cfg)

    async def async_press(self) -> None:
        ieee = thermostat_ieee(self._zone_state)
        if ieee is None:
            raise MqttNotConnected("mqtt_no_device")
        store = self._store
        client = store.client
        if client is None or not store.mqtt_connected:
            raise MqttNotConnected()
        try:
            await client.publish(
                topic_zigbee_device_set(store.prefix, ieee),
                json.dumps(REBOOT_PAYLOAD).encode("utf-8"),
            )
        except RuntimeError as err:
            raise MqttNotConnected() from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    store = get_store(entry)
    added = store.added("button")

    @callback
    def build_entities() -> list[ButtonEntity]:
        entities: list[ButtonEntity] = []
        if "zigbee_mesh_scan" not in added:
            added.add("zigbee_mesh_scan")
            entities.append(EureviaRegateZigbeeScanButton(hass, entry, entry.entry_id))
        for zone_key in zone_keys_from_store(store):
            if thermostat_ieee(store.zone_state.get(zone_key) or {}) is None:
                continue
            entity_key = zone_entity_cache_key(zone_key, "thermostat_reboot")
            if entity_key in added:
                continue
            added.add(entity_key)
            entities.append(
                EureviaRegateThermostatRebootButton(hass, entry, entry.entry_id, zone_key)
            )
        return entities

    setup_dynamic_entities(
        hass,
        entry,
        async_add_entities,
        build_entities,
        (SIGNAL_ZONES_UPDATED, SIGNAL_DISCOVERY_UPDATED, SIGNAL_HVAC_DEVICE_STATE_UPDATED),
    )
