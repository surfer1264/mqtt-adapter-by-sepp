# GRID 0.6.12 – Beschleunigte initiale Standby-Vorprüfung

## Befund am 30.12.2026 (0.6.11)
Mitschnitt 9 min 48 s, 107 HTTP-Anfragen, 99 positive aktive Antworten,
8 Standby-504, 100 positive MQTT-Gerätequittungen, kein beobachteter
unbekannter Befehl. In sieben der acht 0-W-Anfragen wurde kein
MQTT-Aus-Befehl publiziert. Eine 0-W-Anfrage erreichte die MQTT-
Abschaltung, der Gerätereport folgte verspätet. Die vollständige
initiale Vorprüfung wartete jeweils auf Modell/Limits nach dem letzten
Leistungsbefehl. Abfragen lagen typischerweise nur 4,5 s auseinander.
Input-/Output-Limits blieben im jüngsten aktiven Reportabschnitt 0,
während die Leistungsvorgaben wechselten. Der Mitschnitt enthält keinen
vollständigen Netzmesswertverlauf.

## Gezielte Änderung
- Ein separater, flüchtiger Nachweis für eine lückenlose Kette eigener,
  positiv quittierter model-8-Leistungsbefehle in derselben Richtung
  derselben autorisierten Quell-IP und MQTT-Verbindung. Vollständige
  Bestätigung der vorhandenen sechs MQTT-Schreibsubscriptions nötig.
- Ein Modell-/Limit-Nachweis muss nach Beginn dieser Kette empfangen
  worden sein, jeder der drei Werte muss höchstens 30 s alt sein:
  autoModel=8, inputLimit=0, outputLimit=0. Innerhalb der Kette werden
  reine gleichgerichtete deviceAutomation-Sollwertänderungen nicht
  als neue direkte Änderungen dieser gespeicherten Limit-Eigenschaften
  behandelt. **Dies ist die gezielte, bedingte Änderung der bisherigen
  Anforderung, dass alle drei Werte nach jedem einzelnen MQTT-
  Leistungsbefehl eintreffen müssen.** Das Verhalten der Firmware ist
  anhand der bisherigen Werte plausibel, aber nicht allgemein garantiert.
- Bei Richtungs-/Quell-IP-/Verbindungs-/Freigabewechsel, fehlender
  vollständiger Befehlsbeobachtung, Fehler, beobachtetem unbekannten
  Befehl, Modellabweichung oder nichtnull/ungültigen Limitwerten
  entfällt dieser Nachweis. Ohne aktuelle vollständige gültige Daten
  bleibt der strenge bisherige Prozess aktiv.
- Recheck unter Bridge-Lock unmittelbar vor dem einmaligen autorisierten
  MQTT-Aus-Befehl. Bei nonzero-Limits weiterhin streng Vor-Nullsetzung
  und danach aktuelle neue Rückmeldung; keinerlei Schnellpfad für
  diese Phase oder die finale Ist-Leistungsprüfung.
- Unverändert: HTTP 200 für Standby erst nach aktuellem gemessenem
  Stillstand (beide Leistungen <=10 W, autoModel=0, beide Limits=0).
  Positive MQTT-Quittierung allein kann weiter HTTP 504 ergeben.
  Kein zusätzlicher oder autonomer Leistungsbefehl, kein eigener Regler,
  keine längere HTTP-Blockade, keine Änderung von 0.6.11-Mitschnittstart,
  Cloud/Fritz/Manager/Übersetzungsmodul. Ausstehende Phase nur bei
  erneutem explizitem autorisierten 0-W-POST fortsetzen.
- Trace-Ereignis standby_fast_preflight und Zähler standbyFastPreflight
  kennzeichnen die Nutzung. Neue confirmationVersion=4 erzwingt
  eine einmalige erneute Freigabe nach Aktualisierung.

## Prüfumfang
154 Python-Tests, inklusive 14 neuer Tests des Schnellpfads und der
Ausschlussbedingungen, DOM-Simulation. Die Tests reproduzieren das
zeitliche Muster des Mitschnitts synthetisch; reale Firmware, Netz-
Regelung und Reaktionszeiten bleiben offen. Der Schnellpfad verkürzt
den Versand des Aus-Befehls, nicht garantiert die tatsächliche
Gerätereaktion. Andere Regelungen bleiben zwingend aus.
