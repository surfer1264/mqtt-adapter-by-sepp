# Zendure GRID MQTT Bridge 0.6.1

Eigenständiger Entwicklungszweig auf Basis der 0.5.10, nur für Zendure GRID und bereits lokal angebundene Hyper 2000. Automatische MQTT-Zugangsdaten über den HA Supervisor, Geräteerkennung aus lokalen Reports, eigenständige getAll-Abfrage alle 60 Sekunden, optionale dauerhafte HTTP-Schreibfreigabe. Keine Leistungsregelung, kein laufendes Zendure-HA erforderlich, kein Zugriff auf HA-Konfigurationsdateien oder Cloud-/Router-Sperren. Standardport 8091; Ingress 8791.

**Neu in 0.6.1:** Standby/„Manuelles Laden beenden“ mit `smartMode: 1` und beiden Limits auf 0 wird als Hyper-Aus-Befehl übersetzt.

Die App befindet sich im experimentellen Entwicklungsstand. Sie wird zunächst im Nur-Lesen-Modus betrieben. Vor Freigabe alle anderen Leistungsregelungen beenden. Einzelheiten im Reiter Dokumentation.
