import tempfile,unittest
from pathlib import Path
from local_read_auth import Denied
from local_read_v1 import authorize_v1,read_v1,PREFIX
from local_durable_store import DurableStore

E='11111111-1111-4111-8111-111111111111'
U='22222222-2222-4222-8222-222222222222'
P='33333333-3333-4333-8333-333333333333'
A='44444444-4444-4444-8444-444444444444'
V='55555555-5555-4555-8555-555555555555'
TOKEN='aaaaaaa.bbbbbbb.ccccccc'
PUB='sb_publishable_fixture'
SECRET='sb_secret_fixture'
DATA=b'new Dell evidence'
def enc(b):return b'fixture:'+b[::-1]
def dec(b,n):
    if not b.startswith(b'fixture:') or len(b)-8>n:raise RuntimeError('fixture failure')
    return b[8:][::-1]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        (root/'CREALAB_STORAGE').mkdir();(root/'CREALAB_BACKUP').mkdir()
        self.store=DurableStore(root,enc,dec,lambda _:True,require_mount=False)
        m=self.store.put(A,U,E,'evidencias','a.txt','text/plain',DATA)
        self.user={'id':U}
        self.profile={'role':'estudiante','blocked':False}
        self.row={'id':E,'project_id':P,'created_by':U,'file_url':PREFIX+E+'/'+A,
            'file_name':'a.txt','file_size':len(DATA),'file_type':'text/plain'}
        self.entry={'upload_id':A,'evidence_id':E,'project_id':P,'actor_id':U,
            'filename':'a.txt','size_bytes':len(DATA),'mime_type':'text/plain',
            'sha256':m['sha256'],'encrypted_sha256':m['encrypted_sha256']}
        self.calls=[]
        self.consent=lambda user,token:True
    def fetch(self,path,headers,query=None):
        self.calls.append(path)
        if path.endswith('/innova_dell_evidence_uploads'):
            self.assertEqual(headers,{'apikey':SECRET,'Accept':'application/json'})
            self.assertEqual(query['upload_id'],'eq.'+A)
            return [self.entry] if self.entry else []
        self.assertEqual(headers['Authorization'],'Bearer '+TOKEN)
        self.assertEqual(headers['apikey'],PUB)
        if path.endswith('/user'):return self.user
        if path.endswith('/profiles'):return [self.profile]
        if path.endswith('/evidences'):return [self.row] if self.row else []
        raise AssertionError(path)
    def auth(self,token=TOKEN,id=E):
        return authorize_v1(id,token,PUB,SECRET,self.consent,self.fetch)
    def denied(self,status,**kwargs):
        with self.assertRaises(Denied) as ctx:self.auth(**kwargs)
        self.assertEqual(ctx.exception.status,status)
    def test_owner_roundtrip(self):
        ref=self.auth()
        self.assertEqual(read_v1(ref,self.store),DATA)
        self.assertEqual(len(self.calls),4)
    def test_admin_reads_original_actor(self):
        self.user={'id':V};self.profile['role']='admin'
        self.assertEqual(read_v1(self.auth(),self.store),DATA)
    def test_nonowner(self):
        self.user={'id':V};self.denied(404)
        self.assertEqual(len(self.calls),3)
    def test_blocked(self):
        self.profile['blocked']=True;self.denied(403)
        self.assertEqual(len(self.calls),2)
    def test_missing_consent(self):
        self.consent=lambda *_:None;self.denied(403)
        self.assertEqual(len(self.calls),2)
    def test_consent_unavailable(self):
        def bad(*_):raise TimeoutError()
        self.consent=bad;self.denied(503)
    def test_rls_missing(self):
        self.row=None;self.denied(404)
        self.assertEqual(len(self.calls),3)
    def test_invalid_token(self):
        self.denied(401,token='bad');self.assertFalse(self.calls)
    def test_invalid_id(self):
        self.denied(404,id='../bad');self.assertFalse(self.calls)
    def test_legacy_never_fallback(self):
        self.row['file_url']='https://legacy.example/a';self.denied(404)
        self.assertEqual(len(self.calls),3)
    def test_path_confusion(self):
        for value in (PREFIX+V+'/'+A,PREFIX+E+'/'+A+'?x',PREFIX+E+'/../'+A):
            self.row['file_url']=value;self.denied(404)
    def test_missing_ledger(self):
        self.entry=None;self.denied(404)
    def test_ledger_mismatch(self):
        for key,value in [('project_id',V),('actor_id',V),('evidence_id',V),('upload_id',V),('filename','b.txt'),('mime_type','image/png'),('size_bytes',42)]:
            with self.subTest(key=key):
                previous=self.entry[key];self.entry[key]=value
                self.denied(404);self.entry[key]=previous
    def test_invalid_digests(self):
        for key in ('sha256','encrypted_sha256'):
            previous=self.entry[key];self.entry[key]='bad'
            self.denied(404);self.entry[key]=previous
    def test_valid_but_wrong_cipher_digest(self):
        self.entry['encrypted_sha256']='a'*64
        with self.assertRaises(LookupError):read_v1(self.auth(),self.store)
    def test_valid_but_wrong_metadata(self):
        self.entry['filename']=self.row['file_name']='other.txt'
        with self.assertRaises(LookupError):read_v1(self.auth(),self.store)
    def test_corrupt_disk_object(self):
        ref=self.auth()
        (self.store.active/'objects'/(ref['sha256']+'.gpg')).write_bytes(b'broken')
        with self.assertRaises(RuntimeError):read_v1(ref,self.store)
    def test_deleted_evidence_never_served(self):
        self.row=None;self.denied(404)
    def test_wrong_actor_on_disk(self):
        self.row['created_by']=self.entry['actor_id']=V
        self.user={'id':V}
        with self.assertRaises(LookupError):read_v1(self.auth(),self.store)
    def test_limit(self):
        self.entry['size_bytes']=self.row['file_size']=1048577
        self.denied(404)
if __name__=='__main__':unittest.main(verbosity=2)
