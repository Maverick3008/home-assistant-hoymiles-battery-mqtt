# Hoymiles MQTT Battery

Home Assistant custom integration for Hoymiles MS-A2 and HiBattery AC batteries via MQTT.

[Deutsch](README.de.md) · [evcc setup](docs/evcc.md) · [Diagnostics](docs/evcc-diagnostics.md) · [Changelog](CHANGELOG.md)

## Version 0.4.0

The optional evcc bridge exposes one home battery per Home Assistant entry. It reports capacity, capacity-weighted state of charge and power over MQTT. You can let evcc hold discharge or charge from the grid. The default charging limit is **500 W for the entire group**.

Update in HACS, restart Home Assistant and keep your existing entry. If you already use the bridge, keep your evcc meter. For a new setup, follow the [guide](docs/evcc.md) and verify readings before enabling commands. Disable competing power automations.

## Manual battery control

Each individual battery has these controls:

- `select`: EMS mode (`general`, `mqtt_ctrl`, `tou_plan`)
- `number`: charge/discharge power from `-2000 W` to `+2000 W`
- automatic MQTT power-command refresh every 50 seconds while `mqtt_ctrl` is active
- no control entities on the combined group device

### MQTT command topics

```text
homeassistant/select/MSA-<serial>/ems_mode/command
homeassistant/number/MSA-<serial>/power_ctrl/set
```

Positive values discharge the battery; negative values charge it. Power control requires `mqtt_ctrl`. Hoymiles only supports control on standalone units and the master unit.

## Installation

Install through HACS as a custom repository or copy `custom_components/hoymiles_mqtt_battery` to Home Assistant. Restart Home Assistant after updating.

## Existing features

Individual and group sensors for SOC, battery power, charge/discharge power, daily energy, temperature, state and RSSI. Group control is intentionally not created.

This is an unofficial community integration and is not affiliated with Hoymiles.


## Removing the integration

In Settings → Devices & services, select Hoymiles MQTT Battery and delete the entry from its menu. Remove dependent automations or update their references before uninstalling the custom component in HACS. Restart Home Assistant after uninstalling.
