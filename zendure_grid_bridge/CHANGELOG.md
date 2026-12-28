# 0.6.2 – Diagnose MQTT-Start

- Bei „MQTT-Dienst nicht verfügbar“ wird jetzt der Grund mitgeloggt (z. B. HTTP-Status des Supervisors, nicht unterstützter Broker, unvollständige Zugangsdaten). Keine Zugangsdaten im Log. Sonst keine Änderung.

# 0.6.1 – Standby-Korrektur (Feedback von Jörg)

- Vollständige Requests mit `inputLimit=0` und `outputLimit=0` akzeptieren `smartMode=1`, `smartMode=0` sowie fehlendes `smartMode`.
- Die bisherige Hyper-Aus-Codierung bleibt unverändert: `deviceAutomation`, `autoModelProgram=0`, `autoModel=0`, Lade- und Entladeleistung 0. Kein erfundener Sollwert, kein zusätzliches Kommando.
- Alle anderen Übersetzungs- und Schreibschutzregeln bleiben unverändert. `acMode` in Reports bleibt ein unveränderter originaler MQTT-Wert.
- Regressionstests für Standby, manuelles Ladeende und HTTP→MQTT, einschließlich ungültiger Befehle. Reale Geräteausführung noch zu prüfen.

# 0.6.0 – GRID-Entwicklungszweig

- Separate App-ID `zendure_grid_bridge`, getrennte Datenhaltung und Ports (8091/8791).
- Automatische MQTT-Dienstanmeldung über Supervisor, ohne manuelle Zugangsdaten.
- Ausschließlich lokale Hyper 2000 und direkte HTTP-Pfade. ZHA-Import, virtuelle Geräte-IPs, Kontoprüfung, Cloud- und FRITZ!Box-Funktionen entfernt.
- Always-on getAll alle 60 Sekunden, ohne zusätzliche Überwachung von ZHA.
- Optionale dauerhafte, geräte- und Controller-IP-gebundene Schreibfreigabe. Standard aus, Wiederaktivierung nur mit frischen Reports; bei Konfigurations-/Identitätskonflikten und Fehlern Widerruf.
- acMode und Leistungswerte unverändert; Diagnose mit Alter der jeweiligen Eigenschaft.
- Übernahme von Gerätesicherungen der 0.5.10 ohne virtuelle IPs, Zugangsdaten oder Freigaben.
- Unveränderte Befehlsübersetzung aus 0.5.10. Kein Praxis- oder Docker-Build-Test dieser Variante.
