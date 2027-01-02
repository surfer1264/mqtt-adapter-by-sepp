# Technische Notiz – 0.6.4: Beobachtungs- und Testversion

## Grundlage und Umfang

0.6.3 als Basis; vier von Sepp übergebene Markdown-Analysen vom 29.12.2026 (sepp-zweistufige-bestaetigung, sepp-acmode-analyse, sepp-hyper-stopp-analyse, 3iun-empfehlungen) sind berücksichtigt. Sie enthalten Codeanalyse, keine Bestätigung der realen Hyper-Firmware. Diese Version erweitert bewusst die Diagnose, ohne den Steuerungsalgorithmus oder den Shelly-Controller zu ändern.

- Beibehaltung von QoS 1 mit PUBACK-Prüfung und neuem Paho-Client nach Verbindungsverlust; Jörgs Vorschlag QoS 0 nach nachgewiesenen Gerätequittungen ist noch offen.
- 3,2 s Gesamtwartebudget aus der 0.6.3 statt der vorgeschlagenen 2 s. Kein automatischer Wiederholungsversand, kein Nachsenden verspäteter Sollwerte, keine automatische Protokollumschaltung.
- 0.6.3 akzeptiert bei aktiven Befehlen korrelierte explizite Erfolgsmeldungen oder eindeutig passende neue Reportwerte; Standby verlangt zusätzlich bestätigte Nullwerte. Eine späte Quittung wird nun aufgezeichnet, aber nicht als Erfolg einer neuen HTTP-Anforderung verwendet.
- Controller-Lücke: Nach einem HTTP-Fehler kann der Controller einen alten Sollwert behalten und später eine eigentlich notwendige Änderung überspringen. Änderung an Controller (z. B. dessen Cache nach Fehler invalidieren) ist nicht enthalten; diese muss separat mit Jörg abgestimmt und geprüft werden.
- Weiterhin keine automatische autoModel-Rücksetzung außerhalb des ausdrücklich angeforderten Standby.
- acMode-Ableitung und Schutz gegen fehlende/widersprüchliche Richtungsdaten bleiben aus 0.6.3 bestehen. HTTP 503 bei unklarer Richtung kann den Controller am Schreiben hindern; während des Tests beobachten. Keine 503 allein wegen einer fehlenden Schreibquittung beim Lesen.

## Mitschnitt

Läuft im RAM ab Start, unabhängig von Ingress-Aufrufen. Der Ringpuffer speichert höchstens 16.000 Ereignisse. Eine gesonderte Korrelationsliste mit höchstens 4.096 Einträgen und 180 s Ablaufzeit ordnet auch nach HTTP-Ende eintreffende Quittungen zu. Nach längerem Ablauf gilt eine Quittung als nicht zugeordnet. RAM-Daten gehen bei Neustart verloren; Export vor Neustart/Stoppen, für lange Beobachtung regelmäßig exportieren. Keine Übertragung an einen dritten Dienst und keine dauernden Schreibvorgänge auf HA-Datenträger.

Jedes Ereignis enthält UTC-Zeit und monotone relative Zeit. HTTP-Anforderungen erhalten eine eigene fortlaufende Request-ID; MQTT-Schritte und Replies enthalten sichere numerische messageId, soweit vorhanden. HTTP-Resultat zeigt den berechneten Antwortstatus (keine Garantie der Zustellung an den Controller). Zu einer Quittung werden Zuordnung, Reaktionszeit, verspätete/duplizierte Meldung, success-Typ/Wert und bekannte Ausgabe-Codes gespeichert. Kein beliebiges Roh-Textfeld.

MQTT-Schreibtopics werden passiv zusätzlich abonniert (alle drei bekannten Topic-Präfixe, zwei Schreibpfade). Nur konfigurierte Hyper ohne Identitätskonflikt werden aufgenommen. Ein fremd wirkender Befehl wird als „unknown“ markiert: Der MQTT-Broker verrät bei normaler Zustellung keine sichere Publisher-Identität. Ablehnung optionaler Beobachtungs-Abos beeinträchtigt die ursprünglichen Report-/Reply-Abos nicht. Die UI zeigt Anzahl akzeptierter Beobachtungs-Abos; fehlende Beobachtungs-Abos bedeuten unvollständige Sicht.

Relevante Geräte-Rohwerte und deren Alter/Empfangsreihenfolge – insbesondere autoModel, acMode, Limits, gridInputPower, outputHomePower, hemsState – werden aus dem Cache als numerische Stichprobe gespeichert, inkl. effektiver Richtung. Gewöhnliche Reports werden je Gerät auf etwa eine Stichprobe pro Sekunde begrenzt; Änderungen wichtiger Modus-/Limit-Werte und relevante Leseantworten werden zusätzlich sofort erfasst. Kein lückenloser MQTT-Paketmitschnitt. Regelmäßige und schon in 0.6.3 vorhandene Bestätigungs-Leseanfragen werden mit ID und Annahme durch den MQTT-Client aufgezeichnet.

Export ist pseudonymisiert: H001 usw., keine Gerätenamen, ProductKeys, Seriennummern, Device-IDs, IPs, Benutzernamen, Passwörter oder unselektierte Payloads. Zeit-/Energie-/Betriebsdaten bleiben enthalten. Die UI zeigt Alias neben dem ursprünglichen Namen; die normale Gesamtdiagnose bleibt wie bisher und enthält lokale Identifikatoren. Der Export ist nur über den bestehenden HA-Ingress verfügbar.

## Leistungsprüfung

Der Beobachter sendet **keinen** MQTT-Befehl. Die bestehende Wartungsschleife prüft nach ca. 20 s einen unveränderten Zielwert, Standby zusätzlich nach ca. 90 s. Neue abweichende Sollwerte kennzeichnen alte Prüfungen als überholt; wiederholte identische Sollwerte innerhalb der offenen Prüfung behalten deren erstes Zeitfenster. Falls eine mögliche fremde Anforderung beobachtet wird, wird die Leistungszuordnung als unklar markiert.

Frische Werte: Beide Leistungswerte müssen nach der ersten Anforderung empfangen worden sein, höchstens 30 s alt und numerisch nichtnegativ sein. Toleranz bei Standby 10 W, sonst max. 30 W bzw. 10 % des Sollwerts. Ein „matches“ bedeutet beobachtete Übereinstimmung innerhalb der Toleranz, keine kausale Ausführungsbestätigung. Mögliche Resultate: matches, deviation, no_fresh_power, possible_other_command, abgelöst/abgebrochen. Abweichungen bzw. unklare Beobachtungen stehen in Diagnose und Log; keine automatische Gegenmaßnahme. Quittungen, die erst später kommen, ändern keinen bereits gesendeten HTTP-Code.

Offen bleiben insbesondere das reale Quittungsformat und Flash-Verhalten von deviceAutomation, Wiederanlauf nach Fehlern und die Wirksamkeit der Stoppreinigung. Bitte die Tests im Installationsdokument durchführen. Kein Produktions- oder Dauerbetriebsnachweis.
