"""Read a zigbee2mqtt network map into per-thermostat parent links (pure logic).

The reGATE's `{prefix}/zigbee/devices` inventory says which devices exist, but
not which repeater each thermostat hangs off — only a network-map scan carries
the routing tables. The `linkquality` the hub reports per device is measured at
the coordinator, so for a thermostat behind a repeater it describes the last hop
of the path, not the thermostat's own radio link.

Every `lqi` here is read from the neighbour table of the link's `source`, so a
thermostat's `parent_lqi` is how well its parent hears it — no reading is taken
by the thermostat itself, which is a sleepy end device and answers no queries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..lib.conversion import as_int

RELATIONSHIP_PARENT = 1
COORDINATOR = "Coordinator"
ROUTER = "Router"


@dataclass(frozen=True, slots=True)
class MeshNode:
    ieee: str
    kind: str
    model: str | None = None
    vendor: str | None = None
    parent_ieee: str | None = None
    parent_lqi: int | None = None
    unreachable: bool = False

    @property
    def label(self) -> str:
        if self.kind == COORDINATOR:
            return COORDINATOR
        name = " ".join(part for part in (self.vendor, self.model) if part)
        return name or self.kind


@dataclass(frozen=True, slots=True)
class MeshSnapshot:
    nodes: tuple[MeshNode, ...]

    @property
    def router_count(self) -> int:
        return sum(1 for node in self.nodes if node.kind == ROUTER)

    def by_ieee(self) -> dict[str, MeshNode]:
        return {node.ieee: node for node in self.nodes}


def parse_networkmap(payload: Any) -> MeshSnapshot | None:
    """Read `zigbee2mqtt/bridge/response/networkmap`; None when it is not a map."""
    value = ((payload or {}).get("data") or {}).get("value") if isinstance(payload, dict) else None
    if not isinstance(value, dict):
        return None
    raw_nodes = value.get("nodes")
    if not isinstance(raw_nodes, list):
        return None

    # A node's parent is the neighbour its own table calls "parent"; a router's
    # uplink only shows as a link towards the coordinator.
    coordinators = {
        node.get("ieeeAddr")
        for node in raw_nodes
        if isinstance(node, dict) and node.get("type") == COORDINATOR
    }
    parents: dict[str, tuple[str, int | None]] = {}
    for link in value.get("links") or []:
        if not isinstance(link, dict):
            continue
        source, target = link.get("sourceIeeeAddr"), link.get("targetIeeeAddr")
        if not source or not target or source in coordinators:
            continue
        if link.get("relationship") == RELATIONSHIP_PARENT or target in coordinators:
            parents.setdefault(str(source), (str(target), as_int(link.get("lqi"))))

    nodes: list[MeshNode] = []
    for node in raw_nodes:
        if not isinstance(node, dict) or not node.get("ieeeAddr"):
            continue
        ieee = str(node["ieeeAddr"])
        definition = node.get("definition") or {}
        parent, lqi = parents.get(ieee, (None, None))
        nodes.append(
            MeshNode(
                ieee=ieee,
                kind=str(node.get("type") or "Unknown"),
                model=definition.get("model") if isinstance(definition, dict) else None,
                vendor=definition.get("vendor") if isinstance(definition, dict) else None,
                parent_ieee=parent,
                parent_lqi=lqi,
                unreachable=bool(node.get("failed")),
            )
        )
    return MeshSnapshot(nodes=tuple(nodes))


def zone_mesh_links(
    snapshot: MeshSnapshot | None,
    zone_cfg: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Zone name → its thermostat's parent link. Wired thermostats are left out."""
    if snapshot is None:
        return {}
    nodes = snapshot.by_ieee()
    out: dict[str, dict[str, Any]] = {}
    for zone_key, cfg in zone_cfg.items():
        name = str(cfg.get("name") or zone_key)
        for device in cfg.get("devices") or []:
            node = nodes.get(str(device))
            if node is None or node.kind == COORDINATOR:
                continue
            parent = nodes.get(node.parent_ieee or "")
            out[name] = {
                "parent": parent.label if parent else None,
                "parent_lqi": node.parent_lqi,
                "unreachable": node.unreachable,
            }
            break
    return out
