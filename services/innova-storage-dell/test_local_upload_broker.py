import hashlib,hmac,json,base64,os,socket,tempfile,threading,unittest,http.client
from pathlib import Path
from local_upload_broker import serve_upload,broker_session
from local_upload_http import make_split_handler,Rejected
from local_http import BoundedServer
from local_broker import send_header,recv_header
from test_local_upload_http import K,R,A,P,E,U,ORIGIN,DATA,grant,enc,dec
from local_durable_store import DurableStore
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name);(root/'CREALAB_STORAGE').mkdir();(root/'CREALAB_BACKUP').mkdir()
        self.clean=True;self.now=1001;self.allowed_uid=os.getuid()
        self.store=DurableStore(root,enc,dec,lambda _:self.clean,require_mount=False)
        self.path=str(root/'broker.sock')
        self.listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.listener.bind(self.path);self.listener.listen(4);self.listener.settimeout(.1)
        self.stop=threading.Event()
        def loop():
            while not self.stop.is_set():
                try:conn,_=self.listener.accept()
                except socket.timeout:continue
                except OSError:return
                with conn:serve_upload(conn,self.allowed_uid,K,R,self.store,clock=lambda:self.now)
        self.worker=threading.Thread(target=loop,daemon=True);self.worker.start()
    def tearDown(self):
        self.stop.set();self.worker.join(6);self.listener.close();self.tmp.cleanup()
    def begin(self,g):return broker_session(self.path,g,os.getuid())
    def test_http_through_private_broker(self):
        server=BoundedServer(('127.0.0.1',0),make_split_handler(self.begin,[ORIGIN]),connections=2)
        worker=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);worker.start()
        c=http.client.HTTPConnection(*server.server_address,timeout=10)
        try:
            c.request('POST','/v1/uploads',DATA,{'Authorization':'Bearer '+grant(),'Content-Type':'application/octet-stream','Origin':ORIGIN})
            res=c.getresponse();body=json.loads(res.read());self.assertEqual(res.status,200)
            self.assertEqual(body['upload_id'],U);self.assertEqual(body['evidence_id'],E)
            p,m=body['receipt'].split('.');self.assertEqual(base64.urlsafe_b64decode(m+'='*(-len(m)%4)),hmac.digest(bytes.fromhex(R),('crealab-receipt-v1.'+p).encode(),'sha256'))
            self.assertEqual(self.store.get(U,A,E,'evidencias',hashlib.sha256(DATA).hexdigest()),DATA)
            self.assertTrue((self.store.backup/'refs'/(U+'.json.gpg')).is_file())
        finally:c.close();server.shutdown();server.server_close();worker.join(2)
    def test_wrong_peer(self):
        self.allowed_uid=os.getuid()+1
        with self.assertRaises(Rejected) as e:
            with self.begin(grant()):pass
        self.assertEqual(e.exception.status,403)
    def test_wrong_broker_uid(self):
        with self.assertRaises(Rejected):
            with broker_session(self.path,grant(),os.getuid()+1):pass
    def test_invalid_grant_before_body(self):
        with self.assertRaises(Rejected) as e:
            with self.begin(grant()[:-1]+'!'):pass
        self.assertEqual(e.exception.status,401)
    def raw(self,body,token=None):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as c:
            c.settimeout(5);c.connect(self.path);send_header(c,{'grant':token or grant()})
            self.assertEqual(recv_header(c)['status'],100)
            c.sendall(body);c.shutdown(socket.SHUT_WR);return recv_header(c)
    def test_broker_rejects_wrong_hash(self):
        self.assertEqual(self.raw(b'xxxxxxx')['status'],422)
        self.assertFalse((self.store.active/'refs'/(U+'.json.gpg')).exists())
    def test_broker_rejects_extra_bytes(self):
        self.assertEqual(self.raw(DATA+b'x')['status'],400)
        self.assertFalse((self.store.active/'refs'/(U+'.json.gpg')).exists())
    def test_broker_rejects_short_body(self):
        self.assertEqual(self.raw(DATA[:-1])['status'],400)
    def test_scan_fail_closed(self):
        self.clean=False
        self.assertEqual(self.raw(DATA),{'status':503})
        self.assertFalse((self.store.backup/'refs'/(U+'.json.gpg')).exists())
    def test_expiration_during_transfer(self):
        with self.begin(grant()) as (_,finish):
            self.now=1300
            with self.assertRaises(Rejected) as e:finish(DATA)
            self.assertEqual(e.exception.status,401)
    def test_abort_never_publishes(self):
        with self.begin(grant()):pass
        self.assertFalse((self.store.active/'refs'/(U+'.json.gpg')).exists())
    def test_retry_same_upload(self):
        with self.begin(grant()) as (_,finish):first=finish(DATA)
        with self.begin(grant()) as (_,finish):second=finish(DATA)
        self.assertEqual(first,second)
        self.assertEqual(len(list((self.store.active/'refs').glob('*.gpg'))),1)
if __name__=='__main__':unittest.main(verbosity=2)
