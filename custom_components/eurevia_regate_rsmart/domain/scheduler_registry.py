"""Writable HVAC scheduler device keys (reGATE device ~30)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..lib.conversion import as_float, as_int

SCHEDULER_NUMBER_KEYS = frozenset({"Day", "Night", "Stp", "Hyst"})


@dataclass(frozen=True, slots=True)
class SchedulerNumberSpec:
    mqtt_key: str
    suffix: str
    translation_key: str
    min_value: float
    max_value: float
    step: float
    unit: str | None = None
    # The hub publishes `Day`/`Night` as `{"hour": 6, "min": 0}`, so a flat read
    # of the key yields None and a flat write would replace the object with an int.
    nested_key: str | None = None


SCHEDULER_NUMBER_SPECS: tuple[SchedulerNumberSpec, ...] = (
    SchedulerNumberSpec("Day", "day", "scheduler_day", 0, 23, 1, nested_key="hour"),
    SchedulerNumberSpec("Night", "night", "scheduler_night", 0, 23, 1, nested_key="hour"),
    # Water, not room air: a hub publishing 54 C cannot be edited on a 5-35 range.
    # The hub sends no bounds, so these are wide enough to hold what it reports.
    SchedulerNumberSpec("Stp", "setpoint", "scheduler_setpoint", 20, 80, 0.5, "°C"),
    SchedulerNumberSpec("Hyst", "hysteresis", "scheduler_hysteresis", 0, 20, 0.1, "°C"),
)


def read_scheduler_value(state: dict[str, Any], spec: SchedulerNumberSpec) -> float | None:
    """The number behind a scheduler key, flat or nested."""
    raw = (state or {}).get(spec.mqtt_key)
    if spec.nested_key is not None:
        raw = raw.get(spec.nested_key) if isinstance(raw, dict) else None
    return as_float(raw)


def scheduler_write_payload(
    state: dict[str, Any], spec: SchedulerNumberSpec, value: float
) -> dict[str, Any]:
    """Command payload for a scheduler key, keeping the parts not being edited.

    A nested key is sent back whole: dropping the minutes would silently move
    the schedule.
    """
    number: float | int = int(value) if float(value).is_integer() else float(value)
    if spec.nested_key is None:
        return {spec.mqtt_key: number}
    current = (state or {}).get(spec.mqtt_key)
    nested = dict(current) if isinstance(current, dict) else {}
    nested[spec.nested_key] = as_int(number)
    return {spec.mqtt_key: nested}


def scheduler_number_specs_for_keys(keys: frozenset[str] | set[str]) -> list[SchedulerNumberSpec]:
    return [spec for spec in SCHEDULER_NUMBER_SPECS if spec.mqtt_key in keys]
