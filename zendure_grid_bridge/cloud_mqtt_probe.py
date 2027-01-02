"""Read-only ZHA MQTT endpoint inspection and firewall dry-run helpers.

No cloud login, no token lookup, no MQTT publishes, no HA configuration writes.
Only the permanent guard may change its own firewall table.
"""
import hashlib
import ipaddress
import json
import re
import subprocess
import sys
import zha_identity as zi

PORTS=(1883,8883)
MAX_OUTPUT=2*1024*1024
DNS_NAME=re.compile(r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
class ProbeError(ValueError):
    pass

def parse_endpoint(value):
    # The original ZHA passes the stored host and port to Paho connect().
    # Don't accept URL credentials, schemes, query parameters, or paths.
    if not isinstance(value,str) or not 1<=len(value)<=260 or value!=value.strip() or any(c in value for c in "/?#@\\%"):
        raise ProbeError("Gespeicherte Zendure-Cloud-MQTT-Adresse hat ein nicht unterstütztes Format.")
    host,port=value,1883
    if value.startswith("["):
        m=re.fullmatch(r"\[([a-fA-F0-9:]+)\](?::([0-9]{1,5}))?",value)
        if not m:raise ProbeError("Gespeicherte Zendure-Cloud-MQTT-Adresse ungültig.")
        host=m[1];port=int(m[2]) if m[2] else 1883
    elif value.count(":")==1:
        host,p=value.rsplit(":",1)
        if not re.fullmatch(r"[0-9]{1,5}",p):raise ProbeError("Gespeicherter Zendure-Cloud-MQTT-Port ungültig.")
        port=int(p)
    elif ":" in value:
        # Unbracketed IPv6 is ambiguous with ZHA's rsplit algorithm.
        raise ProbeError("Mehrdeutige IPv6-Brokeradresse; keine automatische Sperre.")
    if not 1<=port<=65535:raise ProbeError("Gespeicherter Zendure-Cloud-MQTT-Port ungültig.")
    host=host.lower()
    if host.endswith("."):host=host[:-1]
    try:
        addr=ipaddress.ip_address(host)
        return str(addr),port,False
    except ValueError:pass
    if not DNS_NAME.fullmatch(host):
        raise ProbeError("Gespeicherter Zendure-Cloud-MQTT-Hostname ungültig.")
    vendor=any(host==d or host.endswith("."+d) for d in zi.VENDOR_DOMAINS)
    return host,port,vendor

def endpoint(root):
    data=zi.load_storage(root,"zendure_ha.storage")
    devices=data.get("devices")
    if not isinstance(devices,dict) or not isinstance(devices.get("mqtt"),dict):
        raise ProbeError("Gespeicherte Zendure-Cloud-MQTT-Verbindung fehlt; ZHA zuerst laden.")
    # Only the URL is returned; the remaining MQTT fields never leave storage parsing.
    host,port,vendor=parse_endpoint(devices["mqtt"].get("url"))
    records=zi.records(devices.get("deviceList"))
    return host,port,vendor,records

def public_ip(value):
    if not isinstance(value,str) or "%" in value:raise ProbeError("Ungültige IP-Adresse.")
    try:
        ip=ipaddress.ip_address(value)
    except (ValueError,TypeError):
        raise ProbeError("Ungültige IP-Adresse.") from None
    if ip.version==6 and ip.ipv4_mapped:ip=ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified or ip.is_loopback or ip.is_link_local:
        raise ProbeError("Keine öffentliche Unicast-IP-Adresse; keine Sperre.")
    return ip

def checked_ips(values):
    if not isinstance(values,(list,tuple)) or not 1<=len(values)<=32:
        raise ProbeError("Keine eindeutige oder zu große DNS-Zielliste.")
    return [str(ip) for ip in sorted(set(public_ip(v) for v in values),key=lambda ip:(ip.version,int(ip)))]

def target_policy(value):
    """Only explicit public IP literals, never ranges, hostnames or local networks."""
    if not isinstance(value,dict) or set(value)!={"manual","excluded"}:
        raise ProbeError("Ungültige IP-Verwaltung.")
    result={}
    for key in ("manual","excluded"):
        items=value[key]
        if not isinstance(items,list) or len(items)>32:
            raise ProbeError("Maximal 32 manuelle bzw. deaktivierte IP-Adressen.")
        clean=[str(public_ip(v)) for v in items]
        if len(set(clean))!=len(clean):
            raise ProbeError("Doppelte IP-Adresse.")
        result[key]=sorted(clean)
    if set(result["manual"]) & set(result["excluded"]):
        raise ProbeError("IP-Adresse zuerst aus der manuellen oder deaktivierten Liste entfernen.")
    return result

def policy_revision(policy):
    return hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()

def effective_targets(dns,policy):
    automatic=set(checked_ips(dns))
    policy=target_policy(policy)
    return sorted((automatic-set(policy["excluded"]))|set(policy["manual"]),
                  key=lambda v:(ipaddress.ip_address(v).version,int(ipaddress.ip_address(v))))

def run(args,stdin=None,timeout=6):
    try:
        p=subprocess.run(args,input=stdin,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         timeout=timeout,check=False)
    except (OSError,subprocess.TimeoutExpired):
        raise ProbeError("Lokales Diagnosewerkzeug nicht verfügbar oder Zeitlimit erreicht.") from None
    if len(p.stdout)>MAX_OUTPUT or len(p.stderr)>MAX_OUTPUT:
        raise ProbeError("Diagnoseantwort zu groß.")
    return p

def resolve(host,port):
    # Bounded DNS resolution in a child, with no token, no TCP probe or broker connection.
    code="import socket,sys,json; print(json.dumps(sorted({x[4][0] for x in socket.getaddrinfo(sys.argv[1],int(sys.argv[2]),socket.AF_UNSPEC,socket.SOCK_STREAM)})))"
    p=run([sys.executable,"-c",code,host,str(port)])
    if p.returncode:raise ProbeError("Zendure-Cloud-MQTT-DNS derzeit nicht auflösbar.")
    try:return checked_ips(json.loads(p.stdout))
    except (ValueError,TypeError):raise ProbeError("Keine vollständig öffentliche DNS-Zielliste.") from None

def observed_sockets(ips,port):
    # A shared host namespace can show multiple processes; don't identify a
    # specific process, collect unrelated peers, or initiate a connection.
    p=run(["ss","-H","-t","-n","state","established"])
    if p.returncode:raise ProbeError("TCP-Verbindungsdiagnose nicht verfügbar.")
    counts={ip:0 for ip in ips}
    for line in p.stdout.splitlines():
        fields=line.split()
        if len(fields)<4:continue
        try:
            a,b=fields[-1].rsplit(":",1)
            if int(b)!=port:continue
            ip=public_ip(a.strip("[]").split("%",1)[0])
            if str(ip) in counts:counts[str(ip)]+=1
        except (ProbeError,ValueError):continue
    return [{"ip":ip,"established":count} for ip,count in counts.items() if count]

def local_broker_safe(host):
    if host=="core-mosquitto":return True
    try:
        a=ipaddress.ip_address(host)
        return (a.is_private or a.is_loopback or a.is_link_local) and not a.is_unspecified and not a.is_multicast
    except (ValueError,TypeError):return False

class NftReader:
    def __init__(self,runner=run):
        self.runner=runner
    def _json(self,args):
        p=self.runner(["nft","-j",*args])
        if p.returncode:raise ProbeError("nftables nicht verfügbar oder keine Berechtigung.")
        try:
            r=json.loads(p.stdout)
            rows=r["nftables"]
            if not isinstance(rows,list):raise ValueError()
            return rows
        except (ValueError,TypeError,KeyError):raise ProbeError("nftables-Antwort nicht lesbar.") from None
class CloudDiagnosis:
    def __init__(self,checker,resolver=resolve,observer=observed_sockets):
        self.checker=checker
        self.resolver=resolver
        self.observer=observer

    def inspect(self,root,devices,mqtt_host,local_fresh,enabled,desired=False,policy=None,policy_error=False):
        host,port,vendor,records=endpoint(root)
        ips=[];dns=[];connections=[];reason=""
        policy=target_policy(policy if policy is not None else {"manual":[],"excluded":[]})
        if vendor:
            try:
                dns=checked_ips(self.resolver(host,port))
                ips=effective_targets(dns,policy)
                if not ips:reason="Alle automatisch erkannten Ziele deaktiviert; keine Sperrziele."
            except ProbeError as e:reason=str(e)
        else:
            reason="Hersteller-Domain nicht eindeutig freigegeben. Nur Adresse anzeigen."
        if policy_error:reason="Gespeicherte IP-Verwaltung ungültig. IP-Verwaltung korrigieren und speichern."
        if ips:
            try:connections=self.observer(ips,port)
            except ProbeError as e:reason=str(e)
        local_ids={(d["sn"],d["prodkey"],d["deviceId"]) for d in devices}
        cloud_ids={(d["sn"],d["prodkey"],d["deviceId"]) for d in records if not d["direct"]}
        same=bool(cloud_ids) and len(local_ids)==len(devices) and local_ids==cloud_ids and not any(d["direct"] for d in records)
        if not reason:
            if port not in PORTS:reason="Kein freigegebener MQTT-Port (1883/8883)."
            elif not local_broker_safe(mqtt_host):reason="Lokaler Mosquitto nicht eindeutig als lokales Ziel erkannt."
            elif not same:reason="ZHA-Geräteliste enthält weitere oder nicht eindeutig zugeordnete Speicher."
            elif not local_fresh:reason="Nicht alle lokalen Hyper liefern aktuelle Reports."
            elif desired:reason="Zendure-Cloud-MQTT-Sperre bereits angefordert. Aktueller Status unten."
            # An existing TCP connection is observation, not an activation prerequisite.
            # A confirmed manufacturer DNS target can also be blocked preventively.
        checked=False
        if not reason:
            try:self.checker(ips,port);checked=True
            except ProbeError as e:reason=str(e)
        observed=sum(r["established"] for r in connections)
        preventive=checked and observed==0
        ready_message=("Bereit für vorbeugende Zendure-Cloud-MQTT-Sperre; keine aktive TCP-Verbindung beobachtet."
                       if preventive else "Bereit für Zendure-Cloud-MQTT-Sperre.")
        revision=hashlib.sha256(json.dumps([host,port,dns,ips,policy,policy_error,sorted(local_ids)],sort_keys=True).encode()).hexdigest()
        return dict(host=host,port=port,manufacturerDomain=vendor,addresses=ips,dnsAddresses=dns,policyRevision=policy_revision(policy),connections=connections,
                    observed=observed,preventive=preventive,localFresh=local_fresh,
                    allHyper=same,precheck=checked,enabled=enabled,ready=checked and enabled and not desired,
                    reason=reason or (ready_message if enabled else "Trockenprüfung bestanden. Sperroption in App-Konfiguration noch AUS."),
                    revision=revision)
