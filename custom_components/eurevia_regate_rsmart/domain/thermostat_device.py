"""What a reSENS says about itself, on `{prefix}/zigbee/devices/{ieee}`.

The HVAC subtree describes a *zone*; this topic describes the radio serving it.
Three things live only here:

- the firmware. `{prefix}/info` carries the hub's, and the HVAC payload's
  `Version` is null, so a thermostat's version was not readable at all.
- the supply voltage, which reads 5.74 V — the reSENS is mains-powered. The
  zone's `Battery: "Good"` is nominal, not a measurement.
- when the thermostat last spoke. The topic is change-driven and sparse —
  across two captures totalling about sixteen minutes it produced one message,
  and that one was the retained replay — so a healthy thermostat's `last_seen`
  can legitimately read well over an hour old. What the hub's
  `Perte de communication (Mode dégradé actif)` lines ask is whether it keeps
  advancing, not what its absolute age is.

Deliberately not re-exposed: `eurevia_temperature`, `eurevia_humidity`,
`eurevia_tmp_final` and `eurevia_req_final` duplicate the zone's `Tmp`, `RH`
and setpoint; `eurevia_tmp_offset` is already a writable zone number; and
`linkquality` is the raw 0-255 behind the zone's `LQI_percent`.

`eurevia_product_sn` reads `0` on both captured thermostats, so it is not a
serial number and does not become one. `eurevia_cfg_heading_text` is the room
name the installer typed in, and is read by nothing here.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfElectricPotential

from ..lib.conversion import as_float, as_int
from .field_registry import FieldSensorSpec

# Values of these keys name a room or identify a unit. Nothing reads them, and
# nothing should put them in the diagnostics export.
PRIVATE_KEYS = frozenset({"eurevia_cfg_heading_text", "eurevia_product_sn"})


def parse_last_seen(value: Any) -> datetime | None:
    """Epoch milliseconds → an aware datetime.

    The hub sends `1796588598253`. Seconds would put it in 1970 and a naive
    datetime makes Home Assistant reject a `timestamp` sensor outright.
    """
    millis = as_int(value)
    if millis is None or millis <= 0:
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


THERMOSTAT_DEVICE_SPECS: tuple[FieldSensorSpec, ...] = (
    FieldSensorSpec(
        "eurevia_voltage",
        "thermostat_voltage",
        "thermostat_voltage",
        SensorDeviceClass.VOLTAGE,
        UnitOfElectricPotential.VOLT,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_float(s.get("eurevia_voltage")),
    ),
    FieldSensorSpec(
        "last_seen",
        "thermostat_last_seen",
        "thermostat_last_seen",
        SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: parse_last_seen(s.get("last_seen")),
    ),
)


def thermostat_device_specs(payload: dict[str, Any] | None) -> list[FieldSensorSpec]:
    """Only what this thermostat actually publishes."""
    keys = set(payload or {})
    return [spec for spec in THERMOSTAT_DEVICE_SPECS if spec.mqtt_key in keys]


def thermostat_firmware(payload: dict[str, Any] | None) -> str | None:
    """`"4.9.0 (22/01/26)"` for the device registry, or None.

    Both facts in the one field the registry offers, rather than a static
    sensor each: neither changes without a firmware update.
    """
    state = payload or {}
    version = str(state.get("eurevia_sw_version") or "").strip()
    if not version:
        return None
    date = str(state.get("eurevia_sw_date") or "").strip()
    return f"{version} ({date})" if date else version
