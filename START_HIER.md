# Zendure GRID MQTT Bridge 0.6.17 – Gesamtpaket mit Entwicklerunterlagen

Stand: 01.01.2027. Basis ist die getestete 0.6.16. Nur zwei Anzeigetexte und Versionsangaben wurden aktualisiert. Alle Funktionen bleiben unverändert.

Für Jörg: zuerst [UEBERGABE.md](UEBERGABE.md) lesen. Die neue Messwertzusammenfassung steht in [REAKTIONSZEIT_0.6.16.md](REAKTIONSZEIT_0.6.16.md).

## Inhalt
- `zendure_grid_bridge/`: vollständige lokale HAOS-App, Dockerfile, Python-Quellen, Weboberfläche, Übersetzungen, Konfiguration, Lizenzen und Test-Suite.
- `repository.yaml`: Repository-Metadaten des bestehenden HAOS-Entwicklungsstands.
- `ENTWICKLER.md`: Architektur, Einstieg in den Code, HTTP-/MQTT-Vertrag und Testanleitung.
- `PRAXISTEST_0.6.16.md`: anonymisierte Vergleichsergebnisse aus realem Betrieb mit 4.500 und 6.000 ms.
- `CHANGELOG.md` und `TECHNIK_0.6.*.md`: Entwicklungshistorie.
- `INSTALLATION.md` und `zendure_grid_bridge/TESTBERICHT.txt`: Installation und Offline-Prüfung.

Keine Controller-/Dashboard-Skripte, keine individuellen Konfigurationsdateien, keine echten MQTT-Rohmitschnitte oder Zugangsdaten.

## Einstieg
- Zur Codeprüfung zuerst `ENTWICKLER.md` lesen.
- Für lokale Installation nur den Ordner `zendure_grid_bridge` in die HAOS-Add-ons-Freigabe kopieren. Nicht die gesamte ZIP-Datei in dieses Verzeichnis extrahieren, wenn darin bereits andere Apps liegen.
- Vor Upgrade die aktuelle Regelung sicher beenden, Bridge auf Nur Lesen stellen, Konfiguration sichern. Nach dem Update den Schreibweg prüfen und bei Nur Lesen nach bestätigter exklusiver GRID-Regelung erneut freigeben. Sicherheitsversion 6 bleibt unverändert. Nur eine Regelung darf Leistungsbefehle senden.
- Der 6-s-Takt ist eine Einstellung des externen Controllers, nicht der Bridge. Er wird von diesem Paket nicht verändert.

Die 0.6.16 wurde offline und in einem konkreten Drei-Hyper-Aufbau getestet. Die bisherigen Fehler waren bei 6.000 ms im beobachteten Zeitraum nicht mehr vorhanden. Das ist keine Garantie für jede Lastsituation oder Firmware.
