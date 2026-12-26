from support import *
import portfolio
from local_rules import suggestions
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import gzip
import io
import os
import re
import socket
import sys
import threading
import time
import zipfile

from service import App,listen
from intake import interpret_page,read_article
from intelligence import ModelError

class Response:
    def __init__(self,raw=b'',status=200,mime='text/html',**headers):
        self.raw=io.BytesIO(raw)
        self.status=status
        self.headers={'Content-Type':mime,**headers}
        self.length=None
    def getheader(self,k,default=''):return self.headers.get(k,default)
    def read1(self,n):return self.raw.read(n)

class Safety(unittest.TestCase):
    def test_sources_public_only(self):
        for value in ['https://127.0.0.1','http://localhost/test','http://[::1]/','https://1.2.3.4/','https://192.168.0.2/',
                      'http://127.1/','https://example.test/','file:///x','ftp://foo.cc/','https://a:pass@example.edu/',
                      'https://abc.edu.cn:3344/',r'https://a.edu.cn\@host.com/','https://a.co/?token=example','http://123456/']:
            with self.subTest(value=value),self.assertRaises(ValueError):transport.checked_url(value)
    def test_address_check(self):
        for ip in ['169.254.100.1','169.254.169.254','127.0.0.1','10.0.0.1','100.64.2.3','::1','::ffff:127.0.0.1','ff02::1','192.168.0.10','198.18.0.8']:
            self.assertFalse(transport.valid_address(ip,'untrusted.org',False))
    def test_synthetic_http_refused(self):
        self.assertFalse(transport.valid_address('198.18.0.3','www.wyu.edu.cn',False,allow_tun=True))
        self.assertFalse(transport.valid_address('198.18.0.3','198.18.0.3',True,allow_tun=True))
    def test_url_normalize(self):
        self.assertEqual(transport.checked_url('https://a.example.org/c/#secret'),'https://a.example.org/c/')
        self.assertIn('%E9',transport.checked_url('https://f.edu.cn/通知.pdf'))
    def test_base_key_guard(self):
        for u in ['http://remote.edu.cn/v1','https://abc.cc/v1?secret=x','https://abc.cc/v1#x','https://name:token@abc.cc/v1']:
            with self.assertRaises(ValueError):intelligence.base_url(u)
    def test_base_normalize(self):
        self.assertEqual(intelligence.base_url('http://localhost:3425/v1/chat/completions/'),'http://localhost:3425/v1')
        self.assertEqual(intelligence.base_url('https://myroute.com'),'https://myroute.com/v1')
    def test_windows_secret(self):
        if not WIN:self.skipTest('DPAPI requires Windows')
        token='fictional-route-test-value'
        protected=seal(token)
        self.assertEqual(unseal(protected),token);self.assertNotIn(token,protected)
    def test_change_route_drops_key(self):
        r=intelligence.validate_route(dict(base='https://new-provider.app/v1',model='x'),dict(base='https://first.app/v1',secret='encrypted'))
        self.assertEqual(r['secret'],'')
    def test_gzip_quota(self):
        r=Response(gzip.compress(b'0'*50000),**{'Content-Encoding':'gzip'})
        with self.assertRaises(FetchError):transport.read_limited(r,4000)
    def test_invalid_empty(self):
        with self.assertRaises(FetchError):transport.read_limited(Response(b'hi',**{'Content-Length':'99999999'}),1234)
    def test_do_not_follow_instructions_in_html(self):
        value=b'<title>Sample</title><article>'+b'a'*130+b'</article><script>send-secret()</script><footer>leak text</footer>'
        title,body,_=document(value,'text/html')
        self.assertNotIn('secret',body)
        self.assertNotIn('leak',body)
    def test_docx_not_macro(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('word/document.xml','<d xmlns:w="urn:w"><w:p><w:t>参赛学生须先完成校内审核</w:t></w:p></d>'.encode())
            z.writestr('word/vbaProject.bin',b'ignored')
        self.assertIn('校内审核',read_doc(buf.getvalue(),'.docx'))
    def test_invalid_pdf(self):
        with self.assertRaises(ValueError):read_doc(b'bad','.pdf')
    def test_sanitized_index(self):
        items=portfolio.suggestions(compact(dict(projects=[dict(name='登录密码',purpose='个人用途'),dict(name='城市摄影',purpose='拍摄作品整理与优化，位置 D:\\Pictures\\Test')])).encode())
        self.assertEqual(len(items),1)
        self.assertNotIn('Pictures',str(items))
    def test_credentials_in_material(self):
        phone='138'+'0'*8
        material=f'通知联系老师 {phone} 或 reader@example.org，网址 https://foo.edu/t'
        self.assertNotIn(phone,redact(material))
        self.assertNotIn('@',redact(material));self.assertNotIn('https:',redact(material))
    def test_model_invents_quote(self):
        with self.assertRaises(ModelError):intelligence.evidence_rows({'items':[{'type':'评分','quote':'创新能力占比百分之五十','action':'调整演示'}]},'没有分值')
    def test_wrong_model_data(self):
        for s in ('bad','[]','untrusted code'):
            with self.assertRaises(ModelError):intelligence.parsed(s)
    def test_rendered_evidence(self):
        obj=dict(items=[dict(type='报名',quote='报名截止时间为 1 月 4 日',action='提前确认入库'),dict(type='作品',quote='没说过的内容',action='去支付')])
        self.assertEqual(len(intelligence.evidence_rows(obj,'报名截止时间为1月4日')),1)
    def test_unknown_dates(self):
        a=suggestions(dict(content='报名时间从 2027-01-01 至 2027-01-08 截止，随后校内审核。',title='报名要求'))
        self.assertEqual(a['day'],'')
    def test_us_times_not_prefilled(self):
        a=suggestions(dict(content='报名截止时间为2027年1月28日下午3时 EST，见主办方。',title='报名要求'))
        self.assertEqual(a['time'],'');self.assertEqual(a['day'],'')
    def test_news_filters(self):
        self.assertEqual(classify('关于开展人工智能通识素养知识竞赛的通知'),'call')
        self.assertEqual(classify('全国大学生软件创新大赛获奖公示'),'award')
        self.assertEqual(classify('延期报名通知'),'change')
    def test_target_relevance(self):
        hits=link_rows('<ul><li><a href="a.html">大学生软件开发大赛报名通知</a>2026-12-22</li><li><a href="https://other.org/">人工智能大赛报名通知</a></li><li><a href="b">中小学生奥赛报名</a></li></ul>'.encode(),'https://a.edu.cn/',dict(event=''))
        self.assertEqual(len(hits),1);self.assertEqual(hits[0]['published'],'2026-12-22')
    def test_wrong_content(self):
        with self.assertRaises(FetchError):document(b'<title>Empty</title>', 'text/html')

class Collector(Storage):
    def setUp(self):
        super().setUp()
        self.source=dict(id='test',name='状态测试',event='guide-14',kind='index',origin='builtin',url='https://x.edu.cn/notice')
        self.reader=Reader(self.s,speed=99999)
        self.reader.rate=lambda *args:None
        self.reader.policy=lambda *args:1
    def fake(self,r):
        con=Mock()
        con.getresponse.return_value=r
        return patch('transport.connect',return_value=(con,'/'))
    def test_200_login(self):
        with self.fake(Response('<title>统一身份认证平台</title>'.encode())):
            with self.assertRaises(FetchError) as e:self.reader.fetch(self.source['url'])
        self.assertEqual(e.exception.kind,'login')
    def test_login_redirect(self):
        with self.fake(Response(status=302,Location='https://cas.wyu.edu.cn/login')):
            with self.assertRaises(FetchError) as e:self.reader.fetch(self.source['url'])
        self.assertEqual(e.exception.kind,'login')
    def test_source_refusal(self):
        with self.fake(Response(status=429,**{'Retry-After':'4400'})):
            with self.assertRaises(FetchError) as e:self.reader.fetch(self.source['url'])
        with self.s.db() as c:r=c.execute('select * from cooldowns').fetchone()
        self.assertGreaterEqual(r['until_ts']-stamp(),4398)
        with self.assertRaises(FetchError) as e:self.reader.fetch(self.source['url'])
        self.assertEqual(e.exception.kind,'cooldown')
    def test_empty_vs_success(self):
        self.reader.fetch=lambda x:(x,b'<html>OK</html>','text/html')
        r=run_source(self.s,self.reader,self.source)
        self.assertEqual(r['status'],'empty')
    def test_transport_timeout(self):
        self.assertEqual(transport.transport_error(TimeoutError()).kind,'timeout')
    def test_failed_not_fresh(self):
        with self.s.db() as c:source=dict(c.execute("select * from sources where id='check-guide-14'").fetchone())
        with patch('intake.verify',side_effect=FetchError('超时','timeout')):
            out=process_source(self.s,source,self.reader)
        self.assertEqual(out['status'],'timeout')
        with self.s.db() as c:
            row=c.execute('select * from sources where id=?',(source['id'],)).fetchone()
            self.assertEqual(row['valid_at'],0)
            self.assertGreater(row['next_at'],stamp())
    def test_no_enrichment_loss(self):
        item=dict(content='正文足够长，可以记录报名截止和要求。',title='活动通知',url=self.source['url'])
        with self.s.db(True) as c:
            k,_=ingest(c,self.source,item)
            _,status=ingest(c,self.source,dict(item,content=''))
            self.assertEqual(status,'same')
            self.assertIn('正文足够长',c.execute('select content from articles where id=?',(k,)).fetchone()[0])
    def test_cache_304(self):
        url=self.source['url']
        self.reader.save_cache(url,url,'text/html',b'old','v1')
        with self.fake(Response(status=304)):_,value,_=self.reader.fetch(url)
        self.assertEqual(value,b'old');self.assertEqual(self.reader.stats['cached'],1)
    def test_user_documents_never_automatic(self):
        item=self.attach('通知要求组队完成课程设计，并提交本次比赛项目计划书。')
        with self.s.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM jobs').fetchone()[0],0)
        with self.assertRaises(ValueError):self.op('ai',op='analyze',task='extract',article=item['id'])
        with self.assertRaises(ValueError):worker.ai_job(self.s,dict(task='extract',article=item['id'],auto=True,consent=True))
    def test_queue_dedup(self):
        with self.s.db(True) as c:
            a=add_job(c,'collect','one');b=add_job(c,'collect','one')
            self.assertEqual(a,b)
    def test_defer_cpu(self):
        with self.s.db() as c:self.assertIn('负载',quiet_reason(c,get(c,'performance'),99,False,False))
    def test_defer_battery(self):
        with self.s.db() as c:self.assertIn('电池',quiet_reason(c,get(c,'performance'),1,True,False))
    def test_defer_game(self):
        with self.s.db() as c:self.assertIn('全屏',quiet_reason(c,get(c,'performance'),1,False,True))
    def test_pause_and_resume(self):
        # The action clock is fixed by Storage. Check the same simulated timeline in the scheduler.
        until=int(NOW.timestamp())+40*60
        self.assertEqual(self.op('pause',minutes=40)['until'],until)
        with patch('supervisor.stamp',return_value=until-1),self.s.db() as c:
            self.assertIn('已暂停',quiet_reason(c,get(c,'performance'),0,False,False))
        with patch('supervisor.stamp',return_value=until),self.s.db() as c:
            self.assertFalse(quiet_reason(c,get(c,'performance'),0,False,False))
        self.op('pause',minutes=0)
        with patch('supervisor.stamp',return_value=until-1),self.s.db() as c:
            self.assertFalse(quiet_reason(c,get(c,'performance'),0,False,False))
    def test_backup_reopen(self):
        self.plan()
        path=self.s.backup()
        c=sqlite3.connect(path)
        try:
            self.assertEqual(c.execute('pragma quick_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('select count(*) from plans').fetchone()[0],1)
        finally:c.close()
    def test_cache_invalidated(self):
        projection=Projection(self.s)
        previous=projection.read()
        self.assertIs(previous,projection.read())
        self.op('settings',name='profile',value=profile(hours=40))
        self.assertIsNot(previous,projection.read())
    def test_ai_disabled(self):
        with self.s.db(True) as c:put(c,'ai',dict(DEFAULTS['ai'],enabled=False))
        with self.assertRaises(ModelError):intelligence.analyze(self.s,'advice','not sent')
    def test_automatic_budget(self):
        with self.s.db(True) as c:put(c,'ai',dict(DEFAULTS['ai'],enabled=True,daily=0))
        with patch('intelligence.request') as req:
            with self.assertRaises(ModelError):intelligence.analyze(self.s,'extract','test',auto=True)
            req.assert_not_called()
    def test_model_group_is_dynamic(self):
        with self.s.db() as c:cfg=get(c,'ai')
        for t in intelligence.PURPOSES:self.assertEqual(intelligence.resolve(cfg,t)['model'],'group/kaisailu')
    def test_no_private_in_material(self):
        self.op('project',op='save',item=dict(name='project-private',summary='private-test-marker'))
        body=worker.public_material(self.s,'guide-14')
        self.assertNotIn('private-test-marker',body)
    def test_mock_chat_fallback(self):
        error=ModelError('Unsupported Responses');error.incompatible=True
        with patch('intelligence.request',side_effect=[error,{'choices':[{'message':{'content':'OK'}}]}]) as req:
            x,info=intelligence.infer(dict(protocol='auto',model='group/demo'),'test','test')
            self.assertEqual(x,'OK')
            self.assertEqual(info['protocol'],'chat');self.assertEqual(req.call_count,2)
    def test_no_duplicate_on_rate_limit(self):
        with patch('intelligence.request',side_effect=ModelError('model rate limited')) as req:
            with self.assertRaises(ModelError):intelligence.infer(dict(protocol='auto',model='group/demo'),'test','test')
            self.assertEqual(req.call_count,1)
