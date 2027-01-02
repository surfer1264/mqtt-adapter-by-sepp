"""Offline HTTP report diagnostics: real loopback HTTP, simulated MQTT only."""
import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

import bridge as m
from trace_monitor import Trace, READ_CLIENT_CAPACITY
from test_grid import Grid, D, CTRL, DIS


class ReadTiming(unittest.TestCase):
    base_setUp=Grid.setUp
    base_tearDown=Grid.tearDown
    connect=Grid.connect
    report=Grid.report
    arm=Grid.arm
    write=Grid.write

    def setUp(self):
        self.base_setUp()
        self.server=m.Server(("127.0.0.1",0),m.Facade,self.b)
        self.server_thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        self.server_thread.start()
        self.addCleanup(self.base_tearDown)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self,path="/hyper01/properties/report"):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=2)
        try:
            c.request("GET",path);r=c.getresponse();return r.status,json.loads(r.read())
        finally:c.close()

    def start(self,replace=False):
        self.b.trace_start({"confirm":True,"replace":replace})

    def reads(self,n=1):
        end=time.monotonic()+1
        while time.monotonic()<end:
            events=[e for e in self.b.trace_export()["events"] if e["event"]=="http_read"]
            if len(events)>=n:return events
            time.sleep(.005)
        self.fail(f"Expected {n} captured report responses, got {len(events)}")

    def test_inactive_no_read_capture_no_publish(self):
        n=len(self.b.client.sent);self.assertEqual(self.get()[0],200)
        self.assertEqual(self.b.trace_export()["events"],[])
        self.assertEqual(self.b.trace.summary()["httpReads"],0)
        self.assertEqual(len(self.b.client.sent),n)

    def test_values_age_actual_http_mode_and_privacy(self):
        self.report({"acMode":1,"autoModel":8,"outputHomePower":400,"gridInputPower":0,
                     "electricLevel":52,"minSoc":15,"socSet":100,"privateField":123456789})
        self.now+=5
        self.start();self.b.allowed_ips.add("127.0.0.1")
        n=len(self.b.client.sent);status,body=self.get();self.assertEqual(status,200)
        self.assertEqual(body["properties"]["acMode"],2)
        e=self.reads()[0];self.assertEqual(e["servedValues"]["acMode"],2)
        self.assertEqual(e["rawAcMode"],1)
        self.assertEqual(e["servedValues"]["outputHomePower"],400)
        self.assertEqual(e["servedValues"]["minSoc"],15)
        self.assertEqual(e["sourceAgeS"]["outputHomePower"],5)
        self.assertEqual(e["reportAgeS"],5)
        self.assertEqual(e["client"],"C001");self.assertTrue(e["authorizedWriteSource"])
        self.assertEqual(e["device"],"H001");self.assertTrue(e["responseWritten"])
        for k in ("lockWaitMs","prepareMs","responseMs","serverElapsedMs"):
            self.assertGreaterEqual(e[k],0)
        self.assertGreaterEqual(e["serverElapsedMs"]+.001,e["responseMs"])
        export=json.dumps(self.b.trace_export())
        for forbidden in ("privateField","123456789","TESTSERIAL1","127.0.0.1","gDa3tb","hyper01","_locked"):
            self.assertNotIn(forbidden,export)
        self.assertEqual(len(self.b.client.sent),n)
        summary=self.b.trace.summary();self.assertEqual(summary["httpReads"],1)
        self.assertEqual(summary["httpReadMaxPowerAgeS"],5)
        self.assertEqual(summary["httpReadMeanMs"],e["serverElapsedMs"])

    def test_bad_reports_count_without_leaking_error_details(self):
        self.start();n=len(self.b.client.sent)
        self.assertEqual(self.get('/private-route/properties/report')[0],404)
        self.now+=121
        self.assertEqual(self.get()[0],503)
        es=self.reads(2);self.assertEqual([x['httpStatus'] for x in es],[404,503])
        self.assertEqual(es[0]["device"],"unassigned")
        self.assertNotIn("servedValues",es[1])
        self.assertNotIn('private-route',json.dumps(self.b.trace_export()))
        self.assertEqual(self.b.trace.summary()["httpReadErrors"],2)
        self.assertEqual(len(self.b.client.sent),n)

    def test_list_unknown_path_and_ui_do_not_count(self):
        self.start();self.assertEqual(self.get('/list')[0],200)
        self.assertEqual(self.get('/other/path')[0],404)
        with self.b.lock:self.b.report(self.b.find('hyper01'))
        self.assertEqual(self.b.trace.summary()["httpReads"],0)

    def test_stop_freezes_read_logs(self):
        self.start();self.get();self.reads();self.b.trace_stop()
        old=self.b.trace_export();self.get();self.assertEqual(self.b.trace_export(),old)

    def test_replaced_capture_excludes_inflight_get(self):
        self.start();old=self.b.trace
        original=m.Handler.answer
        def answer(handler,*args,**kwargs):
            result=original(handler,*args,**kwargs)
            self.b.trace_stop();self.start(True)
            return result
        with patch.object(m.Handler,'answer',answer):
            self.assertEqual(self.get()[0],200)
            end=time.monotonic()+1
            while self.b.trace is old and time.monotonic()<end:time.sleep(.005)
        self.assertIsNot(self.b.trace,old)
        self.assertEqual(old.summary()["httpReads"],0)
        self.assertEqual(self.b.trace.summary()["httpReads"],0)
        self.get();self.reads()

    def test_record_capture_error_cannot_change_report(self):
        self.start();n=len(self.b.client.sent)
        with patch.object(Trace,'read_snapshot',side_effect=RuntimeError('test')):
            self.assertEqual(self.get()[0],200)
            self.reads()
        self.assertGreaterEqual(self.b.trace.summary()["errors"],1)
        self.assertEqual(len(self.b.client.sent),n)

    def test_response_write_error_is_not_success(self):
        self.start();original=m.Handler.answer;attempts=[]
        def fail_first(handler,status,data,ctype):
            attempts.append(status)
            if len(attempts)==1:raise OSError("simulated socket failure")
            return original(handler,status,data,ctype)
        with patch.object(m.Handler,'answer',fail_first):
            self.assertEqual(self.get()[0],503)
            e=self.reads()[0]
        self.assertEqual(e['firstHttpStatus'],200)
        self.assertEqual(e['httpStatus'],503)
        self.assertEqual(e['responseAttempts'],2)
        self.assertEqual(self.b.trace.summary()['httpReadErrors'],1)

    def test_record_event_failure_does_not_change_served_response(self):
        self.start();finished=threading.Event()
        original=self.b.trace_call
        def hook(method,*args,**kwargs):
            result=original(method,*args,**kwargs)
            if method=='http_read':finished.set()
            return result
        with patch.object(self.b,'trace_call',side_effect=hook),patch.object(Trace,'http_read',side_effect=RuntimeError('test')):
            self.assertEqual(self.get()[0],200)
            self.assertTrue(finished.wait(1))
        self.assertEqual(self.b.trace.summary()['errors'],1)

    def test_lock_wait_measured(self):
        self.start();entered=threading.Event();original=m.Facade.do_GET
        def wrapped(handler):
            entered.set();return original(handler)
        result=[]
        with patch.object(m.Facade,'do_GET',wrapped):
            with self.b.lock:
                th=threading.Thread(target=lambda:result.append(self.get()));th.start()
                self.assertTrue(entered.wait(.5));time.sleep(.06)
            th.join(2)
        self.assertEqual(result[0][0],200)
        self.assertGreaterEqual(self.reads()[0]["lockWaitMs"],20)

    def test_client_alias_matches_write(self):
        self.start();self.arm();self.b.allowed_ips.add('127.0.0.1')
        self.get();event=self.reads()[0]
        self.write(DIS,peer='127.0.0.1')
        w=next(e for e in self.b.trace_export()["events"] if e['event']=='http_request')
        self.assertEqual(event['client'],w['client'])
        self.assertNotIn('127.0.0.1',json.dumps(self.b.trace_export()))

    def test_ring_and_client_map_bounded(self):
        trace=Trace(lambda:self.now,capacity=2)
        for i in range(READ_CLIENT_CAPACITY+4):trace.client_alias('private'+str(i))
        self.assertEqual(len(trace.clients),READ_CLIENT_CAPACITY)
        self.assertEqual(trace.client_alias('later'),'C-overflow')
        for i in range(3):trace.http_read(dict(serverElapsedMs=float(i),httpStatus=200,responseWritten=True))
        self.assertEqual(trace.summary()['httpReads'],3)
        self.assertEqual(trace.summary()['events'],2)
        self.assertEqual(trace.summary()['dropped'],1)
        self.assertEqual(trace.summary()['httpReadMeanMs'],1)
        trace.stop();self.assertEqual(trace.clients,{})


del Grid
