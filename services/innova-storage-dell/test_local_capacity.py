import os, subprocess, sys, unittest
from pathlib import Path
class CapacityTests(unittest.TestCase):
    def test_matrix(self):
        for setting,expected,deadline in (('',1048576,30),('50',52428800,240),('51',1048576,30),('10',1048576,30),('bad',1048576,30)):
            env={**os.environ,'INNOVA_DELL_CAPACITY_MIB':setting}
            code='from local_capacity import LIMIT,UPLOAD_DEADLINE; from local_upload_grant import MAX; from local_read_v1 import MAX as READ; from local_write_adapters import SMOKE_MAX; from local_clamd_stream import MAX as SCAN; from local_upload_http import MAX as HTTP; from local_upload_broker import MAX as BROKER; assert LIMIT==MAX==READ==SMOKE_MAX==SCAN==HTTP==BROKER=='+str(expected)+'; assert UPLOAD_DEADLINE=='+str(deadline)
            subprocess.run([sys.executable,'-B','-c',code],cwd=Path(__file__).parent,env=env,check=True)
if __name__=='__main__':unittest.main()
