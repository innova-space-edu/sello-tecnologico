import unittest,base64,json,hmac
from local_read_capability import verify_read_grant,authorize_signed_read
from local_read_auth import Denied
import test_local_read_v1 as fixtures
from test_local_read_v1 import E,U,A,V,TOKEN,PUB,SECRET

KEY='a'*64
NOW=1800000000
def sign(**overrides):
    claim=dict(v=1,aud='crealab-dell-read',viewer_id=U,evidence_id=E,upload_id=A,iat=NOW,exp=NOW+60)
    claim.update(overrides)
    b=lambda x:base64.urlsafe_b64encode(x).rstrip(b'=').decode()
    p=b(json.dumps(claim,separators=(',',':')).encode())
    return p+'.'+b(hmac.digest(bytes.fromhex(KEY),('crealab-read-v1.'+p).encode(),'sha256'))
class CapabilityTests(unittest.TestCase):
    def test_valid(self):self.assertEqual(verify_read_grant(sign(),KEY,NOW)['viewer_id'],U)
    def test_expired(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(),KEY,NOW+60)
    def test_future(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(),KEY,NOW-6)
    def test_tamper(self):
        with self.assertRaises(ValueError):verify_read_grant(sign()+'!',KEY,NOW)
    def test_wrong_key(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(),'b'*64,NOW)
    def test_wrong_audience(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(aud='crealab-dell-upload'),KEY,NOW)
    def test_extra(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(extra=True),KEY,NOW)
    def test_wrong_ttl(self):
        with self.assertRaises(ValueError):verify_read_grant(sign(exp=NOW+300),KEY,NOW)

# Reuse existing fixtures without inheriting the entire test suite.
class BindingTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.Tests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
    def auth(self,grant=None,token=TOKEN,evidence=E):
        return authorize_signed_read(evidence,token,grant or sign(),KEY,PUB,SECRET,self.fixture.fetch,NOW)
    def test_authorized(self):self.assertEqual(self.auth()['upload_id'],A)
    def test_wrong_viewer(self):
        with self.assertRaises(Denied):self.auth(sign(viewer_id=V))
        self.assertEqual(len(self.fixture.calls),2)
    def test_wrong_upload(self):
        with self.assertRaises(Denied):self.auth(sign(upload_id=V))
    def test_wrong_evidence(self):
        with self.assertRaises(Denied):self.auth(sign(evidence_id=V))
        self.assertFalse(self.fixture.calls)
    def test_wrong_jwt(self):
        with self.assertRaises(Denied):self.auth(token='bad')
    def test_blocked(self):
        self.fixture.profile['blocked']=True
        with self.assertRaises(Denied):self.auth()
    def test_missing_rls(self):
        self.fixture.row=None
        with self.assertRaises(Denied):self.auth()
if __name__=='__main__':unittest.main(verbosity=2)
