# Hoymiles MQTT Battery

Home-Assistant-Custom-Integration für Hoymiles MS-A2 und HiBattery AC per MQTT.

[English](README.md) · [Hausbatterie in evcc hinzufügen](docs/evcc.de.md) · [Vorlage für die Oberfläche](examples/evcc-ui.yaml) · [Vorlage für evcc.yaml](examples/evcc.yaml)

## Version 0.4.0

Über die optionale MQTT-Schnittstelle erkennt evcc jeden Home-Assistant-Eintrag als eine Hausbatterie. Es erhält Kapazität, kapazitätsgewichteten Ladestand und Leistung. evcc kann die Entladung sperren oder aus dem Netz laden. Die voreingestellte Ladegrenze beträgt **500 W für die gesamte Gruppe**.

Aktualisiere die Integration in HACS, starte Home Assistant neu und behalte den vorhandenen Eintrag. Wer evcc bereits nutzt, behält auch den bestehenden Batteriezähler. Bei der Ersteinrichtung zuerst die Messwerte prüfen und konkurrierende Steuerungen deaktivieren. Weitere Hinweise findest du in der [Diagnose](docs/evcc-diagnostics.md) und im [Changelog](CHANGELOG.md).

## Manuelle Akkusteuerung

Pro einzelnem Akku:

- `Select` für den EMS-Modus: `general`, `mqtt_ctrl`, `tou_plan`
- `Number` zur Steuerung der Lade-/Entladeleistung von `-2000 W` bis `+2000 W`
- automatische Wiederholung des Leistungsbefehls alle 50 Sekunden im Modus `mqtt_ctrl`
- bewusst keine Steuerungsentitäten beim Gesamtgerät

### MQTT-Befehlstopics

```text
homeassistant/select/MSA-<Seriennummer>/ems_mode/command
homeassistant/number/MSA-<Seriennummer>/power_ctrl/set
```

Positive Werte entladen, negative Werte laden. Die Leistungssteuerung benötigt den Modus `mqtt_ctrl`. Laut Hoymiles ist die Steuerung nur für Standalone-Geräte und das Mastergerät vorgesehen.

## Installation

Über HACS als benutzerdefiniertes Repository installieren oder den Ordner `custom_components/hoymiles_mqtt_battery` nach Home Assistant kopieren. Danach Home Assistant neu starten.

Das Projekt ist eine inoffizielle Community-Integration und steht nicht in Verbindung mit Hoymiles.
