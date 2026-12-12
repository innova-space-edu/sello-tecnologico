import socket,struct,threading,unittest,time
from unittest.mock import patch
from local_clamd_stream import ClamdScanner
from local_broker import recv_exact
class Tests(unittest.TestCase):
    def scanner(self,response,expected=b'fixture',ping=False,delay=0):
        client,server=socket.socketpair()
        failure=[]
        def worker():
            try:
                with server:
                    if ping:self.assertEqual(recv_exact(server,6),b'zPING\0')
                    else:
                        self.assertEqual(recv_exact(server,10),b'zINSTREAM\0')
                        data=bytearray()
                        while True:
                            size=struct.unpack('!I',recv_exact(server,4))[0]
                            if not size:break
                            data.extend(recv_exact(server,size))
                        self.assertEqual(data,expected)
                    if delay:time.sleep(delay)
                    server.sendall(response)
            except Exception as e:failure.append(e)
        t=threading.Thread(target=worker);t.start()
        try:
            with patch('local_clamd_stream.socket.create_connection',return_value=client):
                s=ClamdScanner('172.20.0.10')
                return s.ping() if ping else s.scan(expected)
        finally:
            client.close();t.join(2)
            if failure:raise failure[0]
    def test_ping(self):self.assertTrue(self.scanner(b'PONG\0',ping=True))
    def test_clean(self):self.assertEqual(self.scanner(b'stream: OK\0'),'clean')
    def test_infected(self):self.assertEqual(self.scanner(b'stream: Eicar-Signature FOUND\0'),'infected')
    def test_limit_error(self):self.assertEqual(self.scanner(b'INSTREAM size limit exceeded. ERROR\0'),'error')
    def test_missing_terminator(self):
        with self.assertRaises(RuntimeError):self.scanner(b'stream: OK')
    def test_extra_response(self):
        with self.assertRaises(RuntimeError):self.scanner(b'stream: OK\0extra')
    def test_multiple_chunks(self):self.assertEqual(self.scanner(b'stream: OK\0',b'a'*1048576),'clean')
    def test_forbidden_destinations(self):
        for ip in ('8.8.8.8','127.0.0.1','0.0.0.0','169.254.169.254','224.0.0.1'):
            with self.assertRaises(ValueError):ClamdScanner(ip)
    def test_large_delayed_verdict(self):
        with patch('local_clamd_stream.MAX',50*1048576):
            self.assertEqual(self.scanner(b'stream: OK\0',delay=5.2),'clean')
    def test_timeout_stage(self):
        with patch('local_clamd_stream.socket.create_connection',side_effect=TimeoutError):
            from local_clamd_stream import ScanTimeout
            with self.assertRaises(ScanTimeout) as ctx:ClamdScanner('172.20.0.10').scan(b'x')
            self.assertEqual(ctx.exception.stage,'connect')
    def test_size_limit(self):
        with self.assertRaises(ValueError):ClamdScanner('172.20.0.10').scan(b'x'*1048577)
if __name__=='__main__':unittest.main(verbosity=2)
