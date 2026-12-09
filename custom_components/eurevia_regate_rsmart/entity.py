"""Shared entity behaviour for Eurevia reGATE platforms."""

from __future__ import annotations

import inspect
import json
from functools import cache
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import (
    DOMAIN,
    SIGNAL_MQTT_CONNECTION_CHANGED,
    SIGNAL_ZONE_STATE_UPDATED,
    topic_hvac_set,
    topic_zigbee_device_set,
)
from .domain.thermostat_commands import thermostat_ieee
from .domain.thermostat_device import thermostat_firmware
from .exceptions import MqttNotConnected
from .store import RegateStore, get_store


class EureviaRegateEntity(Entity):
    """Base class with store access, MQTT availability, and device helpers."""

    _attr_has_entity_name = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str) -> None:
        self.hass = hass
        self._entry = entry
        self._entry_id = entry_id
        self._mqtt_unsub = None

    @property
    def _store(self) -> RegateStore:
        return get_store(self._entry)

    @property
    def entry(self) -> ConfigEntry:
        return self._entry

    @property
    def available(self) -> bool:
        return super().available and self._store.mqtt_connected

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _mqtt_connection_changed() -> None:
            self.async_write_ha_state()

        self._mqtt_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_MQTT_CONNECTION_CHANGED}_{self._entry_id}",
            _mqtt_connection_changed,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._mqtt_unsub:
            self._mqtt_unsub()
            self._mqtt_unsub = None
        await super().async_will_remove_from_hass()


class EureviaZoneEntity(EureviaRegateEntity):
    """Zone-scoped entity with cfg/state accessors and zone update subscription."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str, zone_key: str
    ) -> None:
        super().__init__(hass, entry, entry_id)
        self._zone_key = zone_key
        self._zone_unsub = None

    @property
    def zone_key(self) -> str:
        return self._zone_key

    @property
    def _zone_cfg(self) -> dict[str, Any]:
        return self._store.zone_cfg.get(self._zone_key, {}) or {}

    @property
    def _zone_state(self) -> dict[str, Any]:
        return self._store.zone_state.get(self._zone_key, {}) or {}

    @property
    def available(self) -> bool:
        # Three-part gating: HA-available AND MQTT connected (from the base
        # class) AND the zone still exists in the configured set. A zone dropped
        # from the options selection goes unavailable instead of freezing.
        return super().available and self._zone_key in self._store.zone_cfg

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _updated(zone_key: str) -> None:
            if zone_key == self._zone_key:
                self.async_write_ha_state()

        self._zone_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_ZONE_STATE_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._zone_unsub:
            self._zone_unsub()
            self._zone_unsub = None
        await super().async_will_remove_from_hass()


async def async_publish_hvac_command(
    store: RegateStore,
    device_id: str,
    payload: dict[str, Any],
) -> None:
    if not device_id:
        raise MqttNotConnected("mqtt_no_device")
    client = store.client
    if client is None or not store.mqtt_connected:
        raise MqttNotConnected()
    if store.writes_blocked:
        raise MqttNotConnected("hub_firmware_read_only")
    topic = topic_hvac_set(store.prefix, device_id)
    try:
        await client.publish(topic, json.dumps(payload).encode("utf-8"))
    except RuntimeError as err:
        raise MqttNotConnected() from err


async def async_publish_hvac_commands(
    store: RegateStore,
    device_ids: list[str],
    payload: dict[str, Any],
) -> None:
    if not device_ids:
        raise MqttNotConnected("mqtt_no_device")
    encoded = json.dumps(payload).encode("utf-8")
    client = store.client
    if client is None or not store.mqtt_connected:
        raise MqttNotConnected()
    if store.writes_blocked:
        raise MqttNotConnected("hub_firmware_read_only")
    for device_id in device_ids:
        topic = topic_hvac_set(store.prefix, device_id)
        try:
            await client.publish(topic, encoded)
        except RuntimeError as err:
            raise MqttNotConnected() from err


async def async_publish_thermostat_command(
    store: RegateStore,
    zone_state: dict[str, Any],
    payload: dict[str, Any],
) -> None:
    """Write one command to the zone's reSENS over the hub's Zigbee passthrough."""
    ieee = thermostat_ieee(zone_state)
    if ieee is None:
        raise MqttNotConnected("mqtt_no_device")
    client = store.client
    if client is None or not store.mqtt_connected:
        raise MqttNotConnected()
    if store.writes_blocked:
        raise MqttNotConnected("hub_firmware_read_only")
    try:
        await client.publish(
            topic_zigbee_device_set(store.prefix, ieee),
            json.dumps(payload).encode("utf-8"),
        )
    except RuntimeError as err:
        raise MqttNotConnected() from err


def hub_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """The hub device every other device of this entry hangs off."""
    return (DOMAIN, f"hub_{entry.entry_id}")


@cache
def _registry_takes_via_device_id() -> bool:
    """Whether this Home Assistant links devices by registry id.

    `via_device_id` arrived in 2026.8 and `via_device` stops working in 2027.8.
    The minimum supported version predates the former, so this is checked
    rather than assumed.
    """
    return "via_device_id" in inspect.signature(dr.DeviceRegistry.async_get_or_create).parameters


def hub_via_device(entry: ConfigEntry) -> dict[str, Any]:
    """The `DeviceInfo` keyword that hangs a device off the hub.

    `via_device_id` once setup has registered the hub and recorded its id, the
    deprecated `via_device` identifier tuple on a Home Assistant too old to
    take an id.
    """
    store = get_store(entry)
    hub_device_id = store.hub_device_id if store else None
    if hub_device_id and _registry_takes_via_device_id():
        return {"via_device_id": hub_device_id}
    return {"via_device": hub_identifier(entry)}


def regate_hub_device_fields(entry: ConfigEntry) -> dict[str, Any]:
    """The reGATE box's device registry fields, as a plain mapping.

    Kept separate from `regate_hub_device_info` so setup can hand them to
    `async_get_or_create` as keywords: unpacking a `DeviceInfo` with `**` reads
    it as a mapping, which Home Assistant deprecates now that device infos are
    dataclasses.
    """
    fields: dict[str, Any] = {
        "identifiers": {hub_identifier(entry)},
        "name": "reGATE Hub",
        "manufacturer": "Eurevia",
        "model": "reGATE rSMART",
    }
    store = get_store(entry)
    if store:
        if store.hub_sw_version:
            fields["sw_version"] = store.hub_sw_version
        if store.hub_serial:
            fields["serial_number"] = store.hub_serial
        if store.hub_model_id:
            fields["model_id"] = store.hub_model_id
    return fields


def regate_hub_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the reGATE box itself.

    The root of the tree. Firmware, serial and model come from the retained
    `{prefix}/info` payload and describe this box — they used to be shown on
    the hydraulic terminal, which is a different thing that happens to be
    wired to it.

    Every field goes through the constructor: setting one by key afterwards is
    deprecated (removed in Home Assistant 2027.12), and keyword arguments work
    on both the dataclass and the older TypedDict.
    """
    return DeviceInfo(**regate_hub_device_fields(entry))


def regate_zigbee_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the hub's Zigbee coordinator."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"zigbee_{entry.entry_id}")},
        name="reGATE Zigbee",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )


def regate_outdoor_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the outdoor conditions the hub republishes."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"outdoor_{entry.entry_id}")},
        name="reGATE Weather",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )


def regate_sensors_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the hub's own sensor board.

    Its own device rather than rows on the zone it feeds: a zone reading this
    board is configuration the hub can change, and `dist` and `light` belong to
    no zone at all.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, f"sensors_{entry.entry_id}")},
        name="reGATE Sensors",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )


def bloc_cvc_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the hydraulic terminal + global climate."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"bloc_cvc_{entry.entry_id}")},
        name="Bloc CVC",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )


def zone_device_info(entry: ConfigEntry, zone_key: str, zone_cfg: dict) -> DeviceInfo:
    """Device registry entry for a climatic zone."""
    # Optional fields are passed to the constructor, not set by key afterwards.
    optional: dict[str, Any] = {}
    firmware = zone_thermostat_firmware(entry, zone_key)
    if firmware:
        optional["sw_version"] = firmware
    return DeviceInfo(
        identifiers={(DOMAIN, f"zone_{zone_key}")},
        name=zone_cfg.get("name") or zone_key,
        manufacturer="Eurevia",
        model="reSENS / reGATE Zone",
        suggested_area=zone_cfg.get("area_id"),
        **hub_via_device(entry),
        **optional,
    )


def zone_thermostat_firmware(entry: ConfigEntry, zone_key: str) -> str | None:
    """The reSENS firmware serving this zone, from its own Zigbee topic.

    Only this topic has it: `{prefix}/info` carries the hub's version and the
    zone payload's `Version` is null. A zone read from the hub's embedded
    sensor has no radio and so no version.
    """
    store = get_store(entry)
    if not store:
        return None
    ieee = thermostat_ieee(store.zone_state.get(zone_key) or {})
    if ieee is None:
        return None
    return thermostat_firmware(store.zigbee_device_state.get(ieee))


def regate_system_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the reGATE system HVAC controller."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"system_{entry.entry_id}")},
        name="reGATE System",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )


def regate_scheduler_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device registry entry for the reGATE day/night scheduler."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"scheduler_{entry.entry_id}")},
        name="reGATE Scheduler",
        manufacturer="Eurevia",
        model="reGATE rSMART",
        **hub_via_device(entry),
    )
