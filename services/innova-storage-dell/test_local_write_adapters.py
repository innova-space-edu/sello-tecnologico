import os,tempfile,unittest,subprocess
from pathlib import Path
from local_write_adapters import GPGAdapter,classify_scan,scan_result,SMOKE_MAX
from unittest.mock import patch
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.home=self.root/'gnupg';self.home.mkdir(mode=0o700)
        self.passfile=self.root/'pass';self.passfile.write_bytes(b'fixture-password-not-for-production');self.passfile.chmod(0o600)
    def tearDown(self):self.tmp.cleanup()
    def test_gpg_real(self):
        if not Path('/usr/bin/gpg').is_file():self.skipTest('GPG missing in isolated environment')
        adapter=GPGAdapter(self.home,self.passfile)
        data=b'crealab synthetic fixture'
        cipher=adapter.encrypt(data)
        self.assertNotEqual(cipher,data);self.assertEqual(adapter.decrypt(cipher,len(data)),data)
        with self.assertRaises(RuntimeError):adapter.decrypt(cipher,1)
        damaged=bytearray(cipher);damaged[-1]^=1
        with self.assertRaises(RuntimeError):adapter.decrypt(bytes(damaged),len(data))
    def test_insecure_passfile(self):
        self.passfile.chmod(0o644)
        with self.assertRaises(RuntimeError):GPGAdapter(self.home,self.passfile)
    def test_clean(self):
        self.assertEqual(classify_scan(subprocess.CompletedProcess([],0,b'stream: OK\n')),'clean')
    def test_infected(self):
        self.assertEqual(classify_scan(subprocess.CompletedProcess([],1,b'stream: Eicar-Signature FOUND\n')),'infected')
    def test_error(self):
        for status,output in [(2,b'stream: OK'),(0,b''),(0,b'stream: ERROR'),(0,b'stream: OK\nwarning'),(1,b'error')]:
            self.assertEqual(classify_scan(subprocess.CompletedProcess([],status,output)),'error')
    def test_size_limit(self):
        with self.assertRaises(ValueError):scan_result(b'x'*(SMOKE_MAX+1))
    def test_fixed_scanner(self):
        with patch('local_write_adapters.subprocess.run',return_value=subprocess.CompletedProcess([],0,b'stream: OK')) as run:
            self.assertEqual(scan_result(b'fixture'),'clean')
            self.assertEqual(run.call_args.args[0],('/usr/bin/docker','exec','-i','intranet-antivirus','clamdscan','--stream','--no-summary','-'))
            self.assertEqual(run.call_args.kwargs['input'],b'fixture')
if __name__=='__main__':unittest.main(verbosity=2)
