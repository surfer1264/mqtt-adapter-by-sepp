"""Read-only HA Supervisor queries."""
import os, json, re, urllib.request, urllib.error
MAX_BACKUP=1024*1024
def supervisor(path, missing_ok=False):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise ValueError("Supervisor-Verbindung fehlt.")
    req = urllib.request.Request("http://supervisor/" + path,
            
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            method="GET")
    try:
        # The Supervisor hostname is supplied by HA; no external destinations.
        with urllib.request.urlopen(req, timeout=8) as resp:
            result = json.loads(resp.read(MAX_BACKUP + 1))
        if result.get("result") != "ok":
            raise ValueError("Supervisor hat die Konfigurationsanfrage abgelehnt.")
        return result.get("data") or {}
    except urllib.error.HTTPError as exc:
        if missing_ok and exc.code == 404:
            return None
        raise ValueError("Supervisor hat die Anfrage abgelehnt (HTTP %d)." % exc.code) from None
    except (OSError, json.JSONDecodeError):
        raise ValueError("Supervisor-Konfiguration nicht erreichbar.") from None

