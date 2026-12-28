# Zendure GRID MQTT Bridge 0.6.1 – Kurzanleitung

**Für Zendure GRID von Jörg (Surfer), bereits lokal eingerichtete Hyper 2000, HAOS und Mosquitto.**

Die App stellt lokale MQTT-Daten über HTTP bereit und übersetzt ausdrücklich freigegebene Steuerbefehle von GRID. Sie regelt nicht selbst und erzeugt keine eigenen Leistungs-Sollwerte. Keine Abhängigkeit von einer laufenden Zendure-HA-Integration. Die erstmalige Einrichtung oder erneute Verbindung der Hyper mit dem lokalen MQTT-Broker muss weiterhin separat erfolgen (gegebenenfalls über den bisherigen BLE-/Zendure-HA-Weg).

## 1. Installation

1. Mosquitto in Home Assistant OS installieren/starten. Alle Hyper müssen bereits auf diesen Broker eingestellt sein. Die bisherige Regelung (Zendure-HA, Node-RED oder andere Controller) sicher beenden. Nicht parallel mit der alten Bridge für dieselben Hyper betreiben.
2. ZIP entpacken und den **Ordner `zendure_grid_bridge`** per Samba in die HAOS-Freigabe `addons` kopieren. `config.yaml` und `Dockerfile` müssen direkt darin liegen.
3. In HA **Einstellungen → Apps → App-Store → ⋮ → Nach Updates suchen**. Unter den lokalen Apps **Zendure GRID MQTT Bridge 0.6.1** installieren. Bei Bedarf Browser aktualisieren. Später kann die gleiche App über ein von Jörg veröffentlichtes Repository installiert werden; siehe README.
4. App starten. Die Brokerdaten werden automatisch aus dem vom Supervisor registrierten MQTT-Dienst übernommen. In der App-Konfiguration normalerweise nichts ändern:
   - HA-LAN-IP: leer (automatisch).
   - HTTP-Port: 8091.
   - Report-Zeitlimit: 120 Sekunden.
   Schutzmodus nicht abschalten. Beim Systemstart starten und In Seitenleiste anzeigen nach Wunsch aktivieren.

## 2. Speicher einrichten

1. Benutzeroberfläche öffnen → **Einrichtung**. "MQTT verbunden" muss angezeigt werden.
2. Unter Hyper übernehmen erkannte Speicher auswählen und gewünschten Kurznamen festlegen, z. B. `hyper01`. Seriennummer mit Gerät abgleichen; falls nicht im Report vorhanden, manuell ergänzen. Falls kein Gerät erscheint, bekannte ProductKey-/Device-ID-/Seriennummer-Zuordnung manuell eintragen. Es werden nur die in der Basis bekannten Hyper-2000-ProductKeys unterstützt.
3. Alternativ vorhandene Gerätesicherung aus 0.5.10 unter **Sicherung** einspielen. Nur unterstützte Hyper; virtuelle IP-/MAC-Zuordnungen werden nicht übernommen. Die alte Bridge vorher stoppen; eine Sicherung enthält keine gültige Schreibfreigabe für diese App.
4. Die App fordert für zugeordnete Hyper einmal pro Minute vollständige Reports an (getAll). Nach spätestens 1–2 Minuten prüfen: Geräte online, SoC plausibel, alle erwarteten Akkupacks aktuell. Keine zusätzliche HA/ZHA-Überwachung, kein Cloud- oder Router-Zugriff.

## 3. GRID verbinden und Schreibweg freigeben

1. Unter **Speicher** die Bridge-Adressen kopieren. Im GRID-Configurator die Geräteadressen eintragen, beispielsweise `192.168.1.50:8091/hyper01` (eigene HA-IP verwenden, Kurzname beachten). Lesetest: `http://192.168.1.50:8091/hyper01/properties/report`.
2. **Schreibweg freigeben**: echte lokale Quell-IP des sendenden Controller-Shelly eintragen, gewünschte Speicher markieren. Dem Controller eine feste IP bzw. DHCP-Reservierung zuweisen. Keine pauschale LAN-Freigabe, keine Internet-Portweiterleitung. Bestätigen, dass nur Zendure GRID regelt.
3. Optional für Dauerbetrieb **Freigabe dauerhaft behalten** markieren. Standardmäßig bleibt dies AUS. Ohne den Haken endet die Freigabe bei Neustart, MQTT-Verlust oder abgelaufenen Gerätedaten. Mit dem Haken wird die gespeicherte Freigabe erst bei erneuter MQTT-Verbindung und aktuellen passenden Reports wirksam. Die App kann eine zweite Regelung nicht erkennen! Speicherzuordnungsänderungen, erkannter Identitätskonflikt, Brokerwechsel, fehlgeschlagene HTTP-MQTT-Übertragung oder „Alle auf Nur Lesen“ löschen die gespeicherte Freigabe. Bei der Freigabe selbst wird kein Leistungsbefehl gesendet.
4. Erst dann GRID-Steuerung starten und zunächst kontrolliertes Laden mit kleiner Leistung prüfen. Reale Leistung am Speicher und GRID abgleichen. Manuelles Laden beenden und am realen Speicher prüfen, dass die Ladeleistung auf 0 W fällt. Entladen erst bei ausreichendem SoC testen; danach auch den Übergang auf 0 W prüfen. Seit 0.6.1 akzeptiert die Bridge den vollständigen 0-W-Befehl der Suite auch mit `smartMode: 1`. Schutzgrenzen nicht zum Test absenken.

## 4. Diagnose / Rückweg

Unter **Diagnose**: MQTT-Verbindung, angenommene getAll-Anfragen, HTTP-Schreibweiterleitungen und Ablehnungsgrund einschließlich Quell-IP. Bei HTTP 403 zunächst Controller-IP und Freigabe prüfen. Bei MQTT-Problemen prüfen, ob der lokale Mosquitto-Dienst läuft; bei geänderten Zugangsdaten Bridge neu starten.

Diagnose zur Betriebsrichtung: `acMode` stammt aus `properties.acMode` in den lokalen MQTT-Nachrichten `properties/report` bzw. `properties/read/reply` des zugeordneten Hyper. `acMode`, `gridInputPower` und `outputHomePower` werden unverändert mit dem Alter der jeweiligen Eigenschaft gezeigt. Das hilft beim Prüfen von Jörgs Beobachtung (acMode=1 bei Entladung). Es wird keine Betriebsrichtung aus Leistungswerten erfunden. Bitte echte Reports beim Laden, Entladen und Standby vergleichen. Abfrage und HTTP-Weiterleitung ersetzen keine Geräteausführungsbestätigung.

Rückwechsel: GRID-Regelung sicher beenden, „Alle auf Nur Lesen“ wählen, diese App stoppen, Autostart deaktivieren. Dann erst die bisherige Steuerung wieder starten. Die neue App verändert keine bestehenden Cloud-MQTT- oder FRITZ!Box-Sperren der 0.5.10. Vor deren Deinstallation deren eigene Rückbau-Funktion verwenden.

Sicherung/Diagnose enthalten Gerätekennungen und lokale IPs. Vor öffentlichem Teilen anonymisieren. Das vorliegende Entwicklungs-ZIP enthält keine privaten Gerätekonfigurationen, MQTT-Passwörter oder Live-Diagnosen.

**Teststand:** Offline geprüft. Reale HAOS-Installation, automatisches MQTT mit tatsächlichem Supervisor, komplette GRID-Regelung, Neustart und Dauerbetrieb müssen noch durch Jörg getestet werden.
