"""The hub's own sensor board, from `{prefix}/embedded/devices/0`.

The reGATE carries a temperature, humidity, distance and ambient-light sensor
on the board itself, and a zone with no reSENS is read from it: such a zone
reports `Th_Type: 0`, `Th_ID: "0"` and a `devices` list naming this board's
`deviceId`. That makes these four the raw input behind that zone's `Tmp` and
`RH` — before the zone's own `Tmp_Offset` — and the only reading of `dist` and
`light` anywhere, which the HVAC subtree does not republish.

Units come from `{prefix}/embedded/devices/0/exposes`, which declares them:
`tmp` and `rh` in tenths, `dist` in cm, `light` with no unit at all.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfTemperature

from ..lib.conversion import as_float, as_int
from .field_registry import FieldSensorSpec


def _tenths(key: str):
    """`203` → `20.3`. The hub publishes an integer and `exposes` names the
    scale as `0.1*°C`; a raw 203 would read as a fever."""

    def read(state: dict[str, Any]):
        value = as_float(state.get(key))
        return None if value is None else round(value / 10, 1)

    return read


EMBEDDED_SENSOR_SPECS: tuple[FieldSensorSpec, ...] = (
    FieldSensorSpec(
        "tmp",
        "embedded_temperature",
        "embedded_temperature",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=_tenths("tmp"),
    ),
    FieldSensorSpec(
        "rh",
        "embedded_humidity",
        "embedded_humidity",
        SensorDeviceClass.HUMIDITY,
        PERCENTAGE,
        SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=_tenths("rh"),
    ),
    FieldSensorSpec(
        "dist",
        "embedded_distance",
        "embedded_distance",
        SensorDeviceClass.DISTANCE,
        UnitOfLength.CENTIMETERS,
        SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_int(s.get("dist")),
    ),
    FieldSensorSpec(
        # `exposes` gives this one no unit, so neither does the sensor: a
        # `device_class` of ILLUMINANCE would promise lux, and whether this is
        # lux or a raw ADC count is not established. The number is still worth
        # having — it is the only light reading the hub publishes.
        "light",
        "embedded_light",
        "embedded_light",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: as_int(s.get("light")),
    ),
)


def embedded_sensor_specs(payload: dict[str, Any] | None) -> list[FieldSensorSpec]:
    """Only the readings this board actually publishes."""
    keys = set(payload or {})
    return [spec for spec in EMBEDDED_SENSOR_SPECS if spec.mqtt_key in keys]
