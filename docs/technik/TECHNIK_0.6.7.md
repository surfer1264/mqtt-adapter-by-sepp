# Technische Notiz – 0.6.7

## Datenbasis 0.6.6, 29.12.2026

Der 11:42-minütige reale MQTT-Mitschnitt enthält 112 aktive Leistungsbefehle, 111 positive Geräteantworten, eine fehlende Antwort, keine HTTP-422-Ablehnungen nach Schreibfreigabe. Median der Weiterleitungsverzögerung 0 ms (max. 3 ms); Median der positiven Geräteantwort 639 ms (min. 574, max. 869 ms). 46 erstmals passende Leistungsmeldungen in der Aufzeichnung: Median 7,926 s (min. 2,817, max. 13,372 s), nicht als exakte physische Reaktionszeit zu interpretieren. Die gemeldete Istleistung kann der tatsächlichen Leistung zeitlich hinterherlaufen. Die restlichen Befehle wurden überwiegend durch neue Sollwerte abgelöst; 8 von 8 abgeschlossenen 20-s-Prüfungen waren passend.

Volllast: erster großer Sollwert 13:09:48, gemeldete 3.600 W um 13:10:41. Erster Abregelbefehl 13:11:21, gemeldete 2.431 W um 13:11:40, gemeldete 1.593 W um 13:12:42. Am Ende des Controller-Diagnosesnapshots 9 W Netzbezug bei Sollwert 10 W. Kein vollständiger 0-W-Sollwert in diesem Mitschnitt; die Standby-Vorbereitung der 0.6.6 wurde also nicht geprüft. Exakte Verbraucher-Schaltzeit und kontinuierlicher Shelly-Netzleistungsverlauf liegen nicht vor.

In der 0.6.6 wurden neben 36 periodischen getAll-Abfragen 112 zusätzliche getAll-Abfragen zur Befehlsbestätigung gesendet. Fast alle Befehle erhielten aber bereits in weniger als einer Sekunde eine positive Quittung. Ein Zusammenhang zwischen Zusatzabfragen und Report-Verzögerung ist eine zu testende Hypothese, kein nachgewiesener Firmwarefehler.

## Geänderte Logik

- Ausschließlich bei vollständigen, autorisierten aktiven Leistungsbefehlen (Laden oder Entladen ungleich 0) wird der zusätzliche getAll-Lesevorgang bis 1,1 s nach MQTT-Publish zurückgestellt.
- Erfolgreiche korrelierte Gerätequittung oder frischer tatsächlicher Zielzustand beendet die Transaktion sofort nach den bisherigen Kriterien. Kein künstliches 1,1-s-Warten bei früher Bestätigung.
- Fehlt beides, einmal getAll innerhalb des bestehenden 3,2-s-Gesamtbudgets senden. Ein Timer-Wartefenster per Condition lässt den MQTT-Callback weiterarbeiten. Bei Sperre, Abweisung oder Verbindungsausfall bricht die bestehende Transaktionsprüfung ab; kein autonomes Wiederholen. Das 18-s-Fenster für identische Wiederholanfragen und positive verspätete Quittungen bleibt.
- Standby, Vor-Nullsetzung, Nachkorrektur, Einstellungsschreiben, PUBACK/Quell-IP/Seriennummerprüfung und übrige Schutzfunktionen unverändert. Regelmäßiges getAll alle 60 s bleibt. Kein künstliches Aktualisieren oder Vorhersagen der Leistung aus Sollwerten.
- activeReadSkipped zählt erfolgreiche aktive HTTP-Befehle ohne zusätzliche getAll-Abfrage. activeReadFallback zählt tatsächliche zusätzliche aktive Abfrageversuche. Standby- und Einstellungsabfragen bleiben getrennt. Das normale MQTT-Read-Protokoll und die Felder bleiben unverändert.
- UI: keine rohe JSON-Parser-Meldung bei HTML/plain-text-HTTP-Antwort; stattdessen Statuscode und verständlicher Hinweis. Eine erfolgreiche Statusaktualisierung räumt den zugehörigen alten Statusfehler weg. Fehler gesonderter Benutzeraktionen bleiben sichtbar, bis sie ersetzt werden.

## Vergleich und Grenzen

Erwartung: Unter ähnlichen Bedingungen wären 111 von 112 Zusatzabfragen des letzten Tests entbehrlich gewesen. Diese Zahl ist ein hypothetischer Vergleich; sie hängt davon ab, ob Antwortzeit und Telemetrie unter der 0.6.7 gleich bleiben. Weniger getAll kann auch weniger vollständige Reports zur Folge haben. Daher Report-Frische, Sollwert-zu-Report-Latenz und Reaktion bei Lastwechsel aus dem nächsten Mitschnitt vergleichen. Falls langsamer oder Werte unvollständig werden, die Änderung revidieren statt die Reglerparameter blind zu verstellen.

App-Slug, Standardport 8091, Ingress 8791, Gerätezuordnung und confirmationVersion 3 bleiben unverändert. 0.5.11 und GRID-Skripte unverändert. Kein reales Gerät mit der 0.6.7 getestet; keine garantierte Geschwindigkeitssteigerung.
