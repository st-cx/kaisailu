from support import *
from service import App,listen
import http.client
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import re

class TrayStub:
    def __init__(self,ok=True):self.calls=[];self.ok=ok
    def balloon(self,title,detail):self.calls.append((title,detail));return self.ok

class DispatchTest(Storage):
    def setUp(self):
        super().setUp()
        self.tray=TrayStub()
        self.now=int(NOW.timestamp())
    def put_alerts(self,n=1,delay=0,kind='rules'):
        with self.s.db(True) as c:
            for _ in range(n):notify(c,secrets.token_hex(6),kind,'guide-14','秘密计划','绝不外显',0,self.now+delay)
    def test_desktop_merged_no_private(self):
        self.put_alerts(3)
        self.assertEqual(deliver(self.s,self.tray,NOW,os_state=5),3)
        self.assertEqual(len(self.tray.calls),1)
        self.assertNotIn('秘密',str(self.tray.calls));self.assertNotIn('绝不',str(self.tray.calls))
        self.assertEqual(deliver(self.s,self.tray,NOW+timedelta(hours=1),os_state=5),0)
    def test_quiet_hours_across_midnight(self):
        self.put_alerts()
        for ts in [NOW.replace(hour=23),NOW.replace(hour=1)+timedelta(days=1),NOW.replace(hour=7,minute=59)+timedelta(days=1)]:
            self.assertFalse(deliver(self.s,self.tray,ts,os_state=5))
        self.assertEqual(deliver(self.s,self.tray,NOW.replace(hour=8)+timedelta(days=1),os_state=5),1)
    def test_per_day_cap(self):
        with self.s.db(True) as c:put(c,'alerts',dict(DEFAULTS['alerts'],limit=1))
        self.put_alerts();deliver(self.s,self.tray,NOW,os_state=5)
        self.put_alerts()
        self.assertFalse(deliver(self.s,self.tray,NOW+timedelta(hours=1),os_state=5))
    def test_os_busy(self):
        self.put_alerts()
        for state in (2,3,4,6):self.assertFalse(deliver(self.s,self.tray,NOW,os_state=state))
        self.assertEqual(len(self.tray.calls),0)
    def test_failed_os_call_retries(self):
        self.put_alerts()
        self.assertEqual(deliver(self.s,TrayStub(False),NOW,os_state=5),0)
        self.assertEqual(deliver(self.s,self.tray,NOW,os_state=5),1)
    def test_absence_of_tray(self):
        self.put_alerts()
        self.assertFalse(deliver(self.s,None,NOW))
    def test_read_suppression(self):
        self.put_alerts();self.op('inbox',op='all')
        self.assertFalse(deliver(self.s,self.tray,NOW,os_state=5))
    def test_bulk_read_does_not_cancel_snoozes(self):
        from service import inbox_page
        self.put_alerts(2)
        with self.s.db() as c:key=c.execute('SELECT id FROM notifications LIMIT 1').fetchone()[0]
        self.op('inbox',op='snooze',id=key,minutes=60)
        self.op('inbox',op='all')
        with self.s.db() as c:
            row=inbox_page(c,{'view':'later'},self.now)
            self.assertEqual(row['counts'],{'all':2,'unread':0,'later':1})
            self.assertEqual(row['items'][0]['id'],key)
            self.assertEqual(inbox_page(c,{'view':'unread'},self.now+3600)['items'][0]['id'],key)
        self.assertTrue(deliver(self.s,self.tray,NOW+timedelta(hours=1),os_state=5))
    def test_inbox_filters_before_paging(self):
        from service import inbox_page
        self.put_alerts(105)
        with self.s.db() as c:
            pages=[inbox_page(c,dict(view='unread',page=p),self.now) for p in ('1','2','9')]
            self.assertEqual([p['page'] for p in pages],[1,2,3])
            self.assertEqual([len(p['items']) for p in pages],[50,50,5])
            self.assertEqual(len({r['id'] for p in pages for r in p['items']}),105)
            self.assertRaises(ValueError,inbox_page,c,dict(view='other'),self.now)
    def test_defer_then_send(self):
        self.put_alerts()
        with self.s.db() as c:key=c.execute('SELECT id FROM notifications').fetchone()[0]
        self.op('inbox',op='snooze',id=key,minutes=60)
        self.assertFalse(deliver(self.s,self.tray,NOW,os_state=5))
        self.assertTrue(deliver(self.s,self.tray,NOW+timedelta(hours=1),os_state=5))
    def test_no_duplicate_when_reread(self):
        self.plan()
        board=self.board()
        with self.s.db(True) as c:
            for _ in range(4):board.sync_alerts(c)
            self.assertEqual(c.execute('SELECT count(*) FROM notifications WHERE active=1').fetchone()[0],1)
        self.plan('toggle',key='check',done=True)
        with self.s.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM notifications WHERE active=1 and detail like '%学籍%'").fetchone()[0],0)
    def test_plan_level_pause(self):
        self.plan()
        self.plan('pause',paused=True)
        with self.s.db() as c:self.assertFalse(c.execute('SELECT 1 FROM notifications WHERE active=1').fetchone())

class Loopback(Storage):
    def setUp(self):
        super().setUp()
        self.app=App(self.s,offline=True,suppress=True)
        self.server=listen(self.app,0)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs=dict(poll_interval=.04),daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close()
        super().tearDown()
    def req(self,path='/',body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=4)
        data=compact(body).encode('utf8') if body is not None else None
        conn.request('POST' if body is not None else 'GET',path,data,headers or {})
        r=conn.getresponse();result=(r.status,r.read(),dict(r.getheaders()))
        conn.close()
        return result
    def own(self,**kwargs):return {**{'X-Kaisailu':self.app.token,'Content-Type':'application/json'},**kwargs}
    def test_static_private(self):
        status,body,headers=self.req()
        self.assertEqual(status,200)
        self.assertIn(self.app.token.encode(),body)
        self.assertIn('no-store',headers['Cache-Control'])
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(self.server.server_address[0],'127.0.0.1')
    def test_host_guard(self):
        self.assertEqual(self.req('/',headers={'Host':'wrong.invalid'})[0],403)
    def test_token_required(self):
        self.assertEqual(self.req('/api/board')[0],403)
        self.assertEqual(self.req('/api/board',headers=self.own())[0],200)
    def test_refuse_cross_origin(self):
        self.assertEqual(self.req('/api/board',headers=self.own(Origin='https://other.local'))[0],403)
        self.assertEqual(self.req('/api/board',headers=self.own(**{'Sec-Fetch-Site':'cross-site'}))[0],403)
    def test_content_type(self):
        status,_,_=self.req('/api/plan',dict(op='start',event='guide-14'),{'X-Kaisailu':self.app.token})
        self.assertEqual(status,400)
    def test_gzip(self):
        import gzip
        s,b,h=self.req('/api/board',headers=self.own(**{'Accept-Encoding':'gzip'}))
        self.assertEqual(s,200)
        self.assertIn('gzip',h['Content-Encoding'])
        self.assertEqual(len(load(gzip.decompress(b))['events']),len(catalogue()))
    def test_key_excluded_from_browser(self):
        cfg=dict(DEFAULTS['ai'],token='demo-key-to-hide',use_gateway=False,base='https://provider.invalid.org/v1')
        self.assertEqual(self.req('/api/settings',dict(name='ai',value=cfg),self.own())[0],200)
        status,raw,_=self.req('/api/settings',headers=self.own())
        self.assertEqual(status,200)
        self.assertNotIn(b'demo-key-to-hide',raw)
        self.assertNotIn(b'"secret"',raw)
        self.assertTrue(load(raw)['ai']['has_token'])
        self.assertNotIn(b'demo-key-to-hide',self.s.path.read_bytes())
    def test_allowed_asset_paths(self):
        for url in ('/store.py','/../store.py','/app/desktop.py','/kaisailu.sqlite3','/resources/events.json'):
            self.assertNotEqual(self.req(url)[0],200)

class SimRoute(BaseHTTPRequestHandler):
    calls=[]
    served='member-A'
    def log_message(self,*args):pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        SimRoute.calls.append((self.path,body['model']))
        answer={'output':[{'type':'message','content':[{'type':'output_text','text':SimRoute.served}]}]} if self.path.endswith('responses') else {'choices':[{'message':{'content':SimRoute.served}}]}
        raw=compact(answer).encode('utf8')
        self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)

class RouteSwitch(unittest.TestCase):
    def test_magpie_style_route_switch_without_restart(self):
        http=ThreadingHTTPServer(('127.0.0.1',0),SimRoute)
        t=threading.Thread(target=http.serve_forever,kwargs=dict(poll_interval=.05),daemon=True)
        t.start()
        try:
            addr='http://127.0.0.1:'+str(http.server_port)+'/v1'
            route=dict(base=addr,model='group/kaisailu',protocol='auto')
            values=[]
            for target in ('member-A','member-B'):
                SimRoute.served=target
                values.append(intelligence.infer(route,'test','test')[0])
            self.assertEqual(values,['member-A','member-B'])
            self.assertEqual(SimRoute.calls[-2:],[('/v1/responses','group/kaisailu')]*2)
            route['protocol']='chat'
            route['model']='custom-model'
            self.assertEqual(intelligence.infer(route,'test','test')[0],'member-B')
            self.assertEqual(SimRoute.calls[-1],('/v1/chat/completions','custom-model'))
        finally:http.shutdown();http.server_close()
