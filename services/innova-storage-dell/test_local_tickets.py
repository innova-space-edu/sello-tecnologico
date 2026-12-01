import unittest
from local_tickets import TicketStore
from local_read_auth import Denied
E='11111111-1111-4111-8111-111111111111'
OTHER='22222222-2222-4222-8222-222222222222'
JWT='aaaaaaa.bbbbbbb.ccccccc'
class Tests(unittest.TestCase):
    def setUp(self):
        self.now=10;self.store=TicketStore(ttl=5,limit=2,per_session=1,clock=lambda:self.now)
    def test_scope(self):
        cap=self.store.issue(E,JWT)
        self.assertNotIn(JWT,cap)
        self.assertEqual(self.store.redeem(E,cap),JWT)
        with self.assertRaises(Denied):self.store.redeem(OTHER,cap)
    def test_expiry(self):
        cap=self.store.issue(E,JWT);self.now+=5
        with self.assertRaises(Denied):self.store.redeem(E,cap)
        self.assertEqual(len(self.store.entries),0)
    def test_limit(self):
        self.store.issue(E,JWT)
        with self.assertRaises(Denied) as e:self.store.issue(OTHER,JWT)
        self.assertEqual(e.exception.status,429)
    def test_unknown(self):
        with self.assertRaises(Denied):self.store.redeem(E,'a'*43)
    def test_malformed(self):
        with self.assertRaises(Denied):self.store.issue(E,'bad')
        with self.assertRaises(Denied):self.store.redeem(E,'../path')
    def test_global_limit(self):
        self.store.issue(E,JWT);self.store.issue(E,'ddddddd.eeeeeee.fffffff')
        with self.assertRaises(Denied):self.store.issue(E,'ggggggg.hhhhhhh.iiiiiii')
    def test_reuse_for_ranges(self):
        cap=self.store.issue(E,JWT)
        for _ in range(3):self.assertEqual(self.store.redeem(E,cap),JWT)
if __name__=='__main__':unittest.main(verbosity=2)
