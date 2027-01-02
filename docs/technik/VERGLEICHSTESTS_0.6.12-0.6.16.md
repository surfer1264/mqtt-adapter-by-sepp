> **Archiv.** Frühere INSTALLATION.md aus dem 0.6.17-Paket, unverändert aufbewahrt wegen der Vergleichstest-Anleitungen 0.6.12–0.6.16. Aktuelle Installation und Bedienung: [Benutzerhandbuch](../../zendure_grid_bridge/DOCS.md).

# Zendure GRID MQTT Bridge 0.6.17 – Update und Test

## Update der lokalen 0.6.16 / Neuinstallation

0.6.17 ist ein reines Textupdate. Keine Controller-Neukonfiguration und kein erneuter Reaktionszeit-Volltest nötig. Sicherheitsversion 6 bleibt unverändert.

1. MQTT-Testmitschnitt und Gerätesicherung speichern. GRID-Regelung zunächst sicher beenden bzw. pausieren und prüfen, dass die tatsächlichen Lade-/Entladeleistungen sicher sind. Bridge-Abschaltung allein stoppt keine Leistung.
2. In der alten GRID-Bridge „Alle auf Nur Lesen“ klicken und alte GRID-Bridge stoppen. Die separate interne Zendure HA MQTT Bridge nicht parallel starten. Falls sie eine Host-Cloud-Sperre verwaltet, Übergang überwachen: die alte eigene Sperre unabhängig von der neuen, ihre Regel-Lease läuft ohne Erneuerung binnen 5 Minuten aus. Keine fremden Regeln löschen.
3. ZIP entpacken. Den enthaltenen Ordner **zendure_grid_bridge** in die Samba-Freigabe **addons** kopieren und den alten gleichnamigen lokalen Ordner ersetzen.
4. HA → Einstellungen → Apps → App-Store → Drei-Punkte-Menü → Nach Updates suchen. Die lokale Zendure GRID MQTT Bridge **0.6.17** aktualisieren. Nicht deinstallieren, damit die Gerätezuordnung erhalten bleibt.
5. In der App-Konfiguration die drei optionalen Funktionen nach Bedarf aktivieren: `cloud_mqtt_test_enabled`, `wan_control_enabled`, `manager_control_enabled`. Wenn nftables eine Berechtigungsfehlermeldung liefert, Schutzmodus/Berechtigungen prüfen; nicht pauschal andere Sicherheitsfunktionen ausschalten. Für die HA-Core-Aktionen ist der Supervisor-API-Zugriff erforderlich, für Cloud-MQTT die lesbare Zendure-HA-Konfiguration. Jede Funktion erst nach eigener Prüfung aktiv nutzen.
6. Bridge starten; MQTT verbunden und alle Reports abwarten. Adressen bleiben gleich: HA-IP:8091/hyper01 usw. Sicherheitsversion 6 bleibt unverändert. Wenn der Schreibweg gesperrt ist, die geprüften Geräte und die Controller-IP erneut freigeben; nie eine ungeprüfte gespeicherte Freigabe übernehmen. Nur bei bestätigtem Manager OFF und deaktivierten weiteren Leistungsregelungen.

## Cloud-Wartung und GRID-Freigabe

In 0.6.10 zeigt die **Übersicht** die bestätigte eigene Cloud-MQTT-Sperre, den FRITZ!Box-Status und den Manager-Modus. Bei aktivierten Optionen erfolgen automatische lesende Statusabfragen (Cloud 60 s, FRITZ!Box 45 s, Manager 30 s bei geöffneter Oberfläche; zusätzliche manuelle Abfrage möglich). Unbekannte oder veraltete Zustände werden gekennzeichnet. Die IP-Verwaltung im Bereich Cloud-Wartung ist aufklappbar. Die Bridge führt durch diese Anzeige keine automatischen Schaltbefehle aus.

- **Zendure Manager:** Bei gestoppten anderen Regelungen und gesperrtem GRID-Schreibweg Status abfragen, Manager auf OFF stellen, tatsächlichen Zustand prüfen. Official Zendure-HA bleibt aktiv. Bei erneutem SMART durch Node-RED oder andere Automationen droht Doppelregelung; die Bridge schaltet nicht automatisch erneut OFF. Alle weiteren Node-RED-/HA-Automationen deaktivieren, die Leistungsbefehle senden oder die Regelung wieder aktivieren könnten. Vollständige lokale Konfiguration prüfen.
- **FRITZ!Box:** Die Home-Assistant-Integration FRITZ!Box Tools muss die Hyper-Gerätetracker mit IP, MAC und eindeutigem Internetzugangsschalter anbieten. Geräte erkennen, MAC und IP mit der FRITZ!Box vergleichen, Zuordnung einmal ausdrücklich bestätigen. Anschließend ausgewählte Hyper sperren/freigeben und die Rückmeldung prüfen. Ein gesperrter FRITZ!Box-Schalter bleibt auch nach App-Stopp gesperrt.
- **Cloud MQTT:** Cloud-Ziele prüfen, öffentliche Hersteller-DNS-Adressen und Port kontrollieren, ausdrücklich sperren. Anzahl beobachteter Verbindungen kann 0 sein; das ist kein Nachweis für bereits blockierten Verkehr. Aktiven Status und aktuelle Reports abwarten. Optionale IP-Liste erlaubt bestätigte manuelle IPs und ausgeschlossene DNS-Ziele. Andere Prozesse mit dem gleichen Ziel/Port können mitbetroffen sein. Die Sperre gilt auf dem HA-Host und umfasst nicht alle Zendure-HTTPS-/Firmwareverbindungen.
- Erst nach bestätigtem Manager OFF und deaktivierten weiteren Leistungsregelungen Schreibweg für die benötigten Speicher und geprüfte Controller-Shelly-Quell-IP freigeben. Nur GRID darf regeln. Alle bisherigen Schreibschutzmechanismen bleiben bestehen. Die Bridge stellt keine automatische Exklusivität des Managers her.
- Nicht gleichzeitig die interne MQTT Bridge oder weitere Apps dieselben Cloud-/Router-Sperren verwalten lassen. Eine Sperre der Internetverbindung direkt am Hyper ist unabhängig von der Host-Sperre der ZHA-MQTT-Verbindung.

## MQTT-Testmitschnitt (optional)

Unter **Diagnose** bei Bedarf auf **Mitschnitt starten** klicken. Die Aufzeichnung ist nach einem App-Neustart aus. **Mitschnitt stoppen** beendet ausschließlich die Aufzeichnung; das MQTT-Gerätemonitoring und die GRID-Regelung laufen weiter. Anschließend den Mitschnitt als JSON speichern. Vor einem neuen Start wird das Ersetzen des vorherigen Mitschnitts ausdrücklich bestätigt. Der RAM-Inhalt geht bei App-Neustart verloren.

## Vergleichstest 0.6.16 – Keine Shelly-Neukonfiguration (historisch)

- Bestehende Shelly-Skripte, KVS und 4.500-ms-Intervall für den isolierten Test unverändert lassen. Für einen späteren getrennten Test kann der Controller-Takt im Configurator auf 6.000 ms geändert werden; dies ist keine Voraussetzung für das Update.
- Nach gesichertem Update, bestätigtem Manager OFF und Prüfung der Sperren die exklusive GRID-Regelung wieder freigeben. Jörgs Berichtsstatistik und unseren MQTT-Mitschnitt im normalen, beaufsichtigten Betrieb etwa 10–15 Minuten parallel laufen lassen, sofern die Regelung stabil ist. Keine manuelle Lastserie erzwingen.
- Diagnose: „Standby · quittiert, Stillstand offen“ und „Standby · nachträglich real bestätigt“ getrennt betrachten. Ein HTTP 200 mit `applied: null` bestätigt nur die erfolgreiche Gerätequittung, NICHT physische 0 W. Realzustand und Controller-Log kontrollieren. Fehlende Quittung, unklare Limits oder ausbleibende reale Bestätigung bleiben eigene Fehlerfälle.
- Bei Auffälligkeiten sichere Leistung prüfen, GRID-Regelung beenden und Schreibweg sperren. Option `standby_ack_enabled: false` stellt nach App-Neustart das bisherige strenge HTTP-Verhalten her; keine Änderung der übrigen Funktionen. Sicherheitsversion 6 bleibt dabei bestehen.
- Bei normalem Betrieb beide Protokolle speichern. Ein kürzerer Mitschnitt genügt. Die neue Version behebt nicht automatisch die übersprungenen Takte bei drei regulären Nichtnull-Befehlen.

## Vergleichstest 0.6.15 (historisch)

- Der neue Diagnosepfad ändert keine Soll-/Ist-Werte und sendet weder zusätzliche Leseanfragen noch zusätzliche Schreibbefehle. Die bisherige 0.6.14-Kommunikation bleibt bestehen. Ein MQTT-Abonnement ist kein `getAll`-Befehl.
- Mitschnitt manuell starten, bei „Energie-Topic-Abonnements“ auf 3 / 3 achten. Jörgs Controller normal laufen lassen; keine Lastsprünge oder manuelle Ladeversuche erzwingen. Ca. 15–20 min (früher speichern, wenn der Ringpuffer fast voll ist).
- „properties/energy · Meldungen“ und „davon mit numerischen Leistungsfeldern“ beobachten. Wenn trotz normaler Aktivität keine Meldungen ankommen, ist das ebenfalls ein Ergebnis; keine zusätzlichen HEMS-Befehle senden, um das Topic zu erzwingen.
- Mitschnitt stoppen, JSON speichern. Optional Jörgs im selben Zeitraum aufgezeichnetes Controller-Log sichern. Die neuen Feldwerte, Zeitabstände und Cache-Alter sind Diagnose und kein Nachweis physischer Messwerte. Ist-Leistungen in der HTTP-API bleiben unabhängig davon unverändert.
- App- und Controller-Konfiguration unabhängig sichern; dieses Paket enthält keine Controller-Konfigurationsdaten.

## Vergleichstest 0.6.14 (historisch)

Die App-Option `adaptive_refresh_enabled` ist standardmäßig aktiv. Sie kann auf false gestellt werden, falls die zusätzlichen Lesereports die reale Kommunikation belasten. In diesem Fall gilt wieder die bisherige Abfragestrategie (inkl. unveränderter 60-s-Abfrage); Sicherheitsversion 5 bleibt. Die Funktion verändert keine Sollwerte.

- Controller-Einstellungen zunächst unverändert lassen. 10–15 Minuten beaufsichtigten normalen Betrieb mit Mitschnitt und Controller-Log erfassen. Keine erzwungenen Lastsprünge nötig.
- Unter Diagnose die Zähler „Zusätzliche getAll-Bedarfsabfragen“, fehlgeschlagene Bedarfsabfragen, Standby noch offen und HTTP-Reportwerte vergleichen. Ein geringerer Standby-504-Anteil und aktuelleres MQTT-Empfangsalter sind erwartete, nicht garantierte Effekte.
- Bei auffälliger Regelung Test sicher beenden, Leistungszustand prüfen und Mitschnitte speichern. Keine gleichzeitige Regelung durch ZHA/Node-RED und GRID.

## Vergleichstest 0.6.13 (historische Zeitdiagnose)

- Jörgs Controller-Berichtsstatistik muss bereits mitschreiben. Den neuen MQTT-/HTTP-Mitschnitt in der Bridge starten und Startzeit notieren. 15–20 Minuten regulären Betrieb beobachten; möglichst Phasen mit drei aktiven Hyper und einzelne aktive Hyper vergleichen, ohne zusätzliche Last oder Reglerwechsel zu erzwingen.
- In **Diagnose** prüfen, dass „HTTP-Reportabfragen“ ansteigt. „Ø Serverzeit“, „längste Serverzeit“ und „ältester Leistungswert“ sind zusammengefasste Messwerte seit Beginn des Mitschnitts. Die tatsächliche Messwertaktualität am Hyper kann vom MQTT-Empfangsalter abweichen; Serverzeit enthält weder Verbindungsaufbau noch den gesamten Netzwerk-Roundtrip zum Shelly.
- Mitschnitt stoppen und JSON speichern. Zeitgleich Jörgs Controller-Rohlog (`.log.gz`) für den überlappenden Zeitraum speichern. Keine parallelen Schreibtests, Änderungen der Reglereinstellungen oder zusätzliche aktiven Diagnosen. Den RAM-Ringpuffer (16.000 Ereignisse) im Blick behalten; die neue Lesediagnose erzeugt zusätzliche Einträge.
- Diagnose-Update allein behebt weder übersprungene Regeltakte noch die verzögerte Standby-Bestätigung. Ein möglicher anderer Regeltakt muss mit Jörg getrennt abgestimmt werden. Keine HTTP-200-Antwort für einen noch nicht bestätigten Standby-Zustand vortäuschen.

## Kurzer Vergleichstest und Rückkehr

**0.6.12:** Kontrollierter kurzer Test mit laufendem Mitschnitt. Im Diagnosebereich auf den Zähler „Standby · Schnellpfad bei bestätigten Null-Limits“ achten. Ein beschleunigt gesendeter Aus-Befehl ist noch kein bestätigter Stillstand. Tatsächliche Leistungen am Hyper bzw. HA kontrollieren; bei unerwarteten Leistungen Test beenden, sicheren Zustand überprüfen und erst dann zur bekannten Regelung wechseln. Eine Bridge-Abschaltung alleine beendet keine physische Leistung.

- GRID-Leistung und Standby-Verhalten wie in 0.6.8 testen. Bei unerwarteter Leistung abbrechen und auf bekannte sichere Regelung zurückkehren. Die Vor-Nullsetzung aus 0.6.6 bei aktiver Automatik ist nicht auf Hardware bestätigt.
- Bei Bedarf vor dem Test den MQTT-Testmitschnitt manuell starten; nach dem Test stoppen und speichern, bevor die Bridge gestoppt wird.
- GRID-Regelung sicher beenden, tatsächliche Leistungswerte kontrollieren, „Nur Lesen“. Vor Rückkehr zu ZHA die GRID-Bridge stoppen; die eigene Cloud-Sperre endet ohne Erneuerung spätestens nach 5 Minuten (oder ausdrücklich freigeben, falls gewünscht). FRITZ!Box-Sperren nicht automatisch verändern.
- Bestehende ZHA-Regelung und Node-RED-Flows anschließend manuell wieder aktivieren, keine Doppelregelung. Wenn lokale Cloud-Sperre weiter benötigt wird, vor Rückkehr die zuständige Sperrverwaltung prüfen und kontrolliert wiederherstellen.

## Neuinstallation

Mosquitto muss laufen, Hyper bereits lokal eingerichtet. App-Ordner wie oben in addons kopieren, lokale App im Store installieren, starten und Oberfläche öffnen. Unter Einrichtung Geräte anhand geprüfter MQTT-Zuordnung übernehmen oder Gerätesicherung importieren. MQTT-Verbindungsdaten werden automatisch vom Supervisor bezogen. Standardport 8091.

**Wichtig:** Diese App verändert weder die interne Zendure HA MQTT Bridge noch Shelly-Skripte. Dieses Entwicklerpaket enthält ausschließlich Bridge-Quellcode und Dokumentation; keine Controller-Skripte oder persönlichen Konfigurationen. Softwaretests ersetzen den Test an realer Hardware nicht.
