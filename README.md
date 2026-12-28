# MQTT Adapter by Sepp – Zendure GRID MQTT Bridge

Home-Assistant-App von **Sepp** (GitHub: Sepp2812), die Hyper 2000 über den lokalen MQTT-Broker für die [Shelly-Zendure-Suite (Zendure GRID)](https://github.com/surfer1264/Zendure-Stuff) erreichbar macht. Entstanden in der Diskussion [Zendure-Stuff #209](https://github.com/surfer1264/Zendure-Stuff/discussions/209).

> **Entwickler-Teststand.** Bisher nur offline geprüft (siehe `zendure_grid_bridge/TESTBERICHT.txt`), noch kein Test mit echtem Home Assistant, Broker oder Hyper. Nicht für den Dauerbetrieb freigegeben.
>
> **Behoben in 0.6.1:** Der Befehlsübersetzer lehnte in 0.6.0 `smartMode 1` bei 0 W ab (HTTP 422), sodass Standby und „Manuelles Laden beenden“ den Hyper im letzten Lade-/Entladebefehl ließen. Seit 0.6.1 wird dieser Befehl als Hyper-Aus übersetzt. Am realen Gerät noch zu bestätigen. Änderungen: [CHANGELOG.md](CHANGELOG.md).

## Installation in Home Assistant

Einstellungen → Apps → App-Store → ⋮ → **Repositories** → `https://github.com/surfer1264/mqtt-adapter-by-sepp` hinzufügen, dann **Zendure GRID MQTT Bridge** installieren. Einrichtung: [INSTALLATION.md](INSTALLATION.md).

---

# Zendure GRID MQTT Bridge 0.6.1 – Übergabe an Jörg

Eigenständiger Entwicklungszweig von Sepps Zendure MQTT Bridge 0.5.10 für Zendure GRID (Shelly-Zendure-Suite). Die bisherige Bridge 0.5.10 bleibt unverändert. Dieses Paket ist der komplette Quellcode, inklusive lokal installierbarer Home-Assistant-App, Repository-Struktur, Anleitung und Regressionstests.

## Enthalten
- `zendure_grid_bridge/`: vollständige App mit Dockerfile, Python-Quellcode, deutscher Oberfläche, App-Konfiguration, Dokumentation, Lizenzen und Tests.
- `repository.yaml`: vorbereitet für ein eigenes HA-App-Repository oder die Integration in Jörgs bestehendes Repository.
- `INSTALLATION.md`: Kurzanleitung einschließlich Wechsel, Schreibfreigabe und Rückweg.

## Weiterentwicklung / Repository
Das Paket ist **nicht veröffentlicht**. Für ein eigenes Repository den Inhalt dieses ZIPs in ein Git-Repository übernehmen, dessen URL in Home Assistant unter Einstellungen → Apps → App-Store → ⋮ → Repositories hinzufügen und die App installieren. Bei Aufnahme in ein vorhandenes Repository nur den Ordner `zendure_grid_bridge` übernehmen, dessen vorhandene Repository-Metadaten beibehalten. Die Version in `config.yaml` bei späteren Releases erhöhen; HA kann dann Updates aus dem Repository beziehen. Es gibt keine eigene Update-Abfrage und noch kein fertiges Container-Image. Der Docker-Build erfolgt durch HAOS.

Keine laufende Zendure-HA-Integration erforderlich, keine Kopie der HA-Konfiguration, kein BLE-Code oder Cloudzugriff, kein FRITZ!Box-/Firewall-Eingriff. Zur einmaligen lokalen MQTT-Einrichtung eines Hyper ist weiterhin der bereits bekannte Einrichtungsweg nötig. Keine eigene Leistungsregelung.

## Prüfstand
Offline-Regressionsprüfungen in `zendure_grid_bridge/TESTBERICHT.txt`. Kein Test gegen einen echten HA Supervisor, Mosquitto oder Hyper in diesem Build; noch kein Docker-Build und kein Praxis-/CPU-Langzeittest. Seit 0.6.1 wird ein vollständiger 0-W-Befehl unabhängig von gültigem `smartMode` (0, 1 oder nicht gesetzt) mit der bestehenden Hyper-Aus-Codierung übersetzt. Alle anderen Übersetzungsregeln bleiben gegenüber 0.6.0 unverändert. Die Version ist ein **Entwickler-Teststand**, nicht als produktionsfertig freigegeben.

## Lizenzen / Herkunft
Auf Basis von Sepps Zendure MQTT Bridge 0.5.10. Die aus der Basis übernommenen MIT-Lizenzhinweise von 3IUN und PalmManiac (Battery SmartFlow AI) befinden sich im App-Ordner und müssen erhalten bleiben.

## Lizenzen

| Teil | Lizenz | Datei |
|---|---|---|
| Änderungen und Erweiterungen von Sepp (Version 0.6.x) | MIT, © 2026 Sepp – *Bestätigung durch Sepp steht noch aus* | [LICENSE](LICENSE) |
| Übernommene Basis | MIT, © 2026 3IUN | [zendure_grid_bridge/LICENSE](zendure_grid_bridge/LICENSE) |
| Übernommene Teile aus Battery SmartFlow AI | MIT, © 2025 PalmManiac | [zendure_grid_bridge/LICENSE_BSFAI](zendure_grid_bridge/LICENSE_BSFAI) |

Alle drei Lizenzhinweise müssen bei Weitergabe und Änderung erhalten bleiben.
