# MQTT protocol

> **Disclaimer:** Unofficial community project — not affiliated with or endorsed by Eurevia. Maintainers are independent and do not work for Eurevia. [Full disclaimer](DISCLAIMER.md)

Technical reference for the reGATE local MQTT API used by this integration.

## Broker

| Setting | Default | Notes |
|---------|---------|-------|
| Host | reGATE LAN IP | Often `gatexway` in ARP / DHCP |
| Port | `1883` | Plain MQTT (no TLS in current integration) |
| Prefix | `local` | Configurable in HA config flow |

## Topics

| Topic | Direction | Content |
|-------|-----------|---------|
| `{prefix}/zones` | Subscribe | JSON array of climatic zones |
| `{prefix}/zigbee/devices` | Subscribe | Zigbee inventory (thermostat filter) |
| `{prefix}/hvac/devices/+` | Subscribe | HVAC device state (retained) |
| `{prefix}/hvac/devices/{id}/set` | Publish | Commands (mode, setpoint, boost, purifier) |
| `{prefix}/info` | Subscribe | Hub firmware, serial and model |
| `{prefix}/hvac` | Subscribe | System-wide HVAC flags (`Seasons`, `Global_Alarm`) |
| `{prefix}/global/health` | Subscribe | Hub vitals: uptime, load, RAM, storage, restart counters |
| `{prefix}/logs` | Subscribe | Tail of the hub's syslog (`{prefix}/logs/config` sets the line count) |
| `zigbee2mqtt/bridge/request/networkmap` | Publish | Asks the hub's own zigbee2mqtt for the routing tables |
| `zigbee2mqtt/bridge/response/networkmap` | Subscribe | The mesh answer (nodes, links, LQI) |

The `zigbee2mqtt/…` pair is the hub's internal zigbee2mqtt and sits outside the configurable prefix.

Payloads are JSON objects, except `{prefix}/logs`, which is raw syslog text. HVAC state topics use a numeric or string device id as the final segment.

## Device role detection

Roles are inferred from keys present in each `{prefix}/hvac/devices/{id}` payload ([`domain/capabilities.py`](../custom_components/eurevia_regate_rsmart/domain/capabilities.py)):

| Role | Signature keys |
|------|----------------|
| Thermostat | `Mode`, `Stp_Comf`, `Tmp`, valid `Th_ID` |
| Terminal | `Water_Temp`, `Air_Temp`, `Valve_Cmd`, `Assembly`, `Fan_Speed`, … |
| Purifier | `P_Mode` |
| Actuator | `Pos_Min`, `Window` |
| System | `Heating_Mode`, `PAC` |
| Scheduler | `Day`, `Night`, `Stp` |

A device may match multiple roles. The integration picks command/read IDs for terminal, purifier and thermostats at discovery time.

## Command examples

Set comfort 21.5 °C on zone HVAC device `102`:

```json
{"Mode": 1, "Stp_Comf": 21.5}
```

Global boost:

```json
{"Boost": true}
```

Air purifier preset (values depend on reGATE firmware):

```json
{"P_Mode": 2}
```

Mode integers and preset mapping: [`domain/mapping.py`](../custom_components/eurevia_regate_rsmart/domain/mapping.py).

## Live debugging

From a machine on the same LAN:

```bash
mosquitto_sub -h <regate-ip> -t 'local/#' -v
```

Or capture payloads into [`tests/fixtures/regate_snapshot.json`](../tests/fixtures/regate_snapshot.json) for offline E2E tests ([DEVELOPMENT.md](DEVELOPMENT.md)).

## Related docs

| Document | Content |
|----------|---------|
| [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) | HA entities per device type |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Tests and CI |
