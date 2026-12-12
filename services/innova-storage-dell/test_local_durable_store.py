import hashlib,tempfile,unittest
from pathlib import Path
from local_durable_store import DurableStore
U='11111111-1111-4111-8111-111111111111'
A='22222222-2222-4222-8222-222222222222'
R='33333333-3333-4333-8333-333333333333'
V='44444444-4444-4444-8444-444444444444'
D=b'test file'
# Synthetic reversible encoding only. Never use as real encryption.
def enc(b):return b'fixture:'+b[::-1]
def dec(b,n):
    if not b.startswith(b'fixture:') or len(b)-8>n:raise RuntimeError('fixture failure')
    return b[8:][::-1]
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        (self.root/'CREALAB_STORAGE').mkdir();(self.root/'CREALAB_BACKUP').mkdir()
        self.clean=True
        self.store=DurableStore(self.root,enc,dec,lambda _:self.clean,require_mount=False)
    def tearDown(self):self.tmp.cleanup()
    def put(self,uid=U,data=D,name='a.mp4',actor=A):
        return self.store.put(uid,actor,R,'evidencias',name,'video/mp4',data)
    def get(self,meta):
        return self.store.get(meta['upload_id'],A,R,'evidencias',meta['sha256'])
    def test_roundtrip_and_two_copies(self):
        m=self.put();self.assertEqual(self.get(m),D)
        for root in (self.store.active,self.store.backup):
            self.assertEqual(dec((root/'objects'/(m['sha256']+'.gpg')).read_bytes(),len(D)),D)
            self.assertTrue((root/'refs'/(U+'.json.gpg')).is_file())
    def test_idempotent(self):self.assertEqual(self.put(),self.put())
    def test_replacement_retains_old(self):
        m=self.put();n=self.put(V,b'new file')
        self.assertEqual(self.get(m),D);self.assertEqual(self.get(n),b'new file')
    def test_duplicate_content(self):
        self.put();self.put(V)
        self.assertEqual(len(list((self.store.active/'objects').glob('*.gpg'))),1)
        self.assertEqual(len(list((self.store.active/'refs').glob('*.gpg'))),2)
    def test_conflicting_id(self):
        m=self.put()
        with self.assertRaises(RuntimeError):self.put(data=b'changed')
        self.assertEqual(self.get(m),D)
    def test_scan_failure(self):
        self.clean=False
        with self.assertRaises(RuntimeError):self.put()
        self.assertEqual(list((self.store.active/'refs').glob('*')),[])
        self.assertEqual(list((self.store.backup/'objects').glob('*')),[])
    def test_scan_exception(self):
        def fail(_):raise TimeoutError()
        self.store.scan=fail
        with self.assertRaises(TimeoutError):self.put()
        self.assertEqual(list((self.store.active/'refs').glob('*')),[])
    def test_invalid_name(self):
        with self.assertRaises(ValueError):self.put(name='../x')
    def test_invalid_id(self):
        with self.assertRaises(ValueError):self.put(uid='../../x')
    def test_scope(self):
        m=self.put()
        with self.assertRaises(LookupError):self.store.get(U,V,R,'evidencias',m['sha256'])
    def test_corruption(self):
        m=self.put();(self.store.active/'objects'/(m['sha256']+'.gpg')).write_bytes(b'bad')
        with self.assertRaises(RuntimeError):self.get(m)
    def test_missing_mount(self):
        with self.assertRaises(RuntimeError):DurableStore(self.root,enc,dec,lambda _:True)
    def test_interrupted_backup_recovery(self):
        original=self.store.write_once
        def fail(path,data):
            if path.parent==self.store.active/'refs':raise OSError('fixture interrupted')
            return original(path,data)
        self.store.write_once=fail
        with self.assertRaises(OSError):self.put()
        self.assertFalse((self.store.active/'refs'/(U+'.json.gpg')).exists())
        self.assertTrue((self.store.backup/'refs'/(U+'.json.gpg')).exists())
        self.store.write_once=original
        self.assertEqual(self.get(self.put()),D)
    def test_no_plaintext_encryption(self):
        self.store.encrypt=lambda b:b
        with self.assertRaises(RuntimeError):self.put()
    def test_symlink(self):
        (self.store.active/'refs'/(U+'.json.gpg')).symlink_to('/etc/passwd')
        with self.assertRaises(OSError):self.put()
if __name__=='__main__':unittest.main(verbosity=2)
