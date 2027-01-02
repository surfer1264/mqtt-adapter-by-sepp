"""Read-only Zendure-HA storage identity extraction (from 0.5.15)."""
import os, stat, json, re
from pathlib import Path
ROOT = Path("/homeassistant/.storage")
MAX_FILE = 16 * 1024 * 1024
MAX_REPLY = 1024 * 1024
ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HYPER = frozenset(("hyper2000", "hyper2000_3.0"))
VENDOR_DOMAINS = ("zendure.com", "zendure.tech", "zen-iot.com")

class ImportError(ValueError):
    """Fixed, non-sensitive errors only."""

def load_storage(root, name):
    """Only the two fixed files are used. Never follow a file symlink."""
    if name not in ("zendure_ha.storage",):
        raise ImportError("Nicht unterstützte HA-Datei.")
    try:
        # Open the directory and then a known regular file relative to it.
        dfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
            with os.fdopen(fd, "rb") as f:
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                    raise ImportError("HA-Datei nicht lesbar oder zu groß.")
                raw = f.read(MAX_FILE + 1)
        finally:
            os.close(dfd)
        if len(raw) > MAX_FILE:
            raise ImportError("HA-Datei zu groß.")
        def unique(items):
            result={}
            for k,v in items:
                if k in result: raise ValueError()
                result[k]=v
            return result
        data = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(data, dict) or data.get("key") != name or data.get("version") != 1:
            raise ImportError("HA-Speicherformat nicht unterstützt.")
        if not isinstance(data.get("data"), dict):
            raise ImportError("HA-Speicherformat nicht unterstützt.")
        return data["data"]
    except ImportError:
        raise
    except (OSError, ValueError, TypeError, RecursionError):
        raise ImportError("HA-Speicher nicht verfügbar. ZHA zuerst einrichten und vollständig laden; App-Konfigurationszugriff prüfen.") from None

def label_key(label):
    """Natural, case-insensitive ordering: 01, 02, 03, 10."""
    return tuple((1,int(part)) if part.isdigit() else (0,part.casefold())
                 for part in re.split(r"([0-9]+)",label))

def row_key(row):
    return (row["direct"],label_key(row["label"]),row.get("sn",""),row.get("deviceId",""))

def records(raw):
    """Select only exact supported identity/model fields, never broker credentials."""
    if not isinstance(raw, list) or not raw or len(raw)>128:
        raise ImportError("Keine eindeutige Zendure-Geräteliste vorhanden.")
    result=[]
    serials=set()
    ids=set()
    for item in raw:
        if not isinstance(item,dict):
            raise ImportError("Ungültige Zendure-Geräteliste.")
        model=item.get("productModel")
        if not isinstance(model,str) or not 1<=len(model)<=128:
            raise ImportError("Gerätemodell fehlt.")
        model=model.lower().replace(" ","")
        label=item.get("deviceName") or model
        if not isinstance(label,str) or not 1<=len(label)<=128 or any(ord(c)<32 for c in label):
            raise ImportError("Ungültiger Gerätename.")
        # Native and unknown devices are never emulated or remapped.
        if model not in HYPER:
            result.append({"label":label,"model":model,"direct":True})
            continue
        sn,prod,dev=(item.get(k) for k in ("snNumber","productKey","deviceKey"))
        if any(not isinstance(x,str) or not ID.fullmatch(x) for x in (sn,prod,dev)):
            raise ImportError("Hyper-Identität unvollständig.")
        if sn in serials or dev in ids:
            raise ImportError("Doppelte Hyper-Identität.")
        serials.add(sn);ids.add(dev)
        result.append({"label":label,"model":model,"direct":False,"sn":sn,"prodkey":prod,"deviceId":dev})
    return sorted(result,key=row_key)

def local_records(root=ROOT):
    data=load_storage(root,"zendure_ha.storage")
    devices=data.get("devices")
    if not isinstance(devices,dict):
        raise ImportError("ZHA-Geräteliste noch nicht gespeichert.")
    return records(devices.get("deviceList"))

