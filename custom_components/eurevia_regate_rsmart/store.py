"""Typed runtime store for a config entry."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry

from .domain.capabilities import HvacDiscovery, discover_hvac_devices
from .domain.thermostat_health import TempTrendSample
from .mqtt import SimpleMqttClient


@dataclass
class RegateStore:
    """MQTT state, zone mappings, and dynamic-entity bookkeeping for one entry."""

    prefix: str
    client: SimpleMqttClient | None = None
    zones_raw: list[dict[str, Any]] = field(default_factory=list)
    zigbee_raw: list[dict[str, Any]] | None = None
    hvac_raw: dict[str, dict[str, Any]] = field(default_factory=dict)
    hvac_id_to_th_id: dict[str, str] = field(default_factory=dict)
    zone_cfg: dict[str, dict[str, Any]] = field(default_factory=dict)
    th_id_to_zone_key: dict[str, str] = field(default_factory=dict)
    zone_state: dict[str, dict[str, Any]] = field(default_factory=dict)
    zone_key_to_hvac_id: dict[str, str] = field(default_factory=dict)
    discovery: HvacDiscovery = field(default_factory=lambda: discover_hvac_devices({}))
    telemetry: Any = None
    mqtt_connected: bool = False
    mqtt_disconnect_notified: bool = False
    last_mqtt_message_at: datetime | None = None
    mqtt_disconnect_repair_unsub: Any = None
    mqtt_stale_check_unsub: Any = None
    # shortcut: demand windows live in memory only, so a HA restart resets the
    # stall timers; persist them if users ask for stalls to survive a reboot.
    temp_trend: dict[str, TempTrendSample] = field(default_factory=dict)
    added_entities: dict[str, set[str]] = field(default_factory=dict)
    purifier_entity_added: bool = False
    climate_global_added: bool = False

    def added(self, platform_key: str) -> set[str]:
        return self.added_entities.setdefault(platform_key, set())


def cancel_scheduled_checks(store: RegateStore) -> None:
    if store.mqtt_disconnect_repair_unsub:
        store.mqtt_disconnect_repair_unsub()
        store.mqtt_disconnect_repair_unsub = None
    if store.mqtt_stale_check_unsub:
        store.mqtt_stale_check_unsub()
        store.mqtt_stale_check_unsub = None


def get_store(entry: ConfigEntry) -> RegateStore | None:
    return getattr(entry, "runtime_data", None)
