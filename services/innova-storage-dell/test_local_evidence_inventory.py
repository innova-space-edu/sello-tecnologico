import unittest
from audit_local_evidence_inventory import audit_rows,validate
from local_read_auth import BASE
E='11111111-1111-4111-8111-111111111111'
P='22222222-2222-4222-8222-222222222222'
U='33333333-3333-4333-8333-333333333333'
K=U+'/x.mp4'
H='a'*64
C='b'*64
URL=BASE+'/storage/v1/object/public/evidencias/'+K
class Tests(unittest.TestCase):
    def setUp(self):
        self.row=dict(id=E,project_id=P,created_by=U,file_url=URL,file_size=10,file_type='video/mp4')
        self.reg=dict(evidence_id=E,project_id=P,created_by=U,legacy_url=URL,size_bytes=10,mime_type='video/mp4',source_key=K,sha256=H,enabled=False)
        self.index={('evidencias',K):(H,10,C)}
        self.calls=[]
    def verify(self,*args):self.calls.append(args)
    def test_valid_disabled_registry(self):
        r=audit_rows([self.row],[self.reg],self.index,self.verify)
        self.assertEqual(r['verified'],1);self.assertEqual(r['unique_verified'],1)
        self.assertEqual(self.calls,[(K,H,10)])
    def test_metadata_changed(self):
        self.row['file_size']=11
        self.assertEqual(validate(self.row,self.reg,self.index)[0],'metadata_mismatch')
    def test_missing_registry(self):
        self.assertEqual(validate(self.row,None,self.index)[0],'unregistered')
    def test_wrong_cloud_host(self):
        self.row['file_url']=self.reg['legacy_url']='https://example.invalid/storage/v1/object/public/evidencias/'+K
        self.assertEqual(validate(self.row,self.reg,self.index)[0],'legacy_url_mismatch')
    def test_catalog_missing(self):
        self.assertEqual(validate(self.row,self.reg,{})[0],'catalog_mismatch')
    def test_integrity_failure(self):
        def fail(*_):raise RuntimeError()
        r=audit_rows([self.row],[self.reg],self.index,fail)
        self.assertEqual(r['integrity_failed'],1);self.assertEqual(r.get('verified',0),0)
    def test_orphan(self):
        r=audit_rows([], [self.reg],self.index,self.verify)
        self.assertEqual(r['orphan_registry'],1)
if __name__=='__main__':unittest.main(verbosity=2)
