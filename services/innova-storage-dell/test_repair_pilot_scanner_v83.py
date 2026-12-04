import ipaddress,unittest
from repair_pilot_scanner_v83 import choose_scanner,RepairCheck
class Tests(unittest.TestCase):
    def select(self,entries,available=None):
        nets={str(i):{'IPAddress':ip,'IPPrefixLen':prefix} for i,(ip,prefix) in enumerate(entries)}
        return choose_scanner(ipaddress.IPv4Address('172.19.0.7'),nets,lambda ip: available is None or ip in available,lambda _:None)
    def test_prefer_original_subnet(self):
        self.assertEqual(self.select([('172.19.0.8',16),('172.22.0.9',16)]),'172.19.0.8')
    def test_unique_other_subnet(self):
        self.assertEqual(self.select([('172.22.0.9',16)]),'172.22.0.9')
    def test_ambiguous_other_subnet(self):
        with self.assertRaises(RepairCheck):self.select([('172.20.0.8',16),('172.22.0.9',16)])
    def test_ambiguous_original_subnet(self):
        with self.assertRaises(RepairCheck):self.select([('172.19.0.8',16),('172.19.0.9',16)])
    def test_unreachable(self):
        with self.assertRaises(RepairCheck):self.select([('172.19.0.8',16)],[])
    def test_unreachable_preferred(self):
        self.assertEqual(self.select([('172.19.0.8',16),('172.22.0.9',16)],['172.22.0.9']),'172.22.0.9')
    def test_invalid_prefix(self):
        with self.assertRaises(RepairCheck):self.select([('172.19.0.8',0)])
    def test_duplicate_endpoint(self):
        self.assertEqual(self.select([('172.19.0.8',16),('172.19.0.8',16)]),'172.19.0.8')
if __name__=='__main__':unittest.main()
