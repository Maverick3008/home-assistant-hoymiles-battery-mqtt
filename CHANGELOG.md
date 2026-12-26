# Changelog

## 0.4.0

- Connect each Home Assistant battery group to evcc over MQTT. Publish power, weighted SOC and capacity. Support normal mode, discharge hold with optional PV surplus charging, and grid charging with a configurable group limit (500 W by default).
- Add ten group diagnostics, including the last command timestamp, requested power, MQTT errors and restoration status.
- Hold at 0 W for 30 seconds when grid charging returns to normal. Retry failed writes up to three times while connected with fresh data. Attempt to restore the previous EMS mode if commands expire or telemetry goes stale.
- Recover a recent EMS return mode after a restart for matching devices. Resuming control requires fresh readings and a new command.
- Upgrade from 0.3.0 or 0.4.0-beta.4 by restarting Home Assistant after installation. Keep your integration entry and any existing evcc meter. The control code is unchanged from beta 4.

## 0.3.0

- Separate individual battery, AC port and system measurements. Combined sensors show group state of charge, power, stored energy and temperatures.
- Add optional electrical readings, energy counters, heater states and native system readings. Select automatic source detection, the master serial for a coupled system, or independent batteries.
- Separate sensor and MQTT options from adding or removing a battery. Saving sensor options keeps all configured batteries.
- Report daily and cumulative charge/discharge energy in kWh. Power stays in W and existing entity IDs are retained. Update templates that previously divided these values by 1,000.
- In coupled systems, individual daily energy is unavailable when the broker only provides system totals. Check the source, counter direction and units before adding sensors to the Energy Dashboard.

## 0.2.2

- Check broker connectivity and MQTT topic syntax. Prevent cross-entry battery duplicates. Scope new groups by entry while retaining existing registry IDs.

## 0.2.1

- Validate battery capacities and serials, prevent duplicate batteries in a group and reject non-finite power commands before publishing. Clean up MQTT subscriptions if setup fails.

## 0.2.0
- Added an EMS mode Select for every individual battery.
- Added an individual battery power-control Number from -2000 W to +2000 W.
- Added support for `general`, `mqtt_ctrl`, and `tou_plan`.
- Added automatic 50-second power-command keepalive in MQTT control mode.
- Control entities are not created for the combined group device.
- Updated English and German translations and documentation.

## 0.1.5
- Changed combined battery-power sign convention: discharge negative, charge positive.
