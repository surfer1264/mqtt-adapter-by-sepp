# Zendure GRID MQTT Bridge – Benutzerhandbuch

Die App macht Hyper 2000, die lokal an Mosquitto hängen, für den **Zendure-GRID-Controller** (Shelly-Zendure-Suite) per HTTP erreichbar. Sie übersetzt nur: Reports vom Hyper → HTTP, freigegebene Leistungsbefehle vom Controller → MQTT.

**Die App regelt nicht selbst.** Sie sendet keine Leistungsbefehle aus eigenem Antrieb. **Sie stoppt auch keine Leistung, wenn sie beendet wird** – der Hyper behält den zuletzt erhaltenen Befehl.

> **⚠️ Voraussetzung: Hyper auf lokales MQTT umgestellt**
>
> Die Hyper 2000 müssen **bereits an den Mosquitto-Broker in Home Assistant senden**. Ab Werk spricht ein Hyper nur mit der Zendure-Cloud; er muss **vorher einmalig** auf den lokalen Broker umgestellt werden. **Das erledigt diese App nicht** – sie hat bewusst weder Bluetooth- noch Cloud-Zugriff.
>
> **So geht's:** Mit der Integration **Zendure-HA** in Home Assistant kann der Hyper auf lokale MQTT-Kommunikation umgestellt werden. Dafür braucht **Home Assistant eine Bluetooth-Verbindung zum Hyper** (Bluetooth im HA-Host oder ein Bluetooth-Proxy in Reichweite).
>
> Prüfen: Nach dem Start der App erscheinen die Hyper unter **Einrichtung → Hyper übernehmen**. Taucht dort keiner auf, ist er noch nicht lokal umgestellt.

**Experimenteller Stand.** Offline geprüft und in einem Drei-Hyper-Aufbau erprobt, aber nicht für jede Firmware und Lastsituation nachgewiesen. Reale Leistung am Speicher immer mitprüfen.

## Die drei Grundregeln

1. **Nur eine Regelung.** Zendure-Manager auf OFF, Node-RED-Flows und HA-Automationen, die Leistung setzen, aus. Die App erkennt eine zweite Regelung nicht.
2. **Schreibweg nur für die Controller-IP.** Keine pauschale LAN-Freigabe, keine Portweiterleitung ins Internet.
3. **Vor jedem Umbau: „Alle auf Nur Lesen“** und prüfen, dass die Speicher keine unerwünschte Leistung fahren.

## Installation

Voraussetzung siehe Kasten oben: Hyper bereits auf lokales MQTT umgestellt.

1. **Mosquitto broker** installieren, starten, **„Beim Start ausführen“ einschalten.** Ohne laufenden Broker meldet die App nur „MQTT-Dienst nicht verfügbar“.
2. Einstellungen → Apps → App-Store → ⋮ → **Repositories** → `https://github.com/surfer1264/mqtt-adapter-by-sepp` hinzufügen.
3. **Zendure GRID MQTT Bridge** installieren. Home Assistant baut die App dabei lokal (dauert einige Minuten).
4. App starten, **Web-Oberfläche öffnen**. Unter **Übersicht** muss „MQTT verbunden“ stehen. Zugangsdaten holt sich die App selbst vom Supervisor.
5. Weiter mit **Einrichtung** (unten).

Ohne Repository (lokal): den Ordner `zendure_grid_bridge` per Samba in die Freigabe `addons` kopieren, dann im App-Store ⋮ → „Nach Updates suchen“ und die lokale App installieren.

## Einrichtung

Im Reiter **Einrichtung** der Reihe nach:

1. **MQTT-Verbindung** – zeigt Broker und Status. Nichts einzutragen.
2. **Hyper übernehmen** – die App erkennt Hyper an ihren lokalen Reports. Gewünschte Geräte übernehmen und einen Kurznamen vergeben (z. B. `hyper01`). Alternativ unter **Sicherung** eine Gerätesicherung importieren.
3. **Zendure GRID anbinden** – die angezeigten Adressen in den GRID-Configurator übernehmen, z. B. `192.168.1.50:8091/hyper01` (eigene HA-IP). Lesetest im Browser: `http://192.168.1.50:8091/hyper01/properties/report`.
4. **HTTP-Schreibweiterleitung freigeben** – Quell-IP des sendenden Controller-Shelly eintragen (feste IP/DHCP-Reservierung!), Speicher markieren, bestätigen, dass nur GRID regelt. Beim Freigeben wird kein Leistungsbefehl gesendet.
   - **Freigabe dauerhaft behalten** (Standard AUS): Ohne Haken endet die Freigabe bei Neustart, MQTT-Verlust oder veralteten Reports. Mit Haken wird sie nach Neustart erst bei MQTT-Verbindung und frischen passenden Reports wieder wirksam. Geräteänderung, Identitätskonflikt, Brokerwechsel, fehlgeschlagene Übertragung oder „Alle auf Nur Lesen“ löschen sie.
   - **Wichtig:** Bestätigt der Broker einen Leistungsbefehl nicht rechtzeitig, nimmt die Bridge die Freigabe für **alle Speicher** zurück – auch eine dauerhafte. Details und was zu tun ist: [Fehlerbehebung](#fehlerbehebung).

### Erster Test

1. GRID-Steuerung starten, **kontrolliert mit kleiner Leistung laden**. Leistung am Speicher mit GRID vergleichen.
2. Manuelles Laden beenden – am Speicher prüfen, dass die Leistung **auf 0 W fällt**.
3. Entladen erst bei ausreichendem SoC testen, danach wieder den Übergang auf 0 W prüfen.
4. Schutzgrenzen nicht zum Testen absenken.

## Update

1. GRID-Regelung pausieren, Leistung am Speicher prüfen.
2. **Diagnose → Mitschnitt speichern** (falls einer läuft) und **Sicherung → Geräte sichern**.
3. **„Alle auf Nur Lesen“**.
4. Im App-Store ⋮ → „Nach Updates suchen“ → Update installieren. **Nicht deinstallieren** – sonst ist die Gerätezuordnung weg.
5. App starten, „MQTT verbunden“ und frische Reports abwarten.
6. **Schreibweg neu freigeben.** Bei einer neuen Sicherheitsversion (steht im Changelog) wird eine gespeicherte Freigabe absichtlich nicht übernommen.
7. GRID-Regelung wieder starten.

## Die Reiter

| Reiter | Inhalt |
| --- | --- |
| **Übersicht** | Eingerichtete Speicher mit SoC, Leistung, Report-Alter, Freigabestatus; Status von Cloud-Sperre, FRITZ!Box und Manager (wenn aktiviert). |
| **Einrichtung** | MQTT-Status, Hyper übernehmen, GRID-Adressen, Schreibweg freigeben/sperren. |
| **Cloud-Wartung** | Optionale Cloud-MQTT-Sperre, FRITZ!Box-Internetsperre, Zendure-Manager OFF (siehe unten). |
| **Sicherung** | Gerätezuordnung exportieren/importieren (ohne Zugangsdaten und Freigaben). Hinweise vor dem Entfernen der App. |
| **Diagnose** | Gesamtdiagnose, letzte Übertragungen, abgewiesene Schreibanfragen mit Grund und Quell-IP, Standby-Aufträge, Rohdaten zur Betriebsrichtung, MQTT-Testmitschnitt. |

## Optionen (App → Konfiguration)

| Option | Standard | Bedeutung |
| --- | --- | --- |
| `bridge_host` | leer | HA-LAN-IP. Leer = automatisch. Nur eintragen, wenn die Erkennung scheitert. |
| `bridge_port` | 8091 | HTTP-Port für den GRID-Controller. |
| `report_timeout_seconds` | 120 | Ältere Reports werden nicht ausgeliefert. |
| `adaptive_refresh_enabled` | an | Zusätzliche, begrenzte getAll-Abfragen bei aktiver Regelung/offenem Standby. Aus = nur alle 60 s. |
| `standby_ack_enabled` | an | Quittierter Aus-Befehl wird sofort mit HTTP 200 (`device_confirmed`, `standbyPending`) beantwortet; Stillstand wird danach aus MQTT bestätigt. Aus = strenge Antwort erst nach bestätigtem Stillstand. |
| `cloud_mqtt_test_enabled` | aus | Cloud-MQTT-Sperre am HA-Host. |
| `wan_control_enabled` | aus | FRITZ!Box-Internetsperre der Hyper. |
| `manager_control_enabled` | aus | Zendure-Manager-Status und OFF-Schalter. |

## Cloud-Wartung (optional)

Alle drei Funktionen sind ab Werk **aus** und werden in der Konfiguration einzeln aktiviert. Die Übersicht fragt ihren Status nur lesend ab; die App schaltet nichts automatisch.

- **Zendure Manager:** Bei gesperrtem Schreibweg Status abfragen, auf OFF stellen, Zustand prüfen. Die Zendure-HA-Integration darf für Entitäten und Statistik aktiv bleiben. Schaltet eine Automation den Manager wieder auf SMART, droht Doppelregelung – die App schaltet **nicht** erneut OFF.
- **FRITZ!Box:** Benötigt die HA-Integration *FRITZ!Box Tools* mit Gerätetrackern (IP, MAC, Internetzugangsschalter). Zuordnung per MAC einmal bestätigen, dann einzelne oder alle Hyper sperren/freigeben. Eine Sperre bleibt auch nach App-Stopp bestehen.
- **Cloud-MQTT-Sperre:** Liest den Cloud-Endpunkt aus der Zendure-HA-Konfiguration (nur lesend), sperrt das bestätigte öffentliche Ziel per nftables am HA-Host. Optionale IP-Liste für manuelle Ergänzungen/Ausnahmen. Die Sperre erneuert sich zeitlich begrenzt; nach App-Stopp läuft sie **binnen 5 Minuten** aus. Sie betrifft nur MQTT, nicht alle HTTPS-/Firmware-Verbindungen. 0 beobachtete Verbindungen sind kein Nachweis einer wirksamen Sperre.

Diese Sperren nicht gleichzeitig von einer anderen App (z. B. der internen Zendure HA MQTT Bridge) verwalten lassen.

## MQTT-Testmitschnitt

**Diagnose → Mitschnitt starten.** Zeichnet Befehle, Quittungen und Reports pseudonymisiert im RAM auf (Ringpuffer). **Stoppen** beendet nur die Aufzeichnung, nicht die Bridge. Danach **als JSON speichern** – bei App-Neustart ist der Inhalt weg. Standardmäßig aus.

## Fehlerbehebung

| Meldung / Symptom | Ursache und Abhilfe |
| --- | --- |
| Unter **Einrichtung → Hyper übernehmen** erscheint kein Hyper | Hyper sendet nicht an den HA-Mosquitto (noch nicht auf lokales MQTT umgestellt, siehe Voraussetzung ganz oben) oder Mosquitto läuft nicht. |
| Log: „MQTT-Dienst nicht verfügbar; neuer Versuch in 30 Sekunden – Grund: …“ | Mosquitto läuft nicht oder ist nicht eingerichtet. Mosquitto starten, „Beim Start ausführen“ an, dann Bridge neu starten. |
| HTTP 403 „Quell-IP nicht freigegeben“ | Controller sendet von anderer IP als freigegeben. Tatsächliche Quell-IP steht unter Diagnose → Abgewiesene Schreibanfragen. |
| HTTP 403 „Schreibweg für diesen Speicher nicht freigegeben“ | Speicher in der Freigabe markieren (nach Update/Neustart ggf. erneut). |
| HTTP 404 „Unbekannter Speicher“ | Kurzname in der GRID-Adresse stimmt nicht mit der Einrichtung überein. |
| HTTP 409 „Seriennummer … stimmt nicht überein“ / „Konflikt der Geräteidentität“ | GRID-Adresse zeigt auf den falschen Hyper. Zuordnung prüfen. |
| HTTP 422 | Befehl nicht eindeutig übersetzbar (z. B. widersprüchliche Limits). Befehl wird nicht weitergegeben. |
| HTTP 503 „Kein aktueller MQTT-Report“ / „MQTT nicht verbunden“ | Hyper sendet keine Reports oder Broker-Verbindung weg. Hyper online? Mosquitto läuft? |
| HTTP 503 „Keine eindeutige Betriebsrichtung“ | Lade- und Entladeleistung widersprüchlich oder zeitlich nicht vergleichbar; meist nach wenigen Sekunden vorbei. |
| HTTP 502 „Hyper meldet success=0“ | Hyper hat den Befehl abgelehnt. |
| HTTP 503 „MQTT-PUBACK fehlt; Schreibfreigabe zurückgenommen“ oder HTTP 502 „MQTT-Publish fehlgeschlagen“ | Der Broker hat einen Leistungsbefehl nicht innerhalb von 0,8 s bestätigt oder abgelehnt. Die Bridge weiß dann nicht, ob der Befehl angekommen ist, und nimmt die Schreibfreigabe für **alle Speicher** zurück (auch eine dauerhafte). Danach bekommt GRID für jeden Speicher HTTP 403. Siehe Kasten unten. |
| HTTP 504 „Standby noch nicht bestätigt …“ | Vorprüfung oder Zustandsbestätigung noch offen. Nächster autorisierter 0-W-Befehl setzt fort. Ist nur die Vorprüfung nach 120 s abgelaufen, ohne dass ein Steuerbefehl versucht wurde, beginnt die nächste gültige 0-W-Anforderung derselben Quell-IP eine neue Vorprüfung. Nach einem Schreibversuch und Ablauf der Bestätigungsfrist: **realen Gerätezustand prüfen**; keine automatische Wiederholung. |

Ein HTTP 200 mit `applied: null` bestätigt nur die Gerätequittung, **nicht** physische 0 W.

> **⚠️ Nach zurückgenommener Schreibfreigabe (PUBACK fehlt / Publish fehlgeschlagen)**
>
> Die Hyper behalten den **zuletzt ausgeführten Befehl**. GRID kann sie nicht mehr ändern – ein Speicher kann also weiter laden oder entladen.
>
> 1. **Reale Leistung aller Speicher prüfen.** Bei Bedarf Regelung pausieren oder einen sicheren Zustand herstellen.
> 2. Ursache klären: Mosquitto-Protokoll, Last auf dem HA-Host, Netzwerk. Die Bridge verbindet sich selbst neu („MQTT verbunden“ abwarten).
> 3. Unter **Einrichtung** Schreibweg und Controller-IP **neu freigeben**, dann GRID wieder regeln lassen.
>
> Die Freigabe wird absichtlich nicht automatisch wiederhergestellt: Bei unklarer Zustellung könnte ein Befehl sonst doppelt oder verspätet ausgeführt werden.

## Rückweg / Deinstallation

1. GRID-Regelung sicher beenden, reale Leistung prüfen.
2. **„Alle auf Nur Lesen“**.
3. App stoppen, Autostart aus. Eigene Cloud-Sperre endet binnen 5 Minuten; FRITZ!Box-Sperren bleiben bestehen, bis sie manuell freigegeben werden.
4. Erst dann die bisherige Regelung (Zendure-HA-Manager, Node-RED) wieder aktivieren.
