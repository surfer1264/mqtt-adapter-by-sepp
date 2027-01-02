"""Offline regression: no real broker, HA instance or device commands."""
import json, tempfile, time, unittest, threading, http.client, types, sys, socket
from pathlib import Path
from unittest.mock import patch, Mock
import bridge as m
import translator as t

D={"name":"hyper01","label":"Test Hyper","prodkey":"gDa3tb","deviceId":"D1","sn":"TESTSERIAL1"}
D2=dict(D,name="hyper02",deviceId="D2",sn="TESTSERIAL2")
P={"acMode":1,"inputLimit":750,"outputLimit":0}
DIS={"acMode":2,"inputLimit":0,"outputLimit":350}
STOP={"acMode":1,"inputLimit":0,"outputLimit":0}
CTRL="192.168.10.5"
class MQTT:
    def __init__(self,b):
        self.b=b;self.sent=[];self.filters=[];self.rc=0;self.ack=True
        self.response=True;self.on_command=None;self.state={}
    def emit(self,topic,body,retain=False):
        self.b.on_message(self,None,types.SimpleNamespace(topic=topic,payload=json.dumps(body).encode(),retain=retain))
    def publish(self,*a,**kw):
        self.sent.append((a,kw))
        topic=a[0];body=json.loads(a[1]);prefix,tail=topic.split("/",3)[:3],topic.split("/",3)[3]
        base="/".join(prefix)
        if self.rc==0:
            if self.on_command:
                self.on_command(self,base,tail,body)
            elif tail=="function/invoke":
                arg=body["arguments"][0];v=arg["autoModelValue"]
                self.state={"autoModel":arg["autoModel"],"inputLimit":0,"outputLimit":0,
                            "gridInputPower":v["chargingPower"],"outputHomePower":v["outPower"]}
                if self.response is not None:self.emit(topic+"/reply",{"messageId":body["messageId"],"success":self.response})
                self.emit(base+"/properties/report",{"properties":self.state})
            elif tail=="properties/write":
                self.state.update(body["properties"])
                if self.response is not None:self.emit(topic+"/reply",{"messageId":body["messageId"],"success":self.response})
                self.emit(base+"/properties/report",{"properties":self.state})
        return types.SimpleNamespace(rc=self.rc,wait_for_publish=lambda timeout:None,is_published=lambda:self.ack)
    def subscribe(self,filters):self.filters=filters;return 0,1
class Grid(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name);self.now=100
        self.b=m.Bridge(self.path,{},lambda:self.now)
        self.b.save_config([D,D2],self.b.revision())
        self.connect(self.b)
        self.report()
    def tearDown(self):self.temp.cleanup()
    def connect(self,b):
        b.set_broker("core-mosquitto",1883);b.client=MQTT(b);b.retire_client=False
        b.on_connect(b.client,None,None,0);b.on_subscribe(b.client,None,1,[0]*21)
    def report(self,props=None,dev="D1",sn="TESTSERIAL1",extra=None,topic=None,retain=False,b=None):
        b=b or self.b;msg=types.SimpleNamespace(topic=topic or "iot/gDa3tb/"+dev+"/properties/report",retain=retain,
            payload=json.dumps({"properties":props or {"acMode":1,"electricLevel":15,"gridInputPower":0,"outputHomePower":0,"autoModel":0,"inputLimit":0,"outputLimit":0},"sn":sn,**(extra or {})}).encode())
        b.on_message(b.client,None,msg)
    def arm(self,persistent=False,b=None,**kw):
        b=b or self.b;b.arm(dict(names=["hyper01"],ips=[CTRL],exclusive=True,persistent=persistent,revision=b.revision(),**kw))
    def write(self,props=P,peer=CTRL,sn="TESTSERIAL1",b=None):
        b=b or self.b
        return b.write(b.find("hyper01"),{"id":1,"sn":sn,"properties":props},peer)
    def rejects(self,code,**kw):
        b=kw.get("b") or self.b;n=len(b.client.sent)
        with self.assertRaises(m.RequestError) as e:self.write(**kw)
        self.assertEqual(e.exception.status,code);self.assertEqual(len(b.client.sent),n)
    def test_default_no_control(self):
        self.rejects(403)
        self.assertEqual(self.b.client.sent,[])
        self.assertEqual(self.b.opts["bridge_port"],8091)
    def test_translation_charging(self):
        self.arm();r=self.write();self.assertEqual(r["status"],"state_confirmed");self.assertTrue(r["applied"])
        args,kw=self.b.client.sent[0];self.assertEqual(args[0],"iot/gDa3tb/D1/function/invoke");self.assertEqual(kw,{"qos":1,"retain":False})
        self.assertEqual(json.loads(args[1])["arguments"][0]["autoModelValue"]["chargingPower"],750)
    def test_discharge_and_stop(self):
        self.arm()
        for props,program,power in [(DIS,2,350),(STOP,0,0)]:
            self.write(props);a=json.loads(self.b.client.sent[-1][0][1])["arguments"][0]
            self.assertEqual(a["autoModelProgram"],program);self.assertEqual(a["autoModelValue"]["outPower"],power)
    def test_stop_all_valid_smartmode_and_acmode_variants(self):
        for ac in (1,2):
            for smart in (None,0,1):
                with self.subTest(acMode=ac,smartMode=smart):
                    props=dict(STOP,acMode=ac)
                    if smart is not None:props["smartMode"]=smart
                    tail,cmd=t.hyper_command(props,"D1")
                    self.assertEqual(tail,"function/invoke")
                    self.assertEqual(cmd,{"function":"deviceAutomation","deviceKey":"D1",
                        "arguments":[{"autoModelProgram":0,"autoModelValue":{"chargingType":0,
                            "chargingPower":0,"freq":0,"outPower":0},"msgType":1,"autoModel":0}]})
    def test_grid_charge_discharge_to_standby(self):
        self.arm()
        # Explicit GRID standby request used both for regular standby and
        # manual charging termination. Previous reports are not rewritten.
        for active in (dict(P,smartMode=1),dict(DIS,smartMode=1)):
            self.write(active)
            before=len(self.b.client.sent)
            result=self.write(dict(STOP,smartMode=1))
            self.assertEqual(result["status"],"state_confirmed")
            self.assertTrue(result["applied"])
            self.assertEqual(len(self.b.client.sent),before+1)
            args,kw=self.b.client.sent[-1]
            self.assertEqual(args[0],"iot/gDa3tb/D1/function/invoke")
            self.assertEqual(kw,{"qos":1,"retain":False})
            a=json.loads(args[1])["arguments"][0]
            self.assertEqual((a["autoModelProgram"],a["autoModel"]),(0,0))
            self.assertEqual(a["autoModelValue"]["chargingPower"],0)
            self.assertEqual(a["autoModelValue"]["outPower"],0)
        self.assertEqual(self.b.report(self.b.find("hyper01"))["properties"]["acMode"],1)
    def test_grid_standby_http_end_to_end(self):
        self.arm()
        # Loopback represents the controller solely in this isolated test.
        self.b.allowed_ips.add("127.0.0.1")
        server=m.Server(("127.0.0.1",0),m.Facade,self.b)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            def post(properties):
                c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
                try:
                    c.request("POST","/hyper01/properties/write",
                              body=json.dumps({"id":1,"sn":D["sn"],"properties":properties}),
                              headers={"Content-Type":"application/json"})
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            for props in (dict(P,smartMode=1),dict(STOP,smartMode=1),
                          dict(DIS,smartMode=1),dict(STOP,smartMode=1)):
                status,body=post(props)
                self.assertEqual(status,200)
                self.assertEqual(body["status"],"state_confirmed")
                self.assertTrue(body["applied"])
            self.assertEqual(len(self.b.client.sent),4)
            self.assertEqual([json.loads(args[1])["arguments"][0]["autoModelProgram"]
                                for args,_ in self.b.client.sent],[1,0,2,0])
            self.assertEqual(post(dict(STOP,smartMode=2))[0],422)
            self.assertEqual(len(self.b.client.sent),4)
        finally:server.shutdown();server.server_close()
    def test_reply_only_confirms_acceptance_not_physical_power(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        r=self.write()
        self.assertEqual(r["status"],"device_confirmed");self.assertIsNone(r["applied"])
        self.assertEqual(self.b.status()["confirmed"],1)
    def test_puback_alone_and_old_matching_report_are_not_success(self):
        self.arm();self.report({"autoModel":8,"gridInputPower":750,"outputHomePower":0})
        self.b.client.on_command=lambda *args:None
        with patch.object(m,"WRITE_TIMEOUT",.035),self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,504);self.assertEqual(self.b.confirmed,0)
        self.assertEqual(self.b.confirmation_failed,1)
    def test_wrong_reply_ignored(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail!="function/invoke":return
            mid=body["messageId"];reply=base+"/"+tail+"/reply"
            c.emit(reply,{"messageId":mid-1,"success":1})
            c.emit(reply.replace("/D1/","/D2/"),{"messageId":mid,"success":1})
            c.emit(reply,{"messageId":mid,"success":1},retain=True)
            c.emit(reply,{"messageId":mid,"success":1,"sn":"WRONG"})
            c.emit(reply,{"messageId":mid})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.035),self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,504)
    def test_negative_ack_overrides_state(self):
        self.arm();self.b.client.response=False
        with self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,502);self.assertEqual(self.b.confirmed,0)
    def test_loss_of_puback_revokes_and_retires_even_with_device_reply(self):
        self.arm(True);self.b.client.ack=False
        with self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,503);self.assertFalse(self.b.connected)
        self.assertTrue(self.b.retire_client);self.assertIsNone(self.b.policy)
    def test_standby_cleanup_only_nonzero_confirmed_limits(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
                c.emit(base+"/properties/report",{"properties":{"autoModel":0,"inputLimit":1200,"outputLimit":0,"gridInputPower":1198,"outputHomePower":0}})
            elif tail=="properties/write":
                self.assertEqual(body["properties"],{"inputLimit":0})
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
                c.emit(base+"/properties/report",{"properties":{"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":2,"outputHomePower":0}})
        self.b.client.on_command=hook
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual([x[0][0].split("/",3)[-1] for x in self.b.client.sent],["function/invoke","properties/write"])
    def test_standby_no_cleanup_without_fresh_model(self):
        self.arm();self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
                c.emit(base+"/properties/report",{"properties":{"autoModel":8,"inputLimit":1200,"outputLimit":1200}})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.035),self.assertRaises(m.RequestError) as e:self.write(STOP)
        self.assertEqual(e.exception.status,504)
        self.assertFalse(any(x[0][0].endswith("properties/write") for x in self.b.client.sent))
    def test_standby_ack_without_zero_power_not_success(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
                c.emit(base+"/properties/report",{"properties":{"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":1198,"outputHomePower":0}})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.035),self.assertRaises(m.RequestError) as e:self.write(STOP)
        self.assertEqual(e.exception.status,504)
    def test_cleanup_negative_reply_is_failure(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/properties/report",{"properties":{"autoModel":0,"inputLimit":1200,"outputLimit":1200,"gridInputPower":1198,"outputHomePower":0}})
            elif tail=="properties/write":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":0})
        self.b.client.on_command=hook
        with self.assertRaises(m.RequestError) as e:self.write(STOP)
        self.assertEqual(e.exception.status,502)
    def test_settings_readback(self):
        self.arm();self.b.client.response=None
        self.assertTrue(self.write({"minSoc":150})["applied"])
    def test_direction_facade_derived_diagnostic_raw(self):
        d=self.b.find("hyper01")
        self.report({"acMode":1,"outputHomePower":186,"gridInputPower":0})
        self.assertEqual(self.b.http_report(d)["properties"]["acMode"],2)
        self.assertEqual(self.b.report(d)["properties"]["acMode"],1)
        self.assertEqual(self.b.status()["devices"][0]["effectiveAcMode"],2)
        self.report({"gridInputPower":200})
        with self.assertRaises(m.RequestError) as e:self.b.http_report(d)
        self.assertEqual(e.exception.status,503)
        self.report({"outputHomePower":0})
        self.assertEqual(self.b.http_report(d)["properties"]["acMode"],1)
        self.now+=61;self.report({"outputHomePower":0})
        with self.assertRaises(m.RequestError):self.b.http_report(d)
    def test_old_policy_not_restored(self):
        self.arm(True)
        path=self.path/"write_policy.json"
        old=json.loads(path.read_text());old.pop("confirmationVersion");path.write_text(json.dumps(old))
        self.assertIsNone(m.Bridge(self.path,{}).policy)
    def test_concurrent_same_route_and_disarm_cancels(self):
        self.arm();started=threading.Event();results=[]
        def hook(c,base,tail,body):
            if tail=="function/invoke":started.set()
        self.b.client.on_command=hook
        def run():
            try:self.write()
            except m.RequestError as e:results.append(e.status)
        th=threading.Thread(target=run);th.start()
        self.assertTrue(started.wait(1))
        self.rejects(409);self.b.disarm();th.join(1)
        self.assertEqual(results,[503]);self.assertFalse(th.is_alive())
    def test_callback_after_http_wait_starts(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                threading.Timer(.02,lambda:c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})).start()
        self.b.client.on_command=hook
        self.assertEqual(self.write()["status"],"device_confirmed")
    def test_late_old_client_callback_rejected(self):
        old=self.b.client;self.b.on_disconnect(old,None);self.connect(self.b)
        old.emit("iot/gDa3tb/D1/properties/report",{"properties":{"electricLevel":99}})
        self.assertFalse(self.b.status()["devices"][0]["online"])

    def test_smartmode_validation_unchanged(self):
        self.arm()
        for props in (dict(STOP,smartMode=-1),dict(STOP,smartMode=2),
                      dict(STOP,smartMode=True),dict(STOP,smartMode=None),
                      dict(P,smartMode=0),dict(DIS,smartMode=0),
                      {"acMode":1,"inputLimit":0,"smartMode":1},
                      {"acMode":2,"inputLimit":100,"outputLimit":0,"smartMode":1}):
            self.rejects(422,props=props)
    def test_invalid_or_incomplete_writes(self):
        self.arm()
        for p in ({"acMode":1,"inputLimit":800},{"acMode":1,"outputLimit":100,"inputLimit":0},dict(P,inputLimit=1201),{"foo":1},dict(P,inputLimit=True)):
            self.rejects(422,props=p)
        self.rejects(409,sn="WRONG");self.rejects(403,peer="192.168.10.6")
        self.assertEqual(self.b.status()["writeRejections"]["last"]["code"],"source_ip")
    def test_report_and_pack_age_unchanged(self):
        self.report({"acMode":1,"packNum":2,"outputHomePower":1199,"gridInputPower":0},
                    extra={"packData":[{"sn":"PACK1","maxTemp":2951,"minVol":312},{"sn":"PACK2","minVol":307}]})
        r=self.b.report(self.b.find("hyper01"));self.assertEqual(r["properties"]["acMode"],1)
        self.assertEqual(r["properties"]["outputHomePower"],1199);self.assertEqual(len(r["packData"]),2)
        self.now+=10;self.report({"outputHomePower":0})
        self.assertEqual(self.b.status()["devices"][0]["propertyAges"]["acMode"],10)
        self.now+=121;self.report({"electricLevel":16});r=self.b.report(self.b.find("hyper01"))
        self.assertNotIn("packData",r);self.assertNotIn("acMode",r["properties"])
    def test_getall_one_minute_only_known_devices(self):
        for n in range(60):
            self.now=100+n;self.b.poll_reports();self.b.status()
        self.assertEqual(len(self.b.client.sent),2)
        self.now=160;self.b.poll_reports();self.assertEqual(len(self.b.client.sent),4)
        for args,kw in self.b.client.sent:
            self.assertTrue(args[0].endswith("/properties/read"));self.assertEqual(json.loads(args[1])["properties"],["getAll"]);self.assertFalse(kw["retain"])
        self.assertEqual(self.b.sent,0)
    def test_discovery_only_hyper(self):
        self.report(dev="D3",sn="TESTSERIAL3")
        self.report(dev="X",sn="OTHER",topic="iot/solarFlowPro/X/properties/report")
        self.report(dev="D4",sn="RETAIN",retain=True)
        self.assertEqual([x["deviceId"] for x in self.b.status()["discovered"]],["D3"])
        self.assertEqual(len(self.b.client.sent),0)
    def test_persistent_start_only_after_fresh(self):
        self.arm(True);b=m.Bridge(self.path,{},lambda:self.now)
        self.assertTrue(b.policy);self.assertFalse(b.grants);self.connect(b);self.rejects(403,b=b)
        self.report(b=b);self.assertEqual(b.status()["devices"][0]["armed"],True)
        self.assertEqual(b.client.sent,[]);self.write(b=b);self.rejects(403,b=b,peer="192.168.10.99")
    def test_persistent_disconnect_stale_and_reconnect(self):
        self.arm(True);self.b.on_disconnect(None,None);self.rejects(403)
        self.connect(self.b);self.rejects(403);self.report();self.write()
        self.now+=121;self.rejects(403);self.report();self.write()
    def test_session_no_resume(self):
        self.arm();self.b.on_disconnect(None,None);self.connect(self.b);self.report();self.rejects(403)
        b=m.Bridge(self.path,{},lambda:self.now);self.assertIsNone(b.policy)
    def test_manual_disarm_persistent(self):
        self.arm(True);self.b.disarm();self.rejects(403)
        b=m.Bridge(self.path,{},lambda:self.now);self.assertIsNone(b.policy)
    def test_config_change_revokes_persistent(self):
        self.arm(True);self.b.save_config([dict(D,label="Changed"),D2],self.b.revision());self.rejects(403)
        self.assertIsNone(m.Bridge(self.path,{}).policy)
    def test_revision_and_confirmation(self):
        for ex,rev in ((False,self.b.revision()),(True,"stale")):
            with self.assertRaises((ValueError,m.RequestError)):self.b.arm(dict(exclusive=ex,revision=rev,names=["hyper01"],ips=[CTRL],persistent=True))
        self.assertFalse(self.b.grants)
    def test_identity_conflict_revokes_permanent(self):
        self.arm(True);self.report(sn="WRONG");self.rejects(403);self.assertIsNone(self.b.policy)
        self.assertIsNone(m.Bridge(self.path,{}).policy)
    def test_duplicate_serial_other_route(self):
        self.arm(True);self.report(dev="D7");self.rejects(403);self.assertIsNone(self.b.policy)
    def test_publish_failure_revokes_permanent(self):
        self.arm(True);self.b.client.rc=1
        with self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,502);self.assertIsNone(self.b.policy);self.rejects(403)
    def test_broker_change_revokes_policy(self):
        self.arm(True);self.b.on_disconnect(None,None);self.b.set_broker("192.168.10.2",1883)
        self.assertIsNone(self.b.policy)
    def test_backup_legacy_only_device_data(self):
        self.arm(True)
        self.b.restore(dict(format="zendure-mqtt-bridge-config",schema=1,credentials=False,
            devices=[dict(D,virtualIp="192.168.10.7",virtualMac="02:00:00:00:00:02")],main={"mqtt_password":"ignored"}))
        backup=self.b.backup();self.assertNotIn("virtualIp",backup["devices"][0]);self.assertNotIn("ignored",json.dumps(backup));self.assertIsNone(self.b.policy)
    def test_reject_invalid_devices(self):
        for ds in ([dict(D,prodkey="solarFlowPro")],[D,dict(D,name="other")],[dict(D,sn="")],[dict(D,transport="zensdk")]):
            with self.assertRaises(ValueError):m.clean_devices(ds)
    def test_actual_http_and_ui_not_public(self):
        servers=[m.Server(("127.0.0.1",0),H,self.b) for H in (m.Facade,m.UI)]
        for s in servers:threading.Thread(target=s.serve_forever,daemon=True).start()
        try:
            def request(s,method,path,body=None):
                c=http.client.HTTPConnection("127.0.0.1",s.server_port,timeout=2)
                c.request(method,path,body=json.dumps(body) if body is not None else None,headers={"Content-Type":"application/json","X-ZMB-UI":"1"})
                r=c.getresponse();data=json.loads(r.read());c.close();return r.status,data
            self.assertEqual(request(servers[0],"GET","/hyper01/properties/report")[0],200)
            self.assertEqual(request(servers[0],"POST","/hyper01/properties/write",dict(sn=D["sn"],properties=P))[0],403)
            self.assertEqual(request(servers[1],"GET","/api/status")[0],403)
            self.assertEqual(request(servers[1],"POST","/api/arm",{})[0],403)
            self.assertEqual(request(servers[0],"GET","/_virtual/x/hyper01/properties/report")[0],404)
        finally:
            for s in servers:s.shutdown();s.server_close()
    def test_auto_credentials(self):
        settings=dict(host="core-mosquitto",port=1883,username="fixture-user",password="fixture-pass",ssl=False,protocol="3.1.1")
        with patch.object(m.sup,"supervisor",return_value=settings) as sup:
            self.assertEqual(m.mqtt_settings(),("core-mosquitto",1883,"fixture-user","fixture-pass",False,"3.1.1"));sup.assert_called_once_with("services/mqtt")
            for bad in (dict(settings,host="8.8.8.8"),dict(settings,password=""),dict(settings,ssl="false")):
                sup.return_value=bad
                with self.assertRaises(ValueError):m.mqtt_settings()
        self.assertNotIn("fixture-pass",json.dumps(self.b.status()))
    def test_auto_connect_client(self):
        client=Mock()
        fake=types.ModuleType("paho.mqtt.client")
        fake.CallbackAPIVersion=types.SimpleNamespace(VERSION2=2)
        fake.MQTTv31=3;fake.MQTTv311=4;fake.Client=Mock(return_value=client)
        paho=types.ModuleType("paho");mqtt=types.ModuleType("paho.mqtt");paho.mqtt=mqtt;mqtt.client=fake
        modules={"paho":paho,"paho.mqtt":mqtt,"paho.mqtt.client":fake}
        with patch.dict(sys.modules,modules),patch.object(m,"mqtt_settings",return_value=("core-mosquitto",8883,"test-user","test-pass",True,"3.1.1")):
            m.start_mqtt(self.b)
            client.username_pw_set.assert_called_once_with("test-user","test-pass")
            client.tls_set.assert_called_once_with()
            client.connect_async.assert_called_once_with("core-mosquitto",8883,keepalive=30)
            client.loop_start.assert_called_once_with()
            self.assertNotIn("test-pass",json.dumps(self.b.status()))
    def test_missing_service_no_client(self):
        fake=types.ModuleType("paho.mqtt.client")
        paho=types.ModuleType("paho");mqtt=types.ModuleType("paho.mqtt");paho.mqtt=mqtt;mqtt.client=fake
        self.b.client=None
        with patch.dict(sys.modules,{"paho":paho,"paho.mqtt":mqtt,"paho.mqtt.client":fake}),patch.object(m.sup,"supervisor",side_effect=ValueError("not available")):
            m.start_mqtt(self.b)
            self.assertIsNone(self.b.client)
            self.assertIn("30 Sekunden",self.b.message)
    def test_dns_fallback_uses_only_internal_mosquitto(self):
        with patch.object(m.socket,"getaddrinfo",side_effect=OSError()),patch.object(m.sup,"supervisor",return_value={"state":"started","ip_address":"172.30.33.4"}):
            self.assertEqual(m.mqtt_endpoint("core-mosquitto",1883,False),"172.30.33.4")
            self.assertEqual(m.mqtt_endpoint("core-mosquitto",8883,True),"core-mosquitto")
        with patch.object(m.socket,"getaddrinfo",side_effect=OSError()),patch.object(m.sup,"supervisor",return_value={"state":"started","ip_address":"192.168.10.8"}):
            self.assertEqual(m.mqtt_endpoint("core-mosquitto",1883,False),"core-mosquitto")
    def test_network_autodetect(self):
        with patch.object(m.sup,"supervisor",return_value={"interfaces":[{"primary":True,"connected":True,"ipv4":{"address":["192.168.10.8/24"]}}]}):
            self.b.resolve_host();self.assertEqual(self.b.host,"192.168.10.8")
    def test_stale_backup_revision_rejected(self):
        with self.assertRaises(m.RequestError):self.b.save_config([D],"wrong")

if __name__=="__main__":unittest.main()
