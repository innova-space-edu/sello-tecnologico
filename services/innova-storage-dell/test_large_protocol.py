"""Synthetic 2 MiB HTTP/Unix and 50 MiB signed boundary tests.
Run with INNOVA_DELL_CAPACITY_MIB=50 in isolated runner. No real files or keys."""
import hashlib,http.client,json,threading,unittest
from pathlib import Path
from local_capacity import LARGE,LIMIT
from local_upload_grant import verify_grant
from local_http import BoundedServer
from local_upload_http import make_split_handler
from local_durable_store import DurableStore
import test_local_upload_http as upload
import test_local_upload_broker as broker
import test_local_signed_reader as reader
import test_local_read_v1 as rf

@unittest.skipUnless(LARGE,'explicit 50 MiB candidate required')
class LargeTests(unittest.TestCase):
    def test_grant_boundary(self):
        self.assertEqual(verify_grant(upload.grant(size=LIMIT),upload.K,1001)['size'],LIMIT)
        with self.assertRaises(ValueError):verify_grant(upload.grant(size=LIMIT+1),upload.K,1001)
    def test_upload_http_broker_2mib(self):
        f=broker.Tests();f.setUp()
        self.addCleanup(f.tearDown)
        data=b'x'*(2*1048576)
        digest=hashlib.sha256(data).hexdigest()
        grant=upload.grant(size=len(data),sha256=digest)
        s=BoundedServer(('127.0.0.1',0),make_split_handler(f.begin,[upload.ORIGIN]),connections=2)
        t=threading.Thread(target=s.serve_forever,kwargs={'poll_interval':.02},daemon=True);t.start()
        c=http.client.HTTPConnection(*s.server_address,timeout=15)
        try:
            c.request('POST','/v1/uploads',data,{'Authorization':'Bearer '+grant,'Content-Type':'application/octet-stream','Origin':upload.ORIGIN})
            r=c.getresponse();body=json.loads(r.read())
            self.assertEqual(r.status,200);self.assertEqual(body['upload_id'],upload.U)
            self.assertEqual(f.store.get(upload.U,upload.A,upload.E,'evidencias',digest),data)
            self.assertTrue((f.store.backup/'refs'/(upload.U+'.json.gpg')).is_file())
        finally:c.close();s.shutdown();s.server_close();t.join(2)
    def test_signed_read_2mib(self):
        f=reader.Tests();f.setUp()
        self.addCleanup(f.doCleanups);self.addCleanup(f.tearDown)
        root=Path(f.f.tmp.name)/'large';root.mkdir()
        for n in ('CREALAB_STORAGE','CREALAB_BACKUP'):(root/n).mkdir()
        f.f.store=DurableStore(root,rf.enc,rf.dec,lambda _:True,require_mount=False)
        data=b'y'*(2*1048576)
        meta=f.f.store.put(rf.A,rf.U,rf.E,'evidencias','a.txt','text/plain',data)
        f.f.row['file_size']=len(data)
        f.f.entry.update(size_bytes=len(data),sha256=meta['sha256'],encrypted_sha256=meta['encrypted_sha256'])
        status,_,body=f.req()
        self.assertEqual((status,body),(200,data))
        status,_,body=f.req({'Range':'bytes=1048576-1048607'})
        self.assertEqual((status,body),(206,data[1048576:1048608]))
        f.f.entry['size_bytes']=f.f.row['file_size']=LIMIT+1
        self.assertEqual(f.req()[0],404)
if __name__=='__main__':unittest.main(verbosity=2)
