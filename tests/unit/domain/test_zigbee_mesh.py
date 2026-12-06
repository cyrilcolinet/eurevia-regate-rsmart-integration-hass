"""Tests for the zigbee2mqtt network-map reader."""

from __future__ import annotations

from eurevia_regate_rsmart.domain.zigbee_mesh import parse_networkmap, zone_mesh_links

COORDINATOR = "0x00124b002f2f498e"
ROUTER = "0x60b763fffe374438"
THERMOSTAT = "0x00124b002bcb497b"
GHOST = "0x00124b002bcb4846"

# Shaped on a real reGATE scan: both thermostats hang off one repeater.
RESPONSE = {
    "status": "ok",
    "data": {
        "type": "raw",
        "routes": True,
        "value": {
            "nodes": [
                {"ieeeAddr": COORDINATOR, "type": "Coordinator", "definition": None},
                {
                    "ieeeAddr": ROUTER,
                    "type": "Router",
                    "definition": {"model": "ZGA002", "vendor": "Aeotec"},
                },
                {
                    "ieeeAddr": THERMOSTAT,
                    "type": "EndDevice",
                    "definition": {"model": "THERMOSTAT", "vendor": "Eurevia"},
                },
                {"ieeeAddr": GHOST, "type": "Unknown", "failed": ["lqi", "routingTable"]},
            ],
            "links": [
                {
                    "sourceIeeeAddr": ROUTER,
                    "targetIeeeAddr": COORDINATOR,
                    "lqi": 68,
                    "relationship": 2,
                },
                {
                    "sourceIeeeAddr": COORDINATOR,
                    "targetIeeeAddr": ROUTER,
                    "lqi": 90,
                    "relationship": 0,
                },
                {
                    "sourceIeeeAddr": THERMOSTAT,
                    "targetIeeeAddr": ROUTER,
                    "lqi": 170,
                    "relationship": 1,
                },
            ],
        },
    },
}

ZONE_CFG = {
    "sejour": {"name": "Séjour", "devices": ["0"]},
    "chambre_noupys": {"name": "Chambre Noupys", "devices": [THERMOSTAT]},
}


def test_parses_nodes_parents_and_router_count():
    snapshot = parse_networkmap(RESPONSE)
    nodes = snapshot.by_ieee()
    assert snapshot.router_count == 1
    assert len(snapshot.nodes) == 4

    assert nodes[THERMOSTAT].parent_ieee == ROUTER
    assert nodes[THERMOSTAT].parent_lqi == 170
    assert nodes[ROUTER].parent_ieee == COORDINATOR
    assert nodes[ROUTER].parent_lqi == 68
    # The coordinator's own link to the router must not make it someone's child.
    assert nodes[COORDINATOR].parent_ieee is None
    assert nodes[GHOST].unreachable is True
    assert nodes[THERMOSTAT].unreachable is False


def test_node_labels_name_the_hardware():
    nodes = parse_networkmap(RESPONSE).by_ieee()
    assert nodes[ROUTER].label == "Aeotec ZGA002"
    assert nodes[COORDINATOR].label == "Coordinator"
    assert nodes[GHOST].label == "Unknown"


def test_non_map_payloads_are_rejected():
    assert parse_networkmap(None) is None
    assert parse_networkmap({"status": "error"}) is None
    assert parse_networkmap({"data": {"value": {"nodes": "nope"}}}) is None
    assert parse_networkmap("a string") is None


def test_zone_links_skip_the_wired_thermostat():
    links = zone_mesh_links(parse_networkmap(RESPONSE), ZONE_CFG)
    assert links == {
        "Chambre Noupys": {"parent": "Aeotec ZGA002", "parent_lqi": 170, "unreachable": False}
    }
    assert zone_mesh_links(None, ZONE_CFG) == {}
