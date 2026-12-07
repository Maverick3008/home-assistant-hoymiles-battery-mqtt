# Hoymiles MQTT Battery 0.3.0b1

Download the branch ZIP and back up the installed component. Replace only
`custom_components/hoymiles_mqtt_battery` under the Home Assistant configuration
directory and restart. Keep the existing entry. Restore the previous component
and restart to roll back. This branch is experimental.

## System source

- **auto** (default) uses the only configured battery or waits for all SOCs
  and exactly one sys_soc publisher. Check the result against the app.
- Enter the **master serial** with or without MSA- for a known coupled system.
  Only its system energy and grid_on lifetime counters represent the group.
  This assumes its grid port is the external connection. Check the wiring first.
- **independent** sums all device counters. Only select this for separate
  batteries with independent meters. No shared native system readings are shown.

In a coupled setup the old per-device charge/discharge today sensors stay
unavailable because system/state does not establish per-battery energy.
Enable counters for the actual individual AC port readings. Do not add these
to the group in the Energy Dashboard. Counters assume Wh. Verify units,
direction and resets against the app before using them for statistics.

## Checks

1. Confirm the configured capacities. Compare the weighted group SOC to the
   separate native SOC. Stored energy is nominal capacity times SOC.
2. Check each battery during charging and discharge. The existing raw group
   power is positive for charging. Native sys_bat_p retains the MQTT sign.
3. Enable electrical readings, counters, system readings and heating as needed.
   Wait for device/state and system/state (several minutes). Check temperatures,
   heater states and grid port counters. Signed load and SP are raw readings.
4. Missing initial readings prevent partial totals. Values are cached without
   an offline timeout. After a dropout check freshness before trusting totals.
   For independent daily counters check for asynchronous midnight resets.
