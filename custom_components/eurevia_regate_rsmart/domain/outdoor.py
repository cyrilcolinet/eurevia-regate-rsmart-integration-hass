"""Outdoor conditions and air quality, from `{prefix}/global/devices/5`.

The hub fetches these from an online provider and republishes them. The key
names — `us-epa-index`, `gb-defra-index`, `pm2_5` together — are WeatherAPI's
schema, and that is where the units come from: its own documentation gives
`co`, `no2`, `o3`, `so2`, `pm2_5` and `pm10` all in µg/m³, `o3` included rather
than the ppb some providers use.

The payload also carries `city` and `country`. Neither gets a sensor: they say
where the installation is, nobody needs a sensor to be told their own city, and
keeping them out of the store's exported surface is cheaper than redacting them
later.

`forecast` is left alone too — its entries carry a `range` field whose meaning
is not established, and a forecast built on a guessed field is worse than none.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTemperature

from ..lib.conversion import as_float, as_int
from .field_registry import FieldSensorSpec

try:
    from homeassistant.const import UnitOfDensity

    MICROGRAMS = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
except ImportError:  # Home Assistant releases before UnitOfDensity
    from homeassistant.const import CONCENTRATION_MICROGRAMS_PER_CUBIC_METER

    MICROGRAMS = CONCENTRATION_MICROGRAMS_PER_CUBIC_METER


def read_path(payload: dict[str, Any] | None, path: str) -> Any:
    """Walk a dotted path, e.g. `current.aqi.pm2_5`. None if any step is missing."""
    node: Any = payload
    for key in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def has_path(payload: dict[str, Any] | None, path: str) -> bool:
    """Whether the path exists, treating a published `0` as present."""
    node: Any = payload
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return True


def _float(path: str):
    return lambda state: as_float(read_path(state, path))


def _pollutant(path: str, suffix: str, device_class: SensorDeviceClass | None) -> FieldSensorSpec:
    return FieldSensorSpec(
        path,
        suffix,
        suffix,
        device_class,
        MICROGRAMS,
        SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=_float(path),
    )


OUTDOOR_SPECS: tuple[FieldSensorSpec, ...] = (
    FieldSensorSpec(
        "current.temperature",
        "outdoor_temperature",
        "outdoor_temperature",
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.CELSIUS,
        SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=_float("current.temperature"),
    ),
    FieldSensorSpec(
        "current.condition",
        "outdoor_condition",
        "outdoor_condition",
        entity_category=None,
        # Free text from the provider ("Clear", "Sunny", …). Not an `enum`
        # device class: the full set of labels it can send is not known, and an
        # `options` list missing one turns that reading into an error.
        value_fn=lambda s: (
            str(read_path(s, "current.condition")).strip()
            if read_path(s, "current.condition") is not None
            else None
        ),
    ),
    # `co` carries no device class on purpose. Home Assistant's
    # `SensorDeviceClass.CO` accepts parts per million and nothing else, and
    # this value is µg/m³ — claiming the class would be claiming the wrong unit.
    _pollutant("current.aqi.co", "outdoor_co", None),
    _pollutant("current.aqi.no2", "outdoor_no2", SensorDeviceClass.NITROGEN_DIOXIDE),
    _pollutant("current.aqi.o3", "outdoor_o3", SensorDeviceClass.OZONE),
    _pollutant("current.aqi.so2", "outdoor_so2", SensorDeviceClass.SULPHUR_DIOXIDE),
    _pollutant("current.aqi.pm2_5", "outdoor_pm25", SensorDeviceClass.PM25),
    _pollutant("current.aqi.pm10", "outdoor_pm10", SensorDeviceClass.PM10),
    # Ordinal bands, not measurements: 1-6 for the EPA, 1-10 for DEFRA. No unit,
    # and no device class — the number is what an automation compares.
    FieldSensorSpec(
        "current.aqi.us-epa-index",
        "outdoor_epa_index",
        "outdoor_epa_index",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=lambda s: as_int(read_path(s, "current.aqi.us-epa-index")),
    ),
    FieldSensorSpec(
        "current.aqi.gb-defra-index",
        "outdoor_defra_index",
        "outdoor_defra_index",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=None,
        value_fn=lambda s: as_int(read_path(s, "current.aqi.gb-defra-index")),
    ),
)

# Published alongside the readings and deliberately not exposed: they identify
# the installation rather than describing the weather.
LOCATION_KEYS = frozenset({"city", "country"})


def outdoor_specs(payload: dict[str, Any] | None) -> list[FieldSensorSpec]:
    """Only the readings this hub actually publishes."""
    return [spec for spec in OUTDOOR_SPECS if has_path(payload, spec.mqtt_key)]
