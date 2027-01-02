"""Regression of deferred getAll: simulated MQTT only, no real device writes."""
import json
import threading
import time
import unittest
from unittest.mock import patch
from test_grid import Grid, P, STOP
import bridge as m


class ReadGrace(unittest.TestCase):
    def setUp(self,setup=Grid.setUp):
        setup(self)
        self.b.trace_start({"confirm":True})
        self.report()
    tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def reads(self):
        return [(a[0],json.loads(a[1]),kw) for a,kw in self.b.client.sent
                if a[0].endswith("/properties/read")]

    def counters(self):
        return self.b.trace.summary()

    def test_synchronous_positive_ack_without_extra_read(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        result=self.write()
        self.assertEqual(result["status"],"device_confirmed")
        self.assertIsNone(result["applied"])
        self.assertEqual(self.reads(),[])
        self.assertEqual(self.counters()["activeReadSkipped"],1)

    def test_delayed_reply_before_grace_without_extra_read(self):
        self.arm()
        timers=[]
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                timer=threading.Timer(.025,lambda:c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1}))
                timers.append(timer);timer.start()
        self.b.client.on_command=hook
        try:
            with patch.object(m,"ACTIVE_READ_GRACE",.12),patch.object(m,"WRITE_TIMEOUT",.6):
                result=self.write()
            self.assertTrue(result["success"]);self.assertEqual(self.reads(),[])
            self.assertEqual(self.counters()["activeReadSkipped"],1)
        finally:
            for timer in timers:timer.cancel();timer.join()

    def test_fresh_measured_state_without_reply_skips_read(self):
        self.arm();self.b.client.response=None
        result=self.write()
        self.assertEqual(result["status"],"state_confirmed")
        self.assertTrue(result["applied"])
        self.assertFalse(self.reads())

    def test_missing_ack_fallback_after_grace(self):
        self.arm()
        stamps={}
        def hook(c,base,tail,body):
            stamps[tail]=time.monotonic()
            if tail=="properties/read":
                # Live telemetry, not cached targets, confirms the physical result.
                c.emit(base+"/properties/report",{"properties":
                    {"autoModel":8,"gridInputPower":750,"outputHomePower":0}})
        self.b.client.on_command=hook
        with patch.object(m,"ACTIVE_READ_GRACE",.05),patch.object(m,"WRITE_TIMEOUT",.5):
            result=self.write()
        self.assertTrue(result["applied"])
        self.assertGreaterEqual(stamps["properties/read"]-stamps["function/invoke"],.045)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.reads()[0][1]["properties"],["getAll"])
        self.assertEqual(self.reads()[0][2],{"qos":0,"retain":False})
        self.assertEqual(self.counters()["activeReadFallback"],1)
        self.assertEqual(self.counters()["activeReadSkipped"],0)

    def test_no_reply_or_state_one_read_then_504_on_same_retry(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"ACTIVE_READ_GRACE",.015),patch.object(m,"WRITE_TIMEOUT",.07):
            for _ in range(2):
                with self.assertRaises(m.RequestError) as e:self.write()
                self.assertEqual(e.exception.status,504)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(len(self.b.client.sent),2)
        self.assertEqual(self.counters()["activeReadFallback"],1)
        self.assertEqual(self.b.confirmed,0)

    def test_negative_ack_is_not_success_and_no_fallback(self):
        self.arm();self.b.client.response=False
        with self.assertRaises(m.RequestError) as e:self.write()
        self.assertEqual(e.exception.status,502);self.assertFalse(self.reads())
        self.assertEqual(self.counters()["activeReadSkipped"],0)

    def test_standby_lack_of_readback_still_requests_immediately(self):
        self.arm()
        def hook(c,base,tail,body):
            if tail=="function/invoke":
                c.emit(base+"/"+tail+"/reply",{"messageId":body["messageId"],"success":1})
        self.b.client.on_command=hook
        # HTTP budget shorter than active grace; standby must not wait for it.
        with patch.object(m,"ACTIVE_READ_GRACE",1),patch.object(m,"WRITE_TIMEOUT",.06):
            with self.assertRaises(m.RequestError) as e:self.write(STOP)
        self.assertEqual(e.exception.status,504)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.counters()["activeReadFallback"],0)

    def test_settings_lack_of_ack_still_requests_immediately(self):
        self.arm();self.b.client.on_command=lambda *a:None
        with patch.object(m,"ACTIVE_READ_GRACE",1),patch.object(m,"WRITE_TIMEOUT",.06):
            with self.assertRaises(m.RequestError) as e:self.write({"minSoc":150})
        self.assertEqual(e.exception.status,504)
        self.assertEqual(len(self.reads()),1)
        self.assertEqual(self.counters()["activeReadFallback"],0)

    def test_periodic_polling_unchanged(self):
        self.arm();self.write()
        self.assertFalse(self.reads())
        self.b.poll_reports();n=len(self.reads());self.assertEqual(n,2)
        self.now+=59;self.b.poll_reports();self.assertEqual(len(self.reads()),n)
        self.now+=1;self.b.poll_reports();self.assertEqual(len(self.reads()),n*2)

    def test_disarm_during_grace_prevents_extra_getall(self):
        self.arm();started=threading.Event();results=[]
        def hook(c,base,tail,body):
            if tail=="function/invoke":started.set()
        self.b.client.on_command=hook
        def run():
            try:self.write()
            except m.RequestError as e:results.append(e.status)
        thread=threading.Thread(target=run)
        thread.start()
        try:
            self.assertTrue(started.wait(1));self.b.disarm();thread.join(1)
            self.assertFalse(thread.is_alive());self.assertEqual(results,[503])
            self.assertFalse(self.reads())
        finally:
            if thread.is_alive():self.b.disarm();thread.join(1)


del Grid
