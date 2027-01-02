# Zendure GRID MQTT Bridge

Lokale MQTT/HTTP-Bridge für Zendure GRID und Hyper 2000. Stellt die MQTT-Reports der Hyper per HTTP bereit und leitet freigegebene Leistungsbefehle des GRID-Controllers per MQTT weiter. Keine eigene Leistungsregelung. Benötigt Mosquitto; Zugangsdaten kommen automatisch vom Supervisor.

Standardport 8091 (GRID-Controller), Oberfläche über Ingress. Optional: Cloud-MQTT-Sperre, FRITZ!Box-Internetsperre, Zendure-Manager OFF – alle ab Werk aus.

**Experimentell.** Vor der Freigabe alle anderen Regelungen beenden. Einrichtung, Update und Fehlerbehebung im Reiter **Dokumentation**, Änderungen im Reiter **Changelog**.
