"""Eurevia reGATE (rSmart) Home Assistant integration."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_COOLING,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PREFIX,
    CONF_USERNAME,
    CONF_ZONES,
    DOMAIN,
    EMBEDDED_PUSH_INTERVAL_S,
    HEALTH_STALL_AFTER_S,
    HEALTH_STALL_MIN_DELTA_C,
    HEALTH_STALL_MIN_GAP_C,
    HEALTH_WEAK_LQI_PERCENT,
    HUB_HEALTH_PUSH_INTERVAL_S,
    LOGGER,
    MQTT_DISCONNECTED_REPAIR_DELAY_S,
    MQTT_STALE_CHECK_INTERVAL_S,
    MQTT_STALE_THRESHOLD_S,
    SIGNAL_DISCOVERY_UPDATED,
    SIGNAL_EMBEDDED_UPDATED,
    SIGNAL_HUB_HEALTH_UPDATED,
    SIGNAL_HUB_LOG_UPDATED,
    SIGNAL_HVAC_DEVICE_STATE_UPDATED,
    SIGNAL_MQTT_CONNECTION_CHANGED,
    SIGNAL_OUTDOOR_UPDATED,
    SIGNAL_ZIGBEE_DEVICE_UPDATED,
    SIGNAL_ZIGBEE_MESH_UPDATED,
    SIGNAL_ZONE_STATE_UPDATED,
    SIGNAL_ZONES_UPDATED,
    Z2M_DEVICE_STATES_TOPIC,
    Z2M_NETWORKMAP_RESPONSE_TOPIC,
    diagnostic_topics,
    parse_hub_info,
    parse_hvac_device_id,
    parse_zigbee_device_ieee,
    topic_embedded_device,
    topic_global_health,
    topic_hub_log,
    topic_hvac_devices,
    topic_hvac_root,
    topic_info,
    topic_outdoor,
    topic_zigbee_device_states,
    topic_zigbee_devices,
    topic_zones,
)
from .domain import (
    build_zone_cfg_from_zones_raw,
    compute_zone_mappings,
    discover_hvac_devices,
    evaluate_health,
    hvac_telemetry_missing,
    is_thermostat_hvac_payload,
    normalize_th_id,
)
from .domain.hub_health import global_alarm_active
from .domain.zigbee_mesh import parse_networkmap
from .entity import regate_hub_device_fields
from .lib.observability import is_mqtt_stale
from .mqtt import MqttConnInfo, SimpleMqttClient
from .repair import (
    async_clear_all_entry_issues,
    async_clear_health_issues,
    async_create_global_alarm_issue,
    async_create_hvac_telemetry_missing_issue,
    async_create_mqtt_disconnected_issue,
    async_create_mqtt_stale_issue,
    async_create_zones_empty_issue,
    async_delete_global_alarm_issue,
    async_delete_hvac_telemetry_missing_issue,
    async_delete_mqtt_disconnected_issue,
    async_delete_mqtt_stale_issue,
    async_delete_zones_empty_issue,
    async_sync_health_issues,
)
from .store import RegateStore, cancel_scheduled_checks

_LOGGER = logging.getLogger(LOGGER)

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.SENSOR,
    Platform.FAN,
    Platform.NUMBER,
    Platform.SWITCH,
]


def integration_version(hass: HomeAssistant) -> str:
    """Version from the already-loaded manifest — no blocking file read."""
    from homeassistant.loader import async_get_loaded_integration

    return str(async_get_loaded_integration(hass, DOMAIN).version)


type EureviaRegateConfigEntry = ConfigEntry[RegateStore]

ZONES_EMPTY_CHECK_DELAY_S = 300


def _select_zone_cfg(entry: ConfigEntry, zones_raw: list[dict[str, Any]]) -> dict[str, dict]:
    zones_opt = dict(entry.options.get(CONF_ZONES, {}))
    if zones_opt:
        return zones_opt
    return build_zone_cfg_from_zones_raw(zones_raw)


def _device_by_identifier(
    registry: dr.DeviceRegistry, identifier: tuple[str, str], config_entry_id: str
) -> dr.DeviceEntry | None:
    """Look a device up by identifier, scoped to this config entry.

    Home Assistant deprecated ``async_get_device(identifiers=...)`` because an
    identifier is only unique within one config entry, and removes it in
    2027.8.0. ``async_get_device_by_identifier`` replaces it but only exists in
    recent releases, so fall back to the old call where it is missing.
    """
    lookup = getattr(registry, "async_get_device_by_identifier", None)
    if lookup is not None:
        return lookup(identifier, config_entry_id)
    return registry.async_get_device(identifiers={identifier})


async def async_setup_entry(hass: HomeAssistant, entry: EureviaRegateConfigEntry) -> bool:
    host = entry.data[CONF_HOST]
    port = int(entry.data[CONF_PORT])
    prefix = entry.data[CONF_PREFIX]

    store = RegateStore(prefix=prefix)
    store.cooling_option = bool(entry.options.get(CONF_COOLING, False))
    entry.runtime_data = store

    from .telemetry import EureviaTelemetryReporter, async_handle_telemetry_nudge

    store.telemetry = EureviaTelemetryReporter(hass, entry)

    async def _report_telemetry() -> None:
        try:
            await store.telemetry.async_report(store.discovery, store.hvac_raw)
        except Exception:
            _LOGGER.warning("reGATE telemetry skipped after discovery update", exc_info=True)

    def _set_mqtt_connected(connected: bool) -> None:
        if store.mqtt_connected == connected:
            return
        store.mqtt_connected = connected
        async_dispatcher_send(hass, f"{SIGNAL_MQTT_CONNECTION_CHANGED}_{entry.entry_id}")

    def _cancel_scheduled_checks() -> None:
        cancel_scheduled_checks(store)

    @callback
    def _on_mqtt_connected() -> None:
        _set_mqtt_connected(True)
        if store.client:
            store.client.dismiss_notification()
        store.mqtt_disconnect_notified = False
        _cancel_scheduled_checks()
        async_delete_zones_empty_issue(hass, entry.entry_id)
        async_delete_mqtt_disconnected_issue(hass, entry.entry_id)
        async_delete_mqtt_stale_issue(hass, entry.entry_id)
        _schedule_stale_check()

    @callback
    def _check_mqtt_disconnected_repair(_now) -> None:
        store.mqtt_disconnect_repair_unsub = None
        if store.mqtt_connected:
            return
        async_create_mqtt_disconnected_issue(hass, entry)

    @callback
    def _schedule_disconnect_repair() -> None:
        if store.mqtt_disconnect_repair_unsub:
            store.mqtt_disconnect_repair_unsub()
        store.mqtt_disconnect_repair_unsub = async_call_later(
            hass,
            MQTT_DISCONNECTED_REPAIR_DELAY_S,
            _check_mqtt_disconnected_repair,
        )

    @callback
    def _run_health_checks(now: datetime) -> None:
        """Turn the latest zone states into repair issues (Settings → Repairs)."""
        if not store.mqtt_connected:
            # Stale payloads would report every zone as mute; the MQTT issues cover this.
            store.temp_trend = {}
            async_clear_health_issues(hass, entry.entry_id)
            return
        findings, store.temp_trend = evaluate_health(
            store.zone_state,
            store.zone_cfg,
            store.temp_trend,
            now=now,
            stall_after_s=HEALTH_STALL_AFTER_S,
            min_delta_c=HEALTH_STALL_MIN_DELTA_C,
            min_gap_c=HEALTH_STALL_MIN_GAP_C,
            weak_lqi_percent=HEALTH_WEAK_LQI_PERCENT,
            cooling_active=store.cooling_active,
        )
        async_sync_health_issues(hass, entry, findings)

    @callback
    def _check_mqtt_stale(_now) -> None:
        store.mqtt_stale_check_unsub = None
        now = datetime.now(UTC)
        if is_mqtt_stale(
            connected=store.mqtt_connected,
            last_message_at=store.last_mqtt_message_at,
            now=now,
            threshold_s=MQTT_STALE_THRESHOLD_S,
        ):
            async_create_mqtt_stale_issue(hass, entry)
        try:
            _run_health_checks(now)
        except Exception:
            _LOGGER.warning("reGATE thermostat health checks failed", exc_info=True)
        _schedule_stale_check()

    @callback
    def _schedule_stale_check() -> None:
        if store.mqtt_stale_check_unsub:
            store.mqtt_stale_check_unsub()
        store.mqtt_stale_check_unsub = async_call_later(
            hass,
            MQTT_STALE_CHECK_INTERVAL_S,
            _check_mqtt_stale,
        )

    @callback
    def _on_mqtt_disconnected(reason: str) -> None:
        _set_mqtt_connected(False)
        if store.mqtt_disconnect_notified or store.client is None:
            return
        store.mqtt_disconnect_notified = True
        language = getattr(hass.config, "language", "en") or "en"
        if language.startswith("fr"):
            message = (
                "Connexion MQTT au reGATE perdue. Reconnexion automatique en cours.\n\n"
                f"Dernière erreur : {reason}"
            )
        else:
            message = (
                "MQTT connection to reGATE lost. Automatic reconnection in progress.\n\n"
                f"Last error: {reason}"
            )
        store.client.notify(message)
        _schedule_disconnect_repair()

    def recompute_zone_mappings() -> bool:
        zone_cfg = _select_zone_cfg(entry, store.zones_raw)
        store.zone_cfg = zone_cfg

        th_id_to_zone_key, zone_key_to_hvac_id, zone_state = compute_zone_mappings(
            zone_cfg,
            store.zigbee_raw,
            store.hvac_raw,
            store.hvac_id_to_th_id,
        )
        changed = (
            th_id_to_zone_key != store.th_id_to_zone_key
            or zone_key_to_hvac_id != store.zone_key_to_hvac_id
            or zone_state != store.zone_state
        )
        store.th_id_to_zone_key = th_id_to_zone_key
        store.zone_key_to_hvac_id = zone_key_to_hvac_id
        store.zone_state = zone_state
        return changed

    def recompute_discovery(*, notify: bool = True) -> None:
        previous = store.discovery
        store.discovery = discover_hvac_devices(store.hvac_raw, store.zone_state)
        if notify and store.discovery != previous:
            async_dispatcher_send(hass, f"{SIGNAL_DISCOVERY_UPDATED}_{entry.entry_id}")
            hass.async_create_task(_report_telemetry())

    def recompute_all(*, notify_discovery: bool = True) -> None:
        mappings_changed = recompute_zone_mappings()
        recompute_discovery(notify=notify_discovery)
        if store.zone_key_to_hvac_id:
            async_delete_hvac_telemetry_missing_issue(hass, entry.entry_id)
        if mappings_changed:
            async_dispatcher_send(hass, f"{SIGNAL_ZONES_UPDATED}_{entry.entry_id}")

    @callback
    def _refresh_hub_identity() -> None:
        # device_info is read once when the entity is added, so a retained
        # `{prefix}/info` that lands after platform setup must push the hub's
        # firmware/serial into the registry itself — otherwise the device page
        # stays blank until the next reload.
        registry = dr.async_get(hass)
        device = _device_by_identifier(registry, (DOMAIN, f"hub_{entry.entry_id}"), entry.entry_id)
        if device is None:
            return
        registry.async_update_device(
            device.id,
            sw_version=store.hub_sw_version,
            serial_number=store.hub_serial,
            model_id=store.hub_model_id,
        )
        # An install that predates the device split has these three on its
        # `Bloc CVC` entry. Omitting them from a `DeviceInfo` does not clear a
        # value already in the registry, so they have to be nulled by hand or
        # the terminal keeps claiming the hub's firmware for ever.
        terminal = _device_by_identifier(
            registry, (DOMAIN, f"bloc_cvc_{entry.entry_id}"), entry.entry_id
        )
        if terminal is not None and (
            terminal.sw_version or terminal.serial_number or terminal.model_id
        ):
            registry.async_update_device(
                terminal.id,
                sw_version=None,
                serial_number=None,
                model_id=None,
            )

    quiet_topics = diagnostic_topics(prefix)

    async def on_message(topic: str, payload: bytes) -> None:
        # `hvac/devices/#` also echoes our own commands: not a sign of hub life.
        if topic not in quiet_topics and not topic.endswith("/set"):
            store.last_mqtt_message_at = datetime.now(UTC)
            async_delete_mqtt_stale_issue(hass, entry.entry_id)
        try:
            text = payload.decode("utf-8", errors="ignore")
        except Exception:
            _LOGGER.debug("MQTT payload decode failed for topic=%s", topic, exc_info=True)
            return

        if topic == topic_global_health(prefix):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if isinstance(data, dict):
                store.hub_health = data
                now = datetime.now(UTC)
                pushed_at = store.hub_health_pushed_at
                if (
                    pushed_at is None
                    or (now - pushed_at).total_seconds() >= HUB_HEALTH_PUSH_INTERVAL_S
                ):
                    store.hub_health_pushed_at = now
                    async_dispatcher_send(hass, f"{SIGNAL_HUB_HEALTH_UPDATED}_{entry.entry_id}")
            return

        if topic == topic_embedded_device(prefix):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if isinstance(data, dict):
                store.embedded = data
                now = datetime.now(UTC)
                pushed_at = store.embedded_pushed_at
                if (
                    pushed_at is None
                    or (now - pushed_at).total_seconds() >= EMBEDDED_PUSH_INTERVAL_S
                ):
                    store.embedded_pushed_at = now
                    async_dispatcher_send(hass, f"{SIGNAL_EMBEDDED_UPDATED}_{entry.entry_id}")
            return

        if topic == topic_outdoor(prefix):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if isinstance(data, dict):
                # Unthrottled: the provider refreshes this hourly at most, so
                # there is no flood to absorb.
                store.outdoor = data
                async_dispatcher_send(hass, f"{SIGNAL_OUTDOOR_UPDATED}_{entry.entry_id}")
            return

        zigbee_ieee = parse_zigbee_device_ieee(topic, prefix)
        if zigbee_ieee is not None:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if isinstance(data, dict):
                store.zigbee_device_state[zigbee_ieee] = data
                async_dispatcher_send(
                    hass, f"{SIGNAL_ZIGBEE_DEVICE_UPDATED}_{entry.entry_id}", zigbee_ieee
                )
            return

        if topic == topic_hvac_root(prefix):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if not isinstance(data, dict):
                return
            store.hvac_root = data
            if global_alarm_active(data):
                async_create_global_alarm_issue(hass, entry)
            else:
                async_delete_global_alarm_issue(hass, entry.entry_id)
            return

        if topic == topic_hub_log(prefix):
            if text != store.hub_log:
                store.hub_log = text
                async_dispatcher_send(hass, f"{SIGNAL_HUB_LOG_UPDATED}_{entry.entry_id}")
            return

        if topic == Z2M_NETWORKMAP_RESPONSE_TOPIC:
            try:
                snapshot = parse_networkmap(json.loads(text))
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            if snapshot is None:
                return
            store.zigbee_mesh = snapshot
            store.zigbee_mesh_at = datetime.now(UTC)
            async_dispatcher_send(hass, f"{SIGNAL_ZIGBEE_MESH_UPDATED}_{entry.entry_id}")
            return

        if topic == topic_info(prefix):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                return
            store.hub_sw_version, store.hub_serial, store.hub_model_id = parse_hub_info(data)
            _refresh_hub_identity()
            pac_handler = isinstance(data, dict) and data.get("pacHandler") is True
            if pac_handler != store.pac_handler:
                store.pac_handler = pac_handler
                for zone_key in store.zone_cfg:
                    async_dispatcher_send(
                        hass, f"{SIGNAL_ZONE_STATE_UPDATED}_{entry.entry_id}", zone_key
                    )
            return

        if topic == topic_zones(prefix):
            try:
                store.zones_raw = json.loads(text)
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                store.zones_raw = []
            async_delete_zones_empty_issue(hass, entry.entry_id)
            recompute_all()
            return

        if topic == topic_zigbee_devices(prefix):
            try:
                parsed = json.loads(text)
                store.zigbee_raw = parsed if isinstance(parsed, list) else None
            except json.JSONDecodeError:
                _LOGGER.debug("Invalid JSON on topic=%s", topic)
                store.zigbee_raw = None
            recompute_all()
            return

        hvac_id = parse_hvac_device_id(topic, prefix)
        if hvac_id is None:
            return

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            _LOGGER.debug("Invalid JSON on topic=%s", topic)
            return

        if not isinstance(data, dict):
            return

        accepted, layout_changed = store.record_hvac_payload(hvac_id, data)
        if not accepted:
            return
        if layout_changed:
            recompute_all()
        async_dispatcher_send(hass, f"{SIGNAL_HVAC_DEVICE_STATE_UPDATED}_{entry.entry_id}", hvac_id)

        mapping_inputs_changed = False
        if is_thermostat_hvac_payload(data):
            th_id = normalize_th_id(data.get("Th_ID"))
            if store.hvac_id_to_th_id.get(hvac_id) != th_id:
                store.hvac_id_to_th_id[hvac_id] = th_id
                mapping_inputs_changed = True

            zone_key = store.th_id_to_zone_key.get(th_id)
            if not zone_key and mapping_inputs_changed:
                recompute_zone_mappings()
                zone_key = store.th_id_to_zone_key.get(th_id)

            if zone_key:
                store.zone_key_to_hvac_id[zone_key] = hvac_id
                store.zone_state[zone_key] = data
                async_dispatcher_send(
                    hass, f"{SIGNAL_ZONE_STATE_UPDATED}_{entry.entry_id}", zone_key
                )
                return

        if mapping_inputs_changed:
            recompute_all()
            return

        recompute_discovery()

    conn = MqttConnInfo(
        host=host,
        port=port,
        client_id=f"ha-regate-{uuid.uuid4().hex[:10]}",
        keepalive=30,
        username=entry.data.get(CONF_USERNAME),
        password=entry.data.get(CONF_PASSWORD),
    )
    client = SimpleMqttClient(
        hass,
        conn,
        on_message,
        restart_max_attempts=None,
        restart_backoff_s=2.0,
        restart_backoff_cap_s=60.0,
        notification_id=f"{DOMAIN}_mqtt_{entry.entry_id}",
        notification_title="Eurevia reGATE MQTT",
        on_connected=_on_mqtt_connected,
        on_disconnected=_on_mqtt_disconnected,
    )
    store.client = client

    try:
        await client.start()
        await client.subscribe(topic_info(prefix))
        await client.subscribe(topic_hub_log(prefix))
        await client.subscribe(topic_global_health(prefix))
        await client.subscribe(topic_embedded_device(prefix))
        await client.subscribe(topic_outdoor(prefix))
        await client.subscribe(topic_hvac_root(prefix))
        await client.subscribe(Z2M_NETWORKMAP_RESPONSE_TOPIC)
        await client.subscribe(topic_zones(prefix))
        await client.subscribe(topic_zigbee_devices(prefix))
        await client.subscribe(topic_zigbee_device_states(prefix))
        await client.subscribe(Z2M_DEVICE_STATES_TOPIC)
        await client.subscribe(topic_hvac_devices(prefix))
    except Exception:
        _LOGGER.exception("MQTT startup failed")
        await client.stop()
        raise

    recompute_all()
    _set_mqtt_connected(client.is_connected)
    _schedule_stale_check()

    @callback
    def _check_zones_empty(_now) -> None:
        if store.zones_raw:
            return
        async_create_zones_empty_issue(hass, entry)

    entry.async_on_unload(async_call_later(hass, ZONES_EMPTY_CHECK_DELAY_S, _check_zones_empty))

    @callback
    def _check_hvac_telemetry(_now) -> None:
        # Connected, rooms listed, but no thermostat payload we can read:
        # without this, the integration just looks empty.
        if hvac_telemetry_missing(store.zones_raw, store.zone_key_to_hvac_id):
            async_create_hvac_telemetry_missing_issue(hass, entry, store.hub_sw_version)

    entry.async_on_unload(async_call_later(hass, ZONES_EMPTY_CHECK_DELAY_S, _check_hvac_telemetry))

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    # Created before the platforms so every child device can link to the hub
    # on the first pass: Home Assistant drops the link when the referenced
    # device does not exist yet.
    hub_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        **regate_hub_device_fields(entry),
    )
    store.hub_device_id = hub_device.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_handle_telemetry_nudge(hass, entry)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: EureviaRegateConfigEntry) -> None:
    """Reload the entry so options changes (zone selection, telemetry) take effect."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EureviaRegateConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if not unload_ok:
        return False

    store: RegateStore | None = getattr(entry, "runtime_data", None)
    if store:
        cancel_scheduled_checks(store)
    async_clear_all_entry_issues(hass, entry.entry_id)
    if store and store.client:
        try:
            store.client.dismiss_notification()
            await store.client.stop()
        except Exception:
            _LOGGER.debug("MQTT client stop failed", exc_info=True)

    return True


async def async_migrate_entry(hass: HomeAssistant, entry: EureviaRegateConfigEntry) -> bool:
    """Config-entry migrations.

    The schema is at VERSION 1 with no migrations yet; this handler is the home
    for future bumps and refuses to load an entry written by a newer version.
    """
    if entry.version > 1:
        _LOGGER.error("Cannot downgrade reGATE config entry from schema version %s", entry.version)
        return False
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: EureviaRegateConfigEntry,
    device_entry,
) -> bool:
    return True
