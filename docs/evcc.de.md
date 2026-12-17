# Hoymiles als Hausbatterie in evcc hinzufügen

Diese Anleitung gilt für **Hoymiles MQTT Battery ab [v0.4.0-beta.2](https://github.com/Maverick3008/home-assistant-hoymiles-battery-mqtt/releases/tag/v0.4.0-beta.2)** und evcc mit Unterstützung für `batteryModes` und `watchdog` (z. B. 0.321.0). Die stabile Integration 0.3.0 enthält die Schnittstelle noch nicht.

**Ein Eintrag in Home Assistant entspricht einer Hausbatterie in evcc.** Bei zwei Akkus im selben Eintrag erhält evcc den kapazitätsgewichteten Ladestand, die Summe der Leistungen und die Gesamtkapazität. Lege die Gruppe nur einmal an. Ist sie bereits vorhanden, bearbeite den bestehenden Eintrag.

## 1. Home Assistant vorbereiten

1. Sichere die vorhandene Installation. Wähle in HACS bzw. im Marketplace bei **Hoymiles MQTT Battery** die Vorabversion aus. Starte Home Assistant nach der Installation neu. Behalte den vorhandenen Integrationseintrag.
2. Öffne **Einstellungen → Geräte & Dienste → Hoymiles MQTT Battery** und dort die Optionen des Eintrags. Prüfe für jeden Akku die Kapazität in kWh und wähle die **Systemquelle** anhand der Tabelle.
3. Deaktiviere bisherige Automationen, die den EMS-Modus, die Leistung oder den Batteriemodus von evcc setzen. Prüfe auch andere MQTT-Sender. Lasse den steuerbaren Akku vor der ersten Übernahme in `general` oder `tou_plan`. Die Integration schaltet bei Bedarf selbst auf `mqtt_ctrl`.
4. Aktiviere **EVCC über MQTT** und speichere die Einstellungen. Die Ladegrenze gilt für die gesamte Gruppe. Die Voreinstellung beträgt 500 W. Wähle einen Wert, den die Geräte und der Anschluss zulassen. Der optionale Netzsensor ist für das zeitgesteuerte Netzladen entbehrlich.

| Aufbau | Systemquelle | Befehle gehen an |
| --- | --- | --- |
| Einzelakku | `auto` | Den einzigen Akku |
| Gekoppelte Akkus | Seriennummer des Masters | Nur den Master |
| Unabhängig steuerbare Akkus | `independent` | Alle Akkus zu gleichen Leistungsanteilen |
| Mehrere Akkus mit `auto` | Nur zur Anzeige | Kein Steuerbefehl wird ausgeführt |

## 2. MQTT-Verbindung und Seriennummer prüfen

Home Assistant und evcc benötigen Zugriff auf denselben MQTT-Broker. Falls evcc noch keine Verbindung hat, richte sie nach der [MQTT-Anleitung von evcc](https://docs.evcc.io/de/reference/configuration/mqtt/) ein. Verwende unterschiedliche Client-IDs. Erlaube evcc das Lesen der Messwerte und das Schreiben auf das zugehörige `/set`-Topic. Beschränke die Schreibberechtigung auf den vorgesehenen Sender.

Öffne in Home Assistant **Einstellungen → Geräte & Dienste → MQTT → Konfigurieren** und starte das Abhören des folgenden Topics.

```text
hoymiles/evcc/#
```

Sobald alle Akkus aktuelle Werte für Ladestand und Leistung liefern, veröffentlicht die Integration alle fünf Sekunden Messwerte. Kopiere die Kennung direkt aus einem empfangenen Topic.

**Beispiel mit zwei Akkus** – Bei `hoymiles/evcc/12345678/soc` ersetzt du `FIRST_SERIAL` an allen vier Stellen durch `12345678`. Die Kennung stammt vom **ersten konfigurierten Akku ohne MSA-**. Ist der zweite Akku der Master, trägst du dessen Seriennummer nur als Systemquelle ein. Die Topics bleiben bei `12345678`. Prüfe sie erneut, wenn du den ersten Akku entfernst.

## 3. Batterie hinzufügen

Wähle **einen** der beiden Wege. Für den ersten Test kannst du die beiden Abschnitte ab `batteryModes` einschließlich des gesamten `batteryMode`-Blocks weglassen und nach der Messwertprüfung ergänzen.

### A. Über die evcc-Oberfläche

1. Öffne **Konfiguration** in evcc. Wähle im Bereich für Hausbatterien die Funktion zum Hinzufügen einer Hausbatterie.
2. Wähle **Benutzerdefiniertes Gerät**. Vergib als Titel zum Beispiel **Hoymiles MQTT**.
3. Ersetze den Beispielinhalt des Geräte-Editors durch den folgenden Block und passe `FIRST_SERIAL` an. Die äußeren Abschnitte `meters` und `site` gehören nur in die Konfigurationsdatei.
4. Teste die Konfiguration, prüfe die Messwerte und speichere das Gerät. Starte evcc neu, falls die Oberfläche dazu auffordert.

[Vorlage für den Geräte-Editor](../examples/evcc-ui.yaml)

```yaml
power:
  source: mqtt
  topic: hoymiles/evcc/FIRST_SERIAL/power
  timeout: 20s
soc:
  source: mqtt
  topic: hoymiles/evcc/FIRST_SERIAL/soc
  timeout: 20s
capacity:
  source: mqtt
  topic: hoymiles/evcc/FIRST_SERIAL/capacity
  timeout: 20s
batteryModes: [normal, holddischarge, charge]
batteryMode:
  source: watchdog
  timeout: 30s
  reset: ["1"]
  set:
    source: mqtt
    topic: hoymiles/evcc/FIRST_SERIAL/set
    retained: false
```

### B. Über die Datei evcc.yaml

Öffne die [Vorlage für evcc.yaml](../examples/evcc.yaml). Füge den Eintrag ab `- name: hoymiles` unter dem vorhandenen Schlüssel `meters:` ein. Ergänze unter `site → meters → battery` den Namen `hoymiles`. Behalte vorhandene Netz- und PV-Zähler sowie andere Batterien bei. Lege jeden YAML-Schlüssel nur einmal an. Ersetze `FIRST_SERIAL`, speichere die Datei und starte evcc neu.

## 4. Anzeige und Steuerung testen

| Prüfung | Erwartetes Ergebnis |
| --- | --- |
| Messwerte | `/soc` in %, `/capacity` in kWh und `/power` in W stimmen mit der Gruppe überein. Positive Leistung bedeutet Entladung, negative Leistung bedeutet Ladung. |
| Steuerung | evcc bietet die Modi `normal`, `holddischarge` und `charge` an. `/set` überträgt dafür die Werte 1, 2 und 3. `/mode` zeigt den angeforderten Modus. |
| Netzladung | Prüfe bei einem teilweise geladenen Akku unter Aufsicht mit kleiner Leistung, ob die gemessene Leistung negativ wird. Vergleiche sie mit **EVCC Angeforderte Ladeleistung** am HA-Gruppengerät. Der Sollwert ist beim Laden positiv. |
| Rückkehr | Nach Ende der Netzladung prüfe den vorherigen EMS-Modus am Gerät. Bei einer expliziten Entladesperre (2) gilt ohne optionalen Netzsensor ein Sollwert von 0 W. |

Auf der **Batterie-Seite → Netzladen** in evcc lässt sich anschließend das Preislimit einstellen. Bei einem Tarif mit 19 ct/kWh nachts und 30 ct/kWh tagsüber eignet sich zum Beispiel ein Limit von **19,5 ct/kWh** (0,195 €/kWh). Das Limit folgt dem gemeldeten Preis, auch außerhalb der Nachtstunden. Prüfe den maximalen Ladestand in der Batteriekonfiguration. Ob der Akku bis zum Ende des günstigen Zeitraums voll wird, hängt auch von der Ladeleistung und der fehlenden Energie ab.

## Wenn etwas nicht funktioniert

- **Keine Werte** – Prüfe den Broker, die Groß- und Kleinschreibung der Topics und die Kapazitäten. Fehlt bei nur einem Akku für 60 Sekunden ein aktueller SOC- oder Leistungswert, stoppt die Veröffentlichung der Gruppenwerte.
- **Messwerte vorhanden, aber keine Steuerung** – Prüfe bei mehreren Akkus die Systemquelle, die Schreibrechte für `/set` und den vollständigen Steuerblock. Die Integration benötigt zur Übernahme eine aktuelle EMS-Meldung des Zielgeräts aus den letzten fünf Minuten.
- **Verbindung aktiv ist aus** – Im Normalbetrieb ist das nach 45 Sekunden ohne Befehl üblich. Bei aktiver Steuerung erneuert der Watchdog den Befehl alle 15 Sekunden. Verwende für Befehle immer `retained: false`.
- **Sicherheitsabschaltung aktiv** – Prüfe Messwerte, MQTT und EMS-Modus am Gerät. Bei ausbleibender Erneuerung versucht die Integration nach 45 Sekunden, die Leistung auf null zu setzen und den alten Modus wiederherzustellen. Dazu muss der Broker erreichbar sein. Kontrolliere den Modus nach einem Ausfall manuell.

[Diagnose-Entitäten der Beta](https://github.com/Maverick3008/home-assistant-hoymiles-battery-mqtt/blob/v0.4.0-beta.2/BETA.md) · [Benutzerdefinierte Geräte in evcc](https://docs.evcc.io/de/user-defined-devices/) · [Hausbatterie und Netzladen](https://docs.evcc.io/de/features/battery/)
