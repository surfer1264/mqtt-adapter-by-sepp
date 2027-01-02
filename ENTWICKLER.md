# Entwicklerhandbuch – Zendure GRID MQTT Bridge

Für alle, die den Code prüfen, weiterentwickeln oder ein Release bauen. Anwenderdoku: [zendure_grid_bridge/DOCS.md](zendure_grid_bridge/DOCS.md).

## Herkunft und Stand

Entwickelt von Sepp (Sepp2812) als eigenständiger Zweig seiner Zendure MQTT Bridge 0.5.10, zur Weiterentwicklung an Jörg (surfer1264) übergeben. Stand 0.6.17 (01.01.2027), funktional identisch mit 0.6.16; diese wurde offline und in einem Drei-Hyper-Aufbau erprobt ([Praxistest](docs/technik/PRAXISTEST_0.6.16.md), [Reaktionszeiten](docs/technik/REAKTIONSZEIT_0.6.16.md)).

Bewusst **nicht** im Repo: Node-RED-Flows, Controller-/Dashboard-Skripte, persönliche Konfigurationen, echte Gerätekennungen, Zugangsdaten, Backups, Rohmitschnitte. Testdaten und Beispieladressen sind synthetisch.

## Architektur

Protokollübersetzer ohne eigenen Leistungsregler. Der externe GRID-Controller spricht pro Hyper einen virtuellen HTTP-Endpunkt an; die Bridge übersetzt freigegebene Befehle in lokales MQTT und liefert echte MQTT-Reports als HTTP aus.

```text
GRID-Controller (Shelly)
  | HTTP :8091, pro Hyper eigene Route (/hyper01/...)
  v
Bridge  – Identität, Freigabe, Schreibtransaktion, Reportcache
  | MQTT über lokalen Mosquitto
  v
Hyper 2000

HA-Ingress :8791 -> Oberfläche: Status, Einrichtung, Diagnose, optionale Sperren
```

Die Zendure-HA-Integration darf für Entitäten und Historie aktiv bleiben, ihr Manager muss für GRID-Regelung auf OFF stehen.

## Module

| Datei | Zweck |
| --- | --- |
| `bridge.py` | Startpunkt. HTTP- und MQTT-Kommunikation, Reportcache, Gerätezuordnung, Freigabe, Schreibtransaktionen, getAll-Abfragen |
| `translator.py` | Prüft und übersetzt Leistungsbefehle (Laden, Entladen, Standby) nach MQTT |
| `trace_monitor.py` | Pseudonymisierter RAM-Mitschnitt (manuell starten/stoppen) |
| `grid_access.py`, `access_store.py` | Zugangskontrolle für Cloud-Wartung, Gerätezustände |
| `cloud_mqtt_guard.py`, `cloud_mqtt_probe.py` | Cloud-MQTT-Sperre (nftables) und Zielprüfung |
| `wan_control.py` | FRITZ!Box-Internetsperre über HA FRITZ!Box Tools |
| `zha_identity.py` | Liest die Zendure-HA-Konfiguration (nur lesend) |
| `supervisor_api.py` | Lesender Zugriff auf die Supervisor-API |
| `index.html` | Komplette Oberfläche (eine Datei, kein Build-Schritt) |
| `config.yaml`, `translations/de.yaml` | App-Definition, Optionen, deren Beschriftung |
| `Dockerfile` | Image-Definition |
| `tests/` | Python-Regressionstests, `ui_grid.js` als DOM-Simulation |

## Schnittstellen

- **Lesen:** `GET /hyper01/properties/report`. **Schreiben:** `POST /hyper01/properties/write` mit `{id, sn, properties}`. Routen werden über Seriennummer, Produkt- und Geräte-ID zugeordnet.
- **Schreiben nur, wenn** Speicher und Quell-IP freigegeben, Broker lokal, Report frisch, Route eindeutig. Sonst 403/409/503 – nichts wird weitergeleitet.
- **MQTT-QoS:** Leistungsbefehle QoS 1 mit PUBACK, ohne Retain. getAll-Leseabfragen QoS 0. PUBACK ist keine Gerätequittung, die Gerätequittung kein Nachweis physischer Leistung.
- **acMode:** Im HTTP-Report seit 0.6.3 aus frischen, zeitlich vergleichbaren Leistungswerten abgeleitet (1 = Laden/Bereitschaft, 2 = Entladen); bei Widerspruch HTTP 503. Der rohe MQTT-Wert bleibt in der Diagnose sichtbar.
- **Standby-Antworten:** Physischer Stillstand bestätigt → `status: "state_confirmed"`, `applied: true`. Mit `standby_ack_enabled` (ab 0.6.16) bei einstufigem Aus-Befehl mit nachgewiesenen Null-Limits schon nach Gerätequittung → `status: "device_confirmed"`, `applied: null`, `standbyPending: true`. Details: [TECHNIK_0.6.16](docs/technik/TECHNIK_0.6.16.md).
- **Abfragen:** getAll alle 60 s; mit `adaptive_refresh_enabled` zusätzlich begrenzt bei aktiver Regelung/offenem Standby ([TECHNIK_0.6.14](docs/technik/TECHNIK_0.6.14.md)).
- `properties/energy` wird nur im Mitschnitt beobachtet, nie zur Steuerung genutzt.
- **Sicherheitsversion** der Schreibfreigabe (aktuell 6): Wird sie erhöht, verfällt jede gespeicherte Freigabe beim Update absichtlich.

## Tests

```bash
cd zendure_grid_bridge
python -m unittest discover -s tests -v
node tests/ui_grid.js
```

Erwartet: 218 Tests OK, DOM-Simulation OK. Kein HAOS und kein Broker nötig – MQTT-Geräte werden simuliert, HTTP läuft über Loopback.

**Unter Windows** scheitern 5 Tests in `test_access069.py` mit `AttributeError: os.O_DIRECTORY` – das Flag gibt es nur unter Linux (`zha_identity.py`). Kein Fehler der App; für den vollständigen Lauf Linux, WSL oder Docker verwenden. Python 3.12 entspricht dem Image.

## Build

Home Assistant baut das Image beim Installieren/Update selbst aus `zendure_grid_bridge/Dockerfile` (Basis `python:3.12-slim`, `paho-mqtt==2.1.0`, `nftables`, `iproute2`). Lokal prüfen:

```bash
docker build -t zendure-grid-bridge zendure_grid_bridge
```

Wichtig: **Jedes neue Python-Modul muss in der `COPY`-Zeile des Dockerfile stehen**, sonst startet der Container nicht. Dateien im Repo immer mit LF-Zeilenenden (Git speichert sie so; `core.autocrlf` unter Windows ist unkritisch).

## Release

1. Version an vier Stellen erhöhen: `config.yaml` (`version`), `bridge.py` (`VERSION`), `index.html` (`<small>…</small>` im Kopf), `tests/ui_grid.js` (`version:`).
2. Eintrag oben in [zendure_grid_bridge/CHANGELOG.md](zendure_grid_bridge/CHANGELOG.md) nach dem dort beschriebenen Schema. Nutzerrelevantes (neue Option, Sicherheitsversion, geänderte Bedienung) zusätzlich in `DOCS.md`.
3. Neue Optionen in `config.yaml` unter `options` **und** `schema` sowie in `translations/de.yaml`.
4. Größere technische Entscheidung: `docs/technik/TECHNIK_<version>.md`.
5. Tests laufen lassen, `TESTBERICHT.txt` aktualisieren, committen, pushen. HA bietet das Update nach „Nach Updates suchen“ an.

## Weiterentwicklung

- Bei 6.000 ms Controller-Takt im getesteten Fenster keine übersprungenen Takte und keine HTTP-Schreibfehler mit drei Hyper. Der Takt ist eine Einstellung des Controllers, nicht der Bridge.
- Verzögerung von Gerätequittung, Report und physischer Leistung getrennt betrachten. Mehrere Sollwerte wurden vor abgeschlossener physischer Bestätigung geändert – kein Nachweis einer Fehlsteuerung, aber auch keiner jeder einzelnen Zielerreichung.
- Keine Lockerung der Vorprüfung, keine künstliche Telemetrie, keine doppelte Regelung. Optimierungen nur mit zeitgleichen Controller- und MQTT-Mitschnitten begründen.
- Historische Vergleichstest-Anleitungen 0.6.12–0.6.16: [docs/technik/VERGLEICHSTESTS_0.6.12-0.6.16.md](docs/technik/VERGLEICHSTESTS_0.6.12-0.6.16.md).

## Lizenz

Sepp (Sepp2812) hat am 01.01.2027 ausdrücklich zugestimmt, seine Beiträge unter der MIT-Lizenz zur Verfügung zu stellen ([LICENSE](LICENSE), im App-Ordner zusätzlich `LICENSE_SEPP`). Die Lizenzdateien von 3IUN (`LICENSE`) und PalmManiac/Battery SmartFlow AI (`LICENSE_BSFAI`) im App-Ordner bleiben unverändert und müssen bei Weitergabe erhalten bleiben.
