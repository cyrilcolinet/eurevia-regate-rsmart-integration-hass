"""Per-zone thermostat health checks (pure logic, no HA imports).

The reGATE logs `Perte de communication (Mode dégradé actif)` when a thermostat
stops answering, and `Com_Th` ("com thermostat") is the only comm field in the
HVAC payload — so degraded mode is read from it, not from a field of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from ..lib.conversion import as_bool, as_float, as_int
from .setpoints import MODE_OFF, read_active_setpoint

CHECK_COMM_LOST = "comm_lost"
CHECK_BATTERY_LOW = "battery_low"
CHECK_LINK_WEAK = "link_weak"
CHECK_NOT_AUTHORIZED = "not_authorized"
CHECK_NO_TEMP_MOVE = "no_temp_move"

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"

# Only known-bad labels count: an unknown label must not become a standing warning.
LOW_BATTERY_STATES = frozenset({"low", "faible", "bad", "critical", "empty", "vide", "dead"})

# Far finer than the 0.1 K the hub reports, coarse enough to absorb float error.
_DECIMALS = 3

WINDOW_OPEN_VALUES = frozenset({"open", "ouvert", "ouverte"})


@dataclass(frozen=True, slots=True)
class HealthFinding:
    zone_key: str
    check: str
    severity: str
    placeholders: dict[str, str]

    @property
    def translation_key(self) -> str:
        return f"zone_{self.check}"


@dataclass(frozen=True, slots=True)
class TempTrendSample:
    """First reading of the current uninterrupted demand window."""

    direction: str
    since: datetime
    temperature: float
    # Furthest reading towards the setpoint so far: a zone that rose then fell back
    # (window opened, sun gone) has proven its terminal works.
    best: float | None = None


def active_demand_direction(state: dict[str, Any], *, cooling_active: bool) -> str | None:
    """ "heat"/"cool" while the zone is calling AND allowed to run, else None.

    Anything that legitimately stops the terminal from answering the call —
    window open, authorization withdrawn, comm lost — must not be reported as a
    stalled temperature. The heat/cool axis is installation-wide, from the system
    device's mode, not something a zone picks for itself.
    """
    if as_bool(state.get("Com_Th")) is False:
        return None
    if as_bool(state.get("Demand")) is not True:
        return None
    mode = as_int(state.get("Mode"))
    if mode is None or mode == MODE_OFF:
        return None
    window = state.get("Window")
    if as_bool(window) is True or str(window or "").strip().lower() in WINDOW_OPEN_VALUES:
        return None
    for key in ("Authorized", "Water_Auth", "Operating_Auth"):
        if as_bool(state.get(key)) is False:
            return None
    return "cool" if cooling_active else "heat"


def _battery_low(state: dict[str, Any]) -> bool:
    if as_bool(state.get("Battery_low")) is True:
        return True
    return str(state.get("Battery") or "").strip().lower() in LOW_BATTERY_STATES


def remaining_gap(state: dict[str, Any], *, cooling: bool) -> float | None:
    """How far the zone still is from the setpoint in force, on its own axis.

    Rounded here and nowhere else: the hub publishes 0.1 K steps, and
    subtracting two of them lands up to ~3e-15 off the exact decimal, enough to
    flip a threshold. Two copies of this arithmetic would disagree at exactly
    `min_gap_c`.
    """
    temperature = as_float(state.get("Tmp"))
    setpoint = read_active_setpoint(state, cooling_active=cooling)
    if temperature is None or setpoint is None:
        return None
    gap = temperature - setpoint if cooling else setpoint - temperature
    return round(gap, _DECIMALS)


def track_temp_trend(
    state: dict[str, Any],
    previous: TempTrendSample | None,
    *,
    now: datetime,
    cooling_active: bool,
    min_gap_c: float,
) -> TempTrendSample | None:
    """Carry the demand-window sample forward, or restart it.

    The clock runs only while the zone is calling AND still has real ground to
    cover. A zone hovering at its setpoint accumulates nothing, so switching to
    eco or reduced — where the zone sits at or near the lower setpoint — drops
    the window instead of carrying hours earned under the comfort setpoint into
    a comparison against a different target. `Mode` is what decides which
    setpoint is in force; `read_active_setpoint` reads it.
    """
    direction = active_demand_direction(state, cooling_active=cooling_active)
    if direction is None:
        return None
    temperature = as_float(state.get("Tmp"))
    if temperature is None:
        return None
    gap = remaining_gap(state, cooling=direction == "cool")
    if gap is None or gap < min_gap_c:
        return None
    if previous is not None and previous.direction == direction:
        known = previous.temperature if previous.best is None else previous.best
        best = min(known, temperature) if direction == "cool" else max(known, temperature)
        return previous if best == known else replace(previous, best=best)
    return TempTrendSample(direction=direction, since=now, temperature=temperature)


def _no_temp_move_finding(
    zone_key: str,
    zone_name: str,
    state: dict[str, Any],
    sample: TempTrendSample | None,
    *,
    now: datetime,
    stall_after_s: float,
    min_delta_c: float,
    min_gap_c: float,
) -> HealthFinding | None:
    if sample is None:
        return None
    elapsed = (now - sample.since).total_seconds()
    if elapsed < stall_after_s:
        return None
    cooling = sample.direction == "cool"
    temperature = as_float(state.get("Tmp"))
    setpoint = read_active_setpoint(state, cooling_active=cooling)
    if temperature is None or setpoint is None:
        return None
    # A zone already at — or past — its setpoint has nothing left to prove; only a
    # real remaining gap, on the side it is working towards, makes a flat
    # temperature a fault.
    gap = remaining_gap(state, cooling=cooling)
    if gap is None or gap < min_gap_c:
        return None
    reached = temperature if sample.best is None else sample.best
    reached = min(reached, temperature) if cooling else max(reached, temperature)
    moved = reached - sample.temperature
    if cooling:
        moved = -moved
    # Rounded for the same reason as the gap: 18.9 - 18.6 is 0.29999999999999716,
    # so a zone that rose by exactly min_delta_c stayed reported as stalled,
    # while 18.0 - 18.3 cleared. Same rise, opposite verdict.
    if round(moved, _DECIMALS) >= min_delta_c:
        return None
    return HealthFinding(
        zone_key=zone_key,
        check=CHECK_NO_TEMP_MOVE,
        severity=SEVERITY_WARNING,
        placeholders={
            "zone": zone_name,
            "minutes": str(int(elapsed // 60)),
            "setpoint": f"{setpoint:.1f}",
            "start_temp": f"{sample.temperature:.1f}",
            "temp": f"{temperature:.1f}",
        },
    )


def evaluate_zone_health(
    zone_key: str,
    zone_name: str,
    state: dict[str, Any],
    sample: TempTrendSample | None,
    *,
    now: datetime,
    stall_after_s: float,
    min_delta_c: float,
    min_gap_c: float,
    weak_lqi_percent: int,
    cooling_active: bool,
) -> list[HealthFinding]:
    """Findings for one zone; `sample` is the tracked demand window, if any."""
    findings: list[HealthFinding] = []
    base = {"zone": zone_name}

    if as_bool(state.get("Com_Th")) is False:
        findings.append(HealthFinding(zone_key, CHECK_COMM_LOST, SEVERITY_ERROR, dict(base)))
    elif as_bool(state.get("Authorized")) is False:
        # Reported only when comm is alive: a mute thermostat is always unauthorized.
        findings.append(HealthFinding(zone_key, CHECK_NOT_AUTHORIZED, SEVERITY_WARNING, dict(base)))

    if _battery_low(state):
        findings.append(
            HealthFinding(
                zone_key,
                CHECK_BATTERY_LOW,
                SEVERITY_WARNING,
                {**base, "battery": str(state.get("Battery") or "low")},
            )
        )

    lqi_percent = as_int(state.get("LQI_percent"))
    if lqi_percent is not None and lqi_percent < weak_lqi_percent:
        findings.append(
            HealthFinding(
                zone_key,
                CHECK_LINK_WEAK,
                SEVERITY_WARNING,
                {**base, "lqi": str(lqi_percent)},
            )
        )

    stalled = _no_temp_move_finding(
        zone_key,
        zone_name,
        state,
        sample,
        now=now,
        stall_after_s=stall_after_s,
        min_delta_c=min_delta_c,
        min_gap_c=min_gap_c,
    )
    if stalled:
        findings.append(stalled)

    return findings


def evaluate_health(
    zone_state: dict[str, dict[str, Any]],
    zone_cfg: dict[str, dict[str, Any]],
    samples: dict[str, TempTrendSample],
    *,
    now: datetime,
    stall_after_s: float,
    min_delta_c: float,
    min_gap_c: float,
    weak_lqi_percent: int,
    cooling_active: bool,
) -> tuple[list[HealthFinding], dict[str, TempTrendSample]]:
    """Findings for every known zone, plus the refreshed trend samples."""
    findings: list[HealthFinding] = []
    next_samples: dict[str, TempTrendSample] = {}
    for zone_key, state in zone_state.items():
        if not state:
            continue
        sample = track_temp_trend(
            state,
            samples.get(zone_key),
            now=now,
            cooling_active=cooling_active,
            min_gap_c=min_gap_c,
        )
        if sample is not None:
            next_samples[zone_key] = sample
        zone_name = str((zone_cfg.get(zone_key) or {}).get("name") or zone_key)
        findings.extend(
            evaluate_zone_health(
                zone_key,
                zone_name,
                state,
                sample,
                now=now,
                stall_after_s=stall_after_s,
                min_delta_c=min_delta_c,
                min_gap_c=min_gap_c,
                weak_lqi_percent=weak_lqi_percent,
                cooling_active=cooling_active,
            )
        )
    return findings, next_samples


def zigbee_inventory(zigbee_raw: Any) -> dict[str, Any]:
    """Router/end-device census from `{prefix}/zigbee/devices`, for diagnostics.

    A reGATE mesh with no router has every thermostat talking straight to the
    coordinator; a router is the repeater the installer added. IEEE addresses are
    left out: diagnostics get pasted into issues, and `REDACT` already hides them.
    """
    devices: list[dict[str, Any]] = []
    if isinstance(zigbee_raw, list):
        for device in zigbee_raw:
            if not isinstance(device, dict):
                continue
            info = device.get("deviceInfo") or {}
            definition = info.get("definition") or {}
            devices.append(
                {
                    "type": info.get("type"),
                    "model": definition.get("model") if isinstance(definition, dict) else None,
                    "vendor": definition.get("vendor") if isinstance(definition, dict) else None,
                    "network_address": info.get("network_address"),
                    "interview_completed": info.get("interview_completed"),
                }
            )
    routers = [device for device in devices if device["type"] == "Router"]
    return {
        "device_count": len(devices),
        "router_count": len(routers),
        "has_repeater": bool(routers),
        "devices": devices,
    }
