import unittest,socket,threading,os,hashlib,struct
from local_broker import serve_one,request_on,send_header,recv_header,recv_exact,read_reply
from local_read_auth import Denied
E='11111111-1111-4111-8111-111111111111'
T='aaaaaaa.bbbbbbb.ccccccc'
D=b'local fixture'
class Tests(unittest.TestCase):
    def setUp(self):
        self.a,self.b=socket.socketpair()
        self.a.settimeout(2);self.b.settimeout(2)
        self.calls=[];self.bad=False
        self.thread=None
    def tearDown(self):
        self.a.close();self.b.close()
        if self.thread:self.thread.join(2)
    def authorize(self,e,t):
        self.calls.append((e,t))
        if t!=T:raise Denied(403)
        return {'size':len(D),'sha256':hashlib.sha256(D).hexdigest(),'mime':'video/mp4'}
    def read(self,ref):return b'X'*len(D) if self.bad else D
    def start(self,uid=None):
        def worker():
            try:serve_one(self.b,os.getuid() if uid is None else uid,self.authorize,self.read)
            except (OSError,EOFError):pass
            finally:self.b.close()
        self.thread=threading.Thread(target=worker,daemon=True);self.thread.start()
    def test_valid(self):
        self.start()
        r=request_on(self.a,E,T,os.getuid())
        self.assertEqual((r['mime'],r['size'],read_reply(r)),('video/mp4',len(D),D))
        self.assertEqual(self.calls,[(E,T)])
    def test_wrong_peer(self):
        self.start(os.getuid()+1)
        self.assertEqual(recv_header(self.a),{'status':403})
        self.assertEqual(self.calls,[])
    def test_wrong_broker(self):
        with self.assertRaises(Denied) as e:request_on(self.a,E,T,os.getuid()+1)
        self.assertEqual(e.exception.status,503)
    def test_no_paths(self):
        self.start()
        send_header(self.a,{'evidence_id':E,'token':T,'path':'/etc/shadow'})
        self.assertEqual(recv_header(self.a),{'status':400})
        self.assertEqual(self.calls,[])
    def test_invalid_token(self):
        self.start()
        send_header(self.a,{'evidence_id':E,'token':'invalid'})
        self.assertEqual(recv_header(self.a),{'status':401})
        self.assertEqual(self.calls,[])
    def test_denial(self):
        self.start()
        with self.assertRaises(Denied) as e:request_on(self.a,E,'ddddddd.eeeeeee.fffffff',os.getuid())
        self.assertEqual(e.exception.status,403)
    def test_corruption(self):
        self.bad=True;self.start()
        with self.assertRaises(Denied) as e:request_on(self.a,E,T,os.getuid())
        self.assertEqual(e.exception.status,503)
    def test_oversized_frame(self):
        self.start()
        self.a.sendall(struct.pack('!I',20000))
        self.assertEqual(recv_header(self.a),{'status':400})
        self.assertEqual(self.calls,[])
    def test_short_frame(self):
        self.a.sendall(b'ab');self.a.shutdown(socket.SHUT_WR)
        with self.assertRaises(EOFError):recv_exact(self.b,3)
if __name__=='__main__':unittest.main(verbosity=2)
