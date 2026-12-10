"""Aggregate zone HVAC actions for global climate."""

from __future__ import annotations

from typing import Any

from .setpoints import resolve_zone_hvac_action
from .thermostat_health import active_demand_direction


def aggregate_zone_hvac_action(states: list[dict[str, Any]], *, cooling_active: bool) -> str:
    """Global action from zone states. Heat/cool is a single installation axis (system mode)."""
    for state in states:
        if state and resolve_zone_hvac_action(state, cooling_active=cooling_active) != "off":
            return "cool" if cooling_active else "heat"
    return "off"


def resolve_zone_hvac_activity(state: dict[str, Any], *, cooling_active: bool) -> str:
    """What the zone is doing now, not what it is set to.

    `Mode` only says the zone is enabled, so it cannot separate a satisfied zone
    from one being heated. `Demand`, minus everything that legitimately blocks
    the terminal, is what does.
    """
    if resolve_zone_hvac_action(state, cooling_active=cooling_active) == "off":
        return "off"
    direction = active_demand_direction(state, cooling_active=cooling_active)
    if direction == "heat":
        return "heating"
    if direction == "cool":
        return "cooling"
    return "idle"


def aggregate_zone_hvac_activity(states: list[dict[str, Any]], *, cooling_active: bool) -> str:
    """Global activity: the installation works as soon as one zone is served."""
    activities = [
        resolve_zone_hvac_activity(state, cooling_active=cooling_active)
        for state in states
        if state
    ]
    for busy in ("heating", "cooling"):
        if busy in activities:
            return busy
    return "idle" if "idle" in activities else "off"
