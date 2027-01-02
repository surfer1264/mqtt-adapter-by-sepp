"""0.6.8 quick pending standby, simulated MQTT only."""
import json
import threading
import time
import unittest
from unittest.mock import patch
from test_grid import Grid, D, D2, P, STOP, CTRL
import bridge as m


class FastStandby(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self)
        self.b.trace_start({"confirm":True})
        self.report()
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def writes(self):
        return [(a[0],json.loads(a[1])) for a,_ in self.b.client.sent
                if not a[0].endswith("/properties/read")]
    def reads(self):
        return [(a[0],json.loads(a[1])) for a,_ in self.b.client.sent
                if a[0].endswith("/properties/read")]

    def expect_pending(self,props=STOP):
        start=time.monotonic()
        with self.assertRaises(m.RequestError) as e:
            self.write(props)
        self.assertEqual(e.exception.status,504)
        return time.monotonic()-start

    def phase(self):
        return self.b.status()["devices"][0]["standby"]["phase"]

    def zero(self):
        self.report({"autoModel":0,"inputLimit":0,"outputLimit":0,"gridInputPower":0,"outputHomePower":0})

    def test_preflight_returns_immediately_without_writing(self):
        self.arm()
        self.now+=31
        self.report({"electricLevel":33})
        self.b.client.on_command=lambda *a:None
        with patch.object(m,"WRITE_TIMEOUT",.6):
            elapsed=self.expect_pending()
            self.assertLess(elapsed,.25)
            self.expect_pending()
        self.assertEqual(self.phase(),"prepare_limits")
        self.assertEqual(len(self.reads()),1)
        self.assertFalse(self.writes())
        self.assertEqual(self.b.trace.summary()["standbyQuickPending"],2)

    def test_three_sequential_preflight_requests_do_not_block(self):
        ds=[D,D2,dict(D,name="hyper03",deviceId="D3",sn="TESTSERIAL3")]
        self.b.save_config(ds,self.b.revision())
        for d in ds:self.report(dev=d["deviceId"],sn=d["sn"])
        self.b.arm(dict(names=[d["name"] for d in ds],ips=[CTRL],exclusive=True,persistent=False,revision=self.b.revision()))
        self.now+=31
        for d in ds:self.report({"electricLevel":33},dev=d["deviceId"],sn=d["sn"])
        self.b.client.on_command=lambda *a:None
        start=time.monotonic()
        with patch.object(m,"WRITE_TIMEOUT",.6):
            for d in ds:
                with self.assertRaises(m.RequestError) as e:
                    self.b.write(self.b.find(d["name"]),{"sn":d["sn"],"properties":STOP},CTRL)
                self.assertEqual(e.exception.status,504)
        self.assertLess(time.monotonic()-start,.5)
        self.assertEqual(len(self.reads()),3)
        self.assertFalse(self.writes())

    def test_positive_ack_releases_http_promptly_not_200(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.6),patch.object(m,"STOP_REPLY_GRACE",.4):
            self.assertLess(self.expect_pending(),.25)
        self.assertEqual(self.phase(),"await_mode")
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.b.confirmed,0)
        self.now+=10;self.zero()
        self.assertTrue(self.write(STOP)["applied"])
        self.assertEqual(len(self.writes()),1)

    def test_missing_ack_uses_short_phase_grace_then_parks(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"WRITE_TIMEOUT",.6),patch.object(m,"STOP_REPLY_GRACE",.05):
            elapsed=self.expect_pending()
            self.assertGreaterEqual(elapsed,.04)
            self.assertLess(elapsed,.3)
            self.assertLess(self.expect_pending(),.25)
        self.assertEqual(len(self.writes()),1)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.b.confirmed,0)
        self.now+=10;self.zero()
        self.assertTrue(self.write(STOP)["applied"])

    def test_negative_ack_during_short_wait_is_still_502(self):
        self.arm();timers=[]
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                timer=threading.Timer(.025,lambda:c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":0}))
                timers.append(timer);timer.start()
        self.b.client.on_command=hook
        try:
            with patch.object(m,"WRITE_TIMEOUT",.6),patch.object(m,"STOP_REPLY_GRACE",.15):
                with self.assertRaises(m.RequestError) as e:self.write(STOP)
            self.assertEqual(e.exception.status,502)
            self.assertEqual(self.phase(),"failed")
        finally:
            for timer in timers:timer.cancel();timer.join()

    def test_pre_zero_phase_quick_pending_until_actual_limits(self):
        self.arm()
        self.report({"autoModel":8,"inputLimit":1200,"outputLimit":1200,"gridInputPower":750,"outputHomePower":0})
        def hook(c,base,tail,body):
            if tail in ("properties/write","function/invoke"):
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        with patch.object(m,"WRITE_TIMEOUT",.6):
            self.assertLess(self.expect_pending(),.25)
            self.assertEqual(self.phase(),"await_pre_zero")
            self.expect_pending()
            self.assertEqual(len(self.writes()),1)
            self.assertTrue(self.writes()[0][0].endswith("properties/write"))
            self.now+=9
            self.report({"autoModel":8,"inputLimit":0,"outputLimit":0})
            self.assertLess(self.expect_pending(),.25)
        self.assertEqual(len(self.writes()),2)
        self.assertTrue(self.writes()[1][0].endswith("function/invoke"))
        self.now+=10;self.zero()
        self.assertTrue(self.write(STOP)["applied"])

    def test_no_background_continuation_after_quick_pending(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"STOP_REPLY_GRACE",.02):
            self.expect_pending()
        n=len(self.writes());self.now+=10;self.zero();self.b.trace_tick();self.b.status()
        self.assertEqual(len(self.writes()),n)
        self.assertEqual(self.phase(),"await_mode")


del Grid
