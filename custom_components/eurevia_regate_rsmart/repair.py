"""Repair issue helpers."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .domain.thermostat_health import CHECK_COMM_LOST, SEVERITY_ERROR, HealthFinding


def issue_id_zones_empty(entry_id: str) -> str:
    return f"zones_empty_{entry_id}"


def issue_id_hvac_telemetry_missing(entry_id: str) -> str:
    return f"hvac_telemetry_missing_{entry_id}"


def issue_id_mqtt_disconnected(entry_id: str) -> str:
    return f"mqtt_disconnected_{entry_id}"


def issue_id_mqtt_stale(entry_id: str) -> str:
    return f"mqtt_stale_{entry_id}"


def issue_id_global_alarm(entry_id: str) -> str:
    return f"global_alarm_{entry_id}"


def issue_id_unsupported_profile(entry_id: str, fingerprint: str) -> str:
    return f"unsupported_profile_{entry_id}_{fingerprint[:16]}"


def issue_id_zone_health(entry_id: str, zone_key: str, check: str) -> str:
    return f"zone_health_{entry_id}_{zone_key}_{check}"


def _async_prune_issues(hass: HomeAssistant, prefix: str, keep: set[str]) -> None:
    """Delete every issue under `prefix` that is not in `keep`."""
    registry = ir.async_get(hass)
    for issue in list(registry.issues.values()):
        if issue.domain != DOMAIN or not issue.issue_id.startswith(prefix):
            continue
        if issue.issue_id not in keep:
            ir.async_delete_issue(hass, DOMAIN, issue.issue_id)


def async_create_zones_empty_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id_zones_empty(entry.entry_id),
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.WARNING,
        translation_key="zones_empty",
        translation_placeholders={"host": entry.data.get("host", "")},
    )


def async_delete_zones_empty_issue(hass: HomeAssistant, entry_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_id_zones_empty(entry_id))


def async_create_hvac_telemetry_missing_issue(
    hass: HomeAssistant, entry: ConfigEntry, hub_version: str | None
) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id_hvac_telemetry_missing(entry.entry_id),
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.WARNING,
        translation_key="hvac_telemetry_missing",
        translation_placeholders={
            "host": entry.data.get("host", ""),
            "version": hub_version or "?",
        },
    )


def async_delete_hvac_telemetry_missing_issue(hass: HomeAssistant, entry_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_id_hvac_telemetry_missing(entry_id))


def async_create_mqtt_disconnected_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id_mqtt_disconnected(entry.entry_id),
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.ERROR,
        translation_key="mqtt_disconnected",
        translation_placeholders={"host": entry.data.get("host", "")},
    )


def async_delete_mqtt_disconnected_issue(hass: HomeAssistant, entry_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_id_mqtt_disconnected(entry_id))


def async_create_mqtt_stale_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id_mqtt_stale(entry.entry_id),
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.WARNING,
        translation_key="mqtt_stale",
        translation_placeholders={"host": entry.data.get("host", "")},
    )


def async_delete_mqtt_stale_issue(hass: HomeAssistant, entry_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_id_mqtt_stale(entry_id))


def async_create_global_alarm_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id_global_alarm(entry.entry_id),
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.ERROR,
        translation_key="global_alarm",
        translation_placeholders={"host": entry.data.get("host", "")},
    )


def async_delete_global_alarm_issue(hass: HomeAssistant, entry_id: str) -> None:
    ir.async_delete_issue(hass, DOMAIN, issue_id_global_alarm(entry_id))


def async_sync_unsupported_profile_issues(
    hass: HomeAssistant,
    entry: ConfigEntry,
    profiles: list[tuple[str, str]],
) -> None:
    """Create repair issues for unsupported profiles (fingerprint, role_label)."""
    active_ids = {issue_id_unsupported_profile(entry.entry_id, fp) for fp, _ in profiles}
    for fingerprint, role_label in profiles:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id_unsupported_profile(entry.entry_id, fingerprint),
            is_fixable=False,
            issue_domain=DOMAIN,
            severity=ir.IssueSeverity.WARNING,
            translation_key="unsupported_profile",
            translation_placeholders={"roles": role_label},
        )
    _async_prune_issues(hass, f"unsupported_profile_{entry.entry_id}_", active_ids)


def async_clear_unsupported_profile_issues(hass: HomeAssistant, entry_id: str) -> None:
    _async_prune_issues(hass, f"unsupported_profile_{entry_id}_", set())


def _fix_data(entry_id: str, finding: HealthFinding) -> dict[str, str]:
    return {"entry_id": entry_id, "zone_key": finding.zone_key, **finding.placeholders}


def async_sync_health_issues(
    hass: HomeAssistant,
    entry: ConfigEntry,
    findings: list[HealthFinding],
) -> None:
    """Create one repair issue per live thermostat finding, clear the rest."""
    active_ids: set[str] = set()
    for finding in findings:
        issue_id = issue_id_zone_health(entry.entry_id, finding.zone_key, finding.check)
        active_ids.add(issue_id)
        fixable = finding.check == CHECK_COMM_LOST
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=fixable,
            data=_fix_data(entry.entry_id, finding) if fixable else None,
            issue_domain=DOMAIN,
            severity=ir.IssueSeverity.ERROR
            if finding.severity == SEVERITY_ERROR
            else ir.IssueSeverity.WARNING,
            translation_key=finding.translation_key,
            translation_placeholders=finding.placeholders,
        )
    _async_prune_issues(hass, f"zone_health_{entry.entry_id}_", active_ids)


def async_clear_health_issues(hass: HomeAssistant, entry_id: str) -> None:
    _async_prune_issues(hass, f"zone_health_{entry_id}_", set())


def async_clear_all_entry_issues(hass: HomeAssistant, entry_id: str) -> None:
    async_delete_hvac_telemetry_missing_issue(hass, entry_id)
    async_delete_zones_empty_issue(hass, entry_id)
    async_delete_mqtt_disconnected_issue(hass, entry_id)
    async_delete_mqtt_stale_issue(hass, entry_id)
    async_clear_unsupported_profile_issues(hass, entry_id)
    async_clear_health_issues(hass, entry_id)
    async_delete_global_alarm_issue(hass, entry_id)
