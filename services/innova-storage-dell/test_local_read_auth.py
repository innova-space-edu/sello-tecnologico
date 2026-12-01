import unittest
from local_read_auth import authorize,Denied,media_type
E='11111111-1111-4111-8111-111111111111'
U='22222222-2222-4222-8222-222222222222'
OTHER='33333333-3333-4333-8333-333333333333'
TOKEN='aaaaaaa.bbbbbbb.ccccccc'
PUB='sb_publishable_fixture'
SECRET='sb_secret_fixture'
class Tests(unittest.TestCase):
    def setUp(self):
        self.user={'id':U}
        self.profile={'role':'estudiante','blocked':False}
        self.row={'id':E,'project_id':OTHER,'created_by':U,'file_url':'legacy','file_size':100,'file_type':'video/mp4'}
        self.reg={'evidence_id':E,'project_id':OTHER,'created_by':U,'legacy_url':'legacy','size_bytes':100,'mime_type':'video/mp4','enabled':True,'source_key':'u/a.mp4','sha256':'a'*64}
        self.calls=[]
    def fetch(self,path,headers,query=None):
        self.calls.append(path)
        if path.endswith('registry'):
            self.assertEqual(headers,{'apikey':SECRET,'Accept':'application/json'})
            return [self.reg]
        self.assertEqual(headers['Authorization'],'Bearer '+TOKEN)
        self.assertEqual(headers['apikey'],PUB)
        if path.endswith('/user'):return self.user
        if path.endswith('/profiles'):return [self.profile]
        if path.endswith('/evidences'):return [self.row] if self.row else []
        raise AssertionError(path)
    def auth(self,token=TOKEN,id=E):return authorize(id,token,PUB,SECRET,self.fetch)
    def denied(self,status,**kwargs):
        with self.assertRaises(Denied) as ctx:self.auth(**kwargs)
        self.assertEqual(ctx.exception.status,status)
    def test_owner(self):
        self.assertEqual(self.auth()['key'],'u/a.mp4')
        self.assertEqual(len(self.calls),4)
    def test_admin(self):
        self.profile['role']='admin';self.row['created_by']=OTHER;self.reg['created_by']=OTHER
        self.assertEqual(self.auth()['size'],100)
    def test_nonowner(self):
        self.row['created_by']=OTHER;self.denied(404)
        self.assertFalse(any(p.endswith('registry') for p in self.calls))
    def test_blocked(self):
        self.profile['blocked']=True;self.denied(403)
    def test_no_profile_block_state(self):
        del self.profile['blocked'];self.denied(403)
    def test_missing_rls(self):
        self.row=None;self.denied(404)
    def test_malformed_jwt(self):
        self.denied(401,token='invalid');self.assertFalse(self.calls)
    def test_malformed_id(self):self.denied(404,id='../a')
    def test_disabled(self):
        self.reg['enabled']=False;self.denied(404)
    def test_mismatch(self):
        self.reg['legacy_url']='changed';self.denied(404)
    def test_path_traversal(self):
        self.reg['source_key']='../../file';self.denied(404)
    def test_size_limit(self):
        self.reg['size_bytes']=self.row['file_size']=100000001;self.denied(404)
    def test_bad_digest(self):
        self.reg['sha256']='invalid';self.denied(404)
    def test_types(self):
        self.assertEqual(media_type('text/html'),'application/octet-stream')
        self.assertEqual(media_type('image/svg+xml'),'application/octet-stream')
        self.assertEqual(media_type('video/mp4'),'video/mp4')
if __name__=='__main__':unittest.main(verbosity=2)
