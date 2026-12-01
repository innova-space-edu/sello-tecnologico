import unittest,threading,urllib.request,urllib.error,json,socket,os,hashlib
from local_http import BoundedServer,make_handler
from local_tickets import TicketStore
from local_broker import serve_one,request_on
from local_read_auth import Denied
E='11111111-1111-4111-8111-111111111111'
OTHER='22222222-2222-4222-8222-222222222222'
T='aaaaaaa.bbbbbbb.ccccccc'
D=b'0123456789'
class Tests(unittest.TestCase):
    def setUp(self):
        self.now=10;self.calls=[];self.revoked=False
        self.store=TicketStore(ttl=5,clock=lambda:self.now)
        def meta(e,t):
            self.calls.append('meta')
            if e!=E or t!=T or self.revoked:raise Denied(404)
            return {'size':len(D),'mime':'video/mp4'}
        def auth(e,t):
            self.calls.append('read')
            if e!=E or t!=T or self.revoked:raise Denied(404)
            return {'size':len(D),'mime':'video/mp4','data':D}
        self.server=BoundedServer(('127.0.0.1',0),make_handler(auth,lambda ref:ref['data'],['https://example.invalid'],tickets=self.store,authorize_metadata=meta))
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
        self.path=f'/v1/evidences/{E}/ticket'
    def tearDown(self):
        self.server.shutdown();self.thread.join();self.server.server_close()
    def req(self,path,method='GET',headers=None,data=None):
        try:r=urllib.request.urlopen(urllib.request.Request(self.base+path,method=method,headers=headers or {},data=data),timeout=3)
        except urllib.error.HTTPError as e:r=e
        with r:return r.status,r.headers,r.read()
    def issue(self):
        s,h,b=self.req(self.path,'POST',{'Authorization':'Bearer '+T},b'')
        self.assertEqual(s,200);self.assertEqual(h['Cache-Control'],'private, no-store')
        self.assertNotIn(T,b.decode())
        return json.loads(b)['path']
    def test_ticket_and_range(self):
        p=self.issue();self.assertEqual(self.calls,['meta'])
        s,h,b=self.req(p,headers={'Range':'bytes=1-3'})
        self.assertEqual((s,b),(206,D[1:4]));self.assertEqual(self.calls,['meta','read'])
        self.assertEqual(self.req(p)[2],D)
    def test_missing_auth(self):
        self.assertEqual(self.req(self.path,'POST',data=b'')[0],401)
    def test_denied_issue(self):
        self.revoked=True
        self.assertEqual(self.req(self.path,'POST',{'Authorization':'Bearer '+T},b'')[0],404)
        self.assertEqual(len(self.store.entries),0)
    def test_revoked_after_issue(self):
        p=self.issue();self.revoked=True;self.assertEqual(self.req(p)[0],404)
    def test_expired(self):
        p=self.issue();self.now+=5;self.assertEqual(self.req(p)[0],404)
        self.assertEqual(self.calls,['meta'])
    def test_scope(self):
        p=self.issue();self.assertEqual(self.req(p.replace(E,OTHER))[0],404)
    def test_no_body(self):
        self.assertEqual(self.req(self.path,'POST',{'Authorization':'Bearer '+T},b'bad')[0],400)
    def test_origin(self):
        self.assertEqual(self.req(self.path,'POST',{'Authorization':'Bearer '+T,'Origin':'https://bad.invalid'},b'')[0],403)
    def test_preflight(self):
        s,h,b=self.req(self.path,'OPTIONS',{'Origin':'https://example.invalid','Access-Control-Request-Method':'POST'})
        self.assertEqual(s,204);self.assertEqual(h['Access-Control-Allow-Methods'],'POST')
    def test_metadata_broker(self):
        a,b=socket.socketpair()
        def worker():
            with b:
                def read(ref):raise AssertionError('must not decrypt')
                serve_one(b,os.getuid(),lambda e,t:{'size':len(D),'mime':'video/mp4','sha256':hashlib.sha256(D).hexdigest()},read)
        th=threading.Thread(target=worker);th.start()
        with a:self.assertEqual(request_on(a,E,T,os.getuid(),metadata_only=True),{'size':len(D),'mime':'video/mp4'})
        th.join(2)
if __name__=='__main__':unittest.main(verbosity=2)
