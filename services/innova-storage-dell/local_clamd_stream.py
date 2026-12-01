"""Private ClamAV INSTREAM adapter; staging only, bounded at 1 MiB.
Uses a fixed private container IP supplied by the trusted host operator.
No Docker socket, command execution, public listener or user-controlled destination.
"""
import ipaddress
import socket
import struct
import time
from local_upload_grant import MAX

class ClamdScanner:
    def __init__(self,host,port=3310):
        ip=ipaddress.IPv4Address(host)
        if not ip.is_private or ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError('private container IPv4 required')
        if port!=3310:raise ValueError('fixed clamd port required')
        self.address=(str(ip),port)
    def response(self,conn,deadline):
        result=bytearray()
        while len(result)<4096:
            left=deadline-time.monotonic()
            if left<=0:raise TimeoutError()
            conn.settimeout(min(5,left))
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
        deadline=time.monotonic()+45
        with socket.create_connection(self.address,timeout=5) as conn:
            conn.sendall(b'zINSTREAM\0')
            for offset in range(0,len(data),65536):
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError()
                conn.settimeout(min(5,remaining))
                chunk=data[offset:offset+65536]
                conn.sendall(struct.pack('!I',len(chunk))+chunk)
            conn.sendall(struct.pack('!I',0))
            result=self.response(conn,deadline)
        if result==b'stream: OK':return 'clean'
        if result.startswith(b'stream: ') and result.endswith(b' FOUND') and b'\n' not in result and b'\r' not in result:return 'infected'
        return 'error'
    def clean(self,data):return self.scan(data)=='clean'
