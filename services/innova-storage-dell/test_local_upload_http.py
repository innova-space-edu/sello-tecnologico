import base64,hashlib,hmac,http.client,json,tempfile,threading,unittest
from pathlib import Path
from local_http import BoundedServer
from local_durable_store import DurableStore
from local_upload_grant import save_granted_upload
from local_upload_http import make_upload_handler
K='a'*64;R='b'*64
A='11111111-1111-4111-8111-111111111111'
P='22222222-2222-4222-8222-222222222222'
E='33333333-3333-4333-8333-333333333333'
U='44444444-4444-4444-8444-444444444444'
ORIGIN='https://example.invalid'
DATA=b'fixture'
def b64(x):return base64.urlsafe_b64encode(x).rstrip(b'=').decode()
def grant(**kw):
    c=dict(v=1,aud='crealab-dell-upload',bucket='evidencias',operation='create',actor_id=A,project_id=P,resource_id=E,upload_id=U,filename='test.txt',mime='text/plain',size=len(DATA),sha256=hashlib.sha256(DATA).hexdigest(),iat=1000,exp=1300)
    c.update(kw)
    p=b64(json.dumps(c).encode())
    return p+'.'+b64(hmac.digest(bytes.fromhex(K),('crealab-upload-v1.'+p).encode(),'sha256'))
def enc(b):return b'fixture:'+b[::-1]
def dec(b,n):
    if not b.startswith(b'fixture:') or len(b)-8>n:raise RuntimeError()
    return b[8:][::-1]
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        (root/'CREALAB_STORAGE').mkdir();(root/'CREALAB_BACKUP').mkdir()
        self.clean=True
        self.store=DurableStore(root,enc,dec,lambda _:self.clean,require_mount=False)
        self.now=1001
        self.calls=0
        def save(g,data):
            self.calls+=1
            return save_granted_upload(self.store,g,K,data,self.now)
        self.server=BoundedServer(('127.0.0.1',0),make_upload_handler(K,R,save,[ORIGIN],clock=lambda:self.now),connections=4)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.02},daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(2);self.tmp.cleanup()
    def request(self,body=DATA,token=None,headers=None,method='POST',path='/v1/uploads'):
        c=http.client.HTTPConnection(*self.server.server_address,timeout=5)
        h={'Content-Type':'application/octet-stream','Authorization':'Bearer '+(grant() if token is None else token)}
        if headers:h.update(headers)
        try:
            c.request(method,path,body=body,headers=h)
            r=c.getresponse();return r.status,r.read(),dict(r.getheaders())
        finally:c.close()
    def test_real_loopback_write_and_receipt(self):
        status,body,h=self.request(headers={'Origin':ORIGIN})
        self.assertEqual(status,200);self.assertEqual(h['Access-Control-Allow-Origin'],ORIGIN)
        result=json.loads(body);p,s=result['receipt'].split('.')
        self.assertEqual(s,b64(hmac.digest(bytes.fromhex(R),('crealab-receipt-v1.'+p).encode(),'sha256')))
        receipt=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))
        self.assertEqual(receipt['actor_id'],A);self.assertEqual(receipt['project_id'],P);self.assertEqual(receipt['resource_id'],E)
        self.assertEqual(self.store.get(U,A,E,'evidencias',receipt['sha256']),DATA)
        self.assertEqual(len(list((self.store.backup/'refs').glob('*.gpg'))),1)
        self.assertEqual(json.loads(self.request()[1])['receipt'],result['receipt'])
        self.assertEqual(len(list((self.store.active/'refs').glob('*.gpg'))),1)
    def test_anonymous(self):
        self.assertEqual(self.request(token='bad')[0],401);self.assertEqual(self.calls,0)
    def test_expired(self):
        self.now=1300
        self.assertEqual(self.request()[0],401);self.assertEqual(self.calls,0)
    def test_wrong_length(self):
        self.assertEqual(self.request(body=b'x')[0],400);self.assertEqual(self.calls,0)
    def test_wrong_sha(self):
        self.assertEqual(self.request(body=b'xxxxxxx')[0],422);self.assertEqual(self.calls,0)
    def test_wrong_content_type(self):
        self.assertEqual(self.request(headers={'Content-Type':'text/plain'})[0],415);self.assertEqual(self.calls,0)
    def test_encoded_payload(self):
        self.assertEqual(self.request(headers={'Content-Encoding':'gzip'})[0],400);self.assertEqual(self.calls,0)
    def test_forbidden_origin(self):
        self.assertEqual(self.request(headers={'Origin':'https://attacker.invalid'})[0],403);self.assertEqual(self.calls,0)
    def test_preflight(self):
        status,_,h=self.request(body=None,method='OPTIONS',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'authorization,content-type'})
        self.assertEqual(status,204);self.assertEqual(h['Access-Control-Allow-Origin'],ORIGIN)
    def test_wrong_path_and_methods(self):
        self.assertEqual(self.request(path='/v1/uploads?x=1')[0],404)
        self.assertEqual(self.request(method='DELETE')[0],405);self.assertEqual(self.calls,0)
    def test_scan_denial_no_receipt(self):
        self.clean=False
        status,body,_=self.request()
        self.assertEqual(status,503);self.assertNotIn('receipt',json.loads(body))
        self.assertEqual(list((self.store.active/'refs').glob('*.gpg')),[])
    def test_oversize(self):
        self.assertEqual(self.request(headers={'Content-Length':'1048577'})[0],413);self.assertEqual(self.calls,0)
if __name__=='__main__':unittest.main(verbosity=2)
