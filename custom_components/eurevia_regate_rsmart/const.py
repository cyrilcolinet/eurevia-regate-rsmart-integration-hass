"""Constants for the Eurevia reGATE (rSmart) integration."""

from __future__ import annotations

from typing import Any

DOMAIN = "eurevia_regate_rsmart"
NAME = "Eurevia reGATE (rSmart)"
LOGGER = "custom_components.eurevia_regate_rsmart"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_PREFIX = "prefix"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_ZONES = "zones"
CONF_COOLING = "cooling"
CONF_TELEMETRY = "telemetry"
CONF_TELEMETRY_ONBOARDING = "telemetry_onboarding_shown"

DEFAULT_PORT = 1883
DEFAULT_PREFIX = "local"
DEFAULT_KEEPALIVE = 30

# Dispatcher signals (suffix with entry_id at runtime)
SIGNAL_ZONES_UPDATED = f"{DOMAIN}_zones_updated"
SIGNAL_ZONE_STATE_UPDATED = f"{DOMAIN}_zone_state_updated"
SIGNAL_HVAC_DEVICE_STATE_UPDATED = f"{DOMAIN}_hvac_device_state_updated"
SIGNAL_DISCOVERY_UPDATED = f"{DOMAIN}_discovery_updated"
SIGNAL_MQTT_CONNECTION_CHANGED = f"{DOMAIN}_mqtt_connection_changed"
SIGNAL_HUB_LOG_UPDATED = f"{DOMAIN}_hub_log_updated"
SIGNAL_HUB_HEALTH_UPDATED = f"{DOMAIN}_hub_health_updated"
SIGNAL_EMBEDDED_UPDATED = f"{DOMAIN}_embedded_updated"
SIGNAL_OUTDOOR_UPDATED = f"{DOMAIN}_outdoor_updated"
SIGNAL_ZIGBEE_DEVICE_UPDATED = f"{DOMAIN}_zigbee_device_updated"
SIGNAL_ZIGBEE_MESH_UPDATED = f"{DOMAIN}_zigbee_mesh_updated"

# The hub publishes its vitals every ~10 s (measured). Load, RAM and CPU
# temperature move on every tick, so pushing each one would triple the state
# writes of these eight diagnostic sensors for no diagnostic gain.
HUB_HEALTH_PUSH_INTERVAL_S = 60
# The board publishes every ~6 s. A room temperature does not need that, and
# four entities writing state ten times a minute each is noise in the recorder.
EMBEDDED_PUSH_INTERVAL_S = 60

MQTT_DISCONNECTED_REPAIR_DELAY_S = 600
MQTT_STALE_THRESHOLD_S = 900
MQTT_STALE_CHECK_INTERVAL_S = 300

# Hydronic zones move slowly: give the loop a long window before calling a stall.
HEALTH_STALL_AFTER_S = 5400
HEALTH_STALL_MIN_DELTA_C = 0.3
HEALTH_STALL_MIN_GAP_C = 1.0
HEALTH_WEAK_LQI_PERCENT = 25

TELEMETRY_GITHUB_REPO = "cyrilcolinet/eurevia-regate-rsmart-integration-hass"


# The reGATE runs its own zigbee2mqtt on the default base topic, outside the
# configurable prefix. Only a network-map scan carries the routing tables.
# shortcut: base topic hardcoded, make it an option if a hub ever renames it.
Z2M_NETWORKMAP_REQUEST_TOPIC = "zigbee2mqtt/bridge/request/networkmap"
Z2M_NETWORKMAP_RESPONSE_TOPIC = "zigbee2mqtt/bridge/response/networkmap"
Z2M_NETWORKMAP_REQUEST_PAYLOAD = '{"type":"raw","routes":true}'


def topic_hub_log(prefix: str) -> str:
    return f"{prefix}/logs"


def topic_global_health(prefix: str) -> str:
    return f"{prefix}/global/health"


def topic_hvac_root(prefix: str) -> str:
    """`{prefix}/hvac` — system-wide HVAC flags, not the per-device subtree."""
    return f"{prefix}/hvac"


def diagnostic_topics(prefix: str) -> frozenset[str]:
    """Topics that say nothing about the HVAC flow still running.

    The hub's watchdog publishes its vitals every few seconds, its sensor board
    every six, and the log and the mesh answer come from elsewhere too. Letting
    any of them refresh the liveness stamp would mean the stale check can never
    fire again — the board in particular keeps talking while the HVAC subtree
    goes quiet, which is exactly the state worth reporting.
    """
    return frozenset(
        {
            topic_global_health(prefix),
            topic_hub_log(prefix),
            topic_embedded_device(prefix),
            Z2M_NETWORKMAP_RESPONSE_TOPIC,
        }
    )


def topic_zones(prefix: str) -> str:
    return f"{prefix}/zones"


def topic_info(prefix: str) -> str:
    return f"{prefix}/info"


def topic_outdoor(prefix: str) -> str:
    """`{prefix}/global/devices/5` — outdoor conditions and air quality.

    Slot 5 of the hub's `global/devices` records. Spelled out rather than
    wildcarded for the same reason as the sensor board: the other slots carry
    unrelated things, and `diagnostic_topics` matches topics exactly.
    """
    return f"{prefix}/global/devices/5"


def topic_embedded_device(prefix: str) -> str:
    """`{prefix}/embedded/devices/0` — the hub's own sensor board.

    The id is spelled out rather than subscribed with a wildcard: there is one
    board per hub, `exposes` and the zone `devices` list both name it `0`, and
    an exact topic is what `diagnostic_topics` can match.
    """
    return f"{prefix}/embedded/devices/0"


def topic_zigbee_device_states(prefix: str) -> str:
    """`{prefix}/zigbee/devices/+` — one topic per paired Zigbee device.

    The wildcard also matches the hub's own children of that namespace —
    `scan`, `whitelist`, `info` — so what arrives has to be filtered by
    `parse_zigbee_device_ieee` rather than trusted.
    """
    return f"{prefix}/zigbee/devices/+"


def parse_zigbee_device_ieee(topic: str, prefix: str) -> str | None:
    """The IEEE from `{prefix}/zigbee/devices/{ieee}`, or None.

    None for the hub's own `scan` / `whitelist` / `info` children of the same
    namespace, and for the `/set` and `/exposes` grandchildren.
    """
    from .domain.thermostat_commands import IEEE_RE

    base = f"{prefix}/zigbee/devices/"
    if not topic.startswith(base):
        return None
    tail = topic[len(base) :]
    return tail if IEEE_RE.match(tail) else None


def topic_zigbee_device_set(prefix: str, ieee: str) -> str:
    """`{prefix}/zigbee/devices/{ieee}/set` — the hub's own Zigbee passthrough."""
    return f"{prefix}/zigbee/devices/{ieee}/set"


def topic_zigbee_devices(prefix: str) -> str:
    return f"{prefix}/zigbee/devices"


def topic_hvac_devices(prefix: str) -> str:
    """Every HVAC device payload, whatever the hub firmware's layout.

    Up to 4.0 each device sat one level down (`devices/10`, `devices/101`).
    From 4.1 the units and zones moved one level deeper (`devices/units/1`,
    `devices/zones/02`) while `devices/pac` and `devices/ecs` stayed flat, so
    a `+` filter only ever delivers the system and the scheduler.
    """
    return f"{prefix}/hvac/devices/#"


def topic_hvac_set(prefix: str, hvac_device_id: str) -> str:
    return f"{prefix}/hvac/devices/{hvac_device_id}/set"


# Groups a 4.1+ hub nests its device payloads under, e.g. `devices/units/1`.
HVAC_DEVICE_GROUPS = ("units", "zones")


def parse_hvac_device_id(topic: str, prefix: str) -> str | None:
    """Extract the HVAC device id from a device state topic.

    `{prefix}/hvac/devices/10` → `"10"` (4.0 and earlier),
    `{prefix}/hvac/devices/pac` → `"pac"`, `{prefix}/hvac/devices/units/1` →
    `"units/1"` (4.1+). Command topics (`/set`) and the per-outlet
    `units/N/channels/M` settings are not device states and yield None.
    """
    base = f"{prefix}/hvac/devices/"
    if not topic.startswith(base):
        return None
    parts = topic[len(base) :].split("/")
    if not all(parts) or parts[-1] == "set":
        return None
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2 and parts[0] in HVAC_DEVICE_GROUPS:
        return f"{parts[0]}/{parts[1]}"
    return None


def hvac_unit_index(device_id: str) -> int | None:
    """Unit number of a 4.1+ terminal id (`"units/2"` → 2), else None."""
    group, _, index = device_id.partition("/")
    if group != "units" or not index.isdigit():
        return None
    return int(index)


def is_nested_hvac_id(device_id: str) -> bool:
    """True for a 4.1+ grouped id (`units/1`, `zones/02`)."""
    return "/" in device_id


def parse_hub_info(payload: Any) -> tuple[str | None, str | None, str | None]:
    """Pull (sw_version, serial, model_id) from a retained `{prefix}/info` payload.

    `versionSw` is the hub software version users see; `uid` is the stable
    hardware id (the hex suffix of the box hostname). The `serial` field is a
    `"000000"` placeholder on real units, so it is deliberately ignored.
    """
    if not isinstance(payload, dict):
        return None, None, None

    def _clean(key: str) -> str | None:
        value = payload.get(key)
        if not isinstance(value, str):
            return None
        return value.strip() or None

    return _clean("versionSw"), _clean("uid"), _clean("model")


# First hub firmware whose command topics have not been checked against a live
# box: the integration stays read-only from there until they are.
READ_ONLY_FROM_HUB_VERSION = (4, 1)


def hub_version_at_least(version: str | None, minimum: tuple[int, ...]) -> bool:
    """Compare a `versionSw` like `"4.1.5"` with a minimum; unknown is False."""
    if not version:
        return False
    parts: list[int] = []
    for chunk in version.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return bool(parts) and tuple(parts[: len(minimum)]) >= minimum
