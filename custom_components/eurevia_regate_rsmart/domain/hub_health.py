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

_UPTIME = re.compile(r"^(\d+):(\d{2})$")


def parse_percent(value: Any) -> int | None:
    """`"22%"` → 22."""
    if value is None:
        return None
    return as_int(str(value).strip().rstrip("%"))


def parse_uptime_minutes(value: Any) -> int | None:
    """`"1:07"` → 67 minutes.

    Only the `H:MM` shape has been observed. Anything else returns None rather
    than a guess: an unknown sensor beats a wrong number.
    """
    match = _UPTIME.match(str(value or "").strip())
    if match is None:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def _text(key: str):
    return lambda state: str(state.get(key)).strip() if state.get(key) is not None else None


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


def hub_health_specs(payload: dict[str, Any] | None) -> list[FieldSensorSpec]:
    """Only the vitals this hub actually publishes."""
    keys = set(payload or {})
    return [spec for spec in HUB_HEALTH_SPECS if spec.mqtt_key in keys]


def global_alarm_active(hvac_root: dict[str, Any] | None) -> bool:
    """`Global_Alarm` on `{prefix}/hvac` — the hub's own system-wide alarm."""
    return as_bool((hvac_root or {}).get("Global_Alarm")) is True
