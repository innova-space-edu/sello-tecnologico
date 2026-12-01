"""Synthetic end-to-end HTTP -> private Unix socket -> authenticated disk reader."""
import unittest,tempfile,threading,socket,os,hashlib,urllib.request,urllib.error
from pathlib import Path
from local_broker import serve_one,request,read_reply
from local_http import BoundedServer,make_handler
from local_read_auth import Denied
E='11111111-1111-4111-8111-111111111111'
T='aaaaaaa.bbbbbbb.ccccccc'
BAD='ddddddd.eeeeeee.fffffff'
DATA=b'0123456789abcdef'*64
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name)/'broker.sock')
        self.broker=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.broker.bind(self.path);self.broker.listen(4);self.broker.settimeout(.1)
        self.stop=threading.Event();self.calls=[]
        def auth(e,t):
            self.calls.append(e)
            if t!=T or e!=E:raise Denied(404)
            return {'size':len(DATA),'mime':'video/mp4','sha256':hashlib.sha256(DATA).hexdigest()}
        def loop():
            while not self.stop.is_set():
                try:conn,_=self.broker.accept()
                except (TimeoutError,OSError):continue
                with conn:
                    try:serve_one(conn,os.getuid(),auth,lambda ref:DATA)
                    except (OSError,EOFError):pass
        self.bt=threading.Thread(target=loop,daemon=True);self.bt.start()
        def fetch(e,t):return request(self.path,e,t,os.getuid())
        self.http=BoundedServer(('127.0.0.1',0),make_handler(fetch,read_reply))
        self.ht=threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.ht.start()
        self.url=f'http://127.0.0.1:{self.http.server_port}/v1/evidences/{E}/content'
    def tearDown(self):
        self.http.shutdown();self.ht.join();self.http.server_close()
        self.stop.set();self.broker.close();self.bt.join(2);self.tmp.cleanup()
    def get(self,token=T,headers=None):
        h={'Authorization':'Bearer '+token,**(headers or {})}
        try:r=urllib.request.urlopen(urllib.request.Request(self.url,headers=h),timeout=3)
        except urllib.error.HTTPError as e:r=e
        with r:return r.status,r.headers,r.read()
    def test_full(self):
        s,h,b=self.get()
        self.assertEqual((s,b),(200,DATA));self.assertEqual(self.calls,[E])
    def test_range(self):
        s,h,b=self.get(headers={'Range':'bytes=20-39'})
        self.assertEqual((s,b),(206,DATA[20:40]))
        self.assertEqual(h['Content-Range'],f'bytes 20-39/{len(DATA)}')
    def test_denied(self):
        s,h,b=self.get(BAD);self.assertEqual((s,b),(404,b''))
    def test_missing_jwt(self):
        s,h,b=self.get('');self.assertEqual((s,b),(401,b''))
        self.assertEqual(self.calls,[])
    def test_no_metadata_leak(self):
        s,h,b=self.get();self.assertEqual(s,200)
        self.assertNotIn(T,str(h));self.assertNotIn(self.path,str(h))
        self.assertEqual(h['Cache-Control'],'private, no-store')
if __name__=='__main__':unittest.main(verbosity=2)
