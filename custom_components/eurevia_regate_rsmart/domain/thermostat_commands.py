"""Commands addressed to a reSENS thermostat (pure logic, no HA imports).

The reGATE mirrors its internal zigbee2mqtt on `{prefix}/zigbee/devices/{ieee}`
and accepts writes on the `/set` child, so a thermostat can be reached without
talking to zigbee2mqtt directly. Captured from the hub's own tablet, which
publishes to that topic and to `zigbee2mqtt/{ieee}/set` at the same time.
"""

from __future__ import annotations

import re
from typing import Any

from .mapping import normalize_th_id

# The hub addresses a thermostat by its Zigbee IEEE. A zone whose thermostat was
# never interviewed carries "0", and an empty slot the literal "Th_ID".
_IEEE_RE = re.compile(r"^0x[0-9a-f]{16}$", re.IGNORECASE)

# The converter declares `eurevia_status_reset` as an enum of ["reset"], but the
# tablet sends the boolean, so that is what the firmware actually acts on. It
# reboots the thermostat and keeps its configuration.
REBOOT_PAYLOAD: dict[str, Any] = {"eurevia_status_reset": True}


def thermostat_ieee(zone_state: dict[str, Any]) -> str | None:
    """The zone thermostat's IEEE, or None when it has no addressable radio."""
    th_id = normalize_th_id((zone_state or {}).get("Th_ID"))
    return th_id if _IEEE_RE.match(th_id) else None
