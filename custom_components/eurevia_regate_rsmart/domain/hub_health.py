"""Hub health from `{prefix}/global/health` (pure logic, no `hass` needed).

The hub publishes its own vitals every few seconds, including the counters of
the service restarts it performs on itself. A zigbee2mqtt restart drops every
Zigbee device at once, and a hub reboot can drop the lot — so these counters
and the uptime are what rule a service restart in or out when several
thermostats go quiet together. The hub's keys carry spaces, hence the literal
strings below.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfInformation, UnitOfTemperature, UnitOfTime

from ..lib.conversion import as_bool, as_float, as_int
from .field_registry import FieldSensorSpec

_UPTIME = re.compile(r"^(?:(\d+) days?,? +)?(\d+):(\d{2})$")


def parse_percent(value: Any) -> int | None:
    """`"22%"` → 22."""
    if value is None:
        return None
    return as_int(str(value).strip().rstrip("%"))


def parse_uptime_minutes(value: Any) -> int | None:
    """`"1:07"` → 67 minutes, `"2 days 9:37"` → 3457.

    Only these two shapes have been observed. Anything else returns None rather
    than a guess: an unknown sensor beats a wrong number.
    """
    match = _UPTIME.match(str(value or "").strip())
    if match is None:
        return None
    days, hours, minutes = (int(part or 0) for part in match.groups())
    return (days * 24 + hours) * 60 + minutes


def _text(key: str):
    return lambda state: str(state.get(key)).strip() if state.get(key) is not None else None


def _number(
    key: str,
    suffix: str,
    translation_key: str,
    *,
    device_class: SensorDeviceClass | None = None,
    unit: str | None = None,
    enabled: bool = True,
) -> FieldSensorSpec:
    return FieldSensorSpec(
        key,
        suffix,
        translation_key,
        device_class,
        unit,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_float(s.get(key)),
        enabled_by_default=enabled,
    )


def _memory(
    key: str, suffix: str, translation_key: str, *, enabled: bool = True
) -> FieldSensorSpec:
    """Resident memory of one hub service.

    The unit is the hub's own: it labels these `kB`, as `/proc` does, where the
    number is really kibibytes. Kept as the existing `ram usage` sensor has it
    rather than reinterpreted, since nothing here establishes which the hub meant
    and a 2.4% difference does not change what these are for — finding which
    service is growing.
    """
    return FieldSensorSpec(
        key,
        suffix,
        translation_key,
        SensorDeviceClass.DATA_SIZE,
        UnitOfInformation.KILOBYTES,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_int(s.get(key)),
        enabled_by_default=enabled,
    )


def _counter(key: str, suffix: str, translation_key: str) -> FieldSensorSpec:
    """A self-heal the hub performed on itself. Zero is the healthy value."""
    return FieldSensorSpec(
        key,
        suffix,
        translation_key,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: as_int(s.get(key)),
    )


def _disk(key: str, suffix: str, translation_key: str, *, enabled: bool = True) -> FieldSensorSpec:
    return FieldSensorSpec(
        key,
        suffix,
        translation_key,
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: parse_percent(s.get(key)),
        enabled_by_default=enabled,
    )


# The services the hub watches and restarts on its own. `eurevia_user` is the
# hub's own application; the other four are the stack it runs on.
HUB_SERVICES: tuple[tuple[str, str], ...] = (
    ("node-red", "node_red"),
    ("zigbee2mqtt", "zigbee2mqtt"),
    ("mosquitto", "mosquitto"),
    ("mariadb", "mariadb"),
    ("eurevia_user", "eurevia_user"),
)


HUB_HEALTH_SPECS: tuple[FieldSensorSpec, ...] = (
    FieldSensorSpec(
        "uptime",
        "hub_uptime",
        "hub_uptime",
        unit=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: parse_uptime_minutes(s.get("uptime")),
    ),
    FieldSensorSpec(
        "cpu temp",
        "hub_cpu_temp",
        "hub_cpu_temp",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_float(s.get("cpu temp")),
    ),
    FieldSensorSpec(
        "loadavg",
        "hub_load",
        "hub_load",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_float(s.get("loadavg")),
    ),
    FieldSensorSpec(
        "ram usage",
        "hub_ram",
        "hub_ram",
        SensorDeviceClass.DATA_SIZE,
        UnitOfInformation.KILOBYTES,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_int(s.get("ram usage")),
    ),
    FieldSensorSpec(
        "/apps usage",
        "hub_disk",
        "hub_disk",
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: parse_percent(s.get("/apps usage")),
    ),
    FieldSensorSpec(
        "zigbee2mqtt reboots",
        "hub_zigbee_restarts",
        "hub_zigbee_restarts",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: as_int(s.get("zigbee2mqtt reboots")),
    ),
    FieldSensorSpec(
        "hard reboot",
        "hub_hard_reboots",
        "hub_hard_reboots",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: as_int(s.get("hard reboot")),
    ),
    FieldSensorSpec(
        "last incident",
        "hub_last_incident",
        "hub_last_incident",
        value_fn=_text("last incident"),
    ),
)


# Resident memory per service, current and since-boot peak. This is the set that
# answers "which one is growing": on the captured hub node-red held 320 MB of the
# 739 MB in use, and its own peak was 368 MB.
_SERVICE_MEMORY: tuple[FieldSensorSpec, ...] = tuple(
    spec
    for key, slug in HUB_SERVICES
    for spec in (
        _memory(f"{key} ram", f"hub_ram_{slug}", f"hub_ram_{slug}"),
        _memory(f"{key} ram max", f"hub_ram_{slug}_max", f"hub_ram_{slug}_max", enabled=False),
    )
)

# The hub restarts a service when the load average stays high, and reboots itself
# when that is not enough. A non-zero value here means the hub has been papering
# over something — and a zigbee2mqtt restart drops every thermostat at once.
_LOAD_WATCHDOG: tuple[FieldSensorSpec, ...] = tuple(
    _counter(f"loadavg restart {key}", f"hub_load_restart_{slug}", f"hub_load_restart_{slug}")
    for key, slug in HUB_SERVICES
    if key in {"zigbee2mqtt", "node-red", "eurevia_user"}
)

_EXTRA_HEALTH_SPECS: tuple[FieldSensorSpec, ...] = (
    _number("loadavg5", "hub_load_5m", "hub_load_5m"),
    _number("loadavg15", "hub_load_15m", "hub_load_15m"),
    _number("loadavg min", "hub_load_min", "hub_load_min", enabled=False),
    _number("loadavg max", "hub_load_max", "hub_load_max", enabled=False),
    _number(
        "cpu temp min",
        "hub_cpu_temp_min",
        "hub_cpu_temp_min",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        enabled=False,
    ),
    _number(
        "cpu temp max",
        "hub_cpu_temp_max",
        "hub_cpu_temp_max",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        enabled=False,
    ),
    _memory("ram usage min", "hub_ram_min", "hub_ram_min", enabled=False),
    _memory("ram usage max", "hub_ram_max", "hub_ram_max", enabled=False),
    *_SERVICE_MEMORY,
    _disk("/apps usage min", "hub_disk_min", "hub_disk_min", enabled=False),
    _disk("/apps usage max", "hub_disk_max", "hub_disk_max", enabled=False),
    _disk("/opt/node-red usage", "hub_disk_node_red", "hub_disk_node_red"),
    _disk(
        "/opt/node-red usage min", "hub_disk_node_red_min", "hub_disk_node_red_min", enabled=False
    ),
    _disk(
        "/opt/node-red usage max", "hub_disk_node_red_max", "hub_disk_node_red_max", enabled=False
    ),
    # `zigbee2mqtt reboots` is already above, under its original suffix.
    _counter("node-red reboots", "hub_node_red_restarts", "hub_node_red_restarts"),
    _counter("mosquitto reboots", "hub_mosquitto_restarts", "hub_mosquitto_restarts"),
    _counter("mariadb reboots", "hub_mariadb_restarts", "hub_mariadb_restarts"),
    *_LOAD_WATCHDOG,
    _counter("loadavg reboot system", "hub_load_reboot_system", "hub_load_reboot_system"),
)


HUB_HEALTH_SPECS = HUB_HEALTH_SPECS + _EXTRA_HEALTH_SPECS


def hub_health_specs(payload: dict[str, Any] | None) -> list[FieldSensorSpec]:
    """Only the vitals this hub actually publishes.

    The hub ships 38 keys and a firmware that drops some of them is likelier
    than one that adds any, so the payload decides what exists.
    """
    keys = set(payload or {})
    return [spec for spec in HUB_HEALTH_SPECS if spec.mqtt_key in keys]


def global_alarm_active(hvac_root: dict[str, Any] | None) -> bool:
    """`Global_Alarm` on `{prefix}/hvac` — the hub's own system-wide alarm."""
    return as_bool((hvac_root or {}).get("Global_Alarm")) is True
