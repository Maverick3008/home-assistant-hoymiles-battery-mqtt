# Add Hoymiles as an evcc home battery

[Deutsche Anleitung](evcc.de.md)

Use [v0.4.0-beta.2](https://github.com/Maverick3008/home-assistant-hoymiles-battery-mqtt/releases/tag/v0.4.0-beta.2) or a later release with the evcc bridge. Version 0.3.0 has no bridge. The example targets evcc 0.321.0 with `batteryModes` and `watchdog` support.

## Prepare Home Assistant

1. Back up your installation, select the prerelease in HACS or Marketplace, restart Home Assistant and keep your integration entry.
2. Open **Settings → Devices & services → Hoymiles MQTT Battery**. In the entry options, verify the capacity of each battery. Choose `auto` for one battery, the master serial for coupled units or `independent` for separately controllable units. With multiple batteries, `auto` only publishes readings.
3. Disable competing EMS and power automations. Start in `general` or `tou_plan`. Enable evcc via MQTT and choose an appropriate group charging limit (default 500 W).
4. Connect evcc to the [same MQTT broker](https://docs.evcc.io/en/reference/configuration/mqtt/) with a distinct client ID. Allow evcc to read group data and restrict writes to the command topic to evcc.
5. Listen to `hoymiles/evcc/#` in Home Assistant's MQTT integration. Replace all four occurrences of `FIRST_SERIAL` with the segment before `/soc`. This is the first configured serial without `MSA-`, even when a different unit is the master.

## Add one meter per group

Choose one method. To verify readings first, omit both `batteryModes` and the full `batteryMode` block until you are ready for control.

- **UI** — Open evcc configuration, add a home battery, select a [user-defined device](https://docs.evcc.io/en/user-defined-devices/) and name it Hoymiles MQTT. Paste [the editor snippet](../examples/evcc-ui.yaml) into the device editor, replace the serial, test and save.
- **File** — Merge [the evcc.yaml example](../examples/evcc.yaml) into the existing meters and site sections. Preserve other meters, reference `hoymiles` once under `site.meters.battery`, substitute the serial and restart evcc.

## Verify the result

Check capacity in kWh, weighted SOC in percent and measured power in W. Positive means discharge and negative means charge. Enable the control block and test at low power while monitoring the physical battery. The requested charging watts in Home Assistant are positive. Set a price threshold under [battery grid charging](https://docs.evcc.io/en/features/battery/) and check the maximum SOC. The threshold follows the tariff at any hour.

Command values are 1 for normal, 2 for discharge hold and 3 for charging. Keep the watchdog and disable retained commands. In normal mode the command signal can go inactive after 45 seconds. During control, expect renewals every 15 seconds. If data stops, check live power and SOC from every unit. If control fails, check the master, broker permissions and recent EMS reports. Verify the actual EMS mode after outages. See [group diagnostics](https://github.com/Maverick3008/home-assistant-hoymiles-battery-mqtt/blob/v0.4.0-beta.2/BETA.md).
