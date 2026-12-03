"""Bounded upload HTTP handler for loopback staging.
No public listener is started by this module. Use a non-root frontend and a
peer-checked broker for real storage; the injected save callback is the trust boundary.
"""
import hashlib
import hmac
import json
import socket
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from local_upload_grant import verify_grant,HEX,MAX
from local_capacity import UPLOAD_DEADLINE
from local_upload_receipt import sign_receipt

PATH='/v1/uploads'
class Rejected(Exception):
    def __init__(self,status):self.status=status

def make_upload_handler(grant_key,receipt_key,save,origins=(),clock=time.time):
    if not isinstance(grant_key,str) or not HEX.fullmatch(grant_key) or not isinstance(receipt_key,str) or not HEX.fullmatch(receipt_key) or hmac.compare_digest(grant_key,receipt_key):
        raise ValueError('distinct valid upload and receipt keys required')
    # Direct adapter is for isolated tests only. Production HTTP holds neither key.
    @contextmanager
    def begin(grant):
        try: claims=verify_grant(grant,grant_key,int(clock()))
        except ValueError: raise Rejected(401) from None
        def finish(data):
            try: verify_grant(grant,grant_key,int(clock()))
            except ValueError: raise Rejected(401) from None
            stored=save(grant,data)
            return {'receipt':sign_receipt(claims,stored,receipt_key,int(clock())),
                    'upload_id':claims['upload_id'],'evidence_id':claims['resource_id']}
        yield {'size':claims['size'],'sha256':claims['sha256']},finish
    return make_split_handler(begin,origins)

def make_split_handler(begin,origins=()):
    """HTTP boundary accepts an opaque grant, broker verifies and signs all receipts."""
    origins=frozenset(origins)
    class Handler(BaseHTTPRequestHandler):
        server_version='CreaLabUpload'
        sys_version=''
        protocol_version='HTTP/1.0'
        def log_message(self,*args):pass
        def log_error(self,*args):pass
        def reply(self,status,data=None):
            body=b'' if data is None else json.dumps(data,separators=(',',':')).encode()
            self.send_response(status)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','private, no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Connection','close')
            origin=self.headers.get('Origin')
            if origin in origins:
                self.send_header('Access-Control-Allow-Origin',origin)
                self.send_header('Vary','Origin')
                self.send_header('Access-Control-Allow-Methods','POST, OPTIONS')
                self.send_header('Access-Control-Allow-Headers','Authorization, Content-Type')
            self.end_headers()
            if body:self.wfile.write(body)
        def do_OPTIONS(self):
            if self.path!=PATH:return self.reply(404)
            if self.headers.get('Origin') not in origins:return self.reply(403)
            if self.headers.get('Access-Control-Request-Method')!='POST':return self.reply(405)
            requested={x.strip().lower() for x in self.headers.get('Access-Control-Request-Headers','').split(',') if x.strip()}
            if requested-{'authorization','content-type'}:return self.reply(403)
            self.reply(204)
        def do_GET(self):self.reply(405)
        do_PUT=do_PATCH=do_DELETE=do_GET
        def do_POST(self):
            if self.path!=PATH:return self.reply(404)
            if self.headers.get('Origin') is not None and self.headers.get('Origin') not in origins:return self.reply(403)
            try:
                auth=self.headers.get_all('Authorization',[])
                if len(auth)!=1 or not auth[0].startswith('Bearer '):raise Rejected(401)
                grant=auth[0][7:]
                if not 50<=len(grant)<=4096:raise Rejected(401)
                if self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Content-Encoding'):raise Rejected(400)
                lengths=self.headers.get_all('Content-Length',[])
                if len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0])>8:raise Rejected(411)
                size=int(lengths[0])
                if not 0<size<=MAX:raise Rejected(413)
                if self.headers.get_all('Content-Type',[])!=['application/octet-stream']:raise Rejected(415)
                with begin(grant) as (claims,finish):
                    if size!=claims['size']:raise Rejected(400)
                    deadline=time.monotonic()+UPLOAD_DEADLINE
                    data=bytearray()
                    while len(data)<size:
                        remaining=deadline-time.monotonic()
                        if remaining<=0:raise Rejected(408)
                        self.connection.settimeout(min(5,remaining))
                        chunk=self.rfile.read1(min(65536,size-len(data)))
                        if not chunk:raise Rejected(400)
                        data.extend(chunk)
                    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(),claims['sha256']):raise Rejected(422)
                    self.connection.settimeout(10)
                    result=finish(bytes(data))
                self.reply(200,result)
            except Rejected as e:self.reply(e.status,{'error':'upload rejected'})
            except (TimeoutError,socket.timeout):self.reply(408,{'error':'upload timeout'})
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception:self.reply(503,{'error':'storage unavailable'})
    return Handler
