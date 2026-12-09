"""Which zones are being blown into, from the terminal's outlet commands."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..lib.conversion import as_bool, as_int


def zone_damper_open(
    zone_state: dict[str, Any], terminal_states: Iterable[dict[str, Any]]
) -> bool | None:
    """True when at least one outlet serving the zone is commanded open.

    A zone's `Channels` is a bitmask of the terminal outlets it is ducted to
    (bit 0 = outlet 1), and a terminal's `Channels_Cmd` lists each outlet's
    open command. None when the zone has no outlet or no terminal reports one.
    """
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
    return any(
        as_bool(cmd[bit]) is True
        for cmd in commands
        for bit in range(mask.bit_length())
        if mask >> bit & 1 and bit < len(cmd)
    )
