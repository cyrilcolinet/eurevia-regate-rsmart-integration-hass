"""Which zones are being blown into, from the terminal's outlet commands."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..lib.conversion import as_bool, as_int

UNIT_CHANNEL_KEY = "U{}_Channels"
MAX_UNITS = 5


def _mask_open(mask: int, command: list[Any]) -> bool:
    return any(
        as_bool(command[bit]) is True
        for bit in range(mask.bit_length())
        if mask >> bit & 1 and bit < len(command)
    )


def zone_unit_masks(zone_state: dict[str, Any]) -> dict[int, int]:
    """Per-unit outlet masks of a 4.1+ zone (`U2_Channels: 8` → {2: 8})."""
    out: dict[int, int] = {}
    for unit in range(1, MAX_UNITS + 1):
        mask = as_int(zone_state.get(UNIT_CHANNEL_KEY.format(unit)))
        if mask:
            out[unit] = mask
    return out


def zone_damper_open(
    zone_state: dict[str, Any],
    terminal_states: Iterable[dict[str, Any]],
    terminals_by_unit: dict[int, dict[str, Any]] | None = None,
) -> bool | None:
    """True when at least one outlet serving the zone is commanded open.

    From hub 4.1 a zone says which outlets of which unit serve it
    (`U1_Channels` … `U5_Channels`, same bitmask) and each mask is checked
    against that unit's own `Channels_Cmd`. Older hubs give a single
    `Channels` mask, handled below.

    A zone's `Channels` is a bitmask of the terminal outlets it is ducted to
    (bit 0 = outlet 1), and a terminal's `Channels_Cmd` lists each outlet's
    open command. None when the zone has no outlet or no terminal reports one.
    """
    unit_masks = zone_unit_masks(zone_state)
    if unit_masks:
        known = [
            (mask, (terminals_by_unit or {}).get(unit, {}).get("Channels_Cmd"))
            for unit, mask in unit_masks.items()
        ]
        known = [(mask, cmd) for mask, cmd in known if isinstance(cmd, list)]
        if not known:
            return None
        return any(_mask_open(mask, cmd) for mask, cmd in known)

    mask = as_int(zone_state.get("Channels"))
    if not mask:
        return None
    # shortcut: a hub with several terminals is assumed to share outlet numbering,
    # so their commands are OR-ed; split per terminal once such an install is captured.
    commands = [
        s["Channels_Cmd"] for s in terminal_states if isinstance(s.get("Channels_Cmd"), list)
    ]
    if not commands:
        return None
    return any(_mask_open(mask, cmd) for cmd in commands)
