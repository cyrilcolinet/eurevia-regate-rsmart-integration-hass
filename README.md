<p align="center">
  <img src="https://raw.githubusercontent.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/main/custom_components/eurevia_regate_rsmart/brand/icon.png" alt="Eurevia" width="128" height="128">
</p>

<h1 align="center">Eurevia reGATE (rSmart) for Home Assistant</h1>

<p align="center">
  <strong>Local MQTT integration for the Eurevia reGATE hub</strong><br>
  Multi-zone heating, air purifier and terminal diagnostics — directly from your reGATE broker.
</p>

<p align="center">
  <a href="https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/actions/workflows/ci.yml"><img src="https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/cyrilcolinet/eurevia-regate-rsmart-integration-hass" alt="License MIT"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-2025.1+-41BDF5?logo=home-assistant&logoColor=white" alt="Home Assistant 2025.1+"></a>
  <a href="https://hacs.xyz/"><img src="https://img.shields.io/badge/HACS-Default-41BDF5.svg" alt="HACS Default"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=cyrilcolinet&repository=eurevia-regate-rsmart-integration-hass&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS">
  </a>
</p>

<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="docs/SUPPORTED_DEVICES.md">Devices</a> ·
  <a href="docs/ROADMAP.md">Roadmap</a> ·
  <a href="https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/releases">Releases</a> ·
  <a href="https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/issues/new?template=bug.yml">Bug</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

> **Disclaimer — unofficial project:** This is a community-maintained integration. It is **not** official, **not** affiliated with, and **not** endorsed by [Eurevia](https://www.eurevia.com). The author and maintainers are **independent** and do **not** work for Eurevia. Full details: [docs/DISCLAIMER.md](docs/DISCLAIMER.md).

The [Eurevia reGATE](https://www.eurevia.com/rsmart/) hub (rSMART ecosystem) exposes a **local MQTT broker**. This integration connects Home Assistant to that broker — no cloud account. Zone and HVAC state is pushed over MQTT; HA subscribes and publishes commands on the same topics.

## Why this integration?

- **Connection** — IP/hostname + port of the reGATE MQTT broker (default `1883`, prefix `local`)
- **Requirements** — reGATE online, climatic zones configured in the rSMART app
- **Architecture** — Local hub (`iot_class: local_push`), lightweight async MQTT 3.1.1 client
- **Discovery** — Zones from `{prefix}/zones`, thermostats via Zigbee inventory + HVAC payloads
- **Auto-classification** — HVAC device IDs inferred from payload key patterns (terminal, purifier, thermostat, …) — nothing hardcoded to `10` / `20`

> **Out of scope:** third-party Zigbee devices paired outside the Eurevia climatic stack → use [Zigbee2MQTT](https://www.zigbee2mqtt.io/) or ZHA. Only reGATE / reSENS climatic zones, hydraulic terminal (Bloc CVC), and integrated air purifier are supported.

## Features

### Supported

- **Global thermostat** — sync mode, setpoint and boost (`fan_mode`) to all zones
- **Per-zone thermostat** — comfort / eco / reduced presets, target temperature, min/max limits, writable setpoints (`number`), and a heating / idle indicator so a served zone is told apart from a satisfied one
- **Thermostat reboot and calibration** — two buttons per zone whose reSENS has a paired radio (`button`)
- **Thermostat override** — one switch per zone: on, the zone mode set from Home Assistant wins over what the thermostat reports, for a thermostat too slow to apply a command before the hub copies its old mode back (`switch`)
- **Zone boost** — one switch per zone (`switch`) and the minutes it has left (`sensor`). The hub ends the boost itself, and the minutes only count down while the zone calls for heat: see [what boost does](docs/MQTT.md#boost)
- **Airflow per zone** — whether the terminal is blowing into the zone, read from the outlet ducted to it (`sensor`). The hub has one fan for every zone, so there is no per-zone flow rate
- **Air purifier** on the hydraulic terminal — auto / mini / moyen / maxi presets (`fan`)
- **Terminal (Bloc CVC)** — water/air temperature, fan speed, valve command, PID config, … (`sensor`)
- **Per zone** — temperature, humidity, battery, LQI, comms, firmware version, … (`sensor`)
- **MQTT connectivity** diagnostic sensor on reGATE Hub (`sensor`)
- **reSENS diagnostics** per zone — the thermostat's own firmware version and date on the zone's device page, plus its supply voltage and when it last spoke (`sensor`). Only its Zigbee topic carries these: the hub reports a null version for a thermostat
- **Outdoor conditions and air quality** (reGATE Weather) — outdoor temperature, conditions, and the six pollutants plus two AQI indices the hub republishes (`sensor`). The town and country it also publishes are deliberately not exposed
- **On-hub sensor board** (reGATE Sensors) — temperature, humidity, distance and ambient light read off the reGATE itself (`sensor`). A zone with no reSENS is read from this board, so these are its raw input; the distance and light readings appear nowhere else
- **Hub log** — the reGATE's own error tally (`sensor`), where the brief thermostat drops are recorded
- **Zigbee mesh** — repeater count, and each thermostat's parent repeater and link quality (`sensor`), refreshed by a scan button (`button`)
- **Hub vitals** — all 38 the hub publishes: uptime, CPU temperature, the three load averages, total and per-service memory (`node-red`, `zigbee2mqtt`, `mosquitto`, `mariadb`, and the Eurevia application), two filesystems, and the counters of every restart and reboot the hub performs on itself (`sensor`) — which is what rules a service restart in or out when several thermostats go quiet together. The since-boot minima and maxima ship disabled; enable the ones you want
- **Thermostat health** — offline/degraded mode, flat battery, weak Zigbee link, withheld authorization and a zone calling for heat whose temperature never moves, each raised in Settings → Repairs; an offline thermostat can be recalibrated from its repair

### Beta

- **Actuator** HVAC role — discovered and logged; no HA entities yet

Per-device detail: [docs/SUPPORTED_DEVICES.md](docs/SUPPORTED_DEVICES.md) · History: [docs/ROADMAP.md](docs/ROADMAP.md)

## Installation

### HACS (recommended)

Eurevia reGATE is in the **default HACS store** — no custom repository needed.

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=cyrilcolinet&repository=eurevia-regate-rsmart-integration-hass&category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS">
  </a>
</p>

1. **HACS** → search **Eurevia reGATE (rSmart)** → **Download** (the badge above opens it directly on your instance)
2. **Restart** Home Assistant
3. **Settings** → **Devices & services** → **Add integration** → **Eurevia reGATE (rSmart)** — enter reGATE host, port and topic prefix
4. Open **Configure** to select climatic zones, rename them and assign HA areas

<details>
<summary>Not listed yet? Add it as a custom repository</summary>

A freshly added default-store entry can take a while to reach every HACS instance. Until it shows up in search:

1. **HACS** → **⋮** → **Custom repositories**
2. URL `https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass`, category **Integration** → **Add**
3. Search **Eurevia reGATE (rSmart)** → **Download** → **Restart** Home Assistant
</details>

### Manual install

Download a [release](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/releases) or clone this repo, copy `custom_components/eurevia_regate_rsmart/` into `config/custom_components/`, restart HA.

## Configuration

**Settings** → **Devices & services** → **Eurevia reGATE (rSmart)** → **Configure**

| Field | Default | Description |
|-------|---------|-------------|
| Host | — | reGATE IP (find via `arp -a` → host `gatexway`, or reGATE app settings) |
| Port | `1883` | MQTT broker port |
| Prefix | `local` | Topic prefix (`local/zones`, `local/hvac/devices/…`) |

- **Zone selection** — Enable/disable climatic zones, custom names, HA areas
- **Reconfigure** — Change host, port or prefix

## Troubleshooting

- **Cannot connect** — Verify reGATE IP and port; broker must be reachable from Home Assistant (same LAN)
- **No zones** — Check topic prefix matches reGATE config (default `local`); zones must appear in the rSMART app
- **Missing entities** — HVAC devices appear when retained MQTT payloads are received; restart integration after reGATE reboot
- **Zigbee dropouts** — press the *Scan Zigbee mesh* button, or run `python scripts/zigbee_mesh.py <regate-ip>` for the full routing tables (`--dot | dot -Tpng -o mesh.png` for a picture). Both drive the hub's own zigbee2mqtt, so point the integration at the reGATE's broker, not a broker you share with your own Zigbee setup
- **Several thermostats dropped at once** — check *Hub uptime* and *Hub Zigbee restarts* first: a hub reboot or a zigbee2mqtt restart can drop every device at once, which looks exactly like a radio problem and is not one
- **Bug** — [Issue](https://github.com/cyrilcolinet/eurevia-regate-rsmart-integration-hass/issues/new?template=bug.yml) + `custom_components.eurevia_regate_rsmart` logs

## Resources

- 📋 [Supported devices & entities](docs/SUPPORTED_DEVICES.md)
- 🗺️ [Roadmap](docs/ROADMAP.md)
- ⚠️ [Disclaimer — unofficial project](docs/DISCLAIMER.md)
- 🧩 [Dashboard cards](docs/DASHBOARD.md)
- 📡 [MQTT protocol](docs/MQTT.md)
- 📊 [Device telemetry (opt-in)](docs/TELEMETRY.md)
- 🛠️ [Development](docs/DEVELOPMENT.md)
- 🏠 [Eurevia rSMART](https://www.eurevia.com/rsmart/)

## Credits & license

Unofficial community integration — see [docs/DISCLAIMER.md](docs/DISCLAIMER.md). Local MQTT bridge, subject to reGATE firmware changes.

- Maintainer: [@cyrilcolinet](https://github.com/cyrilcolinet) — independent, not an Eurevia employee
- Logo from [Eurevia](https://www.eurevia.com) (`brand/icon.png`) — trademark identification only

[MIT](LICENSE) license
