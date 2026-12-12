"""Private ClamAV INSTREAM adapter; staging only, bounded by the explicit capacity gate.
Uses a fixed private container IP supplied by the trusted host operator.
No Docker socket, command execution, public listener or user-controlled destination.
"""
import ipaddress
import socket
import struct
import time
from local_upload_grant import MAX

class ScanTimeout(TimeoutError):
    def __init__(self,stage):
        self.stage=stage
        super().__init__('ClamAV timeout: '+stage)

class ClamdScanner:
    def __init__(self,host,port=3310):
        ip=ipaddress.IPv4Address(host)
        if not ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError('private container IPv4 required')
        if port!=3310:raise ValueError('fixed clamd port required')
        self.address=(str(ip),port)
    def response(self,conn,deadline,idle_timeout=5):
        result=bytearray()
        while len(result)<4096:
            left=deadline-time.monotonic()
            if left<=0:raise TimeoutError()
            conn.settimeout(min(idle_timeout,left))
            chunk=conn.recv(min(1024,4096-len(result)))
            if not chunk:raise RuntimeError('incomplete scanner response')
            result.extend(chunk)
            if b'\0' in result:
                if result.count(b'\0')!=1 or not result.endswith(b'\0'):raise RuntimeError('invalid scanner response')
                return bytes(result[:-1])
        raise RuntimeError('scanner response too large')
    def ping(self):
        with socket.create_connection(self.address,timeout=5) as conn:
            conn.sendall(b'zPING\0')
            return self.response(conn,time.monotonic()+5)==b'PONG'
    def scan(self,data):
        if not isinstance(data,bytes) or not 0<len(data)<=MAX:raise ValueError('invalid staging size')
        # 1 MiB behavior is unchanged; enlarged candidate uses bounded waits.
        large=MAX>1048576
        deadline=time.monotonic()+(150 if large else 45)
        stage='connect'
        try:
            with socket.create_connection(self.address,timeout=5) as conn:
                stage='send'
                conn.sendall(b'zINSTREAM\0')
                for offset in range(0,len(data),65536):
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise TimeoutError()
                    conn.settimeout(min(15 if large else 5,remaining))
                    chunk=data[offset:offset+65536]
                    conn.sendall(struct.pack('!I',len(chunk))+chunk)
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError()
                conn.settimeout(min(15 if large else 5,remaining))
                conn.sendall(struct.pack('!I',0))
                stage='verdict'
                result=self.response(conn,deadline,90 if large else 5)
        except TimeoutError as exc:
            raise ScanTimeout(stage) from exc
        if result==b'stream: OK':return 'clean'
        if result.startswith(b'stream: ') and result.endswith(b' FOUND') and b'\n' not in result and b'\r' not in result:return 'infected'
        return 'error'
    def clean(self,data):return self.scan(data)=='clean'
