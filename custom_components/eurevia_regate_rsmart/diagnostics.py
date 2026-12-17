"""Diagnostics support for Eurevia reGATE."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    CONF_HOST,
    CONF_PORT,
    CONF_PREFIX,
    CONF_TELEMETRY,
    HEALTH_STALL_AFTER_S,
    HEALTH_STALL_MIN_DELTA_C,
    HEALTH_STALL_MIN_GAP_C,
    HEALTH_WEAK_LQI_PERCENT,
)
from .domain.capabilities import HvacDeviceProfile
from .domain.hub_log import parse_hub_log, redact_hub_log, summarize_hub_log
from .domain.telemetry_profile import (
    build_github_new_issue_url,
    is_placeholder_thermostat,
    profile_fingerprint,
    profile_needs_telemetry,
    profile_to_export_dict,
    unknown_keys_for_profile,
)
from .domain.thermostat_health import evaluate_health, zigbee_inventory
from .domain.zigbee_mesh import zone_mesh_links
from .store import RegateStore

REDACT = {CONF_HOST, "Th_ID", "Th_Name", "Zone_Name", "Custom_Zone_Name"}


def _profile_exports(
    profiles: dict[str, HvacDeviceProfile],
    hvac_raw: dict[str, dict[str, Any]],
    *,
    integration_version: str,
    ha_version: str,
) -> list[dict[str, Any]]:
    exports: list[dict[str, Any]] = []
    for profile in profiles.values():
        if is_placeholder_thermostat(profile, hvac_raw):
            continue
        unknown_keys = unknown_keys_for_profile(profile)
        export_dict = profile_to_export_dict(
            profile,
            unknown_keys=unknown_keys,
            integration_version=integration_version,
            ha_version=ha_version,
        )
        export_dict["fingerprint"] = profile_fingerprint(export_dict)[:16]
        full_fingerprint = profile_fingerprint(export_dict)
        if not export_dict.get("supported_by_integration") and profile_needs_telemetry(
            profile, unknown_keys
        ):
            export_dict["github_issue_url"] = build_github_new_issue_url(
                export_dict, full_fingerprint
            )
        exports.append(export_dict)
    return sorted(exports, key=lambda item: ",".join(item.get("roles") or []))


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    from . import integration_version

    store: RegateStore | None = getattr(entry, "runtime_data", None)
    discovery = store.discovery if store else None
    hvac_raw = store.hvac_raw if store else {}
    ha_version = str(getattr(hass.config, "version", "unknown"))
    profiles = (
        _profile_exports(
            discovery.profiles,
            hvac_raw,
            integration_version=integration_version(hass),
            ha_version=ha_version,
        )
        if discovery
        else []
    )
    findings = (
        evaluate_health(
            store.zone_state,
            store.zone_cfg,
            store.temp_trend,
            now=datetime.now(UTC),
            stall_after_s=HEALTH_STALL_AFTER_S,
            min_delta_c=HEALTH_STALL_MIN_DELTA_C,
            min_gap_c=HEALTH_STALL_MIN_GAP_C,
            weak_lqi_percent=HEALTH_WEAK_LQI_PERCENT,
            cooling_active=store.cooling_active,
        )[0]
        if store
        else []
    )
    last_message = (
        store.last_mqtt_message_at.isoformat() if store and store.last_mqtt_message_at else None
    )
    return {
        "entry": {
            "title": entry.title,
            CONF_PORT: entry.data.get(CONF_PORT),
            CONF_PREFIX: entry.data.get(CONF_PREFIX),
            "telemetry_enabled": entry.options.get(CONF_TELEMETRY, False),
        },
        "mqtt_connected": store.mqtt_connected if store else None,
        "last_mqtt_message_at": last_message,
        "cooling": {
            "pac_handler": store.pac_handler if store else None,
            "cooling_option": store.cooling_option if store else None,
            "cooling_supported": store.cooling_supported if store else None,
            "cooling_active": store.cooling_active if store else None,
        },
        "zones_configured": len(store.zone_cfg) if store else 0,
        "zones_raw_count": len(store.zones_raw) if store else 0,
        "hvac_devices_count": len(hvac_raw),
        "discovery": {
            "terminal_primary_id": discovery.terminal_primary_id if discovery else None,
            "terminal_read_ids": list(discovery.terminal_read_ids) if discovery else [],
            "purifier_command_id": discovery.purifier_command_id if discovery else None,
            "purifier_read_ids": list(discovery.purifier_read_ids) if discovery else [],
            "system_id": discovery.system_id if discovery else None,
            "thermostat_ids": list(discovery.thermostat_ids) if discovery else [],
            "actuator_ids": list(discovery.actuator_ids) if discovery else [],
            "scheduler_id": discovery.scheduler_id if discovery else None,
            "terminal_keys": sorted(discovery.terminal_keys) if discovery else [],
            "zone_keys": sorted(discovery.zone_keys) if discovery else [],
        },
        "health": [
            {
                "zone_key": finding.zone_key,
                "check": finding.check,
                "severity": finding.severity,
            }
            for finding in findings
        ],
        "zigbee": zigbee_inventory(store.zigbee_raw) if store else {},
        "zigbee_mesh": {
            "scanned_at": store.zigbee_mesh_at.isoformat()
            if store and store.zigbee_mesh_at
            else None,
            "router_count": store.zigbee_mesh.router_count if store and store.zigbee_mesh else None,
            "zones": zone_mesh_links(store.zigbee_mesh, store.zone_cfg) if store else {},
        },
        "hub_health": store.hub_health if store else {},
        "hvac_root": store.hvac_root if store else {},
        "hub_log": {
            **(summarize_hub_log(parse_hub_log(store.hub_log)) if store else {}),
            "text": redact_hub_log(store.hub_log) if store else "",
        },
        "hvac_profiles": profiles,
        # Zone keys are slugs of the names people give their rooms (often a
        # child's first name), redacted like Zone_Name: only the hvac ids stay.
        "zone_mappings": [
            [f"zone_{i}", hvac_id]
            for i, hvac_id in enumerate(store.zone_key_to_hvac_id.values(), 1)
        ]
        if store
        else [],
        "sample_zone_state": async_redact_data(
            next(iter(store.zone_state.values()), {}),
            REDACT,
        )
        if store and store.zone_state
        else {},
        "hvac_devices_raw": async_redact_data(hvac_raw, REDACT) if hvac_raw else {},
    }
