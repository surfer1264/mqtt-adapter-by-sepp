"""Explicit, renewable host firewall restriction for the confirmed ZHA broker.

No MQTT client, credentials, token lookup, router calls or power control.
The kernel lease fails open if the app stops renewing it; saved intent
allows restoration when the app restarts, subject to identity checks.
"""
import hashlib
import ipaddress
import json
import threading
import time
from pathlib import Path
import cloud_mqtt_probe as cp
import access_store as ns

TABLE = "zgrid_cloud_mqtt_guard"
MARKER = "Zendure GRID MQTT Bridge renewable guard v1 port "
LEASE = 300
INTERVAL = 30
MAX_TARGETS = 64
Error = cp.ProbeError


def identity(root, devices, mqtt_host):
    host, port, vendor, records = cp.endpoint(root)
    if not vendor or port not in cp.PORTS:
        raise Error("Zendure-Cloud-MQTT-Ziel nicht freigegeben.")
    if not cp.local_broker_safe(mqtt_host):
        raise Error("Lokaler Mosquitto nicht eindeutig erkannt.")
    ids = {(d["sn"], d["prodkey"], d["deviceId"]) for d in devices}
    remote = {(d["sn"], d["prodkey"], d["deviceId"]) for d in records if not d["direct"]}
    if not ids or len(ids) != len(devices) or ids != remote or any(d["direct"] for d in records):
        raise Error("ZHA-Geräteliste nicht eindeutig oder weitere Geräte vorhanden.")
    return {"host": host, "port": port, "identities": hashlib.sha256(
        json.dumps(sorted(ids)).encode()).hexdigest()}


def batch(targets, port, existing=None, replace=False):
    """Atomic transaction, only the separately owned table and exact targets."""
    if type(port) is not int or port not in cp.PORTS or not 1 <= len(targets) <= MAX_TARGETS:
        raise Error("Ungültige Sperrziele.")
    clean = {}
    for value, seconds in targets.items():
        ip = str(cp.public_ip(value))
        if type(seconds) is not int or not 1 <= seconds <= LEASE or ip in clean:
            raise Error("Ungültige Sperrdauer oder doppelte Adresse.")
        clean[ip] = seconds
    lines = []
    if existing is None:
        lines.extend([
            f'create table inet {TABLE} {{ comment "{MARKER}{port}"; }}',
            f'add chain inet {TABLE} zmb_out {{ type filter hook output priority -5; policy accept; }}',
            f'add chain inet {TABLE} zmb_in {{ type filter hook input priority -5; policy accept; }}'])
    else:
        existing = {str(cp.public_ip(ip)) for ip in existing}
        if not replace and len(set(clean) | existing) > MAX_TARGETS:
            raise Error("Zu viele Sperrziele; keine Erneuerung.")
    for version, kind, field in ((4, "ipv4_addr", "ip"), (6, "ipv6_addr", "ip6")):
        subset = {ip: ttl for ip, ttl in clean.items() if ipaddress.ip_address(ip).version == version}
        name = f"cloud{version}"
        if existing is None:
            lines.append(f"add set inet {TABLE} {name} {{ type {kind}; flags timeout; timeout {LEASE}s; }}")
            lines.append(f"add rule inet {TABLE} zmb_out {field} daddr @{name} tcp dport {port} counter reject with tcp reset")
            lines.append(f"add rule inet {TABLE} zmb_in {field} saddr @{name} tcp sport {port} counter reject with tcp reset")
        elif replace:
            # Explicit list edit: atomically replace only our own target sets.
            # Preserve the table, rules and packet counters.
            lines.append(f"flush set inet {TABLE} {name}")
        else:
            # Atomically recreate only the currently resolved elements.
            # Older DNS targets keep their existing kernel expiration;
            # they aren't extended, even across a Bridge restart.
            overlap = set(subset) & existing
            if overlap:
                lines.append(f"delete element inet {TABLE} {name} {{ {', '.join(sorted(overlap))} }}")
        if subset:
            elements = ", ".join(f"{ip} timeout {ttl}s" for ip, ttl in sorted(subset.items()))
            lines.append(f"add element inet {TABLE} {name} {{ {elements} }}")
    return "\n".join(lines) + "\n"


class Firewall(cp.NftReader):
    def status(self):
        rows = self._json(["list", "tables"])
        if not any(x.get("table", {}).get("family") == "inet" and
                   x.get("table", {}).get("name") == TABLE for x in rows if isinstance(x, dict)):
            return dict(exists=False, owned=False, port=None, targets=[], packets=0)
        rows = self._json(["list", "table", "inet", TABLE])
        tables = [x["table"] for x in rows if isinstance(x, dict) and isinstance(x.get("table"), dict)]
        port = None
        if len(tables) == 1 and tables[0].get("family") == "inet" and tables[0].get("name") == TABLE:
            marker = tables[0].get("comment")
            if marker is None:
                p = self.runner(["nft", "list", "table", "inet", TABLE])
                lines = [line.strip() for line in p.stdout.splitlines() if line.strip()]
                if not p.returncode and len(lines) >= 2 and lines[0] == f"table inet {TABLE} {{":
                    for candidate in cp.PORTS:
                        if lines[1] == f'comment "{MARKER}{candidate}"':
                            marker = MARKER + str(candidate)
            port = next((p for p in cp.PORTS if marker == MARKER + str(p)), None)
        if port is None:
            return dict(exists=True, owned=False, port=None, targets=[], packets=0)
        targets = []
        packets = 0
        sets = [x["set"] for x in rows if isinstance(x, dict) and isinstance(x.get("set"), dict)]
        if sorted(s.get("name", "") for s in sets) != ["cloud4", "cloud6"]:
            raise Error("Eigene MQTT-Sperrtabelle hat unerwartete Struktur.")
        for s in sets:
            for element in s.get("elem", []):
                # Timed elements are usually explicit elem objects.
                # No dependence on version-specific expiry units.
                v = element.get("elem", {}) if isinstance(element, dict) else {}
                addr = v.get("val") if isinstance(element, dict) else element
                targets.append(str(cp.public_ip(addr)))
        if len(targets) > MAX_TARGETS:
            raise Error("Zu viele Sperrziele.")
        for row in rows:
            for expr in row.get("rule", {}).get("expr", []) if isinstance(row, dict) else []:
                n = expr.get("counter", {}).get("packets", 0) if isinstance(expr, dict) else 0
                if type(n) is int and n >= 0:
                    packets += n
        return dict(exists=True, owned=True, port=port, targets=targets, packets=packets)

    def check(self, targets, port, replace=False):
        before = self.status()
        if before["exists"] and (not before["owned"] or before["port"] != port):
            raise Error("Andere Sperrtabelle vorhanden. Keine Änderung.")
        script = batch(targets, port, before["targets"] if before["exists"] else None, replace=replace)
        if self.runner(["nft", "--check", "--file", "-"], script).returncode:
            raise Error("Firewall-Trockenprüfung der Zendure-Cloud-MQTT-Sperre fehlgeschlagen.")
        return script

    def precheck(self, ips, port):
        self.check({ip: LEASE for ip in ips}, port)

    def apply(self, targets, port, replace=False):
        script = self.check(targets, port, replace=replace)
        if self.runner(["nft", "--file", "-"], script).returncode:
            raise Error("Zendure-Cloud-MQTT-Sperre konnte nicht aktualisiert werden.")
        after = self.status()
        if not after["owned"] or after["port"] != port or not set(targets).issubset(after["targets"]) or (replace and set(targets)!=set(after["targets"])):
            raise Error("Zendure-Cloud-MQTT-Sperre nicht eindeutig bestätigt.")
        return after

    def stop(self):
        before = self.status()
        if not before["exists"]:
            return
        if not before["owned"]:
            raise Error("Fremde Sperrtabelle – keine Änderung.")
        if self.runner(["nft", "delete", "table", "inet", TABLE]).returncode:
            raise Error("Sperrtabelle nicht entfernt; Kernel-Sperre läuft aus.")
        if self.status()["exists"]:
            raise Error("Sperrtabelle weiterhin vorhanden.")


class Guard:
    def __init__(self, path, firewall=None, resolver=cp.resolve, clock=time.monotonic):
        self.path = Path(path) / "cloud_guard.json"
        self.policy_path = Path(path) / "cloud_targets.json"
        self.policy = {"manual": [], "excluded": []}
        self.policy_error = False
        self.dns_addresses = []
        # After an edit or a restart with saved policy, replace the exact sets
        # once so a previously deleted target cannot survive a crash.
        self.replace_pending = self.policy_path.exists()
        try:
            if self.replace_pending:
                self.policy = cp.target_policy(json.loads(self.policy_path.read_text()))
        except (ValueError, OSError, TypeError):
            self.policy_error = True
        self.firewall = firewall or Firewall()
        self.resolver = resolver
        self.clock = clock
        self.lock = threading.RLock()
        self.intent = None
        self.last = None
        self.view = dict(desired=False, state="off", message="Zendure-Cloud-MQTT-Sperre ausgeschaltet.",
                         addresses=[], packets=0, updated=None)
        try:
            if self.path.exists():
                raw = json.loads(self.path.read_text())
                if raw == {"enabled": False}:
                    return
                if (set(raw) != {"enabled", "host", "port", "identities"} or raw["enabled"] is not True
                        or not isinstance(raw["identities"], str) or len(raw["identities"]) != 64):
                    raise ValueError()
                host, port, vendor = cp.parse_endpoint(str(raw["host"]) + ":" + str(raw["port"]))
                if not vendor or port not in cp.PORTS or raw["host"] != host or raw["port"] != port:
                    raise ValueError()
                self.intent = {k: raw[k] for k in ("host", "port", "identities")}
                self._view("pending", "Gespeicherte Sperre wird geprüft.")
        except (OSError, ValueError, TypeError, KeyError):
            self._view("error", "Gespeicherte Sperre nicht lesbar; keine automatische Aktivierung.")

    def _view(self, state, message, fw=None):
        self.view = dict(desired=self.intent is not None, state=state, message=message,
                         addresses=sorted(fw["targets"]) if fw else [],
                         packets=fw["packets"] if fw else None, updated=time.time(),
                         host=self.intent["host"] if self.intent else None,
                         port=self.intent["port"] if self.intent else None)

    def snapshot(self):
        view = dict(self.view)
        # Policy is replaced as a whole; never acquire the guard lock from
        # Bridge.status(), which already holds the Bridge lock.
        policy = self.policy
        view["targetPolicy"] = {**{k:list(v) for k,v in policy.items()},
                                "revision":cp.policy_revision(policy),
                                "error":self.policy_error,
                                "dnsAddresses":list(self.dns_addresses)}
        if view["state"] == "active" and (self.last is None or self.clock() - self.last >= LEASE):
            view.update(state="error", message="Letzte bestätigte Sperre abgelaufen; Status unbekannt.")
        return view

    def _renew(self, ident, dns=None):
        if self.policy_error:
            raise Error("Gespeicherte IP-Verwaltung ungültig; keine Erneuerung.")
        now = self.clock()
        dns = cp.checked_ips(dns if dns is not None else self.resolver(ident["host"], ident["port"]))
        ips = cp.effective_targets(dns,self.policy)
        if not ips:
            raise Error("Keine aktiven Sperrziele. IP-Verwaltung prüfen.")
        # An excluded target cannot be renewed. Explicit edits and the first
        # renewal after loading saved policy also remove all obsolete elements.
        targets = {ip: LEASE for ip in ips}
        fw = (self.firewall.apply(targets, ident["port"], replace=True)
              if self.replace_pending else self.firewall.apply(targets, ident["port"]))
        self.replace_pending = False
        self.dns_addresses = dns
        self.last = now
        self._view("active", "Zendure-Cloud-MQTT über HA gesperrt; automatische Erneuerung aktiv.", fw)

    def enable(self, root, devices, mqtt_host, fresh, enabled, preview, body):
        with self.lock:
            if self.intent is not None:
                raise Error("Zendure-Cloud-MQTT-Sperre bereits angefordert. Erst freigeben.")
            if (not enabled or not fresh or body.get("confirm") is not True or not preview.get("ready")
                    or body.get("revision") != preview.get("revision")):
                raise Error("Sperrvoraussetzungen nicht erfüllt oder Ziel geändert. Diagnose erneut ausführen.")
            ident = identity(root, devices, mqtt_host)
            if (ident["host"], ident["port"]) != (preview["host"], preview["port"]):
                raise Error("Zendure-Cloud-MQTT-Ziel geändert.")
            if (self.policy_error or preview.get("policyRevision") != cp.policy_revision(self.policy)
                    or cp.effective_targets(preview["dnsAddresses"],self.policy)!=preview["addresses"]):
                raise Error("IP-Verwaltung geändert. Diagnose erneut ausführen.")
            self.intent = ident
            try:
                self._renew(ident, preview["dnsAddresses"])
                ns.write_json(self.path, dict(ident, enabled=True))
            except (ValueError, OSError):
                self.intent = None
                self.last = None
                self._view("error", "Sperre nicht dauerhaft bestätigt; Freigabe prüfen. Kernel-Lease läuft aus.")
                raise Error("Zendure-Cloud-MQTT-Sperre nicht erfolgreich gespeichert/bestätigt. Freigabe prüfen; Kernel-Lease läuft aus.") from None
            return self.snapshot()

    def update_policy(self, root, devices, mqtt_host, fresh, enabled, body):
        with self.lock:
            if not enabled or body.get("confirm") is not True:
                raise Error("IP-Verwaltung ausdrücklich bestätigen und App-Berechtigungen aktivieren.")
            if body.get("revision") != cp.policy_revision(self.policy):
                raise Error("IP-Verwaltung wurde geändert. Bitte aktualisieren.")
            policy = cp.target_policy(body.get("policy"))
            if policy == self.policy and not self.policy_error:
                return self.snapshot()
            dns = None
            if self.intent is not None:
                if not fresh:
                    raise Error("Nicht alle lokalen Hyper liefern aktuelle Reports.")
                ident = identity(root, devices, mqtt_host)
                if ident != self.intent:
                    raise Error("Broker oder Gerätezuordnung geändert. Erst freigeben.")
                dns = cp.checked_ips(self.resolver(ident["host"],ident["port"]))
                if not cp.effective_targets(dns,policy):
                    raise Error("Letztes Sperrziel nicht entfernen. Stattdessen Zendure-Cloud-MQTT freigeben.")
            try:
                ns.write_json(self.policy_path,policy)
            except OSError:
                raise Error("IP-Verwaltung nicht gespeichert.") from None
            self.policy = policy
            self.policy_error = False
            self.replace_pending = True
            if self.intent is not None:
                try:
                    self._renew(self.intent,dns)
                except (ValueError,OSError) as exc:
                    self._view("error","IP-Liste gespeichert, Firewall-Änderung nicht bestätigt. "
                               "Erneuter Versuch folgt; bisherige Kernel-Lease läuft aus.")
                    raise Error(self.view["message"]) from exc
            return self.snapshot()

    def disable(self, body):
        if body.get("confirm") is not True:
            raise Error("Freigabe bestätigen.")
        with self.lock:
            self.intent = None
            self.last = None
            try:
                ns.write_json(self.path, {"enabled": False})
            except OSError:
                self._view("error", "Freigabe nicht speicherbar. App-Berechtigung ausschalten und neu starten.")
                raise Error("Freigabe nicht speicherbar. App-Berechtigung ausschalten und neu starten.") from None
            try:
                self.firewall.stop()
            except ValueError as exc:
                self._view("error", str(exc))
                raise
            self._view("off", "Zendure-Cloud-MQTT freigegeben (eigene Sperre entfernt).")
            return self.snapshot()

    def tick(self, inputs):
        with self.lock:
            if self.intent is None:
                return
            try:
                root, devices, mqtt_host, _fresh, enabled = inputs()
                if not enabled:
                    raise Error("Sperroption oder ZHA-Zugriff deaktiviert.")
                ident = identity(root, devices, mqtt_host)
                if ident != self.intent:
                    raise Error("Broker oder Gerätezuordnung geändert. Freigeben und neu bestätigen.")
                self._renew(ident)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                # No renewal on validation/DNS/firewall errors. Existing
                # bounded leases expire without blocking other destinations.
                reason = str(exc) if isinstance(exc, cp.ProbeError) else "Voraussetzung, DNS oder Firewall prüfen."
                self._view("error", "Sperre nicht erneuert: " + reason + " Kernel-Lease läuft aus; erneuter Versuch folgt.")

    def run(self, stop, inputs):
        while not stop.is_set():
            self.tick(inputs)
            stop.wait(INTERVAL)
