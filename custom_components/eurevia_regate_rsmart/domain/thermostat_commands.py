"""Commands addressed to a reSENS thermostat (pure logic, no HA imports).

Up to hub 4.0 they go to `{prefix}/zigbee/devices/{ieee}/set`, the hub's own
passthrough. Hub 4.1 ignores that topic, so they go to `zigbee2mqtt/{ieee}/set`
instead. See `docs/MQTT.md`.
"""

from __future__ import annotations

import re
from typing import Any

from .mapping import normalize_th_id

# The hub addresses a thermostat by its Zigbee IEEE, and an empty slot carries
# the literal "Th_ID". A zone carrying "0" has no radio of its own: it is read
# from the hub's own embedded sensor, published on `{prefix}/embedded/devices/0`
# — the `deviceId` the zone's `devices` list names. `Th_Type` says which it is
# (0 embedded, 1 reSENS); the IEEE is what makes a zone addressable either way.
IEEE_RE = re.compile(r"^0x[0-9a-f]{16}$", re.IGNORECASE)

# The converter declares these as enums of a single string ("reset", "calib"),
# but the tablet sends the boolean for both, so that is what the firmware acts
# on. Captured off the wire; "reset" and "calib" are the plausible-looking
# guesses the exposes invite.
#
# A reboot keeps the thermostat's configuration. A calibration was acknowledged
# but changed no published value, so what it does is not established here.
REBOOT_PAYLOAD: dict[str, Any] = {"eurevia_status_reset": True}
CALIBRATE_PAYLOAD: dict[str, Any] = {"eurevia_calib_but": True}


def thermostat_ieee(zone_state: dict[str, Any]) -> str | None:
    """The zone thermostat's IEEE, or None when it has no addressable radio."""
    th_id = normalize_th_id((zone_state or {}).get("Th_ID"))
    return th_id if IEEE_RE.match(th_id) else None
