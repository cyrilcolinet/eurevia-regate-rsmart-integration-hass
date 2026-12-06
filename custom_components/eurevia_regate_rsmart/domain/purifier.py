"""Air purifier modes, and the speed slider's mapping onto them."""

from __future__ import annotations

from enum import IntEnum


class PMode(IntEnum):
    AUTO = 0
    MINI = 1
    MOYEN = 2
    MAXI = 3


def pmode_for_percentage(percentage: int) -> PMode | None:
    """The mode a slider position asks for, or None for off.

    Home Assistant sends 0 when the slider reaches the bottom, and its fan
    contract makes that the same request as turning the entity off. Folding 0
    into the lowest band instead would speed the purifier up to answer a
    request to stop it.
    """
    if percentage <= 0:
        return None
    if percentage <= 33:
        return PMode.MINI
    if percentage <= 66:
        return PMode.MOYEN
    return PMode.MAXI
