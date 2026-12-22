"""Typed runtime store for a config entry."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry

from .const import hvac_unit_index
from .domain.airflow import zone_damper_open
from .domain.capabilities import HvacDiscovery, discover_hvac_devices
from .domain.system_registry import SYSTEM_MODE_COOL
from .domain.thermostat_health import TempTrendSample
from .domain.zigbee_mesh import MeshSnapshot
from .lib.conversion import as_int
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
    pac_handler: bool = False
    cooling_option: bool = False
    telemetry: Any = None
    hub_sw_version: str | None = None
    hub_serial: str | None = None
    hub_model_id: str | None = None
    # Registry id of the hub device, set once setup has registered it, so the
    # other devices can link to it with `via_device_id`.
    hub_device_id: str | None = None
    hub_log: str = ""
    hub_health: dict[str, Any] = field(default_factory=dict)
    hub_health_pushed_at: datetime | None = None
    embedded: dict[str, Any] = field(default_factory=dict)
    embedded_pushed_at: datetime | None = None
    # Holds `city` and `country` alongside the readings, so it is kept out
    # of the diagnostics export on purpose. See `domain/outdoor.py`.
    outdoor: dict[str, Any] = field(default_factory=dict)
    # Keyed by IEEE. Carries the room name the installer typed into the
    # thermostat, so it is kept out of the diagnostics export on purpose.
    zigbee_device_state: dict[str, dict[str, Any]] = field(default_factory=dict)
    hvac_root: dict[str, Any] = field(default_factory=dict)
    zigbee_mesh: MeshSnapshot | None = None
    zigbee_mesh_at: datetime | None = None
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

    def record_hvac_payload(self, hvac_id: str, payload: dict[str, Any]) -> tuple[bool, bool]:
        """Store a device payload; return (accepted, layout_changed).

        Device ids are numeric up to hub 4.0 and named from 4.1. A hub updated
        while we run leaves the numeric ones behind, in memory or retained on
        the broker, and they would win over the live devices.
        shortcut: a hub downgraded to 4.0 needs a reload to be read again.
        """
        legacy = [known for known in self.hvac_raw if known.isdigit()]
        if hvac_id.isdigit():
            if len(legacy) < len(self.hvac_raw):
                return False, False
            legacy = []
        for known in legacy:
            del self.hvac_raw[known]
            self.hvac_id_to_th_id.pop(known, None)
        self.hvac_raw[hvac_id] = payload
        return True, bool(legacy)

    def zone_damper_open(self, zone_state: dict[str, Any]) -> bool | None:
        """Whether a terminal outlet serving the zone is commanded open, None if unknown."""
        ids = self.discovery.terminal_read_ids
        terminals = [self.hvac_raw.get(i) or {} for i in ids]
        by_unit = {
            unit: self.hvac_raw.get(i) or {}
            for i in ids
            if (unit := hvac_unit_index(i)) is not None
        }
        return zone_damper_open(zone_state, terminals, by_unit)

    @property
    def cooling_supported(self) -> bool:
        """Whether this installation can cool (reversible PAC or manual override)."""
        return self.pac_handler or self.cooling_option

    @property
    def named_layout(self) -> bool:
        """Whether the hub uses the 4.1 topics, read off its device ids."""
        return any(not hvac_id.isdigit() for hvac_id in self.hvac_raw)

    @property
    def cooling_active(self) -> bool:
        """Whether the hub runs in cooling: device 0 `Mode_FB`, else `Mode`, equals 3.

        `Mode_FB` is the effective mode (it resolves Auto to heat or cool) but lags
        about a minute; `Mode` is the tablet selection. `PAC` stays constant across
        seasons on reversible hubs, so it is not read here (issue #28).
        """
        system_id = self.discovery.system_id
        if not system_id:
            return False
        payload = self.hvac_raw.get(system_id) or {}
        mode = payload.get("Mode_FB")
        if mode is None:
            mode = payload.get("Mode")
        return as_int(mode) == SYSTEM_MODE_COOL


def cancel_scheduled_checks(store: RegateStore) -> None:
    if store.mqtt_disconnect_repair_unsub:
        store.mqtt_disconnect_repair_unsub()
        store.mqtt_disconnect_repair_unsub = None
    if store.mqtt_stale_check_unsub:
        store.mqtt_stale_check_unsub()
        store.mqtt_stale_check_unsub = None


def get_store(entry: ConfigEntry) -> RegateStore | None:
    return getattr(entry, "runtime_data", None)
