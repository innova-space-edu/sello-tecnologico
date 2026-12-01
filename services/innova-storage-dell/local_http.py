"""Bounded HTTP reader for CreaLab; dependency-injected auth and disk I/O.
Staging only: bind loopback, no upload/delete, no public activation or secrets in URLs.
"""
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from local_read_auth import Denied, media_type, JWT

ROUTE=re.compile(r'/v1/evidences/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/content')
MAX=100_000_000

def parse_range(value,size):
    if value is None:return 0,size-1,200
    m=re.fullmatch(r'bytes=([0-9]{0,12})-([0-9]{0,12})',value)
    if not m or size<=0 or not any(m.groups()):raise ValueError('range')
    a,b=m.groups()
    if not a:
        n=int(b)
        if n<=0:raise ValueError('range')
        return max(0,size-n),size-1,206
    start=int(a);end=min(size-1,int(b)) if b else size-1
    if start>=size or end<start:raise ValueError('range')
    return start,end,206

class BoundedServer(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=8
    def __init__(self,address,handler,connections=4):
        if address[0]!='127.0.0.1':raise ValueError('loopback only')
        self.slots=threading.BoundedSemaphore(connections)
        super().__init__(address,handler)
    def get_request(self):
        conn,addr=super().get_request()
        conn.settimeout(15)
        return conn,addr
    def process_request(self,request,client_address):
        if not self.slots.acquire(False):
            try:request.sendall(b'HTTP/1.1 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            except OSError:pass
            finally:self.shutdown_request(request)
            return
        try:super().process_request(request,client_address)
        except BaseException:
            self.slots.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()
    def handle_error(self,*args):
        # Never emit request headers, token, path, or exception text.
        pass

def make_handler(authorize,read,origins=(),transfers=2):
    slots=threading.BoundedSemaphore(transfers)
    origins=frozenset(origins)
    class Handler(BaseHTTPRequestHandler):
        server_version='CreaLabDisk'
        sys_version=''
        protocol_version='HTTP/1.0'
        def log_message(self,*args):pass
        def reply(self,status,size=0,headers=()):
            self.send_response(status)
            self.send_header('Content-Length',str(size))
            self.send_header('Cache-Control','private, no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; sandbox")
            self.send_header('Connection','close')
            origin=self.headers.get('Origin')
            if origin in origins:
                self.send_header('Access-Control-Allow-Origin',origin)
                self.send_header('Vary','Origin')
                self.send_header('Access-Control-Expose-Headers','Content-Range, Accept-Ranges, Content-Length')
            for k,v in headers:self.send_header(k,v)
            self.end_headers()
        def do_OPTIONS(self):
            if not ROUTE.fullmatch(self.path) or self.headers.get('Origin') not in origins:
                self.reply(403);return
            if self.headers.get('Access-Control-Request-Method') not in ('GET','HEAD'):
                self.reply(405);return
            self.reply(204,headers=(('Access-Control-Allow-Methods','GET, HEAD'),('Access-Control-Allow-Headers','Authorization, Range'),('Access-Control-Max-Age','300')))
        def do_GET(self):self.serve(False)
        def do_HEAD(self):self.serve(True)
        def do_POST(self):self.reply(405)
        do_PUT=do_DELETE=do_PATCH=do_POST
        def serve(self,head):
            if self.headers.get('Origin') and self.headers.get('Origin') not in origins:
                self.reply(403);return
            if self.headers.get('Transfer-Encoding') or any(v!='0' for v in self.headers.get_all('Content-Length',[])):
                self.reply(400);return
            route=ROUTE.fullmatch(self.path)
            if not route:self.reply(404);return
            values=self.headers.get_all('Authorization',[])
            if len(values)!=1 or not values[0].startswith('Bearer ') or not 20<=len(values[0][7:])<=8192 or not JWT.fullmatch(values[0][7:]):
                self.reply(401);return
            if not slots.acquire(False):
                self.reply(429,headers=(('Retry-After','5'),));return
            try:
                try:
                    ref=authorize(route[1],values[0][7:])
                    size=ref['size']
                    if type(size) is not int or not 0<size<=MAX:raise Denied(404)
                    ranges=self.headers.get_all('Range',[])
                    try:
                        if len(ranges)>1:raise ValueError('duplicate range')
                        start,end,status=parse_range(ranges[0] if ranges else None,size)
                    except ValueError:
                        self.reply(416,headers=(('Content-Range',f'bytes */{size}'),));return
                    data=read(ref)
                    if not isinstance(data,bytes) or len(data)!=size:raise RuntimeError('bad size')
                except Denied as exc:
                    self.reply(exc.status if exc.status in (401,403,404,429,503) else 503);return
                except LookupError:
                    self.reply(404);return
                except Exception:
                    self.reply(503);return
                mime=media_type(ref['mime'])
                headers=[('Content-Type',mime),('Accept-Ranges','bytes'),
                    ('Content-Disposition','attachment' if mime in ('application/octet-stream','application/pdf') else 'inline')]
                if status==206:headers.append(('Content-Range',f'bytes {start}-{end}/{size}'))
                self.reply(status,end-start+1,headers)
                if not head:
                    view=memoryview(data)
                    for offset in range(start,end+1,256*1024):
                        self.wfile.write(view[offset:min(end+1,offset+256*1024)])
            except (OSError,TimeoutError):pass
            finally:slots.release()
    return Handler
