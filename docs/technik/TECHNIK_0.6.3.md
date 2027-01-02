# Technische Notiz – 0.6.3

## Prüfgrundlage
Ausgangspunkt: bereitgestellte 0.6.2, GRID-Controllercode (4 s HTTP-Timeout), Diagnose und Jörgs Fehleranalyse aus der Diskussion. Die vier GitHub-Markdown-Dateianhänge waren nicht abrufbar; die Implementierung basiert daher auf den im Chat zitierten Vorschlägen und vorhandenen Quellen, nicht auf einer vollständigen Auswertung der Anlagen.

## Schreibtransaktion
Ein expliziter autorisierter HTTP-POST eröffnet genau eine Transaktion pro Gerät. Alle bestehenden IP-/Seriennummer-/Befehlsprüfungen bleiben aktiv. Kein paralleler Befehl für dasselbe Gerät (409), verschiedene Geräte dürfen parallel verarbeitet werden. Die gesamte Transaktion hat max. 3,2 s Wartebudget; PUBACK je Phase max. 0,8 s. MQTT QoS 1, retain=false, keine betrieblichen Hintergrundwiederholungen. Bei Verbindungsverlust keine Wiederverwendung des Paho-Clients mit eventuell offenen QoS-1-Kommandos. Bei Publish-/PUBACK-Fehler wird die Freigabe widerrufen.

- Stufe 1: MQTT-PUBACK.
- Stufe 2: korrelierte, nicht retained MQTT-Meldung auf function/invoke/reply bzw. properties/write/reply mit passendem Topic und messageId, explizitem numerischem 1/0 oder booleschem success-Feld. success=0 führt zu 502. Unbekanntes Antwortformat oder nur messageId ist allein kein Erfolg. Ohne explizite positive Antwort kann ein nach Publish eingegangener Report mit passendem Zustand bestätigen. Bei normalen Leistungsbefehlen werden hierbei autoModel=8 und die aktuelle gemessene Leistung mit 10 W Toleranz geprüft; bei Settings die exakten gemeldeten Sollwerte. Positive Geräteantwort bestätigt Annahme (applied=null); frischer passender Zustand bestätigt beobachteten Zustand (applied=true). Empfangsreihenfolge ist keine absolute Garantie der Kausalität.
- 504: keine rechtzeitige Bestätigung; 503: keine Verbindung/PUBACK oder Transaktionsabbruch; 502: explizite Ablehnung oder Publish-Fehler; 409: laufende Transaktion; 422: ungültige Übersetzung. Fehler sind keine Garantie, dass kein Befehl ausgeführt wurde.
- Je Phase höchstens eine zusätzliche getAll-Leseanforderung, nur wenn zur Bestätigung erforderlich; 60-s-Grundintervall bleibt unverändert. Keine automatische neue Leistungsberechnung.

## Standby
Der bekannte deviceAutomation-Aus-Befehl bleibt unverändert. smartMode 0/1 oder fehlend sind bei 0/0 erlaubt. Nach frischem autoModel=0 werden ausschließlich nachweislich noch von 0 verschiedene inputLimit-/outputLimit-Werte durch properties/write auf 0 gesetzt; keine Änderung anderer Einstellungen. Danach müssen frische Reports autoModel=0, beide Limits=0 sowie gridInputPower und outputHomePower <=10 W zeigen. Die zweite Phase findet nur innerhalb der autorisierten HTTP-Anforderung statt. Kein Vorgriff auf alte Reportwerte. Falls der Hyper anders antwortet oder zu langsam ist, bleibt der HTTP-Erfolg aus. Der Test muss zeigen, ob diese Methode auf der realen Firmware funktioniert; die Ursache aus der 0.6.2-Diagnose ist nicht bewiesen.

## Richtung
Nur HTTP-Report für GRID: aus gridInputPower und outputHomePower, beide frisch gemäß Report-Zeitlimit und höchstens 60 s Zeitdifferenz. Bei Ausgabe >10 W und Bezug <=10 W acMode=2. Bei Bezug oder Standby und Ausgabe <=10 W acMode=1. Bei beiden >10 W, fehlenden, negativen oder zu weit auseinanderliegenden Werten HTTP 503. Keine Änderung der MQTT-Rohdaten. UI und Diagnose zeigen raw und effective separat.

## Offen / Praxistest
Das konkrete Hyper-Antwortschema, Reaktionszeiten, möglicher Flash-Schreibzyklus und die Wirkung des nachgelagerten Nullsetzens sind nicht hardwareverifiziert. QoS 1 bedeutet mindestens einmal (Duplikate durch MQTT-Lieferung sind möglich). Keine Aussage, dass ein Time-out einen bereits angenommenen Befehl zurücknimmt. Kein automatischer Wechsel auf hemsEP, keine unbewiesene alternative Protokollsequenz. Bei nicht ausreichend zuverlässiger Bestätigung reale MQTT-Reply-/Report-Mitschnitte erfassen und Protokoll gezielt anpassen. Bis dahin Teststand, keine Freigabe zum Dauerbetrieb.
