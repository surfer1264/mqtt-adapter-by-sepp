# Zendure GRID MQTT Bridge

Home-Assistant-App von **Sepp** (GitHub: Sepp2812), die Hyper 2000 über den lokalen MQTT-Broker für die [Shelly-Zendure-Suite (Zendure GRID)](https://github.com/surfer1264/Zendure-Stuff) erreichbar macht. Reine MQTT/HTTP-Protokollübersetzung, **keine eigene Leistungsregelung**. Entstanden in [Zendure-Stuff #209](https://github.com/surfer1264/Zendure-Stuff/discussions/209).

> [!IMPORTANT]
> **Voraussetzung: Die Hyper 2000 senden bereits an den lokalen MQTT-Broker in Home Assistant.**
>
> Ab Werk spricht ein Hyper nur mit der Zendure-Cloud. Er muss **vorher einmalig** auf den Mosquitto-Broker in Home Assistant umgestellt werden. **Das erledigt diese App nicht** – sie hat bewusst weder Bluetooth- noch Cloud-Zugriff.
>
> **So geht's:** Mit der Integration **Zendure-HA** in Home Assistant kann der Hyper auf lokale MQTT-Kommunikation umgestellt werden. Dafür braucht **Home Assistant eine Bluetooth-Verbindung zum Hyper** (Bluetooth im HA-Host oder ein Bluetooth-Proxy in Reichweite).
>
> Prüfen: Nach dem Start der App erscheinen die Hyper unter **Einrichtung → Hyper übernehmen**. Taucht dort keiner auf, ist er noch nicht lokal umgestellt.

**Experimenteller Stand.** Offline geprüft und in einem Drei-Hyper-Aufbau erprobt. Kein Nachweis für jede Firmware und Lastsituation.

## Installation

1. **Mosquitto broker** in HA installieren, starten, „Beim Start ausführen“ an.
2. Einstellungen → Apps → App-Store → ⋮ → **Repositories** → `https://github.com/surfer1264/mqtt-adapter-by-sepp`
3. **Zendure GRID MQTT Bridge** installieren und starten.
4. Web-Oberfläche öffnen → **Einrichtung**: Hyper übernehmen, Adressen in den GRID-Configurator eintragen, Schreibweg für die Controller-IP freigeben.
5. Vorher alle anderen Regelungen beenden (Zendure-Manager OFF, Node-RED). **Nur GRID darf regeln.**

Ausführlich – Einrichtung, Update, Optionen, Fehlerbehebung: **[Benutzerhandbuch](zendure_grid_bridge/DOCS.md)** (in HA auch im Reiter „Dokumentation“ der App).

## Dokumentation

| Für | Datei |
| --- | --- |
| Anwender | [zendure_grid_bridge/DOCS.md](zendure_grid_bridge/DOCS.md) – Benutzerhandbuch |
| Änderungen | [zendure_grid_bridge/CHANGELOG.md](zendure_grid_bridge/CHANGELOG.md) |
| Entwickler | [ENTWICKLER.md](ENTWICKLER.md) – Architektur, Tests, Build, Release |
| Hintergrund | [docs/technik/](docs/technik/) – technische Entscheidungen je Version, Praxistest, Messungen |
| Testbericht | [zendure_grid_bridge/TESTBERICHT.txt](zendure_grid_bridge/TESTBERICHT.txt) |

## Lizenzen

| Teil | Lizenz | Datei |
| --- | --- | --- |
| Beiträge von Sepp (Sepp2812), bestätigt am 01.01.2027 | MIT | [LICENSE](LICENSE), zusätzlich [zendure_grid_bridge/LICENSE_SEPP](zendure_grid_bridge/LICENSE_SEPP) |
| Übernommene Basis | MIT, © 2026 3IUN | [zendure_grid_bridge/LICENSE](zendure_grid_bridge/LICENSE) |
| Teile aus Battery SmartFlow AI | MIT, © 2025 PalmManiac | [zendure_grid_bridge/LICENSE_BSFAI](zendure_grid_bridge/LICENSE_BSFAI) |

Alle Lizenzhinweise müssen bei Weitergabe und Änderung erhalten bleiben.
