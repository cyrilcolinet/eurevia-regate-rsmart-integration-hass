"""Sensor platform with auto-discovered terminal and zone fields."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    SIGNAL_DISCOVERY_UPDATED,
    SIGNAL_EMBEDDED_UPDATED,
    SIGNAL_HUB_HEALTH_UPDATED,
    SIGNAL_HUB_LOG_UPDATED,
    SIGNAL_HVAC_DEVICE_STATE_UPDATED,
    SIGNAL_MQTT_CONNECTION_CHANGED,
    SIGNAL_OUTDOOR_UPDATED,
    SIGNAL_ZIGBEE_DEVICE_UPDATED,
    SIGNAL_ZIGBEE_MESH_UPDATED,
    SIGNAL_ZONES_UPDATED,
    hvac_unit_index,
)
from .domain import resolve_terminal_state
from .domain.airflow import zone_damper_open, zone_unit_masks
from .domain.embedded_sensors import embedded_sensor_specs
from .domain.entity_discovery import (
    terminal_sensor_specs_for_discovery,
    zone_entity_cache_key,
    zone_sensor_specs_for_zone,
)
from .domain.field_registry import FieldSensorSpec
from .domain.hub_health import hub_health_specs
from .domain.hub_log import parse_hub_log, summarize_hub_log
from .domain.outdoor import outdoor_specs
from .domain.thermostat_commands import thermostat_ieee
from .domain.thermostat_device import thermostat_device_specs
from .domain.zigbee_mesh import zone_mesh_links
from .entity import (
    EureviaRegateEntity,
    EureviaZoneEntity,
    bloc_cvc_device_info,
    regate_hub_device_info,
    regate_outdoor_device_info,
    regate_sensors_device_info,
    regate_zigbee_device_info,
    zone_device_info,
)
from .platforms import setup_dynamic_entities, zone_keys_from_store
from .store import get_store


class EureviaRegateConnectivitySensor(EureviaRegateEntity, SensorEntity):
    _attr_translation_key = "connectivity"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["connected", "disconnected"]

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str) -> None:
        super().__init__(hass, entry, entry_id)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_connectivity"

    @property
    def available(self) -> bool:
        # This sensor reports MQTT health, so it must outlive the connection it
        # tracks — otherwise it goes unavailable exactly when MQTT drops and the
        # "disconnected" state is never reachable.
        return True

    @property
    def device_info(self):
        return regate_hub_device_info(self._entry)

    @property
    def native_value(self) -> str:
        return "connected" if self._store.mqtt_connected else "disconnected"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last = self._store.last_mqtt_message_at
        return {
            "mqtt_connected": self._store.mqtt_connected,
            "last_mqtt_message_at": last.isoformat() if last else None,
        }


class EureviaRegateHubHealthSensor(EureviaRegateEntity, SensorEntity):
    """One vital of the hub itself, from `{prefix}/global/health`."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id)
        self._spec = spec
        self._health_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        self._attr_entity_registry_enabled_default = spec.enabled_by_default
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return regate_hub_device_info(self._entry)

    @property
    def native_value(self):
        state = self._store.hub_health
        if self._spec.value_fn:
            return self._spec.value_fn(state)
        return state.get(self._spec.mqtt_key)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._health_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_HUB_HEALTH_UPDATED}_{self._entry_id}",
            self.async_write_ha_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._health_unsub:
            self._health_unsub()
            self._health_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateEmbeddedSensor(EureviaRegateEntity, SensorEntity):
    """One reading of the hub's own sensor board, from `{prefix}/embedded/devices/0`."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id)
        self._spec = spec
        self._embedded_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        self._attr_entity_registry_enabled_default = spec.enabled_by_default
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return regate_sensors_device_info(self._entry)

    @property
    def native_value(self):
        state = self._store.embedded
        if self._spec.value_fn:
            return self._spec.value_fn(state)
        return state.get(self._spec.mqtt_key)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _updated() -> None:
            self.async_write_ha_state()

        self._embedded_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_EMBEDDED_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._embedded_unsub:
            self._embedded_unsub()
            self._embedded_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateOutdoorSensor(EureviaRegateEntity, SensorEntity):
    """One outdoor reading the hub republishes, from `{prefix}/global/devices/5`."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id)
        self._spec = spec
        self._outdoor_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        self._attr_entity_registry_enabled_default = spec.enabled_by_default
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return regate_outdoor_device_info(self._entry)

    @property
    def native_value(self):
        return self._spec.value_fn(self._store.outdoor)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _updated() -> None:
            self.async_write_ha_state()

        self._outdoor_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_OUTDOOR_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._outdoor_unsub:
            self._outdoor_unsub()
            self._outdoor_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateThermostatDeviceSensor(EureviaZoneEntity, SensorEntity):
    """One reading the zone's reSENS makes about itself.

    Addressed by the thermostat's IEEE, not by the zone: the zone payload says
    nothing about the radio. A zone with no radio gets none of these.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        zone_key: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id, zone_key)
        self._spec = spec
        self._device_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{zone_key}_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return zone_device_info(self._entry, self._zone_key, self._zone_cfg)

    @property
    def _device_state(self) -> dict:
        ieee = thermostat_ieee(self._zone_state)
        if ieee is None:
            return {}
        return self._store.zigbee_device_state.get(ieee) or {}

    @property
    def native_value(self):
        return self._spec.value_fn(self._device_state)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _updated(ieee: str) -> None:
            if ieee == thermostat_ieee(self._zone_state):
                self.async_write_ha_state()

        self._device_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_ZIGBEE_DEVICE_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._device_unsub:
            self._device_unsub()
            self._device_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateHubLogSensor(EureviaRegateEntity, SensorEntity):
    """When the hub last logged an error, with its tally in the attributes.

    The hub keeps ~50 syslog lines, so this is the record of the brief thermostat
    drops the periodic health check cannot catch. The state is the timestamp as
    logged — syslog carries no year, so it is a string, not a timestamp.
    """

    _attr_translation_key = "hub_last_error"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str) -> None:
        super().__init__(hass, entry, entry_id)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_hub_last_error"
        self._log_unsub = None

    @property
    def device_info(self):
        return regate_hub_device_info(self._entry)

    def _summary(self) -> dict[str, Any]:
        return summarize_hub_log(parse_hub_log(self._store.hub_log))

    @property
    def native_value(self) -> str | None:
        return self._summary()["last_error_at"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        summary = self._summary()
        summary.pop("last_error_at", None)
        return summary

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._log_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_HUB_LOG_UPDATED}_{self._entry_id}",
            self.async_write_ha_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._log_unsub:
            self._log_unsub()
            self._log_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateZigbeeMeshSensor(EureviaRegateEntity, SensorEntity):
    """Repeater count, with each thermostat's parent link in the attributes.

    Filled by a network-map scan — the Zigbee scan button, the hub's own
    zigbee2mqtt frontend, or `scripts/zigbee_mesh.py`. Unknown until one runs.
    """

    _attr_translation_key = "zigbee_repeaters"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str) -> None:
        super().__init__(hass, entry, entry_id)
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_zigbee_repeaters"
        self._mesh_unsub = None

    @property
    def device_info(self):
        return regate_zigbee_device_info(self._entry)

    @property
    def native_value(self) -> int | None:
        mesh = self._store.zigbee_mesh
        return mesh.router_count if mesh else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        store = self._store
        scanned_at = store.zigbee_mesh_at
        return {
            "scanned_at": scanned_at.isoformat() if scanned_at else None,
            "device_count": len(store.zigbee_mesh.nodes) if store.zigbee_mesh else None,
            # `parent_lqi` is how well the parent hears the thermostat: a sleepy
            # end device reports no readings of its own.
            "zones": zone_mesh_links(store.zigbee_mesh, store.zone_cfg),
            "unreachable": [
                node.ieee
                for node in (store.zigbee_mesh.nodes if store.zigbee_mesh else ())
                if node.unreachable
            ],
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._mesh_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_ZIGBEE_MESH_UPDATED}_{self._entry_id}",
            self.async_write_ha_state,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._mesh_unsub:
            self._mesh_unsub()
            self._mesh_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateTerminalSensor(EureviaRegateEntity, SensorEntity):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id)
        self._spec = spec
        self._hvac_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_terminal_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return bloc_cvc_device_info(self._entry)

    @property
    def native_value(self):
        state, _device_id = resolve_terminal_state(self._store.hvac_raw, self._store.discovery)
        if self._spec.value_fn:
            return self._spec.value_fn(state)
        return state.get(self._spec.mqtt_key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state, device_id = resolve_terminal_state(self._store.hvac_raw, self._store.discovery)
        out: dict[str, Any] = {}
        if device_id:
            out["read_from_device"] = device_id
        for key in ("Channels_Cmd", "Channels", "Assembly"):
            if key in state:
                out[key.lower()] = state.get(key)
        return out

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        discovery = self._store.discovery
        device_ids = list(discovery.terminal_read_ids) if discovery else []

        @callback
        def _updated(device_id: str) -> None:
            if device_id in device_ids:
                self.async_write_ha_state()

        self._hvac_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_HVAC_DEVICE_STATE_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._hvac_unsub:
            self._hvac_unsub()
            self._hvac_unsub = None
        await super().async_will_remove_from_hass()


class EureviaRegateZoneSensor(EureviaZoneEntity, SensorEntity):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        entry_id: str,
        zone_key: str,
        spec: FieldSensorSpec,
    ) -> None:
        super().__init__(hass, entry, entry_id, zone_key)
        self._spec = spec
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_zone_{zone_key}_{spec.suffix}"
        self._attr_translation_key = spec.translation_key
        self._attr_device_class = spec.device_class
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_state_class = spec.state_class
        if spec.entity_category is not None:
            self._attr_entity_category = spec.entity_category

    @property
    def device_info(self):
        return zone_device_info(self._entry, self._zone_key, self._zone_cfg)

    @property
    def native_value(self):
        if self._spec.value_fn:
            return self._spec.value_fn(self._zone_state)
        return self._zone_state.get(self._spec.mqtt_key)


class EureviaRegateZoneDamperSensor(EureviaZoneEntity, SensorEntity):
    """Whether the terminal is blowing into this zone: its outlet is commanded open."""

    _attr_translation_key = "zone_damper_open"

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, entry_id: str, zone_key: str
    ) -> None:
        super().__init__(hass, entry, entry_id, zone_key)
        self._hvac_unsub = None
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_zone_{zone_key}_damper_open"

    @property
    def device_info(self):
        return zone_device_info(self._entry, self._zone_key, self._zone_cfg)

    @property
    def native_value(self) -> bool | None:
        discovery = self._store.discovery
        ids = discovery.terminal_read_ids if discovery else ()
        terminals = [self._store.hvac_raw.get(i) or {} for i in ids]
        by_unit = {
            unit: self._store.hvac_raw.get(i) or {}
            for i in ids
            if (unit := hvac_unit_index(i)) is not None
        }
        return zone_damper_open(self._zone_state, terminals, by_unit)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _updated(device_id: str) -> None:
            discovery = self._store.discovery
            if discovery and device_id in discovery.terminal_read_ids:
                self.async_write_ha_state()

        self._hvac_unsub = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_HVAC_DEVICE_STATE_UPDATED}_{self._entry_id}",
            _updated,
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._hvac_unsub:
            self._hvac_unsub()
            self._hvac_unsub = None
        await super().async_will_remove_from_hass()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    store = get_store(entry)
    added_terminal = store.added("terminal_sensor")
    added_hub_health = store.added("hub_health_sensor")
    added_embedded = store.added("embedded_sensor")
    added_outdoor = store.added("outdoor_sensor")
    added_thermostat = store.added("thermostat_device_sensor")
    added_zone = store.added("zone_sensor")

    def build_connectivity() -> list[SensorEntity]:
        if "connectivity" in added_terminal:
            return []
        added_terminal.add("connectivity")
        return [
            EureviaRegateConnectivitySensor(hass, entry, entry.entry_id),
            EureviaRegateHubLogSensor(hass, entry, entry.entry_id),
            EureviaRegateZigbeeMeshSensor(hass, entry, entry.entry_id),
        ]

    def build_hub_health_entities() -> list[SensorEntity]:
        entities: list[SensorEntity] = []
        for spec in hub_health_specs(store.hub_health):
            if spec.suffix in added_hub_health:
                continue
            entities.append(EureviaRegateHubHealthSensor(hass, entry, entry.entry_id, spec))
            added_hub_health.add(spec.suffix)
        return entities

    def build_embedded_entities() -> list[SensorEntity]:
        entities: list[SensorEntity] = []
        for spec in embedded_sensor_specs(store.embedded):
            if spec.suffix in added_embedded:
                continue
            entities.append(EureviaRegateEmbeddedSensor(hass, entry, entry.entry_id, spec))
            added_embedded.add(spec.suffix)
        return entities

    def build_outdoor_entities() -> list[SensorEntity]:
        entities: list[SensorEntity] = []
        for spec in outdoor_specs(store.outdoor):
            if spec.suffix in added_outdoor:
                continue
            entities.append(EureviaRegateOutdoorSensor(hass, entry, entry.entry_id, spec))
            added_outdoor.add(spec.suffix)
        return entities

    def build_terminal_entities() -> list[SensorEntity]:
        discovery = store.discovery
        if not discovery or not discovery.has_terminal:
            return []
        specs = terminal_sensor_specs_for_discovery(discovery.terminal_keys)
        entities: list[SensorEntity] = []
        for spec in specs:
            if spec.suffix in added_terminal:
                continue
            entities.append(EureviaRegateTerminalSensor(hass, entry, entry.entry_id, spec))
            added_terminal.add(spec.suffix)
        return entities

    def build_zone_entities() -> list[SensorEntity]:
        discovery = store.discovery
        zone_field_keys = discovery.zone_keys if discovery else frozenset()
        entities: list[SensorEntity] = []
        for zone_key in zone_keys_from_store(store):
            zone_state = store.zone_state.get(zone_key) or {}
            for spec in zone_sensor_specs_for_zone(zone_key, zone_state, zone_field_keys):
                entity_key = zone_entity_cache_key(zone_key, spec.suffix)
                if entity_key in added_zone:
                    continue
                entities.append(
                    EureviaRegateZoneSensor(hass, entry, entry.entry_id, zone_key, spec)
                )
                added_zone.add(entity_key)
            damper_key = zone_entity_cache_key(zone_key, "damper_open")
            if (
                discovery
                and discovery.has_terminal
                and ("Channels" in zone_state or zone_unit_masks(zone_state))
                and damper_key not in added_zone
            ):
                entities.append(
                    EureviaRegateZoneDamperSensor(hass, entry, entry.entry_id, zone_key)
                )
                added_zone.add(damper_key)
        return entities

    def build_thermostat_device_entities() -> list[SensorEntity]:
        entities: list[SensorEntity] = []
        for zone_key in zone_keys_from_store(store):
            ieee = thermostat_ieee(store.zone_state.get(zone_key) or {})
            if ieee is None:
                continue
            payload = store.zigbee_device_state.get(ieee)
            for spec in thermostat_device_specs(payload):
                entity_key = zone_entity_cache_key(zone_key, spec.suffix)
                if entity_key in added_thermostat:
                    continue
                entities.append(
                    EureviaRegateThermostatDeviceSensor(hass, entry, entry.entry_id, zone_key, spec)
                )
                added_thermostat.add(entity_key)
        return entities

    def build_entities() -> list[SensorEntity]:
        return (
            build_connectivity()
            + build_hub_health_entities()
            + build_embedded_entities()
            + build_outdoor_entities()
            + build_terminal_entities()
            + build_zone_entities()
            + build_thermostat_device_entities()
        )

    setup_dynamic_entities(
        hass,
        entry,
        async_add_entities,
        build_entities,
        (
            SIGNAL_ZONES_UPDATED,
            SIGNAL_DISCOVERY_UPDATED,
            SIGNAL_MQTT_CONNECTION_CHANGED,
            SIGNAL_HUB_HEALTH_UPDATED,
            SIGNAL_EMBEDDED_UPDATED,
            SIGNAL_OUTDOOR_UPDATED,
            SIGNAL_ZIGBEE_DEVICE_UPDATED,
        ),
    )
