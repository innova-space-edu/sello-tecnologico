import unittest, threading, urllib.request, urllib.error
from local_http import BoundedServer,make_handler
from local_read_auth import Denied
E='11111111-1111-4111-8111-111111111111'
T='aaaaaaa.bbbbbbb.ccccccc'
DATA=b'0123456789abcdef'
ORIGIN='https://example.invalid'
class Tests(unittest.TestCase):
    def setUp(self):
        self.calls=0;self.mode='ok'
        def auth(e,t):
            self.calls+=1
            if t!=T or self.mode=='deny':raise Denied(403)
            return {'size':len(DATA),'mime':'text/html' if self.mode=='html' else 'video/mp4'}
        def read(ref):
            if self.mode=='corrupt':raise RuntimeError('private details')
            return DATA
        self.server=BoundedServer(('127.0.0.1',0),make_handler(auth,read,[ORIGIN]))
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.01},daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}/v1/evidences/{E}/content'
    def tearDown(self):
        self.server.shutdown();self.thread.join();self.server.server_close()
    def req(self,headers=None,method='GET',suffix=''):
        try:r=urllib.request.urlopen(urllib.request.Request(self.url+suffix,headers={'Authorization':'Bearer '+T,**(headers or {})},method=method),timeout=3)
        except urllib.error.HTTPError as e:r=e
        with r:return r.status,r.headers,r.read()
    def test_full(self):
        s,h,b=self.req();self.assertEqual((s,b),(200,DATA));self.assertEqual(h['Cache-Control'],'private, no-store')
    def test_head(self):
        s,h,b=self.req(method='HEAD');self.assertEqual((s,h['Content-Length'],b),(200,'16',b''))
    def test_ranges(self):
        for a,b in [('bytes=0-3',DATA[:4]),('bytes=10-',DATA[10:]),('bytes=-3',DATA[-3:])]:
            s,h,out=self.req({'Range':a});self.assertEqual((s,out),(206,b))
    def test_invalid_ranges(self):
        for value in ('bytes=999-','bytes=1-0','bytes=-0','bytes=0-1,3-4','bytes=99999999999999999-'):
            s,h,b=self.req({'Range':value});self.assertEqual((s,h['Content-Range']),(416,'bytes */16'))
    def test_no_auth(self):
        self.assertEqual(self.req({'Authorization':''})[0],401);self.assertEqual(self.calls,0)
    def test_nonowner(self):
        self.mode='deny';self.assertEqual(self.req()[0],403)
    def test_corrupt(self):
        self.mode='corrupt';self.assertEqual(self.req()[0],503)
    def test_html_attachment(self):
        self.mode='html';s,h,b=self.req();self.assertEqual((h['Content-Type'],h['Content-Disposition']),('application/octet-stream','attachment'))
    def test_origin(self):
        self.assertEqual(self.req({'Origin':'https://bad.invalid'})[0],403)
        self.assertEqual(self.req({'Origin':ORIGIN})[1]['Access-Control-Allow-Origin'],ORIGIN)
    def test_preflight(self):
        s,h,b=self.req({'Origin':ORIGIN,'Access-Control-Request-Method':'GET'},method='OPTIONS');self.assertEqual(s,204)
    def test_no_query_token(self):
        self.assertEqual(self.req(suffix='?token=abc')[0],404)
    def test_no_mutation(self):
        self.assertEqual(self.req(method='DELETE')[0],405)
    def test_loopback_only(self):
        with self.assertRaises(ValueError):BoundedServer(('0.0.0.0',0),make_handler(None,None))
if __name__=='__main__':unittest.main(verbosity=2)
