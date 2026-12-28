# 0.6.0 – GRID-Entwicklungszweig

- Separate App-ID `zendure_grid_bridge`, getrennte Datenhaltung und Ports (8091/8791).
- Automatische MQTT-Dienstanmeldung über Supervisor, ohne manuelle Zugangsdaten.
- Ausschließlich lokale Hyper 2000 und direkte HTTP-Pfade. ZHA-Import, virtuelle Geräte-IPs, Kontoprüfung, Cloud- und FRITZ!Box-Funktionen entfernt.
- Always-on getAll alle 60 Sekunden, ohne zusätzliche Überwachung von ZHA.
- Optionale dauerhafte, geräte- und Controller-IP-gebundene Schreibfreigabe. Standard aus, Wiederaktivierung nur mit frischen Reports; bei Konfigurations-/Identitätskonflikten und Fehlern Widerruf.
- acMode und Leistungswerte unverändert; Diagnose mit Alter der jeweiligen Eigenschaft.
- Übernahme von Gerätesicherungen der 0.5.10 ohne virtuelle IPs, Zugangsdaten oder Freigaben.
- Unveränderte Befehlsübersetzung aus 0.5.10. Kein Praxis- oder Docker-Build-Test dieser Variante.
