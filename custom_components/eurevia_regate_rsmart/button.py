"""Button platform: on-demand Zigbee network-map scan."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    Z2M_NETWORKMAP_REQUEST_PAYLOAD,
    Z2M_NETWORKMAP_REQUEST_TOPIC,
)
from .entity import EureviaRegateEntity, bloc_cvc_device_info
from .exceptions import MqttNotConnected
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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    store = get_store(entry)
    added = store.added("button")
    if "zigbee_mesh_scan" in added:
        return
    added.add("zigbee_mesh_scan")
    async_add_entities([EureviaRegateZigbeeScanButton(hass, entry, entry.entry_id)])
