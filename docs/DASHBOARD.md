# Dashboard cards

The integration exposes everything as entities, so any card works. The mesh is
the one exception worth a card of its own: its state is the repeater count and
the topology lives in the attributes, which no built-in card renders.

## Zigbee mesh

Draws the routing tree with a signal bar per thermostat, and a button to rescan.
These ids are what a fresh install creates. An install that predates the
device split keeps its old `bloc_cvc_*` ids — Home Assistant assigns an
entity id once and never revisits it — so read them off the entity rather
than trusting the prefix, and replace `regate_zigbee` if you renamed the
device.

````yaml
type: vertical-stack
cards:
  - type: markdown
    content: |
      {%- set s = 'sensor.regate_zigbee_repeteurs' -%}
      {%- set zones = state_attr(s, 'zones') or {} -%}
      {%- set dead = state_attr(s, 'unreachable') or [] -%}
      {%- set lines = namespace(out=['reGATE (coordinateur)']) -%}
      {%- for p in zones.values() | map(attribute='parent') | unique | list -%}
        {%- set kids = zones.items() | selectattr('1.parent', 'eq', p) | list -%}
        {%- set lines.out = lines.out + ['└─ ' ~ p ~ '  (repeteur)'] -%}
        {%- for name, z in kids -%}
          {%- set lqi = z.parent_lqi | int(0) -%}
          {%- set bars = (lqi / 255 * 10) | round(0, 'floor') | int -%}
          {%- set tee = '└─' if loop.last else '├─' -%}
          {%- set lines.out = lines.out + ['   ' ~ tee ~ ' ' ~ name.ljust(18) ~ '█' * bars ~ '░' * (10 - bars) ~ ' ' ~ lqi ~ (' HS' if z.unreachable else '')] -%}
        {%- endfor -%}
      {%- endfor -%}
      ### Maillage Zigbee
      ```
      {{ lines.out | join('\n') }}
      ```
      **{{ states(s) }}** répéteur · **{{ state_attr(s, 'device_count') }}** appareils{% if dead %} · **{{ dead | count }}** injoignable{% endif %} · scan {{ (state_attr(s, 'scanned_at') | as_datetime | as_local).strftime('%d/%m %H:%M') if state_attr(s, 'scanned_at') else 'jamais' }}
  - type: button
    entity: button.regate_zigbee_analyser_le_maillage
    name: Analyser le maillage
    icon: mdi:lan-pending
    show_state: false
````

Renders as:

```
reGATE (coordinateur)
└─ Aeotec ZGA002  (repeteur)
   ├─ Chambre Noupys    ██████░░░░ 175
   └─ Chambre du Poux   ███████░░░ 189
```

The bar is the LQI of the link to the parent, out of 255. `HS` marks a zone the
scan could not reach. Every thermostat hanging off the same repeater means that
repeater is a single point of failure for all of them.

A scan takes about 20 seconds to answer; the card keeps showing the previous
result until it lands. The attributes are empty until the first scan runs, so a
fresh install shows only the coordinator line.

## Hub vitals

The eight hub sensors need no card — they show up on the Bloc CVC device page
under Diagnostic. For a dashboard, an `entities` card filtered on the
`hub_`-prefixed entities is enough.
