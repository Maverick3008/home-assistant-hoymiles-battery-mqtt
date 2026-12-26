# evcc · Diagnose und Wiederanlauf / Diagnostics and recovery

## MQTT-Schreibfehler und Wiederanlauf / MQTT writes and recovery

Pro Steuerungsversuch gelten maximal 10 Sekunden. Bei bestehender Verbindung und frischen Messwerten folgen bis zu drei Wiederholungen mit je einer Sekunde Pause. Nur ein neuer evcc-Befehl verlängert die 45 Sekunden. Ein Moduswechsel verwirft ausstehende Wiederholungen. Bei unverändertem Sollwert im MQTT-Modus erfolgt die Auffrischung nach etwa 20 Sekunden. Nach dem vierten Fehler versucht die Integration, 0 W und den vorherigen EMS-Modus einzustellen.

Nach einem HA-Neustart darf ein lokal gespeicherter EMS-Rückkehrmodus für dieselbe Gruppe und dieselben Steuerziele aushelfen, wenn er jünger als fünf Minuten ist. Es braucht aktuelle Messwerte aller Akkus und einen neuen evcc-Befehl. Die Integration speichert keinen Ladeauftrag.

Each control attempt has a 10-second limit. With fresh readings and a connected broker, up to three retries follow at one-second intervals after failure. Only fresh evcc commands renew the 45-second deadline. Mode changes cancel pending retries. Unchanged setpoints in MQTT mode refresh after about 20 seconds. On the fourth failure the bridge attempts zero power and EMS restoration.

After HA restarts, a saved EMS return mode less than five minutes old can be used for the same group and targets. Live readings from all members and a new evcc command are required. No charging command is stored.

## Kurzer evcc-Neustart / Short evcc restart

Beim Wechsel von Netzladung auf Normalbetrieb fordert die Integration sofort 0 W an und hält den MQTT-Modus für 30 Sekunden. Auch ein planmäßiges Ladeende hat diese kurze Entladesperre. Ein erneuter Ladebefehl innerhalb der Frist setzt die Ladung ohne erneute EMS-Übernahme fort. Wiederholte Normalbefehle verlängern die Frist nicht. Ohne Folgeauftrag kehrt der Akku in den vorherigen EMS-Modus zurück. Bei fehlender Verbindung, veralteten Messwerten oder einem HA-Neustart bietet diese Pause keinen Schutz. Prüfe die gemessene Leistung.

When grid charging switches to normal, the bridge requests 0 W immediately and keeps control for 30 seconds, including at a scheduled stop. Charging can resume during that window without another EMS takeover. Repeated normal commands do not extend the window. Otherwise the previous EMS mode is restored. The pause does not cover lost connections, stale telemetry or HA restarts. Verify actual power.

## EVCC-Diagnose am Gruppengerät / Group diagnostics

Bei aktivierter EVCC-Option erscheinen automatisch zehn Diagnose-Entitäten. Die Anzeigen beschreiben die lokale Steuerung. Prüfe die tatsächliche Ladeleistung und den EMS-Modus separat am Gerät. Der Zeitstempel wird nach einem Neustart erst mit dem nächsten gültigen Befehl gesetzt.

With evcc enabled, ten diagnostic entities appear on the group device. They describe local control. Verify actual power and EMS mode separately. The last command timestamp is unknown after startup until a valid command arrives.

| Entität | Bedeutung | Meaning |
| --- | --- | --- |
| EVCC Steuerung aktiv | Die Integration hat die Steuerung übernommen. | Local control is active. |
| EVCC Betriebsmodus | Normalbetrieb, Entladesperre oder Netzladung | Normal, discharge hold or grid charge |
| EVCC Angeforderte Ladeleistung | Summe der gesendeten Sollwerte in W, Laden positiv | Combined requested watts, positive for charging |
| EVCC Letzter Steuerbefehl | Zeitpunkt des letzten gültigen Befehls inklusive Wiederholungen | Last valid command including renewals |
| EVCC MQTT-Schreibfehler seit Start | Fehlgeschlagene Steuerungs- und Rückstellversuche seit Integrationsstart | Failed control and restore attempts since integration startup |
| EVCC Letzter MQTT-Schreibfehler | Zeitpunkt des letzten Fehlversuchs | Last failed attempt |
| EVCC Verbindung aktiv | MQTT verbunden und gültiger Befehl in den letzten 45 s. Im Normalbetrieb ohne Wiederholungen ist Aus erwartbar. | Broker connected and valid command within 45 s. Off is expected during idle periods without renewals. |
| EVCC Sicherheitsabschaltung aktiv | Auftrag abgelehnt, abgebrochen oder Rückstellung ausstehend. Bleibt bis zum erfolgreichen Befehl aktiv. | Command rejected, aborted or restoration pending. Cleared by a successful command. |
| EVCC Entladesperre aktiv | Haltemodus (2) einschließlich der 30-Sekunden-Pause | Hold mode (2), including the 30-second pause |
| EVCC Grund der Sicherheitsabschaltung | Befehlsfehler, Zeitüberschreitung, MQTT, Messwerte, Steuerziel, EMS, Schreibfehler oder offene Rückstellung | Command, timeout, MQTT, readings, target, EMS, write or pending restoration |


## EVCC einrichten

1. Sichere den bisherigen Integrationsordner. Entpacke das Release-Archiv, ersetze nur `custom_components/hoymiles_mqtt_battery` unter deiner HA-Konfiguration und starte Home Assistant neu. Behalte den vorhandenen Eintrag. Für einen Rückwechsel zuerst EVCC auf Normal stellen, dann den gesicherten Ordner wiederherstellen und neu starten.
2. Prüfe Kapazitäten und Leistungsrichtung. Wähle in den Optionen die Systemquelle. Für ein gekoppeltes System trägst du die Master-Seriennummer ein. Bei mehreren Geräten liefert `auto` nur Messwerte. Wähle `independent` ausschließlich für getrennt steuerbare Geräte. Für einen Einzelakku reicht `auto`.
3. Deaktiviere konkurrierende Steuerungen. Starte im EMS-Modus `general` oder `tou_plan`. Aktiviere EVCC und wähle die gesamte Ladeleistung (Vorgabe 500 W, maximal 2000 W). Prüfe die zulässige Leistung deiner Geräte. Erlaube per Broker-ACL nur EVCC, auf das Set-Topic zu schreiben.
4. Übernimm [das Beispiel](../examples/evcc.yaml) in die vorhandenen Abschnitte deiner EVCC-Konfiguration. Verwende denselben Broker und ersetze FIRST_SERIAL überall durch die Seriennummer des **ersten konfigurierten Akkus** ohne MSA-, auch wenn ein anderer Akku Master ist. Entferne doppelte Batteriezähler. Verwende eine EVCC-Version mit batteryModes und watchdog.
5. Prüfe zunächst ohne batteryMode und batteryModes die Messwerte (Entladen positiv, Laden negativ). Ergänze dann beide Felder, starte EVCC neu und teste unter Aufsicht mit geringer Leistung. Prüfe am Zähler, dass Normal die Ladung beendet. Setze erst danach den Preis und Ziel-SOC für Netzladung in EVCC. Die Integration enthält keinen festen Tarif.

Bei Entladesperre fordert die Integration 0 W an. Für PV-Laden während der Sperre kannst du optional die Entitäts-ID eines aktuellen Netzleistungssensors in W angeben (Bezug positiv, Einspeisung negativ). Die Regelung lässt 100 W Reserve. Kurzzeitiger Netzbezug ist möglich. Bei fehlendem oder mindestens 15 Sekunden altem Netzsignal bleibt der Sollwert bei 0 W.

## EVCC setup and protocol

Back up and replace the component as described below. Keep competing automations off and start in general or tou_plan. Enable evcc in settings. Select the master serial for coupled units, independent for separate batteries only. Auto with multiple units is read-only. Independent units divide the 500 W default group limit equally, rounded down (configurable 1–2000 W total). Check equipment limits. Merge [the example](../examples/evcc.yaml) into an evcc installation supporting batteryModes and watchdog on the same broker. Replace FIRST_SERIAL with the first configured serial without MSA-. Restrict write access to evcc. Test metering first, then control at low power under supervision. Configure price and charge target in evcc.

Under hoymiles/evcc/FIRST_SERIAL the bridge publishes power in W (positive discharge), capacity in kWh, weighted soc in percent and requested mode every 5 seconds. Send non-retained numeric commands to set. Mode 1 restores the previous EMS mode after the transition described above, 2 holds at zero or tracks surplus with an optional grid sensor (W, positive import, 100 W margin), 3 requests charging. Transient import is possible during surplus tracking. Other values release control. Mode is not hardware acknowledgement.

The watchdog repeats active commands every 15 seconds. The bridge checks every 5 seconds and attempts zero power and EMS restoration after 45 seconds without renewal or 60 seconds without fresh SOC or power from any member. A recent live EMS report takes priority over recovery data. Retained replays are ignored. While disconnected restoration waits for reconnection. Verify the device timeout and restore the EMS manually if needed. Direct MQTT publishers bypass the integration lock.

**Grenzen der Steuerung** – Der gemeldete Modus bestätigt keine Geräteaktion. Nach 45 Sekunden ohne EVCC-Signal oder 60 Sekunden ohne aktuelle Leistung oder SOC versucht die Integration beim nächsten 5-Sekunden-Check, auf 0 W und den vorherigen EMS-Modus zurückzustellen. Dafür muss MQTT erreichbar sein. Prüfe nach einem HA-Absturz den EMS-Modus am Gerät. Direkte MQTT-Befehle anderer Anwendungen kann die Integration nicht sperren.

## Installation and rollback


Download the release ZIP and back up the installed component. Replace only
`custom_components/hoymiles_mqtt_battery` under the Home Assistant configuration
directory and restart. Keep the existing entry. Restore the previous component
and restart to roll back. Set evcc to normal and verify the EMS mode before rolling back.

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
