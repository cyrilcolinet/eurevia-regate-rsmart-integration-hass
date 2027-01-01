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
| `{prefix}/hvac/devices/#` | Subscribe | HVAC device state (retained), both layouts below |
| `zigbee2mqtt/{ieee}` | Subscribe | Thermostat state, the only source from hub 4.1 |
| `zigbee2mqtt/{ieee}/set` | Publish | Thermostat reboot and calibrate, from hub 4.1 |
| `{prefix}/hvac/devices/{id}/set` | Publish | Commands (mode, setpoint, boost, purifier) |
| `{prefix}/info` | Subscribe | Hub firmware, serial and model |
| `{prefix}/hvac` | Subscribe | System-wide HVAC flags (`Seasons`, `Global_Alarm`) |
| `{prefix}/global/health` | Subscribe | All 38 hub vitals ([below](#prefixglobalhealth--the-38-vitals)) |
| `{prefix}/logs` | Subscribe | Tail of the hub's syslog (`{prefix}/logs/config` sets the line count) |
| `zigbee2mqtt/bridge/request/networkmap` | Publish | Asks the hub's own zigbee2mqtt for the routing tables |
| `zigbee2mqtt/bridge/response/networkmap` | Subscribe | The mesh answer (nodes, links, LQI) |

The `zigbee2mqtt/…` topics are the hub's internal zigbee2mqtt and sit outside the configurable prefix.

Payloads are JSON objects, except `{prefix}/logs`, which is raw syslog text. The HVAC device id depends on the hub software:

| Device | Up to 4.0 | From 4.1 |
|--------|-----------|----------|
| System | `0` | `pac` |
| Terminals | `10`, `20` | `units/1` … `units/5` |
| Hot water | `30` | `ecs` |
| Zones | `101` … `112` | `zones/01` … `zones/20` |

From 4.1 a zone lists its outlets per terminal (`U1_Channels` … `U5_Channels`), spare slots are published too, and a zone whose thermostat is offline has no `Tmp`.

### `{prefix}/global/health` — the 38 vitals

Published about every 12 s. Every key is read; the keys carry spaces, and the
two disk keys carry a `%` sign in the value. Captured whole into
[`tests/fixtures/hub_health.json`](../tests/fixtures/hub_health.json), which is
what the coverage test measures against.

| Keys | Shape | Notes |
|------|-------|-------|
| `uptime` | `"H:MM"` or `"N days H:MM"` | read as minutes; any other shape stays unknown |
| `loadavg`, `loadavg5`, `loadavg15` | float | 1 / 5 / 15-minute averages |
| `loadavg min`, `loadavg max` | float | since boot |
| `cpu temp`, `cpu temp min`, `cpu temp max` | int | °C |
| `ram usage`, `ram usage min`, `ram usage max` | int | the hub labels these `kB`, as `/proc` does |
| `<service> ram`, `<service> ram max` | int | one pair each for `node-red`, `zigbee2mqtt`, `mosquitto`, `mariadb`, `eurevia_user` |
| `/apps usage`, `/opt/node-red usage` (+ `min`, `max`) | `"NN%"` | two filesystems |
| `<service> reboots` | int | restarts the hub performed: `mosquitto`, `node-red`, `zigbee2mqtt`, `mariadb` |
| `loadavg restart <service>` | int | restarts triggered by sustained load, not by a crash — `zigbee2mqtt`, `node-red`, `eurevia_user` |
| `loadavg reboot system` | int | the hub rebooting itself for the same reason |
| `hard reboot` | int | power-cycle count |
| `last incident` | text | `"none"` when clear |

`loadavg restart …` and `… reboots` are **counters**, not thresholds. All of
them reading `0` while `hard reboot` reads a non-zero number means the hub has
not been restarting its own services — so thermostats going quiet together is
radio-side, not a zigbee2mqtt restart.

The since-boot extremes (`… min` / `… max`) ship disabled: 38 rows on one page
buries the handful anyone reads. Enable them per entity in Home Assistant.

### `{prefix}/embedded/devices/0` — the hub's own sensor board

Published about every 6 s, so it is exempt from the liveness stamp: it keeps
talking while the HVAC subtree goes quiet, which is the state worth reporting.
Units are the hub's own, from `{prefix}/embedded/devices/0/exposes`.

| Key | `exposes` unit | Sensor |
|-----|----------------|--------|
| `tmp` | `0.1*°C` | temperature, divided by 10 |
| `rh` | `0.1*%` | humidity, divided by 10 |
| `dist` | `cm` | distance |
| `light` | *none* | ambient light, **no unit and no device class** — whether it is lux or a raw count is not established, and a device class would promise lux |

All four are `access: 1`, read-only.

A zone with no reSENS is read from this board: it reports `Th_Type: 0`,
`Th_ID: "0"` and a `devices` list naming this board's `deviceId`. So `tmp` and
`rh` are that zone's raw input, before its own `Tmp_Offset` — a captured pair
read `tmp: 203` / `rh: 533` against the zone's `Tmp: 19.5` (`Tmp_Offset: -1`)
and `RH: 52.8`. `dist` and `light` appear nowhere in the HVAC subtree.

The id is spelled out rather than wildcarded: there is one board per hub, and
`diagnostic_topics` compares topics with `==`, so a `+` in there would make the
exemption silently void. A test asserts no exemption carries a wildcard.

### `{prefix}/global/devices/5` — outdoor conditions and air quality

The hub fetches these online and republishes them. `us-epa-index`,
`gb-defra-index` and `pm2_5` together are WeatherAPI's schema, and that is
where the units come from — its own documentation puts `co`, `no2`, `o3`,
`so2`, `pm2_5` and `pm10` all in µg/m³, **`o3` included** rather than the ppb
some providers use.

| Path | Sensor | Notes |
|------|--------|-------|
| `current.temperature` | outdoor temperature | °C |
| `current.condition` | conditions | provider text (`Clear`, `Sunny`, …); not an `enum` device class, since the full label set is unknown and a missing option becomes an error |
| `current.aqi.co` | carbon monoxide | µg/m³, **no device class** — Home Assistant's `CO` class accepts ppm and nothing else |
| `current.aqi.no2`, `o3`, `so2`, `pm2_5`, `pm10` | one each | µg/m³, with the matching device class |
| `current.aqi.us-epa-index` | AQI (US EPA) | 1 Good … 6 Hazardous. Ordinal, so no unit and no device class |
| `current.aqi.gb-defra-index` | AQI (UK DEFRA) | 1–10, same |
| `city`, `country` | **none** | they identify the installation; see below |
| `forecast` | **none** | each entry carries a `range` field whose meaning is not established |

`city` and `country` get no entity, and `store.outdoor` is kept out of the
diagnostics export — `REDACT` works on key names the export passes through, and
a diagnostics file gets pasted into issues. A test asserts `diagnostics.py`
never mentions it.

### `{prefix}/zigbee/devices/{ieee}` — what a reSENS says about itself

Change-driven, not periodic, so it stays in the liveness stamp. The wildcard
subscription `{prefix}/zigbee/devices/+` also matches the hub's own `scan`,
`whitelist` and `info` children of that namespace, so the final segment is
validated as an IEEE before anything is stored.

**It is sparse.** Two captures totalling about sixteen minutes produced one
message on a thermostat's topic, and that one was the retained replay on
subscribe. So the supply voltage and `last_seen` refresh only when the
thermostat reports, and a healthy thermostat's `last_seen` can read well over
an hour old. Read it as a clock that should keep advancing, not as an age with
a threshold.

Three things live only here. The zone payload's `Version` is null and
`{prefix}/info` carries the hub's firmware, so a thermostat's version was not
readable at all.

| Key | Used as | Notes |
|-----|---------|-------|
| `eurevia_sw_version`, `eurevia_sw_date` | the zone device's `sw_version` | `"4.9.0 (22/01/26)"` — one registry field, not two static sensors |
| `eurevia_voltage` | supply voltage sensor | reads 5.74 V: the reSENS is **mains-powered**, and the zone's `Battery: "Good"` is nominal rather than a measurement |
| `last_seen` | last-seen sensor | epoch **milliseconds**; read as seconds it lands in 1970. Advances only when the thermostat reports, which is also when this topic republishes — see the note below |

Read by nothing, and why:

| Key | |
|-----|--|
| `eurevia_temperature`, `eurevia_humidity`, `eurevia_tmp_final`, `eurevia_req_final` | the zone already publishes `Tmp`, `RH` and its setpoints |
| `eurevia_tmp_offset` | already a writable zone number (`Tmp_Offset`) |
| `linkquality` | the raw 0–255 behind the zone's `LQI_percent` |
| `eurevia_product_sn` | reads `0` on both captured thermostats, so it is not a serial and does not become `DeviceInfo.serial_number` |
| `eurevia_cfg_heading_text` | the room name the installer typed into the thermostat |
| `eurevia_cfg_*`, `eurevia_allow_manual`, `eurevia_occupancy_req_state`, `eurevia_setpoint_*`, `eurevia_segment_*` | declared writable, but see [the `/set` caveat](#the-set-caveat) |

`store.zigbee_device_state` is kept out of the diagnostics export for the same
reason as the outdoor payload: it holds a room name, and the IEEEs are dict
keys, which `async_redact_data` does not touch.

## Other namespaces on the broker

Swept off a live hub (retained messages, 2026-12-06, firmware as published on
`{prefix}/info`). Several of these are now read — the sections above say which.
**Keys only — no values are reproduced here**, because several carry
install-identifying data.

### `{prefix}/zigbee/devices/{ieee}` — the hub's Zigbee passthrough

**Up to 4.0 only.** Hub 4.1 publishes none of these but `whitelist`, and does not
act on `/set` (probed on 4.1.6: nothing reaches zigbee2mqtt). The integration
then reads `zigbee2mqtt/{ieee}` and writes `zigbee2mqtt/{ieee}/set`, as the hub
itself does.

The reGATE mirrors its internal zigbee2mqtt under its own prefix, one topic per
device, with a `/set` child.

<a id="the-set-caveat"></a>
#### The `/set` caveat

**What is established:** on every captured action the command appears on
`{prefix}/zigbee/devices/{ieee}/set` *and* on `zigbee2mqtt/{ieee}/set` within
the same second, and the thermostat acts on it.

**What is not:** which of the two the firmware reads. One publisher writing
both fits the capture exactly as well as the hub forwarding one to the other.
The reboot and calibrate buttons publish only to the `{prefix}/…` topic, so if
the hub is merely echoing, they are silent no-ops. Settling it needs a write to
a live thermostat with a subscriber on the zigbee2mqtt topic — the
value-preserving `{"eurevia_tmp_offset": 0}` is the safe probe.

The two topics are **not** instantaneous mirrors: a retained-flag sweep found
them holding *different* retained payloads for the same device. That rules out
a plain echo but says nothing about direction.

Both `/set` topics carry **retained** messages — one held
`{"eurevia_calib_but": true}` with `r=1` hours after the fact. Whether
zigbee2mqtt 1.31.2 replays a retained `/set` on reconnect is unverified; the
integration publishes without the retain flag, and should keep doing so.

| Topic | Direction | Contents |
|-------|-----------|----------|
| `{prefix}/zigbee/devices/{ieee}` | Subscribe | Full device state, mirrored from zigbee2mqtt |
| `{prefix}/zigbee/devices/{ieee}/exposes` | Subscribe | What the converter declares: `property`, `type`, `access`, `description` |
| `{prefix}/zigbee/devices/{ieee}/set` | Publish | Writes to the device |
| `{prefix}/zigbee/devices/{ieee}/get` | Publish | Asks for a refresh; keys with empty-string values |
| `{prefix}/zigbee/devices/whitelist` | Subscribe | Supported hardware: `manufacturer`, `device_model`, `type`, `subtype` |
| `{prefix}/zigbee/scan` | Subscribe | Last scan: `ieeeAddr`, `lqi`, `type`, `vendor`, `routerIeeeAddr`, `viaRouter` |
| `{prefix}/zigbee/info` | Subscribe | `channel`, `permitJoin`, `status`, `version` |

A reSENS thermostat exposes far more than the HVAC subtree surfaces, including
its firmware version and date, supply voltage, display and language config,
setpoint bounds, humidity offset, a manual-lock flag, and an occupancy request
that accepts `heat_test` and `cool_test`. Three are write-only commands:

| Property | Payload | Effect |
|----------|---------|--------|
| `eurevia_status_reset` | `true` | Reboots the thermostat, configuration kept |
| `eurevia_calib_but` | `true` | Calibration routine; no published value changes (see below) |
| `eurevia_oad_req` | `"update"` | Firmware update request (declared value; not captured in use) |

The converter declares all three as enums of a single string, but the tablet
sends the **boolean** `true` for the two that were captured. Trust the capture
over the exposes: `"calib"` and `"reset"` are the plausible-looking guesses.

A captured calibration was acknowledged — the device republished its state 4 s
later — but changed nothing that is published: `eurevia_temperature`,
`eurevia_tmp_offset`, `eurevia_tmp_central` and `eurevia_tmp_final` all held,
`Tmp` and `Tmp_Offset` on the HVAC side held, no hub log line, and no
`device_announce` (unlike a reboot, which does emit one). So the command is
accepted and the effect is internal, delayed, or conditional on something not
established here.

### `third/hvac/zone_NN/...` — flat per-zone values

Outside the configurable prefix. One value per topic, already normalised — no
JSON parsing, no key-shape guessing. `NN` is the zone id, zero-padded.

| Topic suffix | Example shape |
|--------------|---------------|
| `thermostat/temperature`, `thermostat/setpoint`, `thermostat/mode`, `thermostat/boost` | number / bool |
| `hvac/demand` | bool |
| `sensors/humidity`, `sensors/presence`, `sensors/window` | number / label |
| `power/battery`, `power/battery_percent` | label / percent |
| `radio/lqi_percent` | percent |
| `info/zone_name`, `info/version` | text |

`info/version`, `power/battery_percent` and `radio/lqi_percent` are absent for a
zone that has no reSENS at all — one read from the hub's own embedded sensor,
which `Th_Type: 0` and `Th_ID: "0"` mark in the HVAC payload. Such a zone still
publishes `Battery: "Good"` and `Com_Th: true`: the hub answers for itself.

### `{prefix}/global/devices/{id}` — hub-level records

| Id | Keys |
|----|------|
| 0 | `Screen_Timeout`, `Screen_Display_Date`, `Screen_Display_Weather`, `Screen_Display_Ecowatt`, `Screen_Custom_Brightness` |
| 1 | `Month`, `Day`, `Hour`, `Minute`, `Memory` |
| 2 | `Detector_ID` |
| 3 | `Deployment_Date`, `Reset_Date`, `Previous_Deployment_Date`, `Reset_Counter`, `Boot`, `Boot_Soft`, `Boot_Hard`, `Total_Time`, `Active_Time_U1`, `Active_Time_U2` |
| 4 | `value` |
| 5 | Weather: `city`, `country`, `current`, `forecast` |

Id 3 looks like per-zone boot bookkeeping, but a thermostat reboot left `Boot`
and `Boot_Hard` unchanged and did not reset `Total_Time`, so what it counts is
not established.

### The rest

| Topic | Contents |
|-------|----------|
| `{prefix}/embedded/devices/0` | On-hub sensors — now read, see [below](#prefixembeddeddevices0--the-hubs-own-sensor-board) |
| `{prefix}/embedded/info` | `version`, `status`, `msg`, `permitJoin` |
| `{prefix}/global/usage` | `mode`, `cgu`, `rgpd`, `cloud_access`, `gtb_profile`, `commissioning_issues`, `zigbee_whithelist` *(sic)* |
| `{prefix}/global/sav` | `state` — after-sales mode |
| `{prefix}/network`, `{prefix}/network/ethernet/{1,2,br0}`, `{prefix}/network/wifi/{ap,client}` | Addressing and MACs |
| `{prefix}/node-red/state` | `state` — the hub runs its HVAC logic in Node-RED |
| `{prefix}/timezone` | `actual` plus the full tz list |
| `{prefix}/installer` | Installer records (empty here) |
| `sys/version` | `node-red`, `opcua`, `herdsman`, `eurevia-converter` |
| `sys/project`, `sys/sectors`, `sys/scenarios` | Project, sectors, scenarios with their scheduling |
| `sys/notifications`, `/config`, `/view` | Notification queue and its `maxEventCount` |

`{prefix}/info` holds more than the three fields the integration reads from it:
`latitude`, `longitude`, `city` and `altitude` are in there. It must stay out of
the diagnostics export — today only `sw_version`, `serial` and `model_id` are
taken from it, and that is deliberate.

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

A zone's `Channels` is a bitmask of the terminal outlets it is ducted to (`1` = outlet 1, `2` = outlet 2, `4` = outlet 3, summed for several), and the terminal's `Channels_Cmd` lists each outlet's open command. Switching a zone off closes only its own outlet. A zone shows as heating (or cooling) when it calls (`Demand`) and is allowed to run, unless its outlet is commanded closed; an open outlet alone does not count, since older hubs keep every enabled zone's outlet open.

## Command examples

Set comfort 21.5 °C on zone HVAC device `102`:

```json
{"Mode": 1, "Stp_Comf": 21.5}
```

Boost one zone (the global thermostat's `fan_mode` sends the same to every zone):

```json
{"Boost": true}
```

Air purifier preset (values depend on reGATE firmware):

```json
{"P_Mode": 2}
```

Mode integers and preset mapping: [`domain/mapping.py`](../custom_components/eurevia_regate_rsmart/domain/mapping.py).

### Boost

`Boost` is a flag on each zone, and `Timer_Left` is the minutes it has left.
Watched for 40 minutes on a 4.1 hub with three zones, in heating:

- `Timer_Left` drops only while the zone is boosted **and** calling (`Demand`). A
  boosted zone that is warm enough keeps its minutes.
- At 0 the hub sets `Boost` to `false` itself and puts `Timer_Left` back to 120.
  Seen once, on one zone.
- Switching the boost off and on again does not refill `Timer_Left`. While the
  boost is off, it holds what the next boost starts from.
- Nothing else changed when the boost ended on a zone that kept calling: fan
  speed, valve, air and water temperatures all held. That hub reports no link to
  its heat pump (`Comm: false` on `pac`), so what boost does on one that has the
  link is not established here.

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
