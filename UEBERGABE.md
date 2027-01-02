# Zendure GRID MQTT Bridge – Entwicklerübergabe 0.6.17

**Stand: 01.01.2027 · Sepp (Sepp2812)**

Eigenständiges, bewusst schlankes Quellcodepaket für eine mögliche Weiterentwicklung durch Jörg (surfer1264) oder andere Interessierte. Lokaler MQTT/HTTP-Protokollübersetzer für ältere Hyper 2000; keine eigene Netzregelung. Der GRID-Controller bleibt unabhängig.

## Einstieg

- `zendure_grid_bridge/`: vollständige HAOS-App einschließlich Dockerfile, Abhängigkeiten, Weboberfläche, Konfiguration und Regressionstests.
- `repository.yaml`: bestehende Repository-Metadaten.
- `ENTWICKLER.md`: Architektur, relevante Module, Schnittstellen und Testanleitung.
- `INSTALLATION.md`: Installation und sichere Inbetriebnahme.
- `CHANGELOG.md` und `TECHNIK_*.md`: Entwicklungsgeschichte und technische Entscheidungen.
- `PRAXISTEST_0.6.16.md` und `REAKTIONSZEIT_0.6.16.md`: zusammengefasste Messwerte für die weitere Entwicklung.
- `LICENSE` und Lizenzdateien im Add-on: vorhandene MIT-Lizenzhinweise und Urheberangaben der Basis.

## Technischer Stand

0.6.17 entspricht funktional exakt der 0.6.16. Nur die beiden UI-Texte und Versionsnummern wurden geändert. Bedarfsabfragen, Sicherheitsversion 6, HTTP-/MQTT-Übersetzung und Schutzmechanismen bleiben bestehen. Keine Änderungen an der App für die Übergabe.

Offline-Prüfung:

```bash
cd zendure_grid_bridge
python -m unittest discover -s tests -v
node tests/ui_grid.js
```

218 Python-Tests und die DOM-Simulation sind im 0.6.17-Stand bestanden. Physische Messungen stammen aus 0.6.16; kein neuer HAOS-/Hardwaretest für das Textupdate. Weitere Entwicklung sollte die tatsächlich gemessene Verzögerung von Gerätequittierung, Report und physischer Leistung getrennt betrachten.

## Weitergabe und Herkunft

Sepp (Sepp2812) hat am 01.01.2027 ausdrücklich zugestimmt, seine eigenen Beiträge zur Zendure GRID MQTT Bridge unter der MIT-Lizenz zur Verfügung zu stellen. Nutzung, Veränderung, Weiterentwicklung und Veröffentlichung richten sich nach dem vollständigen MIT-Lizenztext in `LICENSE`. Der bisherige Bestätigungsvorbehalt ist damit erledigt.

Die bestehenden Lizenzdateien und Herkunftshinweise anderer Entwickler werden unverändert mitgeliefert. Der Sepp-Lizenztext liegt ebenfalls im App-Ordner, damit er auch bei separater Weitergabe der HAOS-App erhalten bleibt. Das Paket ist zur Weitergabe an Jörg vorbereitet; eine öffentliche Veröffentlichung wurde nicht vorgenommen.

Nicht enthalten: Node-RED-Flows, Controller-/Dashboard-Skripte, personenbezogene Konfigurationen, echte Gerätekennungen, Zugangsdaten, Backups oder Rohmitschnitte. Beispieladressen und Testdaten in der Testsuite sind synthetisch. Die beiden optionalen Cloud-/Router-Sperren und die Manager-Steuerung sind ab Werk deaktiviert; keine Leistungsbefehle ohne ausdrückliche Schreibfreigabe. 
