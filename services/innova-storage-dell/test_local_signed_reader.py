import base64,hmac,json,os,socket,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
from local_http import BoundedServer
from local_broker import request_on,send_header,recv_header
from local_signed_reader import signed_http_handler,serve_signed
import test_local_read_v1 as fixture
from test_local_read_v1 import E,U,A,V,TOKEN,PUB,SECRET,DATA

KEY='a'*64
ORIGIN='https://crealab-test.invalid'
def sign(**overrides):
    now=int(time.time())
    claim=dict(v=1,aud='crealab-dell-read',viewer_id=U,evidence_id=E,upload_id=A,iat=now,exp=now+60)
    claim.update(overrides)
    b=lambda x:base64.urlsafe_b64encode(x).rstrip(b'=').decode()
    p=b(json.dumps(claim,separators=(',',':')).encode())
    return p+'.'+b(hmac.digest(bytes.fromhex(KEY),('crealab-read-v1.'+p).encode(),'sha256'))

class Tests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Tests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        path=str(Path(self.f.tmp.name)/'broker.sock')
        self.listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.listener.bind(path);self.listener.listen(4);self.listener.settimeout(.1)
        self.stop=threading.Event()
        def worker():
            while not self.stop.is_set():
                try:conn,_=self.listener.accept()
                except socket.timeout:continue
                except OSError:break
                with conn:
                    try:serve_signed(conn,os.getuid(),self.f.store,KEY,PUB,SECRET,self.f.fetch)
                    except (OSError,EOFError):pass
        self.broker=threading.Thread(target=worker,daemon=True);self.broker.start()
        self.server=BoundedServer(('127.0.0.1',0),signed_http_handler(path,os.getuid(),[ORIGIN]))
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}/v1/local-v1/evidences/{E}/content'
        self.path=path
    def tearDown(self):
        self.server.shutdown();self.thread.join(2);self.server.server_close()
        self.stop.set();self.broker.join(2);self.listener.close()
    def req(self,headers=None,method='GET',url=None):
        h={'Authorization':'Bearer '+TOKEN,'X-CreaLab-Read-Grant':sign(),'Origin':ORIGIN}
        h.update(headers or {})
        try:r=urllib.request.urlopen(urllib.request.Request(url or self.url,headers=h,method=method),timeout=4)
        except urllib.error.HTTPError as e:r=e
        with r:return r.status,r.headers,r.read()
    def test_full(self):
        s,h,b=self.req();self.assertEqual((s,b),(200,DATA))
        self.assertEqual(h['Cache-Control'],'private, no-store')
        self.assertEqual(h['Access-Control-Allow-Origin'],ORIGIN)
    def test_head_range(self):
        s,h,b=self.req(method='HEAD');self.assertEqual((s,h['Content-Length'],b),(200,str(len(DATA)),b''))
        s,h,b=self.req({'Range':'bytes=0-3'});self.assertEqual((s,b),(206,DATA[:4]))
        self.assertEqual(self.req({'Range':'bytes=999-'})[0],416)
    def test_missing_jwt(self):
        self.assertEqual(self.req({'Authorization':''})[0],401);self.assertFalse(self.f.calls)
    def test_missing_grant(self):
        self.assertEqual(self.req({'X-CreaLab-Read-Grant':''})[0],403);self.assertFalse(self.f.calls)
    def test_tamper(self):
        self.assertEqual(self.req({'X-CreaLab-Read-Grant':sign()+'!'})[0],403)
    def test_wrong_viewer(self):
        self.assertEqual(self.req({'X-CreaLab-Read-Grant':sign(viewer_id=V)})[0],403)
    def test_wrong_upload(self):
        self.assertEqual(self.req({'X-CreaLab-Read-Grant':sign(upload_id=V)})[0],404)
    def test_blocked(self):
        self.f.profile['blocked']=True;self.assertEqual(self.req()[0],403)
    def test_rls_missing(self):
        self.f.row=None;self.assertEqual(self.req()[0],404)
    def test_cors(self):
        s,h,_=self.req({'Access-Control-Request-Method':'GET'},method='OPTIONS')
        self.assertEqual(s,204);self.assertIn('X-CreaLab-Read-Grant',h['Access-Control-Allow-Headers'])
        self.assertEqual(self.req({'Origin':'https://bad.invalid'})[0],403)
    def test_no_legacy_or_query(self):
        self.assertEqual(self.req(url=self.url.replace('/local-v1',''))[0],404)
        self.assertEqual(self.req(url=self.url+'?token=abc')[0],404)
    def test_no_write(self):
        self.assertEqual(self.req(method='POST')[0],405)
        self.assertEqual(self.req(method='DELETE')[0],405)
    def test_corruption(self):
        (self.f.store.active/'objects'/(self.f.entry['sha256']+'.gpg')).write_bytes(b'broken')
        self.assertEqual(self.req()[0],503)
    def test_broker_rejects_legacy_frame(self):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.connect(self.path);conn.settimeout(3)
            send_header(conn,{'evidence_id':E,'token':TOKEN})
            self.assertEqual(recv_header(conn),{'status':400})
    def test_broker_rejects_extra_fields(self):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.connect(self.path);conn.settimeout(3)
            send_header(conn,{'evidence_id':E,'token':TOKEN,'grant':sign(),'path':'/etc/passwd'})
            self.assertEqual(recv_header(conn),{'status':400})
if __name__=='__main__':unittest.main(verbosity=2)
