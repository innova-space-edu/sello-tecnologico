import hashlib, tempfile, unittest
from pathlib import Path
from local_catalog import build_index, resolve, PROJECT
data=b'test-video'
sha=hashlib.sha256(data).hexdigest()
enc=hashlib.sha256(b'encrypted').hexdigest()
row=dict(source='supabase',bucket='evidencias',path='user/video.mp4',sha256=sha,encrypted_sha256=enc,size=len(data))
def catalog(*rows): return dict(project=PROJECT,objects=list(rows))
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.obj=self.root/(sha+'.gpg')
        self.obj.write_bytes(b'encrypted')
        self.index=build_index(catalog(row))
    def tearDown(self): self.temp.cleanup()
    def read(self,key='user/video.mp4',expected=sha,size=len(data),decrypt=lambda p,n:data):
        return resolve(self.index,'evidencias',key,expected,size,self.root,digest,decrypt)
    def test_matching(self): self.assertEqual(self.read(),data)
    def test_mirror(self):
        r=dict(row,source='r2',bucket='innova-crealab',path='evidencias/user/video.mp4')
        self.assertEqual(len(build_index(catalog(row,r))),1)
    def test_conflict(self):
        r=dict(row,source='r2',bucket='innova-crealab',path='evidencias/user/video.mp4',sha256='b'*64)
        with self.assertRaises(ValueError): build_index(catalog(row,r))
    def test_wrong_project(self):
        with self.assertRaises(ValueError): build_index(dict(project='other',objects=[row]))
    def test_traversal(self):
        for path in ('../x','/x','x//y','x/./y','x\\y','x\n'):
            with self.subTest(path=path):
                with self.assertRaises(ValueError): self.read(key=path)
    def test_wrong_sha(self):
        with self.assertRaises(LookupError): self.read(expected='f'*64)
    def test_wrong_size(self):
        with self.assertRaises(LookupError): self.read(size=1)
    def test_missing(self):
        with self.assertRaises(LookupError): self.read(key='user/other.mp4')
    def test_corrupt_cipher(self):
        self.obj.write_bytes(b'changed')
        with self.assertRaises(RuntimeError): self.read()
    def test_corrupt_plain(self):
        with self.assertRaises(RuntimeError): self.read(decrypt=lambda p,n:b'X'*n)
    def test_symlink(self):
        self.obj.unlink()
        other=self.root/'other'
        other.write_bytes(b'encrypted')
        self.obj.symlink_to(other)
        with self.assertRaises(RuntimeError): self.read()
    def test_limit(self):
        with self.assertRaises(ValueError): self.read(size=100000001)
if __name__=='__main__': unittest.main(verbosity=2)
