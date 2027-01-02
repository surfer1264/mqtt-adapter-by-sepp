# Changelog

Neueste Version oben. Versionen ohne Datum: zwischen den benachbarten Einträgen, genaues Datum nicht belegt. Hintergrund zu einzelnen Versionen: `docs/technik/TECHNIK_<version>.md` im Repository.

Schema für neue Einträge: `## <version> – <JJJJ-MM-TT> – <Kurztitel>`, darunter knapp *Neu*, *Geändert*, *Behoben*, *Hinweis fürs Update* (z. B. neue Sicherheitsversion → Schreibweg neu freigeben) und *Geprüft* (offline / Hardware). Messreihen gehören in die Technik-Datei, nicht hierher.

## 0.7.2 – 2027-01-02 – Abgelaufene Standby-Vorprüfung

- **Behoben:** Ein nach 120 s abgelaufener Standby-Auftrag, bei dem noch kein MQTT-Steuerbefehl versucht wurde, blockiert spätere gültige 0-W-Anforderungen nicht mehr dauerhaft. Nur eine neue autorisierte 0-W-Anforderung derselben Quell-IP kann die Vorprüfung ersetzen; alle bisherigen Frische- und Limitprüfungen gelten weiterhin.
- Bereits versuchte Schreibbefehle, Geräteablehnungen und Timeouts nach einem Schreibversuch bleiben unverändert gesperrt. Keine automatische Wiederholung, keine Hintergrund-Steuerung, keine synthetischen Messwerte.
- **Hinweis fürs Update:** Sicherheitsversion 6, Optionen und Schnittstellen unverändert; keine neue Konfiguration erforderlich.
- **Geprüft:** 225 Python-Tests unter Linux, inklusive 7 neuer Regressionstests, und DOM-Simulation bestanden. Noch kein HAOS-Build oder Hardwaretest der 0.7.2. Details: [TECHNIK_0.7.2](../docs/technik/TECHNIK_0.7.2.md).

## 0.7.1 – 2027-01-02 – Voraussetzung lokales MQTT

- **Geändert:** Benutzerhandbuch beginnt mit einem Kasten zur Voraussetzung: Hyper müssen vorher auf den lokalen MQTT-Broker umgestellt sein – über die Integration Zendure-HA, die dafür eine Bluetooth-Verbindung von Home Assistant zum Hyper braucht. Diese App stellt nicht um.
- **Neu:** Fehlerbehebung „Kein Hyper unter Einrichtung → Hyper übernehmen“.
- Keine Änderung am Laufzeitcode außer der Versionsnummer. Sicherheitsversion 6 unverändert.
- **Geprüft:** DOM-Simulation OK; Python-Tests wie 0.7.0.

## 0.7.0 – 2027-01-02 – Neues Benutzerhandbuch, Repository-Release

- **Neu:** Benutzerhandbuch im Reiter *Dokumentation*: Installation über das Repository, Einrichtung, Update, Optionen, Cloud-Wartung, Fehlerbehebung mit allen HTTP-Fehlercodes, Rückweg. Kurzbeschreibung im App-Store überarbeitet.
- **Neu:** Beschriftung der Option `standby_ack_enabled` in der Konfiguration.
- **Geändert:** Keine Änderung an Python-Code, Übersetzung, Schutzmechanismen, HTTP-/MQTT-Vertrag oder Optionen gegenüber 0.6.17 – nur Versionsnummer.
- **Hinweis fürs Update:** Sicherheitsversion 6 unverändert; eine gültige Freigabe aus 0.6.16/0.6.17 bleibt bestehen. Von älteren Versionen: Schreibweg einmal neu freigeben.
- **Geprüft:** Offline unter Windows 213 von 218 Tests (5 benötigen Linux, siehe Entwicklerhandbuch), DOM-Simulation OK. Kein HAOS-Build oder Hardwaretest der 0.7.0.

## 0.6.17 – 2027-01-01 – Ausschließlich Anzeigetexte

- „Eigene Sperre freigeben“ heißt „Cloud-MQTT freigeben“; die Aktion entfernt weiterhin ausschließlich die eigene Cloud-MQTT-Sperre der Bridge.
- Übersicht: „getAll / 60 s“ auch bei aktiver Bedarfsabfrage. Automatische zusätzliche Abfragen und deren Diagnose bleiben unverändert.
- Abgesehen von der Versionsnummer keine Änderungen am Python-Code oder an Konfiguration, Steuerung, Schutzmechanismen, HTTP-/MQTT-Vertrag und Bedienlogik. Sicherheitsversion 6 unverändert.
- Grundlage: 0.6.16 aus dem Entwicklerpaket. Keine Shelly-Skripte oder persönlichen Einstellungen enthalten.
- Repository (02.01.2027): fehlende Beschriftung der Option `standby_ack_enabled` ergänzt; Dokumentation neu gegliedert (Benutzerhandbuch, Entwicklerhandbuch, `docs/technik/`).

## 0.6.16 – 2027-01-01 – Standby-Gerätequittung von realem Stillstand trennen

- Grundlage: zeitgleicher Controller- und MQTT-Mitschnitt vom 01.01.2027. 165 HTTP-Schreibanforderungen, 22 HTTP-504 (21 Standby, 1 Laden), darunter 17 positiv quittierte Aus-Befehle mit noch ausstehender Zustandsmeldung. 46 übersprungene 4,5-s-Takte; 44 von 45 vollständigen Zyklen mit drei erfolgreichen Schreibbefehlen hatten einen übersprungenen Takt.
- Eng begrenzte frühere HTTP-Antwort nur für einen einstufigen Automatik-Aus-Befehl aus bestätigtem Modell 8 mit nachgewiesenen Null-Limits, vollständiger Schreibtopic-Beobachtung, MQTT-PUBACK und passender positiver Gerätequittung: HTTP 200, `status: device_confirmed`, `applied: null`, `standbyPending: true`. Kein behaupteter Stillstand. Wiederholte explizite 0-W-Anforderung kann innerhalb von 10 s dieselbe Quittung erhalten, ohne erneut zu schreiben.
- Wirkliche Standby-Bestätigung weiterhin ausschließlich mit frischen MQTT-Werten für autoModel, beide Limits und beide Leistungswerte. Nach akzeptierter Quittung passive Bestätigung im laufenden Auftrag auch ohne weiteren POST. Keine automatische Nachsendung, keine synthetische Telemetrie, keine Hintergrund-Fortsetzung von Steuerbefehlen. Vor-Nullsetzung, Cleanup, fehlende/negative/uneindeutige Quittungen, abgelaufene oder widersprüchliche Belege bleiben streng. Nach 120 s ohne Bestätigung Fehler; neue autorisierte Sollwerte/Freigabeänderungen/Fremdbefehle beenden den alten Auftrag wie bisher.
- Neue Diagnosezähler für HTTP-Quittierung mit offenem Stillstand und nachträglich real bestätigtem Stillstand; Option `standby_ack_enabled` standardmäßig aktiv (false stellt alte strenge HTTP-Antwort wieder her). Sicherheitsversion 6: Schreibfreigabe nach Aktualisierung ausdrücklich einmal neu setzen.
- Kein Eingriff in Jörgs Controller, Shelly-Konfiguration, Taktrate, Regler, Cloud-/FRITZ!Box-/Manager-Funktionen, MQTT-Übersetzung, Abfragetakt oder Messwertcache. `properties/energy` bleibt rein passiv (auch im zweiten aktiven Mitschnitt 0 Meldungen).
- Offline geprüft, nicht auf echter Hardware. Eine geringere Zahl von Standby-504 ist möglich, aber nicht bewiesen; die 4,5-s-Taktüberschreitungen bei drei regulären Ladebefehlen werden dadurch nicht direkt behoben.

## 0.6.15 – 2027-01-01 – Passive Leistungsquellen-Diagnose

- Beobachtet `properties/energy` bei manuell laufendem MQTT-Mitschnitt zusätzlich zu den bisherigen Reports. Die neuen Felder werden ausschließlich für die Diagnose aufgezeichnet: keine Übernahme in den Gerätecache, keine Aktualisierung der Verfügbarkeit, keine Verwendung zur Leistungsübersetzung oder Standby-Bestätigung.
- Zählt empfangene Meldungen, bekannte numerische Felder, regelmäßige Leistungsreports und getAll-Antworten getrennt. Export mit anonymisierten Geräten, Feldintervallen und dem zum Empfangszeitpunkt vorhandenen normalen Leistungswert samt Alter. Optionale Abonnements: Ablehnung beeinflusst die bisherige Befehls-/Reportfreigabe nicht.
- Unveränderte Steuerungslogik, 60-s-getAll, optionale Bedarfsabfrage, Zeitlimits, HTTP-Verhalten und Standby-Schutz aus 0.6.14. Keine automatische Schreibwiederholung. Sicherheitsversion 5 unverändert.
- Nur Offline-Prüfung; unbekannt, ob diese Hyper das Zusatz-Topic überhaupt liefern oder ob die Werte aktuelle Leistung darstellen. Keine automatische Übernahme nach dem Test.

## 0.6.14 – 2026-12-31 – Bedarfsabhängige Report-Auffrischung

- Auswertung 31.12.2026: 193/193 positive MQTT-Quittungen, 1.031/1.031 HTTP-Reports, Ø 2,027 ms serverseitig. 34 Standby-504 (10 Vorprüfung, 24 nach Aus-Befehl); kein fehlendes MQTT-ACK als Ursache. Teilweise alte Leistungs-/Modell-/Limit-Meldungen trotz schneller HTTP-Abfrage.
- Optionaler, standardmäßig aktiver Lese-Schnellpfad im bestehenden Wartungsloop: begrenzte zusätzliche getAll bei kürzlich bestätigter aktiver Regelung bzw. noch offenem Standby. Kein zusätzliches Steuertelegramm, keine Änderung der tatsächlichen Leistung, Freigabe, Schreibübersetzung oder Messwerte. Richtwerte: mindestens 15 s seit einem beliebigen getAll, 30 s pro Speicher und 5 s global zwischen zusätzlichen Abfragen; vor dem regulären 60-s-Lauf keine Extraabfrage. Offene Standby-Jobs haben Vorrang.
- Nach neuem Standby-Telegramm die Bestätigungsabfrage nach Geräte-ACK bzw. Ablauf des kurzen Wartefensters senden, statt unmittelbar davor. Bei noch offenem Job begrenzte weitere Leseabfrage; keine autonome Fortsetzung oder Nachsendung von Steuerbefehlen.
- Mitschnitt mit Zusatzabfrage-Zählern, separater Diagnose für nicht verifiziertes gridOffMode (weiter 422). Keine künstliche 200-Antwort für einen unbestätigten Standby. Sicherheitsversion 5; nach Update ausdrücklich erneut freigeben. Bedarfsauffrischung in App-Konfiguration abschaltbar.
- Realer Hardwareeffekt, Netzdynamik und Jörgs Cooldown weiterhin ungeprüft; diese Version ändert weder Shelly-Regler noch interne Zendure HA MQTT Bridge 0.5.16.

## 0.6.13 – 2026-12-30 – HTTP-Report-Zeitdiagnose (nur Mitschnitt)

- Bei manuell laufendem Mitschnitt eine zusätzliche Diagnose pro HTTP-GRID-Reportabfrage, einschließlich HTTP-Fehler, serverseitiger Gesamtdauer, Lock-Wartezeit, Reportaufbereitung und Antwortversand.
- Tatsächlich ausgelieferte numerische Leistungs-/Statuswerte und Alter der zugehörigen MQTT-Rohfelder; synthetisierten HTTP-acMode von rohem MQTT-acMode unterscheiden.
- Flüchtige pseudonymisierte Client-Aliase für Lese- und Schreibereignisse; Zähler, Mittelwert, maximale Serverzeit und maximales Leistungswertalter in der Diagnose.
- Kein zusätzlicher MQTT-Request, keine Änderung der Reportfrischegrenzen, Schreibantworten, Gerätebefehle, Standby-Sicherheitsprüfung, Cloud-/FRITZ!Box-/Manager-Funktionen oder Konfigurationsoptionen. Bestehende Sicherheitsversion 4 bleibt erhalten. Mitschnitt weiterhin standardmäßig aus.
- Offline-Teststand; reale 4,5-s-Regelzyklen müssen erneut gemessen werden.

## 0.6.12 – 2026-12-30 – Beschleunigte Standby-Vorprüfung

- Initiale 0-W-Prüfung bei bestätigter gleichgerichteter Automatik-Kette mit aktuellen berichteten Null-Limits beschleunigen. Keine Verwendung nach Wechsel, unbekanntem Befehl, Fehler, nichtnull oder veralteter Telemetrie.
- Vor-Nullsetzung und finaler gemessener Stillstand bleiben streng nach dem jeweiligen MQTT-Schreibvorgang zu bestätigen. Keine autonome Fortsetzung.
- Neuer Trace-Zähler für tatsächlich verwendeten Schnellpfad. confirmationVersion 4: einmalige neue Schreibfreigabe.
- Offline getestet; reale Firmwarewirkung noch zu prüfen.

## 0.6.11 – Manueller MQTT-Testmitschnitt

- Standardmäßig aus; Start, Stopp, Export über Diagnose.
- Gestoppte Daten bleiben im RAM, erneuter Start erst nach expliziter Bestätigung, kein automatischer Neustart der Aufnahme.
- MQTT-Berichte, Regelübersetzung, Schreibbestätigung, Abbruch bei fremdem Befehl, Cloud-/FRITZ!Box-/Manager-Funktionen unverändert.

## 0.6.10 – Übersicht und Cloud-Wartung

- „Speicher“ heißt „Übersicht“; Cloud-, FRITZ!Box- und Manager-Status sowie echte Geräte-IP/Internetstatus sichtbar.
- Aktivierte Optionen automatisch lesend abfragen; bei Fehler oder veralteter Rückmeldung keine bestätigte Sperre vortäuschen.
- Cloud-Diagnose nach Aktionen neu anzeigen, Firewall-Treffer, DNS/TCP, Reportprüfung und Zeitstempel darstellen.
- Aufklappbare IP-Verwaltung mit einzelnen Hinzufügen/Bearbeiten/Entfernen- und DNS-Deaktivierungsaktionen.
- Keine Änderung der MQTT/HTTP-Regelübersetzung oder der Backend-Sicherheitslogik.

## 0.6.9 – Optionale Cloud-Wartung und Zendure-Manager-OFF

- Cloud-MQTT-Sperre, manuelle Cloud-IP-Verwaltung und FRITZ!Box-Gerätesperre aus der 0.5.15 in die eigenständige GRID-Bridge portiert. Getrennte Firewall-Tabelle; keine Änderung an der HA-Bridge.
- Optionaler, ausdrücklich bestätigter Zendure Manager OFF-Schalter und Statusabfrage; keine automatische Rückschaltung oder laufende Regelung. Nur bei gesperrtem GRID-Schreibweg.
- Neue Optionen standardmäßig AUS. MQTT-Übersetzung, Controller-Adressen, Freigabe- und Standby-Logik unverändert.
- Neu erforderliche optionale Host-/Core-Berechtigungen; reale Installation und Hardware noch offen.

## 0.6.8 – 2026-12-29 – Standby mit kurzen HTTP-Wartezeiten

- Wenn frische gespeicherte Limits fehlen: sofort einmal getAll anfordern und bei weiterhin fehlenden Daten schnell HTTP 504 („Standby noch nicht bestätigt“) liefern, anstatt den seriellen GRID-Controller pro Speicher 3,2 s zu blockieren.
- Nach einer neuen Standby-Schreibphase nur kurz auf Geräteantwort und tatsächlichen Zustand warten (max. 1,1 s ab Publish, bei positiver Gerätequittung und noch fehlendem Zustand sofort zurück). Schnelle vollständige Rückmeldungen weiterhin sofort als Zustandserfolg. Kein HTTP 200 allein wegen positiver Quittung.
- Unveränderte fortsetzbare Aufträge: ausschließlich nächste explizite autorisierte 0-W-Anfrage kann die bestehende Phase fortsetzen. Kein Nachschreiben im Hintergrund. Negative Quittungen, Freigabe-/Ziel-/Verbindungsänderungen und 120-s-Auftragsgrenze bleiben unverändert.
- Schnelle Standby-Rückmeldungen separat im Mitschnitt zählen. 504-Zahl kann steigen; für Vergleich tatsächliche Stillstandszeit und HTTP-Wartezeit auswerten.
- Optimierte getAll-Abfragen für aktive Befehle aus 0.6.7 bleiben erhalten. Keine Änderung der Schutzlogik der Nullsetzung, Ports, Freigabeversion, Geräte, GRID-Regler oder 0.5.11.
- Offline geprüft; schnellerer realer Standby und vorherige Nullsetzung bei aktiver Automatik auf Hardware weiterhin offen.

## 0.6.7 – 2026-12-29 – getAll-Verkehr bei erfolgreichen Leistungsbefehlen reduzieren

- Normale aktive Leistungsbefehle: bis 1,1 s ab MQTT-Publish auf passende positive Gerätequittung oder tatsächlichen frischen Zielzustand warten. Bei rechtzeitiger Bestätigung entfällt die zusätzliche getAll-Abfrage. Bei ausbleibender Bestätigung genau eine getAll-Abfrage innerhalb des unveränderten 3,2-s-HTTP-Budgets; kein blindes Wiederholen von Schreibbefehlen.
- Standby und Einstellungsschreiben behalten die sofortige Rückleseprüfung der 0.6.6; regelmäßige getAll-Abfrage alle 60 s unverändert.
- Zwei Diagnosezähler für eingesparte aktive Zusatzabfragen und aktive Fallback-Abfragen. Auswertung der Report-Verzögerungen bleibt im Mitschnitt.
- UI zeigt bei ungültigen Nicht-JSON-Antworten den HTTP-Status. Veraltete Statusfehler verschwinden bei erfolgreicher Aktualisierung; fehlgeschlagene separate Aktionen werden nicht stillschweigend als erfolgreich dargestellt.
- App-Slug, Ports, Gerätezuordnung, Schreibschutz, Freigabeversion, MQTT-Übersetzung und Controller bleiben gleich. Die interne 0.5.11 bleibt unverändert.
- Offline geprüft. Geschwindigkeit und Standby-Verhalten auf echter Hardware noch nicht bestätigt.

## 0.6.6 – 2026-12-29 – Standby-Vorbereitung und spätere Gerätebestätigung

- Vor dem Abschalten der Automatik frische gespeicherte Limits prüfen. Nur bestätigte, nichtnull Limits einmalig nullsetzen und die tatsächliche Rückmeldung abwarten. Bei fehlender Bestätigung kein Aus-Befehl, der auf alte Limits zurückfallen könnte.
- Bei unerwartet erneut gemeldeten Limits nach autoModel=0 bleibt die bedingte Nachkorrektur der 0.6.5 erhalten. HTTP 200 für Standby erst nach frischem Nullzustand und tatsächlichem Stillstand.
- Nach HTTP 504 einen aktiven, brokerbestätigten Befehl für höchstens 18 s behalten. Identischer autorisierter POST kann verspätetes Geräte-ACK oder frischen passenden Zustand auswerten, ohne blind erneut zu schreiben. Neue Sollwerte haben Vorrang. Negative Quittungen bleiben Fehler.
- Diagnose ergänzt: erste passende Leistungsmeldung mit zeitlichem Abstand zum MQTT-Befehl, fortgesetzte Leistungsbestätigungen, eingeschränkte Formdiagnose für HTTP 422 ohne unbekannte Feldnamen oder Werte.
- Unverändert: HTTP-Budget 3,2 s, Standardport 8091, App-Slug, getAll 60 s, keine eigene Regelung, keine Hintergrund-Steuerbefehle. Schreibfreigabe einmal neu erteilen; interne 0.5.11 bleibt unverändert.
- Softwaretests bestanden; Reihenfolge vor autoModel=0 muss auf Hyper-Firmware getestet werden. Kein Nachweis einer vollständigen Fehlerbehebung an Hardware.

## 0.6.5 – 2026-12-29 – Fortsetzbarer Standby-Auftrag anhand des realen Mitschnitts

- Einmaliger Aus-Befehl, Warten auf verspätete Modus-/Limit-Reports über mehrere validierte 0-W-POSTs.
- Nur frische, tatsächlich nichtnull Limits einmal auf 0 setzen; danach auf bestätigten Stillstand warten.
- Kurzantwort bei noch ausstehendem Report, kein HTTP-Scheinerfolg und keine autonomen Nachschreibungen.
- Sicherer Abbruch bei Ziel-/Freigabe-/Netzwechsel, Konfiguration oder unbekanntem MQTT-Befehl; Auftrag maximal 120 s.
- Standby-Phasen in Diagnose und Mitschnitt. Alte Schreibfreigabe absichtlich ungültig; sonst App-Slug, Ports, Daten und Polling gleich.
- Offline geprüft; Hardware- und Docker-Test ausstehend. Controller und 0.5.11 unverändert.

## 0.6.4 – 2026-12-29 – Automatischer MQTT-Testmitschnitt

- Passiver Ringpuffer mit Befehlen, Broker-/Gerätequittungen (auch spät), Zeitstempeln und Rohwert-Stichproben.
- Beobachtung möglicher fremder Schreibbefehle; nicht sichere Publisher-Erkennung.
- Leistungsprüfung nach 20 s, Standby zusätzlich nach 90 s; neue Sollwerte ersetzen alte Prüfungen.
- Ingress-Export als pseudonymisierte JSON-Datei ohne Gerätekennungen, IPs oder Zugangsdaten.
- Befehlsübersetzung, Bestätigung und Polling der 0.6.3 bleiben unverändert; keine Änderungen an Controller oder 0.5.11.
- Offline-Tests; Hyper-Hardware und Docker-Build nicht geprüft.

## 0.6.3 – Experimentelle Bestätigung und Standby

- QoS 1, PUBACK und gerätebezogene Bestätigung; Fehler statt ungeprüftem HTTP 200.
- Bedingtes Nullsetzen noch aktiver Grenzen nach bestätigtem autoModel 0 und Rückleseprüfung.
- Separates acMode für HTTP anhand frischer Leistung, MQTT-Rohdaten in Diagnose erhalten.
- Alte dauerhafte Freigabe bewusst nicht übernommen; keine Änderungen an 0.5.11.
- Offline-Tests; Hyper-Hardware und Docker-Build noch nicht geprüft.

## 0.6.2 – 2026-12-28 – Diagnose MQTT-Start

- Bei „MQTT-Dienst nicht verfügbar“ wird jetzt der Grund mitgeloggt (z. B. HTTP-Status des Supervisors, nicht unterstützter Broker, unvollständige Zugangsdaten). Keine Zugangsdaten im Log. Sonst keine Änderung.

## 0.6.1 – 2026-12-28 – Standby-Korrektur (Feedback von Jörg)

- Vollständige Requests mit `inputLimit=0` und `outputLimit=0` akzeptieren `smartMode=1`, `smartMode=0` sowie fehlendes `smartMode`.
- Die bisherige Hyper-Aus-Codierung bleibt unverändert: `deviceAutomation`, `autoModelProgram=0`, `autoModel=0`, Lade- und Entladeleistung 0. Kein erfundener Sollwert, kein zusätzliches Kommando.
- Alle anderen Übersetzungs- und Schreibschutzregeln bleiben unverändert. `acMode` in Reports bleibt ein unveränderter originaler MQTT-Wert.
- Regressionstests für Standby, manuelles Ladeende und HTTP→MQTT, einschließlich ungültiger Befehle. Reale Geräteausführung noch zu prüfen.

## 0.6.0 – 2026-12-28 – GRID-Entwicklungszweig

- Separate App-ID `zendure_grid_bridge`, getrennte Datenhaltung und Ports (8091/8791).
- Automatische MQTT-Dienstanmeldung über Supervisor, ohne manuelle Zugangsdaten.
- Ausschließlich lokale Hyper 2000 und direkte HTTP-Pfade. ZHA-Import, virtuelle Geräte-IPs, Kontoprüfung, Cloud- und FRITZ!Box-Funktionen entfernt.
- Always-on getAll alle 60 Sekunden, ohne zusätzliche Überwachung von ZHA.
- Optionale dauerhafte, geräte- und Controller-IP-gebundene Schreibfreigabe. Standard aus, Wiederaktivierung nur mit frischen Reports; bei Konfigurations-/Identitätskonflikten und Fehlern Widerruf.
- acMode und Leistungswerte unverändert; Diagnose mit Alter der jeweiligen Eigenschaft.
- Übernahme von Gerätesicherungen der 0.5.10 ohne virtuelle IPs, Zugangsdaten oder Freigaben.
- Unveränderte Befehlsübersetzung aus 0.5.10. Kein Praxis- oder Docker-Build-Test dieser Variante.
