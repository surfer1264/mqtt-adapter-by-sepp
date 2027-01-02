"""Narrow helpers for independent access controls."""
import ipaddress, json, os
def private_ip(value):
    if not isinstance(value,str):raise ValueError("Private LAN-IPv4 als Text erforderlich")
    ip=ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("Private LAN-IPv4 erforderlich")
    return str(ip)

def write_json(path,value):
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        os.chmod(tmp,0o600)
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

