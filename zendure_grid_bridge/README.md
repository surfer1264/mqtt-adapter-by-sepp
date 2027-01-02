# Zendure GRID MQTT Bridge 0.6.17

Experimentelle lokale MQTT/HTTP-Bridge für Zendure GRID und Hyper 2000, ohne eigene Leistungsregelung. Standardport 8091, Ingress 8791, automatische Brokerdaten, getAll alle 60 Sekunden.

Neu in 0.6.17: nur Anzeigetexte: „Cloud-MQTT freigeben“ und „getAll / 60 s“. Bedarfsabfragen, Regelprotokoll und Sicherheitsversion 6 unverändert. Kein neuer Hardwaretest erforderlich, Offline-Prüfung siehe TESTBERICHT.txt.

Neu in 0.6.16: getrennte Gerätequittung und reale Standby-Bestätigung. Ein einstufiger Aus-Befehl aus Modell 8 bei bestätigten Null-Limits kann nach passender positiver Gerätequittung HTTP 200 mit `applied: null` zurückgeben; realer Stillstand wird separat aus frischen MQTT-Reports bestätigt. Unklare Vorprüfung und Mehrschritt-Stop bleiben streng; keine künstlichen Messwerte oder zusätzlichen Steuerbefehle. Option `standby_ack_enabled` (standardmäßig ein). Beim Wechsel von älteren Sicherheitsversionen einmal neu freigeben (Sicherheitsversion 6). Die 0.6.16 wurde anschließend auch im konkreten Drei-Hyper-Aufbau erprobt.

Neu in 0.6.15: rein passive Diagnose von `properties/energy` während des manuellen MQTT-Mitschnitts, inklusive Häufigkeit der Leistungsfelder. Keine Verwendung zum Steuern oder Bestätigen und keine zusätzlichen MQTT-Abfragen gegenüber 0.6.14. Fortbestehende Sicherheitsversion 5. Nur offline getestet.

Neu in 0.6.14: begrenzte zusätzliche getAll-Leseabfragen bei aktiver Steuerung bzw. offenem Standby. Bestätigungsabfrage nach Gerätequittung; keine zusätzlichen Steuerbefehle und keine vorgetäuschte Standby-Bestätigung. Optional in der App-Konfiguration (standardmäßig aktiv). Schreibfreigabe nach Update einmal neu setzen (Sicherheitsversion 5). Nur offline getestet.

Neu in 0.6.13: reine Zeitdiagnose der HTTP-Reportabfragen im manuellen Mitschnitt – Serverdauer, Lock-Wartezeit, ausgelieferte Werte und Alter der MQTT-Daten. Keine zusätzlichen MQTT-Befehle. Regelprotokoll und Sicherheitsprüfungen unverändert zu 0.6.12.

Neu in 0.6.12: beschleunigte initiale Standby-Vorprüfung bei aktuellen bestätigten Null-Limits aus einer ununterbrochenen gleichgerichteten Automatik-Regelphase. Bei einem Upgrade von älteren Ständen als 0.6.12 Schreibfreigabe einmal erneut ausdrücklich setzen. Nur offline getestet.

Neu in 0.6.11: MQTT-Testmitschnitt manuell starten, stoppen und speichern; standardmäßig aus.

Neu in 0.6.10: Übersicht mit Sperr- und Manager-Status, automatische lesende Abfragen, erweiterte Cloud-Diagnose und aufklappbare IP-Verwaltung.

Seit 0.6.9: optionale Cloud-MQTT-Sperre am HA-Host, manuelle Cloud-IP-Verwaltung, FRITZ!Box-Internetzugang der Hyper über HA FRITZ!Box Tools und manuell bestätigter Zendure Manager OFF-Schalter. Alle drei Optionen standardmäßig AUS. Keine automatische Rückschaltung auf SMART.

Schreibübersetzung, reale Standby-Prüfkriterien und Messwerte unverändert zu 0.6.15. Lediglich die HTTP-Quittierung des eng begrenzten Aus-Befehls ist früher möglich. Details im Reiter Dokumentation. Nur offline geprüft; HAOS-Build, reale Router-/Firewall-Wirkung und Hardware noch ungeprüft.
