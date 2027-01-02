"""Offline-only checks for the three independently optional access functions."""
import json, tempfile, unittest, copy, threading, http.client
from pathlib import Path
from unittest.mock import patch, Mock
import bridge as m
import cloud_mqtt_guard as cg
import cloud_mqtt_probe as cp
import wan_control as wc
import grid_access as ga
from test_grid import D, D2, MQTT, CTRL

IPS=["93.184.216.34","2606:4700:4700::1111"] # Synthetic, never contacted.

class Kernel:
    def __init__(self,now):
        self.now=now; self.targets={};self.port=None;self.calls=[];self.exists=False
    def status(self):
        self.targets={k:v for k,v in self.targets.items() if v>self.now()}
        return dict(exists=self.exists,owned=self.exists,port=self.port,targets=sorted(self.targets),packets=0)
    def precheck(self,ips,port):
        cg.batch({ip:cg.LEASE for ip in ips},port,self.status()["targets"] if self.exists else None)
    def apply(self,targets,port,replace=False):
        status=self.status();cg.batch(targets,port,status["targets"] if self.exists else None,replace=replace)
        self.calls.append(("apply",dict(targets),port,replace))
        if replace:self.targets={}
        self.targets.update({ip:self.now()+s for ip,s in targets.items()});self.port=port;self.exists=True
        return self.status()
    def stop(self):self.calls.append(("stop",));self.exists=False;self.targets={}

class FakeHA:
    def __init__(self):
        self.rows=[]
        self.calls=[]
        for i in [1,2]:
            self.rows.append(dict(tracker=f"device_tracker.hyper{i}",device=f"dev{i}",ip=f"192.168.10.{160+i}",
                mac=f"94:00:00:00:00:{i:02d}",host=f"hyper0{i}",label=f"hyper0{i}",present="home",
                switches=[dict(entity=f"switch.hyper{i}_internet_access",state="on")]))
    def __call__(self,path,body):
        self.calls.append((path,copy.deepcopy(body)))
        if path=="template":return copy.deepcopy(self.rows)
        if path not in ("services/switch/turn_on","services/switch/turn_off"):raise AssertionError(path)
        for row in self.rows:
            for sw in row["switches"]:
                if sw["entity"] in body["entity_id"]:sw["state"]=path.rsplit("_",1)[1]
        return []

class AccessTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)
        self.now=100
        self.b=m.Bridge(self.path,{"bridge_host":"192.168.10.8","cloud_mqtt_test_enabled":True,"wan_control_enabled":True,"manager_control_enabled":True},lambda:self.now)
        self.b.save_config([D,D2],self.b.revision())
        self.b.set_broker("core-mosquitto",1883);self.b.client=MQTT(self.b)
        self.b.on_connect(self.b.client,None,None,0);self.b.on_subscribe(self.b.client,None,1,[0]*21)
        for d in self.b.devices:
            self.b.client.emit("iot/"+d["prodkey"]+"/"+d["deviceId"]+"/properties/report",{"sn":d["sn"],"properties":{"electricLevel":50,"acMode":1}})
        self.a=self.b.access; self.root=self.path/"storage";self.root.mkdir();self.a.root=self.root
        self.save_zha()
        self.k=Kernel(lambda:self.now)
        self.a.guard=cg.Guard(self.path,self.k,lambda *_:IPS,lambda:self.now)
        self.a.diagnosis=cp.CloudDiagnosis(self.k.precheck,lambda *_:IPS,lambda *_:[])
        self.ha=FakeHA();self.a.wan=wc.WanControl(self.path,self.ha)
        self.mode="smart";self.manager_calls=[]
        def manager(action):
            self.manager_calls.append(action)
            if action=="off":self.mode="off";return []
            if action=="state":return {"entity_id":ga.MANAGER,"state":self.mode}
            raise AssertionError(action)
        self.a.manager=ga.Manager(manager)
    def tearDown(self):self.tmp.cleanup()
    def save_zha(self,extra=False,url="mqtt.zendure.tech:1883"):
        rows=[{"productModel":"Hyper 2000","deviceName":d["label"],"snNumber":d["sn"],"productKey":d["prodkey"],"deviceKey":d["deviceId"]} for d in self.b.devices]
        if extra:rows.append({"productModel":"SF800"})
        (self.root/"zendure_ha.storage").write_text(json.dumps({"key":"zendure_ha.storage","version":1,"data":{"devices":{"mqtt":{"url":url,"password":"SECRET_NOT_EXPOSED"},"deviceList":rows}}}))
    def preview(self):return self.a.cloud("inspect",{})
    def enable(self):
        p=self.preview();self.assertTrue(p["ready"])
        return self.a.cloud("guard-on",{"confirm":True,"revision":p["revision"]})
    def test_default_and_options(self):
        b=m.Bridge(self.path/"new",{})
        self.assertFalse(any(b.access.snapshot()[k] for k in ("cloudEnabled","wanEnabled","managerEnabled")))
        for f,args in [(b.access.cloud,("inspect",{})),(b.access.wan_action,("status",{})),(b.access.manager_action,("status",{}))]:
            with self.assertRaises(ga.AccessError):f(*args)
        for k in ("wan_control_enabled","cloud_mqtt_test_enabled","manager_control_enabled"):
            with self.assertRaises(ValueError):m.options({k:"false"})
    def test_cloud_explicit_activation_and_lease(self):
        p=self.preview();self.assertTrue(p["ready"]);self.assertNotIn("SECRET_NOT_EXPOSED",json.dumps(p))
        with self.assertRaises(ValueError):self.a.cloud("guard-on",{"confirm":False,"revision":p["revision"]})
        self.assertFalse(self.k.calls)
        v=self.enable();self.assertEqual(v["state"],"active");self.assertEqual(set(v["addresses"]),set(IPS))
        self.now+=30;self.a.guard.tick(self.a.guard_inputs);self.assertEqual(len(self.k.calls),2)
        self.assertEqual(self.b.client.sent,[])
        self.a.cloud("guard-off",{"confirm":True});self.assertFalse(self.k.exists)
    def test_cloud_rejects_mismatch_and_stale(self):
        self.save_zha(extra=True);self.assertFalse(self.preview()["ready"])
        self.save_zha();self.now+=91;self.assertFalse(self.preview()["ready"])
        self.assertFalse(self.k.calls)
    def test_cloud_manual_ip_list_atomic_and_validated(self):
        self.enable();rev=self.a.guard.snapshot()["targetPolicy"]["revision"]
        with self.assertRaises(ValueError):self.a.cloud("targets",{"confirm":True,"revision":rev,"policy":{"manual":["192.168.1.1"],"excluded":[]}})
        v=self.a.cloud("targets",{"confirm":True,"revision":rev,"policy":{"manual":["1.1.1.1"],"excluded":[IPS[1]]}})
        self.assertEqual(set(v["addresses"]),{IPS[0],"1.1.1.1"});self.assertTrue(self.k.calls[-1][-1])
        self.assertEqual(self.b.client.sent,[])
    def test_distinct_firewall(self):
        script=cg.batch({IPS[0]:cg.LEASE},1883)
        self.assertIn("zgrid_cloud_mqtt_guard",script)
        self.assertNotIn("zmb_cloud_mqtt_guard",script)
        self.assertNotIn("flush ruleset",script)
    def test_cloud_cannot_use_nonvendor_or_local_ip(self):
        self.save_zha(url="example.com:1883");self.assertFalse(self.preview()["ready"])
        with self.assertRaises(ValueError):cg.batch({"192.168.10.8":30},1883)
    def test_wan_requires_confirmation_and_targets_only_selected(self):
        p=self.a.wan_action("status",{});self.assertFalse(p["allReady"])
        with self.assertRaises(ValueError):self.a.wan_action("set",{"confirm":True,"allow":False,"names":["hyper01"],"revision":p["revision"]})
        p=self.a.wan_action("confirm",{"confirm":True,"revision":p["revision"]});self.assertTrue(p["allReady"])
        r=self.a.wan_action("set",{"confirm":True,"allow":False,"names":["hyper01"],"revision":p["revision"]})
        self.assertTrue(r["verified"]);self.assertEqual([x["state"] for x in r["rows"]],["off","on"])
        self.assertEqual(self.b.client.sent,[])
    def test_wan_excludes_ha_ip(self):
        self.ha.rows[0]["ip"]=self.b.host
        r=self.a.wan_action("status",{});self.assertFalse(r["rows"][0]["mac"])
        with self.assertRaises(ValueError):self.a.wan_action("confirm",{"confirm":True,"revision":r["revision"]})
    def test_manager_no_repeat_and_no_auto_smart(self):
        r=self.a.manager_action("status",{});self.assertEqual(r["mode"],"smart")
        with self.assertRaises(ValueError):self.a.manager_action("off",{"confirm":True,"mode":"manual"})
        r=self.a.manager_action("off",{"confirm":True,"mode":"smart"});self.assertTrue(r["verified"])
        self.a.manager_action("off",{"confirm":True,"mode":"off"})
        self.assertEqual(self.manager_calls.count("off"),1)
        self.assertNotIn("smart",self.manager_calls);self.assertEqual(self.b.client.sent,[])
    def test_manager_requires_grid_disarmed(self):
        self.b.arm(dict(names=["hyper01"],ips=[CTRL],exclusive=True,persistent=False,revision=self.b.revision()))
        with self.assertRaises(ValueError):self.a.manager_action("off",{"confirm":True,"mode":"smart"})
        self.assertFalse(self.manager_calls)
        self.b.disarm();self.assertTrue(self.a.manager_action("off",{"confirm":True,"mode":"smart"})["verified"])
    def test_manager_requires_confirm_and_valid_state(self):
        with self.assertRaises(ValueError):self.a.manager_action("off",{"confirm":False,"mode":"smart"})
        self.mode="unavailable"
        with self.assertRaises(ValueError):self.a.manager_action("status",{})
        self.assertNotIn("off",self.manager_calls)
    def test_ingress_only_and_cross_site_rejected(self):
        srv=m.Server(("127.0.0.1",0),m.UI,self.b)
        facade=m.Server(("127.0.0.1",0),m.Facade,self.b)
        for v in (srv,facade):threading.Thread(target=v.serve_forever,daemon=True).start()
        def req(server,path,body,headers):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
            c.request("POST",path,body=json.dumps(body),headers={"Content-Type":"application/json",**headers})
            r=c.getresponse();data=json.loads(r.read());c.close()
            return r.status,data
        try:
            self.assertEqual(req(srv,"/api/manager-status",{},{"X-ZMB-UI":"1"})[0],403)
            with patch.object(m,"INGRESS_IP","127.0.0.1"):
                self.assertEqual(req(srv,"/api/manager-off",{"confirm":True,"mode":"smart"},{"X-ZMB-UI":"1","Sec-Fetch-Site":"cross-site"})[0],403)
                self.assertEqual(req(srv,"/api/manager-off",{"confirm":True,"mode":"smart"},{})[0],403)
                self.assertEqual(req(srv,"/api/manager-status",{},{"X-ZMB-UI":"1"})[1]["mode"],"smart")
                self.assertTrue(req(srv,"/api/cloud-inspect",{},{"X-ZMB-UI":"1"})[1]["ready"])
                self.assertEqual(req(srv,"/api/wan-status",{},{"X-ZMB-UI":"1"})[0],200)
                self.assertNotEqual(req(facade,"/api/manager-off",{"confirm":True,"mode":"smart"},{"X-ZMB-UI":"1"})[0],200)
                self.assertNotIn("off",self.manager_calls)
        finally:
            for v in (srv,facade):v.shutdown();v.server_close()
if __name__=="__main__":unittest.main()
