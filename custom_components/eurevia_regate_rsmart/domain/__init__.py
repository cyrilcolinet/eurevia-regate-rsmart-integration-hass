"""Domain model for the Eurevia reGATE integration (pure, HA-free)."""

from .capabilities import (
    HvacDeviceProfile,
    HvacDiscovery,
    HvacRole,
    classify_hvac_payload,
    discover_hvac_devices,
    resolve_purifier_state,
    resolve_terminal_state,
)
from .mapping import (
    build_zone_cfg_from_zones_raw,
    compute_zone_mappings,
    hvac_telemetry_missing,
    is_thermostat_hvac_payload,
    normalize_th_id,
)
from .thermostat_health import (
    HealthFinding,
    TempTrendSample,
    evaluate_health,
    zigbee_inventory,
)

__all__ = [
    "HealthFinding",
    "HvacDeviceProfile",
    "HvacDiscovery",
    "HvacRole",
    "build_zone_cfg_from_zones_raw",
    "classify_hvac_payload",
    "compute_zone_mappings",
    "hvac_telemetry_missing",
    "TempTrendSample",
    "discover_hvac_devices",
    "evaluate_health",
    "is_thermostat_hvac_payload",
    "normalize_th_id",
    "resolve_purifier_state",
    "resolve_terminal_state",
    "zigbee_inventory",
]
