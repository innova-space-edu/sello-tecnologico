import unittest
from local_read_auth import authorize,Denied,QUOTA_NINE
E=next(iter(QUOTA_NINE))
U='22222222-2222-4222-8222-222222222222'
AUTHOR='33333333-3333-4333-8333-333333333333'
PROJECT='44444444-4444-4444-8444-444444444444'
TOKEN='aaaaaaa.bbbbbbb.ccccccc'
PUB='sb_publishable_fixture'
SECRET='sb_secret_fixture'
class Tests(unittest.TestCase):
 def setUp(self):
    key,size,sha=QUOTA_NINE[E]
    self.profile={'role':'docente','blocked':False}
    self.row={'id':E,'project_id':PROJECT,'created_by':AUTHOR,'file_url':'legacy','file_size':size,'file_type':'video/mp4'}
    self.reg={'evidence_id':E,'project_id':PROJECT,'created_by':AUTHOR,'legacy_url':'legacy','size_bytes':size,'mime_type':'video/mp4','enabled':True,'source_key':key,'sha256':sha}
    self.archive={'source_table':'evidences','source_id':E,'owner_id':AUTHOR,'snapshot':dict(self.row)}
    self.uid=U
 def fetch(self,path,headers,query=None):
    if path.endswith('/user'):return {'id':self.uid}
    if path.endswith('/profiles'):return [self.profile]
    if path.endswith('/evidences'):
      assert headers.get('Authorization')=='Bearer '+TOKEN
      return [self.row] if self.row else []
    if path.endswith('registry'):
      assert headers.get('apikey')==SECRET
      return [self.reg]
    if path.endswith('portfolio_archive_items'):
      assert query['owner_id']=='eq.'+AUTHOR and query['source_id']=='eq.'+E
      if self.profile['role']!='admin':assert headers.get('Authorization')=='Bearer '+TOKEN
      return [self.archive] if self.archive else []
    raise AssertionError(path)
 def run_auth(self):return authorize(E,TOKEN,PUB,SECRET,self.fetch)
 def denied(self,status):
    with self.assertRaises(Denied) as x:self.run_auth()
    self.assertEqual(x.exception.status,status)
 def test_teacher_rls(self):self.assertEqual(self.run_auth()['sha256'],self.reg['sha256'])
 def test_collaborator_rls(self):
    self.profile['role']='estudiante';self.assertEqual(self.run_auth()['size'],self.reg['size_bytes'])
 def test_no_rls(self):self.row=None;self.denied(404)
 def test_blocked(self):self.profile['blocked']=True;self.denied(403)
 def test_disabled(self):self.reg['enabled']=False;self.denied(404)
 def test_registry_tamper(self):self.reg['sha256']='b'*64;self.denied(404)
 def test_archive_owner(self):self.row=None;self.uid=AUTHOR;self.assertEqual(self.run_auth()['size'],self.reg['size_bytes'])
 def test_archive_admin(self):self.row=None;self.profile['role']='admin';self.assertEqual(self.run_auth()['size'],self.reg['size_bytes'])
 def test_archive_wrong_owner(self):self.row=None;self.uid=AUTHOR;self.archive['owner_id']=U;self.denied(404)
 def test_archive_wrong_bytes(self):self.row=None;self.uid=AUTHOR;self.archive['snapshot']['file_size']=10;self.denied(404)
 def test_replacement_no_collaborator(self):self.row['file_url']='new';self.denied(404)
 def test_archive_replaced_snapshot(self):
    self.row=None;self.uid=AUTHOR;self.archive['snapshot']['file_url']='replacement';self.archive['snapshot']['file_size']=12
    self.assertEqual(self.run_auth()['sha256'],self.reg['sha256'])
 def test_missing_archive(self):self.row=None;self.uid=AUTHOR;self.archive=None;self.denied(404)
if __name__=='__main__':unittest.main(verbosity=2)
