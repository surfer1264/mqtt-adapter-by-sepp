# Entwicklerhinweise – Zendure GRID MQTT Bridge 0.6.17

Die 0.6.17 ändert gegenüber der 0.6.16 nur zwei UI-Texte und die Versionsnummer. Bedarfsabfragen bleiben aktiv, sofern konfiguriert.

## Ziel und Architektur

Protokollübersetzer ohne eigenen Leistungsregler. Ein externer GRID-Controller spricht virtuelle Hyper-HTTP-Endpunkte an; die Bridge übersetzt freigegebene Befehle in lokales MQTT und stellt echte MQTT-Reports als HTTP-Daten bereit. Die Zendure-HA-Integration kann für bestehende Entitäten und Historie aktiv bleiben, ihr Manager muss jedoch für GRID-Regelung auf OFF stehen. Alle weiteren steuernden Automationen müssen deaktiviert sein.

```text
GRID-Controller
  | HTTP (8091), pro Hyper eigene Route
  v
Facade / Bridge (Identität, Freigabe, Transaktion, Reportcache)
  | MQTT über lokalen Broker
  v
Hyper 2000

HA-Ingress (8791) -> Status, Konfiguration, Diagnose, optionale Sperren
```

## Verzeichnis und Einstiegspunkte

| Datei | Zweck |
|---|---|
| `bridge.py` | HTTP/MQTT-Kommunikation, Reportcache, Gerätezuordnung, Freigabe, Transaktionen, Abfragen, Startpunkt |
| `translator.py` | Prüfung und Übersetzung der unterstützten Befehle nach MQTT |
| `trace_monitor.py` | Begrenzter pseudonymisierter RAM-Mitschnitt mit manueller Start-/Stopp-Steuerung |
| `grid_access.py`, `access_store.py` | Optionale Zugangskontrollen und Gerätezustände |
| `cloud_mqtt_guard.py`, `cloud_mqtt_probe.py` | Cloud-MQTT-Sperre und Zielprüfung |
| `wan_control.py` | Optionale FRITZ!Box-Geräte-Internetkontrolle |
| `zha_identity.py`, `supervisor_api.py` | Zendure-HA-Zuordnung und Supervisor-Zugriff |
| `index.html`, `translations/de.yaml` | Bedienoberfläche und Übersetzungen |
| `config.yaml`, `Dockerfile` | HAOS-App, Optionen, Build-Definition |
| `tests/` | Python-Regressionsprüfungen und JavaScript-DOM-Simulation |

## Schnittstellen

- Gerätepfad z. B. `http://<HA-IP>:8091/hyper01/properties/report`, Steuerung per POST `/hyper01/properties/write`. Die tatsächlich konfigurierten Slugs können abweichen; Zuordnung anhand realer Seriennummer/Produkt-/Geräte-ID.
- Schreibbefehle nur bei expliziter Freigabe, passendem Quellnetzwerk/Quell-IP, lokalem MQTT-Broker, frischem Report und eindeutiger Route. Nicht berechtigte Befehle nicht weiterleiten.
- Leistungsübersetzung: unterstützte Automationsmodi Laden, Entladen und Standby; MQTT-Schreiben mit QoS 1 und ohne Retain. Der Geräte-ACK ist nicht gleich der Broker-PUBACK und kein physischer Leistungsnachweis.
- Neue HTTP-Antwort ab 0.6.16 für einen eng begrenzten, einstufigen Aus-Befehl bei nachgewiesenen Null-Limits: `success: true`, `status: "device_confirmed"`, `applied: null`, `standbyPending: true`. Physischer Stillstand: `status: "state_confirmed"`, `applied: true`. Unklare Vorprüfung und Mehrschritt-Stop bleiben streng; keine bloße Brokerquittung als Gerätebestätigung. Siehe TECHNIK_0.6.16.md.
- Reportwerte bleiben MQTT-basiert, keine aus Sollwerten erfundene Leistung. Der HTTP-acMode wird aus vergleichbaren tatsächlichen Leistungswerten abgeleitet; widersprüchliche oder zeitlich nicht vergleichbare Werte können HTTP 503 erzeugen.
- GetAll periodisch alle 60 s plus begrenzte bedarfsabhängige Leseabfragen (Option). Keine eigenständige Leistungsregelung oder aktive Parallelisierung im Controller.
- `properties/energy` ausschließlich Diagnose, nicht Grundlage der Steuerung.
- Konfigurationsoption `standby_ack_enabled: false` schaltet auf strengen 0.6.15-HTTP-ACK-Pfad zurück; Freigabeversion 6 bleibt. Standard true für 0.6.16.

## Offline-Entwicklung

Reproduzierbare lokale Prüfung mit Python 3.12 (wie das Docker-Image) und Node.js. Die Tests verwenden simulierte MQTT-Geräte und lokale HTTP-Loopback-Verbindungen. Es ist weder ein echtes HAOS noch ein MQTT-Broker erforderlich.

```bash
cd zendure_grid_bridge
python -m unittest discover -s tests -v
node tests/ui_grid.js
```

Erwartet: 218 Python-Prüfungen und erfolgreiche DOM-Simulation. Zur Produktion benötigt das vorhandene Dockerfile Python 3.12, paho-mqtt 2.1.0, nftables/iproute2 sowie die HAOS-Supervisor-Umgebung. Kein produktiver Standalone-Betrieb ohne Supervisor aus diesem Paket versprochen. Docker-Build ist in dieser Offline-Prüfung nicht erneut ausgeführt worden. Lizenzen und bestehende Herkunftsnachweise bleiben unverändert.

## Weiterentwicklung

- Das jüngste Realergebnis: kein Taktüberspringen und kein HTTP-Schreibfehler mit drei Hyper 2000 bei 6.000 ms im getesteten Fenster.
- Zeitverhalten der Hyper-Telemetrie und seriellen Controller-Kommunikation ist weiterhin getrennt vom Bridge-HTTP-Server zu betrachten. Mehrere Sollwerte wurden vor abgeschlossener physischer Bestätigung wieder geändert; das ist kein Nachweis einer Fehlsteuerung, aber auch kein Nachweis jeder einzelnen Zielerreichung.
- Keine Lockerung der Vorprüfung, keine künstliche Telemetrie und keine doppelte Regelung. Weitere Optimierung erst mit konkreten zeitgleichen Controller- und MQTT-Mitschnitten begründen. Abbrüche oder Hardwareprobleme müssen weiterhin sichtbar bleiben.
