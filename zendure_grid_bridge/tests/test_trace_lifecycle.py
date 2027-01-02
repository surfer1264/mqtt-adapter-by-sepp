"""Start/stop only affects the diagnostic recording, not operational MQTT."""
import unittest
from unittest.mock import patch
import bridge as m
from test_grid import Grid, D, P, STOP, DIS

class Lifecycle(unittest.TestCase):
    setUp=Grid.setUp
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def start(self,replace=False):
        return self.b.trace_start({"confirm":True,"replace":replace})

    def test_idle_control_without_recording(self):
        self.assertFalse(self.b.trace.summary()["active"])
        self.assertFalse(self.b.trace.summary()["hasCapture"])
        self.arm()
        self.assertTrue(self.write(P)["success"])
        self.assertTrue(self.write(DIS)["success"])
        self.assertTrue(self.write(STOP)["success"])
        self.now+=91;self.report();self.b.trace_tick()
        self.assertEqual(self.b.trace_export()["events"],[])
        self.assertEqual(self.b.trace.summary()["requests"],0)
        self.assertTrue(self.b.connected)

    def test_start_stop_freeze_and_export(self):
        n=len(self.b.client.sent);self.start();self.assertEqual(len(self.b.client.sent),n)
        self.arm();self.write()
        self.now+=1;self.report({"electricLevel":33})
        self.assertGreater(self.b.trace.summary()["events"],2)
        n=len(self.b.client.sent);s=self.b.trace_stop()
        self.assertEqual(len(self.b.client.sent),n)
        self.assertFalse(s["active"]);self.assertTrue(s["hasCapture"]);self.assertTrue(s["stopped"])
        self.assertEqual(s["pendingEffects"],0)
        old=self.b.trace_export()
        self.write(DIS);self.report();self.now+=90;self.b.trace_tick()
        self.b.on_disconnect(self.b.client,None);self.connect(self.b);self.report()
        self.b.trace_stop()
        self.assertEqual(self.b.trace_export(),old)
        self.assertTrue(self.b.connected)

    def test_replacement_explicit_and_new_capture(self):
        with self.assertRaises(m.RequestError):self.b.trace_start({})
        self.start();self.arm();self.write()
        old_id=self.b.trace.requests
        with self.assertRaises(m.RequestError):self.start(True)
        self.b.trace_stop();old=self.b.trace_export()
        with self.assertRaises(m.RequestError):self.start()
        self.assertEqual(old,self.b.trace_export())
        self.start(True);self.assertEqual(self.b.trace.summary()["requests"],0)
        self.assertEqual(self.b.trace.summary()["events"],2)
        self.write(DIS);self.assertGreater(self.b.trace.requests,old_id)
        self.assertTrue(self.b.trace.summary()["active"])

    def test_new_app_instance_is_idle(self):
        self.start();self.report();self.b.trace_stop()
        new=m.Bridge(self.path,{},lambda:self.now)
        self.assertFalse(new.trace.summary()["active"])
        self.assertEqual(new.trace.summary()["events"],0)

    def test_foreign_command_detection_when_recording_disabled(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"WRITE_TIMEOUT",.025),self.assertRaises(m.RequestError):self.write(STOP)
        self.assertTrue(self.b.stop_jobs)
        self.b.client.emit("iot/gDa3tb/D1/properties/write",{"messageId":9,"properties":{"inputLimit":500}})
        self.assertFalse(self.b.stop_jobs)
        self.assertEqual(self.b.trace.summary()["events"],0)

    def test_start_stop_ingress_authentication(self):
        import threading,http.client,json
        server=m.Server(("127.0.0.1",0),m.UI,self.b)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def post(path,body,headers):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=2)
            try:
                c.request("POST","/api/"+path,json.dumps(body),{"Content-Type":"application/json",**headers})
                r=c.getresponse();return r.status,json.loads(r.read())
            finally:c.close()
        try:
            self.assertEqual(post("trace-start",{"confirm":True},{"X-ZMB-UI":"1"})[0],403)
            with patch.object(m,"INGRESS_IP","127.0.0.1"):
                self.assertEqual(post("trace-start",{"confirm":True},{})[0],403)
                self.assertEqual(post("trace-start",{"confirm":True},{"X-ZMB-UI":"1","Sec-Fetch-Site":"cross-site"})[0],403)
                self.assertTrue(post("trace-start",{"confirm":True},{"X-ZMB-UI":"1"})[1]["active"])
                self.assertFalse(post("trace-stop",{},{"X-ZMB-UI":"1"})[1]["active"])
        finally:server.shutdown();server.server_close()
del Grid
