#!/usr/bin/env python3
"""Print the Zigbee mesh of a reGATE hub: who repeats for whom, and how well.

The reGATE publishes its device inventory on `{prefix}/zigbee/devices`, but the
routing table only exists inside the zigbee2mqtt it runs internally — so the
mesh comes from a one-shot `zigbee2mqtt/bridge/request/networkmap` scan. That
scan polls every router, takes up to a minute, and is why the integration does
not run it on a timer.

    python scripts/zigbee_mesh.py 10.42.40.180
    python scripts/zigbee_mesh.py 10.42.40.180 --dot | dot -Tpng -o mesh.png

Needs mosquitto_sub / mosquitto_pub on PATH.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime

RESPONSE_TOPIC = "zigbee2mqtt/bridge/response/networkmap"
REQUEST_TOPIC = "zigbee2mqtt/bridge/request/networkmap"

# Zigbee neighbour-table relationships, as zigbee2mqtt reports them.
RELATIONSHIP = {0: "child", 1: "parent", 2: "sibling", 3: "none", 4: "previous-child"}


def request_networkmap(host: str, port: int, timeout: int) -> dict:
    """Fire the scan and return the single response payload."""
    listener = subprocess.Popen(
        [
            "mosquitto_sub",
            "-h",
            host,
            "-p",
            str(port),
            "-t",
            RESPONSE_TOPIC,
            "-C",
            "1",
            "-W",
            str(timeout),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    subprocess.run(
        [
            "mosquitto_pub",
            "-h",
            host,
            "-p",
            str(port),
            "-t",
            REQUEST_TOPIC,
            "-m",
            '{"type":"raw","routes":true}',
        ],
        check=True,
        capture_output=True,
    )
    out, err = listener.communicate(timeout=timeout + 10)
    if not out.strip():
        raise SystemExit(f"no networkmap response within {timeout}s ({err.strip() or 'no error'})")
    return json.loads(out.strip().splitlines()[-1])


def _label(node: dict) -> str:
    definition = node.get("definition") or {}
    model = definition.get("model") or node.get("modelID") or "unknown model"
    vendor = definition.get("vendor") or node.get("manufacturerName") or "?"
    return f"{vendor} {model}"


def _last_seen(node: dict) -> str:
    stamp = node.get("lastSeen")
    if not stamp:
        return "never"
    seen = datetime.fromtimestamp(stamp / 1000, UTC)
    days = (datetime.now(UTC) - seen).days
    return f"{seen:%Y-%m-%d %H:%M} ({days}d ago)"


def print_tree(value: dict) -> None:
    nodes = {node["ieeeAddr"]: node for node in value["nodes"]}
    # A device's parent is the neighbour it calls "parent" (relationship 1); the
    # routers' own uplinks come from their sibling/child links to the coordinator.
    parent_of: dict[str, tuple[str, int]] = {}
    for link in value["links"]:
        source, target = link["sourceIeeeAddr"], link["targetIeeeAddr"]
        if link["relationship"] == 1 or nodes.get(target, {}).get("type") == "Coordinator":
            parent_of.setdefault(source, (target, link["lqi"]))

    children: dict[str, list[str]] = {}
    for child, (parent, _lqi) in parent_of.items():
        children.setdefault(parent, []).append(child)

    roots = [ieee for ieee, node in nodes.items() if node.get("type") == "Coordinator"]
    seen: set[str] = set()

    def walk(ieee: str, depth: int) -> None:
        if ieee in seen:
            return
        seen.add(ieee)
        node = nodes.get(ieee, {"ieeeAddr": ieee, "type": "Unknown"})
        lqi = parent_of.get(ieee, (None, None))[1]
        bits = [f"{'  ' * depth}{'└─ ' if depth else ''}{ieee}", f"[{node.get('type')}]"]
        if lqi is not None:
            bits.append(f"lqi={lqi}")
        bits.append(_label(node))
        if node.get("failed"):
            bits.append(f"FAILED={','.join(node['failed'])}")
        bits.append(f"last seen {_last_seen(node)}")
        print("  ".join(bits))
        for child in sorted(children.get(ieee, [])):
            walk(child, depth + 1)

    print("# Mesh")
    for root in roots:
        walk(root, 0)
    for ieee in sorted(set(nodes) - seen):
        walk(ieee, 0)

    routers = [n for n in nodes.values() if n.get("type") == "Router"]
    print(f"\n# {len(nodes)} devices, {len(routers)} repeater(s)")
    if not routers:
        print("No router: every device talks straight to the coordinator.")
    for router in routers:
        kids = children.get(router["ieeeAddr"], [])
        print(
            f"{router['ieeeAddr']} repeats for {len(kids)} device(s): {', '.join(kids) or 'none'}"
        )
        if kids:
            print("  single point of failure for those devices — unplug it and they drop")

    print("\n# Links")
    for link in value["links"]:
        rel = RELATIONSHIP.get(link["relationship"], link["relationship"])
        routes = ", ".join(
            f"{route['destinationAddress']} via {route['nextHop']} ({route['status']})"
            for route in link.get("routes") or []
        )
        line = f"{link['sourceIeeeAddr']} -> {link['targetIeeeAddr']}  lqi={link['lqi']}  {rel}"
        print(f"{line}  routes[{routes}]" if routes else line)


def print_dot(value: dict) -> None:
    fill = {"Coordinator": "#e04e5d", "Router": "#4ea3e0", "EndDevice": "#fff8ce"}
    print("digraph zigbee {\n  rankdir=TB;\n  node [shape=box style=filled];")
    for node in value["nodes"]:
        kind = node.get("type", "Unknown")
        print(
            f'  "{node["ieeeAddr"]}" [label="{node["ieeeAddr"]}\\n{_label(node)}\\n{kind}" '
            f'fillcolor="{fill.get(kind, "#dddddd")}"];'
        )
    for link in value["links"]:
        print(
            f'  "{link["sourceIeeeAddr"]}" -> "{link["targetIeeeAddr"]}" [label="{link["lqi"]}"];'
        )
    print("}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host", help="reGATE MQTT host")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--timeout", type=int, default=90, help="seconds to wait for the scan")
    parser.add_argument("--dot", action="store_true", help="emit Graphviz instead of text")
    parser.add_argument("--json", action="store_true", help="emit the raw scan payload")
    args = parser.parse_args(argv)

    response = request_networkmap(args.host, args.port, args.timeout)
    value = (response.get("data") or {}).get("value")
    if not value:
        raise SystemExit(f"unexpected networkmap response: {json.dumps(response)[:400]}")

    if args.json:
        print(json.dumps(value, indent=2))
    elif args.dot:
        print_dot(value)
    else:
        print_tree(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
